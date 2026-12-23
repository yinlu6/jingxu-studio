"""Jingxu local studio. Run with Python 3.12."""

import argparse
import base64
import getpass
import json
import os
import re
import subprocess
import threading
import urllib.parse
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from markdown_it import MarkdownIt
from starlette.middleware.trustedhost import TrustedHostMiddleware

import first_frame
import render
import speech
import wan
import winvoice
from core import (
    DATA,
    MEDIA,
    MEDIA_TYPES,
    OUT,
    ROOT,
    adopt_role,
    audit,
    check_project,
    check_structure,
    db,
    dump,
    find_role,
    insert,
    local,
    media_file,
    now,
    project,
    read,
    require_fields,
    role_draft,
    role_versions,
    sample,
    setup,
    shot,
    split_story,
    uid,
)

PORT = int(os.environ.get("JX_PORT", "18765"))
app = FastAPI(title="镜序工作台", version="1.0", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
queue = ThreadPoolExecutor(max_workers=2)
SLOTS = {
    "plan": "剧情与分镜",
    "image": "关键帧",
    "video": "单镜视频",
    "motion": "姿态驱动",
    "joint": "多镜联合",
    "speech": "对白与配音",
    "inspect": "画面与声音审核",
    "repair": "修订建议",
    "train": "训练服务（仅预留）",
}
CFG = DATA / "models.json"
settings_lock = threading.Lock()
CLOUD_ENV = "JX_DASHSCOPE_API_KEY"
session_token = ""
NATIVE = {
    "image": ("qwen_image", first_frame, (first_frame.MODEL,)),
    "speech": ("qwen", speech, speech.MODELS),
    "video": ("wan", wan, (wan.MODEL,)),
}


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if (
            origin and origin not in {f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}"}
        ) or request.headers.get("X-Jingxu") != "1":
            return JSONResponse({"detail": "请从本地工作台操作"}, 403)
        if int(request.headers.get("content-length", 0)) > 530000000:
            return JSONResponse({"detail": "文件过大"}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; "
        "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'self'"
    )
    if not request.url.path.startswith(("/media/", "/sample/")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(ValueError)
async def invalid(request, e):
    return JSONResponse({"detail": str(e)}, 422)


def config():
    cfg = read(CFG) if CFG.exists() else {}
    return {
        key: dict(
            label=label,
            provider=cfg.get(key, {}).get("provider", "custom"),
            **{k: cfg.get(key, {}).get(k, "") for k in ("url", "model", "env")},
        )
        for key, label in SLOTS.items()
    }


def get(pid, rev=None):
    with db() as c:
        row = c.execute(
            "SELECT body FROM history WHERE pid=? AND (? IS NULL OR rev=?) ORDER BY rev DESC LIMIT 1",
            (pid, rev, rev),
        ).fetchone()
        if not row:
            raise HTTPException(404, "没有找到项目或版本")
        return json.loads(row[0])


@app.get("/api/health")
def health():
    return {"app": "jingxu", "version": 1}


@app.get("/api/home")
def home():
    with db() as c:
        projects = [
            dict(x)
            for x in c.execute(
                "SELECT pid as id,name,max(rev) rev,created FROM history GROUP BY pid ORDER BY created DESC, rowid ASC"
            )
        ]
    return dict(
        projects=projects,
        slots=config(),
        blank=shot(),
        sample=read(ROOT / "sample/manifest.json"),
        cloud={
            key: dict(provider=name, models=models, url=module.URL, env=CLOUD_ENV)
            for key, (name, module, models) in NATIVE.items()
        },
        keyPresent=bool(session_token or os.environ.get(CLOUD_ENV, "").strip()),
    )


def validate_provider(slot, cfg):
    if cfg["provider"] == "custom":
        return
    if slot not in NATIVE or cfg["provider"] != NATIVE[slot][0]:
        raise ValueError("该任务不支持所选服务")
    _, module, models = NATIVE[slot]
    if not module.valid_url(cfg["url"]) or cfg["model"] not in models or cfg["env"] != CLOUD_ENV:
        raise ValueError("请使用百炼北京的预设模型、服务地址与密钥变量")


def cloud_token(slot, cfg, body):
    # Check again at use time, including settings loaded from disk.
    validate_provider(slot, cfg)
    if body.get("expected") != cfg:
        raise HTTPException(409, "模型配置已变更，请刷新后核对发送内容")
    if body.get("confirmed") is not True:
        raise ValueError("请确认本次云端请求和计费")
    token = session_token or os.environ.get(CLOUD_ENV, "").strip()
    if not token or not token.isascii() or not token.isprintable():
        raise ValueError(f"请在启动终端设置 {CLOUD_ENV} 并重启工作台")
    return token


@app.post("/api/models")
def save_models(body: dict):
    out = {}
    for k in SLOTS:
        require_fields(body.get(k), url=str, model=str, env=str)
        row = {x: body[k][x].strip() for x in ("url", "model", "env")}
        u = urllib.parse.urlparse(row["url"])
        if row["url"] and (
            u.scheme not in ("http", "https")
            or not u.hostname
            or u.username
            or u.password
            or u.query
            or u.fragment
        ):
            raise ValueError("请输入完整 HTTP(S) 地址，令牌使用环境变量")
        if row["env"] and not re.fullmatch(r"JX_[A-Z0-9_]+", row["env"]):
            raise ValueError("令牌变量请用 JX_ 开头，仅大写字母、数字、下划线")
        row["provider"] = body[k].get("provider", "custom")
        validate_provider(k, row)
        out[k] = row
    with settings_lock:
        tmp = CFG.with_suffix(".tmp")
        tmp.write_text(dump(out), encoding="utf-8")
        tmp.replace(CFG)
        return config()


@app.post("/api/create")
def create(body: dict):
    if body.get("copy"):
        require_fields(body, copy=str, name=str)
        p = get(body["copy"])
        p.update(id=uid(), name=body["name"].strip() or p["name"] + " · 副本")
    elif body.get("sample") is True:
        p = sample()
    else:
        require_fields(body, name=str)
        p = project(body["name"], body.get("story", ""), body.get("mode", "sentence"))
        if body.get("mode") == "storyboard":
            if not p["shots"]:
                raise ValueError("请至少写一行剧本")
            p["style"] = "国漫动画风格，电影光影，人物造型清晰"
        if "ratio" in body:
            p["ratio"] = body["ratio"]
    check_project(p)
    return insert(p)


@app.get("/api/project/{pid}")
def retrieve(pid: str, rev: int | None = None):
    return get(pid, rev)


@app.get("/api/history/{pid}")
def history(pid: str):
    with db() as c:
        return [
            dict(x)
            for x in c.execute(
                "SELECT rev,created,label FROM history WHERE pid=? ORDER BY rev DESC LIMIT 200",
                (pid,),
            )
        ]


@app.post("/api/save")
def save(body: dict):
    require_fields(body, project=dict)
    if "label" in body:
        require_fields(body, label=str)
    p = body["project"]
    check_project(p)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if (
            c.execute("SELECT max(rev) FROM history WHERE pid=?", (p["id"],)).fetchone()[0]
            != p["rev"]
        ):
            raise HTTPException(409, "项目已在别处更新，请先导出本页 JSON 存档，再刷新页面")
        p["rev"] += 1
        c.execute(
            "INSERT INTO history VALUES (?,?,?,?,?,?)",
            (p["id"], p["rev"], p["name"], now(), body.get("label", "编辑")[:80], dump(p)),
        )
    return dict(rev=p["rev"])


@app.post("/api/split")
def split(body: dict):
    require_fields(body, story=str, mode=str)
    return split_story(body["story"], body["mode"])


@app.post("/api/local-voice")
def local_voice(body: dict):
    require_fields(body, text=str, voice=str)
    wav = winvoice.synthesize(body["text"], body["voice"], body.get("rate", 1.0))
    return Response(wav, media_type="audio/wav")


@app.post("/api/voice-preview")
def voice_preview(body: dict):
    require_fields(body, text=str, voice=str, instructions=str)
    with settings_lock:
        cfg = config()["speech"]
    if cfg["provider"] != "qwen":
        raise ValueError("请在模型设置选择千问配音")
    token = cloud_token("speech", cfg, body)
    wav = speech.synthesize(
        body["text"], body["voice"], body["instructions"], cfg["model"], token, url=cfg["url"]
    )
    return Response(wav, media_type="audio/wav")


@app.post("/api/audit")
def review(body: dict):
    check_structure(body)
    return audit(body)


def check_media(file):
    ext = file.suffix.lower()
    media = next((kind for kind, exts in MEDIA_TYPES.items() if ext in exts), None)
    if not media:
        raise ValueError("不支持这个文件类型")
    if not 0 < file.stat().st_size <= 524288000:
        raise ValueError("素材为空或超过 500 MB")
    if media == "image":
        with file.open("rb") as inp:
            head = inp.read(12)
        valid = {
            ".png": head.startswith(b"\x89PNG\r\n\x1a\n"),
            ".webp": head[:4] == b"RIFF" and head[8:12] == b"WEBP",
        }.get(ext, head.startswith(b"\xff\xd8\xff"))
        if not valid:
            raise ValueError("图片内容与扩展名不符")
    details = render.info(file)
    if (
        media != "image"
        and ext[1:] not in details["formats"]
        and not (ext == ".m4v" and "mp4" in details["formats"])
    ):
        raise ValueError("媒体封装格式与扩展名不符")
    if not details["audio" if media == "audio" else "video"] or (
        media == "audio" and details["video"]
    ):
        raise ValueError("无法识别媒体，请使用有效的图片、音频或视频")
    value = dict(
        url="/media/" + file.name, kind=media, seconds=0 if media == "image" else details["seconds"]
    )
    # A stream header alone does not guarantee that any picture or sample can be decoded.
    stream = "a" if media == "audio" else "V"
    args = (
        ["-v", "error", "-xerror", "-abort_on", "empty_output"]
        + render.input_file(file)
        + ["-map", "0:" + stream + ":0", "-frames:" + stream.lower(), "1"]
    )
    poster = MEDIA / (file.stem + ".jpg") if media == "video" else None
    try:
        if media == "audio" and details["seconds"] <= 600:
            # The media header rounds to 10 ms. Size new dialogue shots from the
            # actual 48 kHz sample count, using the same filters as the final render.
            count, _ = render.probe_voice(file, 600 * 48000, timeout=60)
            value["seconds"] = count / 48000
            return value
        render.ff(args + (["-q:v", "3", poster] if poster else ["-f", "null", "-"]), 60)
        if poster:
            if not poster.is_file() or not poster.stat().st_size:
                raise ValueError("无法生成视频封面")
            value["image"] = "/media/" + poster.name
    except Exception:
        if poster:
            poster.unlink(missing_ok=True)
        raise ValueError("无法解码素材，请检查文件是否完整或先转码") from None
    return value


@app.post("/api/upload")
def upload(file: UploadFile):
    ext = Path(file.filename or "").suffix.lower()
    if not any(ext in kinds for kinds in MEDIA_TYPES.values()):
        raise ValueError("不支持这个文件类型")
    f = MEDIA / (uid() + ext)
    try:
        with f.open("wb") as out:
            while chunk := file.file.read(1048576):
                out.write(chunk)
                if out.tell() > 524288000:
                    raise ValueError("单个素材上限 500 MB")
        return check_media(f)
    except Exception:
        f.unlink(missing_ok=True)
        raise


@app.post("/api/previous-frame")
def previous_frame(body: dict):
    """Sample the previous cut on the same 24 fps timeline as the export."""
    require_fields(body, pid=str, rev=int, shot=str)
    p = get(body["pid"])
    if p["rev"] != body["rev"]:
        raise HTTPException(409, "分镜已变更，请刷新后再取帧")
    index = next((i for i, s in enumerate(p["shots"]) if s["id"] == body["shot"]), None)
    if not index or not p["shots"][index - 1]["video"]:
        raise ValueError("上一镜没有可用视频")
    previous = p["shots"][index - 1]
    video = media_file(previous["video"], "video")
    last = render.frames_for_shot(p, previous) - 1
    dest = MEDIA / (uid() + ".jpg")
    try:
        render.ff(
            ["-ss", previous["trim"]]
            + render.input_file(video)
            + [
                "-map",
                "0:V:0",
                "-vf",
                f"fps=24,select='eq(n,{last})'",
                "-frames:v",
                "1",
                "-q:v",
                "2",
                dest,
            ],
            90,
        )
        if not dest.is_file():
            raise ValueError("上一镜视频未覆盖整个镜长，请先调整入点或镜长")
        return check_media(dest)
    except subprocess.TimeoutExpired:
        dest.unlink(missing_ok=True)
        raise ValueError("取帧超时，请缩短上一镜或上传首帧") from None
    except Exception:
        dest.unlink(missing_ok=True)
        raise


def keep_sound(p, shot):
    """Save the selected cut's existing soundtrack locally when replacing its picture."""
    video = media_file(shot["video"], "video")
    if not render.info(video)["audio"]:
        return ""
    frames = render.frames_for_shot(p, shot)
    dest = MEDIA / (uid() + ".wav")
    try:
        render.ff(
            ["-ss", shot["trim"]]
            + render.input_file(video)
            + ["-t", frames / 24, "-map", "0:a:0", "-ar", 48000, "-ac", 2, dest]
        )
        return check_media(dest)["url"]
    except Exception:
        dest.unlink(missing_ok=True)
        raise


def invoke(p, body, report, cfg):
    slot = body["slot"]
    if slot == "train" or not cfg["url"] or not cfg["model"]:
        raise ValueError("该模型尚未配置，训练接口仅占位")
    s = next((x for x in p["shots"] if x["id"] == body.get("shot")), None)
    selected = [] if slot == "plan" else [s] if s else []
    if slot != "plan" and not selected:
        raise ValueError("请选镜头")
    if cfg.get("provider") == "qwen_image":
        result = first_frame.generate(
            p, s, cfg["model"], cloud_token(slot, cfg, body), report, check_media, url=cfg["url"]
        )
        result["provider"] = "qwen_image"
        return result
    if cfg.get("provider") == "wan":
        result = wan.generate(
            p, s, cfg["model"], cloud_token(slot, cfg, body), report, check_media, url=cfg["url"]
        )
        result["provider"] = "wan"
        if s["video"] and not s["audio"]:
            try:
                result["originalSound"] = keep_sound(p, s)
            except (ValueError, OSError, subprocess.TimeoutExpired):
                result["warnings"] = ["原声提取失败，采用此视频后请重新配音。"]
        return result
    if slot == "joint":
        if not s["group"]:
            raise ValueError("请先指定联合生成组")
        selected = [x for x in p["shots"] if x["group"] == s["group"]]
        if len(selected) < 2:
            raise ValueError("同组至少需要两镜")
    files = {}

    def encode(url):
        if not url or url in files:
            return
        f = local(url)
        if sum(len(x) for x in files.values()) + f.stat().st_size * 1.34 > 134217728:
            raise ValueError("模型请求媒体合计过大，请先压缩到 95 MB 以下")
        files[url] = base64.b64encode(f.read_bytes()).decode("ascii")

    priors = {x["id"]: x["prior"] for x in audit(p)["shots"]}
    rows = []
    for x in selected:
        row = {
            k: v for k, v in x.items() if k not in ("candidates", "originalVideo", "originalImage")
        }
        row["prior"] = priors[x["id"]]
        if slot == "speech" and body.get("spokenLine"):
            require_fields(body, spokenLine=str)
            row["subtitle"] = x["dialogue"]
            row["dialogue"] = body["spokenLine"]
        # A shot needs the approved reference, never the artist's private drafts.
        row.pop("roleReview", None)
        row["assets"] = [
            {k: v for k, v in a.items() if k not in ("versions", "roleDraft", "active")}
            for a in p["assets"]
            if a["id"] in x["refs"]
        ]
        if slot != "speech":
            for a in row["assets"]:
                encode(a["image"])
            for key in ["image", "endImage"]:
                encode(x[key])
            if slot in ("inspect", "repair"):
                encode(x["video"])
                encode(x["audio"])
        rows.append(row)
    req = dict(
        schema="jingxu/1",
        operation=slot,
        model=cfg["model"],
        style=p["style"],
        ratio=p["ratio"],
        shots=rows,
        files=files,
    )
    if slot == "plan":
        req["story"] = p["story"]
    header = {}
    if cfg["env"]:
        token = os.environ.get(cfg["env"])
        if not token:
            raise ValueError("未找到令牌环境变量，请配置并重启")
        header["Authorization"] = "Bearer " + token
    report("请求自部署 API · " + cfg["model"])
    with httpx.Client(timeout=900, trust_env=False) as client:
        local_motion = (
            slot == "video"
            and cfg["model"] == "wan-local"
            and httpx.URL(cfg["url"]).host in {"127.0.0.1", "localhost"}
        )
        try:
            res = client.post(cfg["url"], json=req, headers=header)
        except httpx.TransportError:
            if local_motion:
                raise ValueError("本地视频适配器连接失败，请检查端口及 ComfyUI 任务队列") from None
            raise
        if local_motion and not res.is_success and len(res.content) < 4096:
            try:
                error = res.json()
            except ValueError:
                error = {}
            if isinstance(error, dict) and error.get("adapter") == "jingxu-comfy/1":
                detail = error.get("detail")
                if isinstance(detail, str) and detail.isprintable():
                    raise ValueError("本地视频 · " + detail[:240])
        res.raise_for_status()
        data = res.json()
    if slot == "plan":
        items = []
        for x in data["shots"]:
            row = shot(str(x["description"]))
            for key in (
                "title",
                "camera",
                "blocking",
                "scene",
                "prompt",
                "dialogue",
                "speaker",
                "before",
                "after",
                "sourceText",
                "strategy",
                "group",
            ):
                if key in x:
                    row[key] = str(x[key])
            for key in ("characters", "props"):
                if isinstance(x.get(key), list):
                    row[key] = list(map(str, x[key]))
            row["duration"] = min(600, max(0.1, float(x.get("duration", 4))))
            items.append(row)
        if not 1 <= len(items) <= 1000:
            raise ValueError("分镜数量不符合约定")
        return {"shots": items}
    if slot in ("inspect", "repair"):
        return {"suggestion": str(data["suggestion"])[:10000], "shot": s["id"]}
    returns = {}
    created = []
    try:
        require_fields(data, outputs=list)
        for row in data["outputs"]:
            require_fields(row, id=str, ext=str, base64=str)
            key = row["id"]
            if key not in {x["id"] for x in selected} or key in returns:
                raise ValueError("服务返回未知或重复镜头")
            ext = row["ext"].lower()
            allowed = {"image": ["jpg", "png", "webp"], "speech": ["wav", "mp3", "m4a"]}.get(
                slot, ["mp4", "webm"]
            )
            if ext not in allowed:
                raise ValueError("输出格式与接口约定不符")
            f = MEDIA / (uid() + "." + ext)
            created.append(f)
            f.write_bytes(base64.b64decode(row["base64"], validate=True))
            returns[key] = check_media(f)
            if returns[key].get("image"):
                created.append(f.with_suffix(".jpg"))
        if len(returns) != len(selected):
            raise ValueError("服务没有返回每一镜的结果")
    except Exception:
        for f in created:
            f.unlink(missing_ok=True)
        raise
    return {"outputs": returns, "model": cfg["model"]}


def role_prompt(asset):
    d = role_draft(asset)
    return "\n".join(
        line
        for line in (
            "角色设定图 · " + asset["name"],
            d["prompt"].strip(),
            "修改要求\n" + d["feedback"].strip() if d["feedback"].strip() else "",
            "以底图为身份依据，保留未要求变更的细节。",
            "第二张图片用于补充造型参考。" if d["reference"] else "",
        )
        if line
    )


def role_zip(p, asset, j):
    draft = role_draft(asset)
    versions = role_versions(asset)
    active = asset.get("active", 0)
    paths = {
        "original": versions[0]["image"],
        "active": asset["image"],
        "base": versions[draft["base"]]["image"],
        "reference": draft["reference"],
    }
    metadata = dict(
        schema="jingxu/character-brief/1",
        revision=p["rev"],
        name=asset["name"],
        asset=asset["id"],
        tags=asset.get("tags", ""),
        ratio=p["ratio"],
        style=p["style"],
        activeVersion=active + 1,
        baseVersion=draft["base"] + 1,
        originalCredit=versions[0].get("credit", ""),
        activeCredit=asset.get("credit", ""),
        baseCredit=versions[draft["base"]].get("credit", ""),
        credit=draft["credit"],
        prompt=draft["prompt"],
        feedback=draft["feedback"],
        images={},
    )
    tmp, final = OUT / (j + ".partial"), OUT / (j + ".zip")
    try:
        with zipfile.ZipFile(tmp, "w") as out:
            filenames = {}
            for key in ("base", "reference", "original", "active"):
                url = paths[key]
                if not url:
                    continue
                if url not in filenames:
                    file = media_file(url, "image")
                    filenames[url] = key + file.suffix.lower()
                    out.write(file, filenames[url])
                metadata["images"][key] = filenames[url]
            out.writestr("character.json", json.dumps(metadata, ensure_ascii=False, indent=2))
            out.writestr("prompt.txt", role_prompt(asset) + "\n")
            out.writestr(
                "README.txt",
                "选择 base 图和可选的 reference 图，按 prompt.txt 修改。"
                "original 与 active 用于对照。相同图片只保留一份，详见 character.json。\n"
                "将成图在「角色素材 → 角色改稿 → 导入候选图」中导回，核对后再采用。\n",
            )
        tmp.replace(final)
    finally:
        tmp.unlink(missing_ok=True)
    return dict(zip=final.name, asset=asset["id"])


def role_image(p, asset, report, cfg):
    """Use the existing image adapter, with a single, isolated virtual shot."""
    draft = role_draft(asset)
    base_image = role_versions(asset)[draft["base"]]["image"]
    prompt = role_prompt(asset)
    references = []
    if draft["reference"]:
        references.append(
            dict(id=uid(), name="改稿参考", type="角色", image=draft["reference"], tags="")
        )
    subject = shot(
        prompt,
        id=asset["id"],
        image=base_image,
        refs=[a["id"] for a in references],
        characters=[asset["name"]],
        scene="角色设定图",
        prompt=prompt,
    )
    isolated = dict(shots=[subject], assets=references, style=p["style"], ratio=p["ratio"])
    request = {"slot": "image", "shot": asset["id"]}
    result = invoke(isolated, request, report, cfg)
    version = dict(
        draft,
        image=result["outputs"][asset["id"]]["url"],
        source="模型 · " + cfg["model"],
        when=now(),
    )
    return dict(asset=asset["id"], baseImage=base_image, roleVersion=version)


@app.post("/api/role/preview")
def role_preview(body: dict):
    """Prepare a version change for the editor's existing optimistic save path."""
    require_fields(body, pid=str, rev=int, role=str, action=str)
    p = get(body["pid"])
    if p["rev"] != body["rev"]:
        raise HTTPException(409, "项目已更新，请刷新后再改稿")
    a = find_role(p, body["role"])
    action = body["action"]
    if action == "adopt":
        adopt_role(p, a, body.get("version"))
    else:
        versions = role_versions(a)
        if action == "import":
            require_fields(body, image=str)
            media_file(body["image"], "image")
            version = dict(role_draft(a), image=body["image"], source="导入候选图", when=now())
        elif action == "collect":
            require_fields(body, job=str)
            with db() as c:
                row = c.execute(
                    "SELECT result FROM jobs WHERE id=? AND pid=? AND status='完成'",
                    (body["job"], p["id"]),
                ).fetchone()
            result = json.loads(row[0]) if row else {}
            if result.get("asset") != a["id"] or not result.get("roleVersion"):
                raise ValueError("找不到本角色的有效改稿结果")
            version = dict(result["roleVersion"], job=body["job"])
            if (
                version["base"] >= len(versions)
                or versions[version["base"]]["image"] != result["baseImage"]
            ):
                raise ValueError("该任务的底图已不在当前版本记录中，请切回原项目版本")
        else:
            raise ValueError("未知的角色操作")
        if any(x["image"] == version["image"] for x in versions):
            raise ValueError("这张图片已经在版本列表中")
        a["versions"] = [*versions, version]
        a.setdefault("active", 0)
    check_project(p)
    return p


def work(j, p, b, cfg):
    def update(msg, status="运行", result=None):
        with db() as c:
            c.execute(
                "UPDATE jobs SET status=?,descr=?,result=? WHERE id=?",
                (status, msg, dump(result), j),
            )

    try:
        update("读取版本 v" + str(p["rev"]))
        mode = b["kind"]
        if mode in ("draft", "final"):
            result = render.render(p, j, update, mode == "final")
        elif mode in ("sample", "training", "project"):
            result = render.package(p, j, update, mode)
        elif mode == "role_zip":
            result = role_zip(p, find_role(p, b["role"]), j)
        elif "role" in b:
            result = role_image(p, find_role(p, b["role"]), update, cfg)
        else:
            result = invoke(p, b, update, cfg)
        result.update(rev=p["rev"], slot=b.get("slot"))
        update("完成 · 项目 v" + str(p["rev"]), "完成", result)
    except Exception as e:
        update(str(e)[:480] or "处理失败", "失败")


@app.post("/api/jobs")
def launch(body: dict):
    require_fields(body, kind=str, pid=str, rev=int)
    if not 1 <= body["rev"] < 2**63:
        raise ValueError("版本号无效")
    mode = body["kind"]
    cfg = None
    if mode == "model":
        require_fields(body, slot=str)
        if body["slot"] not in SLOTS:
            raise ValueError("未知模型接口")
        # Bind the destination when accepting the job. A settings change during
        # queueing must never redirect a pending upload to another endpoint.
        with settings_lock:
            cfg = config()[body["slot"]]
        if body["slot"] == "train" or not cfg["url"] or not cfg["model"]:
            raise ValueError("模型未连接")
        if "expected" in body and body["expected"] != cfg:
            raise HTTPException(409, "模型配置已变更，请刷新页面并核对发送地址")
    elif body.get("slot") is not None:
        raise ValueError("导出任务不使用模型接口")
    p = get(body["pid"], body["rev"])
    if cfg and cfg["provider"] != "custom":
        slot = body["slot"]
        if "role" in body:
            raise ValueError("角色改稿请使用自部署图像接口或导入候选图")
        if slot not in ("image", "video"):
            raise ValueError("千问配音请在角色配音页逐句试听后采用")
        cloud_token(slot, cfg, body)
        target = next((s for s in p["shots"] if s["id"] == body.get("shot")), None)
        if not target:
            raise ValueError("请选镜头")
        if slot == "video" and target.get("wanAudio") and body.get("confirmAudio") is not True:
            raise ValueError("请确认上传本镜配音")
        NATIVE[slot][1].validate(p, target, cfg["model"])
    name = {
        "draft": "预览合成",
        "final": "审定合成",
        "sample": "真实样例包",
        "training": "训练数据集",
        "project": "项目归档",
        "model": SLOTS.get(body.get("slot"), "模型"),
        "role_zip": "角色改稿单",
    }.get(mode)
    if not name:
        raise ValueError("任务类型错误")
    if mode == "role_zip" or "role" in body:
        require_fields(body, role=str)
        a = find_role(p, body["role"])
        if mode == "model" and body.get("slot") == "image":
            if body.get("confirmed") is not True or body.get("expected") != cfg:
                raise ValueError("请确认发送内容和模型地址")
            name = "角色出图"
        elif mode != "role_zip":
            raise ValueError("角色改稿仅支持图像接口或本地打包")
        name += " · " + a["name"]
    j = uid()
    with db() as c:
        c.execute(
            "INSERT INTO jobs VALUES(?,?,?,?,?,?,?)",
            (j, p["id"], now(), name, "等待", "已排队", "null"),
        )
    queue.submit(work, j, p, body, cfg)
    return {"id": j}


@app.get("/api/jobs/{pid}")
def jobs(pid: str):
    with db() as c:
        return [
            dict(dict(x), result=json.loads(x["result"]))
            for x in c.execute(
                "SELECT * FROM jobs WHERE pid=? ORDER BY rowid DESC LIMIT 80", (pid,)
            )
        ]


@app.get("/exports/{name}")
def download(name: str):
    if not re.fullmatch(r"[0-9a-f]{16}\.(mp4|txt|srt|zip)", name) or not (OUT / name).is_file():
        raise HTTPException(404)
    with db() as c:
        row = c.execute(
            "SELECT result FROM jobs WHERE id=? AND status='完成'", (name.split(".")[0],)
        ).fetchone()
    result = json.loads(row[0]) if row else None
    if not result or not any(result.get(k) == name for k in ("mp4", "credits", "srt", "zip")):
        raise HTTPException(404)
    return FileResponse(OUT / name)


@app.get("/api/guide/{page}")
def guide(page: str):
    if page not in (
        "guide",
        "optimize",
        "advanced",
        "characters",
        "research",
        "api",
        "review",
        "competitions",
    ):
        raise HTTPException(404)
    return HTMLResponse(
        MarkdownIt("commonmark", {"html": False})
        .enable("table")
        .render((ROOT / "docs" / (page + ".md")).read_text(encoding="utf-8-sig"))
    )


@app.get("/")
def index():
    return FileResponse(ROOT / "static/index.html")


for route, path in [("static", ROOT / "static"), ("sample", ROOT / "sample"), ("media", MEDIA)]:
    app.mount("/" + route, StaticFiles(directory=path))
if __name__ == "__main__":
    if not (ROOT / "static/app.js").is_file():
        raise SystemExit("请先运行 npm --prefix src ci 和 npm --prefix src run build")
    parser = argparse.ArgumentParser(description="镜序 · 本地漫剧工作台")
    parser.add_argument("--cloud", action="store_true", help="在终端安全输入本次使用的百炼北京密钥")
    if parser.parse_args().cloud and not os.environ.get(CLOUD_ENV, "").strip():
        session_token = getpass.getpass("百炼北京 API Key（输入不显示，留空跳过） ").strip()
    setup()
    print(f"工作台已准备好，请打开 http://127.0.0.1:{PORT}/")
    uvicorn.run(
        app, host="127.0.0.1", port=PORT, access_log=False, log_level="warning", proxy_headers=False
    )
