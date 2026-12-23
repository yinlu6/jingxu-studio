"""百炼北京 · Wan 2.6 I2V Flash 单镜生成。仅在选用配音驱动时临时上传音频。

https://help.aliyun.com/zh/model-studio/legacy-image-to-video-api-reference/
https://help.aliyun.com/zh/model-studio/get-temporary-file-url
"""

import base64
import math
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import httpx

import render
from core import DATA, MEDIA, media_file, uid

MODEL = "wan2.6-i2v-flash"
BASE = "https://dashscope.aliyuncs.com"
PATH = "/api/v1/services/aigc/video-generation/video-synthesis"
URL = BASE + PATH
MAX_VIDEO = 500 * 1024 * 1024


def valid_url(url):
    return isinstance(url, str) and (
        url == URL
        or re.fullmatch(r"https://[A-Za-z0-9-]{1,63}\.cn-beijing\.maas\.aliyuncs\.com" + PATH, url)
        is not None
    )


def _prompt(p, s):
    action = s["description"].strip()
    prompt = s["prompt"].strip()
    if not (action or prompt):
        raise ValueError("请先写明本镜人物或物体的动作")
    parts = [
        f"从首帧开始，保持人物身份、服装和场景一致。一个连续镜头，在前 {s['duration']:.2f} 秒内完成动作，"
        "展现起势、运动过程与收势，随后自然保持姿态。",
        action,
        prompt if prompt != action else "",
    ]
    for label, value in (
        ("站位与动作", s.get("blocking", "")),
        ("运镜", s["camera"]),
        ("画风", p["style"]),
    ):
        if not isinstance(value, str):
            raise ValueError(f"请核对{label}文字")
        if value.strip():
            parts.append(label + " · " + value.strip())
    if s.get("wanAudio"):
        parts.append("说话人物的口型和表情跟随输入的配音，停顿时自然闭嘴。")
    result = "\n".join(filter(None, parts))
    if len(result) > 1500:
        raise ValueError("万相提示词总长超过 1500 字，请缩短动作、运镜或画风描述")
    return result


def validate(p, shot, model):
    """Reject unsupported inputs locally, before scheduling any paid request."""
    if model != MODEL:
        raise ValueError("万相图生视频请选用 " + MODEL)
    if not shot or not shot.get("image"):
        raise ValueError("请先为本镜上传或采用一张首帧图")
    if shot["strategy"] not in ("图生视频", "本地动画"):
        raise ValueError("万相 2.6 只使用首帧，请选择「图生视频」")
    if not 0 < shot["duration"] <= 15:
        raise ValueError("万相单镜最长 15 秒，请先拆镜")
    voiced = shot.get("wanAudio", False)
    if type(voiced) is not bool:
        raise ValueError("请核对配音驱动选项")
    params = dict(
        resolution="720P",
        duration=max(3 if voiced else 2, math.ceil(shot["duration"])),
        prompt_extend=True,
        shot_type="single",
        audio=voiced,
    )
    seed = str(shot.get("seed", "")).strip()
    if seed:
        if not re.fullmatch("[0-9]{1,10}", seed) or int(seed) > 2147483647:
            raise ValueError("随机种子请留空或填写 0 到 2147483647 之间的整数")
        params["seed"] = int(seed)
    image = media_file(shot["image"], "image")
    if image.stat().st_size > 20 * 1024 * 1024:
        raise ValueError("首帧图片须在 20 MB 以内")
    if voiced:
        if not shot.get("audio"):
            raise ValueError("请先为本镜采用或导入配音，再开启配音驱动")
        audio = media_file(shot["audio"], "audio")
        frames = render.frames_for_shot(p, shot)
        over, _ = render.measure_voice(audio, frames, False, shot=shot)
        if over:
            raise ValueError("配音超过镜长，请先延长镜头、缩短留白或重新配音")
    return image, _prompt(p, shot), params


def _first_frame(path):
    log = render.ff(
        render.input_file(path) + ["-frames:v", 1, "-vf", "showinfo", "-f", "null", "-"], 30
    )
    frame = re.search(r"fmt:(\w+).*? s:(\d+)x(\d+)", log)
    if not frame or not all(240 <= int(x) <= 8000 for x in frame.groups()[1:]):
        raise ValueError("万相首帧的宽和高须分别在 240 到 8000 像素之间")
    fmt = path.suffix.lower()[1:]
    if fmt == "png" and frame[1].startswith(("rgba", "ya", "pal8")):
        raise ValueError("请将带透明通道或索引色的 PNG 首帧转为 RGB 或 JPG")
    mime = "jpeg" if fmt == "jpg" else fmt
    return f"data:image/{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _oss_url(raw):
    # Validate the same parsed URL the HTTP client uses. Never send a Bearer
    # token to a storage host, or follow redirects supplied by that host.
    url = httpx.URL(raw if isinstance(raw, str) else "")
    if (
        url.scheme != "https"
        or url.port is not None
        or url.userinfo
        or url.fragment
        or not re.fullmatch(r"[a-z0-9-]+\.oss-[a-z0-9-]+\.aliyuncs\.com", url.host)
        or "-internal." in url.host
    ):
        raise ValueError("百炼返回的存储地址无效")
    return url


def _response(response, field="output"):
    # Provider messages and exception strings can contain signed URLs or prompts.
    if response.status_code in (401, 403):
        raise ValueError("万相鉴权失败，请核对北京地域密钥及模型权限")
    if response.status_code != 200:
        raise ValueError(f"百炼请求失败（HTTP {response.status_code}），请核对参数、额度与限流")
    try:
        payload = response.json()
    except ValueError:
        raise ValueError("百炼未返回有效 JSON") from None
    if not isinstance(payload, dict) or not isinstance(payload.get(field), dict):
        raise ValueError("百炼响应缺少任务或上传信息")
    return payload[field]


