"""百炼北京 · 千问文生图。每次只生成当前镜头的一张候选首帧。

https://help.aliyun.com/zh/model-studio/qwen-image-api
"""

import json
import re
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import httpx

import render
import wan
from core import DATA, MEDIA, uid

MODEL = "qwen-image-2.0"
PATH = "/api/v1/services/aigc/multimodal-generation/generation"
URL = wan.BASE + PATH
SIZES = {"9:16": "720*1280", "16:9": "1280*720", "1:1": "1024*1024"}
MAX_IMAGE = 20 * 1024 * 1024


def valid_url(url):
    return isinstance(url, str) and (
        url == URL
        or re.fullmatch(r"https://[A-Za-z0-9-]{1,63}\.cn-beijing\.maas\.aliyuncs\.com" + PATH, url)
        is not None
    )


def validate(p, shot, model):
    if model != MODEL:
        raise ValueError("千问首帧请选用 " + MODEL)
    if not shot or not isinstance(shot.get("description"), str) or not shot["description"].strip():
        raise ValueError("请先写本镜的画面描述")
    if p.get("ratio") not in SIZES:
        raise ValueError("请先选择画幅")
    parts = ["画出动作开始前的单幅画面，不加字幕、对话框或分格。", shot["description"].strip()]
    for label, value in (("画风", p.get("style", "")), ("景别", shot.get("camera", ""))):
        if not isinstance(value, str):
            raise ValueError(f"请核对{label}文字")
        if value.strip():
            parts.append(label + " · " + value.strip())
    prompt = "\n".join(parts)
    if len(prompt) > 1300:
        raise ValueError("首帧提示词超过 1300 字，请缩短画面描述、景别或画风")
    return {
        "model": model,
        "input": {"messages": [{"role": "user", "content": [{"text": prompt}]}]},
        "parameters": {"size": SIZES[p["ratio"]], "n": 1},
    }


def _read(response, limit):
    deadline = monotonic() + 180
    data = bytearray()
    for chunk in response.iter_bytes(65536):
        if monotonic() > deadline or len(data) + len(chunk) > limit:
            raise ValueError("首帧下载超时或文件过大，请在百炼查看结果")
        data.extend(chunk)
    return data


def _save(data, check_media):
    if len(data) < 26 or not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"):
        raise ValueError("千问未返回有效的 PNG 首帧")
    width, height = struct.unpack_from(">II", data, 16)
    if min(width, height) < 240 or max(width, height) > 8000 or width * height > 2048**2:
        raise ValueError("首帧尺寸异常，请在百炼查看结果")
    file = MEDIA / (uid() + ".png")
    try:
        # Wan only accepts PNGs without alpha or palette. Normalize before adoption.
        if data[25] == 2:
            file.write_bytes(data)
        else:
            with TemporaryDirectory(dir=DATA) as tmp:
                src = Path(tmp) / "source.png"
                src.write_bytes(data)
                render.ff(
                    ["-xerror", *render.input_file(src), "-frames:v", 1, "-pix_fmt", "rgb24", file],
                    30,
                )
        return check_media(file)
    except Exception:
        file.unlink(missing_ok=True)
        raise ValueError("首帧保存或解码失败，请检查磁盘空间和百炼结果") from None


def generate(p, shot, model, token, report, check_media, *, url=URL):
    if not valid_url(url) or not isinstance(token, str) or not re.fullmatch("[!-~]+", token):
        raise ValueError("请先配置千问首帧的北京地域地址和密钥")
    payload = validate(p, shot, model)
    report("千问正在生成首帧")
    try:
        with httpx.Client(timeout=180, trust_env=False, follow_redirects=False) as client:
            headers = {"Authorization": "Bearer " + token}
            with client.stream("POST", url, headers=headers, json=payload) as response:
                if response.status_code in (401, 403):
                    raise ValueError("千问首帧鉴权失败，请核对北京地域密钥及模型权限")
                if response.status_code != 200:
                    raise ValueError(
                        f"生成首帧失败（HTTP {response.status_code}），请检查参数和额度"
                    )
                raw = _read(response, 1024 * 1024)
            try:
                choice = json.loads(raw)["output"]["choices"][0]
                image = choice["message"]["content"][0]["image"]
            except (ValueError, KeyError, TypeError, IndexError):
                raise ValueError("千问未返回首帧，请在百炼查看结果") from None
            report("下载并检查首帧")
            with client.stream("GET", wan._oss_url(image)) as response:
                if response.status_code != 200:
                    raise ValueError("首帧下载失败，请在百炼查看结果")
                data = _read(response, MAX_IMAGE)
    except (httpx.HTTPError, httpx.InvalidURL, UnicodeError):
        raise ValueError("首帧请求中断，请先在百炼核对结果，避免重复计费") from None
    return {"outputs": {shot["id"]: _save(data, check_media)}, "model": model}
