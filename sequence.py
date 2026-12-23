#!/usr/bin/env python3
"""Sequential video takes through the local Jingxu HTTP API, with opt-in execution."""

import argparse
import math
import re
import secrets
import sys
from datetime import datetime
from time import monotonic, sleep

import httpx

ADAPTER = "http://127.0.0.1:18766/video"
MODEL = "wan-local"
# Keep these fields in sync with candidate() in src/app.jsx.
BACKUP = (
    "video image endImage poster audio duration trim prompt "
    "strategy seed refs note motionPlan generatedPrompt basePrompt preTimed"
).split()
DEFAULTS = dict(
    wanAudio=False, videoModel="", voiceLead=0, voiceTail=0, videoSeconds=0, voiceSeconds=0
)


class Stopped(Exception):
    """An actionable error. The caller must not silently retry POSTs."""


class Rejected(Stopped):
    """A finished take could not be used. Do not reattach it on the next run."""


def api(client, route, **body):
    if body:
        reply = client.post("/api/" + route, json=body)
    else:
        reply = client.get("/api/" + route)
    if not reply.is_success:
        try:
            detail = reply.json()["detail"]
        except (KeyError, TypeError, ValueError):
            detail = "请检查本地镜序是否已启动并使用正确的版本"
        raise Stopped(f"{route} 返回 {reply.status_code} · {detail}")
    return reply.json()


def local_slot(client):
    slot = api(client, "home")["slots"]["video"]
    expected = dict(provider="custom", url=ADAPTER, model=MODEL, env="")
    if any(slot.get(key) != value for key, value in expected.items()):
        raise Stopped(f"请将自定义视频服务设为 {ADAPTER}，模型 {MODEL}，令牌变量留空")
    return slot


def current(client, project):
    fresh = api(client, "project/" + project["id"])
    if fresh["rev"] != project["rev"]:
        raise Stopped("项目已在别处更新。请先核对最新版本，本次不会覆盖它")


def save(client, project, label):
    # /save checks rev again inside BEGIN IMMEDIATE, including during concurrent edits.
    rev = api(client, "save", project=project, label=label)["rev"]
    if rev != project["rev"] + 1:
        raise Stopped("保存版本异常，请刷新项目")
    project["rev"] = rev


def replace(shot, label, **changes):
    backup = {k: shot[k] for k in BACKUP if k in shot}
    backup.update({k: shot.get(k, value) for k, value in DEFAULTS.items()})
    backup.update(
        id=secrets.token_hex(8), label=label, when=datetime.now().isoformat(timespec="seconds")
    )
    shot["candidates"].insert(0, backup)
    shot.update(changes, checks={}, review="待审", train=False, confirmed="", observed="")


def validate(shot, index):
    plan = shot.get("motionPlan") or {}
    join = isinstance(plan, dict) and plan.get("join") is True
    if join and index == 0:
        raise Stopped("第一镜没有上一镜。请取消接续并设置本镜首帧")
    if not join and not shot["image"]:
        raise Stopped("缺少本镜首帧。请补图，或在连续动作处开启接续")
    if shot["strategy"] == "首尾帧" and not shot["endImage"]:
        raise Stopped("首尾帧模式缺少尾帧")
    if shot.get("wanAudio"):
        raise Stopped("本地适配器只生成画面，请关闭配音驱动。已录对白可继续保留")
    if not 0.25 <= shot["duration"] <= 15:
        raise Stopped("本地单镜时长应为 0.25～15 秒，请先调整镜长")
    if not (shot["description"].strip() or shot["prompt"].strip()):
        raise Stopped("请补充本镜的动作或提示词")
    return join


def submit(client, project, shot, join, number, slot):
    pid, sid = project["id"], shot["id"]
    if join:
        frame = api(client, "previous-frame", pid=pid, rev=project["rev"], shot=sid)
        if frame["kind"] != "image" or not frame["url"]:
            raise Stopped("上一镜尾帧提取失败")
        replace(shot, "接续上一镜前", image=frame["url"], poster="")
        save(client, project, f"第 {number} 镜 · 接续上一镜剪辑尾帧")
    # Jingxu binds the endpoint to this exact snapshot when it accepts the job.
    current(client, project)
    rev = project["rev"]
    job = api(client, "jobs", kind="model", slot="video", expected=slot, pid=pid, rev=rev, shot=sid)
    # Save the receipt outside the shot so it cannot be sent to the video adapter.
    project["sequenceJob"] = dict(job=job["id"], pid=pid, shot=sid, rev=rev)
    save(client, project, f"第 {number} 镜 · 已提交本地视频任务")
    return project["sequenceJob"]


def status(client, pid, job_id):
    jobs = api(client, "jobs/" + pid)
    for job in jobs:
        if job["id"] == job_id and job["pid"] == pid:
            return job
    raise Stopped("任务已不在最近记录中。请核对任务列表和项目历史")


