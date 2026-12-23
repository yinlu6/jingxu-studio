"""本地 FFmpeg 剪辑、样本导出，不依赖生成模型。"""

import re
import subprocess
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

import imageio_ffmpeg

from captions import clip_ass, episode_cues, read_cues
from core import DATA, OUT, ROOT, audit, dump, hashfile, local, media_file, sample, voice_gaps

FF = imageio_ffmpeg.get_ffmpeg_exe()
PROGRESS = ["-nostats", "-progress", "pipe:2"]
STEREO = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
LIMITER = "alimiter=limit=0.97:level=0:latency=1"


def ff(args, timeout=900, probe=False, cwd=None):
    r = subprocess.run(
        [FF, "-nostdin", "-hide_banner", "-y", *map(str, args)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=timeout,
        cwd=cwd,
    )
    log = r.stderr.decode("utf-8", errors="replace")
    if r.returncode and not probe:
        raise ValueError("转码失败，请核查素材、时长和格式。" + log[-380:])
    return log


def input_file(path):
    return ["-protocol_whitelist", "file,pipe", "-i", path]


def info(path):
    s = ff(input_file(path), 20, True)
    m = re.search(r"^  Duration: (\d+):(\d+):([\d.]+)", s, re.M)
    fmt = re.search(r"^Input #0, ([^ ]+), from ", s, re.M)
    streams = re.findall(r"^  Stream #0:[^\r\n]+", s, re.M)
    return {
        "video": any(": Video:" in line and "(attached pic)" not in line for line in streams),
        "audio": any(": Audio:" in line for line in streams),
        "formats": fmt[1].split(",") if fmt else [],
        "seconds": round(int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]), 3) if m else 0,
    }


def check_range(s, index, meta, strict):
    if not meta["video"]:
        raise ValueError(f"第 {index} 镜无法读取画面")
    if not s["video"]:
        return
    start, length = float(s["trim"]), float(s["duration"])
    if not meta["seconds"]:
        if strict:
            raise ValueError(f"第 {index} 镜无法确认视频时长，请先转码")
        return
    if start >= meta["seconds"]:
        raise ValueError(f"第 {index} 镜的入点超过片长")
    if strict and start + length > meta["seconds"] + 0.08000001:
        raise ValueError(f"第 {index} 镜视频不足，请缩短镜头或调整入点")


def shot_frames(total, length):
    """Quantize on the cumulative timeline up to and including this shot."""
    return max(1, round(total * 24) - round((total - length) * 24))


def frames_for_shot(p, shot):
    total = 0
    for item in p["shots"]:
        total += item["duration"]
        if item["id"] == shot["id"]:
            return shot_frames(total, shot["duration"])
    raise ValueError("找不到当前镜头")


def progress_value(log, key):
    values = re.findall(rf"^{key}=(\d+)", log, re.M)
    if not values:
        raise ValueError("无法核对转码时长，请检查素材")
    return int(values[-1])


def voice_samples(shot, frames):
    lead, tail = voice_gaps(shot)
    start = round(lead * 48000)
    return start, frames * 2000 - start - round(tail * 48000)


def measure_voice(path, frames, normalize, shot=None):
    # At 24 fps, exactly 2,000 stereo sample pairs fit in each output frame.
    samples = voice_samples(shot, frames)[1] if shot is not None else frames * 2000
    if samples <= 0:
        return True, 1
    count, correction = probe_voice(path, samples, normalize)
    return count > samples, correction


def probe_voice(path, samples, normalize=False, timeout=900):
    """Count decoded samples up to the first excess sample, including at upload time."""
    filters = f"{STEREO},atrim=end_sample={samples + 1},asetpts=N/SR/TB"
    if normalize:
        filters += ",ebur128=peak=true:framelog=verbose"
    log = ff(
        PROGRESS
        + ["-xerror"]
        + input_file(path)
        + ["-map", "0:a:0", "-af", filters, "-f", "null", "-"],
        timeout,
    )
    count = round(progress_value(log, "out_time_us") * 48000 / 1_000_000)
    if not count:
        raise ValueError("配音没有可播放的音频")
    correction = 0
    if normalize:
        loudness = re.search(r"^\s*I:\s+(-?[\d.]+) LUFS", log, re.M)
        peak = re.search(r"^\s*Peak:\s+(-?[\d.]+) dBFS", log, re.M)
        # A single gain change preserves the actor's dynamics. Avoid boosting
        # silence and clips shorter than the 400 ms loudness measurement window.
        if loudness and peak and float(loudness[1]) > -70:
            correction = min(12, -18 - float(loudness[1]), -2 - float(peak[1]))
    return count, 10 ** (correction / 20)


