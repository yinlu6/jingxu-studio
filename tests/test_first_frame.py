"""Offline HTTP fixtures, real PNG decoding and handoff to the Wan adapter."""

import json

import httpx
import pytest

IMAGE = "https://dashscope-result-sh.oss-cn-shanghai.aliyuncs.com/out.png?Signature=private"
SPACE = "https://ws-test.cn-beijing.maas.aliyuncs.com"


@pytest.fixture
def provider(studio, monkeypatch):
    import first_frame

    requests, replies = [], []

    def handle(self, request):
        request.read()
        requests.append(request)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    return first_frame, requests, replies


def result(url=IMAGE):
    message = {"role": "assistant", "content": [{"image": url}]}
    return httpx.Response(200, json={"output": {"choices": [{"message": message}]}})


@pytest.mark.parametrize(
    "ratio,size,fmt",
    [("9:16", "720*1280", "rgba"), ("16:9", "1280*720", "rgb24"), ("1:1", "1024*1024", "rgb24")],
)
def test_frame_is_ready_for_wan_and_only_sends_visual_fields(
    studio, project, provider, tmp_path, ratio, size, fmt
):
    import wan

    frames, requests, replies = provider
    source = tmp_path / "input.png"
    color = "color=s=" + size.replace("*", "x")
    studio.render.ff(["-f", "lavfi", "-i", color, "-frames:v", 1, "-pix_fmt", fmt, source])
    replies.extend([result(), httpx.Response(200, content=source.read_bytes())])
    project.update(ratio=ratio, style="水墨", story="private")
    shot = project["shots"][0]
    shot.update(
        description="女孩起身", camera="中景", dialogue="private", prompt="private", image=""
    )
    logs = []
    output = frames.generate(
        project,
        shot,
        frames.MODEL,
        "token",
        logs.append,
        studio.check_media,
        url=SPACE + frames.PATH,
    )
    post, get = requests
    assert post.method == "POST" and str(post.url) == SPACE + frames.PATH
    assert post.headers["Authorization"] == "Bearer token"
    body = json.loads(post.content)
    prompt = body["input"]["messages"][0]["content"][0]["text"]
    assert all(value in prompt for value in ("水墨", "女孩起身", "中景"))
    assert body == {
        "model": "qwen-image-2.0",
        "input": {"messages": [{"role": "user", "content": [{"text": prompt}]}]},
        "parameters": {"size": size, "n": 1},
    }
    assert get.method == "GET" and str(get.url) == IMAGE and "Authorization" not in get.headers
    assert "private" not in str(body) + str(output) + str(logs)
    assert shot["image"] == "" and output["model"] == frames.MODEL
    media = output["outputs"][shot["id"]]
    assert media["kind"] == "image"
    assert wan._first_frame(studio.local(media["url"])).startswith("data:image/png;base64,")


def test_invalid_inputs_rejected_before_billing(studio, project, provider):
    frames, requests, _ = provider
    shot = project["shots"][0]
    for changes in ({"description": ""}, {"description": "空" * 1300}, {"camera": 1}):
        with pytest.raises(ValueError):
            frames.validate(project, {**shot, **changes}, frames.MODEL)
    with pytest.raises(ValueError):
        frames.validate(project, shot, "invalid")
    with pytest.raises(ValueError):
        frames.validate({**project, "ratio": "unknown"}, shot, frames.MODEL)
    for url, key in [
        (frames.URL + "?extra", "key"),
        (SPACE + ".invalid" + frames.PATH, "key"),
        (frames.URL, "key\n"),
    ]:
        with pytest.raises(ValueError):
            frames.generate(project, shot, frames.MODEL, key, print, studio.check_media, url=url)
    assert not requests


@pytest.mark.parametrize(
    "sequence",
    [
        [httpx.Response(401, text="private")],
        [httpx.Response(500, text="private")],
        [httpx.Response(200, text="private")],
        [httpx.Response(200, json={"message": "private"})],
        [httpx.ReadTimeout("private")],
        [result("https://127.0.0.1/private")],
        [result(), httpx.Response(302, headers={"location": "https://localhost/private"})],
        [result(), httpx.Response(200, content=b"private" * 100)],
        [result(), httpx.Response(200, content=b"private")],
        [
            result(),
            httpx.Response(
                200, content=b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + b"\0\0\x02\0" * 2 + b"\x08\x02"
            ),
        ],
    ],
)
def test_safe_failure_without_retries_or_leftover_files(
    studio, project, provider, sequence, monkeypatch
):
    frames, requests, replies = provider
    monkeypatch.setattr(frames, "MAX_IMAGE", 256)
    replies.extend(sequence)
    logs = []
    before = set(studio.MEDIA.iterdir())
    with pytest.raises(ValueError) as exc:
        frames.generate(
            project, project["shots"][0], frames.MODEL, "private", logs.append, studio.check_media
        )
    assert "private" not in str(exc.value) + str(logs)
    assert [r.method for r in requests] == ["POST", "GET"][: len(sequence)]
    assert set(studio.MEDIA.iterdir()) == before
