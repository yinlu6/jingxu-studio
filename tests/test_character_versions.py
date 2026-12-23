"""Local character revisions, offline handoff, and the existing image adapter."""

import json
import zipfile
from copy import deepcopy
from io import BytesIO

import pytest

from . import test_adapters
from .helpers import approve, run_job, save

mock_service = test_adapters.mock_service
media_output = test_adapters.media_output


@pytest.fixture
def role(client, project):
    from core import uid

    a = {
        "id": uid(),
        "name": "测试角色",
        "type": "角色",
        "tags": "示例",
        "credit": "测试底图",
        "image": "/sample/01.jpg",
        "prompt": "保留上衣",
        "roleDraft": {
            "base": 0,
            "prompt": "深色外套",
            "feedback": "保留面部特征",
            "reference": "/sample/02.jpg",
            "credit": "测试新参考",
        },
    }
    project["assets"].append(a)
    first, second, other = project["shots"][:3]
    first["characters"].append(a["name"])
    second["refs"] = [a["id"]]
    for s in (first, second, other):
        approve(s)
        s["train"] = True
    save(client, project)
    return a


def preview(client, project, role, action, **params):
    return client.post(
        "/api/role/preview",
        json={
            "pid": project["id"],
            "rev": project["rev"],
            "role": role["id"],
            "action": action,
            **params,
        },
    )


def test_import_compare_restore_preserves_clip_bytes_and_approval_scope(client, project, role):
    from core import local

    upload = client.post(
        "/api/upload",
        files={"file": ("candidate.jpg", local("/sample/03.jpg").read_bytes(), "image/jpeg")},
    )
    upload.raise_for_status()
    image = upload.json()["url"]
    plan = preview(client, project, role, "import", image=image)
    plan.raise_for_status()
    candidate = plan.json()
    assert candidate["shots"] == project["shots"]
    asset = candidate["assets"][-1]
    assert asset["active"] == 0 and asset["image"] == role["image"]
    assert asset["versions"][1]["feedback"] == role["roleDraft"]["feedback"]
    assert asset["versions"][1]["reference"] == "/sample/02.jpg"
    assert client.get(f"/api/project/{project['id']}").json() == project
    save(client, candidate)
    assert preview(client, project, role, "adopt", version=1).status_code == 409
    changed = preview(client, candidate, role, "adopt", version=1).json()
    assert changed["assets"][-1]["image"] == image
    assert changed["assets"][-1]["credit"] == "测试新参考"
    assert changed["shots"][2:] == project["shots"][2:]
    for i, shot in enumerate(changed["shots"][:2]):
        assert shot["review"] == "待审" and not shot["train"]
        assert "服装" not in shot["checks"] and "身份" not in shot["checks"]
        assert "动作完成" in shot["checks"]
        for key in ("video", "image", "endImage", "poster", "candidates", "audio", "refs"):
            assert shot[key] == project["shots"][i][key]
        issues = client.post("/api/audit", json=changed).json()["shots"][i]["issues"]
        assert any("原片未变" in msg for msg in issues)
    save(client, changed)
    restored = preview(client, changed, role, "adopt", version=0).json()
    assert restored["assets"][-1]["image"] == role["image"]
    assert restored["assets"][-1]["prompt"] == role["prompt"]
    assert restored["assets"][-1]["credit"] == role["credit"]
    assert restored["assets"][-1]["versions"] == asset["versions"]
    save(client, restored)


def test_character_brief_contains_only_requested_assets_and_originals(client, project, role):
    from core import local

    draft = preview(client, project, role, "import", image="/sample/03.jpg").json()
    save(client, draft)
    adopted = preview(client, draft, role, "adopt", version=1).json()
    adopted["assets"][-1]["roleDraft"] = {**role["roleDraft"], "base": 1}
    save(client, adopted)
    job = run_job(client, adopted, "role_zip", role=role["id"])
    artifact = client.get("/exports/" + job["result"]["zip"])
    artifact.raise_for_status()
    with zipfile.ZipFile(BytesIO(artifact.content)) as z:
        info = json.loads(z.read("character.json"))
        assert info["baseVersion"] == info["activeVersion"] == 2
        assert z.read(info["images"]["base"]) == local("/sample/03.jpg").read_bytes()
        assert z.read(info["images"]["reference"]) == local("/sample/02.jpg").read_bytes()
        assert z.read(info["images"]["original"]) == local("/sample/01.jpg").read_bytes()
        assert set(z.namelist()) == {
            "base.jpg",
            "reference.jpg",
            "original.jpg",
            "prompt.txt",
            "character.json",
            "README.txt",
        }
        assert "保留面部特征" in z.read("prompt.txt").decode("utf-8")


def test_character_model_requires_confirmation_and_isolated_request(
    client, project, role, mock_service
):
    calls, response = mock_service
    cfg = client.get("/api/home").json()["slots"]["image"]
    params = {"role": role["id"], "slot": "image", "expected": cfg}
    rejected = client.post(
        "/api/jobs",
        json=dict(
            kind="model",
            pid=project["id"],
            rev=project["rev"],
            **params,
        ),
    )
    assert rejected.status_code == 422 and not calls
    response["outputs"] = [media_output({**role, "image": "/sample/04.jpg"}, "jpg")]
    job = run_job(client, project, "model", confirmed=True, **params)
    (request,) = calls
    assert request["operation"] == "image" and "story" not in request
    (row,) = request["shots"]
    assert row["id"] == role["id"] and row["image"] == "/sample/01.jpg"
    assert "保留面部特征" in row["prompt"]
    assert set(request["files"]) == {"/sample/01.jpg", "/sample/02.jpg"}
    assert "outputs" not in job["result"]
    assert client.get(f"/api/project/{project['id']}").json() == project
    result = preview(client, project, role, "collect", job=job["id"]).json()
    new = result["assets"][-1]["versions"][1]
    assert new["source"] == "模型 · fixture" and new["job"] == job["id"]
    save(client, result)
    assert preview(client, result, role, "collect", job=job["id"]).status_code == 422
    assert result["assets"][-1]["active"] == 0


def test_shot_requests_exclude_version_notes(client, project, role, mock_service):
    calls, response = mock_service
    shot = project["shots"][1]
    response["outputs"] = [media_output(shot, "jpg")]
    run_job(client, project, "model", slot="image", shot=shot["id"])
    asset = calls[0]["shots"][0]["assets"][0]
    assert "roleDraft" not in asset and "versions" not in asset
    assert "/sample/02.jpg" not in calls[0]["files"]


@pytest.mark.parametrize(
    "key,value",
    [
        ("base", 8),
        ("reference", "/sample/01.mp4"),
        ("reference", "/media/../outside.jpg"),
        ("prompt", []),
    ],
)
def test_role_draft_rejects_bad_version_or_reference(client, project, role, key, value):
    invalid = deepcopy(project)
    invalid["assets"][-1]["roleDraft"][key] = value
    assert client.post("/api/save", json={"project": invalid}).status_code == 422
    assert preview(client, project, role, "import", image="/sample/01.mp4").status_code == 422
    assert preview(client, project, role, "adopt", version=-1).status_code == 422
