"""Versioned editing, review decisions and continuity across non-adjacent shots."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from .helpers import approve, save


def test_parallel_edits_cannot_overwrite_each_other(client, project):
    barrier = Barrier(2, timeout=10)

    def update(name):
        edited = dict(project, name=name)
        barrier.wait()
        response = client.post("/api/save", json={"project": edited})
        return response.status_code, name

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = dict(pool.map(update, ["Edit A", "Edit B"]))
    assert results.keys() == {200, 409}
    url = f"/api/project/{project['id']}"
    assert client.get(url).json()["name"] == results[200]
    assert client.get(url, params={"rev": 1}).json() == project

    # Restoring old content appends a revision and retains the successful edit.
    restored = dict(project, rev=2)
    save(client, restored)
    assert client.get(url).json() == dict(project, rev=3)
    assert client.get(url, params={"rev": 2}).json()["name"] == results[200]


def test_quoted_dialogue_keeps_speaker_without_leaking_into_narration(client):
    response = client.post(
        "/api/split",
        json={"story": "甲：“听见吗？我来了！”门开了。", "mode": "sentence"},
    )
    response.raise_for_status()
    spoken, narration = response.json()
    assert (spoken["speaker"], spoken["dialogue"]) == ("甲", "听见吗？我来了！")
    assert narration["speaker"] == narration["dialogue"] == ""


@pytest.mark.parametrize("invalid", ["missing", "failed", "all_na", "no_media"])
def test_bad_review_cannot_be_approved(client, project, invalid):
    shot = project["shots"][0]
    approve(shot)
    assert len(shot["checks"]) == 12
    if invalid == "missing":
        del shot["checks"]["动作完成"]
    elif invalid == "failed":
        shot["checks"]["动作完成"] = "失败"
    elif invalid == "all_na":
        shot["checks"] = dict.fromkeys(shot["checks"], "不适用")
    else:
        shot["video"] = shot["image"] = ""
    assert client.post("/api/save", json={"project": project}).status_code == 422
    assert client.get(f"/api/project/{project['id']}").json()["rev"] == 1


def test_cross_shot_state_uses_only_approved_observations(client, project):
    tree, pending, rejected, last = project["shots"][4:]
    approve(tree)
    tree["confirmed"] = "苹果.位置=树上"
    pending.update(after="苹果.位置=地面", observed="苹果.位置=地面", confirmed="苹果.位置=地面")
    rejected.update(review="退回", confirmed="苹果.位置=水中")
    last.update(before="苹果.位置=手中", after="苹果.位置=手中")
    report = client.post("/api/audit", json=project).json()
    assert report["shots"][-1]["prior"] == {"苹果.位置": "树上"}
    assert any("入镜冲突" in issue for issue in report["shots"][-1]["issues"])
    assert report["world"] == {"苹果.位置": "树上"}

    last.update(before="苹果.位置=树上", confirmed="苹果.位置=手中")
    approve(last)
    save(client, project)
    report = client.post("/api/audit", json=project).json()
    assert report["shots"][-1]["issues"] == []
    assert report["world"] == {"苹果.位置": "手中"}


def test_upload_rejects_renamed_video_and_damaged_image(client):
    clip = client.get("/sample/01.mp4")
    clip.raise_for_status()
    for data in (clip.content, bytes.fromhex("ffd8ff")):
        response = client.post("/api/upload", files={"file": ("image.jpg", data)})
        assert response.status_code == 422
