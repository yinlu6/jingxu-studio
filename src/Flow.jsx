import React, { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronDown,
  Download,
  FolderOpen,
  Play,
} from "lucide-react";
import { useStudio, api, B } from "./shared";
import Make from "./Make";
import { breakdown } from "./pacing.mjs";

import { jobKey, waiting, Optimize } from "./flowShared";

function Menu() {
  const { p, go, modal, enableCloud, page } = useStudio();
  const menu = useRef();
  useEffect(() => {
    const close = (e) => {
      if (e.key === "Escape" || (e.type === "pointerdown" && !menu.current.contains(e.target)))
        menu.current.open = false;
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", close);
    };
  }, []);
  return (
    <div className="row flowMenu">
      <B icon={FolderOpen} kind="plain" onClick={() => modal("projects")}>
        我的项目
      </B>
      <details ref={menu}>
        <summary className="btn plain">
          更多 <ChevronDown size={14} />
        </summary>
        <div onClick={() => (menu.current.open = false)}>
          {page !== "write" && <button onClick={() => go("write")}>新建作品</button>}
          <button onClick={enableCloud}>云端设置</button>
          <button onClick={() => go(p.shots.length ? "board" : "script")}>专业编辑器</button>
          {page !== "write" && (
            <>
              <button onClick={() => modal("jobs")}>历史任务</button>
              <button onClick={() => modal("history")}>恢复版本</button>
            </>
          )}
          <button onClick={() => modal("tips-guide")}>上手指南</button>
        </div>
      </details>
    </div>
  );
}

