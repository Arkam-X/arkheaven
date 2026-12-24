from collections.abc import Iterator

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from arkheaven.core.errors import NotFound
from arkheaven.main import app

router = APIRouter()


@router.get("/test/missing")
async def missing() -> None:
    raise NotFound("bot")


@router.get("/test/crash")
async def crash() -> None:
    raise RuntimeError("secret detail")


@router.get("/test/number/{value}")
async def number(value: int) -> int:
    return value


@pytest.fixture(autouse=True)
def test_routes() -> Iterator[None]:
    before = list(app.router.routes)
    app.include_router(router)
    yield
    app.router.routes[:] = before


@pytest.mark.parametrize(
    ("path", "status", "code"),
    [
        ("/test/missing", 404, "not_found"),
        ("/test/crash", 500, "internal_error"),
        ("/test/number/my-secret", 422, "invalid_request"),
        ("/no-such-page", 404, "not_found"),
    ],
)
def test_error_shape(client: TestClient, path: str, status: int, code: str) -> None:
    response = client.get(path)

    error = response.json()["error"]
    assert response.status_code == status
    assert error["code"] == code
    assert error["request_id"] == response.headers["X-Request-ID"]
    assert "secret" not in response.text