def mix_music(gain, duck):
    music = f"[1:a]{STEREO},volume={gain}"
    if duck:
        music += (
            "[music];[music][0:a:1]sidechaincompress="
            "threshold=0.025:ratio=3:attack=15:release=450:mix=0.8"
        )
    return music + f"[bed];[0:a:0][bed]amix=inputs=2:duration=first:normalize=0,{LIMITER}[a]"


def stamp(seconds):
    v = round(seconds * 1000)
    return f"{v // 3600000:02d}:{v // 60000 % 60:02d}:{v // 1000 % 60:02d},{v % 1000:03d}"


def subtitles(p):
    # The episode may carry time-coded dialogue finer than the shot boundaries.
    authored = p.get("meta", {}).get("subtitles")
    timed = False
    if isinstance(authored, dict) and isinstance(authored.get("srt"), str):
        signature = [
            [s[key] for key in ("id", "trim", "duration", "speaker", "dialogue", "video", "audio")]
            for s in p["shots"]
        ]
        timed = authored.get("timing") == signature
        if timed and not any(s.get("voiceLead") or s.get("voiceTail") for s in p["shots"]):
            return authored["srt"]
    if timed or p.get("meta", {}).get("kind") == "motion-comic":
        return "\n".join(
            f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n"
            for i, (a, b, text) in enumerate(episode_cues(p, authored), 1)
        )
    result = []
    t = 0
    for s in p["shots"]:
        end = t + float(s["duration"])
        if s["dialogue"].strip():
            line = (s["speaker"] + "：" if s["speaker"] else "") + s["dialogue"].strip()
            lead, tail = voice_gaps(s)
            result.append(f"{len(result) + 1}\n{stamp(t + lead)} --> {stamp(end - tail)}\n{line}\n")
        t = end
    return "\n".join(result)


def attribution(p, private=False):
    parts = [p.get("credit", ""), p.get("source", "")]
    if private:
        parts.append(p.get("rights", ""))
    if "/sample/" in dump(p):
        parts.append((ROOT / "sample/CREDITS.md").read_text(encoding="utf-8-sig"))
    return "\n".join(x for x in parts if x)


