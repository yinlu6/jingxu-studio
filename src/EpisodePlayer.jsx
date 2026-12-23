import React, { useEffect, useRef, useState } from "react";
import { ArrowUpRight, Download, X } from "lucide-react";
import { B, cover, pad, useStudio } from "./shared";

const clock = (seconds) => pad(Math.floor(seconds / 60)) + ":" + pad(Math.floor(seconds % 60));

export default function EpisodePlayer({ movie, current }) {
  const { p, modal, select, go } = useStudio();
  // Keep this screening tied to the selected render even if another finishes in the background.
  const [cut] = useState(movie.result);
  const [active, setActive] = useState(0);
  const [fault, setFault] = useState(false);
  const player = useRef(null);
  const rows = useRef(null);
  const close = useRef(null);
  const valid = current && cut.rev === p.rev;
  let duration = 0;
  const starts = p.shots.map((shot) => {
    const start = Math.round(duration * 24) / 24;
    duration += Number(shot.duration);
    return start;
  });
  useEffect(() => {
    const previous = document.activeElement;
    close.current?.focus();
    const keys = (e) => {
      if (e.key === "Escape" && !document.fullscreenElement) modal("");
      if (e.key === " " && e.target === close.current && player.current) {
        e.preventDefault();
        if (player.current.paused) player.current.play().catch(() => {});
        else player.current.pause();
      }
    };
    window.addEventListener("keydown", keys);
    return () => {
      window.removeEventListener("keydown", keys);
      previous?.focus();
    };
  }, []);
  useEffect(() => {
    rows.current?.children[active]?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [active]);

  function jump(index) {
    player.current.currentTime = starts[index];
    setActive(index);
    player.current.play().catch(() => {});
  }
  return (
    <div className="shade jxShade" onMouseDown={(e) => e.target === e.currentTarget && modal("")}>
      <section role="dialog" aria-modal="true" aria-label="全片预览" className="jxScreen">
        <div className="jxMovie">
          <video
            ref={player}
            controls
            autoPlay
            playsInline
            src={"/exports/" + cut.mp4}
            onError={() => setFault(true)}
            onTimeUpdate={(e) => {
              if (valid) setActive(Math.max(0, starts.findLastIndex((t) => t <= e.currentTarget.currentTime)));
            }}
          />
          {fault && <p className="jxWarning">暂时无法播放，请下载 MP4 或在导出菜单中重新合成。</p>}
        </div>
        <div className="jxPanel">
          <div className="jxHeading">
            <div>
              <small>全片预览　/　v{cut.rev}　·　{clock(cut.seconds)}</small>
              <h2>{p.name}</h2>
            </div>
            <button ref={close} className="btn icon plain" title="关闭预览" onClick={() => modal("")}>
              <X size={20} />
            </button>
          </div>
          {valid ? (
            <div className="jxCues" ref={rows}>
              {p.shots.map((s, i) => (
                <button key={s.id} aria-current={i === active} onClick={() => jump(i)}>
                  {cover(s) ? <img src={cover(s)} alt="" /> : <b>{pad(i + 1)}</b>}
                  <span>
                    <small>{pad(i + 1)}　/　{clock(starts[i])}</small>
                    <strong>{s.title}</strong>
                    <em>{s.dialogue || s.description}</em>
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <div className="jxCues"><p>此预览基于先前保存的 v{cut.rev}。请保存改动，再通过「导出」合成新版本。</p></div>
          )}
          <div className="jxActions">
            {valid && p.shots[active] && (
              <B kind="lit" icon={ArrowUpRight} onClick={() => { select(active); go("board"); }}>
                编辑第 {pad(active + 1)} 镜
              </B>
            )}
            <a className="btn plain" download={p.name + "-v" + cut.rev + ".mp4"} href={"/exports/" + cut.mp4}>
              <Download size={15} /> MP4
            </a>
          </div>
        </div>
      </section>
    </div>
  );
}
