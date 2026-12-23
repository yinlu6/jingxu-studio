"""Import an episode over Jingxu's local HTTP API, with no model calls."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
FPS = 24
CAST = {
    "陆隐": "cast/lu.png",
    "张桐": "cast/zhang.png",
    "神秘女子": "cast/woman.png",
    "小女孩": "cast/girl.png",
}
PREFIX = "踏星-第01集-陆隐"
ARCHIVE = "踏星-第01集-镜序工程.zip"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def as_json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def run(args, timeout=300):
    r = subprocess.run(
        args,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if r.returncode:
        raise RuntimeError(
            r.stderr.decode("utf-8", "replace")[-1000:]
            or r.stdout.decode("utf-8", "replace")[-1000:]
            or str(args[0])
        )
    return r


def probe(path, frames, target=None, poster_at=None):
    """Decode picture and optional sound. Grab the representative and final frame."""
    args = [
        FF,
        "-nostdin",
        "-hide_banner",
        "-xerror",
        "-abort_on",
        "empty_output",
        "-threads",
        "2",
        "-protocol_whitelist",
        "file,pipe",
        "-i",
        str(path),
        "-nostats",
        "-progress",
        "pipe:1",
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-fps_mode",
        "passthrough",
        "-f",
        "null",
        "-",
    ]
    if target is not None:
        index = max(0, min(frames - 2, int(frames // 2 if poster_at is None else poster_at)))
        args.extend(
            [
                "-map",
                "0:v:0",
                "-vf",
                f"select='eq(n,{index})+eq(n,{frames - 1})'",
                "-fps_mode",
                "passthrough",
                "-threads",
                "1",
                "-q:v",
                "2",
                "-y",
                str(target / "%d.jpg"),
            ]
        )
    r = run(args)
    inputs = r.stderr.decode("utf-8", "replace").split("Stream mapping:")[0]
    video = re.search(r"Stream #0:\d+[^\n]+Video: h264[^\n]+", inputs)
    check(
        video and "720x1280" in video[0] and re.search(r"\b24(?:\.0+)? fps", video[0]),
        f"请检查画幅、编码或帧率 {path.name} {inputs[-800:]}",
    )
    has_audio = bool(re.search(r"Stream #0:\d+[^\n]+Audio:", inputs))
    counts = re.findall(rb"(?m)^frame=\s*(\d+)", r.stdout)
    check(counts and int(counts[-1]) == frames, f"{path.name} 应为 {frames} 帧，得到 {counts[-1:]}")
    if target is not None:
        check(all((target / f"{k}.jpg").is_file() for k in (1, 2)), f"{path.name} 取帧失败")
    return has_audio


def texts(value):
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    return [x.strip() for x in re.split(r"[,，、；;]", value or "") if x.strip()]


def cast_prompts(root):
    config = root / "cast/prompts.json"
    prompts = load_json(config) if config.is_file() else {}
    rows = {}
    for name, filename in CAST.items():
        value = prompts.get(name, prompts.get(Path(filename).stem, ""))
        row = value if isinstance(value, dict) else {"prompt": value}
        if row.get("old"):
            check(
                re.fullmatch(r"cast/[a-zA-Z0-9_.-]+\.(?:png|jpg|jpeg|webp)", row["old"]),
                "初稿路径无效",
            )
        rows[name] = row
    return rows


def local_paths(root, shots, prompts):
    names = list(CAST.values()) + ["shots/" + s["id"] + ".mp4" for s in shots]
    names.extend(r["old"] for r in prompts.values() if r.get("old"))
    mapping = load_json(root / "media-map.json") if (root / "media-map.json").exists() else None
    checksums = load_json(root / "sha256.json") if mapping else None
    paths, hashes = {}, {}
    for name in names:
        rel = mapping[name] if mapping else name
        p = (root / rel).resolve()
        check(p.is_relative_to(root) and p.is_file(), "找不到项目内素材 " + name)
        check(
            p.suffix.lower() == Path(name).suffix and 0 < p.stat().st_size <= 524288000,
            "无效素材 " + name,
        )
        paths[name], hashes[name] = p, sha(p)
        if mapping:
            check(checksums[rel] == hashes[name], "素材校验失败 " + name)
    return paths, hashes


class Studio:
    def __init__(self, port, location):
        import httpx

        self.base = f"http://127.0.0.1:{port}"
        self.client = httpx.Client(
            base_url=self.base,
            trust_env=False,
            timeout=180,
            headers={"Origin": self.base, "X-Jingxu": "1"},
        )
        check(self.get("health").get("app") == "jingxu", "端口未运行镜序")
        if location:
            key = hashlib.sha256(str(location).lower().encode()).hexdigest()[:20]
            check(self.get("instance")["instance"] == key, "端口绑定到另一份工作台")

    def get(self, route):
        r = self.client.get("/api/" + route)
        r.raise_for_status()
        return r.json()

    def post(self, route, data=None, files=None):
        r = self.client.post("/api/" + route, json=data, files=files)
        if r.status_code != 200:
            raise RuntimeError(f"{route} HTTP {r.status_code} {r.text[:350]}")
        return r.json()

    def upload(self, path):
        with path.open("rb") as f:
            return self.post("upload", files={"file": (path.name, f, "application/octet-stream")})

    def submit(self, kind, project):
        pid, rev = project["id"], project["rev"]
        return self.post("jobs", {"kind": kind, "pid": pid, "rev": rev})["id"]

    def wait(self, project, ids):
        until = time.monotonic() + 1800
        prev = ""
        while time.monotonic() < until:
            all_jobs = self.get("jobs/" + project["id"])
            jobs = [j for j in all_jobs if j["id"] in ids]
            check(len(jobs) == len(ids), "未找到导出任务")
            status = "  ".join(j["kind"] + " · " + j["descr"] for j in jobs)
            if prev != status:
                print(status, flush=True)
                prev = status
            check(all(j["status"] in ["等待", "运行", "完成"] for j in jobs), status)
            if all(j["status"] == "完成" for j in jobs):
                check(all(j["result"]["rev"] == project["rev"] for j in jobs), "任务版本不符")
                return {k: v for j in jobs for k, v in j["result"].items()}
            time.sleep(0.8)
        raise TimeoutError("任务尚未完成，请在工作台中检查任务")

    def download(self, name, path):
        check(re.fullmatch(r"[0-9a-f]{16}\.(?:mp4|srt|zip|txt)", name), "无效导出名")
        with self.client.stream("GET", "/exports/" + name) as r, path.open("wb") as f:
            r.raise_for_status()
            for chunk in r.iter_bytes():
                f.write(chunk)


def subtitle_field(shot, source_srt):
    # Hold original punctuation in sourceText. Mirror one timed caption per UI line.
    cues = shot.get("cues") or []
    if (
        cues
        and source_srt
        and all(
            isinstance(cue, list)
            and len(cue) >= 3
            and isinstance(cue[2], str)
            and cue[2]
            and cue[2] in source_srt
            for cue in cues
        )
    ):
        return "\n".join(cue[2] for cue in cues)
    return shot.get("line") or ""


def import_into(studio, ep, paths, key, temp, state, prompts, source_srt):
    shots = ep["shots"]
    sources = []
    for s in shots:
        line = s.get("line") or ""
        speaker = s.get("speaker") or ""
        action = " ".join(s["action"].splitlines())
        cue = "　" + speaker + "「" + " ".join(line.splitlines()) + "」" if line else ""
        sources.append("〔" + s["id"] + "〕" + action + cue)
    story = "\n".join(sources)

    def prepare(s):
        target = temp / s["id"]
        target.mkdir()
        return probe(paths["shots/" + s["id"] + ".mp4"], s["frames"], target, s.get("posterFrame"))

    print(f"检查 {len(shots)} 个分镜的音视频与帧数", flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        audio = list(pool.map(prepare, shots))
    print("含音轨镜头", sum(audio), "/", len(shots), flush=True)

    def upload(s):
        target = temp / s["id"]
        movie = studio.upload(paths["shots/" + s["id"] + ".mp4"])
        poster = studio.upload(target / "1.jpg")
        last = studio.upload(target / "2.jpg")
        return {
            "video": movie["url"],
            "image": movie["image"],
            "poster": poster["url"],
            "endImage": last["url"],
        }

    refs = {}
    for name, path in CAST.items():
        ref = studio.upload(paths[path])["url"]
        data = prompts[name]
        latest = {
            "image": ref,
            "prompt": data.get("prompt", ""),
            "source": "设定稿",
            "credit": "AI 辅助绘制的角色设定参考图",
        }
        versions = [latest]
        if data.get("old"):
            old = studio.upload(paths[data["old"]])["url"]
            versions.insert(
                0,
                {
                    "image": old,
                    "prompt": data.get("oldPrompt", ""),
                    "source": "初稿",
                    "credit": latest["credit"],
                },
            )
            latest.update(source="导入改稿", feedback=data.get("feedback", ""), base=0)
        refs[name] = {
            "id": uuid.uuid4().hex[:16],
            "name": name,
            "image": ref,
            "type": "角色",
            "tags": name + "、角色设定",
            "prompt": latest["prompt"],
            "versions": versions,
            "active": len(versions) - 1,
            "credit": "AI 辅助绘制的角色设定参考图",
            "origin": "",
        }
    media = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for index, row in enumerate(pool.map(upload, shots), 1):
            print("导入镜头", index, "/", len(shots), flush=True)
            media.append(row)
    project = studio.post("create", {"name": ep["title"], "story": story, "mode": "paragraph"})
    check(len(project["shots"]) == len(shots), "拆分镜头数量与脚本不符")
    credit = ep.get("credit") or (
        ep["title"]
        + "　根据所提供的《踏星》第一章改编的本地动态漫样片。剧本、分镜与图像由 AI 辅助创作，"
        "镜序工作台合成，供本机审片。"
    )
    project.update(
        story=ep.get("script") or story,
        assets=list(refs.values()),
        ratio="9:16",
        credit=credit,
        style=ep.get("style") or "末世科幻 · 竖屏动态漫画",
        meta={
            "importKey": key,
            "fps": FPS,
            "clipsWithSoundTrack": sum(audio),
            "kind": "motion-comic",
            "annotationOrigin": "剧本、镜头设计及本地动画，保留人工审片环节。",
        },
    )
    for index, (x, s, m) in enumerate(zip(project["shots"], shots, media, strict=True)):
        characters = texts(s.get("cast"))
        links = [r["id"] for n, r in refs.items() if any(n in name for name in characters)]
        x.update(
            title=s["name"],
            description=s["action"],
            scene=s["scene"],
            camera=s["camera"],
            characters=characters,
            props=texts(s.get("props")),
            refs=links,
            dialogue=subtitle_field(s, source_srt),
            speaker=s.get("speaker") or "",
            before=s.get("before") or "",
            after=s.get("after") or "",
            prompt=s.get("prompt") or s["action"],
            blocking=s.get("blocking") or "",
            strategy="本地动画",
            duration=s["frames"] / FPS,
            frames=s["frames"],
            trim=0,
            sourceText=sources[index],
            review="待审",
            train=False,
            checks={},
            confirmed="",
            tags="第 1 集、动态漫",
            **m,
        )
    if source_srt:
        project["meta"]["subtitles"] = {
            "srt": source_srt,
            "timing": [
                [s[k] for k in ("id", "trim", "duration", "speaker", "dialogue", "video", "audio")]
                for s in project["shots"]
            ],
        }
    audit = studio.post("audit", project)
    for i, row in enumerate(audit["shots"], 1):
        if row["issues"]:
            print(f"第 {i} 镜规则提示", row["issues"])
    saved = studio.post("save", {"project": project, "label": "导入角色设定、分镜视频及首尾帧"})
    project = studio.get("project/" + project["id"])
    check(project["rev"] == saved["rev"], "项目已另存新版本，已停止自动操作")
    state.write_text(as_json({"id": project["id"], "rev": project["rev"]}), encoding="utf8")
    return project


def archive(path, root, project, shots, mapping):
    with zipfile.ZipFile(path, "a", compression=zipfile.ZIP_STORED) as z:
        checksums = json.loads(z.read("sha256.json"))
        check(json.loads(z.read("project.json")) == project, "导出内容与本次导入不同")
        check(len(z.read("captions.jsonl").splitlines()) == len(shots), "JSONL 行数异常")
        for name, digest in checksums.items():
            check(hashlib.sha256(z.read(name)).hexdigest() == digest, "工程包校验失败 " + name)
        check(set(mapping.values()) <= set(checksums), "媒体映射不完整")
        z.write(root / "episode.json", "episode.json")
        if (root / "cast/prompts.json").is_file():
            z.write(root / "cast/prompts.json", "cast/prompts.json")
        if (root / "timed.srt").is_file():
            z.write(root / "timed.srt", "timed.srt")
        z.writestr("media-map.json", as_json(mapping))
        z.write(Path(__file__), "import_episode.py")
        z.write(HERE / "快速导入.md", "快速导入.md")
    with zipfile.ZipFile(path) as z:
        check(z.testzip() is None, "ZIP 文件损坏")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--studio", type=Path, help="镜序桌面安装目录。未启动时静默启动。")
    parser.add_argument("--port", type=int, help="源码工作台端口，默认 18765。便携版默认为 18769。")
    parser.add_argument(
        "--root", type=Path, default=HERE, help="解压后的制作资料或工程包目录，默认与脚本同目录"
    )
    parser.add_argument("--out", type=Path, help="保存视频、字幕、署名与可移机的 ZIP")
    parser.add_argument("--fresh", action="store_true", help="保留原有版本，另建项目")
    args = parser.parse_args()
    studio_dir = args.studio.resolve() if args.studio else None
    if args.port is None:
        args.port = 18769 if studio_dir else 18765
    check(1 <= args.port < 65536, "端口无效")
    if studio_dir:
        check(args.port == 18769, "桌面版使用 18769 端口")
        sys.path.insert(0, str(studio_dir / "vendor"))
        run(
            [
                str(studio_dir / "runtime/python.exe"),
                "-B",
                "-X",
                "utf8",
                str(studio_dir / "launch.py"),
                "--quiet",
            ]
        )
    import imageio_ffmpeg

    global FF
    FF = imageio_ffmpeg.get_ffmpeg_exe()
    root = args.root.resolve()
    ep = load_json(root / "episode.json")
    shots = ep["shots"]
    check(1 <= len(shots) <= 1000 and ep["title"].strip(), "缺少镜头或标题")
    for s in shots:
        s["id"] = str(s["id"]).zfill(2)
        check(re.fullmatch(r"[0-9]{2,4}", s["id"]), "镜号错误")
        check(type(s["frames"]) is int and 2 <= s["frames"] <= 14400, "帧数无效")
        check(
            all(
                isinstance(s.get(k), str) and s[k].strip()
                for k in ["name", "action", "camera", "scene"]
            ),
            "镜头信息不全 " + s["id"],
        )
    check(len({s["id"] for s in shots}) == len(shots), "重复镜号")
    prompts = cast_prompts(root)
    paths, hashes = local_paths(root, shots, prompts)
    source_srt = (
        (root / "timed.srt").read_text(encoding="utf-8-sig")
        if (root / "timed.srt").is_file()
        else ""
    )
    key = hashlib.sha256(as_json([ep, hashes, prompts, source_srt]).encode()).hexdigest()
    studio = Studio(args.port, studio_dir)
    state = root / (".jx-" + key[:12] + "-" + str(args.port) + ".json")
    old = load_json(state) if not args.fresh and state.exists() else {}
    ids = [p["id"] for p in studio.get("home")["projects"]]
    with tempfile.TemporaryDirectory(prefix="jx-episode-") as tmp:
        temp = Path(tmp)
        if old.get("id") in ids:
            project = studio.get("project/" + old["id"])
            check(
                project["rev"] == old["rev"] and key == project["meta"]["importKey"],
                "已导入的工程有人工修改。如需新副本请添加 --fresh 参数。",
            )
        else:
            project = import_into(studio, ep, paths, key, temp, state, prompts, source_srt)

        pid = project["id"]
        url = studio.base + "/?project=" + pid
        print("项目链接", url, flush=True)
        if studio_dir:
            (studio_dir / "data/preferred.json").write_text(as_json({"id": pid}), encoding="utf8")
        ids = [
            studio.submit(kind, project)
            for kind in (["draft", "project"] if args.out else ["draft"])
        ]
        result = studio.wait(project, ids)
        movie = temp / (PREFIX + ".mp4")
        studio.download(result["mp4"], movie)
        frames = sum(s["frames"] for s in shots)
        audio = probe(movie, frames)
        check(not project["meta"].get("clipsWithSoundTrack") or audio, "合成后音轨缺失")
        report = {
            "id": pid,
            "rev": project["rev"],
            "url": url,
            "jobs": ids,
            "watch": studio.base + "/exports/" + result["mp4"],
            "shots": len(shots),
            "clipsWithSoundTrack": project["meta"].get("clipsWithSoundTrack"),
            "frames": frames,
            "seconds": result["seconds"],
            "sha256": sha(movie),
            "result": result,
        }
        if args.out:
            out = args.out.resolve()
            out.mkdir(parents=True, exist_ok=True)
            package = temp / ARCHIVE
            studio.download(result["zip"], package)
            mapping = {
                path: a["image"].lstrip("/")
                for name, path in CAST.items()
                for a in project["assets"]
                if a["name"] == name
            }
            for s, x in zip(shots, project["shots"], strict=True):
                mapping["shots/" + s["id"] + ".mp4"] = x["video"].lstrip("/")
            for a in project["assets"]:
                old_file = prompts.get(a["name"], {}).get("old")
                if old_file:
                    mapping[old_file] = a["versions"][0]["image"].lstrip("/")
            archive(package, root, project, shots, mapping)
            credit = temp / (PREFIX + ".txt")
            studio.download(result["credits"], credit)
            sub = temp / (PREFIX + ".srt")
            if (root / "timed.srt").is_file():
                if "srt" in result:
                    studio.download(result["srt"], sub)
                    check(
                        sub.read_text(encoding="utf-8-sig") == source_srt,
                        "字幕导出后精细时间轴发生变化",
                    )
                shutil.copyfile(root / "timed.srt", sub)
            elif "srt" in result:
                studio.download(result["srt"], sub)
            for item in (package, movie, credit, sub):
                if item.exists():
                    staging = out / ("." + uuid.uuid4().hex + ".part")
                    shutil.copyfile(item, staging)
                    staging.replace(out / item.name)
            check(sha(out / movie.name) == report["sha256"], "复制视频后校验失败")
        (root / "jingxu-import.json").write_text(as_json(report), encoding="utf8")
        print(as_json(report))


if __name__ == "__main__":
    main()
