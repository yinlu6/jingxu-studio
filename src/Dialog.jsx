import React, { useEffect, useState } from "react";
import {
  Plus,
  ChevronRight,
  ArrowRight,
  Undo2,
  Copy,
  X,
  Download,
  FileArchive,
  RefreshCw,
  FolderOpen,
  ClipboardCheck,
  MonitorPlay,
} from "lucide-react";
import { useStudio, sec, len, cover, api, download, B } from "./shared";

export default function Dialog() {
  const { p, s, modal, run, flush, notify, change, edit, jobs, select, go, h, open, candidate } =
    useStudio();
  const { dialog } = useStudio(),
    [name, N] = useState(""),
    [ratio, setRatio] = useState("9:16"),
    [hist, L] = useState([]),
    [error, E] = useState(""),
    [busy, processing] = useState(false);
  const [omitSound, omit] = useState({});
  const stills = p.shots.filter((x) => !x.video && x.image);
  const missing = p.shots.findIndex((x) => !x.video && !x.image);
  const close = () => modal("");
  useEffect(() => {
    let e = (x) => {
      if (x.key === "Escape") close();
    };
    document.addEventListener("keydown", e);
    if (dialog === "history")
      flush()
        .then(() => api("history/" + p.id))
        .then(L)
        .catch((e) => E(e.message));
    return () => document.removeEventListener("keydown", e);
  }, []);
  async function create(copy = false, sample = false) {
    try {
      processing(true);
      await flush();
      let x = await api("create", { name, ratio, copy: copy ? p.id : "", sample });
      await open(x.id, x);
    } catch (e) {
      E(e.message);
      processing(false);
    }
  }
  async function restore(r) {
    try {
      let old = await api("project/" + p.id + "?rev=" + r);
      change({ ...old, rev: p.rev }, "恢复 v" + r);
      select(0);
      close();
      notify("已恢复为新版本");
    } catch (e) {
      notify(e.message);
    }
  }
  async function adopt(r, keepSound) {
    try {
      const latest = await flush();
      if (latest.id !== p.id || latest.shots !== p.shots)
        return notify("项目已变更，请重新选择候选");
      if (
        r.rev !== latest.rev &&
        !confirm("此任务基于旧版本，采用后会保留当前素材作为候选。继续吗？")
      )
        return;
    } catch {
      return;
    }
    if (r.shots) {
      if (
        !confirm(
          "采用模型规划的 " + r.shots.length + " 镜并替换现有分镜？历史中会保留之前保存的版本。",
        )
      )
        return;
      change({ shots: r.shots }, "采用模型规划");
      select(0);
    } else if (r.outputs) {
      if (Object.keys(r.outputs).some((id) => !p.shots.find((x) => x.id === id)))
        return notify("原镜头已移除，请核对历史版本");
      change(
        {
          shots: p.shots.map((x) => {
            let y = r.outputs[x.id];
            return !y
              ? x
              : candidate(
                  x,
                  y.kind === "video"
                    ? {
                        video: y.url,
                        poster: y.image || "",
                        trim: 0,
                        videoModel: r.model,
                        ...(r.provider === "wan" ? { strategy: "图生视频" } : {}),
                        ...(!x.audio && keepSound && r.originalSound
                          ? { audio: r.originalSound }
                          : {}),
                      }
                    : y.kind === "image"
                      ? { image: y.url, poster: "" }
                      : { audio: y.url, wanAudio: false },
                  "采用 " + r.model + " 前",
                );
          }),
        },
        "采用模型候选",
      );
    }
    if (r.outputs) select(p.shots.findIndex((x) => r.outputs[x.id]));
    go(r.slot === "speech" ? "voice" : r.provider === "wan" ? "motion" : "board");
  }
  const title = {
    projects: "项目管理",
    history: "项目历史",
    jobs: "任务与下载",
    export: "导出项目",
    candidates: "当前镜头 · 候选版本",
  }[dialog];
  return (
    <div
      className="shade"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <section className="dialog" role="dialog" aria-label={title} aria-modal="true">
        <div className="between">
          <h2>{title}</h2>
          <B icon={X} title="关闭" kind="plain" onClick={close} />
        </div>
        <div className="stack dialogBody">
          {dialog === "projects" && (
            <>
              <div className="row">
                <input placeholder="新项目名" value={name} onChange={(e) => N(e.target.value)} />
                <select
                  aria-label="新项目画幅"
                  value={ratio}
                  onChange={(e) => setRatio(e.target.value)}
                >
                  <option value="9:16">竖屏 9:16</option>
                  <option value="16:9">横屏 16:9</option>
                  <option value="1:1">方形 1:1</option>
                </select>
                <B
                  icon={Plus}
                  kind="primary"
                  onClick={() => create()}
                  disabled={!name.trim() || busy}
                >
                  新建项目
                </B>
              </div>
              <div className="row">
                <B icon={Copy} disabled={busy} onClick={() => create(true)}>
                  复制当前项目
                </B>
                <B icon={RefreshCw} disabled={busy} onClick={() => create(false, true)}>
                  导入全新原片样例
                </B>
              </div>
              {h.projects.map((row) => (
                <button key={row.id} className="lineitem" onClick={() => open(row.id)}>
                  <FolderOpen size={18} />
                  <div className="grow">
                    <b>{row.id === p.id ? p.name : row.name}</b>
                    <small>{row.id === p.id ? "当前项目" : row.created}</small>
                  </div>
                  <ChevronRight size={16} />
                </button>
              ))}
            </>
          )}
          {dialog === "history" && (
            <>
              <p>最近 200 次保存。恢复会创建新版本，之前的记录保持可用。</p>
              {hist.map((r) => (
                <div key={r.rev} className="lineitem">
                  <span className="num">v{r.rev}</span>
                  <div className="grow">
                    <b>{r.label}</b>
                    <small>{r.created}</small>
                  </div>
                  <B disabled={p.rev === r.rev} icon={Undo2} onClick={() => restore(r.rev)}>
                    {p.rev === r.rev ? "当前" : "恢复"}
                  </B>
                </div>
              ))}
            </>
          )}
          {dialog === "export" && (
            <>
              <p>
                输出 {p.ratio}　·　{p.shots.length} 镜　·　{sec(len(p.shots))} 秒　·　已审{" "}
                {p.shots.filter((x) => x.review === "通过").length} 镜
              </p>
              {missing >= 0 && (
                <div className="warning">
                  第 {missing + 1} 镜还没有画面，暂时无法合成。
                  <button
                    className="link"
                    onClick={() => {
                      select(missing);
                      go("board");
                    }}
                  >
                    去添加素材
                  </button>
                </div>
              )}
              {!!stills.length && (
                <div className="warning">
                  {stills.length} 镜只有图片，预览时会静止。合成不会生成人物动作。
                  <button
                    className="link"
                    onClick={() => {
                      select(p.shots.indexOf(stills[0]));
                      go("motion");
                    }}
                  >
                    去生成视频
                  </button>
                </div>
              )}
              {p.meta.kind === "motion-comic" && (
                <div className="stack">
                  <label className="row">
                    <input
                      type="checkbox"
                      checked={p.meta.burnCaptions !== false}
                      onChange={(e) => {
                        const burnCaptions = e.target.checked;
                        change(
                          (q) => ({ ...q, meta: { ...q.meta, burnCaptions } }),
                          "切换合成字幕",
                        );
                      }}
                    />
                    合成时将对白字幕写入画面
                  </label>
                  <small>
                    取消勾选可导出无对白字幕版。两种版本均保留原片字卡，并单独输出 SRT。
                  </small>
                </div>
              )}
              {[
                [
                  "draft",
                  "合成预览 MP4",
                  "允许待审素材。缺视频时用静帧，过短片段定格至镜尾。",
                  MonitorPlay,
                ],
                [
                  "final",
                  "合成审定版 MP4",
                  "所有镜头均须通过审片、规则校验并有足长视频。",
                  ClipboardCheck,
                ],
                [
                  "project",
                  "项目资料包 ZIP",
                  "当前版本 JSON、媒体、标注与署名，供归档和交接。",
                  FileArchive,
                ],
              ].map(([k, t, d, I]) => (
                <button
                  key={k}
                  className="lineitem"
                  onClick={() => run(k)}
                  disabled={
                    k !== "project" &&
                    (!p.shots.length || missing >= 0 || (k === "final" && !!stills.length))
                  }
                >
                  <I size={21} />
                  <div className="grow">
                    <b>{t}</b>
                    <p>{d}</p>
                  </div>
                  <ArrowRight size={17} />
                </button>
              ))}
              <B icon={Download} onClick={() => download(p.name + ".json", p)}>
                仅下载当前分镜 JSON
              </B>
              {p.credit && <small>{p.credit}　导出后请同时保留署名文件。</small>}
            </>
          )}
          {dialog === "jobs" && (
            <>
              {!jobs.length && <p>本项目还没有任务。点击导出可在本机合成视频。</p>}
              {jobs.map((j) => {
                let r = j.result;
                return (
                  <div className="card stack" key={j.id}>
                    <div className="between">
                      <b>
                        {j.kind}　·　{j.status}
                      </b>
                      <small>{j.created}</small>
                    </div>
                    <p className={j.status === "失败" ? "err" : ""}>{j.descr}</p>
                    {r?.warnings?.length > 0 && (
                      <div className="warning">
                        {r.warnings.map((text, i) => (
                          <div key={i}>{text}</div>
                        ))}
                      </div>
                    )}
                    {r?.mp4 && (
                      <video
                        className="qcVideo"
                        controls
                        preload="metadata"
                        src={"/exports/" + r.mp4}
                      />
                    )}
                    {r && (
                      <div className="row wrap">
                        {[
                          ["mp4", "视频 MP4"],
                          ["srt", "字幕 SRT"],
                          ["credits", "署名 TXT"],
                          ["zip", "下载 ZIP"],
                        ].map(([k, l]) =>
                          r[k] ? (
                            <a
                              className="btn"
                              key={k}
                              download={
                                p.name + "-" + j.kind + "-v" + r.rev + "." + r[k].split(".").pop()
                              }
                              href={"/exports/" + r[k]}
                            >
                              <Download size={15} />
                              {l}
                            </a>
                          ) : null,
                        )}
                      </div>
                    )}
                    {r?.suggestion && <div className="note">{r.suggestion}</div>}
                    {r?.shots && (
                      <p>
                        {r.shots.length} 镜
                        {r.shots
                          .slice(0, 4)
                          .map((x) => x.title)
                          .join(" / ")}
                      </p>
                    )}
                    {r?.outputs &&
                      Object.entries(r.outputs).map(([id, v]) => (
                        <div key={id}>
                          <p>{p.shots.find((x) => x.id === id)?.title || id}</p>
                          {v.kind === "image" ? (
                            <img className="thumb" src={v.url} />
                          ) : v.kind === "audio" ? (
                            <audio controls src={v.url} />
                          ) : (
                            <video controls className="qcVideo" src={v.url} />
                          )}
                        </div>
                      ))}
                    {r?.originalSound && !p.shots.some((x) => r.outputs[x.id] && x.audio) && (
                      <label className="row check">
                        <input
                          type="checkbox"
                          checked={!omitSound[j.id]}
                          onChange={(e) => omit({ ...omitSound, [j.id]: !e.target.checked })}
                        />
                        沿用生成前的原声与音效（已在本机提取）
                      </label>
                    )}
                    {r?.provider === "wan" && (
                      <small>候选预览为模型原片。采用后保留本镜已选的独立音轨和镜长。</small>
                    )}
                    {(r?.outputs || r?.shots) && (
                      <B kind="primary" onClick={() => adopt(r, !omitSound[j.id])}>
                        采用任务结果
                      </B>
                    )}
                  </div>
                );
              })}
            </>
          )}
          {dialog === "candidates" && s && (
            <>
              <p>恢复素材、提示词、种子和参考图选择。所有分镜参数的完整备份在项目历史。</p>
              <div className="columns">
                {[s, ...s.candidates].map((x, i) => (
                  <div key={x.id} className="card stack">
                    <b>{i ? x.label : "当前版本"}</b>
                    {x.video ? (
                      <video className="qcVideo" controls poster={cover(x)} src={x.video} />
                    ) : (
                      x.image && <img className="thumb" src={x.image} />
                    )}
                    {x.audio && <audio controls preload="none" src={x.audio} />}
                    <p>{x.prompt}</p>
                    <small>{x.when}</small>
                    {i > 0 && (
                      <B
                        icon={Undo2}
                        onClick={() => {
                          let { id, label, when, ...data } = x;
                          edit(candidate(s, data, "恢复前的版本"), "恢复候选");
                          close();
                        }}
                      >
                        恢复此版
                      </B>
                    )}
                  </div>
                ))}
              </div>
            </>
          )}
          {error && <p className="err">{error}</p>}
        </div>
      </section>
    </div>
  );
}
