"""Orders: check, save, list, view, change status, delete."""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Response

from app.core.auth import CurrentTailor, Tailor
from app.database import photo_files
from app.database.models import (
    Checked,
    CheckedItem,
    CheckedOrder,
    ItemToCheck,
    ListedOrder,
    NewOrder,
    Order,
    OrderEdit,
    OrderToCheck,
    SavedOrder,
    Status,
    StatusChange,
)
from app.helpers.checks import check_delivery, check_size, missing_sizes
from app.helpers.errors import AppError, not_found
from app.helpers.garments import garments
from app.routers.customers import COLUMNS as CUSTOMER_COLUMNS
from app.routers.customers import GARMENTS, matching
from app.routers.profile import load_profile

router = APIRouter(prefix="/api/orders", tags=["orders"])

LIST_LIMIT = 200
CUSTOMER = f"customer:customers({CUSTOMER_COLUMNS})"
# "::text" keeps the exact decimal digits, instead of letting them become floating point.
FULL_ORDER = (
    f"id,order_date,delivery_date,status,{CUSTOMER},"
    "items:order_items(id,garment,garment_name,size_group,quantity,design_note,"
    "fabric:fabrics(type,colour,length::text,length_unit,price::text,source),"
    "measurements(key,label,value::text,unit),photos(id,type,path))"
)


# Checks


def today_in(timezone: str) -> date:
    return datetime.now(ZoneInfo(timezone)).date()


def check_item(item: ItemToCheck) -> CheckedItem:
    garment = garments().get(item.garment)
    return CheckedItem(
        missing=missing_sizes(garment, [size.key for size in item.measurements]),
        measurements=[
            Checked(flags=check_size(garment, size.key, item.size_group, size.value, size.unit))
            for size in item.measurements
        ],
    )


def check_order(order: OrderToCheck, today: date) -> CheckedOrder:
    missing = []
    if not order.customer_id and not (order.customer and order.customer.name):
        missing.append("customer_name")
    if not order.items:
        missing.append("garment")
    return CheckedOrder(
        missing=missing,
        delivery_date=Checked(flags=check_delivery(order.delivery_date.value, today)),
        items=[check_item(item) for item in order.items],
    )


@router.post("/check")
def check(order: OrderToCheck, tailor: CurrentTailor) -> CheckedOrder:
    """Reports what looks wrong. Saves nothing and changes nothing."""
    return check_order(order, today_in(load_profile(tailor).timezone))


# Saving


def refuse_unconfirmed(order: OrderEdit, today: date) -> None:
    """Never trust the page alone: a doubtful value is saved only if the tailor confirmed it."""
    result = check_order(order, today)
    doubtful = {}
    if result.delivery_date.flags and not order.delivery_date.confirmed:
        doubtful["delivery_date"] = result.delivery_date.flags[0].code
    for i, (item, checked) in enumerate(zip(order.items, result.items, strict=True)):
        for m, (size, size_check) in enumerate(
            zip(item.measurements, checked.measurements, strict=True)
        ):
            if size_check.flags and not size.confirmed:
                doubtful[f"items.{i}.measurements.{m}"] = size_check.flags[0].code
    if doubtful:
        raise AppError(422, "needs_checking", "Please check the marked values.", doubtful)


def save(order: OrderEdit, tailor: Tailor, order_id: uuid.UUID | None) -> SavedOrder:
    refuse_unconfirmed(order, today_in(load_profile(tailor).timezone))
    payload = order.model_dump(mode="json")
    payload["delivery_date"] = payload["delivery_date"]["value"]
    saved_id = tailor.db.rpc(
        "save_order", {"p_order_id": str(order_id) if order_id else None, "p_payload": payload}
    ).execute().data
    return SavedOrder(id=saved_id)


@router.post("")
def save_new_order(order: NewOrder, tailor: CurrentTailor) -> SavedOrder:
    """Sending the same client_request_id again returns the first order and saves nothing new."""
    # Looked up before the checks, so that a refusal always means that nothing was saved. Without
    # this, an order sent again after midnight could be refused for its date though it was saved.
    saved = (
        tailor.db.table("orders").select("id")
        .eq("client_request_id", str(order.client_request_id)).execute().data
    )
    if saved:
        return SavedOrder(id=saved[0]["id"])
    return save(order, tailor, None)


@router.put("/{order_id}")
def edit_order(order_id: uuid.UUID, order: OrderEdit, tailor: CurrentTailor) -> SavedOrder:
    before = photo_files.paths_of_order(tailor, order_id)
    saved = save(order, tailor, order_id)
    if before:  # the photos of removed garments are gone from the table
        photo_files.remove(tailor, sorted(set(before) - set(photo_files.paths_of_order(tailor, order_id))))
    return saved


# Reading and changing


@router.get("")
def list_orders(
    tailor: CurrentTailor,
    status: Status | None = None,
    due_before: date | None = None,
    q: Annotated[str, Query(max_length=100)] = "",
    newest: bool = False,
    limit: Annotated[int, Query(ge=1, le=LIST_LIMIT)] = LIST_LIMIT,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> list[ListedOrder]:
    """Earliest delivery first, so overdue orders are on top. No delivery date comes last.
    q is a customer's name or phone. With newest, the order that was taken last comes first. limit and offset give one part of the list."""
    query = tailor.db.table("orders").select(
        # "!inner" leaves out the orders whose customer does not match.
        f"id,order_date,delivery_date,status,customer:customers!inner({CUSTOMER_COLUMNS}),{GARMENTS}"
    )
    if text := q.strip():
        query = query.or_(matching(tailor, text), reference_table="customer")
    if status:
        query = query.eq("status", status)
    if due_before:
        query = query.lt("delivery_date", due_before.isoformat())
    if newest:
        query = query.order("order_date", desc=True).order("created_at", desc=True)
    else:
        query = query.order("delivery_date", nullsfirst=False).order("created_at")
    return (
        query.order("id")  # so that two parts of the list never hold the same order
        .order("position", foreign_table="garments").range(offset, offset + limit - 1).execute().data
    )


@router.get("/{order_id}")
def get_order(order_id: uuid.UUID, tailor: CurrentTailor) -> Order:
    rows = (
        tailor.db.table("orders").select(FULL_ORDER).eq("id", str(order_id))
        .order("position", foreign_table="items")
        .order("position", foreign_table="items.measurements")
        .order("created_at", foreign_table="items.photos")
        .execute().data
    )
    if not rows:
        raise not_found()
    photos = [photo for item in rows[0]["items"] for photo in item["photos"]]
    links = photo_files.links(tailor, [photo["path"] for photo in photos])
    for photo in photos:
        photo["url"] = links.get(photo["path"])
    return Order(**rows[0])


@router.patch("/{order_id}/status")
def change_status(order_id: uuid.UUID, form: StatusChange, tailor: CurrentTailor) -> StatusChange:
    changes = {"status": form.status, "updated_at": datetime.now(UTC).isoformat()}
    if not tailor.db.table("orders").update(changes).eq("id", str(order_id)).execute().data:
        raise not_found()
    return form


@router.delete("/{order_id}", status_code=204)
def delete_order(order_id: uuid.UUID, tailor: CurrentTailor) -> Response:
    paths = photo_files.paths_of_order(tailor, order_id)
    if not tailor.db.table("orders").delete().eq("id", str(order_id)).execute().data:
        raise not_found()
    photo_files.remove(tailor, paths)
    return Response(status_code=204)
