"""Offline requests against Jingxu and FFmpeg. Only the model endpoint is mocked."""

import base64
import json

import httpx
import pytest

from .helpers import save


@pytest.fixture
def seq(studio):
    import sequence

    return sequence


@pytest.fixture
def plan(client, project, seq):
    cfg = client.get("/api/home").json()["slots"]
    cfg["video"].update(provider="custom", model=seq.MODEL, url=seq.ADAPTER, env="")
    client.post("/api/models", json=cfg).raise_for_status()
    project["shots"] = project["shots"][:4]
    old, linked, cut, linked_again = project["shots"]
    old.update(trim=0.25, duration=0.5)
    for shot in [linked, cut, linked_again]:
        shot.update(video="", duration=0.5, prompt="举起右手停住")
    linked.update(
        motionPlan={"join": True},
        voiceLead=0.1,
        voiceTail=0.2,
        voiceSeconds=0.2,
        generatedPrompt="举起右手停住",
        basePrompt="举起右手",
    )
    cut.update(motionPlan={"join": False})
    linked_again.update(image="", motionPlan={"join": True})
    save(client, project)
    return project


@pytest.fixture
def calls(studio, seq, tmp_path, monkeypatch):
    requests = []
    video = tmp_path / "model.mp4"
    studio.render.ff(
        ["-f", "lavfi", "-i", "testsrc2=duration=1:size=128x96:rate=24", "-c:v", "libx264", video]
    )
    data = base64.b64encode(video.read_bytes()).decode()

    def capture(transport, request):
        assert str(request.url) == seq.ADAPTER and "Authorization" not in request.headers
        body = json.loads(request.read())
        assert body["operation"] == "video" and body["model"] == seq.MODEL
        (row,) = body["shots"]
        assert body["files"][row["image"]]
        requests.append(row)
        return httpx.Response(
            200, json={"outputs": [{"id": row["id"], "ext": "mp4", "base64": data}]}
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", capture)
    return requests


def test_read_only_preflight(seq, client, plan, monkeypatch):
    def no_writes(*args, **kwargs):
        pytest.fail("dry run must not extract frames, save or launch jobs")

    monkeypatch.setattr(client, "post", no_writes)
    assert seq.sequence(client, plan["id"]) == 3


def test_chain_cut_and_reentry(seq, studio, client, plan, calls):
    pid = plan["id"]
    old, linked, cut, linked_again = plan["shots"]
    frame = client.post(
        "/api/previous-frame", json=dict(pid=pid, rev=plan["rev"], shot=linked["id"])
    )
    frame.raise_for_status()
    expected = studio.local(frame.json()["url"]).read_bytes()
    assert seq.sequence(client, pid, run=True, poll=0.02) == 3
    assert [r["id"] for r in calls] == [linked["id"], cut["id"], linked_again["id"]]
    assert studio.local(calls[0]["image"]).read_bytes() == expected
    assert calls[1]["image"] == cut["image"]
    assert calls[2]["image"].startswith("/media/")
    assert studio.local(calls[2]["image"]).read_bytes() != expected
    after = seq.api(client, "project/" + pid)
    assert after["shots"][0] == old
    assert "sequenceJob" not in after
    for actual, req in zip(after["shots"][1:], calls, strict=True):
        assert actual["video"].endswith(".mp4") and actual["videoModel"] == seq.MODEL
        assert actual["review"] == "待审" and actual["trim"] == 0
        assert req["prompt"] == actual["prompt"] == "举起右手停住"
        assert actual["candidates"][0]["video"] == ""
        assert actual["videoSeconds"] == 1 and actual["candidates"][0]["videoSeconds"] == 0
    for key in [
        "voiceLead",
        "voiceTail",
        "voiceSeconds",
        "motionPlan",
        "basePrompt",
        "generatedPrompt",
    ]:
        assert after["shots"][1]["candidates"][0][key] == linked[key]
    assert after["shots"][1]["candidates"][1]["image"] == linked["image"]
    assert len(after["shots"][2]["candidates"]) == 1
    assert seq.sequence(client, pid, run=True) == 0
    assert len(calls) == 3 and seq.api(client, "project/" + pid)["rev"] == after["rev"]


@pytest.mark.parametrize("join", [False, None, "true", 1])
def test_empty_keyframe_is_not_an_implicit_join(seq, client, plan, join):
    plan["shots"][1].update(image="", motionPlan={"join": join})
    save(client, plan)
    with pytest.raises(seq.Stopped, match="第 2 镜.*本镜首帧"):
        seq.sequence(client, plan["id"], run=True)


@pytest.mark.parametrize(
    "change",
    [
        {"url": "http://localhost:18766/video"},
        {"url": "http://127.0.0.1:18766/video/"},
        {"model": "other"},
        {"env": "JX_TOKEN"},
    ],
)
def test_pinned_local_endpoint(seq, client, plan, change):
    cfg = seq.api(client, "home")["slots"]
    cfg["video"].update(change)
    client.post("/api/models", json=cfg).raise_for_status()
    with pytest.raises(seq.Stopped, match="自定义视频服务"):
        seq.sequence(client, plan["id"], run=True)
    assert seq.api(client, "project/" + plan["id"])["rev"] == plan["rev"]


def test_timeout_reattaches_without_resubmitting(seq, client, plan, calls, monkeypatch):
    plan["shots"] = plan["shots"][:2]
    save(client, plan)
    pid = plan["id"]

    def timeout(*args):
        raise seq.Stopped("等待超时")

    with monkeypatch.context() as patch:
        patch.setattr(seq, "wait_output", timeout)
        with pytest.raises(seq.Stopped, match="等待超时"):
            seq.sequence(client, pid, run=True)
    assert "sequenceJob" in seq.api(client, "project/" + pid)
    assert seq.sequence(client, pid, run=True, poll=0.02) == 1
    assert len(calls) == 1


def test_concurrent_update_blocks_adoption(seq, client, plan, calls, monkeypatch):
    pid = plan["id"]
    wait = seq.wait_output

    def intervening_edit(*args):
        result = wait(*args)
        other = seq.api(client, "project/" + pid)
        other["shots"][1]["prompt"] = "画面已修改"
        save(client, other)
        return result

    monkeypatch.setattr(seq, "wait_output", intervening_edit)
    with pytest.raises(seq.Stopped, match="别处更新"):
        seq.sequence(client, pid, run=True, poll=0.02)
    with pytest.raises(seq.Stopped, match="不能自动采用旧任务"):
        seq.sequence(client, pid, run=True, poll=0.02)
    second = seq.api(client, "project/" + pid)["shots"][1]
    assert second["prompt"] == "画面已修改" and not second["video"]
    assert len(calls) == 1


def test_model_failure_stops_then_retry_is_explicit(seq, client, plan, calls, monkeypatch):
    pid = plan["id"]

    # Simulate an interrupted connection only at the adapter boundary.
    def disconnect(transport, request):
        raise httpx.ConnectError("offline", request=request)

    with monkeypatch.context() as patch:
        patch.setattr(httpx.HTTPTransport, "handle_request", disconnect)
        with pytest.raises(seq.Stopped, match="第 2 镜.*失败"):
            seq.sequence(client, pid, run=True, poll=0.02)
    after = seq.api(client, "project/" + pid)
    assert after["shots"][2:] == plan["shots"][2:]
    assert not after["shots"][1]["video"]
    assert len(seq.api(client, "jobs/" + pid)) == 1
    assert seq.sequence(client, pid, run=True, poll=0.02) == 3
    assert len(calls) == 3


def test_short_result_is_not_applied(seq, client, plan, calls):
    plan["shots"][1]["duration"] = 2.0
    save(client, plan)
    with pytest.raises(seq.Stopped, match="未覆盖完整镜长"):
        seq.sequence(client, plan["id"], run=True, poll=0.02)
    after = seq.api(client, "project/" + plan["id"])
    assert "sequenceJob" not in after and not after["shots"][1]["video"]
    assert len(calls) == 1
