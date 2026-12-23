import { Reading, spokenLine } from "./Reading";
import React, { useEffect, useRef, useState } from "react";
import { Mic } from "lucide-react";
import { useStudio, B, Field, UploadBtn, api, len } from "./shared";

const voices = [
  ["xunanchuan_v3.1", "许南川 · 男声"],
  ["longanlingxin_v3.1", "龙安灵心 · 女声"],
  ["longanhuan_v3.1", "龙安欢 · 女声"],
  ["longanfengyue_v3.1", "龙安风悦 · 女声"],
];
const flashVoices = [
  ...voices,
  ["anmingyuan_v3.1", "安明远 · 男声"],
  ["longcheng_v3.1", "龙橙 · 男声"],
  ["longshao_v3.1", "龙邵 · 男声"],
  ["baianran_v3.1", "白安然 · 女声"],
];
const directions = {
  自然对白: "用标准普通话，面对面说给身边的人听。词组自然连读，轻声放松，句尾收住。",
  压低声音: "用普通话，怕被人听见，贴近对方轻声说，句子之间微微停顿。",
  急切追问: "用普通话，急着确认真相，前半句稍快，问到关键处短暂停顿。",
  克制愤怒: "用普通话，压着火气，放慢语速，最后几个字咬重，别喊出来。",
  含泪: "用普通话，强忍眼泪，声音轻微颤抖，句尾气息渐弱。",
  旁白: "用标准普通话，像向朋友讲亲身经历，词组连读，转折处稍作停顿，轻重自然。",
};

// Match the renderer's cumulative timeline and Python's ties-to-even rounding.
function frame(t) {
  const f = t * 24;
  return f % 2 === 0.5 ? Math.floor(f) : Math.round(f);
}

function Timing({ src, preview }) {
  const { s, p, n, edit } = useStudio();
  const [seconds, setSeconds] = useState(0);
  const start = len(p.shots.slice(0, n));
  const duration = Math.max(1, frame(start + Number(s.duration)) - frame(start)) / 24;
  const needed = seconds + (s.voiceLead || 0) + (s.voiceTail || 0);
  const over = needed > duration + 0.00001;
  const target = Math.ceil(needed * 24) / 24;
  return (
    <>
      <audio
        controls
        aria-label={preview ? "试听新配音" : "当前替换音轨"}
        src={src}
        style={{ width: "100%" }}
        onLoadedMetadata={(e) => {
          const t = e.currentTarget.duration;
          if (Number.isFinite(t)) setSeconds(t);
        }}
      />
      {seconds > 0 && (
        <small style={{ color: over ? "var(--red)" : undefined }}>
          音轨 {seconds.toFixed(2)} 秒 · 画面 {duration.toFixed(2)} 秒
          {over && " · 需延长画面或重配，避免截断。"}
        </small>
      )}
      {over && target <= 600 && (
        <div className="row wrap">
          <B onClick={() => edit({ duration: target }, "按配音延长镜头")}>
            延长镜头至 {target.toFixed(2)} 秒
          </B>
          {s.video && <small>请确认原视频足够长。</small>}
        </div>
      )}
    </>
  );
}

export default function VoiceTake({ compact = false }) {
  const { p, s, h } = useStudio();
  const key = JSON.stringify([p.id, s.id, s.speaker, h.slots.speech]);
  return <TakeEditor key={key} compact={compact} />;
}

