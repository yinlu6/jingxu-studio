"""Real Jingxu jobs and FFmpeg, simulated ComfyUI queue. No model or GPU required."""

import base64
import json
import re

import httpx
import pytest
from fastapi.testclient import TestClient

from .helpers import run_job, save


@pytest.fixture
def adapter(studio):
    import comfy_motion

    return comfy_motion


@pytest.fixture
def graph():
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": "first.png"}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": "old prompt"}},
        "3": {
            "class_type": "WanImageToVideo",
            "inputs": {"width": 320, "height": 176, "length": 81, "start_image": ["1", 0]},
        },
        "4": {"class_type": "CreateVideo", "inputs": {"fps": 16}},
        "5": {"class_type": "SaveVideo", "inputs": {"video": ["4", 0]}},
        "6": {"class_type": "KSampler", "inputs": {"seed": 42}},
    }


@pytest.fixture
def bindings():
    return dict(
        first="1.image",
        prompt="2.text",
        width="3.width",
        height="3.height",
        frames="3.length",
        fps="4.fps",
        output="5",
        seed="6.seed",
    )


@pytest.fixture
def local_settings(client):
    cfg = client.get("/api/home").json()["slots"]
    cfg["video"].update(
        provider="custom", model="wan-local", url="http://127.0.0.1:18766/video", env=""
    )
    client.post("/api/models", json=cfg).raise_for_status()
    return cfg["video"]


@pytest.mark.parametrize("both", [False, True])
def test_native_workflow_mapping(adapter, graph, tmp_path, both):
    graph["3"]["inputs"]["positive"] = ["2", 0]
    if both:
        graph["3"]["class_type"] = "WanFirstLastFrameToVideo"
        graph["3"]["inputs"]["end_image"] = ["7", 0]
        graph["7"] = {"class_type": "LoadImage", "inputs": {"image": "tail.png"}}
    path = tmp_path / "wan-api.json"
    path.write_text(json.dumps(graph), encoding="utf-8")
    recipe = adapter.Workflow.load(path)
    assert recipe.keys["prompt"] == ("2", "text")
    assert recipe.keys["first"] == ("1", "image")
    assert ("last" in recipe.keys) == both
    assert recipe.dimensions("9:16") == (176, 320)
    assert recipe.dimensions("1:1") == (176, 176)
    graph["8"] = graph["5"]
    with pytest.raises(ValueError, match="--map"):
        adapter.Workflow(graph)


@pytest.mark.parametrize(
    ("both", "mixed"), [(False, False), (True, False), (True, True), (False, True)]
)
def test_cut_frame_to_candidate(
    client,
    studio,
    project,
    adapter,
    local_settings,
    graph,
    bindings,
    monkeypatch,
    tmp_path,
    both,
    mixed,
):
    """Test both HTTP boundaries, including the clip returned to Jingxu's media checker."""
    second = project["shots"][1]
    prev = client.post(
        "/api/previous-frame", json=dict(pid=project["id"], rev=project["rev"], shot=second["id"])
    )
    prev.raise_for_status()
    second.update(
        image=prev.json()["url"],
        strategy="首尾帧" if both else "图生视频",
        duration=2.03,
        prompt="手臂抬起后停住",
        seed="0",
    )
    save(client, project)
    recipe = adapter.Workflow(graph, bindings)
    two_frames = adapter.Workflow(
        {**graph, "7": {"class_type": "LoadImage", "inputs": {"image": "tail.png"}}},
        dict(bindings, last="7.image"),
    )
    app = adapter.create_app(
        two_frames if both and not mixed else recipe, tail_workflow=two_frames if mixed else None
    )
    # Downsize the included sample to keep the offline test inexpensive.
    video = tmp_path / "local.mp4"
    studio.render.ff(
        studio.render.input_file(studio.local("/sample/03.mp4"))
        + ["-vf", "scale=320:176,setsar=1", "-t", "2.40", "-c:v", "libx264", video]
    )
    calls, uploads = [], []

    def dispatch(transport, request):
        body = request.read()
        assert request.url.host == "127.0.0.1"
        if request.url.port == 18766:
            assert request.url.path == "/video"
            with TestClient(app, base_url="http://127.0.0.1:18766") as bridge:
                res = bridge.post("/video", json=json.loads(body))
            return httpx.Response(res.status_code, json=res.json())
        assert request.url.port == 8188 and "Authorization" not in request.headers
        path = request.url.path
        calls.append(path)
        if path == "/upload/image":
            name = re.search(rb'filename="([^"]+)"', body)[1].decode()
            assert studio.local(second["image" if not uploads else "endImage"]).read_bytes() in body
            uploads.append(name)
            return httpx.Response(200, json={"name": name, "type": "input", "subfolder": ""})
        if path == "/prompt":
            wf = json.loads(body)["prompt"]
            assert wf["1"]["inputs"]["image"] == uploads[0]
            assert ("7" in wf) == both
            if both:
                assert wf["7"]["inputs"]["image"] == uploads[1]
            assert second["prompt"] in wf["2"]["inputs"]["text"]
            assert wf["3"]["inputs"]["length"] == 49
            assert wf["3"]["inputs"]["start_image"] == ["1", 0]
            assert wf["4"]["inputs"]["fps"] == 24 and wf["6"]["inputs"]["seed"] == 0
            return httpx.Response(200, json={"prompt_id": "t-42"})
        if path == "/history/t-42":
            if calls.count(path) == 1:
                return httpx.Response(200, json={})
            f = {"filename": "out.mp4", "type": "output", "subfolder": "video"}
            return httpx.Response(
                200,
                json={
                    "t-42": {
                        "status": {"status_str": "success", "completed": True},
                        "outputs": {"5": {"images": [f]}},
                    }
                },
            )
        assert path == "/view" and request.url.params["filename"] == "out.mp4"
        assert request.url.params["subfolder"] == "video"
        return httpx.Response(200, content=video.read_bytes())

    monkeypatch.setattr(adapter, "sleep", lambda _: None)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", dispatch)
    result = run_job(
        client, project, "model", slot="video", shot=second["id"], expected=local_settings
    )["result"]
    assert calls == ["/upload/image"] * (1 + both) + [
        "/prompt",
        "/history/t-42",
        "/history/t-42",
        "/view",
    ]
    assert graph["3"]["inputs"]["length"] == 81
    out = result["outputs"][second["id"]]
    assert out["kind"] == "video" and studio.local(out["image"]).exists()
    info = studio.render.info(studio.local(out["url"]))
    assert info["seconds"] == pytest.approx(49 / 24, abs=0.012)
    assert info["video"] and not info["audio"]
    assert client.get("/api/project/" + project["id"]).json() == project


