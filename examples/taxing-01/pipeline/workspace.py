"""Select an extracted production folder, separate from this source checkout."""

import argparse
import os
from pathlib import Path


def select_workspace(allow_selection=False):
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="解压后的制作资料目录。脚本从此目录读写素材。",
    )
    if allow_selection:
        parser.add_argument("shots", nargs="*", help="两位镜号，如 07 11。不填则处理全片。")
    args = parser.parse_args()
    path = args.root.expanduser().resolve()
    if not (path / "episode.json").is_file():
        parser.error("制作目录应直接包含 episode.json")
    selected = getattr(args, "shots", [])
    if any(s not in {f"{i:02d}" for i in range(1, 37)} for s in selected):
        parser.error("请用 01 到 36 的两位镜号选择镜头")
    os.chdir(path)
    return path, selected
