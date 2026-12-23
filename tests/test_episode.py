"""Verify that fine-grained captions stay synchronized when the user edits the project."""

from copy import deepcopy

import pytest

CUE = "1\n00:00:00,600 --> 00:00:00,850\n画外音\n"
FIELDS = ("id", "trim", "duration", "speaker", "dialogue", "video", "audio")


@pytest.fixture
def timed_project(project):
    p = deepcopy(project)
    p["shots"][0].update(speaker="画外音", dialogue="字幕")
    p["meta"]["subtitles"] = {
        "srt": CUE,
        "timing": [[shot[k] for k in FIELDS] for shot in p["shots"]],
    }
    return p


def test_preserve_authored_timing_during_annotation(timed_project):
    from render import subtitles

    timed_project["shots"][0]["description"] = "只修订镜头说明"
    assert subtitles(timed_project) == CUE


@pytest.mark.parametrize("key", FIELDS)
def test_recalculate_after_dialogue_or_cut_changes(timed_project, key):
    from render import subtitles

    shot = timed_project["shots"][0]
    shot[key] = 3.14 if key in {"trim", "duration"} else "更新"
    recalculated = subtitles(timed_project)
    assert recalculated != CUE
    assert shot["dialogue"] in recalculated
    assert shot["speaker"] in recalculated


def test_recalculate_after_reordering(timed_project):
    from render import subtitles

    timed_project["shots"].reverse()
    assert subtitles(timed_project) != CUE
