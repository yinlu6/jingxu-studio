"""Local-only jingxu/1 video adapter for an owner's tested ComfyUI API workflow."""

import argparse
import base64
import copy
import json
import math
import re
import secrets
import subprocess
import tempfile
import uuid
from pathlib import Path
from time import monotonic, sleep

import httpx
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

import render

FPS = 24
MODEL = "wan-local"
MIB = 1024 * 1024
MAX_VIDEO = 96 * MIB
REQUIRED = {"prompt", "first", "frames", "fps", "width", "height", "output"}


def _native_mapping(graph):
    """Only infer unambiguous direct native links; never guess which encoder is positive."""

    def single(*types):
        matches = [k for k, node in graph.items() if node["class_type"] in types]
        if len(matches) != 1:
            raise ValueError(f"不能唯一确定 {types[0]}，请用 --map 指定节点")
        return matches[0]

    def source(node, name, kind):
        link = graph[node]["inputs"].get(name)
        if (
            isinstance(link, list)
            and len(link) == 2
            and isinstance(link[0], str)
            and graph.get(link[0], {}).get("class_type") == kind
        ):
            return link[0]
        raise ValueError(f"不能确定 {name} 对应的 {kind}，请用 --map 指定节点")

    wan = single("WanImageToVideo", "WanFirstLastFrameToVideo")
    out = single("SaveVideo")
    bindings = {
        "prompt": source(wan, "positive", "CLIPTextEncode") + ".text",
        "first": source(wan, "start_image", "LoadImage") + ".image",
        "width": wan + ".width",
        "height": wan + ".height",
        "frames": wan + ".length",
        "fps": source(out, "video", "CreateVideo") + ".fps",
        "output": out,
    }
    if "end_image" in graph[wan]["inputs"]:
        bindings["last"] = source(wan, "end_image", "LoadImage") + ".image"
    seeds = []
    for key, node in graph.items():
        if node["class_type"] == "KSampler":
            seeds.append(key + ".seed")
        elif (
            node["class_type"] == "KSamplerAdvanced" and node["inputs"].get("add_noise") == "enable"
        ):
            seeds.append(key + ".noise_seed")
    if len(seeds) == 1:
        bindings["seed"] = seeds[0]
    return bindings


class Workflow:
    """The workflow and editable input locations come from local files, never the client."""

    def __init__(self, graph, mapping=None):
        if (
            not isinstance(graph, dict)
            or not graph
            or not all(
                isinstance(n, dict) and n.get("class_type") and isinstance(n.get("inputs"), dict)
                for n in graph.values()
            )
        ):
            raise ValueError("请使用 ComfyUI 导出的 API 格式 JSON")
        if mapping is None:
            mapping = _native_mapping(graph)
        if not isinstance(mapping, dict) or not REQUIRED <= mapping.keys() <= REQUIRED | {
            "last",
            "seed",
        }:
            raise ValueError("请检查映射表字段，参阅 docs/comfy-motion.md")
        self.graph = graph
        self.output = mapping["output"]
        if not isinstance(self.output, str) or self.output not in graph:
            raise ValueError("映射表的 output 必须指向视频保存节点")
        self.keys = {}
        for key, item in mapping.items():
            if key == "output":
                continue
            node, _, field = str(item).rpartition(".")
            value = graph.get(node, {}).get("inputs", {}).get(field)
            if type(value) not in (str, float, int) or (node, field) in self.keys.values():
                raise ValueError(f"映射 {key} 须指向独立的常量输入，不能断开工作流连线")
            self.keys[key] = (node, field)
        dims = []
        for key in ("width", "height"):
            node, field = self.keys[key]
            size = graph[node]["inputs"][field]
            if type(size) is not int or not 128 <= size <= 4096 or size % 16:
                raise ValueError("请在 API 工作流中设置 128～4096 之间、能被 16 整除的宽高")
            dims.append(size)
        self.short, self.long = sorted(dims)

    @classmethod
    def load(cls, graph, mapping=None):
        return cls(
            json.loads(graph.read_text(encoding="utf-8-sig")),
            json.loads(mapping.read_text(encoding="utf-8-sig")) if mapping else None,
        )

    def dimensions(self, ratio):
        if ratio == "1:1":
            return self.short, self.short
        if ratio not in ("9:16", "16:9") or abs(self.long / self.short - 16 / 9) > 0.06:
            raise ValueError("工作流宽高和项目画幅不符，请使用接近 16:9 的尺寸")
        return (self.short, self.long) if ratio == "9:16" else (self.long, self.short)

    def bind(self, values):
        graph = copy.deepcopy(self.graph)
        for key, (node, field) in self.keys.items():
            graph[node]["inputs"][field] = values[key]
        return graph


