"""镜序：本地数据结构、规则检查与样例导入。"""

import hashlib
import json
import os
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("JX_DATA") or ROOT / "data").resolve()
MEDIA, OUT = DATA / "media", DATA / "exports"
REVIEW_FIELDS = (
    "身份",
    "服装",
    "空间",
    "道具",
    "剧本",
    "动作完成",
    "多人互动",
    "运镜",
    "时间连续",
    "口型同步",
    "说话人",
    "画面质量",
)
MEDIA_TYPES = {
    "image": (".jpg", ".jpeg", ".png", ".webp"),
    "video": (".mp4", ".m4v", ".webm", ".mov"),
    "audio": (".wav", ".mp3", ".m4a", ".ogg", ".flac"),
}
for folder in (MEDIA, OUT):
    folder.mkdir(parents=True, exist_ok=True)


def uid():
    return uuid.uuid4().hex[:16]


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def dump(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False)


def read(f):
    return json.loads(f.read_text(encoding="utf-8-sig"))


@contextmanager
def db():
    conn = sqlite3.connect(DATA / "studio.db", timeout=12)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def shot(desc="", **extra):
    item = dict(
        id=uid(),
        title=desc[:14].rstrip("，。！、") or "未命名镜头",
        description=desc,
        scene="",
        characters=[],
        props=[],
        duration=4,
        camera="",
        blocking="",
        strategy="图生视频",
        group="",
        speaker="",
        dialogue="",
        image="",
        poster="",
        endImage="",
        video="",
        audio="",
        audioGain=1,
        voiceLead=0,
        voiceTail=0,
        trim=0,
        prompt=desc,
        refs=[],
        before="",
        after="",
        observed="",
        confirmed="",
        review="待审",
        checks={},
        note="",
        train=False,
        credit="",
        candidates=[],
        tags="",
        seed="",
        cost=0,
        sourceText=desc,
    )
    item.update(extra)
    return item


def split_story(story, mode="sentence"):
    if not isinstance(story, str) or mode not in ("sentence", "paragraph", "storyboard"):
        raise ValueError("请提供剧本文本及有效的拆分方式")

    # Keep quoted dialogue intact, even when a single speaker uses several sentences.
    def chunks(line):
        if mode in ("paragraph", "storyboard"):
            yield line
            return
        quotes = {"“": "”", "「": "」", "『": "』", "‘": "’", '"': '"'}
        punctuation = "。！？!?"
        end = []
        start = 0
        for i, char in enumerate(line):
            if end and char == end[-1]:
                end.pop()
            elif char in quotes:
                end.append(quotes[char])
            if end:
                continue
            stop = char in punctuation or (
                char in quotes.values() and i > 0 and line[i - 1] in punctuation
            )
            if stop and (i == len(line) - 1 or line[i + 1] not in punctuation):
                yield line[start : i + 1]
                start = i + 1
        if start < len(line):
            yield line[start:]

    result = []
    for raw in story.splitlines():
        speaker = ""
        for block in chunks(raw):
            block = block.strip()
            if not block:
                continue
            visual = None
            text = block
            if mode == "storyboard":
                parts = re.split(r"[｜|]", block, maxsplit=1)
                if len(parts) == 2:
                    visual, text = (part.strip() for part in parts)
            line = re.fullmatch(r"([^：:\n。！？!?]{1,12})[：:]\s*(.+)", text)
            if line:
                speaker = line[1].strip()
            content = line[2].strip() if line else block
            quoted = (content[:1], content[-1:]) in [
                ("“", "”"),
                ("「", "」"),
                ("『", "』"),
                ("‘", "’"),
                ('"', '"'),
            ]
            dialogue = (content[1:-1] if quoted else content) if speaker else ""
            if mode == "storyboard":
                desc = block
                if line:
                    desc = visual or f"{speaker}看向前方，开口说话。"
                result.append(
                    shot(desc, speaker=speaker, dialogue=dialogue, prompt="", sourceText=block)
                )
            else:
                result.append(
                    shot(block, speaker=speaker, dialogue=dialogue, prompt="" if speaker else block)
                )
            if quoted:
                speaker = ""
            if len(result) > 1000:
                raise ValueError("单次拆分超过 1000 镜，请分章处理或改用按段落拆分")
    return result


def project(name, story="", mode="sentence"):
    return dict(
        id=uid(),
        name=name.strip() or "未命名项目",
        story=story,
        shots=split_story(story, mode),
        assets=[],
        ratio="16:9",
        style="",
        bgm="",
        bgmGain=0.16,
        normalizeVoice=True,
        duckMusic=True,
        rights="",
        credit="",
        source="",
        meta={},
        train={"kind": "视频 LoRA", "base": "", "epochs": 1, "batch": 1, "split": "仅开发样例"},
        rev=0,
    )