def _upload_audio(client, auth, path, duration, lead=0):
    # 3–15 s of mono PCM at 24 kHz is well below the 15 MB API limit.
    with TemporaryDirectory(dir=DATA) as tmp:
        wav = Path(tmp) / (uid() + ".wav")
        render.ff(
            render.input_file(path)
            + [
                "-map",
                "0:a:0",
                "-map_metadata",
                "-1",
                "-ar",
                24000,
                "-ac",
                1,
                "-af",
                f"aresample=48000,asetpts=N/SR/TB,adelay={round(lead * 48000)}S:all=1,apad",
                "-t",
                duration,
                "-c:a",
                "pcm_s16le",
                wav,
            ],
            60,
        )
        policy = _response(
            client.get(
                BASE + "/api/v1/uploads",
                params={"action": "getPolicy", "model": MODEL},
                headers={**auth, "Content-Type": "application/json"},
            ),
            "data",
        )
        keys = ("upload_dir", "oss_access_key_id", "signature", "policy", "upload_host")
        if not all(isinstance(policy.get(k), str) and policy[k] for k in keys):
            raise ValueError("百炼临时上传凭证不完整")
        key = policy["upload_dir"] + "/" + wav.name
        form = {
            "OSSAccessKeyId": policy["oss_access_key_id"],
            "Signature": policy["signature"],
            "policy": policy["policy"],
            "x-oss-object-acl": "private",
            "x-oss-forbid-overwrite": "true",
            "key": key,
            "success_action_status": "200",
        }
        response = client.post(
            _oss_url(policy["upload_host"]),
            data=form,
            files={"file": (wav.name, wav.read_bytes(), "audio/wav")},
        )
        if response.status_code != 200:
            raise ValueError("配音上传失败，未提交万相任务")
        return "oss://" + key


def _poll(client, auth, base, task, report):
    deadline = monotonic() + 1200
    while monotonic() < deadline:
        sleep(15)
        try:
            res = client.get(base + "/api/v1/tasks/" + task, headers=auth)
            if res.status_code == 429 or res.status_code >= 500:
                report("百炼暂时繁忙，稍后重查 · " + task)
                continue
        except httpx.TransportError:
            report("连接中断，稍后重查 · " + task)
            continue  # Retry polling only. A second creation could incur another charge.
        out = _response(res)
        status = out.get("task_status")
        if status == "SUCCEEDED":
            return _oss_url(out.get("video_url"))
        if status not in ("PENDING", "RUNNING"):
            raise ValueError("万相任务失败、已取消或已失效，请在百炼核对任务 " + task)
        report(("万相排队中" if status == "PENDING" else "万相生成中") + " · " + task)
    raise ValueError("万相查询超时，可能仍在生成，请先核对任务 " + task)


def _download(client, url, check_media, duration):
    file = MEDIA / (uid() + ".mp4")
    deadline = monotonic() + 600
    try:
        with client.stream("GET", url) as response:
            if response.status_code != 200:
                raise ValueError("万相视频下载失败，请在百炼查看任务")
            with file.open("wb") as output:
                for chunk in response.iter_bytes(1024 * 1024):
                    if monotonic() > deadline:
                        raise ValueError("万相视频下载超时，请在百炼查看任务")
                    if output.tell() + len(chunk) > MAX_VIDEO:
                        raise ValueError("万相视频超过 500 MB")
                    output.write(chunk)
        media = check_media(file)
        if media["seconds"] + 0.08 < duration:
            raise ValueError("万相返回的视频时长不足，请核对任务")
        return media
    except Exception:
        file.unlink(missing_ok=True)
        file.with_suffix(".jpg").unlink(missing_ok=True)
        raise


def generate(p, shot, model, token, report, check_media, *, url=URL):
    if not valid_url(url) or not isinstance(token, str) or not re.fullmatch("[!-~]+", token):
        raise ValueError("请先配置万相北京地域地址和密钥")
    frame, prompt, params = validate(p, shot, model)
    inputs = {
        "img_url": _first_frame(frame),
        "prompt": prompt,
        "negative_prompt": "静止画面，幻灯片，跳切，动作断裂，人物变形，服装突变，画面闪烁，字幕",
    }
    auth = {"Authorization": "Bearer " + token}
    headers = {**auth, "X-DashScope-Async": "enable"}
    try:
        with httpx.Client(timeout=90, trust_env=False, follow_redirects=False) as client:
            if params["audio"]:
                report("准备配音并上传至百炼临时存储")
                path = media_file(shot["audio"], "audio")
                inputs["audio_url"] = _upload_audio(
                    client, auth, path, params["duration"], shot.get("voiceLead", 0)
                )
                headers["X-DashScope-OssResourceResolve"] = "enable"
            report(f"提交万相单镜 · 720P · {params['duration']} 秒")
            payload = {"model": model, "input": inputs, "parameters": params}
            out = _response(client.post(url, headers=headers, json=payload))
            task = out.get("task_id")
            if not isinstance(task, str) or not re.fullmatch("[A-Za-z0-9_-]{1,100}", task):
                raise ValueError("未取得万相任务编号，请在百炼核对后再提交")
            report("万相已受理 · " + task)
            result = _poll(client, auth, url.removesuffix(PATH), task, report)
            report("下载并检查万相视频 · " + task)
            media = _download(client, result, check_media, shot["duration"])
    except (httpx.HTTPError, httpx.InvalidURL, UnicodeError):
        raise ValueError("万相网络请求失败，请先到百炼确认任务状态，避免重复计费") from None
    return {"outputs": {shot["id"]: media}, "model": model}
