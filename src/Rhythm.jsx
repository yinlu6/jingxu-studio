import React, { useState, useRef } from "react";
import { Timer, Download, X } from "lucide-react";
import { useStudio, B, download, pad } from "./shared";
import { beats, direct, planOf, shotList, suggest } from "./pacing.mjs";

const seconds = (t) => Number(t.toFixed(2));
const labels = ["起势", "表演", "收势"];

function Meter({ plan }) {
  return (
    <div className="rh-meter" aria-hidden="true">
      {[plan.lead, plan.body, plan.tail].map((v, i) => (
        <span key={i} style={{ flex: +v || 0 }} />
      ))}
    </div>
  );
}

function Editor({ done }) {
  const { s, n, edit, notify } = useStudio();
  const [draft, set] = useState(() =>
    s.audio &&
    (s.preTimed || (s.strategy === "本地动画" && !s.voiceLead && !s.voiceTail && !s.voiceSeconds))
      ? { ...planOf(s), lead: 0, body: s.duration, tail: 0 }
      : planOf(s),
  );
  const [audio, measured] = useState(0);
  const values = ["lead", "body", "tail"].map((k) => Number(draft[k]));
  const [lead, body, tail] = values;
  const total = Math.ceil((lead + body + tail) * 24 - 1e-7) / 24;
  const minBody = (s.audio && s.voiceSeconds) || audio || 0;
  function choose(kind) {
    const r = suggest(s, kind);
    set({
      ...r,
      join: draft.join,
      body: minBody && kind === "对白" ? minBody : Math.max(minBody, r.body),
    });
  }
  function apply() {
    if (body + 0.00001 < minBody) return notify("表演段短于配音，请先按录音时长匹配。");
    try {
      const patch = direct(s, { ...draft, lead, body, tail });
      edit(
        { ...patch, preTimed: false, ...(minBody ? { voiceSeconds: minBody } : {}) },
        "调整表演节奏",
      );
      done();
    } catch (e) {
      notify(e.message);
    }
  }
  return (
    <div className="stack rh-form">
      <div className="between">
        <b>第 {n + 1} 镜 · 调整节奏</b>
        <B kind="plain" title="取消" icon={X} onClick={done} />
      </div>
      <div className="rh-chips">
        {Object.keys(beats).map((k) => (
          <button key={k} aria-pressed={draft.kind === k} onClick={() => choose(k)}>
            {k}
          </button>
        ))}
      </div>
      <small>{beats[draft.kind].join(" → ")}</small>
      <Meter plan={draft} />
      <div className="rh-times">
        {["lead", "body", "tail"].map((k, i) => (
          <label key={k}>
            {s.dialogue ? ["开口前", "说话", "反应"][i] : labels[i]}（秒）
            <input
              type="number"
              min="0"
              max="600"
              step="0.05"
              value={draft[k] === "" ? "" : +Number(draft[k]).toFixed(5)}
              onChange={(e) => set({ ...draft, [k]: e.target.value })}
            />
          </label>
        ))}
      </div>
      {s.audio && (
        <>
          <audio
            preload="metadata"
            controls
            src={s.audio}
            onLoadedMetadata={(e) => {
              const v = e.currentTarget.duration;
              if (Number.isFinite(v)) measured(v);
            }}
          />
          {minBody > 0 && (
            <button className="link" onClick={() => set({ ...draft, body: minBody })}>
              按录音时长匹配 · {seconds(minBody)} 秒
            </button>
          )}
        </>
      )}
      {n > 0 && (
        <label className="row">
          <input
            type="checkbox"
            checked={!!draft.join}
            onChange={(e) => set({ ...draft, join: e.target.checked })}
          />
          接着上一镜的动作拍
        </label>
      )}
      {n > 0 && draft.join && (
        <small>本地连拍会提取上一镜剪辑后的末帧。单镜制作请在「画面」中取帧。</small>
      )}
      {s.video && <small>已有视频不会自动变速。延长镜头需有足够的原片，或重新拍摄。</small>}
      {s.preTimed && <small>样片音轨已包含停顿。此处是额外留白，应用后按新时长排字幕。</small>}
      <div className="between wrap">
        <small>合计 {seconds(total)} 秒</small>
        <B kind="primary" onClick={apply}>
          应用到本镜
        </B>
      </div>
    </div>
  );
}

export function Rhythm({ children }) {
  const { s, voiceLocked } = useStudio();
  const [editing, set] = useState(false);
  const plan = planOf(s);
  if (editing) return <Editor done={() => set(false)} />;
  return (
    <>
      <button
        className="rh-current"
        disabled={voiceLocked}
        onClick={() => set(true)}
        aria-label="调整本镜节奏"
      >
        <Timer size={16} />
        <span>
          {plan.kind} · {seconds(s.duration)} 秒
        </span>
        <Meter plan={plan} />
        <strong>调节奏</strong>
      </button>
      {children}
    </>
  );
}

export function Schedule({ local = false }) {
  const { p, select, n } = useStudio();
  const ref = useRef();
  return (
    <>
      <B icon={Timer} onClick={() => ref.current.showModal()}>
        全片节奏
      </B>
      <dialog
        ref={ref}
        className="rh-dialog"
        aria-label="全片节奏表"
        onClick={(e) => {
          if (e.target === ref.current) ref.current.close();
        }}
      >
        <div>
          <div className="between">
            <h2>全片节奏</h2>
            <B title="关闭" kind="plain" icon={X} onClick={() => ref.current.close()} />
          </div>
          <p>选一镜修改时间。橙色是表演，两侧留给起势和反应。</p>
          <div className="rh-grid">
            {p.shots.map((s, i) => {
              const plan = planOf(s);
              const short =
                s.video && s.videoSeconds && s.trim + s.duration > s.videoSeconds + 0.02;
              return (
                <button
                  key={s.id}
                  aria-current={n === i}
                  onClick={() => {
                    ref.current.close();
                    select(i);
                  }}
                >
                  <small>{pad(i + 1)}</small>
                  <div>
                    <b>{s.dialogue || s.description || s.title}</b>
                    <Meter plan={plan} />
                  </div>
                  <small>
                    {plan.kind} · {seconds(s.duration)} 秒
                  </small>
                  <small>
                    {short
                      ? "视频短"
                      : s.video
                        ? "有视频"
                        : s.image
                          ? "静帧"
                          : plan.join
                            ? "接上镜"
                            : "缺画面"}
                  </small>
                </button>
              );
            })}
          </div>
          <div className="between wrap">
            <small>
              共 {p.shots.length} 镜 · {seconds(p.shots.reduce((a, s) => a + s.duration, 0))} 秒
            </small>
            <B icon={Download} onClick={() => download(p.name + "-拍摄单.json", shotList(p))}>
              导出拍摄单
            </B>
          </div>
          {local && (
            <details>
              <summary>用本地 Wan 连拍</summary>
              <p>
                配置本机 ComfyUI 后，保存项目。在镜序目录用项目的 Python 运行下方命令预检。加 --run
                开始连拍，完成后刷新。
              </p>
              <code>python sequence.py {p.id}</code>
            </details>
          )}
        </div>
      </dialog>
    </>
  );
}