def sample():
    m = read(ROOT / "sample/manifest.json")
    p = project(m["title"])
    p.update(
        credit=m["credit"], source=m["source"], meta={k: v for k, v in m.items() if k != "shots"}
    )
    p["story"] = "\n".join(s["description"] for s in m["shots"])
    for x in m["shots"]:
        img, vid = "/sample/" + x["firstFrame"], "/sample/" + x["video"]
        y = shot(
            x["description"],
            **{
                k: x[k]
                for k in ("title", "camera", "scene", "characters", "props", "dialogue", "speaker")
            },
            duration=round(x["end"] - x["start"], 5),
            image=img,
            poster="/sample/" + x["image"],
            endImage="/sample/" + x["lastFrame"],
            video=vid,
            sourceRange=[x["start"], x["end"]],
            credit=m["credit"],
            sourceText="",
            originalVideo=vid,
            originalImage=img,
            originalDescription=x["description"],
        )
        p["shots"].append(y)
        p["assets"].append(
            dict(
                id=uid(),
                name=x["title"],
                type="原片帧",
                tags="、".join(x["characters"] + x["props"] + [x["scene"]]),
                image=y["poster"],
                origin=y["id"],
                credit=m["credit"],
            )
        )
    return p


def insert(p, label="创建项目"):
    p["rev"] = 1
    with db() as c:
        c.execute(
            "INSERT INTO history VALUES (?,?,?,?,?,?)",
            (p["id"], 1, p["name"], now(), label, dump(p)),
        )
    return p


def setup():
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute(
            "CREATE TABLE IF NOT EXISTS history(pid TEXT,rev INTEGER,name TEXT,created TEXT,label TEXT,body TEXT,PRIMARY KEY(pid,rev))"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, pid TEXT,created TEXT,kind TEXT,status TEXT,descr TEXT,result TEXT)"
        )
        c.execute(
            "UPDATE jobs SET status='中断',descr='本地服务已重启，请重新提交' WHERE status IN ('等待','运行')"
        )
        empty = not c.execute("SELECT 1 FROM history LIMIT 1").fetchone()
    if empty:
        insert(sample(), "导入真实片段")
        p = project(
            "桃花源记 · 原文试拆",
            "晉太元中，武陵人捕魚為業。緣溪行，忘路之遠近。忽逢桃花林，夾岸數百步，中無雜樹，芳草鮮美，落英繽紛。",
        )
        p.update(
            credit="陶渊明《桃花源记》开篇节选，古文。仅作文本拆分示例。",
            source="https://www.edb.gov.hk/attachment/tc/curriculum-development/kla/chi-edu/resources/secondary-edu/lang/20240307_PDF.pdf#page=9",
        )
        insert(p)


def local(url):
    m = re.fullmatch(
        r"/(sample|media)/([A-Za-z0-9_.-]+\.(?:mp4|webm|mov|m4v|png|jpeg|jpg|webp|mp3|m4a|ogg|flac|wav))",
        str(url),
        re.I,
    )
    if not m:
        raise ValueError("只接受项目内的本地素材")
    base = MEDIA if m[1] == "media" else ROOT / "sample"
    f = (base / m[2]).resolve()
    if f.parent != base or not f.is_file():
        raise ValueError("找不到素材 " + m[2])
    return f


def require_fields(obj, **spec):
    if not isinstance(obj, dict):
        raise ValueError("需要 JSON 对象")
    for key, expected in spec.items():
        if type(obj.get(key)) is not expected:
            raise ValueError(f"字段缺失或类型错误 · {key}")


def approval_issue(s):
    if not (s["video"] or s["image"]):
        return "未提供视频或静帧"
    checks = s["checks"]
    if "失败" in checks.values():
        return "有未通过的人工检查"
    if any(checks.get(k) not in ("通过", "不适用") for k in REVIEW_FIELDS):
        return "请逐项完成 12 项人工检查"
    if not any(checks[k] == "通过" for k in REVIEW_FIELDS):
        return "不可将全部检查标为不适用"
    return ""


def media_file(url, kind):
    f = local(url)
    if f.suffix.lower() not in MEDIA_TYPES[kind]:
        raise ValueError("素材类型与用途不符")
    return f


def role_versions(asset):
    """Keep pre-version projects readable without a database migration."""
    return asset.get("versions") or [
        dict(
            image=asset["image"],
            prompt=asset.get("prompt", ""),
            source="初始参考",
            credit=asset.get("credit", ""),
        )
    ]


