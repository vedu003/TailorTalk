"""Customers and orders through the whole app, on a real database. Only the login is pretend."""

import uuid

import pytest

from tests.test_auth import code
from tests.test_orders import example_order, size

pytestmark = pytest.mark.db


def save(shop, **changes):
    response = shop.post("/api/orders", json=example_order(**changes))
    assert response.status_code == 200, response.text
    return response.json()["id"]


def as_edit(order):
    """What the page sends to edit an order that it has loaded."""
    items = [{k: v for k, v in item.items() if k != "photos"} for item in order["items"]]
    return {"customer_id": order["customer"]["id"], "order_date": order["order_date"],
            "delivery_date": {"value": order["delivery_date"]}, "items": items}


def search(shop, text):
    response = shop.get("/api/customers", params={"q": text})
    assert response.status_code == 200, response.text
    return [customer["name"] for customer in response.json()]


def test_example_order_comes_back_complete(new_shop):
    shop = new_shop()
    sent = example_order()
    order = shop.get(f"/api/orders/{save(shop)}").json()
    assert order["customer"]["name"] == "Ramesh"
    assert order["customer"]["phone"] == "9800001234"
    assert (order["status"], order["delivery_date"]) == ("pending", sent["delivery_date"]["value"])
    shirt, pant = order["items"]
    assert (shirt["garment"], pant["garment"]) == ("shirt", "pant")
    assert shirt["fabric"] == {"type": "cotton", "colour": "blue", "length": "2.5",
                               "length_unit": "m", "price": None, "source": "shop"}
    assert [(m["key"], m["value"], m["unit"]) for m in shirt["measurements"]] == [
        ("chest", "40", "in"), ("length", "29", "in"), ("sleeve", "24", "in")]
    assert [(m["key"], m["value"]) for m in pant["measurements"]] == [
        ("waist", "34"), ("length", "40.25")]


def test_double_tap_saves_once(new_shop):
    shop = new_shop()
    order = example_order()
    ids = {shop.post("/api/orders", json=order).json()["id"] for _ in range(2)}
    assert len(ids) == 1
    assert len(shop.get("/api/customers").json()) == 1


def test_edit_an_order(new_shop):
    shop = new_shop()
    order_id = save(shop)
    before = shop.get(f"/api/orders/{order_id}").json()

    edit = as_edit(before)
    edit["items"][0]["measurements"][0]["value"] = "42"
    edit["items"][1] = {"garment": "other", "garment_name": "कुर्ता", "fabric": None,
                        "measurements": [size("custom", "44", label="घेरा")]}
    assert shop.put(f"/api/orders/{order_id}", json=edit).json() == {"id": order_id}

    after = shop.get(f"/api/orders/{order_id}").json()
    assert after["items"][0]["id"] == before["items"][0]["id"]
    assert after["items"][0]["measurements"][0]["value"] == "42"
    assert after["items"][1]["garment_name"] == "कुर्ता"
    assert after["items"][1]["measurements"][0]["label"] == "घेरा"
    assert after["items"][1]["fabric"] is None


def test_search_by_name_and_phone(new_shop):
    shop = new_shop()
    save(shop)
    save(shop, customer={"name": "सुरेश", "name_latin": "Suresh", "phone": "+91 97000 05678"})
    for text in ("ramesh", "RAM", "rameesh", "9800001234", "+91 98000 01234", "1234"):
        assert search(shop, text) == ["Ramesh"], text
    for text in ("सुरेश", "suresh", "09700005678", "५६७८"):
        assert search(shop, text) == ["सुरेश"], text
    assert search(shop, "nobody") == []
    assert search(shop, "%") == []
    assert search(shop, "") == ["सुरेश", "Ramesh"]  # newest first


def test_two_customers_with_one_name_can_be_told_apart(new_shop):
    shop = new_shop()
    save(shop, order_date="2026-05-03")
    save(shop, customer={"name": "Ramesh", "phone": "98000-01234"}, order_date="2026-06-04")
    found = shop.get("/api/customers", params={"q": "Ramesh"}).json()
    assert {customer["last_order_date"] for customer in found} == {"2026-05-03", "2026-06-04"}


def test_customer_page(new_shop):
    shop = new_shop()
    first = save(shop, order_date="2026-01-01")
    customer = shop.get("/api/customers").json()[0]
    second = save(shop, customer=None, customer_id=customer["id"], order_date="2026-02-02")
    page = shop.get(f"/api/customers/{customer['id']}").json()
    assert [order["id"] for order in page["orders"]] == [second, first]
    assert [g["garment"] for g in page["orders"][0]["garments"]] == ["shirt", "pant"]


def test_edit_a_customer(new_shop):
    shop = new_shop()
    save(shop)
    address = f"/api/customers/{shop.get('/api/customers').json()[0]['id']}"
    changed = shop.put(address, json={"name": "Mahesh", "phone": ""}).json()
    assert (changed["name"], changed["name_latin"], changed["phone"]) == ("Mahesh", "mahesh", None)
    assert search(shop, "mahesh") == ["Mahesh"]


def test_orders_due_soon(new_shop):
    shop = new_shop()
    late = {"value": "2026-01-05", "confirmed": True}
    ids = [save(shop), save(shop, delivery_date={"value": None}), save(shop, delivery_date=late)]
    listed = shop.get("/api/orders", params={"status": "pending"}).json()
    assert [order["id"] for order in listed] == [ids[2], ids[0], ids[1]]
    assert listed[0]["customer"]["name"] == "Ramesh"

    assert shop.patch(f"/api/orders/{ids[0]}/status", json={"status": "ready"}).is_success
    listed = shop.get("/api/orders", params={"status": "pending"}).json()
    assert [order["id"] for order in listed] == [ids[2], ids[1]]
    due = shop.get("/api/orders", params={"due_before": "2026-01-06"}).json()
    assert [order["id"] for order in due] == [ids[2]]
    assert shop.get("/api/orders", params={"due_before": "2026-01-05"}).json() == []


