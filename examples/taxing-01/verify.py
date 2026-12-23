"""Cross-check the text example, optionally against an unextracted production ZIP."""

import argparse
import csv
import hashlib
import json
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check(ok, key):
    if not ok:
        raise ValueError(f"请检查 {key}")


def read(name):
    return (HERE / name).read_text(encoding="utf-8-sig")


def stamp(frame):
    ms = round(frame * 1000 / 24)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def verify(package=None):
    ep = json.loads(read("episode.json"))
    cast = json.loads(read("cast/prompts.json"))
    voices = json.loads(read("voice/index.json"))
    sheets = json.loads(read("image-prompts.json"))
    art = {s["name"] for s in sheets}
    paths = {s["image"] for s in sheets}
    check(len(art) == len(paths) == 22, "images")
    check(len(voices) == 26 and len(cast) == 4, "voice/index.json, cast/prompts.json")
    check(
        all(set(s["references"]) <= paths and s["prompt"].strip() for s in sheets),
        "image-prompts.json",
    )
    check(ep["script"] in read("剧本与分镜.txt"), "剧本与分镜.txt")
    table = list(csv.DictReader(read("分镜表.csv").splitlines()))
    schedule = read("pipeline/cuts.tsv").splitlines()
    check(len(ep["shots"]) == len(table) == len(schedule) == 36, "分镜数量")
    pos = 0
    captions = []
    ids = set()
    for n, (shot, row, line) in enumerate(zip(ep["shots"], table, schedule, strict=True), 1):
        sid = shot["id"]
        check(sid == f"{n:02d}" == row["镜号"], sid)
        check(shot["frames"] == int(row["帧数"]) and shot["start"] == pos, sid)
        check(row["台词"] == shot["line"] and row["镜头提示词"] == shot["prompt"], sid)
        cut = line.split("|")
        check(len(cut) == 13 and cut[0] == shot["name"] and int(cut[1]) == shot["frames"], sid)
        check(sum(f for _, _, f in shot["art"]) == shot["frames"], sid)
        for name, index, length in shot["art"]:
            check(name in art and index >= 1 and length > 0, sid)
        if shot["voice"]:
            ids.add(shot["voice"])
            voice = voices[shot["voice"] - 1]
            check(voice["line"] == shot["line"] and voice["sample_rate"] == 48000, sid)
            check(voice["samples"] <= (shot["frames"] - shot["offset"]) * 2000, sid)
        for start, end, text in shot["cues"]:
            check(0 <= start < end <= shot["frames"], sid)
            captions.append(
                f"{len(captions) + 1}\n{stamp(pos + start)} --> {stamp(pos + end)}\n{text}"
            )
        pos += shot["frames"]
    check(ids == set(range(1, 27)), "配音编号")
    check("\n\n".join(captions) == read("timed.srt").strip(), "timed.srt")
    check(pos == 2098, "帧数")
    print(
        f"{len(table)} 镜  {pos} 帧  {len(captions)} 条字幕  {len(voices)} 句配音  {len(art)} 张原画表"
    )
    if not package:
        return
    paths.update(f"shots/{n:02d}.mp4" for n in range(1, 37))
    paths.update(f"voice/{n:02d}.wav" for n in range(1, 27))
    paths.update(f"cast/{name}.png" for name in ("lu", "zhang", "woman", "girl"))
    paths.update([cast["陆隐"]["old"], "mix/master.wav", "mix/foley.wav"])
    with zipfile.ZipFile(package) as z:
        hashes = json.loads(z.read("sha256.json"))
        for name in sorted(paths):
            with z.open(name) as f:
                check(hashlib.file_digest(f, "sha256").hexdigest() == hashes[name], name)
        for name in [
            "episode.json",
            "cast/prompts.json",
            "image-prompts.json",
            "voice/index.json",
            "pipeline/cuts.tsv",
            "timed.srt",
            "分镜表.csv",
            "剧本与分镜.txt",
        ]:
            check(read(name).splitlines() == z.read(name).decode("utf-8-sig").splitlines(), name)
    print(f"制作资料中的 {len(paths)} 份媒体和 8 项文本资料一致")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, help="原画分镜配音与制作资料 ZIP")
    verify(parser.parse_args().zip)
