"""Keep the database, generated files and API settings out of the user's workspace."""

from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def studio():
    # The backend resolves JX_DATA at import time. Set it before importing any
    # application module, even when a developer already uses a custom location.
    with (
        TemporaryDirectory(prefix="jingxu-") as folder,
        pytest.MonkeyPatch.context() as env,
    ):
        env.setenv("JX_DATA", folder)
        env.setenv("JX_PORT", "18765")
        env.syspath_prepend(str(Path(__file__).resolve().parents[1]))
        import core
        import server

        assert core.DATA.samefile(folder)
        core.setup()
        try:
            yield server
        finally:
            server.queue.shutdown(wait=True)


@pytest.fixture
def client(studio, tmp_path, monkeypatch):
    # Isolate per-test configurations even when pytest changes collection order.
    monkeypatch.setattr(studio, "CFG", tmp_path / "models.json")
    with TestClient(
        studio.app,
        base_url="http://127.0.0.1:18765",
        headers={"X-Jingxu": "1", "Origin": "http://127.0.0.1:18765"},
    ) as client:
        yield client


@pytest.fixture
def project(client):
    response = client.post("/api/create", json={"sample": True})
    response.raise_for_status()
    return response.json()
