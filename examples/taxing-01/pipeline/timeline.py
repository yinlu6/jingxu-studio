import json
import wave
from pathlib import Path

import numpy as np
from workspace import select_workspace

ROOT, _ = select_workspace()
records = json.loads(Path("voice/index.json").read_text("utf-8-sig"))


def clock(f):
    n = round(1000 * f / 24)
    return f"{n // 3600000:02}:{n // 60000 % 60:02}:{n // 1000 % 60:02},{n % 1000:03}"


def speaker(n):
    if not n:
        return ""
    if n in (1, 2, 6, 8, 9, 12, 13, 19, 20):
        return "陆隐（内心）"
    return {
        5: "电台",
        10: "小女孩",
        14: "警戒员",
        17: "电台",
        21: "张桐",
        23: "张桐",
        25: "神秘女子",
    }.get(n, "陆隐")


def cues(n, offset, frames):
    line = records[n - 1]["line"]
    parts = {
        1: ["末日第六个月", "连丧尸都知道逃命"],
        2: ["可我们身后", "还有几万人"],
        5: ["尾号为三的进化者", "出营寻找食物"],
        6: ["我叫陆隐", "代号，一零三"],
        8: ["半年前", "人类第一次登上海王星"],
        9: ["一夜之间，地球就变了"],
        13: ["再往南一百多公里", "就是金陵"],
        17: ["原地休整", "刑圣将亲自来接我们"],
        19: ["光圣刘少歌", "你烧了整座城"],
        21: ["老子拼命保护你们", "谁敢不听话！"],
        23: ["姓陆的！", "这事跟你无关！"],
        25: ["陆隐", "张桐他们在密谋对付你", "十几个进化者", "就你一个人，怎么打？"],
    }.get(n, [line.rstrip("。")])
    with wave.open("voice/%02d.wav" % n, "rb") as r:
        assert r.getframerate() == 48000 and r.getnchannels() == 1 and r.getsampwidth() == 2
        raw = np.frombuffer(r.readframes(r.getnframes()), np.int16).astype(float)
    N = len(raw) // 2000
    assert offset * 2000 + len(raw) <= frames * 2000
    rms = np.sqrt((raw[: N * 2000].reshape(N, 2000) ** 2).mean(axis=1))
    weights = np.cumsum([len(x) + 0.5 for x in parts])
    marks = [offset]
    for frac in weights[:-1]:
        mid = N * frac / weights[-1]
        lo = max(marks[-1] - offset + 10, int(mid) - 7)
        hi = min(int(mid) + 8, N - 9)
        b = min(
            range(lo, hi),
            key=lambda k: (k - mid) ** 2 * 0.11 + np.log(1 + np.mean(rms[k - 1 : k + 1])),
        )
        marks.append(b + offset)
    marks.append(min(frames - 1, offset + max(17, N + 4)))
    return list(zip(marks[:-1], marks[1:], parts, strict=True))


shots = []
script = []
subs = []
start = 0
for idx, line in enumerate(Path("pipeline/cuts.tsv").read_text("utf8").splitlines(), 1):
    name, F, voice, offset, scene, camera, action, chars, props, before, after, art, fx = (
        line.split("|")
    )
    F, n, off = int(F), int(voice), int(offset)
    cast = chars.split(",") if chars else []
    spoken = records[n - 1]["line"] if n else ""
    sec = speaker(n)
    layers = []
    for thing in art.split():
        key, _, hold = thing.partition(":")
        layers.append([key[:-1], int(key[-1]), int(hold or F)])
    assert sum(x[-1] for x in layers) == F
    cue = cues(n, off, F) if n else []
    for a, b, s in cue:
        subs.append(
            str(len(subs) + 1)
            + "\n"
            + clock(start + a)
            + " --> "
            + clock(start + b)
            + "\n"
            + s
            + "\n"
        )
    prompt = f"竖屏 9:16，末日国漫，{scene}，{camera}。{action} 疏密分明的二维线稿，冷蓝阴影配暖金轮廓光，人物锁定已采用的角色设定，画内不出现文字。"
    poster = F // 2
    if idx in [4, 5, 6, 20, 21, 29, 36]:
        poster = {4: 17, 5: 13, 6: 4, 20: 26, 21: 11, 29: 21, 36: 17}[idx]
    shots.append(
        dict(
            id=f"{idx:02}",
            name=name,
            frames=F,
            scene=scene,
            camera=camera,
            action=action,
            cast=cast,
            props=props,
            speaker=sec,
            line=spoken,
            before=before,
            after=after,
            prompt=prompt,
            art=layers,
            fx=fx,
            voice=n,
            offset=off,
            start=start,
            cues=cue,
            posterFrame=poster,
        )
    )
    script.append(
        "〔%02d〕%s · %s\n%s" % (idx, scene, camera, action)
        + ("\n" + sec + "　「" + spoken + "」" if n else "")
    )
    start += F
if __name__ == "__main__":
    ep = dict(
        title="踏星 · 第01集 陆隐",
        style="末世国漫 · 日落金与深夜蓝 · 暗红围巾",
        credit="《踏星》第一集《陆隐》｜根据用户提供的随散飘风小说第一章改编，图像为内置图像模型生成，合成语音来自 Windows，供本地审片。角色外观、部分对白与分场为本次改编设定。",
        script="\n\n".join(script),
        shots=shots,
    )
    Path("episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2), "utf8")
    Path("timed.srt").write_text("\n".join(subs), "utf-8-sig")
    print(len(shots), len(subs), start, start / 24)
    print([(s["id"], s["name"], s["start"]) for s in shots])
