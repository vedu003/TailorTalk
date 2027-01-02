"""Customers: search, view with their orders, edit, delete."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.core.auth import CurrentTailor, Tailor
from app.database import photo_files
from app.database.models import Customer, CustomerInput, CustomerWithOrders, FoundCustomer, OrderSummary
from app.helpers.errors import not_found
from app.helpers.names import phone_digits_in, to_latin

router = APIRouter(prefix="/api/customers", tags=["customers"])

COLUMNS = "id,name,name_latin,phone"
LAST_ORDER = "orders(order_date)"
GARMENTS = "garments:order_items(garment,garment_name,quantity)"
LIMIT = 20  # search_customers in the database has the same limit


def search(tailor: Tailor, text: str):
    """The query for the customers that fit best, also when the name is spelt a little differently."""
    return tailor.db.rpc("search_customers", {
        "p_text": text, "p_latin": to_latin(text), "p_digits": phone_digits_in(text),
    })


def matching(tailor: Tailor, text: str) -> str:
    """A filter for the customers that search() finds, and also for every other one whose name or
    phone contains the text. Without these, a common name would silently leave some out."""
    def contains(column: str, part: str) -> str:
        for special in "\\%_":  # these mean something in LIKE
            part = part.replace(special, "\\" + special)
        quoted = f"%{part}%".replace("\\", "\\\\").replace('"', '\\"')
        return f'{column}.ilike."{quoted}"'

    ids = [row["id"] for row in search(tailor, text).select("id").execute().data]
    filters = [contains("name", text)]
    if latin := to_latin(text):
        filters.append(contains("name_latin", latin))
    if len(digits := phone_digits_in(text)) >= 3:
        filters.append(contains("phone", digits))
    if ids:
        filters.append(f"id.in.({','.join(ids)})")
    return ",".join(filters)


@router.get("")
def find_customers(
    tailor: CurrentTailor, q: Annotated[str, Query(max_length=100)] = ""
) -> list[FoundCustomer]:
    """Search by name, in any script, or by phone. With no search, the newest customers."""
    text = q.strip()
    if text:
        query = search(tailor, text)
    else:
        query = tailor.db.table("customers")
    query = query.select(f"{COLUMNS},{LAST_ORDER}")
    if not text:
        query = query.order("created_at", desc=True).limit(LIMIT)
    return [
        FoundCustomer(
            **{key: row[key] for key in COLUMNS.split(",")},
            last_order_date=max((order["order_date"] for order in row["orders"]), default=None),
        )
        for row in query.execute().data
    ]


@router.get("/{customer_id}")
def get_customer(customer_id: uuid.UUID, tailor: CurrentTailor) -> CustomerWithOrders:
    rows = (
        tailor.db.table("customers")
        .select(f"{COLUMNS},orders(id,order_date,delivery_date,status,{GARMENTS})")
        .eq("id", str(customer_id))
        .order("order_date", desc=True, foreign_table="orders")
        .order("created_at", desc=True, foreign_table="orders")
        .order("position", foreign_table="orders.garments")
        .execute().data
    )
    if not rows:
        raise not_found()
    return CustomerWithOrders(
        **{**rows[0], "orders": [OrderSummary(**order) for order in rows[0]["orders"]]}
    )


@router.put("/{customer_id}")
def edit_customer(customer_id: uuid.UUID, form: CustomerInput, tailor: CurrentTailor) -> Customer:
    rows = (
        tailor.db.table("customers").update(form.model_dump())
        .eq("id", str(customer_id)).execute().data
    )
    if not rows:
        raise not_found()
    return Customer(**rows[0])


@router.delete("/{customer_id}", status_code=204)
def delete_customer(customer_id: uuid.UUID, tailor: CurrentTailor) -> Response:
    """Deletes the customer with all their orders."""
    paths = photo_files.paths_of_customer(tailor, customer_id)
    if not tailor.db.table("customers").delete().eq("id", str(customer_id)).execute().data:
        raise not_found()
    photo_files.remove(tailor, paths)
    return Response(status_code=204)
