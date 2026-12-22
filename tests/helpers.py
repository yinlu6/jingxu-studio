"""Exercise the HTTP API, including the same job polling used by the web UI."""

from time import monotonic, sleep


def approve(shot):
    from core import REVIEW_FIELDS

    # The film extract has no spoken dialogue. These marks are test inputs.
    shot["review"] = "通过"
    shot["checks"] = {
        key: "不适用" if key in {"说话人", "口型同步"} else "通过" for key in REVIEW_FIELDS
    }


def save(client, project):
    response = client.post("/api/save", json={"project": project})
    response.raise_for_status()
    project["rev"] = response.json()["rev"]


def run_job(client, project, kind, *, succeeds=True, **parameters):
    pid, rev = project["id"], project["rev"]
    response = client.post("/api/jobs", json={"kind": kind, "pid": pid, "rev": rev, **parameters})
    response.raise_for_status()
    job_id = response.json()["id"]
    deadline = monotonic() + 180
    while monotonic() < deadline:
        response = client.get(f"/api/jobs/{pid}")
        response.raise_for_status()
        job = next(item for item in response.json() if item["id"] == job_id)
        if job["status"] not in {"等待", "运行"}:
            assert job["status"] == ("完成" if succeeds else "失败"), job["descr"]
            if succeeds:
                assert job["result"]["rev"] == rev
            else:
                assert job["result"] is None
            return job
        sleep(0.05)
    raise AssertionError(f"Timed out waiting for {kind} job {job_id}")
