import React, { useState } from "react";
import { B, useStudio } from "./shared";
import { forSpeech } from "./pronunciation.mjs";

export function spokenLine(p, s) {
  if (s.reading?.source === s.dialogue && s.reading.text?.trim()) return s.reading.text.trim();
  return forSpeech(s.dialogue, p.meta?.pronunciation);
}

export function Reading({ locked, hosted = false }) {
  const { p, s, edit, change } = useStudio();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const rules = p.meta?.pronunciation || [];
  const spoken = spokenLine(p, s);
  const override = s.reading?.source === s.dialogue;
  if (!s.dialogue.trim()) return null;
  function replace(next) {
    change((q) => ({ ...q, meta: { ...q.meta, pronunciation: next } }), "更新项目读音");
  }
  return (
    <details className="fold rh-reading" inert={locked}>
      <summary>校对读音{spoken !== s.dialogue && " · 已调整"}</summary>
      <div className="stack">
        <small>
          {hosted ? "本机试读和拍摄单使用下方文字。" : "下次试音和生成配音使用下方文字。"}
          保留原字幕和现有录音。
        </small>
        <textarea
          aria-label="本句读法"
          rows={2}
          value={override ? s.reading.text : spoken}
          onChange={(e) =>
            edit({ reading: { source: s.dialogue, text: e.target.value } }, "修改本句读法", false)
          }
        />
        {override && (
          <button className="link" onClick={() => edit({ reading: null }, "使用项目读音", false)}>
            恢复自动读法
          </button>
        )}
        <small>全片读音表 · 可用同音字校正人名。单独修改过的句子优先。</small>
        {rules.map((r, i) => (
          <div key={i} className="between">
            <span>
              {r.from} → {r.to}
            </span>
            <button className="link" onClick={() => replace(rules.filter((_, j) => j !== i))}>
              移除
            </button>
          </div>
        ))}
        <div className="row">
          <input
            aria-label="原词"
            placeholder="原词"
            maxLength={32}
            value={from}
            onChange={(e) => setFrom(e.target.value)}
          />
          <input
            aria-label="读作"
            placeholder="读作"
            maxLength={64}
            value={to}
            onChange={(e) => setTo(e.target.value)}
          />
          <B
            onClick={() => {
              const word = from.trim();
              replace([...rules.filter((r) => r.from !== word), { from: word, to: to.trim() }]);
              setFrom("");
              setTo("");
            }}
            disabled={!from.trim() || !to.trim()}
          >
            加入
          </B>
        </div>
      </div>
    </details>
  );
}