def role_draft(asset):
    versions = role_versions(asset)
    draft = asset.get("roleDraft", {})
    if not isinstance(draft, dict):
        raise ValueError("角色改稿单格式错误")
    base = draft.get("base", asset.get("active", 0))
    if type(base) is not int or not 0 <= base < len(versions):
        raise ValueError("找不到角色改稿底图")
    return {
        "base": base,
        "prompt": draft.get("prompt", versions[base]["prompt"]),
        "feedback": draft.get("feedback", ""),
        "reference": draft.get("reference", ""),
        "credit": draft.get("credit", ""),
    }


def check_role(asset):
    require_fields(asset, name=str, image=str)
    if "versions" in asset and (not isinstance(asset["versions"], list) or not asset["versions"]):
        raise ValueError("角色版本列表不能为空")
    versions, active = role_versions(asset), asset.get("active", 0)
    if type(active) is not int or not 0 <= active < len(versions):
        raise ValueError("当前角色版本无效")
    for i, version in enumerate(versions):
        require_fields(version, image=str, prompt=str)
        media_file(version["image"], "image")
        if "base" in version:
            require_fields(version, base=int)
            if not 0 <= version["base"] < i:
                raise ValueError("角色改稿来源必须是已有版本")
    if versions[active]["image"] != asset["image"]:
        raise ValueError("引用的角色图与已采用版本不一致")
    for record in (*versions, role_draft(asset)):
        for key in ("prompt", "feedback", "source", "reference", "credit", "job", "when"):
            if key in record and not isinstance(record[key], str):
                raise ValueError("角色记录有误 · " + key)
        if record.get("reference"):
            media_file(record["reference"], "image")


def find_role(p, role):
    matches = [a for a in p["assets"] if a["id"] == role and a.get("type") == "角色"]
    if len(matches) != 1:
        raise ValueError("找不到唯一的角色资产")
    check_role(matches[0])
    return matches[0]


def adopt_role(p, asset, index):
    versions = role_versions(asset)
    if type(index) is not int or not 0 <= index < len(versions):
        raise ValueError("请选择已有版本")
    if index == asset.get("active", 0):
        raise ValueError("已是当前版本")
    target = versions[index]
    asset.update(
        versions=versions,
        active=index,
        image=target["image"],
        prompt=target["prompt"],
        credit=target.get("credit", versions[0].get("credit", "")),
    )
    asset.pop("roleDraft", None)
    for s in p["shots"]:
        if asset["id"] not in s["refs"] and asset["name"] not in s["characters"]:
            continue
        # The old video, frames and candidate media remain byte-for-byte intact.
        s.update(review="待审", train=False, confirmed="")
        for key in ("身份", "服装"):
            s["checks"].pop(key, None)
        flags = s.setdefault("roleReview", {})
        flags[asset["id"]] = f"{asset['name']} v{index + 1}"


def voice_gaps(shot):
    lead, tail = shot.get("voiceLead", 0), shot.get("voiceTail", 0)
    duration = shot["duration"]
    if not all(type(x) in (int, float) and 0 <= x < duration for x in (lead, tail)):
        raise ValueError("配音前后留白须为非负秒数，且小于镜长")
    if duration - lead - tail < 0.001 - 1e-10:
        raise ValueError("配音前后留白合计须小于镜长，至少留出 1 毫秒")
    return lead, tail


def check_structure(p):
    require_fields(p, shots=list, assets=list)
    if len(p["shots"]) > 1000:
        raise ValueError("单项目上限 1000 镜，建议分集建项目")
    for a in p["assets"]:
        require_fields(a, id=str, image=str)
    for s in p["shots"]:
        require_fields(
            s,
            id=str,
            description=str,
            scene=str,
            video=str,
            image=str,
            endImage=str,
            strategy=str,
            group=str,
            dialogue=str,
            speaker=str,
            before=str,
            after=str,
            confirmed=str,
            review=str,
            refs=list,
            checks=dict,
        )
        if type(s.get("duration")) not in (int, float) or not 0.04 <= s["duration"] <= 600:
            raise ValueError("每镜时长须为 0.04 到 600 秒")
        voice_gaps(s)
        if "motionPlan" in s:
            require_fields(s, motionPlan=dict)
        if not all(isinstance(x, str) for x in s["refs"]):
            raise ValueError("参考素材编号无效")
        if "roleReview" in s and (
            not isinstance(s["roleReview"], dict)
            or not all(isinstance(x, str) for x in s["roleReview"].values())
        ):
            raise ValueError("角色复核标记有误")


