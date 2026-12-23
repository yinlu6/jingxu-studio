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


def test_preview_or_final_never_truncate_voice_and_final_requires_full_video(clip):
    from core import OUT, uid
    from render import render

    p = episode(clip, tone(800, duration=1), "")
    p["shots"][1]["duration"] = 1
    for strict in (False, True):
        with pytest.raises(ValueError, match="第 1 镜配音.*0.750 秒"):
            render(p, uid(), lambda _: None, strict=strict)
    p["shots"][0]["audioGain"] = 0
    draft = render(p, uid(), lambda _: None)
    [second] = draft["warnings"]
    assert "第 2 镜视频不足" in second and "定格 0.25 秒" in second
    assert imageio_ffmpeg.count_frames_and_secs(str(OUT / draft["mp4"]))[0] == 42
    with pytest.raises(ValueError, match="第 2 镜视频不足"):
        render(p, uid(), lambda _: None, strict=True)


@pytest.mark.parametrize("normalize", [True, False])
def test_voice_gaps_leave_real_silence_and_keep_subtitles_in_time(clip, tmp_path, normalize):
    from core import OUT, uid
    from render import ff, input_file, render, subtitles

    p = episode(clip, tone(800, duration=0.25))
    p["normalizeVoice"] = normalize
    s = p["shots"][0]
    s.update(voiceLead=0.25, voiceTail=0.25, speaker="甲", dialogue="好")
    assert "00:00:00,250 --> 00:00:00,500\n甲：好" in subtitles(p)
    result = render(p, uid(), lambda _: None, strict=True)
    raw = tmp_path / "audio.pcm"
    ff(input_file(OUT / result["mp4"]) + ["-ac", "1", "-ar", "8000", "-f", "s16le", raw])
    samples = struct.unpack_from("<6000h", raw.read_bytes())
    # Ignore AAC transients near the voiced section boundaries.
    assert max(map(abs, samples[:1800] + samples[4200:])) < 10
    assert max(map(abs, samples[2200:3800])) > 1000
    s["voiceTail"] += 1 / 48000
    with pytest.raises(ValueError, match="第 1 镜配音.*留白"):
        render(p, uid(), lambda _: None, strict=True)


def test_voice_gaps_validate_and_legacy_projects_round_trip(client, project):
    from core import check_project

    from .helpers import save

    s = project["shots"][0]
    for field in ("voiceLead", "voiceTail"):
        s.pop(field, None)
    check_project(project)
    for field in ("voiceLead", "voiceTail"):
        for value in (True, -0.01, float("nan"), float("inf"), "0.3"):
            s[field] = value
            with pytest.raises(ValueError, match="配音前后留白"):
                check_project(project)
        s.pop(field)
    s.update(voiceLead=s["duration"] / 2, voiceTail=s["duration"] / 2)
    with pytest.raises(ValueError, match="配音前后留白"):
        check_project(project)
    s.update(voiceLead=0.2, voiceTail=0.3, motionPlan=[])
    with pytest.raises(ValueError, match="motionPlan"):
        check_project(project)
    s["motionPlan"] = dict(kind="动作", lead=0.2, body=1, tail=0.3, join="承接")
    save(client, project)
    assert client.get("/api/project/" + project["id"]).json() == project


def test_upload_uses_precise_voice_duration_for_auto_sizing(client, studio):
    path = studio.local(tone(800, duration=0.251))
    result = client.post(
        "/api/upload", files={"file": ("voice.wav", path.read_bytes(), "audio/wav")}
    )
    result.raise_for_status()
    assert result.json()["seconds"] == 0.251


def test_preview_distinguishes_stills_from_video(clip):
    from core import uid
    from render import render

    p = episode(clip, "")
    p["shots"][0].update(video="", image="/sample/01.jpg")
    assert "静帧" in render(p, uid(), lambda _: None)["warnings"][0]
