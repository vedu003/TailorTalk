"""Photos through the whole app, on a real database. The login and the file storage are pretend."""

import uuid

import pytest

from tests.db.test_records import as_edit, save
from tests.test_auth import code
from tests.test_photos import picture

pytestmark = pytest.mark.db


@pytest.fixture(autouse=True)
def storage(live_supabase):
    live_supabase.files.clear()
    yield live_supabase
    live_supabase.storage_down = False


def send(shop, item_id, photo_id=None, type="design", content=None):
    return shop.post(f"/api/items/{item_id}/photos", params={"id": str(photo_id or uuid.uuid4()), "type": type},
                     files={"photo": content or picture()})


def order_of(shop, order_id):
    return shop.get(f"/api/orders/{order_id}").json()


def with_photos(shop, **changes):
    """An order with one photo on each of its two garments."""
    order_id = save(shop, **changes)
    for item in order_of(shop, order_id)["items"]:
        assert send(shop, item["id"]).status_code == 200
    return order_id


def test_photos_show_on_the_right_garment(new_shop, storage):
    shop = new_shop()
    order_id = save(shop)
    shirt, pant = order_of(shop, order_id)["items"]
    first = send(shop, shirt["id"], type="fabric").json()
    send(shop, shirt["id"], type="reference")
    shirt, pant = order_of(shop, order_id)["items"]
    assert [photo["type"] for photo in shirt["photos"]] == ["fabric", "reference"] and pant["photos"] == []
    [path] = [path for path in storage.files if first["id"] in path]
    assert path.split("/")[1:] == [order_id, f"{first['id']}.jpg"]
    assert path in first["url"] and first["url"].startswith("http://supabase.test/storage/v1/object/sign/")
    assert "path" not in first


def test_the_same_photo_sent_again_is_added_once(new_shop, storage):
    shop, photo_id = new_shop(), uuid.uuid4()
    order_id = save(shop)
    item = order_of(shop, order_id)["items"][0]
    assert send(shop, item["id"], photo_id).json()["id"] == send(shop, item["id"], photo_id).json()["id"]
    assert len(order_of(shop, order_id)["items"][0]["photos"]) == len(storage.files) == 1


def test_six_photos_at_most(new_shop):
    shop = new_shop()
    item = order_of(shop, save(shop))["items"][0]
    for _ in range(6):
        assert send(shop, item["id"]).is_success
    assert code(send(shop, item["id"])) == "too_many_photos"


def test_a_failed_upload_leaves_nothing_and_can_be_repeated(new_shop, storage):
    shop, photo_id = new_shop(), uuid.uuid4()
    order_id = save(shop)
    item = order_of(shop, order_id)["items"][0]
    storage.storage_down = True
    assert code(send(shop, item["id"], photo_id)) == "service_unavailable"
    assert order_of(shop, order_id)["items"][0]["photos"] == []
    storage.storage_down = False
    assert send(shop, item["id"], photo_id).is_success


def test_a_file_without_a_row_is_removed(new_shop, storage):
    """The id belongs to a photo of somebody else, so the row is refused."""
    shop, other, photo_id = new_shop(), new_shop(), uuid.uuid4()
    assert send(other, order_of(other, save(other))["items"][0]["id"], photo_id).is_success
    before = set(storage.files)
    assert code(send(shop, order_of(shop, save(shop))["items"][0]["id"], photo_id)) == "server_error"
    assert set(storage.files) == before


def test_an_order_opens_when_storage_is_down(new_shop, storage):
    shop = new_shop()
    order_id = with_photos(shop)
    storage.storage_down = True
    assert order_of(shop, order_id)["items"][0]["photos"][0]["url"] is None


def test_other_tailors_cannot_add_or_delete(new_shop, storage):
    mine, other = new_shop(), new_shop()
    item = order_of(mine, with_photos(mine))["items"][0]
    assert code(send(other, item["id"])) == "item_not_found"
    assert code(other.delete(f"/api/photos/{item['photos'][0]['id']}")) == "not_found"
    assert len(storage.files) == 2


def test_deleting_one_photo(new_shop, storage):
    shop = new_shop()
    order_id = with_photos(shop)
    shirt, pant = order_of(shop, order_id)["items"]
    assert shop.delete(f"/api/photos/{shirt['photos'][0]['id']}").status_code == 204
    assert [pant["photos"][0]["id"] in path for path in storage.files] == [True]


def test_deleting_an_order_leaves_no_files(new_shop, storage):
    shop = new_shop()
    gone, kept = with_photos(shop), with_photos(shop, client_request_id=str(uuid.uuid4()))
    assert shop.delete(f"/api/orders/{gone}").status_code == 204
    assert len(storage.files) == 2 and all(kept in path for path in storage.files)


def test_deleting_a_customer_leaves_no_files(new_shop, storage):
    shop = new_shop()
    order = order_of(shop, with_photos(shop))
    kept = with_photos(shop, client_request_id=str(uuid.uuid4()), customer={"name": "Suresh"})
    assert shop.delete(f"/api/customers/{order['customer']['id']}").status_code == 204
    assert len(storage.files) == 2 and all(kept in path for path in storage.files)


def test_removing_a_garment_removes_only_its_files(new_shop, storage):
    shop = new_shop()
    order_id = with_photos(shop)
    order = order_of(shop, order_id)
    pant_photo = order["items"][1]["photos"][0]["id"]
    edit = as_edit(order)
    assert shop.put(f"/api/orders/{order_id}", json=edit).is_success and len(storage.files) == 2
    edit["items"] = edit["items"][1:]
    assert shop.put(f"/api/orders/{order_id}", json=edit).is_success
    assert [pant_photo in path for path in storage.files] == [True]
    assert order_of(shop, order_id)["items"][0]["photos"][0]["id"] == pant_photo


def test_a_file_that_stays_is_logged(new_shop, storage, caplog):
    shop = new_shop()
    order_id = with_photos(shop)
    storage.storage_down = True
    assert shop.delete(f"/api/orders/{order_id}").status_code == 204
    assert "photo files not deleted" in caplog.text and order_id in caplog.text