function TakeEditor({ compact }) {
  const { h, p, s, media, notify, go, run, change, edit, enableCloud, optimize, lockVoice } =
    useStudio();
  const cfg = h.slots.speech;
  const cloud = cfg.provider === "qwen";
  const custom = !cloud && cfg.url && cfg.model;
  const [local, setLocal] = useState(false);
  const [windowsVoice, setWindowsVoice] = useState(
    /女|姑娘|妈妈/.test(s.speaker) ? "female" : "male",
  );
  const [rate, setRate] = useState(1);
  const [pending, setPending] = useState("");
  const [take, setTake] = useState(null);
  const request = useRef(null);
  // A response belongs to this exact line, even if it changes mid-request.
  useEffect(() => {
    setTake(null);
    setPending("");
    return () => request.current?.abort();
  }, [s.dialogue, s.audio]);
  useEffect(
    () => () => {
      if (take) URL.revokeObjectURL(take.url);
    },
    [take],
  );

  const actor = s.speaker.trim().replace(/[·・](?:心声|独白)$/u, "");
  const choices = cfg.model === "qwen-audio-3.1-tts-flash" ? flashVoices : voices;
  const cast = p.meta?.voiceCast || {};
  const saved = actor ? (Object.hasOwn(cast, actor) ? cast[actor] : null) : s.voiceId;
  const narrator = /旁白|解说|心声|独白/.test(s.speaker);
  const available = choices.find(([id]) => !Object.values(cast).includes(id));
  const voice = choices.some(([id]) => id === saved)
    ? saved
    : narrator && actor === s.speaker.trim()
      ? "longanfengyue_v3.1"
      : /女|姑娘|妈妈/.test(actor)
        ? "longanlingxin_v3.1"
        : available?.[0] || choices[0][0];
  const instructions = s.voiceDirection ?? (narrator ? directions.旁白 : directions.自然对白);
  const spoken = spokenLine(p, s);
  const tooLong = Array.from(spoken).length > 200 || (!spoken && !!s.dialogue);

  function cancel() {
    request.current?.abort();
    request.current = null;
    setPending("");
    setTake(null);
  }

  function remember(id) {
    if (!actor) return edit({ voiceId: id }, "选择本镜音色", false);
    change(
      (q) => ({
        ...q,
        meta: { ...q.meta, voiceCast: { ...q.meta?.voiceCast, [actor]: id } },
      }),
      "设置角色音色",
    );
  }

  function direct(value) {
    cancel();
    edit({ voiceDirection: value }, "修改表演提示", false);
  }

  async function preview() {
    if (
      !local &&
      !confirm(
        "将本句台词、音色和表演提示发送至阿里云百炼（北京）生成试听，可能产生费用。\n" +
          cfg.url +
          "\n确认发送？",
      )
    )
      return;
    cancel();
    const controller = new AbortController();
    request.current = controller;
    setPending("preview");
    try {
      const body = local
        ? { text: spoken, voice: windowsVoice, rate }
        : { text: spoken, voice, instructions, expected: cfg, confirmed: true };
      const res = await fetch(local ? "/api/local-voice" : "/api/voice-preview", {
        method: "POST",
        signal: controller.signal,
        headers: { "Content-Type": "application/json", "X-Jingxu": "1" },
        body: JSON.stringify(body),
      });
      if (!res.ok) throw Error((await res.json()).detail || "配音失败");
      const blob = await res.blob();
      if (!controller.signal.aborted) setTake({ blob, url: URL.createObjectURL(blob) });
    } catch (err) {
      if (!controller.signal.aborted) notify(err.message);
    } finally {
      if (!controller.signal.aborted) setPending("");
    }
  }

  async function adopt() {
    setPending("adopt");
    const controller = request.current;
    try {
      const form = new FormData();
      form.append("file", take.blob, "voice.wav");
      const result = await api("upload", form);
      if (controller.signal.aborted) return;
      if (!local && saved !== voice) remember(voice);
      media(result, "audio", s.id);
      notify("已采用配音，重新合成后生效。");
    } catch (err) {
      if (!controller.signal.aborted) notify(err.message);
    } finally {
      if (!controller.signal.aborted) setPending("");
    }
  }

  const locked = !!pending || (compact && !!take);
  useEffect(() => {
    if (!compact || !locked) return;
    lockVoice(true);
    const warn = (e) => {
      e.preventDefault();
      e.returnValue = true;
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      lockVoice(false);
      window.removeEventListener("beforeunload", warn);
    };
  }, [compact, locked, lockVoice]);
  const canPreview = local || (cloud && h.keyPresent);
  const upload = !pending && !take && (
    <UploadBtn type="audio" on={(x) => media(x, "audio", s.id)}>
      {compact ? "导入音频" : "导入配音"}
    </UploadBtn>
  );
  const settings = (
    <>
      {compact && take && <small>先采用或放弃试听，再调整配音。</small>}
      <div className="row wrap">
        <select
          aria-label="配音方式"
          disabled={locked}
          value={local ? "local" : "model"}
          onChange={(e) => {
            cancel();
            setLocal(e.target.value === "local");
          }}
        >
          <option value="model">{custom ? "自部署配音" : "千问 · 角色配音"}</option>
          <option value="local">Windows · 本机试音</option>
        </select>
        {!compact && upload}
      </div>
      {local ? (
        <div className="grid2">
          <select
            value={windowsVoice}
            disabled={locked}
            aria-label="本机中文音色"
            onChange={(e) => {
              cancel();
              setWindowsVoice(e.target.value);
            }}
          >
            <option value="male">男声 · 康康</option>
            <option value="female">女声 · 瑶瑶</option>
            <option value="calm">女声 · 慧慧</option>
          </select>
          <select
            value={rate}
            aria-label="本机语速"
            disabled={locked}
            onChange={(e) => {
              cancel();
              setRate(Number(e.target.value));
            }}
          >
            {[0.85, 1, 1.15, 1.3].map((v) => (
              <option value={v} key={v}>
                语速 {v}×
              </option>
            ))}
          </select>
        </div>
      ) : cloud ? (
        <>
          <label className="field">
            <span>
              {actor
                ? actor + " 的音色 · 同名角色共用，已录音轨不变"
                : "本镜音色 · 填写说话人可跨镜复用"}
            </span>
            <select
              value={voice}
              disabled={locked}
              onChange={(e) => {
                cancel();
                remember(e.target.value);
              }}
            >
              {choices.map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          {saved && saved !== voice && <small>原音色不适用于当前模型，请重新选音色。</small>}
          <label className="field">
            <span>本句语气</span>
            <select
              disabled={locked}
              value={Object.keys(directions).find((k) => directions[k] === instructions) || ""}
              onChange={(e) => direct(directions[e.target.value] || "")}
            >
              {Object.keys(directions).map((name) => (
                <option key={name}>{name}</option>
              ))}
              <option value="">自定义</option>
            </select>
          </label>
          <Field
            label="表演提示"
            area
            rows={2}
            value={instructions}
            on={direct}
            disabled={locked}
            maxLength={100}
            placeholder="如前半句迟疑，停一下，最后几个字轻声追问"
          />
        </>
      ) : compact ? (
        <small>
          {custom ? "音色由自部署服务设置。" : "启用云配音后，可按角色选音色、逐句调语气。"}
        </small>
      ) : custom ? (
        <B icon={Mic} onClick={() => run("model", "speech")} disabled={!s.dialogue.trim()}>
          发送到自部署服务
        </B>
      ) : (
        <>
          <small>连接千问后，可为每个角色固定音色，逐句调语气、停顿和重音。</small>
          <B kind="lit" onClick={() => go("models")}>
            设置千问配音
          </B>
        </>
      )}
      {!compact && cloud && !local && !h.keyPresent && (
        <B kind="lit" onClick={() => go("models")}>
          未检测到密钥 · 查看启动方法
        </B>
      )}
      {compact && local && <small>本机试音需要 Windows 中文语音包。</small>}
    </>
  );
  const audioNote = (
    <small>
      配音按留白延后开口，替换整条原声和音效。全片配乐保留。
      {s.audio && s.video && "若视频无声，改用视频声音后本镜将静音。"}
    </small>
  );

  return (
    <div className="stack" style={{ gap: 10 }}>
      <Reading locked={locked} />
      {!compact && settings}
      {canPreview || take || pending ? (
        <>
          {!s.dialogue.trim() ? (
            !compact && <small>先输入一句台词，再生成试听。</small>
          ) : tooLong ? (
            <small>请检查朗读文本，需在 1 到 200 字之间。</small>
          ) : compact ? (
            take && <small>请先采用或放弃试听，再切换镜头。</small>
          ) : (
            <small>
              {local ? "需要 Windows 中文语音包。" : "百炼按用量计费。"}
              试听后点「采用此配音」才会替换。
            </small>
          )}
          {take && <Timing src={take.url} preview />}
          <div className="row wrap">
            {take ? (
              <B kind="primary" disabled={!!pending} onClick={adopt}>
                {pending === "adopt" ? "保存中…" : "采用此配音"}
              </B>
            ) : (
              <B
                icon={Mic}
                kind="primary"
                disabled={!!pending || !s.dialogue.trim() || tooLong}
                onClick={preview}
              >
                {pending === "preview" ? "合成中…" : compact ? "生成配音" : "生成试听"}
              </B>
            )}
            {(pending === "preview" || take) && (
              <B disabled={pending === "adopt"} onClick={cancel}>
                {take ? "放弃试听" : "停止等待"}
              </B>
            )}
            {compact && upload}
          </div>
        </>
      ) : (
        compact && (
          <div className="row wrap">
            {custom ? (
              <B
                kind="primary"
                icon={Mic}
                onClick={() => run("model", "speech")}
                disabled={!s.dialogue.trim()}
              >
                生成配音
              </B>
            ) : (
              <B kind="lit" icon={Mic} onClick={() => enableCloud()}>
                启用云配音
              </B>
            )}
            {upload}
          </div>
        )
      )}
      {s.audio && !take && (
        <>
          <div className="between">
            <b>当前音轨</b>
            <B disabled={!!pending} onClick={() => media({ url: "" }, "audio", s.id)}>
              {s.video ? "改用视频声音" : "移除音轨"}
            </B>
          </div>
          <Timing key={s.audio} src={s.audio} />
        </>
      )}
      {compact ? (
        <details className="fold">
          <summary>优化配音</summary>
          <div className="stack">
            {settings}
            {audioNote}
            <B disabled={locked} onClick={() => optimize("voice")}>
              配音优化指南
            </B>
          </div>
        </details>
      ) : (
        audioNote
      )}
    </div>
  );
}
