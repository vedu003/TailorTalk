"""Database tests: saving orders, and keeping each tailor's records private."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import psycopg
import pytest
from psycopg.types.json import Jsonb

pytestmark = pytest.mark.db

TABLES = ["tailors", "customers", "orders", "order_items", "fabrics", "measurements", "photos"]


def size(key, value, unit="in"):
    return {"key": key, "value": value, "unit": unit}


def example_order():
    """The example order from section 1 of the requirements."""
    return {
        "client_request_id": str(uuid.uuid4()),
        "customer_id": None,
        "customer": {"name": "रमेश", "name_latin": "ramesh", "phone": "9800001234"},
        "order_date": "2026-12-28",
        "delivery_date": "2027-01-01",
        "items": [
            {
                "garment": "shirt",
                "fabric": {"type": "cotton", "colour": "blue", "length": "2.5", "source": "shop"},
                "measurements": [size("chest", "40"), size("length", "29"), size("sleeve", "24")],
            },
            {
                "garment": "pant",
                "fabric": {"type": "terry wool", "colour": "grey", "source": "customer"},
                "measurements": [size("waist", "34"), size("length", "40")],
            },
        ],
    }


def save(db, tailor, payload, order_id=None):
    with db.tailor(tailor) as conn:
        return conn.execute(
            "select public.save_order(%s, %s) as id", [order_id, Jsonb(payload)]
        ).fetchone()["id"]


def rows(db, tailor, sql, *params):
    with db.tailor(tailor) as conn:
        return conn.execute(sql, params).fetchall()


def items_of(db, tailor, order_id):
    return rows(
        db, tailor, "select * from public.order_items where order_id = %s order by position", order_id
    )


def sizes_of(db, tailor, item_id):
    found = rows(
        db, tailor, "select key, value from public.measurements where item_id = %s", item_id
    )
    return {row["key"]: row["value"] for row in found}


def count(db, tailor, table):
    return rows(db, tailor, f"select count(*) as n from public.{table}")[0]["n"]


def add_photo(db, tailor, item_id):
    path = f"{tailor}/{uuid.uuid4()}.jpg"
    with db.tailor(tailor) as conn:
        conn.execute("insert into public.photos (item_id, path) values (%s, %s)", [item_id, path])
        conn.execute(
            "insert into storage.objects (bucket_id, name) values ('order-photos', %s)", [path]
        )
    return path


def edit_payload(db, tailor, order_id):
    """The example order as an edit, with the saved item ids filled in."""
    payload = example_order()
    for item, saved in zip(payload["items"], items_of(db, tailor, order_id), strict=True):
        item["id"] = str(saved["id"])
    return payload


# Saving a new order


def test_example_order_keeps_garments_separate(db, tailor_a):
    order_id = save(db, tailor_a, example_order())
    shirt, pant = items_of(db, tailor_a, order_id)
    assert (shirt["garment"], pant["garment"]) == ("shirt", "pant")
    assert sizes_of(db, tailor_a, shirt["id"]) == {"chest": 40, "length": 29, "sleeve": 24}
    assert sizes_of(db, tailor_a, pant["id"]) == {"waist": 34, "length": 40}
    fabric = rows(db, tailor_a, "select * from public.fabrics where item_id = %s", shirt["id"])[0]
    assert (fabric["length"], fabric["length_unit"]) == (Decimal("2.50"), "m")
    assert (fabric["source"], fabric["price"]) == ("shop", None)


def test_same_request_twice_makes_one_order(db, tailor_a):
    payload = example_order()
    first = save(db, tailor_a, payload)
    payload["customer"]["name"] = "Someone else"
    assert save(db, tailor_a, payload) == first
    assert (count(db, tailor_a, "orders"), count(db, tailor_a, "customers")) == (1, 1)


def test_same_request_at_the_same_moment_makes_one_order(db, tailor_a):
    payload = example_order()
    with ThreadPoolExecutor(8) as pool:
        ids = set(pool.map(lambda _: save(db, tailor_a, payload), range(8)))
    assert len(ids) == 1
    assert (count(db, tailor_a, "orders"), count(db, tailor_a, "customers")) == (1, 1)


def test_two_tailors_can_have_the_same_request_id(db, tailor_a, tailor_b):
    payload = example_order()
    assert save(db, tailor_a, payload) != save(db, tailor_b, payload)


@pytest.mark.parametrize("bad", [
    {"value": "0"}, {"value": None}, {"unit": None}, {"unit": "ft"}, {"key": "waist"},
])
def test_one_bad_size_saves_nothing(db, tailor_a, bad):
    payload = example_order()
    payload["items"][1]["measurements"][1].update(bad)  # "waist" makes the same key come twice
    with pytest.raises(psycopg.errors.IntegrityError):
        save(db, tailor_a, payload)
    assert [count(db, tailor_a, t) for t in TABLES[1:]] == [0] * 6


# Editing


def test_edit_keeps_item_ids_and_photos(db, tailor_a):
    order_id = save(db, tailor_a, example_order())
    before = items_of(db, tailor_a, order_id)
    add_photo(db, tailor_a, before[1]["id"])

    payload = edit_payload(db, tailor_a, order_id)
    payload["items"].reverse()
    payload["items"][0]["measurements"] = [size("waist", "35")]
    payload["items"][0]["fabric"] = None
    payload["items"].append({"garment": "other", "garment_name": "Kurta", "fabric": None,
                             "measurements": [size("custom", "42") | {"label": "Ghera"}]})
    assert save(db, tailor_a, payload, order_id) == order_id

    after = items_of(db, tailor_a, order_id)
    assert [i["id"] for i in after[:2]] == [before[1]["id"], before[0]["id"]]
    assert after[2]["garment_name"] == "Kurta"
    assert sizes_of(db, tailor_a, after[0]["id"]) == {"waist": 35}
    assert count(db, tailor_a, "photos") == 1
    assert count(db, tailor_a, "fabrics") == 1
    order = rows(db, tailor_a, "select * from public.orders")[0]
    assert order["updated_at"] > order["created_at"]
    assert count(db, tailor_a, "customers") == 1


def test_edit_deletes_a_removed_garment(db, tailor_a):
    order_id = save(db, tailor_a, example_order())
    payload = edit_payload(db, tailor_a, order_id)
    del payload["items"][0]
    save(db, tailor_a, payload, order_id)
    assert [i["garment"] for i in items_of(db, tailor_a, order_id)] == ["pant"]
    assert count(db, tailor_a, "measurements") == 2


@pytest.mark.parametrize("field", ["items", "measurements", "fabric"])
def test_edit_with_a_forgotten_field_wipes_nothing(db, tailor_a, field):
    order_id = save(db, tailor_a, example_order())
    payload = edit_payload(db, tailor_a, order_id)
    del (payload if field == "items" else payload["items"][0])[field]
    with pytest.raises(psycopg.Error) as error:
        save(db, tailor_a, payload, order_id)
    assert error.value.sqlstate == "PT422"
    assert count(db, tailor_a, "measurements") == 5
    assert count(db, tailor_a, "fabrics") == 2


def test_failed_edit_changes_nothing(db, tailor_a):
    order_id = save(db, tailor_a, example_order())
    payload = edit_payload(db, tailor_a, order_id)
    payload["items"][0]["measurements"] = [size("chest", "50")]
    payload["items"][1]["id"] = str(uuid.uuid4())
    with pytest.raises(psycopg.Error, match="item_not_found"):
        save(db, tailor_a, payload, order_id)
    shirt = items_of(db, tailor_a, order_id)[0]
    assert sizes_of(db, tailor_a, shirt["id"])["chest"] == 40


def test_item_from_another_order_is_refused(db, tailor_a):
    first = save(db, tailor_a, example_order())
    second = save(db, tailor_a, example_order())
    with pytest.raises(psycopg.Error, match="item_not_found"):
        save(db, tailor_a, edit_payload(db, tailor_a, first), second)


def test_same_item_twice_is_refused(db, tailor_a):
    order_id = save(db, tailor_a, example_order())
    payload = edit_payload(db, tailor_a, order_id)
    payload["items"][1]["id"] = payload["items"][0]["id"]
    with pytest.raises(psycopg.Error, match="item_repeated"):
        save(db, tailor_a, payload, order_id)


# Privacy: tailor B must never reach tailor A's records


def test_other_tailor_cannot_read_change_or_delete(db, tailor_a, tailor_b):
    order_id = save(db, tailor_a, example_order())
    add_photo(db, tailor_a, items_of(db, tailor_a, order_id)[0]["id"])
    for table in TABLES:
        own = 1 if table == "tailors" else 0  # B sees only B's own profile
        assert count(db, tailor_b, table) == own
        column = "id" if table == "tailors" else "tailor_id"
        with db.tailor(tailor_b) as conn:
            changed = conn.execute(
                f"update public.{table} set {column} = {column} where {column} = %s", [tailor_a]
            )
            assert changed.rowcount == 0
            removed = conn.execute(f"delete from public.{table} where {column} = %s", [tailor_a])
            assert removed.rowcount == 0


def test_other_tailor_cannot_save_into_records(db, tailor_a, tailor_b):
    order_id = save(db, tailor_a, example_order())
    with pytest.raises(psycopg.Error, match="order_not_found") as error:
        save(db, tailor_b, edit_payload(db, tailor_a, order_id), order_id)
    assert error.value.sqlstate == "PT404"

    payload = example_order()
    payload["customer_id"] = str(rows(db, tailor_a, "select id from public.customers")[0]["id"])
    with pytest.raises(psycopg.Error, match="customer_not_found"):
        save(db, tailor_b, payload)

    own_order = save(db, tailor_b, example_order())
    with pytest.raises(psycopg.Error, match="item_not_found"):
        save(db, tailor_b, edit_payload(db, tailor_a, order_id), own_order)


def test_other_tailor_cannot_link_to_records(db, tailor_a, tailor_b):
    item_id = items_of(db, tailor_a, save(db, tailor_a, example_order()))[0]["id"]
    sql = "insert into public.photos (item_id, path, tailor_id) values (%s, %s, %s)"
    with pytest.raises(psycopg.errors.ForeignKeyViolation), db.tailor(tailor_b) as conn:
        conn.execute(sql, [item_id, "x.jpg", tailor_b])
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.tailor(tailor_b) as conn:
        conn.execute(sql, [item_id, "x.jpg", tailor_a])


def test_other_tailor_cannot_reach_photo_files(db, tailor_a, tailor_b):
    path = add_photo(db, tailor_a, items_of(db, tailor_a, save(db, tailor_a, example_order()))[0]["id"])
    assert len(rows(db, tailor_a, "select * from storage.objects where name = %s", path)) == 1
    assert rows(db, tailor_b, "select * from storage.objects where name = %s", path) == []
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.tailor(tailor_b) as conn:
        conn.execute(
            "insert into storage.objects (bucket_id, name) values ('order-photos', %s)",
            [f"{tailor_a}/stolen.jpg"],
        )


@pytest.mark.parametrize("sql", [
    *(f"select * from public.{table}" for table in TABLES),
    "select public.save_order(null, '{}')",
    "select * from public.search_customers('a', 'a', '')",
])
def test_logged_out_visitor_gets_nothing(db, sql):
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.as_role("anon") as conn:
        conn.execute(sql)


# Search


@pytest.mark.parametrize("text, latin, digits", [
    ("रमेश", "rmes", ""), ("ramesh", "ramesh", ""), ("rameesh", "rameesh", ""), ("1234", "1234", "1234"),
])
def test_search_finds_own_customer_only(db, tailor_a, tailor_b, text, latin, digits):
    save(db, tailor_a, example_order())
    sql = "select name from public.search_customers(%s, %s, %s)"
    assert rows(db, tailor_a, sql, text, latin, digits) == [{"name": "रमेश"}]
    assert rows(db, tailor_b, sql, text, latin, digits) == []


def test_search_ignores_other_names(db, tailor_a):
    save(db, tailor_a, example_order())
    assert rows(db, tailor_a, "select * from public.search_customers('suresh', 'suresh', '')") == []
