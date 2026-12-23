"""Single-line Qwen Audio previews. Keep unadopted takes in memory only.

https://help.aliyun.com/zh/model-studio/qwen-audio-tts-http-api
https://help.aliyun.com/zh/model-studio/qwen-audio-tts-voice-list
"""

import base64
import io
import json
import re
import threading
import time
import wave

import httpx

MODEL = "qwen-audio-3.1-tts-plus"
MODELS = (MODEL, "qwen-audio-3.1-tts-flash")
PATH = "/api/v1/services/audio/tts/SpeechSynthesizer"
URL = "https://dashscope.aliyuncs.com" + PATH
_COMMON = {"xunanchuan_v3.1", "longanlingxin_v3.1", "longanhuan_v3.1", "longanfengyue_v3.1"}
_FLASH = {"anmingyuan_v3.1", "longcheng_v3.1", "longshao_v3.1", "baianran_v3.1"}
_RATE = 24000
_MAX_PCM = _RATE * 2 * 180
_LIMIT = threading.BoundedSemaphore(2)


def valid_url(url):
    return isinstance(url, str) and (
        url == URL
        or re.fullmatch(r"https://[a-zA-Z0-9-]{1,63}\.cn-beijing\.maas\.aliyuncs\.com" + PATH, url)
        is not None
    )


def _read_audio(response):
    # Each SSE result contains one JSON data line. Read raw PCM, never fetch
    # the signed download URL, and discard unfinished streams in their entirety.
    pcm = bytearray()
    end = time.monotonic() + 120
    for line in response.iter_lines():
        if time.monotonic() > end:
            raise ValueError("配音超时，请稍后重试。")
        if not line.startswith("data:"):
            continue
        try:
            output = json.loads(line[5:])["output"]
            data = output.get("audio", {}).get("data")
            if data:
                pcm.extend(base64.b64decode(data, validate=True))
            finished = output.get("finish_reason") == "stop"
        except (ValueError, KeyError, TypeError, AttributeError):
            raise ValueError("百炼返回的配音数据无效，请检查音色、台词和模型权限。") from None
        if len(pcm) > _MAX_PCM:
            raise ValueError("配音超过 180 秒，请拆分台词。")
        if finished:
            if len(pcm) % 2 or not any(pcm):
                raise ValueError("配音为空或音频损坏，请核对台词。")
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wav:
                wav.setparams((1, 2, _RATE, 0, "NONE", "PCM"))
                wav.writeframes(pcm)
            return buf.getvalue()
    raise ValueError("未收到完整配音，请检查百炼连接。")


def synthesize(text, voice, instructions, model, token, *, url=URL):
    if not valid_url(url) or model not in MODELS:
        raise ValueError("请选择百炼北京的千问 3.1 配音模型。")
    if (
        not isinstance(token, str)
        or not token.strip()
        or not token.isascii()
        or not token.isprintable()
    ):
        raise ValueError("请配置百炼北京 API Key 并重启。")
    if not isinstance(voice, str) or not (
        voice in _COMMON or (model == MODELS[1] and voice in _FLASH)
    ):
        raise ValueError("请选择与当前模型匹配的音色。")
    if not isinstance(text, str) or not text.strip() or len(text) > 200 or "\0" in text:
        raise ValueError("每次请填写 1 到 200 个字符的台词。")
    if not isinstance(instructions, str) or len(instructions) > 100 or "\0" in instructions:
        raise ValueError("表演提示请控制在 100 个字符以内。")
    payload = dict(text=text.strip(), voice=voice, format="pcm", sample_rate=_RATE)
    if instructions.strip():
        payload["instruction"] = instructions.strip()
    headers = {"Authorization": "Bearer " + token.strip(), "X-DashScope-SSE": "enable"}
    if not _LIMIT.acquire(blocking=False):
        raise ValueError("正在配音，请稍后再试。")
    try:
        with (
            httpx.Client(timeout=60, trust_env=False) as client,
            client.stream(
                "POST", url, json={"model": model, "input": payload}, headers=headers
            ) as r,
        ):
            if r.status_code in (401, 403):
                raise ValueError("百炼授权失败，请检查北京地域的密钥和模型权限。")
            if r.status_code == 429:
                raise ValueError("配音请求过多，请稍后重试。")
            if r.status_code != 200:
                raise ValueError(f"百炼配音失败（HTTP {r.status_code}），请检查模型和额度。")
            return _read_audio(r)
    except httpx.HTTPError:
        raise ValueError("无法连接百炼配音服务，请检查网络后重试。") from None
    finally:
        _LIMIT.release()
