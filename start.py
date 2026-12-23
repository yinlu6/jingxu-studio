"""从源码启动镜序。仅首次运行或依赖有变化时安装。"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON = Path("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def ready(folder):
    if not (folder / "pyvenv.cfg").is_file() or not (folder / PYTHON).is_file():
        return False
    # 用目标解释器检查已安装的固定版本，无需访问包索引。
    check = """
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
try:
    for line in Path('requirements.txt').read_text(encoding='utf-8').splitlines():
        if line.strip() and not line.startswith('#'):
            name, pin = line.strip().split('==')
            if version(name) != pin:
                raise SystemExit(1)
except PackageNotFoundError:
    raise SystemExit(1)
"""
    return subprocess.run([folder / PYTHON, "-c", check], cwd=ROOT).returncode == 0


def backend():
    # 兼容手动安装的开发环境，缺包时使用托管环境，保留原环境。
    folder = ROOT / "runtime/.venv"
    if not folder.exists():
        existing = ROOT / ".venv"
        if ready(existing):
            return existing / PYTHON
        print("正在创建镜序运行环境…", flush=True)
        run(sys.executable, "-m", "venv", folder)
    if not (folder / "pyvenv.cfg").is_file():
        raise SystemExit("runtime/.venv 不是虚拟环境，请检查该目录。")
    python = folder / PYTHON
    if not ready(folder):
        print("正在安装 Python 依赖…", flush=True)
        run(python, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt")
    return python


def frontend():
    src = ROOT / "src"
    lock = src / "node_modules/.package-lock.json"
    bundle = ROOT / "static/app.js"
    install = not lock.is_file() or any(
        (src / name).stat().st_mtime_ns > lock.stat().st_mtime_ns
        for name in ("package.json", "package-lock.json")
    )
    if (
        not install
        and bundle.is_file()
        and all(
            path.stat().st_mtime_ns <= bundle.stat().st_mtime_ns
            for path in src.iterdir()
            if path.is_file()
        )
    ):
        return
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise SystemExit("构建界面需要 Node.js 和 npm，请安装后重试。")
    if install:
        print("正在安装界面依赖…", flush=True)
        run(npm, "--prefix", "src", "ci", "--include=dev", "--no-audit", "--no-fund")
    print("正在构建界面…", flush=True)
    run(npm, "--prefix", "src", "run", "build")


def main(argv=None):
    parser = argparse.ArgumentParser(description="启动镜序漫剧工作台")
    parser.add_argument("--cloud", action="store_true", help="启动时在终端输入百炼北京密钥")
    args = parser.parse_args(argv)
    python = backend()
    frontend()
    run(python, "server.py", *(["--cloud"] if args.cloud else []))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"启动失败，请检查上方提示后重试。{exc}") from None