@pytest.mark.parametrize(
    "reason", ["origin", "missing", "bad_pic", "tail", "oversize", "negative", "model"]
)
def test_reject_before_submit(adapter, studio, graph, bindings, monkeypatch, reason):
    monkeypatch.setattr(
        httpx.HTTPTransport, "handle_request", lambda *_: pytest.fail("already submitted")
    )
    app = adapter.create_app(adapter.Workflow(graph, bindings))
    shot = {"id": "x", "image": "f.jpg", "duration": 4, "prompt": "连续转头"}
    image = studio.local("/sample/01.jpg").read_bytes()
    args = {
        "schema": "jingxu/1",
        "operation": "video",
        "model": "wan-local",
        "ratio": "9:16",
        "shots": [shot],
        "files": {"f.jpg": base64.b64encode(image).decode()},
    }
    headers = {}
    if reason == "origin":
        headers["Origin"] = "http://example.org"
    elif reason == "missing":
        args["files"] = {}
    elif reason == "bad_pic":
        args["files"] = {"f.jpg": base64.b64encode(b"html").decode()}
    elif reason == "tail":
        shot["strategy"] = "首尾帧"
    elif reason == "oversize":
        shot["duration"] = 120
    elif reason == "negative":
        shot["duration"] = -1
    elif reason == "model":
        args["model"] = "wrong"
    with TestClient(app, base_url="http://127.0.0.1:18766") as bridge:
        response = bridge.post("/video", headers=headers, json=args)
    assert response.status_code == (403 if reason == "origin" else 422)


@pytest.mark.parametrize(
    ("filter_args", "reason"),
    [
        ("fps=16", "24 fps"),
        ("scale=256:144", "尺寸"),
        ("trim=duration=0.4", "不足"),
        ("trim=duration=0.5,tpad=stop_mode=clone:stop_duration=2", "冻结"),
        ("trim=end_frame=1,tpad=stop_mode=clone:stop_duration=2", "冻结"),
        ("fps=1,fps=24", "静止"),
    ],
)
def test_detect_unusable_output(studio, adapter, tmp_path, filter_args, reason):
    path = tmp_path / "bad.mp4"
    studio.render.ff(
        studio.render.input_file(studio.local("/sample/03.mp4"))
        + ["-vf", "scale=320:176," + filter_args, "-an", "-t", 3.25, "-c:v", "libx264", path]
    )
    with pytest.raises(ValueError, match=reason):
        adapter._check_video(
            path, tmp_path / "discard.mp4", dict(width=320, height=176, frames=49), 48
        )


@pytest.mark.parametrize("problem", ["wrong_node", "wire", "alias", "bad_size", "bad_id"])
def test_bad_mapping(adapter, graph, bindings, problem):
    if problem == "wrong_node":
        bindings["first"] = "888.image"
    elif problem == "wire":
        bindings["first"] = "3.start_image"
    elif problem == "alias":
        bindings["last"] = "1.image"
    elif problem == "bad_size":
        graph["3"]["inputs"]["width"] = 335
    else:
        bindings["output"] = 5
    with pytest.raises(ValueError):
        adapter.Workflow(graph, bindings)


@pytest.mark.parametrize("problem", ["error", "timeout", "outside", "no_mp4"])
def test_queue_failure(adapter, monkeypatch, problem):
    def result(request):
        assert request.method == "GET"
        if problem == "timeout":
            return httpx.Response(200, json={})
        item = dict(
            status=dict(status_str="error" if problem == "error" else "success", completed=True),
            outputs={
                "5": {
                    "videos": [
                        dict(
                            type="output",
                            subfolder="../private" if problem == "outside" else "video",
                            filename="preview.png" if problem == "no_mp4" else "movie.mp4",
                        )
                    ]
                }
            },
        )
        return httpx.Response(200, json={"key": item})

    clock = iter([1, 3])
    monkeypatch.setattr(adapter, "monotonic", lambda: next(clock))
    monkeypatch.setattr(adapter, "sleep", lambda _: None)
    with httpx.Client(
        base_url="http://127.0.0.1:8188", transport=httpx.MockTransport(result)
    ) as client:
        with pytest.raises(TimeoutError if problem == "timeout" else ValueError):
            adapter._poll(client, "key", "5", 2)


@pytest.mark.parametrize("trusted", [True, False])
def test_errors_are_local_and_limited(client, project, local_settings, monkeypatch, trusted):
    def fail(transport, request):
        return httpx.Response(
            422, json={"adapter": "jingxu-comfy/1" if trusted else "other", "detail": "尺寸不符"}
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", fail)
    job = run_job(
        client, project, "model", slot="video", shot=project["shots"][0]["id"], succeeds=False
    )
    assert ("尺寸不符" in job["descr"]) == trusted
