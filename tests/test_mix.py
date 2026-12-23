"""Exercise real 24 fps picture cuts and measure the rendered AAC mix."""

import math
import struct

import imageio_ffmpeg
import pytest

from .helpers import approve


def tone(hz, level=1, duration=0.75):
    from core import MEDIA, uid
    from render import ff

    path = MEDIA / (uid() + ".wav")
    source = f"sine=frequency={hz}:duration={duration}:sample_rate=24000"
    ff(["-f", "lavfi", "-i", source, "-af", f"volume={level}", path])
    return "/media/" + path.name


@pytest.fixture
def clip(studio):
    from core import MEDIA, uid
    from render import ff

    # The audio outlasts the video. The MP4 container reports 1.5 s, but there
    # are only 18 actual video frames (0.75 s).
    path = MEDIA / (uid() + ".mp4")
    ff(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=160x90:r=24:d=0.75",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1200:duration=1.5",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            path,
        ]
    )
    return "/media/" + path.name


def episode(clip, *voices):
    from core import project, shot

    p = project("混音")
    for voice in voices:
        s = shot("开门", video=clip, audio=voice, scene="门厅", duration=0.75)
        approve(s)
        p["shots"].append(s)
    return p


def amplitudes(p, folder):
    """Measure each tone in the last quarter-second of a shot, away from cuts."""
    from core import OUT, uid
    from render import ff, input_file, render

    result = render(p, uid(), lambda _: None, strict=True)
    raw = folder / "audio.pcm"
    ff(input_file(OUT / result["mp4"]) + ["-ac", "1", "-ar", "8000", "-f", "s16le", raw])
    samples = raw.read_bytes()

    def level(shot, hz):
        offset = (shot * 6000 + 3600) * 2
        chunk = struct.unpack_from("<2000h", samples, offset)
        freq = 2 * math.pi * hz / 8000
        return (
            math.hypot(
                sum(val * math.sin(i * freq) for i, val in enumerate(chunk)),
                sum(val * math.cos(i * freq) for i, val in enumerate(chunk)),
            )
            / 1000
        )

    return level


def test_voice_loudness_ducking_and_manual_gain(clip, tmp_path):
    soft, loud = tone(800, 0.5), tone(800, 2)
    p = episode(clip, soft, loud, loud, loud, "", soft)
    p.update(bgm=tone(200), bgmGain=0.5, normalizeVoice=True, duckMusic=True)
    p["shots"][2]["audioGain"] = 0.5
    p["shots"][3]["audioGain"] = 0
    p["shots"][5]["audioGain"] = 2
    level = amplitudes(p, tmp_path)
    assert level(0, 800) == pytest.approx(level(1, 800), rel=0.08)
    assert level(2, 800) == pytest.approx(level(1, 800) / 2, rel=0.08)
    assert level(3, 800) < 10
    assert level(5, 800) == pytest.approx(level(0, 800) * 2, rel=0.08)
    assert level(0, 1200) < 10 < level(4, 1200)
    assert 0 < level(0, 200) < level(3, 200) * 0.7
    assert level(3, 200) == pytest.approx(level(4, 200), rel=0.1)


def test_legacy_mix_does_not_change_per_shot_levels(clip, tmp_path):
    p = episode(clip, tone(800, 0.5), tone(800, 2), "")
    p.pop("normalizeVoice", None)
    p.pop("duckMusic", None)
    p.update(bgm=tone(200), bgmGain=0.5)
    level = amplitudes(p, tmp_path)
    assert level(1, 800) == pytest.approx(level(0, 800) * 4, rel=0.08)
    assert level(1, 200) == pytest.approx(level(2, 200), rel=0.08)


def test_preview_warns_and_final_refuses_incomplete_picture_or_voice(clip):
    from core import OUT, uid
    from render import render

    p = episode(clip, tone(800, duration=1), "")
    p["shots"][1]["duration"] = 1
    draft = render(p, uid(), lambda _: None)
    first, second = draft["warnings"]
    assert "第 1 镜配音" in first and "截断" in first
    assert "第 2 镜视频不足" in second and "定格 0.25 秒" in second
    assert imageio_ffmpeg.count_frames_and_secs(str(OUT / draft["mp4"]))[0] == 42
    with pytest.raises(ValueError, match="第 1 镜配音"):
        render(p, uid(), lambda _: None, strict=True)
    p["shots"][0]["audioGain"] = 0
    with pytest.raises(ValueError, match="第 2 镜视频不足"):
        render(p, uid(), lambda _: None, strict=True)


def test_preview_distinguishes_stills_from_video(clip):
    from core import uid
    from render import render

    p = episode(clip, "")
    p["shots"][0].update(video="", image="/sample/01.jpg")
    assert "静帧" in render(p, uid(), lambda _: None)["warnings"][0]
