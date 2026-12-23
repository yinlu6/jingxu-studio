"""Exercise native providers through the local API, without sending paid requests."""

import pytest

from .helpers import run_job, save


@pytest.fixture
def cloud(client, studio, monkeypatch):
    home = client.get("/api/home").json()
    settings = home["slots"]
    for slot, preset in home["cloud"].items():
        settings[slot].update(
            provider=preset["provider"],
            model=preset["models"][0],
            url=preset["url"],
            env=preset["env"],
        )
    monkeypatch.setenv(studio.CLOUD_ENV, "fixture-only")
    result = client.post("/api/models", json=settings)
    result.raise_for_status()
    assert "fixture-only" not in studio.CFG.read_text()
    return result.json()


@pytest.mark.parametrize("slot", ["image", "video", "speech"])
@pytest.mark.parametrize(
    "field,value",
    [
        ("url", "https://untrusted.invalid/generate"),
        ("env", "JX_DATA"),
        ("model", "unsupported"),
        ("provider", "wrong"),
    ],
)
def test_native_config_is_constrained(client, cloud, slot, field, value):
    previous = client.get("/api/home").json()["slots"]
    cloud[slot][field] = value
    assert client.post("/api/models", json=cloud).status_code == 422
    assert client.get("/api/home").json()["slots"] == previous


def test_qwen_preview_is_explicit_and_ephemeral(client, cloud, studio, monkeypatch):
    from core import MEDIA

    before = set(MEDIA.iterdir())
    calls = []

    def preview(*args, url):
        calls.append((args, url))
        return b"fixture"

    monkeypatch.setattr(studio.speech, "synthesize", preview)
    req = dict(text="你回来了。", voice="xunanchuan_v3.1", instructions="如释重负")
    route = "/api/voice-preview"
    assert client.post(route, json=req).status_code == 409
    req.update(expected=cloud["speech"])
    assert client.post(route, json=req).status_code == 422
    req["confirmed"] = True
    response = client.post(route, json=req)
    assert response.content == b"fixture" and response.headers["content-type"] == "audio/wav"
    assert calls == [
        (
            (
                req["text"],
                req["voice"],
                req["instructions"],
                cloud["speech"]["model"],
                "fixture-only",
            ),
            cloud["speech"]["url"],
        )
    ]
    assert set(MEDIA.iterdir()) == before


def test_video_confirmation_and_local_validation(client, studio, project, cloud, monkeypatch):
    target = project["shots"][0]
    body = dict(
        pid=project["id"], rev=project["rev"], kind="model", slot="video", shot=target["id"]
    )
    monkeypatch.setattr(studio.queue, "submit", lambda *_: pytest.fail("queued without consent"))
    assert client.post("/api/jobs", json=body).status_code == 409
    body.update(expected=cloud["video"])
    assert client.post("/api/jobs", json=body).status_code == 422
    body["confirmed"] = True
    target["wanAudio"] = True
    save(client, project)
    body["rev"] = project["rev"]
    assert "确认上传" in client.post("/api/jobs", json=body).json()["detail"]
    body["confirmAudio"] = True
    assert "配音" in client.post("/api/jobs", json=body).json()["detail"]
    monkeypatch.delenv(studio.CLOUD_ENV)
    assert studio.CLOUD_ENV in client.post("/api/jobs", json=body).json()["detail"]


def test_wan_keeps_existing_sound_local(client, studio, project, cloud, monkeypatch):
    from core import local
    from render import info

    target = project["shots"][0]
    target.update(strategy="本地动画", trim=0.5, duration=1.5)
    save(client, project)

    def video(p, shot, model, token, report, check_media, *, url):
        assert token == "fixture-only" and url == cloud["video"]["url"]
        assert shot == target and p["rev"] == project["rev"]
        return {"outputs": {shot["id"]: {"kind": "video", "url": "/sample/02.mp4"}}, "model": model}

    monkeypatch.setattr(studio.wan, "generate", video)
    result = run_job(
        client,
        project,
        "model",
        slot="video",
        shot=target["id"],
        confirmed=True,
        expected=cloud["video"],
    )["result"]
    assert result["provider"] == "wan"
    assert info(local(result["originalSound"]))["seconds"] == pytest.approx(1.5, abs=0.02)
    assert client.get("/api/project/" + project["id"]).json() == project


def test_drama_defaults_and_legacy_projects(client):
    result = client.post(
        "/api/create", json={"name": "夜车", "ratio": "9:16", "story": "苏姐：走吧。"}
    )
    result.raise_for_status()
    data = result.json()
    assert data["ratio"] == "9:16" and data["normalizeVoice"] and data["duckMusic"]
    assert data["shots"][0]["dialogue"] == "走吧。" and not data["shots"][0]["prompt"]
    del data["normalizeVoice"], data["duckMusic"]
    save(client, data)
    for key in ("normalizeVoice", "duckMusic"):
        invalid = dict(data, **{key: "false"})
        assert client.post("/api/save", json={"project": invalid}).status_code == 422
    assert client.post("/api/create", json={"name": "夜车", "ratio": "bad"}).status_code == 422


