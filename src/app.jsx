import React, { useEffect, useState, useRef } from "react";
import {
  ChevronDown,
  ChevronRight,
  CheckCircle2,
  History,
  Download,
  FolderOpen,
  ListVideo,
  Play,
} from "lucide-react";
import { StudioContext, uid, nav, len, api, B } from "./shared";

import { createRoot } from "react-dom/client";
import Board from "./Board";
import Script from "./Script";
import Assets from "./Assets";
import QC from "./QC";
import Timeline from "./Timeline";
import Train from "./Train";
import Models from "./Models";
import Docs from "./Docs";
import Dialog from "./Dialog";
import EpisodePlayer from "./EpisodePlayer";

function App() {
  const [h, H] = useState(),
    [p, P] = useState(),
    [idx, iSet] = useState(0),
    [page, pg] = useState("board"),
    [dialog, modal] = useState(""),
    [toast, T] = useState(""),
    [status, S] = useState("已保存"),
    [jobs, J] = useState([]),
    [audit, A] = useState({ shots: [], world: {} }),
    [guide, G] = useState("guide"),
    [tab, Tab] = useState(0);
  const live = useRef(),
    saveTimer = useRef(),
    toastTimer = useRef(),
    pending = useRef(),
    saved = useRef(),
    message = useRef("");
  const notify = (m) => {
    clearTimeout(toastTimer.current);
    T(String(m));
    toastTimer.current = setTimeout(() => T(""), 4400);
  };
  function change(fn, label = "编辑项目") {
    const q = typeof fn === "function" ? fn(live.current) : { ...live.current, ...fn };
    live.current = q;
    P(q);
    S("待保存");
    message.current = label;
    clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => flush().catch(() => {}), 1050);
  }
  async function flush() {
    clearTimeout(saveTimer.current);
    if (pending.current) await pending.current;
    if (live.current === saved.current) return live.current;
    const q = live.current;
    S("保存中");
    const task = api("save", { project: q, label: message.current })
      .then(({ rev }) => {
        const same = q === live.current;
        live.current = { ...live.current, rev };
        P(live.current);
        saved.current = same ? live.current : { ...q, rev };
        S(same ? "已保存" : "待保存");
      })
      .catch((e) => {
        S("保存失败");
        notify(e.message);
        throw e;
      })
      .finally(() => (pending.current = null));
    pending.current = task;
    await task;
    if (live.current !== saved.current) return flush();
    return live.current;
  }
  async function open(id, ready) {
    if (live.current) await flush();
    const hh = await api("home");
    H(hh);
    const requested = new URLSearchParams(location.search).get("project");
    const pid = [id, requested, localStorage.getItem("jx.project")]
      .find((x) => hh.projects.some((y) => y.id === x)) || hh.projects[0].id;
    const q = ready || (await api("project/" + pid));
    saved.current = live.current = q;
    P(q);
    J([]);
    S("已保存");
    modal("");
    Tab(0);
    localStorage.setItem("jx.project", pid);
    if (id && id !== requested) window.history.replaceState(null, "", "?project=" + pid);
    const idx0 = localStorage.getItem("jx.shot." + pid);
    iSet(Math.min(Math.max(0, q.shots.length - 1), idx0 === null ? (q.meta.license ? 6 : 0) : +idx0));
    pg(q.shots.length ? "board" : "script");
  }
  useEffect(() => {
    open().catch((e) => notify(e.message));
    const leave = (e) => {
      if (live.current !== saved.current) {
        e.preventDefault();
        e.returnValue = true;
      }
    };
    window.addEventListener("beforeunload", leave);
    return () => window.removeEventListener("beforeunload", leave);
  }, []);
  useEffect(() => {
    if (!p) return;
    const timer = setTimeout(
      () =>
        api("audit", p)
          .then(A)
          .catch((e) => notify(e.message)),
      160,
    );
    return () => clearTimeout(timer);
  }, [p]);
  async function poll() {
    let key = live.current?.id;
    if (!key) return;
    let list = await api("jobs/" + key);
    if (key === live.current.id) J(list);
  }
  useEffect(() => {
    if (!p) return;
    poll();
    let t = setInterval(
      () => poll().catch(() => {}),
      jobs.some((j) => ["运行", "等待"].includes(j.status)) ? 1050 : 6000,
    );
    return () => clearInterval(t);
  }, [p?.id, jobs.map((x) => x.status).join()]);
  if (!p) return <main className="empty">{toast || "正在打开本地工作台…"}</main>;
  const n = Math.max(0, Math.min(idx, p.shots.length - 1)),
    s = p.shots[n],
    total = len(p.shots);
  function select(i) {
    i = Math.min(Math.max(i, 0), Math.max(0, live.current.shots.length - 1));
    iSet(i);
    localStorage.setItem("jx.shot." + p.id, i);
  }
  function go(k, sub) {
    modal("");
    pg(k);
    if (k === "docs") G(sub || "guide");
    if (k === "board") Tab(sub || 0);
  }
  function modify(id, patch, label = "编辑镜头", invalidate = true) {
    change(
      (q) => ({
        ...q,
        shots: q.shots.map((x) =>
          x.id === id
            ? {
                ...x,
                ...(invalidate ? { review: "待审", checks: {}, confirmed: "", train: false } : {}),
                ...patch,
              }
            : x,
        ),
      }),
      label,
    );
  }
  const edit = (patch, label, inv) => modify(s.id, patch, label || "修改 · " + s.title, inv);
  function add(copy = false) {
    let list = p.shots.slice(),
      pos = s ? n + 1 : 0;
    list.splice(
      pos,
      0,
      copy
        ? {
            ...s,
            id: uid(),
            title: s.title + " · 副本",
            train: false,
            review: "待审",
            confirmed: "",
            checks: {},
          }
        : { ...h.blank, id: uid() },
    );
    change({ shots: list }, copy ? "复制镜头" : "添加镜头");
    select(pos);
    go("board");
  }
  function move(i, j) {
    if (j < 0 || j >= p.shots.length || i === j) return;
    const list = p.shots.slice(),
      [item] = list.splice(i, 1);
    list.splice(j, 0, item);
    change(
      { shots: list.map((x, k) => (k >= Math.min(i, j) ? { ...x, review: "待审", train: false } : x)) },
      "调整镜序 · 后续待复审",
    );
    select(j);
  }
  function candidate(x, m, label) {
    const snapshot = {
      video: x.video,
      image: x.image,
      endImage: x.endImage,
      poster: x.poster,
      audio: x.audio,
      duration: x.duration,
      trim: x.trim,
      prompt: x.prompt,
      strategy: x.strategy,
      seed: x.seed,
      refs: x.refs,
      note: x.note,
    };
    return {
      ...x,
      ...m,
      checks: {},
      review: "待审",
      train: false,
      confirmed: "",
      observed: "",
      candidates: [
        { ...snapshot, id: uid(), label, when: new Date().toLocaleString() },
        ...x.candidates,
      ],
    };
  }
  function media(m, key, origin = s.id) {
    if (p.id !== live.current.id) return;
    const patch =
      key === "video"
        ? { video: m.url, poster: m.image || "", duration: m.seconds || s.duration, trim: 0 }
        : key === "image"
          ? { image: m.url, poster: "" }
          : { [key]: m.url };
    change(
      (q) => ({
        ...q,
        shots: q.shots.map((x) => (x.id === origin ? candidate(x, patch, "替换前的版本") : x)),
      }),
      "导入镜头素材",
    );
  }
  async function run(kind, slot) {
    if (slot && (!h.slots[slot].url || !h.slots[slot].model)) {
      notify("尚未配置该接口，未调用任何模型");
      go("models");
      return;
    }
    if (
      slot &&
      !confirm("将把当前任务所需的文本和相关媒体发送至你配置的 " + h.slots[slot].url + "，继续吗？")
    )
      return;
    try {
      let q = await flush();
      await api("jobs", {
        kind,
        pid: q.id,
        rev: q.rev,
        slot,
        shot: s?.id,
        expected: slot ? h.slots[slot] : undefined,
      });
      await poll();
      modal("jobs");
    } catch (e) {
      notify(e.message);
    }
  }
  const docs = () => go("docs", "api");
  const v = {
    h,
    H,
    p,
    s,
    n,
    total,
    select,
    page,
    go,
    dialog,
    modal,
    notify,
    change,
    flush,
    open,
    edit,
    modify,
    media,
    add,
    move,
    run,
    guide,
    G,
    docs,
    jobs,
    audit,
    tab,
    Tab,
    candidate,
    poll,
  };
  const Page = {
    board: Board,
    script: Script,
    assets: Assets,
    qc: QC,
    edit: Timeline,
    train: Train,
    models: Models,
    docs: Docs,
  }[page];
  const busy = jobs.filter((x) => ["等待", "运行"].includes(x.status)).length;
  const newest = jobs.find((x) => x.status === "完成" && x.result?.mp4);
  const onScreen = newest?.result.rev === p.rev && status === "已保存";
  function watch() {
    document.querySelectorAll(".page video, .page audio").forEach((el) => el.pause());
    modal("screening");
  }
  return (
    <StudioContext.Provider value={v}>
      <div className="shell" data-ratio={p.ratio}>
        <aside className="rail">
          <div className="brand">
            <img src="/static/mark.svg" />
            <div>
              <strong>镜序</strong>
              <span>STUDIO</span>
            </div>
          </div>
          <div className="railBody">
            {nav.map(([k, name, I], i) => (
              <React.Fragment key={k}>
                {[0, 5].includes(i) && (
                  <div className="sectionLabel">{i ? "系统与数据" : "制作空间"}</div>
                )}
                <button className={"nav " + (page === k ? "active" : "")} onClick={() => go(k)}>
                  <I size={18} />
                  {name}
                </button>
              </React.Fragment>
            ))}
          </div>
          <button className="offline" onClick={() => go("models")}>
            <i></i>
            <div>
              <b>本地服务运行中</b>
              <small>
                {Object.values(h.slots)
                  .slice(0, -1)
                  .filter((x) => x.url && x.model).length
                  ? "已填写模型配置"
                  : "尚未连接模型"}
              </small>
            </div>
            <ChevronRight size={14} />
          </button>
        </aside>
        <div className="right">
          <header>
            <button className="project" onClick={() => modal("projects")}>
              <FolderOpen size={18} />
              <strong>{p.name}</strong>
              <ChevronDown size={15} />
            </button>
            {p.meta.license && <span className="sampleTag">原片样例</span>}
            <div className="spacer" />
            {newest && (
              <B icon={Play} kind="screenBtn" onClick={watch}
                 title={onScreen ? "播放整集，按镜定位" : "最近合成版本 v" + newest.result.rev}>
                {onScreen ? "播放全片" : "查看 v" + newest.result.rev}
              </B>
            )}
            <button
              title="立即保存"
              className={"save " + (status === "保存失败" ? "err" : "")}
              onClick={() =>
                flush()
                  .then(() => notify("已保存到本机"))
                  .catch(() => {})
              }
            >
              <CheckCircle2 size={15} />
              {status} · v{p.rev}
            </button>
            <div className="vert" />
            <B icon={History} kind="plain" title="历史与回滚" onClick={() => modal("history")}>
              历史
            </B>
            <B kind="plain" icon={ListVideo} onClick={() => modal("jobs")}>
              任务{busy ? " (" + busy + ")" : ""}
            </B>
            <B kind="primary" icon={Download} onClick={() => modal("export")}>
              导出
            </B>
          </header>
          <main className={"page " + page} key={p.id + page}>
            <Page />
          </main>
        </div>
        {dialog === "screening" ? (
          <EpisodePlayer movie={newest} current={onScreen} />
        ) : dialog ? <Dialog key={dialog} /> : null}
        {toast && (
          <div className="toast" onClick={() => T("")}>
            {toast}
          </div>
        )}
      </div>
    </StudioContext.Provider>
  );
}

createRoot(document.getElementById("root")).render(<App />);
