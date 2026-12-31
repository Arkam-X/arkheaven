import asyncio
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from conftest import login
from fastapi.testclient import TestClient

from arkheaven.bots.service import create_bot
from arkheaven.bots.settings import BotSettings
from arkheaven.core.db import engine, tenant_session
from arkheaven.identity.limits import LimitReached
from arkheaven.identity.service import get_or_create_workspace

pytestmark = pytest.mark.usefixtures("signing_key", "database")


def create(client: TestClient, owner: dict[str, str], template: str = "cafe") -> dict[str, Any]:
    body = {"name": "Chai Junction", "template": template}
    response = client.post("/v1/bots", headers=owner, json=body)
    assert response.status_code == 201, response.text
    bot: dict[str, Any] = response.json()
    return bot


def test_every_template_fills_in_a_bot(client: TestClient) -> None:
    templates = client.get("/v1/templates", headers=login()).json()
    assert [t["id"] for t in templates] == ["cafe", "clinic", "salon", "shop", "services"]

    for template in templates:
        settings = create(client, login(), template["id"])["settings"]
        filled_in = {"name": "Chai Junction", "alert_email": "owner@example.com"}
        assert settings == {**template["settings"], **filled_in}


def test_clinic_template_refuses_medical_advice(client: TestClient) -> None:
    instructions = create(client, login(), "clinic")["settings"]["instructions"]
    assert "Never give medical advice" in instructions


def test_unknown_template(client: TestClient) -> None:
    body = {"name": "X", "template": "bank"}
    assert client.post("/v1/bots", headers=login(), json=body).status_code == 404


def test_blank_name_is_refused(client: TestClient) -> None:
    body = {"name": "  ", "template": "cafe"}
    assert client.post("/v1/bots", headers=login(), json=body).status_code == 422


def test_edit_changes_only_what_was_sent(client: TestClient) -> None:
    owner = login()
    bot = create(client, owner)
    url = f"/v1/bots/{bot['id']}"
    changes = {
        "tone": "short",
        "model": {"provider": "gemini", "id": "gemini-3.5-flash-lite"},
        "allowed_domains": ["https://www.ChaiJunction.in:8080/menu"],
    }
    edited = client.patch(url, headers=owner, json=changes).json()

    expected = {**changes, "allowed_domains": ["www.chaijunction.in"]}
    assert edited["settings"] == {**bot["settings"], **expected}
    assert client.get(url, headers=owner).json() == edited
    assert client.get("/v1/bots", headers=owner).json() == [edited]


@pytest.mark.parametrize(
    "changes",
    [
        {"name": "  "},
        {"tone": "rude"},
        {"colour": "red; background: url(x)"},
        {"languages": []},
        {"alert_email": "not-an-email"},
        {"model": {"provider": "openai", "id": "made-up"}},
        {"allowed_domains": ["example.com; script-src *"]},
        {"allowed_domains": ["*"]},
        {"instructions": "x" * 4001},
        {"public_id": "chosen-by-me"},
    ],
)
def test_bad_settings_are_refused(client: TestClient, changes: dict[str, object]) -> None:
    owner = login()
    bot = create(client, owner)
    response = client.patch(f"/v1/bots/{bot['id']}", headers=owner, json=changes)

    assert response.status_code == 422
    assert client.get("/v1/bots", headers=owner).json() == [bot]


def test_bot_with_a_withdrawn_model_still_loads(
    client: TestClient, admin: psycopg.Connection
) -> None:
    owner = login()
    bot = create(client, owner)
    old = '{"model": {"provider": "openai", "id": "retired"}}'
    admin.execute(
        "update app.bots set draft_config = draft_config || %s::jsonb where id = %s",
        [old, bot["id"]],
    )
    loaded = client.get(f"/v1/bots/{bot['id']}", headers=owner)
    assert loaded.json()["settings"]["model"]["id"] == "retired"


def test_deleting_a_bot_frees_the_slot(client: TestClient) -> None:
    owner = login()
    url = f"/v1/bots/{create(client, owner)['id']}"

    assert client.delete(url, headers=owner).status_code == 204
    assert client.get(url, headers=owner).status_code == 404
    create(client, owner)


def test_bot_limit_comes_from_entitlements(client: TestClient, admin: psycopg.Connection) -> None:
    owner = login()
    create(client, owner)
    body = {"name": "Second", "template": "shop"}
    refused = client.post("/v1/bots", headers=owner, json=body)
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "limit_reached"

    workspace = client.get("/v1/me", headers=owner).json()["workspace"]["id"]
    admin.execute(
        """update app.tenants set entitlements = '{"max_bots": 2}' where id = %s""", [workspace]
    )
    assert client.post("/v1/bots", headers=owner, json=body).status_code == 201
    assert client.post("/v1/bots", headers=owner, json=body).status_code == 403


@pytest.mark.anyio
async def test_limit_holds_for_simultaneous_requests() -> None:
    tenant_id: UUID = await get_or_create_workspace(uuid4())

    async def attempt() -> bool:
        try:
            async with tenant_session(tenant_id) as session:
                await create_bot(session, tenant_id, BotSettings())
            return True
        except LimitReached:
            return False

    results = await asyncio.gather(*(attempt() for _ in range(8)))
    await engine.dispose()
    assert results.count(True) == 1
