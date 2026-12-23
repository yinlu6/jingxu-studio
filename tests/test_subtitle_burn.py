"""Motion comic subtitle timing and FFmpeg rendering, isolated from the desktop."""

import sys

import pytest


@pytest.fixture
def comic(project):
    from captions import FIELDS

    p = project
    p["shots"] = p["shots"][:2]
    for shot, text in zip(p["shots"], ["前句", "来吧"], strict=True):
        shot.update(speaker="画外音", dialogue=text, duration=2.0)
    p["meta"] = {
        "kind": "motion-comic",
        "subtitles": {
            "srt": "1\n00:00:00,200 --> 00:00:01,000\n前句\n\n2\n00:00:02,350 --> 00:00:03,750\n来吧\n",
            "timing": [[shot[k] for k in FIELDS] for shot in p["shots"]],
        },
    }
    return p


def test_edited_dialogue_preserves_other_cues(comic):
    from render import subtitles

    comic["shots"][0]["dialogue"] = "你先走"
    out = subtitles(comic)
    assert "00:00:00,200 --> 00:00:01,000\n你先走" in out
    assert "00:00:02,350 --> 00:00:03,750\n来吧" in out
    assert "前句" not in out and "画外音" not in out
    comic["shots"][0]["dialogue"] = ""
    assert subtitles(comic) == "1\n00:00:02,350 --> 00:00:03,750\n来吧\n"


def test_edit_subshot_without_moving_the_next_line(comic):
    from render import subtitles

    source = comic["meta"]["subtitles"]
    source["srt"] = (
        "1\n00:00:00,200 --> 00:00:00,750\n第一行\n\n"
        "2\n00:00:00,750 --> 00:00:01,500\n第二行\n\n"
        "3\n00:00:02,350 --> 00:00:03,750\n来吧\n"
    )
    source["timing"][0][4] = "第一行\n第二行"
    comic["shots"][0]["dialogue"] = "只改这里\n第二行"
    assert subtitles(comic) == source["srt"].replace("第一行", "只改这里")


def test_voice_gaps_retime_only_the_edited_shot(comic):
    from render import subtitles

    source = comic["meta"]["subtitles"]
    source["srt"] = (
        "1\n00:00:00,200 --> 00:00:00,600\n前\n\n"
        "2\n00:00:00,800 --> 00:00:01,200\n句\n\n"
        "3\n00:00:02,350 --> 00:00:03,750\n来吧\n"
    )
    assert subtitles(comic) == source["srt"]
    first = comic["shots"][0]
    first.update(voiceLead=0.4, voiceTail=0.4)
    out = subtitles(comic)
    assert "00:00:00,400 --> 00:00:00,880\n前" in out
    assert "00:00:01,120 --> 00:00:01,600\n句" in out
    assert "00:00:02,350 --> 00:00:03,750\n来吧" in out
    first["audio"] = "/media/new.wav"
    assert "00:00:00,400 --> 00:00:01,600\n前句" in subtitles(comic)
    first.update(voiceLead=0, voiceTail=0, audio=source["timing"][0][-1])
    assert subtitles(comic) == source["srt"]


def test_cues_follow_moved_shots(comic):
    from render import subtitles

    comic["shots"].reverse()
    assert "00:00:00,350 --> 00:00:01,750\n来吧" in subtitles(comic)
    comic["shots"][0]["duration"] = 1.25
    out = subtitles(comic)
    assert "00:00:00,350 --> 00:00:01,250\n来吧" in out
    assert "00:00:01,450 --> 00:00:02,250\n前句" in out


def test_long_dialogue_respects_breaks(comic):
    from captions import read_cues
    from render import subtitles

    comic["shots"][0]["dialogue"] = "测试第一句旁白，第二句需要另起一行\n第三句"
    rows = list(read_cues(subtitles(comic)))
    assert len(rows) == 4
    assert all(len(row[2]) <= 12 for row in rows)
    assert rows[2][2] == "第三句"
    assert rows[0][0] == 0.2 and rows[2][1] == 1 and rows[3][0] == 2.35


def test_ass_does_not_treat_user_input_as_override(studio):
    from captions import clip_ass

    out = clip_ass([(0, 1, "｛\\b1}测试")], 0, 1, 720, 1280)
    assert "\\b1" not in out and "测试" in out
    assert clip_ass([(1, 2, "其他镜头")], 0, 1, 720, 1280) == ""


@pytest.mark.skipif(sys.platform != "win32", reason="Uses the Windows Microsoft YaHei font")
def test_chinese_burn_render(studio, tmp_path):
    from captions import clip_ass
    from render import ff

    track = clip_ass([(0, 0.5, "来吧，我只说一遍。你听好")], 0, 1, 720, 1280)
    (tmp_path / "captions.ass").write_text(track, encoding="utf-8-sig")
    log = ff(
        [
            "-f",
            "lavfi",
            "-i",
            "color=0x505562:s=720x1280:r=1",
            "-vf",
            "ass=filename=captions.ass",
            "-frames:v",
            "2",
            "-pix_fmt",
            "gray",
            "-f",
            "rawvideo",
            "test.gray",
        ],
        cwd=tmp_path,
    )
    assert "MicrosoftYaHei-Bold" in log and "Glyph 0x" not in log
    both = (tmp_path / "test.gray").read_bytes()
    n = 720 * 1280
    assert len(both) == 2 * n and max(both[n:]) < 200
    bright = [i for i, v in enumerate(both[:n]) if v >= 215]
    top, bottom = min(bright) // 720, max(bright) // 720
    assert 34 <= bottom - top + 1 <= 46 and 1025 <= (top + bottom) / 2 <= 1037
    assert 80 < min(i % 720 for i in bright) < 140 and 580 < max(i % 720 for i in bright) < 640