def wait_output(client, project, shot, ticket, timeout, poll):
    start = monotonic()
    while True:
        job = status(client, project["id"], ticket["job"])
        if job["status"] not in {"等待", "运行"}:
            break
        if monotonic() - start >= timeout:
            raise Stopped("等待超时。任务可能仍在运行，复用原命令即可接着等待")
        sleep(poll)
    if job["status"] != "完成":
        raise Stopped(f"本地任务{job['status']} · {job['descr']}")
    result = job["result"]
    if (
        result["rev"] != ticket["rev"]
        or result["slot"] != "video"
        or result["model"] != MODEL
        or set(result["outputs"]) != {shot["id"]}
    ):
        raise Rejected("任务版本、模型或返回镜头不匹配，请检查任务记录")
    media = result["outputs"][shot["id"]]
    if media["kind"] != "video" or not media["url"] or not media.get("image"):
        raise Rejected("未得到经镜序校验的视频及封面")
    if not math.isfinite(media["seconds"]) or media["seconds"] + 0.011 < shot["duration"]:
        raise Rejected("生成的视频未覆盖完整镜长，请检查 ComfyUI 输出")
    return media


def sequence(client, pid, *, run=False, timeout=1200, poll=1.0):
    """Return the number of missing shots planned or completed."""
    if not re.fullmatch("[0-9a-f]{16}", pid):
        raise Stopped("项目 ID 应为镜序生成的 16 位小写十六进制编号")
    project = api(client, "project/" + pid)
    if project["id"] != pid or not project["shots"]:
        raise Stopped("请确认项目编号，并先生成分镜")
    print(f"{project['name']} · v{project['rev']} · {'本地连拍' if run else '预检，未提交任务'}")
    # A copied project cannot resume another project's job. A hand-picked
    # replacement or a removed shot also supersedes an outstanding request.
    receipt = project.get("sequenceJob")
    if receipt and (
        receipt["pid"] != pid
        or not any(s["id"] == receipt["shot"] and not s["video"] for s in project["shots"])
    ):
        project.pop("sequenceJob")
    count = 0
    for index, shot in enumerate(project["shots"]):
        number = index + 1
        if shot["video"]:
            print(f"第 {number} 镜 · 跳过已有视频")
            continue
        try:
            join = validate(shot, index)
            print(
                f"第 {number} 镜 · {'接上一镜剪辑尾帧' if join else '使用本镜首帧'} · {shot['duration']:g} 秒",
                flush=True,
            )
            count += 1
            if not run:
                continue
            slot = local_slot(client)
            ticket = project.get("sequenceJob")
            if ticket:
                job = status(client, pid, ticket["job"])
                if job["status"] in {"失败", "中断"}:
                    project.pop("sequenceJob")
                    ticket = None
                elif ticket["rev"] + 1 != project["rev"] or ticket["shot"] != shot["id"]:
                    raise Stopped(
                        "上次连拍后版本已改变，不能自动采用旧任务。请核对任务，必要时另建副本"
                    )
            if not ticket:
                ticket = submit(client, project, shot, join, number, slot)
            print(f"第 {number} 镜 · 等待任务 {ticket['job']}", flush=True)
            try:
                media = wait_output(client, project, shot, ticket, timeout, poll)
            except Rejected:
                current(client, project)
                project.pop("sequenceJob")
                save(client, project, f"第 {number} 镜 · 本地视频未采用")
                raise
            current(client, project)
            replace(
                shot,
                "采用本地视频前",
                video=media["url"],
                videoSeconds=media["seconds"],
                poster=media["image"],
                trim=0,
                videoModel=MODEL,
            )
            project.pop("sequenceJob")
            save(client, project, f"第 {number} 镜 · 采用本地视频，待审")
            print(f"第 {number} 镜 · 已保存 v{project['rev']}，待审", flush=True)
        except Stopped as error:
            raise Stopped(f"第 {number} 镜 · {error}") from error
    if count and not run:
        local_slot(client)
    return count


def main(argv=None):
    parser = argparse.ArgumentParser(description="顺序补齐本地镜序中缺少视频的镜头。默认只读预检。")
    parser.add_argument("pid", help="项目 ID")
    parser.add_argument("--port", type=int, default=18765, help="镜序工作台端口")
    parser.add_argument("--run", action="store_true", help="向已配置的本机适配器提交任务并采用视频")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("端口应在 1 到 65535 之间")
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{args.port}",
            headers={"X-Jingxu": "1"},
            timeout=120,
            trust_env=False,
            follow_redirects=False,
        ) as client:
            count = sequence(client, args.pid, run=args.run)
    except (Stopped, httpx.HTTPError, KeyError, TypeError, ValueError) as error:
        print(
            f"连拍停止 · {error}。请检查本地镜序和任务记录，已保存的镜头会保留。", file=sys.stderr
        )
        return 1
    except KeyboardInterrupt:
        print("停止等待。后台任务不会被取消，请核对工作台后继续。", file=sys.stderr)
        return 130
    print(f"{'已生成' if args.run else '计划生成'} {count} 镜")
    return 0


if __name__ == "__main__":
    sys.exit(main())
