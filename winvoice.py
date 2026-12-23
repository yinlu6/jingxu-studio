"""Windows-only, in-memory previews. Never execute user text or accept a file path."""

import io
import json
import os
import re
import subprocess
import threading
import wave
from array import array
from pathlib import Path

_BRIDGE = Path(__file__).resolve().parent / "scripts" / "voice.ps1"
_LIMIT = threading.BoundedSemaphore(2)


def _trim(raw: bytes) -> bytes:
    with wave.open(io.BytesIO(raw), "rb") as stream:
        params = stream.getparams()
        if (
            params.nchannels != 1
            or params.sampwidth != 2
            or params.nframes > 180 * params.framerate
        ):
            raise ValueError("系统语音格式不支持。")
        samples = array("h", stream.readframes(params.nframes))
    # Retain speech onsets, soft consonants and short release tails.
    first = next((i for i, value in enumerate(samples) if abs(value) > 85), None)
    if first is None:
        raise ValueError("未合成可听声音，请检查对白。")
    tail = next(i for i, value in enumerate(reversed(samples)) if abs(value) > 85)
    start = max(0, first - params.framerate // 24)
    end = len(samples) - max(0, tail - params.framerate // 12)
    output = io.BytesIO()
    with wave.open(output, "wb") as writer:
        writer.setparams(params)
        writer.writeframes(samples[start:end].tobytes())
    return output.getvalue()


def synthesize(text: str, voice: str, rate: float = 1.0) -> bytes:
    if voice not in ("male", "female", "calm"):
        raise ValueError("请选择 Windows 中文音色。")
    if not isinstance(text, str) or not text.strip() or len(text) > 200 or "\0" in text:
        raise ValueError("每次请填写 1 到 200 个字符的台词。")
    if type(rate) not in (float, int) or not 0.75 <= rate <= 1.35:
        raise ValueError("语速范围为 0.75 到 1.35 倍。")
    if os.name != "nt":
        raise ValueError("本机重配仅在 Windows 中文语音环境可用。")
    # A fixed program with fixed arguments reads ASCII JSON over stdin. Neither
    # the dialogue nor a path from the browser can enter the command line.
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    text = re.sub(r"(?<![。，！？；：,!?;])\s*[\r\n]+\s*", "，", text.strip())
    payload = json.dumps(dict(text=text, voice=voice, rate=rate)).encode("ascii")
    if not _LIMIT.acquire(blocking=False):
        raise ValueError("本机正在配音，请稍后重试。")
    try:
        result = subprocess.run(
            [str(exe), "-NoProfile", "-NonInteractive", "-File", str(_BRIDGE)],
            input=payload,
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=30,
            check=False,
        )
        if result.returncode == 3:
            raise ValueError("此电脑未安装所选中文语音，请换一个音色。")
        if result.returncode != 0:
            raise ValueError("无法使用 Windows 本机语音，请检查中文语音包及脚本运行权限。")
        return _trim(result.stdout)
    except (OSError, EOFError, subprocess.TimeoutExpired, wave.Error) as exc:
        raise ValueError("本机配音失败，请缩短台词或检查 Windows 中文语音包。") from exc
    finally:
        _LIMIT.release()