def test_all_orders_newest_first_in_parts(new_shop):
    shop = new_shop()
    ids = [save(shop, order_date=day, delivery_date={"value": None})
           for day in ("2026-12-01", "2026-12-20", "2026-12-20", "2025-06-01")]
    newest = [ids[2], ids[1], ids[0], ids[3]]
    shop.patch(f"/api/orders/{ids[0]}/status", json={"status": "delivered"})

    def part(**params):
        answer = shop.get("/api/orders", params={"newest": "true", **params})
        assert answer.is_success, answer.text
        return [order["id"] for order in answer.json()]

    assert part() == newest  # whatever their status
    assert part(limit=3) + part(limit=3, offset=3) == newest
    assert part(offset=4) == []
    assert part(status="delivered") == [ids[0]]
    assert shop.get("/api/orders", params={"limit": 0}).status_code == 422


def test_search_orders_by_customer(new_shop):
    shop = new_shop()

    def order_of(name, phone=None):
        return save(shop, customer={"name": name, "phone": phone})

    def found(text, **params):
        answer = shop.get("/api/orders", params={"q": text, "newest": "true", **params})
        assert answer.is_success, answer.text
        return {order["id"] for order in answer.json()}

    ramesh = {order_of(f"Ramesh {i}") for i in range(25)}  # more than the customer search gives
    hindi, odd = order_of("सुनीता", "98000-55555"), order_of('A "B", 50%_(x)*.\\ C')
    assert found("ramesh") == ramesh
    assert found("rameesh") <= ramesh and found("rameesh")  # spelt a little differently
    assert found("सुनी") == found("55555") == found("+91 98000 55555") == {hindi}
    for text in ('"B", 50%', "50%_(x)", ".\\ C", '",'):
        assert found(text) == {odd}, text
    assert found("nobody") == found("%%%") == found("),id.not.is.null") == set()
    assert len(found("  ")) == 27  # the same as no search
    assert found("sunita", status="ready") == set()
    assert shop.patch(f"/api/orders/{hindi}/status", json={"status": "ready"}).is_success
    assert found("55555", status="ready") == {hindi}
    assert found("55555", status="pending") == set()
    stranger = new_shop()
    assert stranger.get("/api/orders", params={"q": "ramesh"}).json() == []


def test_editing_keeps_the_status(new_shop):
    shop = new_shop()
    address = f"/api/orders/{save(shop)}"
    shop.patch(f"{address}/status", json={"status": "ready"})
    assert shop.put(address, json=as_edit(shop.get(address).json())).is_success
    assert shop.get(address).json()["status"] == "ready"


def test_delete_order_and_customer(new_shop, db):
    shop = new_shop()
    first, second = save(shop), None
    customer = shop.get("/api/customers").json()[0]["id"]
    second = save(shop, customer=None, customer_id=customer)

    assert shop.delete(f"/api/orders/{first}").status_code == 204
    assert shop.get(f"/api/orders/{first}").status_code == 404
    assert shop.get(f"/api/orders/{second}").status_code == 200

    assert shop.delete(f"/api/customers/{customer}").status_code == 204
    assert shop.get(f"/api/orders/{second}").status_code == 404
    with db.admin() as conn:
        left = conn.execute(
            "select count(*) as n from public.order_items where order_id in (%s, %s)",
            [first, second]).fetchone()["n"]
    assert left == 0


def test_another_tailor_reaches_nothing(new_shop):
    owner, stranger = new_shop(), new_shop()
    order_id = save(owner)
    order = owner.get(f"/api/orders/{order_id}").json()
    customer_id = order["customer"]["id"]

    assert stranger.get("/api/customers").json() == []
    assert stranger.get("/api/orders").json() == []
    assert search(stranger, "Ramesh") == search(stranger, "9800001234") == []
    tries = [
        stranger.get(f"/api/orders/{order_id}"),
        stranger.put(f"/api/orders/{order_id}", json=as_edit(order)),
        stranger.patch(f"/api/orders/{order_id}/status", json={"status": "cancelled"}),
        stranger.delete(f"/api/orders/{order_id}"),
        stranger.get(f"/api/customers/{customer_id}"),
        stranger.put(f"/api/customers/{customer_id}", json={"name": "Mine now"}),
        stranger.delete(f"/api/customers/{customer_id}"),
        stranger.post("/api/orders", json=example_order(customer=None, customer_id=customer_id)),
    ]
    assert [response.status_code for response in tries] == [404] * len(tries)
    assert owner.get(f"/api/orders/{order_id}").json() == order


def test_unknown_record(new_shop):
    shop = new_shop()
    response = shop.get(f"/api/orders/{uuid.uuid4()}")
    assert (response.status_code, code(response)) == (404, "not_found")
    order_id = save(shop)
    edit = as_edit(shop.get(f"/api/orders/{order_id}").json())
    edit["items"][0]["id"] = str(uuid.uuid4())
    assert code(shop.put(f"/api/orders/{order_id}", json=edit)) == "item_not_found"


def test_sending_a_saved_order_again_is_never_refused(new_shop):
    """The answer was lost, and by now the delivery date is in the past."""
    shop = new_shop()
    order = example_order()
    first = shop.post("/api/orders", json=order).json()["id"]
    order["delivery_date"] = {"value": "2020-01-01"}
    assert shop.post("/api/orders", json=order).json() == {"id": first}
    stranger = new_shop()
    assert code(stranger.post("/api/orders", json=order)) == "needs_checking"
