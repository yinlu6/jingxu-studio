import React, { useEffect, useState, useRef } from "react";
import VoiceTake from "./VoiceTake";
import {
  Images,
  ScanEye,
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
  Scissors,
  Copy,
  Trash2,
  SlidersHorizontal,
  GitBranch,
  FastForward,
} from "lucide-react";
import {
  useStudio,
  stg,
  sec,
  pad,
  tc,
  cover,
  B,
  Field,
  Tokens,
  Badge,
  UploadBtn,
  Empty,
  StateList,
  Issues,
} from "./shared";

function Player() {
  const { p, s, n, select, media, notify } = useStudio(),
    video = useRef(),
    [playing, set] = useState(false),
    [pos, seek] = useState(0),
    [muted, mute] = useState(false),
    [show, showFrame] = useState("video"),
    [auto, seq] = useState(false),
    again = useRef(false),
    slider = useRef();
  const clip = show === "video" && s.video;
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
      if (e.target.closest("input,textarea,select,button") || document.querySelector(".shade")) return;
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
      <div className="screen" onDoubleClick={() => video.current?.requestFullscreen?.()}>
        {clip ? (
          <video
            ref={video}
            key={s.id + s.video}
            poster={cover(s) || undefined}
            src={s.video}
            preload="none"
            playsInline
            muted={muted}
            onClick={play}
            onPlay={() => set(true)}
            onPause={() => set(false)}
            onTimeUpdate={(e) => {
              let t = Math.max(0, e.target.currentTime - s.trim);
              seek(t);
              if (t >= s.duration && !e.target.paused) finish();
            }}
            onEnded={finish}
          />
        ) : src ? (
          <img src={src} />
        ) : (
          <div className="empty">
            <Picture size={32} />
            <UploadBtn type={show === "video" ? "video" : "image"} on={(x) => media(x, show)}>
              上传{show === "video" ? "视频" : "图片"}
            </UploadBtn>
          </div>
        )}
        {src && (
          <span className="screenTag">
            {clip ? "原始素材" : show === "endImage" ? "尾帧" : show === "image" ? "首帧" : "静帧"}
            {clip && s.originalVideo === s.video ? "24 FPS" : ""}
          </span>
        )}
      </div>
      <div className="control">
        <div className="row">
          <B kind="plain" title="上一镜" icon={SkipBack} disabled={!n} onClick={() => select(n - 1)} />
          <B
            icon={playing ? Pause : Play}
            title={playing ? "暂停" : "播放原始素材"}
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
          ref={slider}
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
        <B
          icon={FastForward}
          kind={auto ? "lit" : "plain"}
          title="连续播放原始视频，不含混音"
          onClick={() => seq(!auto)}
        >
          连播
        </B>
        <B kind="plain" icon={muted ? VolumeX : Volume2} title="原声" onClick={() => mute(!muted)} />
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
  const { p, n, total, select, go, add, move } = useStudio(),
    bar = useRef();
  useEffect(() => {
    const box = bar.current,
      child = box?.children[n];
    if (child)
      box.scrollLeft = child.offsetLeft - box.offsetLeft - (box.clientWidth - child.offsetWidth) / 2;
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
          <B kind="plain" icon={Scissors} onClick={() => go("edit")}>
            剪辑
          </B>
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
            </div>
            <label>
              <i className={x.review === "通过" ? "grn" : x.review === "退回" ? "red" : ""} />
              {x.title}
            </label>
          </button>
        ))}
      </div>
    </div>
  );
}
export default function Board() {
  const { s, p, n, go, tab, Tab, edit, add, modal, media, run, change, audit, select } = useStudio();
  if (!s) return <Empty />;
  const f = (label, k, attr = {}) => (
    <Field {...attr} label={label} value={s[k]} on={(v) => edit({ [k]: v })} />
  );
  const related = p.shots.filter((x) => s.group && s.group === x.group);
  return (
    <div className="workbench">
      <section className="monitor">
        <Player />
        <Strip />
      </section>
      <section className="inspect">
        <div className="between inspectorTitle">
          <h3>
            <SlidersHorizontal size={16} />
            镜头详情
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
        <div className="tabs">
          {["分镜", "生成", "连续性"].map((x, i) => (
            <button key={i} className={tab === i ? "chosen" : ""} onClick={() => Tab(i)}>
              {x}
            </button>
          ))}
        </div>
        <div className="inscroll stack" key={s.id + tab}>
          {tab === 0 ? (
            <>
              {f("镜头名称", "title")}
              <div className="grid2">
                {f("时长（秒）", "duration", { number: true, step: 0.1, min: 0.04, max: 600 })}
                {f("景别 / 机位", "camera", { placeholder: "例如 特写" })}
              </div>
              {f("画面与动作", "description", {
                area: true,
                rows: 4,
                placeholder: "谁做了什么，动作最终完成了吗？",
              })}
              <div className="grid2">
                {f("场景", "scene")}
                <Tokens
                  label="出镜角色"
                  value={s.characters}
                  on={(characters) => edit({ characters })}
                />
              </div>
              <Tokens label="关键道具" value={s.props} on={(props) => edit({ props })} />
              {f("站位、视线与运动方向", "blocking", { placeholder: "如 A 在左侧，向右看" })}
                {p.meta.kind === "motion-comic" ? (
                  <>
                    {f("说话人", "speaker")}
                    {f("对白字幕 / 旁白", "dialogue", {
                      area: true,
                      rows: 3,
                      placeholder: "输入字幕，回车可分句。留空可去掉本镜对白字幕。",
                      hint: "单镜保留无对白字幕的画面。修改后重新合成，字幕会随之更新，原配音不变。",
                    })}
                  </>
                ) : (
                  <div className="grid2">
                    {f("说话人", "speaker")}
                    {f("台词 / 旁白", "dialogue")}
                  </div>
                )}
              <VoiceTake key={JSON.stringify([s.id, s.dialogue, s.audio])} />
              {s.sourceRange && (
                <p className="fine">
                  原片出处　{tc(s.sourceRange[0])} – {tc(s.sourceRange[1])}
                  <br />
                  {p.meta.annotationOrigin}
                </p>
              )}
              {s.sourceText && <p className="fine">拆分依据　{s.sourceText}</p>}
            </>
          ) : tab === 1 ? (
            <>
              <div className="grid2">
                {["image", "endImage"].map((k, i) => (
                  <div className="frame" key={k}>
                    {s[k] ? (
                      <img src={s[k]} onClick={() => window.open(s[k], "_blank")} />
                    ) : (
                      <div>暂无图片</div>
                    )}
                    <UploadBtn on={(x) => media(x, k)}>{i ? "上传尾帧" : "上传首帧"}</UploadBtn>
                  </div>
                ))}
              </div>
              <div className="row wrap">
                <UploadBtn type="video" on={(x) => media(x, "video")}>
                  {s.video ? "替换视频" : "导入视频"}
                </UploadBtn>
                <B icon={Images} onClick={() => go("assets")}>
                  参考图 · {s.refs.length}
                </B>
              </div>
              {s.video && <B onClick={() => edit({ video: "", poster: "" })}>仅使用静帧合成</B>}
              {f("视频策略", "strategy", { options: stg })}
              {s.strategy === "多镜联合" && (
                <>
                  {f("联合生成组", "group", { placeholder: "同组镜头填写相同编号" })}
                  <p>同组 {related.length} 镜，采用结果时整组替换</p>
                </>
              )}
              {f("画面提示词", "prompt", { area: true, rows: 4 })}
              <B kind="plain" icon={Copy} onClick={() => edit({ prompt: s.description })}>
                用画面与动作填入提示词
              </B>
              <div className="grid2">
                {f("随机种子", "seed")}
                <Field
                  label="累计实付（元）"
                  number
                  min={0}
                  step={0.1}
                  value={s.cost || ""}
                  placeholder="未填"
                  on={(cost) => edit({ cost }, "记录费用", false)}
                />
              </div>
              <div className="row wrap">
                <B icon={Picture} onClick={() => run("model", "image")}>
                  生成关键帧
                </B>
                <B
                  icon={Film}
                  onClick={() =>
                    run(
                      "model",
                      s.strategy === "多镜联合"
                        ? "joint"
                        : s.strategy === "动作驱动"
                          ? "motion"
                          : "video",
                    )
                  }
                >
                  生成视频
                </B>
              </div>
              <p>生成需自部署服务。结果先进入任务列表，选择采用后才会替换当前素材。</p>
            </>
          ) : (
            <>
              <h4>此前已确认的状态</h4>
              <StateList data={audit.shots[n]?.prior} />
              <p>每行填写一项，格式为「属性=值」，如 道具持有人=甲。</p>
              {f("入镜要求", "before", { area: true, rows: 2 })}
              {f("离镜目标", "after", { area: true, rows: 2 })}
              <Field
                label="画面观察"
                area
                rows={2}
                value={s.observed}
                on={(observed) => edit({ observed }, "画面观察", false)}
              />
              <Field
                label="核准的离镜状态"
                area
                rows={2}
                value={s.confirmed}
                on={(confirmed) =>
                  edit({ confirmed, review: "待审", train: false }, "待复核状态", false)
                }
              />
              <p>仅在审片通过后，核准状态才会传给后续镜头。改动镜头要求会清空当前镜头的核准项。</p>
              <Issues i={n} />
            </>
          )}
        </div>
        <div className="inspectBottom">
          <B icon={GitBranch} title="查看候选" onClick={() => modal("candidates")}>
            版本 {s.candidates.length}
          </B>
          <B kind="primary fill" icon={ScanEye} onClick={() => go("qc")}>
            进入审片
          </B>
        </div>
      </section>
    </div>
  );
}