def _image(files, ref, folder, key):
    data = files.get(ref) if isinstance(ref, str) and ref else None
    if not isinstance(data, str) or not data:
        raise ValueError("缺少首帧或尾帧，请先上传图片或使用上一镜末帧")
    if len(data) > 28 * MIB:
        raise ValueError("单张图片超过 20 MiB")
    try:
        raw = base64.b64decode(data, validate=True)
    except ValueError:
        raise ValueError("图片 Base64 无效") from None
    ext = Path(ref).suffix.lower().lstrip(".")
    decoder = {"png": "png", "jpg": "mjpeg", "jpeg": "mjpeg", "webp": "webp"}.get(ext)
    if not decoder or len(raw) > 20 * MIB:
        raise ValueError("请使用不超过 20 MiB 的 PNG、JPEG 或 WebP")
    path = folder / (key + "." + ext)
    path.write_bytes(raw)
    try:
        render.ff(
            ["-xerror", "-abort_on", "empty_output", "-f", "image2pipe", "-c:v", decoder]
            + render.input_file(path)
            + ["-frames:v", 1, "-f", "null", "-"],
            15,
        )
    except ValueError:
        raise ValueError("首帧或尾帧解码失败") from None
    return raw, ext


def _prepare(req, workflow, folder, tail_workflow=None):
    if (
        req.get("schema") != "jingxu/1"
        or req.get("operation") != "video"
        or req.get("model") != MODEL
    ):
        raise ValueError("仅接受 jingxu/1 的单镜视频请求，模型 ID 请填 wan-local")
    shots, files = req.get("shots"), req.get("files")
    if (
        not isinstance(shots, list)
        or len(shots) != 1
        or not isinstance(shots[0], dict)
        or not isinstance(files, dict)
    ):
        raise ValueError("请提交一个镜头及图片")
    shot = shots[0]
    sid = shot.get("id")
    if not isinstance(sid, str) or not sid.strip():
        raise ValueError("缺少镜头 ID")
    duration = shot.get("duration")
    if type(duration) not in (int, float) or not 0.25 <= duration <= 15:
        raise ValueError("单镜时长限 0.25～15 秒，请拆分过长的动作")
    if shot.get("wanAudio"):
        raise ValueError("本地工作流只生成画面，请关闭配音驱动，合成时使用独立配音")
    tail = shot.get("strategy") == "首尾帧"
    if tail and tail_workflow:
        workflow = tail_workflow
    if tail != ("last" in workflow.keys):
        raise ValueError("首尾帧模式须使用含 last 的映射，单首帧模式请改用不含 last 的映射")
    seed = str(shot.get("seed", "")).strip()
    if seed and (not re.fullmatch("[0-9]{1,16}", seed) or "seed" not in workflow.keys):
        raise ValueError("请在映射表指定 seed 并填写最多 16 位数字，或清空种子")
    parts = [
        shot.get(k, "") for k in ("description", "prompt", "blocking", "camera", "before", "after")
    ]
    parts.append(req.get("style", ""))
    if not all(isinstance(t, str) for t in parts) or not any(t.strip() for t in parts[:2]):
        raise ValueError("请给出本镜动作并检查提示词、站位与场景文字")
    labels = ("动作", "提示", "站位", "运镜", "入镜", "离镜", "风格")
    lines = [f"{duration:g} 秒连续镜头，保持身份、服装和运动方向。起势、动作与收势自然衔接。"]
    for label, part in zip(labels, parts, strict=True):
        if part.strip() and not (label == "提示" and part == parts[0]):
            lines.append(f"{label} · {part.strip()}")
    width, height = workflow.dimensions(req.get("ratio"))
    needed = math.ceil(duration * FPS - 1e-8)
    # Wan's temporal latent layout accepts 4k+1. The editor uses only its scheduled window.
    values = dict(
        prompt="\n".join(lines),
        width=width,
        height=height,
        fps=FPS,
        frames=((needed + 2) // 4) * 4 + 1,
        seed=int(seed) if seed else secrets.randbits(48),
    )
    images = {"first": _image(files, shot.get("image"), folder, "first")}
    if tail:
        images["last"] = _image(files, shot.get("endImage"), folder, "last")
    return workflow, sid, images, values, needed


def _json(response):
    response.raise_for_status()
    try:
        data = response.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise ValueError("ComfyUI 响应格式异常，请检查本机端口和工作流")
    return data


def _submit(client, workflow, images, values):
    for key, (raw, ext) in images.items():
        name = f"jingxu-{uuid.uuid4().hex}.{ext}"
        mime = "image/jpeg" if ext == "jpg" else "image/" + ext
        result = _json(client.post("/upload/image", files={"image": (name, raw, mime)}))
        if result.get("name") != name or result.get("subfolder") or result.get("type") != "input":
            raise ValueError("ComfyUI 未确认图片上传，未提交生成")
        values[key] = name
    out = _json(client.post("/prompt", json={"prompt": workflow.bind(values)}))
    task = out.get("prompt_id")
    if not isinstance(task, str) or not re.fullmatch(r"[\w-]{1,100}", task):
        raise ValueError("未获得任务编号，请在 ComfyUI 核对队列再操作")
    return task


def _output(item, node):
    outputs = item.get("outputs")
    data = outputs.get(node) if isinstance(outputs, dict) else None
    if isinstance(data, dict):
        for field in ("images", "videos", "gifs"):
            for file in data.get(field, []) if isinstance(data.get(field), list) else []:
                if not isinstance(file, dict) or file.get("type") != "output":
                    continue
                name, folder = file.get("filename"), file.get("subfolder", "")
                if (
                    isinstance(name, str)
                    and name.lower().endswith(".mp4")
                    and isinstance(folder, str)
                    and "/" not in name
                    and ".." not in folder.split("/")
                    and not folder.startswith("/")
                    and not re.search(r"[:\\\x00]", folder + name)
                ):
                    return {"type": "output", "filename": name, "subfolder": folder}
    raise ValueError("保存节点没有输出 MP4，请检查 output 编号与封装设置")


def _poll(client, task, node, deadline):
    while monotonic() < deadline:
        item = _json(client.get("/history/" + task)).get(task)
        if item is not None:
            status = item.get("status") if isinstance(item, dict) else None
            if not isinstance(status, dict) or status.get("status_str") not in (
                "success",
                "running",
                "pending",
            ):
                raise ValueError("ComfyUI 执行失败，请查看本地工作流历史 · " + task)
            if status.get("completed") is True:
                return _output(item, node)
        sleep(1)
    raise TimeoutError


def _check_video(raw, clean, params, needed):
    # Inspect actual decoded timestamps and luminance changes. Do not create missing frames.
    try:
        log = render.ff(
            ["-xerror", "-f", "mov"]
            + render.input_file(raw)
            + [
                "-map",
                "0:V:0",
                "-vf",
                "showinfo=checksum=0,scale=96:96,format=yuv420p,tblend=all_mode=difference,"
                "signalstats,metadata=print:key=lavfi.signalstats.YAVG",
                "-fps_mode",
                "passthrough",
                "-frames:v",
                needed,
                "-f",
                "null",
                "-",
            ],
            40,
        )
    except ValueError:
        raise ValueError("ComfyUI 返回的视频无法解码") from None
    frames = re.findall(r"pts_time:([\d.e+-]+).*?\bs:(\d+)x(\d+)", log)
    changes = [float(x) for x in re.findall(r"lavfi.signalstats.YAVG=([\d.e+-]+)", log)]
    if len(frames) < needed or len(changes) < needed - 1:
        raise ValueError("实际视频帧数不足，请检查工作流帧数映射")
    if not re.search(r"frame_rate:\s*24/1\b", log):
        raise ValueError("请设置工作流视频输出帧率为 24 fps")
    for index, (pts, w, h) in enumerate(frames[:needed]):
        if (int(w), int(h)) != (params["width"], params["height"]):
            raise ValueError("输出尺寸与工作流要求不符，请核对宽高映射或旋转设置")
        if abs(float(pts) - index / FPS) > 0.004:
            raise ValueError("视频时间戳不连续，请检查帧率与丢帧")
    moving = run = 0
    for change in changes[: needed - 1]:
        if change < 0.1:
            run += 1
            if run >= max(24, math.ceil(needed * 0.5)):
                raise ValueError("本镜存在长时间冻结，请重做动作或缩短镜头")
        else:
            moving += 1
            run = 0
    if moving < math.ceil(0.12 * (needed - 1)):
        raise ValueError("画面几乎静止，请检查是否错误返回静帧或切图")
    # Strip graph metadata and incidental audio, retaining the original motion and timebase.
    try:
        render.ff(
            ["-f", "mov"]
            + render.input_file(raw)
            + [
                "-map",
                "0:V:0",
                "-map_metadata",
                "-1",
                "-map_chapters",
                "-1",
                "-frames:v",
                params["frames"],
                "-c:v",
                "copy",
                "-movflags",
                "+faststart",
                clean,
            ],
            30,
        )
    except ValueError:
        raise ValueError("无法封装视频，请检查输出编码") from None


def generate(req, workflow, port, timeout, tail_workflow=None):
    with (
        tempfile.TemporaryDirectory() as tmp,
        httpx.Client(
            base_url=f"http://127.0.0.1:{port}", timeout=30, trust_env=False, follow_redirects=False
        ) as client,
    ):
        folder = Path(tmp)
        workflow, sid, images, params, needed = _prepare(req, workflow, folder, tail_workflow)
        task = _submit(client, workflow, images, params)
        print("ComfyUI 已提交 ·", task, flush=True)
        deadline = monotonic() + timeout
        result = _poll(client, task, workflow.output, deadline)
        raw, clean = folder / "raw.mp4", folder / "video.mp4"
        with client.stream("GET", "/view", params=result) as response, raw.open("wb") as file:
            response.raise_for_status()
            for chunk in response.iter_bytes(1024 * 1024):
                if monotonic() > deadline:
                    raise TimeoutError
                if file.tell() + len(chunk) > MAX_VIDEO:
                    raise ValueError("单镜输出超过 96 MiB")
                file.write(chunk)
        _check_video(raw, clean, params, needed)
        return {
            "outputs": [
                {
                    "id": sid,
                    "ext": "mp4",
                    "base64": base64.b64encode(clean.read_bytes()).decode("ascii"),
                }
            ]
        }


def create_app(workflow, port=8188, timeout=720, tail_workflow=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        headers = request.headers
        if (
            headers.get("origin")
            or headers.get("content-type", "").split(";")[0] != "application/json"
        ):
            return JSONResponse({"detail": "请从镜序本地后端提交 JSON"}, 403)
        size = headers.get("content-length", "")
        if not size.isdecimal() or int(size) > 140 * MIB:
            return JSONResponse({"detail": "请求媒体过大或缺少长度"}, 413)
        return await call_next(request)

    @app.post("/video")
    def video(req: dict):
        try:
            return generate(req, workflow, port, timeout, tail_workflow)
        except (TimeoutError, subprocess.TimeoutExpired, httpx.TimeoutException):
            detail = "生成或下载超时，请先核对本地 ComfyUI 队列，避免重复提交"
            code = 504
        except httpx.HTTPStatusError as error:
            detail = f"ComfyUI 返回 HTTP {error.response.status_code}，请检查工作流与任务历史"
            code = 502
        except httpx.HTTPError:
            detail = "无法连接本机 ComfyUI，请检查端口与任务状态"
            code = 502
        except ValueError as error:
            detail = str(error)[:240]
            code = 422
        print(detail, flush=True)
        return JSONResponse({"adapter": "jingxu-comfy/1", "detail": detail}, code)

    return app


def main():
    parser = argparse.ArgumentParser(description="镜序本机 ComfyUI 视频适配器")
    parser.add_argument("--workflow", required=True, type=Path, help="ComfyUI API 格式 JSON")
    parser.add_argument("--map", type=Path, help="复杂工作流可指定输入与输出节点映射 JSON")
    parser.add_argument("--tail-workflow", type=Path, help="混合连拍时额外指定首尾帧工作流")
    parser.add_argument("--tail-map", type=Path, help="额外首尾帧工作流的节点映射 JSON")
    parser.add_argument("--port", type=int, default=18766)
    parser.add_argument("--comfy-port", type=int, default=8188)
    parser.add_argument("--timeout", type=int, default=720)
    parser.add_argument("--check", action="store_true", help="只核对本地工作流与映射，不连接服务")
    args = parser.parse_args()
    if (
        not 1 <= args.timeout <= 750
        or not all(0 < p <= 65535 for p in (args.port, args.comfy_port))
        or args.port == args.comfy_port
    ):
        parser.error("请使用不同的有效端口，超时时间为 1～750 秒")
    if args.tail_map and not args.tail_workflow:
        parser.error("--tail-map 需要同时指定 --tail-workflow")
    tail_workflow = None
    try:
        workflow = Workflow.load(args.workflow, args.map)
        if args.tail_workflow:
            tail_workflow = Workflow.load(args.tail_workflow, args.tail_map)
            if "last" in workflow.keys or "last" not in tail_workflow.keys:
                parser.error("混合连拍时 --workflow 只接首帧，--tail-workflow 接首尾两帧")
    except (ValueError, OSError) as error:
        parser.error(str(error))
    if args.check:
        for item in filter(None, (workflow, tail_workflow)):
            bindings = {key: ".".join(pair) for key, pair in item.keys.items()}
            print(json.dumps(dict(bindings, output=item.output), ensure_ascii=False, indent=2))
        print("工作流与映射检查通过。未连接 ComfyUI 或加载模型。")
        return
    uvicorn.run(
        create_app(workflow, args.comfy_port, args.timeout, tail_workflow),
        host="127.0.0.1",
        port=args.port,
    )


if __name__ == "__main__":
    main()