def test_ephemeral_key_is_not_in_settings_or_project(client, studio, cloud, monkeypatch):
    monkeypatch.delenv(studio.CLOUD_ENV)
    monkeypatch.setattr(studio, "session_token", "terminal-only-token")
    home = client.get("/api/home")
    assert home.json()["keyPresent"] and "terminal-only-token" not in home.text
    assert "terminal-only-token" not in studio.CFG.read_text(encoding="utf-8")
    assert (
        studio.cloud_token("video", cloud["video"], {"expected": cloud["video"], "confirmed": True})
        == "terminal-only-token"
    )


def test_match_cut_uses_trimmed_video_not_old_reference(client, studio, project):
    from core import local

    first, second = project["shots"][:2]
    first.update(trim=0.5, duration=0.75)
    save(client, project)
    body = dict(pid=project["id"], rev=project["rev"], shot=second["id"])
    route = "/api/previous-frame"
    assert client.post(route, json=dict(body, shot=first["id"])).status_code == 422
    result = client.post(route, json=body)
    result.raise_for_status()
    assert result.json()["kind"] == "image"
    # Last frame in [0.5, 1.25) is source frame 29.
    reference = studio.MEDIA / "expected.jpg"
    studio.render.ff(
        studio.render.input_file(local(first["video"]))
        + ["-vf", "select='eq(n,29)'", "-frames:v", "1", "-q:v", "2", reference]
    )
    assert local(result.json()["url"]).read_bytes() == reference.read_bytes()
    assert client.get("/api/project/" + project["id"]).json() == project
    first["duration"] = 12
    save(client, project)
    assert client.post(route, json=body).status_code == 409
    assert client.post(route, json=dict(body, rev=project["rev"])).status_code == 422


def test_native_image_validation_and_adoption(client, studio, cloud, monkeypatch):
    calls = []

    def generate(p, shot, model, token, report, check_media, *, url):
        calls.append((shot["description"], model, token, url))
        output = dict(kind="image", url="/sample/02.jpg")
        return {"outputs": {shot["id"]: output}, "model": model}

    monkeypatch.setattr(studio.first_frame, "generate", generate)
    p = client.post(
        "/api/create",
        json=dict(name="雨夜", story="她拉开车门。｜小雨：等等！", mode="storyboard", ratio="9:16"),
    ).json()
    s = p["shots"][0]
    request = dict(pid=p["id"], rev=p["rev"], kind="model", slot="image", shot=s["id"])
    assert client.post("/api/jobs", json=request).status_code == 409
    request["expected"] = cloud["image"]
    assert client.post("/api/jobs", json=request).status_code == 422
    request["confirmed"] = True
    assert client.post("/api/jobs", json={**request, "role": "other"}).status_code == 422
    assert client.post("/api/jobs", json={**request, "shot": "other"}).status_code == 422
    assert not calls
    result = run_job(
        client, p, "model", slot="image", shot=s["id"], confirmed=True, expected=cloud["image"]
    )["result"]
    assert calls == [
        ("她拉开车门。", cloud["image"]["model"], "fixture-only", cloud["image"]["url"])
    ]
    assert result["provider"] == "qwen_image"
    assert client.get("/api/project/" + p["id"]).json() == p
    s["image"] = result["outputs"][s["id"]]["url"]
    save(client, p)
    assert client.get("/api/project/" + p["id"]).json()["shots"][0]["image"] == "/sample/02.jpg"


def test_script_flow_keeps_visual_and_dialogue_separate(client):
    lines = [
        "街灯亮了。",
        "她抬起手。｜小雨：“嗨！你也在？”",
        "他微微点头 | 远: 好久不见。",
        "旁白：天黑了。",
    ]
    data = dict(name="雨", story="\n\n".join(lines), mode="storyboard", ratio="9:16")
    p = client.post("/api/create", json=data).json()
    assert p["style"] and p["story"] == data["story"]
    assert [s["sourceText"] for s in p["shots"]] == lines
    a, b, c, d = p["shots"]
    assert a["description"] == lines[0] and not a["speaker"] and not a["dialogue"]
    assert (b["description"], b["speaker"], b["dialogue"]) == ("她抬起手。", "小雨", "嗨！你也在？")
    assert (c["description"], c["speaker"], c["dialogue"]) == ("他微微点头", "远", "好久不见。")
    assert d["dialogue"] == "天黑了。" and "天黑了" not in d["description"] + d["prompt"]
    assert client.post("/api/create", json={**data, "story": "\n "}).status_code == 422


def test_simple_guides(client):
    html = client.get("/api/guide/optimize").text
    for label in ["剧本", "画面", "配音", "动作", "成片"]:
        assert f"<h2>优化{label}</h2>" in html
    assert "图片模型训练" not in html
    assert "校对读音" in html and "调节奏" in html
    assert "用样片体验" in client.get("/api/guide/guide").text
    assert "专业编辑器" in client.get("/api/guide/advanced").text
    assert client.get("/api/guide/missing").status_code == 404
