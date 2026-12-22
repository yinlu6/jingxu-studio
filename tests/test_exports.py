"""Verify real media, export provenance and failure handling for training data."""

import hashlib
import json
from io import BytesIO
from zipfile import ZipFile

import imageio_ffmpeg
import pytest

from .helpers import approve, run_job, save


def test_sample_archive_matches_source_manifest(client, project):
    job = run_job(client, project, "sample")
    download = client.get("/exports/" + job["result"]["zip"])
    download.raise_for_status()
    with ZipFile(BytesIO(download.content)) as archive:
        manifest = client.get("/sample/manifest.json").json()
        assert json.loads(archive.read("sample/manifest.json")) == manifest
        expected = {
            f"sample/{name}": digest
            for s in manifest["shots"]
            for name, digest in s["sha256"].items()
        }
        assert len(expected) == 32
        assert json.loads(archive.read("sha256.json")) == expected
        for path, digest in expected.items():
            assert hashlib.sha256(archive.read(path)).hexdigest() == digest
        rows = [json.loads(line) for line in archive.read("captions.jsonl").splitlines()]
        assert len(rows) == 8
        for row, shot in zip(rows, manifest["shots"], strict=True):
            assert row["source_range"] == [shot["start"], shot["end"]]
            assert row["image"] == "sample/" + shot["firstFrame"]
            assert row["endImage"] == "sample/" + shot["lastFrame"]
            assert row["poster"] == "sample/" + shot["image"]
            assert row["split"] == "demo"
            assert row["review"] == "待审"


@pytest.mark.parametrize(
    ("reason", "message"),
    [
        ("no_permission", "授权"),
        ("no_selection", "勾选"),
        ("unreviewed", "审核"),
        ("bad_range", "入点"),
        ("discontinuity", "入镜冲突"),
    ],
)
def test_failed_training_job_never_publishes_partial_zip(client, project, reason, message):
    from core import OUT

    first, second = project["shots"][:2]
    for shot in [first, second]:
        approve(shot)
        shot["train"] = reason != "no_selection"
    if reason != "no_permission":
        project["rights"] = "Fixture for offline export tests"
    if reason == "unreviewed":
        second["review"] = "待审"
    elif reason == "bad_range":
        second["trim"] = 50
    elif reason == "discontinuity":
        first["confirmed"] = "场景=甲"
        second["before"] = "场景=乙"
    save(client, project)
    job = run_job(client, project, "training", succeeds=False)
    assert message in job["descr"]
    filename = job["id"] + ".zip"
    assert client.get("/exports/" + filename).status_code == 404
    assert not (OUT / filename).exists()


def test_training_export_includes_only_selected_shots(client, project):
    project["rights"] = "Fixture for offline export tests"
    shot = project["shots"][2]
    approve(shot)
    shot["train"] = True
    save(client, project)
    result = run_job(client, project, "training")["result"]
    response = client.get("/exports/" + result["zip"])
    response.raise_for_status()
    with ZipFile(BytesIO(response.content)) as archive:
        assert json.loads(archive.read("recipe.json"))["weights"] is None
        row = json.loads(archive.read("captions.jsonl"))
        assert (row["id"], row["revision"]) == (shot["id"], project["rev"])
        assert row["video"] in archive.namelist()
        assert sum(name.endswith(".mp4") for name in archive.namelist()) == 1


def test_final_render_requires_approved_shots(client, project):
    job = run_job(client, project, "final", succeeds=False)
    assert "审片" in job["descr"]
    assert client.get(f"/exports/{job['id']}.mp4").status_code == 404


def test_ffmpeg_renders_eight_shots_without_losing_frames(client, project, tmp_path):
    from render import info

    for shot in project["shots"]:
        approve(shot)
    project["rights"] = "Private training review memo"
    save(client, project)
    result = run_job(client, project, "final")["result"]
    response = client.get("/exports/" + result["mp4"])
    response.raise_for_status()
    path = tmp_path / "movie.mp4"
    path.write_bytes(response.content)
    metadata = info(path)
    assert metadata["audio"] and metadata["video"]
    assert metadata["seconds"] == pytest.approx(808 / 24, abs=0.05)
    frames, _ = imageio_ffmpeg.count_frames_and_secs(str(path))
    assert frames == 808
    credits = client.get("/exports/" + result["credits"]).text
    assert project["credit"] in credits
    assert project["rights"] not in credits
    assert project["rights"].encode() not in response.content
