import pytest
from conftest import Serve, login, text_reply
from fastapi.testclient import TestClient

pytestmark = pytest.mark.usefixtures("signing_key", "database")


@pytest.fixture(autouse=True)
def provider(serve: Serve) -> None:
    """A provider that accepts every key."""
    serve(lambda request: text_reply("Hi"))


def test_owner_cannot_see_replace_or_delete_another_owners_key(client: TestClient) -> None:
    cafe, salon = login(), login()
    cafe_key = {"provider": "openai", "key": "sk-test-cafe-key-0000-CAFE"}
    salon_key = {"provider": "openai", "key": "sk-test-salon-key-000-SALN"}
    saved = client.post("/v1/credentials", headers=cafe, json=cafe_key).json()

    assert client.get("/v1/credentials", headers=salon).json() == []
    assert client.delete(f"/v1/credentials/{saved['id']}", headers=salon).status_code == 404
    client.post("/v1/credentials", headers=salon, json=salon_key)
    assert client.get("/v1/credentials", headers=cafe).json() == [saved]


def test_login_is_required(client: TestClient) -> None:
    assert client.get("/v1/credentials").status_code == 401
    body = {"provider": "openai", "key": "sk-test-valid-looking-key"}
    assert client.post("/v1/credentials", json=body).status_code == 401