def render(p, id, report, strict=False):
    if not p["shots"]:
        raise ValueError("还没有镜头")
    problems = audit(p)["shots"]
    for i, s in enumerate(p["shots"]):
        if not (s["video"] or s["image"]):
            raise ValueError(f"第 {i + 1} 镜没有可用素材")
        if strict and not s["video"]:
            raise ValueError(f"第 {i + 1} 镜仅有静帧。审定合成需要足长视频，可先合成预览")
        if strict and (s["review"] != "通过" or problems[i]["issues"]):
            raise ValueError(f"第 {i + 1} 镜仍需通过审片及规则检查")
    w, h = {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (960, 960)}[p["ratio"]]
    dest = OUT / (id + ".mp4")
    srt = subtitles(p)
    meta_info = p.get("meta", {})
    burn = meta_info.get("kind") == "motion-comic" and meta_info.get("burnCaptions", True)
    cues = list(read_cues(srt)) if srt and burn else []
    warnings = []
    duck = (
        p.get("duckMusic") and p["bgm"] and any(s["audio"] and s["audioGain"] for s in p["shots"])
    )
    with tempfile.TemporaryDirectory(dir=DATA) as d:
        d = Path(d)
        files = []
        total = 0
        for i, s in enumerate(p["shots"]):
            report(f"规范画幅与声音 · {i + 1} / {len(p['shots'])}")
            path = local(s["video"] or s["image"])
            start = float(s["trim"]) if s["video"] else 0
            length = float(s["duration"])
            total += length
            frames = shot_frames(total, length)
            dur = frames / 24
            meta = info(path)
            check_range(s, i + 1, meta, strict)
            args = (
                ["-v", "error", *PROGRESS]
                + (["-ss", start] if s["video"] else ["-loop", "1", "-framerate", "24"])
                + input_file(path)
            )
            if not s["video"]:
                warnings.append(f"第 {i + 1} 镜只有静帧，请生成或导入动作视频")
            gain = max(0, min(float(s["audioGain"]), 2))
            filters = "aresample=48000"
            if s["audio"]:
                voice = local(s["audio"])
                args += input_file(voice)
                audio = "1:a:0"
                filters = STEREO + ",asetpts=N/SR/TB"
                if gain:
                    delay, available = voice_samples(s, frames)
                    over, correction = measure_voice(voice, frames, p.get("normalizeVoice"), shot=s)
                    if over:
                        raise ValueError(
                            f"第 {i + 1} 镜配音超过画面时长。扣除前后留白后可用 {max(0, available) / 48000:.3f} 秒，请延长画面、缩短留白或重配"
                        )
                    if delay:
                        filters += f",adelay={delay}S:all=1"
                    gain *= correction
            elif meta["audio"]:
                audio = "0:a:0"
            else:
                args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
                audio = "1:a:0"
            filters += f",volume={gain},apad"
            if s["audio"] and p.get("normalizeVoice") and s["audioGain"] > 1:
                # Protect high user gains before converting to 16-bit scratch PCM.
                filters += "," + LIMITER
            args += ["-map", "0:V:0"]
            if duck:
                # The second, temporary stream only carries replacement voices.
                # Original dialogue, ambience and sound effects never trigger it.
                graph = (
                    f"[{audio}]{filters},asplit[main][key];[key]volume={int(bool(s['audio']))}[sc]"
                )
                args += ["-filter_complex", graph, "-map", "[main]", "-map", "[sc]"]
            else:
                args += ["-map", audio, "-af", filters]
            vf = (
                f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24,format=yuv420p"
            )
            track = clip_ass(cues, round((total - length) * 24) / 24, dur, w, h) if cues else ""
            if track:
                (d / "captions.ass").write_text(track, encoding="utf-8-sig")
            overlay = ",ass=filename=captions.ass" if track else ""
            file = d / f"{i}.mkv"
            options = [
                "-t",
                f"{dur:.8f}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "15" if burn else "18",
                "-threads",
                "4",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                file,
            ]
            # Container duration can include a longer audio track. Check the
            # actual frame count before allowing a preview-only hold.
            args += ["-vf"]
            log = ff(args + [vf + overlay] + options, cwd=d)
            actual = progress_value(log, "frame")
            if not actual:
                raise ValueError(f"第 {i + 1} 镜没有有效画面，请调整入点")
            if actual < frames:
                if strict:
                    raise ValueError(f"第 {i + 1} 镜视频不足，请缩短镜头或调整入点")
                warnings.append(
                    f"第 {i + 1} 镜视频不足，预览末尾定格 {(frames - actual) / 24:.2f} 秒"
                )
                freeze = f",tpad=stop_mode=clone:stop_duration={dur}"
                ff(args + [vf + freeze + overlay] + options, cwd=d)
            files.append(f"file '{i}.mkv'\nduration {dur:.8f}\n")
        txt = d / "cuts.txt"
        txt.write_text("".join(files), encoding="ascii")
        report("封装 MP4 与署名文件")
        args = ["-v", "error", "-f", "concat", "-safe", "1", "-i", txt]
        if p["bgm"]:
            gain = max(0, min(float(p["bgmGain"]), 1))
            args += (
                ["-stream_loop", "-1"]
                + input_file(local(p["bgm"]))
                + [
                    "-filter_complex",
                    mix_music(gain, duck),
                    "-map",
                    "0:v:0",
                    "-map",
                    "[a]",
                ]
            )
        credit_text = attribution(p)
        comment = credit_text[:2800]
        ff(
            args
            + [
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                "-metadata",
                "title=" + p["name"],
                "-metadata",
                "comment=" + comment,
                dest,
            ]
        )
        details = info(dest)
        if not details["video"] or not details["audio"] or abs(details["seconds"] - total) > 0.18:
            raise ValueError("输出时长或轨道异常，请核查每镜入点")
        dest.with_suffix(".txt").write_text(credit_text, encoding="utf-8-sig")
        result = {"mp4": dest.name, "credits": id + ".txt", "seconds": details["seconds"]}
        if warnings:
            result["warnings"] = warnings
        if srt:
            dest.with_suffix(".srt").write_text(srt, encoding="utf-8-sig")
            result["srt"] = id + ".srt"
        return result


@contextmanager
def atomic_zip(dest):
    with tempfile.TemporaryDirectory(dir=OUT) as folder:
        tmp = Path(folder) / dest.name
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
            yield z
        tmp.replace(dest)


