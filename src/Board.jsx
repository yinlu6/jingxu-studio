import React, { useEffect, useState, useRef } from "react";
import { PicturePanel, VoicePanel, MotionPanel, ContinuityPanel } from "./ShotPanels";
import {
  Plus,
  Image as Picture,
  Film,
  Volume2,
  VolumeX,
  Play,
  Pause,
  Maximize,
  SkipBack,
  SkipForward,
  Copy,
  Trash2,
  GitBranch,
  FastForward,
  ArrowRight,
  AudioLines,
  PanelsTopLeft,
  Layers,
} from "lucide-react";
import { useStudio, sec, pad, tc, cover, B, Badge, UploadBtn, Empty } from "./shared";

export function Player({ compact = false }) {
  const { p, s, n, select, media, notify, voiceLocked } = useStudio(),
    video = useRef(),
    [playing, set] = useState(false),
    [pos, seek] = useState(0),
    [muted, mute] = useState(false),
    [show, showFrame] = useState("video"),
    [auto, seq] = useState(false),
    again = useRef(false),
    audio = useRef();
  function syncVoice() {
    const a = audio.current,
      v = video.current;
    if (!a || !v) return;
    const time = v.currentTime - s.trim - (s.voiceLead || 0);
    if (time < 0 || time >= s.duration - (s.voiceTail || 0) - (s.voiceLead || 0)) return a.pause();
    if (v.paused || time >= s.duration || time >= a.duration) return a.pause();
    if (Math.abs(a.currentTime - time) > 0.14) a.currentTime = time;
    if (a.paused) a.play().catch(() => notify("配音无法播放，请检查音频格式"));
  }
  const clip = show === "video" && s.video;
  useEffect(() => {
    if (!playing || !clip || !s.audio) return;
    // timeupdate alone can miss a short line by a quarter second.
    const id = setInterval(syncVoice, 35);
    return () => clearInterval(id);
  }, [playing, clip, s]);
  function play() {
    const v = video.current;
    if (!v) return;
    if (v.paused) {
      if (v.currentTime < +s.trim || pos >= +s.duration - 0.02) v.currentTime = +s.trim;
      v.play().catch(() => notify("无法播放，请使用浏览器支持的 MP4 编码"));
    } else v.pause();
  }
  function finish() {
    video.current?.pause();
    if (auto && n < p.shots.length - 1 && p.shots[n + 1].video && !again.current) {
      again.current = true;
      select(n + 1);
    }
  }
  useEffect(() => {
    showFrame("video");
    seek(0);
    set(false);
    if (again.current) {
      again.current = false;
      const el = video.current;
      if (el) {
        el.currentTime = +s.trim;
        el.play().catch(() => {});
      }
    }
  }, [s.id, s.video]);
  useEffect(() => {
    let f = (e) => {
      if (
        voiceLocked ||
        e.target.closest("input,textarea,select,button") ||
        document.querySelector(".shade, dialog[open]")
      )
        return;
      if (e.code === "Space") {
        e.preventDefault();
        play();
      }
      if (e.key === "ArrowLeft") select(n - 1);
      if (e.key === "ArrowRight") select(n + 1);
    };
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  });
  const src = show === "endImage" ? s.endImage : show === "image" ? s.image : cover(s);
  return (
    <div className="player">
      {!compact && (
        <div className="playHead">
          <div className="row">
            <span className="num">{pad(n + 1)}</span>
            <h3>{s.title}</h3>
            <Badge v={s.review} />
          </div>
          <div className="switch">
            {[
              ["video", "视频"],
              ["image", "首帧"],
              ["endImage", "尾帧"],
            ].map(([k, v]) => (
              <button
                className={show === k ? "on" : ""}
                key={k}
                onClick={() => {
                  showFrame(k);
                  set(false);
                  seek(0);
                }}
              >
                {v}
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="screen" onDoubleClick={() => video.current?.requestFullscreen?.()}>
        {clip && s.audio && (
          <audio key={s.audio} ref={audio} src={s.audio} muted={muted} preload="metadata" />
        )}
        {clip ? (
          <video
            ref={video}
            key={s.id + s.video}
            poster={cover(s) || undefined}
            src={s.video}
            preload="none"
            playsInline
            muted={muted || !!s.audio}
            onClick={play}
            onPlay={() => set(true)}
            onPlaying={syncVoice}
            onWaiting={() => audio.current?.pause()}
            onPause={() => {
              set(false);
              audio.current?.pause();
            }}
            onTimeUpdate={(e) => {
              let t = Math.max(0, e.target.currentTime - s.trim);
              seek(t);
              syncVoice();
              if (t >= s.duration && !e.target.paused) finish();
            }}
            onEnded={finish}
          />
        ) : src ? (
          <img src={src} />
        ) : (
          <div className="empty">
            <Picture size={32} />
            <h3>{show === "endImage" ? "为镜头添加尾帧" : "从一张首帧图开始"}</h3>
            {show === "video" && (
              <UploadBtn type="image" kind="primary" on={(x) => media(x, "image")}>
                上传首帧
              </UploadBtn>
            )}
            <UploadBtn type={show === "video" ? "video" : "image"} on={(x) => media(x, show)}>
              上传{show === "video" ? "视频" : "图片"}
            </UploadBtn>
          </div>
        )}
        {src && (
          <span className="screenTag">
            {clip
              ? (s.videoModel || (s.strategy === "本地动画" ? "本地动画" : "视频")) +
                (s.audio ? " · 独立音轨" : "")
              : show === "endImage"
                ? "尾帧"
                : show === "image"
                  ? "首帧"
                  : "静帧 · 尚未生成视频"}
          </span>
        )}
      </div>
      <div className="control">
        <div className="row">
          <B
            kind="plain"
            title="上一镜"
            icon={SkipBack}
            disabled={!n}
            onClick={() => select(n - 1)}
          />
          <B
            icon={playing ? Pause : Play}
            title={playing ? "暂停" : "播放本镜"}
            kind="play"
            onClick={play}
            disabled={!clip}
          />
          <B
            kind="plain"
            title="下一镜"
            icon={SkipForward}
            disabled={n >= p.shots.length - 1}
            onClick={() => select(n + 1)}
          />
        </div>
        <span className="time">
          {tc(Math.min(pos, s.duration))} <i>/ {tc(+s.duration)}</i>
        </span>
        <input
          aria-label="单镜进度"
          type="range"
          min={0}
          step={0.01}
          max={s.duration || 1}
          value={Math.min(pos, +s.duration)}
          style={{ "--progress": Math.min(100, (100 * pos) / (s.duration || 1)) + "%" }}
          disabled={!clip}
          onChange={(e) => {
            let t = +e.target.value;
            seek(t);
            video.current.currentTime = t + +s.trim;
          }}
        />
        {!compact && (
          <B
            icon={FastForward}
            kind={auto ? "lit" : "plain"}
            title="连续播放相邻视频，含独立音轨。完整混音请导出预览"
            onClick={() => seq(!auto)}
          >
            连播
          </B>
        )}
        <B
          kind="plain"
          icon={muted ? VolumeX : Volume2}
          title={muted ? "开启声音" : "静音"}
          onClick={() => mute(!muted)}
        />
        <B
          icon={Maximize}
          kind="plain"
          title="全屏"
          disabled={!clip}
          onClick={() => video.current?.requestFullscreen?.()}
        />
      </div>
    </div>
  );
}
function Strip() {
  const { p, n, total, select, add, move } = useStudio(),
    bar = useRef();
  useEffect(() => {
    const box = bar.current,
      child = box?.children[n];
    if (child)
      box.scrollLeft =
        child.offsetLeft - box.offsetLeft - (box.clientWidth - child.offsetWidth) / 2;
  }, [n]);
  return (
    <div className="strip">
      <div className="between">
        <div className="row">
          <h3>分镜序列</h3>
          <span className="dim">
            {p.shots.length} 镜　/　{sec(total)} 秒
          </span>
        </div>
        <div className="row">
          <B kind="plain" icon={Plus} onClick={() => add()}>
            添加镜头
          </B>
        </div>
      </div>
      <div
        className="filmstrip"
        ref={bar}
        onWheel={(e) => {
          if (!e.deltaX) bar.current.scrollLeft += e.deltaY;
        }}
      >
        {p.shots.map((x, i) => (
          <button
            key={x.id}
            className={"shotcard " + (i === n ? "selected" : "")}
            onClick={() => select(i)}
            draggable
            onDragStart={(e) => e.dataTransfer.setData("jx-shot", String(i))}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              let v = e.dataTransfer.getData("jx-shot");
              if (v !== "") move(+v, i);
            }}
          >
            <div>
              {cover(x) ? <img draggable={false} src={cover(x)} /> : <Picture />}
              <span>{pad(i + 1)}</span>
              <small>{sec(x.duration)}s</small>
              {!x.video && <em>{x.image ? "静帧" : "缺画面"}</em>}
            </div>
            <label>
              <i className={x.review === "通过" ? "grn" : x.review === "退回" ? "red" : ""} />
              <strong>{x.title}</strong>
            </label>
          </button>
        ))}
      </div>
    </div>
  );
}
const stages = {
  board: [PicturePanel, PanelsTopLeft, "分镜画面", "voice", "角色配音"],
  voice: [VoicePanel, AudioLines, "角色配音", "motion", "动作视频"],
  motion: [MotionPanel, Film, "动作视频", "edit", "剪辑合成"],
  continuity: [ContinuityPanel, Layers, "连续性", "board", "返回分镜"],
};

export default function Board() {
  const { s, p, n, go, page, add, modal, change, select } = useStudio();
  if (!s) return <Empty />;
  const [Panel, Icon, title, next, label] = stages[page];
  return (
    <div className="workbench">
      <section className="monitor">
        <Player />
        <Strip />
      </section>
      <section className="inspect">
        <div className="between inspectorTitle">
          <h3>
            <Icon size={18} />
            {title}
          </h3>
          <div className="row">
            <B icon={Copy} kind="plain" title="复制此镜" onClick={() => add(true)} />
            <B
              icon={Trash2}
              kind="plain"
              title="移出序列"
              onClick={() => {
                if (confirm("将此镜移出序列？之前保存的版本可在历史里恢复。")) {
                  change(
                    {
                      shots: p.shots
                        .filter((x) => x.id !== s.id)
                        .map((x, i) => (i >= n ? { ...x, review: "待审", train: false } : x)),
                    },
                    "移除镜头",
                  );
                  select(Math.max(0, n - 1));
                }
              }}
            />
          </div>
        </div>
        <div className="inscroll stack" key={s.id + page}>
          <Panel />
        </div>
        <div className="inspectBottom">
          <B icon={GitBranch} title="查看候选" onClick={() => modal("candidates")}>
            版本 {s.candidates.length}
          </B>
          <B kind="lit fill" onClick={() => go(next)}>
            {label} <ArrowRight size={15} />
          </B>
        </div>
      </section>
    </div>
  );
}
