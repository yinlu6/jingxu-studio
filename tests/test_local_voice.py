"""The preview is memory-only until the standard media upload endpoint is used."""

import json
import os
import subprocess
from io import BytesIO
from wave import open as wav_open

import pytest


@pytest.mark.parametrize(
    "payload",
    [
        {"voice": "male", "text": ""},
        {"voice": "female", "text": "字" * 201},
        {"voice": "male", "text": "\0"},
        {"voice": "../no-such-path", "text": "台词"},
        {"voice": "calm", "text": "台词", "rate": 2},
    ],
)
def test_invalid_voice_request_does_not_spawn(client, monkeypatch, payload):
    def refuse(*args, **kwargs):
        pytest.fail("Unexpected process launch")

    monkeypatch.setattr(subprocess, "run", refuse)
    assert client.post("/api/local-voice", json=payload).status_code == 422


@pytest.mark.skipif(os.name != "nt", reason="Windows-only bridge")
def test_preview_is_in_memory_and_passes_text_as_data(client, monkeypatch, studio):
    before = set(studio.MEDIA.iterdir())
    dialogue = "测试。\n<voice> $name ; 引号 ' \""
    capture = BytesIO()
    with wav_open(capture, "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "PCM"))
        stream.writeframes(bytes(6400) + b"\x00\x01" * 1000 + bytes(6400))

    def fake(args, **kw):
        assert args[-1].endswith("voice.ps1")
        assert not kw.get("shell")
        assert all("$name" not in value for value in args)
        assert "$name" in json.loads(kw["input"])["text"]
        return subprocess.CompletedProcess(args, 0, stdout=capture.getvalue())

    monkeypatch.setattr(subprocess, "run", fake)
    response = client.post("/api/local-voice", json={"voice": "male", "text": dialogue})
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.headers["cache-control"] == "no-store"
    assert set(studio.MEDIA.iterdir()) == before
    with wav_open(BytesIO(response.content)) as stream:
        assert 1000 < stream.getnframes() < 7400
