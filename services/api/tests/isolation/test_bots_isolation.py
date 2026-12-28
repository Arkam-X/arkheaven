import pytest
from conftest import login
from fastapi.testclient import TestClient

pytestmark = pytest.mark.usefixtures("signing_key", "database")


def test_owner_cannot_reach_another_owners_bot(client: TestClient) -> None:
    cafe, salon = login(), login()
    body = {"name": "Cafe", "template": "cafe"}
    bot = client.post("/v1/bots", headers=cafe, json=body).json()
    url = f"/v1/bots/{bot['id']}"

    assert client.get("/v1/bots", headers=salon).json() == []
    assert client.get(url, headers=salon).status_code == 404
    assert client.patch(url, headers=salon, json={"name": "Hacked"}).status_code == 404
    assert client.delete(url, headers=salon).status_code == 404
    assert client.get(url, headers=cafe).json() == bot


@pytest.mark.parametrize("path", ["/v1/bots", "/v1/templates"])
def test_login_is_required(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 401