def check_project(p):
    check_structure(p)
    require_fields(
        p,
        id=str,
        rev=int,
        ratio=str,
        story=str,
        bgm=str,
        credit=str,
        rights=str,
        source=str,
        train=dict,
        style=str,
    )
    require_fields(p["train"], kind=str, split=str)
    if not re.fullmatch(r"[0-9a-f]{16}", p["id"]) or not 0 <= p["rev"] < 2**63:
        raise ValueError("项目编号或版本无效")
    if not isinstance(p.get("name"), str) or not p["name"].strip():
        raise ValueError("请填写项目名")
    if p["ratio"] not in ["16:9", "9:16", "1:1"]:
        raise ValueError("画幅不正确")
    if type(p.get("bgmGain")) not in (int, float) or not 0 <= p["bgmGain"] <= 1:
        raise ValueError("配乐音量无效")
    for flag in ("normalizeVoice", "duckMusic"):
        if flag in p:
            require_fields(p, **{flag: bool})
    if len(dump(p)) > 8000000:
        raise ValueError("项目记录超过 8 MB，建议分集建项目")
    ids = set()
    for i, s in enumerate(p["shots"]):
        require_fields(
            s,
            title=str,
            camera=str,
            characters=list,
            props=list,
            train=bool,
            tags=str,
            note=str,
            sourceText=str,
            prompt=str,
            poster=str,
            audio=str,
            candidates=list,
        )
        if "wanAudio" in s:
            require_fields(s, wanAudio=bool)
        if "voiceDirection" in s:
            require_fields(s, voiceDirection=str)
        if s["id"] in ids or not re.fullmatch(r"[0-9a-f]{16}", s["id"]):
            raise ValueError("重复或异常的镜头编号")
        ids.add(s["id"])
        if type(s.get("trim")) not in (int, float) or not 0 <= s["trim"] <= 86400:
            raise ValueError("入点须在 24 小时以内")
        if type(s.get("audioGain")) not in (int, float) or not 0 <= s["audioGain"] <= 2:
            raise ValueError("镜头音量无效")
        if s["review"] not in ("通过", "待审", "退回"):
            raise ValueError("审片状态无效")
        if s["review"] == "通过" and (reason := approval_issue(s)):
            raise ValueError(f"第 {i + 1} 镜 · {reason}")
        for k in ["image", "endImage", "poster", "video", "audio"]:
            if s[k]:
                media_file(s[k], k if k in ("video", "audio") else "image")
    for a in p["assets"]:
        if a["image"]:
            media_file(a["image"], "image")
        if a.get("type") == "角色":
            check_role(a)
    if p["bgm"]:
        media_file(p["bgm"], "audio")


def states(raw):
    return {
        x[0].strip(): x[1].strip()
        for line in re.split("[\n；;]", raw)
        if len(x := re.split("[=＝]", line, maxsplit=1)) == 2 and all(s.strip() for s in x)
    }


def audit(p):
    results = []
    world = {}
    asset_ids = {a["id"] for a in p["assets"]}
    for s in p["shots"]:
        issues = []
        approved = s["review"] == "通过" and not approval_issue(s)
        if not s["description"].strip():
            issues.append("缺少镜头事件")
        if not s["scene"].strip():
            issues.append("场景未填写")
        if not s["video"] and not approved:
            issues.append("没有视频，导出将使用静帧" if s["image"] else "缺少视频和静帧，无法合成")
        if s["strategy"] == "首尾帧" and not (s["image"] and s["endImage"]):
            issues.append("首尾帧不完整")
        if s["strategy"] == "多镜联合" and not s["group"]:
            issues.append("缺少联合生成组编号")
        if s["dialogue"] and not s["speaker"]:
            issues.append("对白未标明说话人")
        if len(s["dialogue"]) > float(s["duration"]) * 6:
            issues.append("对白超过每秒 6 字，请试听核对")
        for k in ("before", "after", "confirmed"):
            if any(t.strip() and not states(t) for t in re.split("[\n；;]", s[k])):
                issues.append("状态格式请用 键=值")
        for k, v in states(s["before"]).items():
            if k in world and world[k] != v:
                issues.append(f"入镜冲突 · {k} 上次确认「{world[k]}」，本镜要求「{v}」")
        for k, v in states(s["after"]).items():
            actual = states(s["confirmed"]).get(k)
            if s["review"] == "通过" and actual != v:
                issues.append(f"离镜状态未匹配 · {k} 预期「{v}」，确认「{actual or '未填'}」")
        if s["review"] == "通过" and not approved:
            issues.append(approval_issue(s))
        elif "失败" in s["checks"].values():
            issues.append("人工检查未通过")
        if any(a not in asset_ids for a in s["refs"]):
            issues.append("引用的资产已不存在")
        if s.get("roleReview") and not approved:
            names = "、".join(s["roleReview"].values())
            issues.append(f"角色参考已更换 · {names}。原片未变，请复核身份和服装")
        results.append(dict(id=s["id"], prior=world.copy(), issues=issues))
        if approved:
            world.update(states(s["confirmed"]))
    return dict(shots=results, world=world)


def hashfile(f):
    with f.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()