def package(p, id, report, mode):
    istrain = mode == "training"
    example = mode == "sample"
    if istrain and not p["rights"].strip():
        raise ValueError("请在训练中心记录授权范围及依据")
    issues = audit(p)["shots"] if istrain else None
    dest = OUT / (id + ".zip")
    with atomic_zip(dest) as z:
        done = {}

        def put(url):
            if url and url not in done:
                path = local(url)
                z.write(path, url.lstrip("/"))
                done[url] = hashfile(path)
            return url.lstrip("/") if url else None

        rows = []
        if example:
            p = sample()
            z.write(ROOT / "sample/manifest.json", "sample/manifest.json")
        for i, s in enumerate(p["shots"]):
            if istrain and not s["train"]:
                continue
            if istrain and (
                s["review"] != "通过"
                or not s["description"].strip()
                or "失败" in s["checks"].values()
            ):
                raise ValueError(f"第 {i + 1} 镜需补齐标注并通过审核")
            if istrain and "视频" in p["train"]["kind"] and not s["video"]:
                raise ValueError(f"第 {i + 1} 镜缺视频")
            if istrain and "图像" in p["train"]["kind"] and not s["image"]:
                raise ValueError(f"第 {i + 1} 镜缺图片")
            if istrain:
                if issues[i]["issues"]:
                    raise ValueError(f"第 {i + 1} 镜请先处理规则问题 · " + issues[i]["issues"][0])
                if s["video"]:
                    check_range(s, i + 1, info(media_file(s["video"], "video")), True)
            report(f"校验并打包 · {i + 1} / {len(p['shots'])}")
            row = {
                k: s[k]
                for k in (
                    "id",
                    "title",
                    "description",
                    "camera",
                    "scene",
                    "characters",
                    "props",
                    "duration",
                    "speaker",
                    "dialogue",
                    "checks",
                    "note",
                    "tags",
                    "confirmed",
                    "trim",
                    "sourceText",
                    "before",
                    "after",
                    "observed",
                    "blocking",
                    "group",
                    "strategy",
                    "review",
                    "seed",
                )
            }
            row["references"] = [
                {
                    "name": a["name"],
                    "type": a["type"],
                    "tags": a["tags"],
                    "credit": a.get("credit", ""),
                    "path": put(a["image"]),
                }
                for a in p["assets"]
                if a["id"] in s["refs"]
            ]
            row.update({k: put(s[k]) for k in ("image", "video", "audio", "endImage", "poster")})
            row.update(
                prompt=s["prompt"],
                reference_images=[
                    put(a["image"]) for a in p["assets"] if a["id"] in s["refs"] and a["image"]
                ],
                source=p["source"],
                source_range=s.get("sourceRange") if s.get("originalVideo") == s["video"] else None,
                label_origin="片段观察描述，未经人工复核" if example else "项目编辑记录",
                credit=s.get("credit") or p["credit"],
                split="demo" if example else p["train"]["split"],
                project_id=p["id"],
                revision=p["rev"],
            )
            rows.append(row)
        if istrain and not rows:
            raise ValueError("尚未勾选审核通过的样本")
        if mode == "project":
            z.writestr("project.json", dump(p))
            for url in set(re.findall(r"/(?:media|sample)/[a-zA-Z0-9_.-]+", dump(p))):
                if Path(url).suffix.lower() in (
                    ".mov",
                    ".webm",
                    ".mp4",
                    ".m4v",
                    ".png",
                    ".jpg",
                    ".jpeg",
                    ".webp",
                    ".mp3",
                    ".wav",
                    ".m4a",
                    ".flac",
                    ".ogg",
                ):
                    put(url)
        z.writestr("captions.jsonl", "".join(dump(r) + "\n" for r in rows))
        z.writestr("sha256.json", dump({url.lstrip("/"): digest for url, digest in done.items()}))
        z.writestr("CREDITS.txt", attribution(p, private=True))
        if mode != "project":
            z.writestr(
                "recipe.json",
                dump(
                    {
                        "task": "数据格式演示" if example else p["train"],
                        "status": "未训练",
                        "weights": None,
                        "count": len(rows),
                        "schema": "jingxu/1",
                    }
                ),
            )
        z.writestr(
            "README.txt",
            "媒体路径相对于解压根目录。trim 是入点秒，duration 是目标时长，媒体本身保留原长度。描述是片段观察或用户标注，不是原始剧本。样例包只验证数据流程。请按各自来源、授权和实际训练器规范另行审核及转换。",
        )
    return {"zip": dest.name, "count": len(rows)}
