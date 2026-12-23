"""Exercise DashScope requests offline, with real FFmpeg validation and local media."""

import base64
import io
import json
import wave

import httpx
import pytest

from .helpers import run_job, save

VIDEO = "https://dashscope-result-bj.oss-cn-beijing.aliyuncs.com/out.mp4?Signature=private"
UPLOAD = "https://dashscope-file-test.oss-cn-beijing.aliyuncs.com"
SPACE = "https://ws-test.cn-beijing.maas.aliyuncs.com"


@pytest.fixture
def provider(studio, monkeypatch):
    import wan

    requests, replies = [], []

    def handle(self, request):
        request.read()
        requests.append(request)
        response = replies.pop(0)
        return (
            response if isinstance(response, httpx.Response) else httpx.Response(200, json=response)
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    monkeypatch.setattr(wan, "sleep", lambda seconds: None)
    return wan, requests, replies


def sequence(studio):
    return [
        {"output": {"task_id": "test-task", "task_status": "PENDING"}},
        {"output": {"task_status": "SUCCEEDED", "video_url": VIDEO}},
        httpx.Response(200, content=studio.local("/sample/01.mp4").read_bytes()),
    ]


def test_wan_returns_a_candidate_without_sending_other_media(studio, project, provider):
    wan, requests, replies = provider
    s = project["shots"][0]
    project["style"] = "水墨"
    s.update(prompt="停在树下", blocking="由远而近", strategy="本地动画", seed="0")
    replies.extend(sequence(studio))
    replies[1:1] = [httpx.Response(429), {"output": {"task_status": "RUNNING"}}]
    logs = []
    result = wan.generate(
        project, s, wan.MODEL, "token", logs.append, studio.check_media, url=SPACE + wan.PATH
    )
    post, *polls, download = requests
    assert post.method == "POST" and str(post.url) == SPACE + wan.PATH
    assert post.headers["X-DashScope-Async"] == "enable"
    assert "X-DashScope-OssResourceResolve" not in post.headers
    body = json.loads(post.content)
    assert body["model"] == "wan2.6-i2v-flash"
    assert body["parameters"] == {
        "audio": False,
        "duration": 5,
        "resolution": "720P",
        "seed": 0,
        "prompt_extend": True,
        "shot_type": "single",
    }
    inp = body["input"]
    assert set(inp) == {"prompt", "img_url", "negative_prompt"}
    for detail in (s["description"], s["camera"], s["prompt"], s["blocking"], project["style"]):
        assert detail in inp["prompt"]
    kind, b64 = inp["img_url"].split(",")
    assert kind == "data:image/jpeg;base64"
    assert base64.b64decode(b64) == studio.local(s["image"]).read_bytes()
    assert len(polls) == 3
    assert all(str(req.url) == SPACE + "/api/v1/tasks/test-task" for req in polls)
    assert all(r.headers["Authorization"] == "Bearer token" for r in [post, *polls])
    assert str(download.url) == VIDEO and "Authorization" not in download.headers
    assert "private" not in str(logs) + str(result)
    output = result["outputs"][s["id"]]
    assert output["kind"] == "video" and studio.local(output["image"]).is_file()
    assert s["video"] == "/sample/01.mp4" and output["url"] != s["video"]


@pytest.mark.parametrize("lead", [0, 0.25])
def test_wan_uses_only_opted_in_audio_and_pads_short_lines(
    studio, client, project, provider, monkeypatch, lead
):
    wan, requests, replies = provider
    monkeypatch.setenv(studio.CLOUD_ENV, "token")
    slots = client.get("/api/home").json()["slots"]
    slots["video"].update(provider="wan", url=wan.URL, env=studio.CLOUD_ENV, model=wan.MODEL)
    client.post("/api/models", json=slots).raise_for_status()
    s = project["shots"][0]
    studio.render.ff(
        ["-f", "lavfi", "-i", "sine=frequency=880:duration=0.5", studio.MEDIA / "short.wav"]
    )
    s.update(audio="/media/short.wav", duration=1.25, voiceLead=lead, voiceTail=0.5)
    assert wan.validate(project, s, wan.MODEL)[2]["duration"] == 2
    s["wanAudio"] = True
    save(client, project)
    policy = dict(
        upload_dir="temp/voice",
        oss_access_key_id="oss",
        signature="sig",
        policy="policy",
        upload_host=UPLOAD,
    )
    replies.extend([{"data": policy}, httpx.Response(200), *sequence(studio)])
    job = run_job(
        client,
        project,
        "model",
        shot=s["id"],
        slot="video",
        expected=slots["video"],
        confirmed=True,
        confirmAudio=True,
    )
    assert job["result"]["provider"] == "wan"
    assert "private" not in str(job)
    assert client.get("/api/project/" + project["id"]).json() == project
    get, upload, post, poll, download = requests
    assert get.url.path == "/api/v1/uploads"
    assert get.url.params["action"] == "getPolicy" and get.url.params["model"] == wan.MODEL
    assert get.headers["Authorization"] == "Bearer token"
    assert upload.url.host == httpx.URL(UPLOAD).host and "Authorization" not in upload.headers
    with wave.open(io.BytesIO(upload.content[upload.content.index(b"RIFF") :])) as wav:
        assert wav.getnchannels() == 1 and wav.getnframes() == wav.getframerate() * 3
        if lead:
            assert not any(wav.readframes(5700))
        assert any(wav.readframes(24000)) and not any(wav.readframes(48000))
    assert post.headers["X-DashScope-OssResourceResolve"] == "enable"
    body = json.loads(post.content)
    assert body["parameters"]["audio"] is True and body["parameters"]["duration"] == 3
    audio = body["input"]["audio_url"]
    assert audio.startswith("oss://temp/voice/") and audio[6:].encode() in upload.content


@pytest.mark.parametrize(
    "changes",
    [
        {"image": ""},
        {"duration": 15.01},
        {"wanAudio": True},
        {"wanAudio": "true"},
        {"strategy": "首尾帧"},
        {"seed": "2147483648"},
        {"prompt": "字" * 1500},
        {"description": "", "prompt": ""},
    ],
)
def test_invalid_input_never_creates_task(studio, project, provider, changes):
    wan, requests, _ = provider
    s = {**project["shots"][0], **changes}
    with pytest.raises(ValueError):
        wan.generate(project, s, wan.MODEL, "token", lambda x: None, studio.check_media)
    assert not requests
    assert not wan.valid_url(wan.URL + "?extra=1")
    assert not wan.valid_url(SPACE + ".invalid" + wan.PATH)


def test_rejects_too_small_frames_before_upload(studio, project, provider):
    wan, requests, _ = provider
    studio.render.ff(
        ["-f", "lavfi", "-i", "color=s=128x128", "-frames:v", 1, studio.MEDIA / "small.jpg"]
    )
    s = dict(project["shots"][0], image="/media/small.jpg")
    with pytest.raises(ValueError, match="240"):
        wan.generate(project, s, wan.MODEL, "token", lambda _: None, studio.check_media)
    assert not requests


def test_overlong_dub_or_untrusted_storage_never_receives_audio(studio, project, provider):
    wan, requests, replies = provider
    target = project["shots"][0]
    studio.render.ff(
        ["-f", "lavfi", "-i", "sine=frequency=880:duration=1.02", studio.MEDIA / "line.wav"]
    )
    target.update(audio="/media/line.wav", duration=1, wanAudio=True)
    with pytest.raises(ValueError, match="超过镜长"):
        wan.generate(project, target, wan.MODEL, "token", lambda _: None, studio.check_media)
    assert not requests
    target.update(duration=2, voiceLead=0.6, voiceTail=0.5)
    with pytest.raises(ValueError, match="超过镜长.*留白"):
        wan.generate(project, target, wan.MODEL, "token", lambda _: None, studio.check_media)
    assert not requests
    target.update(voiceLead=0.2, voiceTail=0.3)
    replies.append(
        {
            "data": dict(
                upload_dir="temp/voice",
                oss_access_key_id="oss",
                signature="sig",
                policy="policy",
                upload_host="https://untrusted.invalid",
            )
        }
    )
    with pytest.raises(ValueError, match="存储地址"):
        wan.generate(project, target, wan.MODEL, "token", lambda _: None, studio.check_media)
    assert len(requests) == 1 and requests[0].method == "GET"


@pytest.mark.parametrize(
    "case", ["key", "id", "failed", "host", "redirect", "large", "decode", "short", "timeout"]
)
def test_failed_task_does_not_leak_signed_url_or_partial_files(
    studio, project, provider, monkeypatch, case
):
    wan, requests, replies = provider
    s = project["shots"][0]
    replies.extend(sequence(studio))
    if case == "key":
        replies[0] = httpx.Response(401, text="private")
    elif case == "id":
        replies[0]["output"]["task_id"] = "../private"
    elif case == "failed":
        replies[1] = {"output": {"task_status": "FAILED", "message": "private"}}
    elif case == "host":
        replies[1]["output"]["video_url"] = "https://127.0.0.1/private"
    elif case == "redirect":
        replies[2] = httpx.Response(302, headers={"location": "https://localhost/private"})
    elif case == "large":
        monkeypatch.setattr(wan, "MAX_VIDEO", 10)
    elif case == "decode":
        replies[2] = httpx.Response(200, content=b"invalid video")
    elif case == "short":
        s["duration"] = 12
    elif case == "timeout":
        monkeypatch.setattr(wan, "monotonic", iter([0, 1201]).__next__)
    before = set(studio.MEDIA.iterdir())
    with pytest.raises(ValueError) as exc:
        wan.generate(project, s, wan.MODEL, "token", lambda x: None, studio.check_media)
    assert "private" not in str(exc.value)
    assert len([r for r in requests if r.method == "POST"]) == 1
    assert set(studio.MEDIA.iterdir()) == before
