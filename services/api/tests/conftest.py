import asyncio
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from arkheaven.main import app


@pytest.fixture
def client() -> Iterator[TestClient]:
    # psycopg cannot use the default event loop on Windows.
    options = {"loop_factory": asyncio.SelectorEventLoop}
    with TestClient(app, raise_server_exceptions=False, backend_options=options) as client:
        yield client