function Write({ revise }) {
  const { p, open, notify, flush, go } = useStudio();
  const storage = revise ? "jx.script." + p.id : "jx.script";
  const [busy, setBusy] = useState(false);
  const [draft, update] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(storage));
      if (typeof saved?.story === "string") return saved;
    } catch {}
    return revise
      ? { story: p.story, name: p.name + " · 新版", ratio: p.ratio }
      : { story: "", name: "", ratio: "9:16" };
  });
  const { name, story, ratio } = draft;
  const rows = React.useMemo(() => breakdown(story), [story]);
  const runtime = Math.round(rows.reduce((t, row) => t + row.duration, 0));
  function field(key) {
    return {
      value: draft[key],
      onChange: (e) => {
        const next = { ...draft, [key]: e.target.value };
        update(next);
        try {
          localStorage.setItem(storage, JSON.stringify(next));
        } catch {
          notify("草稿无法保存在浏览器中，请先备份剧本");
        }
      },
    };
  }
  async function create(sample) {
    try {
      if (!sample && rows.some((x) => x.tooLong))
        return notify("有一段对白超过十分钟，请按说话停顿拆成几行。");
      setBusy(true);
      await flush();
      const project = await api(
        "create",
        sample
          ? { sample: true }
          : {
              name: name.trim() || (rows[0].scene || rows[0].description).slice(0, 16),
              story: rows
                .map(
                  (row) =>
                    row.description +
                    (row.dialogue ? "｜" + (row.speaker || "待确认") + "：" + row.dialogue : ""),
                )
                .join("\n"),
              ratio,
              mode: "storyboard",
            },
      );
      if (!sample) {
        // Both the standalone and the hosted editors use the same beat sheet.
        project.story = story;
        project.shots = project.shots.map((s, i) => ({
          ...s,
          ...rows[i],
          title: rows[i].description.slice(0, 14),
          before: rows[i - 1]?.description || "",
          after: rows[i + 1]?.description || "",
        }));
        const { rev } = await api("save", { project, label: "按表演节奏排镜" });
        project.rev = rev;
      }
      await open(project.id, project);
      if (!sample) localStorage.removeItem(storage);
      window.scrollTo(0, 0);
    } catch (e) {
      notify(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="writeFlow">
      <div className="between wrap">
        <h1>{revise ? "修改原剧本" : "写下你的故事"}</h1>
        <Optimize section="script">优化剧本</Optimize>
      </div>
      <p>
        {revise
          ? "重新拆分会新建作品，原项目的镜头和素材仍会保留。"
          : "粘贴小说或分镜稿。引号内会提取为对白，也可以写「画面｜角色：台词」。"}
      </p>
      <section className="scriptPaper">
        <div className="between">
          <input
            aria-label="作品名"
            placeholder="作品名（可选）"
            maxLength={80}
            {...field("name")}
          />
          <select aria-label="画幅" {...field("ratio")}>
            <option value="9:16">竖屏 9:16</option>
            <option value="16:9">横屏 16:9</option>
            <option value="1:1">方形 1:1</option>
          </select>
        </div>
        <textarea
          aria-label="剧本"
          {...field("story")}
          placeholder={
            "雨夜，末班车缓缓停靠站台。\n小雨推开车门，回头望向站台。｜小雨：等等，你还没上车！"
          }
        />
        <div className="between wrap">
          <small>
            {rows.length
              ? rows.length + " 镜 · 预计 " + runtime + " 秒"
              : "自动安排动作、对白和停顿"}
          </small>
          <div className="row wrap">
            {revise && (
              <B kind="plain" onClick={() => go("make")}>
                返回原分镜
              </B>
            )}
            <B kind="primary" disabled={!rows.length || busy} onClick={() => create(false)}>
              {revise ? "另存为新分镜" : "生成分镜"}
              <ArrowRight size={16} />
            </B>
          </div>
        </div>
      </section>
      {!revise && (
        <button className="sampleFlow row" disabled={busy} onClick={() => create(true)}>
          <img alt="" src="/sample/07.jpg" />
          <div className="grow">
            <b>用样片体验</b>
            <small>已备好 8 个有声镜头，可直接合成，无需密钥。</small>
          </div>
          <Play size={18} />
        </button>
      )}
    </main>
  );
}

function Finish({ movie, render }) {
  const { p, go, status } = useStudio();
  const r = movie?.result;
  const current = r?.rev === p.rev && status === "已保存";
  return (
    <main className="finishFlow stack">
      <div className="between wrap">
        <B kind="plain" icon={ArrowLeft} onClick={() => go("make")}>
          继续修改
        </B>
        <Optimize section="export">优化成片</Optimize>
      </div>
      <h1>{p.name}</h1>
      {r?.mp4 ? (
        <>
          <video controls playsInline src={"/exports/" + r.mp4} />
          <div className="row wrap downloads">
            {Object.entries({ mp4: "下载 MP4", srt: "字幕 SRT", credits: "署名文件" }).map(
              ([key, label]) =>
                r[key] && (
                  <a
                    key={key}
                    className={"btn " + (key === "mp4" ? "primary" : "")}
                    download={p.name + "-v" + r.rev + "." + r[key].split(".").pop()}
                    href={"/exports/" + r[key]}
                  >
                    <Download size={16} />
                    {label}
                  </a>
                ),
            )}
          </div>
          {!current && (
            <div className="warning">
              当前是较早的版本。
              <button className="link" onClick={render}>
                合成最新版本
              </button>
            </div>
          )}
          {r.warnings?.map((x, i) => (
            <p key={i}>{x}</p>
          ))}
          {p.credit && <small>发布样片请保留署名。{p.credit}</small>}
        </>
      ) : (
        <section className="renderState stack" role="status">
          {waiting(movie) ? (
            <>
              <div className="pulseLine" />
              <h2>正在本机合成</h2>
              <p>{movie.descr}</p>
            </>
          ) : (
            <>
              <p className={movie ? "err" : ""}>{movie?.descr || "还没有可播放的成片。"}</p>
              <B kind="primary" onClick={render}>
                {movie ? "重新合成" : "合成预览"}
              </B>
            </>
          )}
        </section>
      )}
    </main>
  );
}

export default function Flow() {
  const { p, page, go, jobs, jobsReady, run, status, select, notify, voiceLocked } = useStudio();
  const [sending, setSending] = useState(false);
  const current = page === "finish" ? 2 : page === "make" ? 1 : 0;
  const id = localStorage.getItem(jobKey(p));
  const movie =
    !jobsReady && id
      ? { status: "等待", descr: "正在读取进度…" }
      : jobs.find((x) => x.id === id) || jobs.find((x) => x.result?.mp4);
  async function render() {
    if (sending) return;
    if (waiting(movie) || (movie?.result?.mp4 && movie.result.rev === p.rev && status === "已保存"))
      return go("finish");
    const pending = p.shots.findIndex((x) => {
      const shotJobId = localStorage.getItem(jobKey(p, x));
      const job = shotJobId && jobs.find((j) => j.id === shotJobId);
      return waiting(job) || job?.result?.outputs?.[x.id];
    });
    if (
      pending >= 0 &&
      !confirm("第 " + (pending + 1) + " 镜有任务正在生成或尚未采用。只使用已采用的素材合成？")
    ) {
      select(pending);
      go("make");
      return;
    }
    const short = p.shots.findIndex(
      (x) => x.video && x.videoSeconds && +x.trim + +x.duration > x.videoSeconds + 0.02,
    );
    if (short >= 0) {
      select(short);
      go("make");
      return notify("第 " + (short + 1) + " 镜视频太短，请缩短节奏或补拍视频。");
    }
    const missing = p.shots.findIndex((x) => !x.video && !x.image);
    if (missing >= 0) {
      select(missing);
      go("make");
      return notify("第 " + (missing + 1) + " 镜还缺画面，请生成首帧或导入素材。");
    }
    const stills = p.shots.filter((x) => !x.video).length;
    const silent = p.shots.filter(
      (x) => x.dialogue.trim() && !x.audio && (!x.video || x.videoModel?.startsWith("wan")),
    ).length;
    const notes = [
      stills && stills + " 镜只有图片，合成时不会动。",
      silent && silent + " 镜有台词但没有配音。",
    ].filter(Boolean);
    if (notes.length && !confirm(notes.join("\n") + "\n继续合成预览？")) return;
    setSending(true);
    try {
      await run("draft");
    } finally {
      setSending(false);
    }
  }
  return (
    <>
      <div className="flowBar" inert={voiceLocked}>
        <div className="row flowLogo">
          <img alt="" src="/static/mark.svg" />
          镜序
        </div>
        <nav aria-label="制作步骤">
          {["写剧本", "做分镜", "看成片"].map((name, i) => (
            <button
              key={name}
              disabled={current === i || (page === "write" && i !== 0) || sending}
              aria-current={current === i ? "step" : undefined}
              onClick={() => (i === 0 ? go("rewrite") : i === 1 ? go("make") : render())}
            >
              <span>{current > i ? <Check size={14} /> : i + 1}</span>
              {name}
            </button>
          ))}
        </nav>
        <Menu />
      </div>
      {current === 0 ? (
        <Write key={page} revise={page === "rewrite"} />
      ) : current === 1 ? (
        <Make render={render} sending={sending} movie={movie} />
      ) : (
        <Finish movie={movie} render={render} />
      )}
    </>
  );
}
