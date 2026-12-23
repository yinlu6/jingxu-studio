"""启动流程测试只使用临时目录，不访问包索引或启动真实服务。"""

import os
import subprocess
import sys

import pytest

import start


@pytest.fixture
def launch(tmp_path, monkeypatch):
    monkeypatch.setattr(start, "ROOT", tmp_path)
    monkeypatch.setattr(start.shutil, "which", lambda name: name)
    src = tmp_path / "src"
    src.mkdir()
    for name in ("package.json", "package-lock.json", "app.jsx"):
        (src / name).touch()
    (tmp_path / "static").mkdir()
    calls = []

    def run(*args):
        calls.append(args)
        if "venv" in args:
            folder = args[-1]
            (folder / start.PYTHON).parent.mkdir(parents=True)
            (folder / start.PYTHON).touch()
            (folder / "pyvenv.cfg").touch()
        elif "pip" in args:
            (args[0].parent.parent / "installed").touch()
        elif "ci" in args:
            (src / "node_modules").mkdir(exist_ok=True)
            (src / "node_modules/.package-lock.json").touch()
        elif "build" in args:
            (tmp_path / "static/app.js").touch()

    monkeypatch.setattr(start, "run", run)
    monkeypatch.setattr(start, "ready", lambda folder: (folder / "installed").exists())
    return calls


def test_setup_then_offline_restart(tmp_path, launch):
    (tmp_path / ".venv").mkdir()
    start.main(["--cloud"])
    python = tmp_path / "runtime/.venv" / start.PYTHON
    create, install, ci, build, serve = launch
    assert "venv" in create and not list((tmp_path / ".venv").iterdir())
    assert install[0] == python and install[-2:] == ("-r", "requirements.txt")
    assert "ci" in ci and build[-2:] == ("run", "build")
    assert serve == (python, "server.py", "--cloud")

    launch.clear()
    start.main([])
    assert launch == [(python, "server.py")]


def test_rebuild_only_changed_sources(tmp_path, launch):
    start.main([])
    launch.clear()
    os.utime(tmp_path / "static/app.js", (1, 1))
    start.main([])
    assert len(launch) == 2 and launch[0][-1] == "build"
    launch.clear()
    os.utime(tmp_path / "src/node_modules/.package-lock.json", (1, 1))
    start.main([])
    assert len(launch) == 3 and "ci" in launch[0] and launch[1][-1] == "build"


def test_installed_versions(tmp_path, monkeypatch):
    monkeypatch.setattr(start, "ROOT", tmp_path)
    monkeypatch.setattr(start, "PYTHON", sys.executable)
    (tmp_path / "pyvenv.cfg").touch()
    for requirement, expected in ((f"pytest=={pytest.__version__}", True), ("pytest==0", False)):
        (tmp_path / "requirements.txt").write_text(requirement)
        assert start.ready(tmp_path) is expected


def test_build_failure_prevents_start(launch, monkeypatch):
    def fail(*args):
        if "build" in args:
            raise subprocess.CalledProcessError(1, args)
        launch.append(args)

    monkeypatch.setattr(start, "run", fail)
    monkeypatch.setattr(start, "backend", lambda: sys.executable)
    with pytest.raises(subprocess.CalledProcessError):
        start.main([])
    assert all("server.py" not in command for command in launch)
