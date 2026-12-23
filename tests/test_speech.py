"""Offline protocol checks for memory-only Qwen previews."""

import base64
import io
import json
import wave

import httpx
import pytest

import speech

VOICE = "xunanchuan_v3.1"


def event(pcm=b"", finished=False):
    output = {
        "audio": {"data": base64.b64encode(pcm).decode(), "url": "https://unused.invalid"},
        "finish_reason": "stop" if finished else "null",
    }
    return "event:result\ndata:" + json.dumps({"output": output}) + "\n\n"


@pytest.fixture
def preview(client, studio, monkeypatch):
    monkeypatch.setenv(studio.CLOUD_ENV, "test-token")
    slots = client.get("/api/home").json()["slots"]
    slots["speech"].update(
        provider="qwen", model=speech.MODEL, env=studio.CLOUD_ENV, url=speech.URL
    )
    response = client.post("/api/models", json=slots)
    response.raise_for_status()
    cfg = response.json()["speech"]
    return dict(
        text="你真的来了？", voice=VOICE, instructions="轻声问。", expected=cfg, confirmed=True
    )


def test_takes_are_in_memory_until_adopted(client, preview, monkeypatch, studio):
    before = set(studio.MEDIA.iterdir())
    calls = []
    pcm = b"\x12\x34" * 2400

    def handle(_transport, request):
        calls.append(request)
        return httpx.Response(
            200, text=event() + event(pcm[:500]) + event(pcm[500:]) + event(finished=True)
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    response = client.post("/api/voice-preview", json=preview)
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.headers["cache-control"] == "no-store"
    assert set(studio.MEDIA.iterdir()) == before
    (request,) = calls
    assert request.method == "POST" and str(request.url) == speech.URL
    assert request.headers["Authorization"] == "Bearer test-token"
    assert request.headers["X-DashScope-SSE"] == "enable"
    assert json.loads(request.content) == {
        "model": speech.MODEL,
        "input": {
            "text": preview["text"],
            "voice": VOICE,
            "instruction": preview["instructions"],
            "format": "pcm",
            "sample_rate": 24000,
        },
    }
    with wave.open(io.BytesIO(response.content)) as wav:
        assert wav.getparams()[:4] == (1, 2, 24000, 2400)
        assert wav.readframes(2400) == pcm
    stored = client.post("/api/upload", files={"file": ("voice.wav", response.content)})
    stored.raise_for_status()
    assert stored.json()["kind"] == "audio" and stored.json()["seconds"] == 0.1


@pytest.mark.parametrize(
    "change,status",
    [
        ({"text": "  "}, 422),
        ({"text": "字" * 201}, 422),
        ({"voice": "anmingyuan_v3.1"}, 422),  # Flash-only voice with Plus
        ({"instructions": "慢" * 101}, 422),
        ({"confirmed": False}, 422),
        ({"expected": {}}, 409),
    ],
)
def test_invalid_request_before_submission(client, preview, monkeypatch, change, status):
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda *_: pytest.fail("sent"))
    assert client.post("/api/voice-preview", json={**preview, **change}).status_code == status


@pytest.mark.parametrize(
    "status,body",
    [
        (200, event(b"\x01\x01")),  # stop event missing
        (200, event(b"\x01", True)),
        (200, event(bytes(200), True)),
        (200, 'data:{"output":{"audio":{"data":"%"}}}'),
        (200, 'data:{"message":"sensitive"}'),
        (401, "sensitive"),
        (429, "sensitive"),
    ],
)
def test_invalid_audio_or_remote_error(monkeypatch, status, body):
    monkeypatch.setattr(
        httpx.HTTPTransport, "handle_request", lambda *_: httpx.Response(status, text=body)
    )
    with pytest.raises(ValueError) as exc:
        speech.synthesize("测试", VOICE, "", speech.MODEL, "sensitive")
    assert "sensitive" not in str(exc.value)


def test_flash_supports_workspace_endpoint(monkeypatch):
    url = "https://ws-123.cn-beijing.maas.aliyuncs.com" + speech.PATH
    assert speech.valid_url(url)
    assert not speech.valid_url(
        "https://ws-123.cn-beijing.maas.aliyuncs.com.bad.invalid" + speech.PATH
    )
    assert not speech.valid_url(speech.URL + "?token=123")

    def handle(_transport, request):
        assert str(request.url) == url
        assert "instruction" not in json.loads(request.content)["input"]
        return httpx.Response(200, text=event(b"\x11\x11", True))

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    speech.synthesize("测试", "anmingyuan_v3.1", "", speech.MODELS[1], "token", url=url)
