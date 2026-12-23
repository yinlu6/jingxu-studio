import React, { useEffect, useRef, useState } from "react";
import { Mic } from "lucide-react";
import { useStudio, B, api } from "./shared";

// A preview is a memory-only object URL. Only explicit adoption uploads it to
// the local media store and records a candidate snapshot of the previous shot.
export default function VoiceTake() {
  const { s, media, notify } = useStudio();
  const [voice, setVoice] = useState(/女|女孩|姑娘/.test(s.speaker) ? "female" : "male");
  const [rate, setRate] = useState(1);
  const [pending, setPending] = useState("");
  const [take, setTake] = useState(null);
  const [seconds, setSeconds] = useState(0);
  const request = useRef(null);
  useEffect(() => () => request.current?.abort(), []);
  useEffect(
    () => () => {
      if (take) URL.revokeObjectURL(take.url);
    },
    [take],
  );

  function cancel() {
    request.current?.abort();
    request.current = null;
    setPending("");
    setTake(null);
    setSeconds(0);
  }

  async function preview() {
    cancel();
    const controller = new AbortController();
    request.current = controller;
    setPending("preview");
    try {
      const res = await fetch("/api/local-voice", {
        method: "POST",
        signal: controller.signal,
        headers: { "Content-Type": "application/json", "X-Jingxu": "1" },
        body: JSON.stringify({ text: s.dialogue, voice, rate }),
      });
      if (!res.ok) throw Error((await res.json()).detail || "本机重配失败");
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
      media(result, "audio", s.id);
      notify("已替换本镜音轨，重新合成后生效。");
    } catch (err) {
      if (!controller.signal.aborted) notify(err.message);
    } finally {
      if (!controller.signal.aborted) setPending("");
    }
  }

  const tooLong = (s.dialogue || "").length > 200;
  return (
    <div className="stack" style={{ gap: 8 }}>
      <div className="row wrap">
        <select
          value={voice}
          disabled={!!pending}
          aria-label="本机中文音色"
          onChange={(e) => {
            cancel();
            setVoice(e.target.value);
          }}
        >
          <option value="male">男声 · 康康</option>
          <option value="female">女声 · 瑶瑶</option>
          <option value="calm">女声 · 慧慧</option>
        </select>
        <select
          value={rate}
          aria-label="本机语速"
          disabled={!!pending}
          onChange={(e) => {
            cancel();
            setRate(Number(e.target.value));
          }}
        >
          {[0.85, 1, 1.15, 1.3].map((v) => (
            <option value={v} key={v}>
              {v}×
            </option>
          ))}
        </select>
        <B
          icon={Mic}
          kind="lit"
          disabled={!!pending || !s.dialogue?.trim() || tooLong}
          onClick={preview}
        >
          {pending === "preview" ? "合成中…" : "重配此镜"}
        </B>
      </div>
      <small>
        {tooLong ? "台词超过 200 字符，请先拆分。" : "Windows 本机合成 · 先试听，采用后才会替换。"}
        合成成片时替换整镜音轨，原视频音效也会移除，单独添加的全片配乐保留。
      </small>
      {take && (
        <>
          <audio
            aria-label="试听新配音"
            controls
            style={{ width: "100%" }}
            src={take.url}
            onLoadedMetadata={(e) => setSeconds(e.currentTarget.duration)}
          />
          <small style={{ color: seconds > s.duration ? "var(--red)" : undefined }}>
            配音 {seconds.toFixed(2)} 秒 · 本镜 {Number(s.duration).toFixed(2)} 秒。
            {seconds > s.duration
              ? "尾部会被截断，可调快语速后重配。"
              : "从镜头起点播放，剩余补静音。"}
          </small>
        </>
      )}
      {(pending || take || s.audio) && (
        <div className="row wrap">
          {take && (
            <B kind="primary" disabled={!!pending} onClick={adopt}>
              采用此配音
            </B>
          )}
          {(pending === "preview" || take) && (
            <B disabled={pending === "adopt"} onClick={cancel}>
              取消
            </B>
          )}
          {s.audio && !take && !pending && (
            <B onClick={() => media({ url: "" }, "audio", s.id)}>恢复原声</B>
          )}
        </div>
      )}
      {s.audio && !take && (
        <audio controls aria-label="当前替换音轨" style={{ width: "100%" }} src={s.audio} />
      )}
    </div>
  );
}
