"""Verify the model protocol with an in-memory HTTP transport, offline."""

import base64
import json
import secrets
from io import BytesIO
from wave import open as wav_open

import httpx
import pytest

from .helpers import run_job, save


def wav_bytes():
    """A short PCM fixture for the speech transport. No voice model is loaded."""
    stream = BytesIO()
    with wav_open(stream, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(16000)
        sound.writeframes(bytes(3200))
    return stream.getvalue()


@pytest.fixture
def mock_service(client, studio, monkeypatch):
    """Intercept outbound HTTPX traffic, including calls from background jobs."""
    secret = secrets.token_hex(20)
    monkeypatch.setenv("JX_TEST_TOKEN", secret)
    settings = {
        slot: {
            "url": f"https://adapter.invalid/{slot}",
            "model": "fixture",
            "env": "JX_TEST_TOKEN",
        }
        for slot in studio.SLOTS
    }
    client.post("/api/models", json=settings).raise_for_status()
    assert secret not in studio.CFG.read_text(encoding="utf-8")

    calls = []
    response = {}

    def handle_request(transport, request):
        data = json.loads(request.content)
        assert request.headers["Authorization"] == "Bearer " + secret
        assert str(request.url) == settings[data["operation"]]["url"]
        calls.append(data)
        return httpx.Response(200, json=response)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle_request)
    return calls, response


@pytest.fixture
def grouped(client, project):
    first, second = project["shots"][:2]
    first["group"] = second["group"] = "intro"
    first["refs"] = [project["assets"][0]["id"]]
    save(client, project)
    return project


def media_output(shot, ext="mp4"):
    from core import local

    if ext == "wav":
        data = wav_bytes()
    else:
        data = local(shot["image" if ext == "jpg" else "video"]).read_bytes()
    return {
        "id": shot["id"],
        "ext": ext,
        "base64": base64.b64encode(data).decode("ascii"),
    }


@pytest.mark.parametrize(
    "slot", ["plan", "image", "video", "motion", "joint", "speech", "inspect", "repair"]
)
def test_model_protocol_preserves_saved_revision(client, grouped, mock_service, slot):
    from core import local

    calls, response = mock_service
    shots = grouped["shots"][: {"plan": 0, "joint": 2}.get(slot, 1)]
    if slot == "plan":
        response["shots"] = [{"description": grouped["shots"][0]["description"]}]
    elif slot in {"inspect", "repair"}:
        response["suggestion"] = "Fixture review"
    else:
        ext = {"image": "jpg", "speech": "wav"}.get(slot, "mp4")
        response["outputs"] = [media_output(s, ext) for s in shots]

    job = run_job(client, grouped, "model", slot=slot, shot=grouped["shots"][0]["id"])
    (request,) = calls
    assert request["schema"] == "jingxu/1"
    assert request["operation"] == slot
    assert request["model"] == "fixture"
    assert [s["id"] for s in request["shots"]] == [s["id"] for s in shots]
    expected = set()
    for shot in shots:
        if slot != "speech":
            expected.update([shot["image"], shot["endImage"]])
            expected.update(a["image"] for a in grouped["assets"] if a["id"] in shot["refs"])
        if slot in {"inspect", "repair"}:
            expected.add(shot["video"])
    assert request["files"].keys() == expected
    for path, encoded in request["files"].items():
        assert base64.b64decode(encoded, validate=True) == local(path).read_bytes()

    result = job["result"]
    assert result["slot"] == slot
    if slot == "plan":
        assert request["story"] == grouped["story"]
        assert result["shots"][0]["description"] == response["shots"][0]["description"]
    elif slot in {"inspect", "repair"}:
        assert result["suggestion"] == response["suggestion"]
    else:
        for output in response["outputs"]:
            path = result["outputs"][output["id"]]["url"]
            assert client.get(path).content == base64.b64decode(output["base64"])
    assert client.get(f"/api/project/{grouped['id']}").json() == grouped


@pytest.mark.parametrize("error", ["missing", "duplicate", "invalid_base64", "wrong_type"])
def test_partial_joint_output_rolls_back_all_files(client, grouped, mock_service, error):
    from core import MEDIA

    calls, response = mock_service
    first, second = map(media_output, grouped["shots"][:2])
    response["outputs"] = [first, second]
    if error == "missing":
        response["outputs"].pop()
    elif error == "duplicate":
        second["id"] = first["id"]
    elif error == "invalid_base64":
        second["base64"] = "invalid!"
    else:
        second["ext"] = "jpg"

    before = set(MEDIA.iterdir())
    run_job(client, grouped, "model", slot="joint", shot=first["id"], succeeds=False)
    assert len(calls) == 1
    assert set(MEDIA.iterdir()) == before


def test_training_remains_disabled_even_with_a_configured_endpoint(client, project, mock_service):
    calls, _ = mock_service
    body = {
        "kind": "model",
        "slot": "train",
        "pid": project["id"],
        "rev": project["rev"],
    }
    assert client.post("/api/jobs", json=body).status_code == 422
    assert not calls


def test_stale_browser_cannot_send_to_a_new_destination(client, project, mock_service):
    calls, _ = mock_service
    body = dict(
        kind="model",
        slot="plan",
        pid=project["id"],
        rev=project["rev"],
        expected={"url": "https://earlier.invalid/plan"},
    )
    assert client.post("/api/jobs", json=body).status_code == 409
    assert not calls


def test_queued_task_keeps_its_original_endpoint(
    client, studio, project, mock_service, monkeypatch
):
    calls, response = mock_service
    response["shots"] = [{"description": "Read the first shot"}]
    settings = client.get("/api/home").json()["slots"]
    pending = []
    monkeypatch.setattr(studio.queue, "submit", lambda f, *args: pending.append((f, args)))
    body = dict(
        kind="model", slot="plan", pid=project["id"], rev=project["rev"], expected=settings["plan"]
    )
    job = client.post("/api/jobs", json=body)
    job.raise_for_status()
    settings["plan"]["url"] = "https://changed.invalid/plan"
    client.post("/api/models", json=settings).raise_for_status()
    fn, args = pending.pop()
    fn(*args)
    assert len(calls) == 1
    latest = client.get(f"/api/jobs/{project['id']}").json()[0]
    assert latest["id"] == job.json()["id"] and latest["status"] == "完成"
