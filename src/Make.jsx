import React, { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  AudioLines,
  Film,
  Image as Picture,
  Plus,
  Sparkles,
  Check,
  Clapperboard,
  Trash2,
} from "lucide-react";
import { useStudio, B, Field, UploadBtn, pad, sec, cover } from "./shared";
import { Player } from "./Board";
import { MatchCut } from "./ShotPanels";
import { jobKey, waiting, Optimize } from "./flowShared";
import VoiceTake from "./VoiceTake";
import useAdopt from "./useAdopt";
import { Rhythm, Schedule } from "./Rhythm";
import { direct, planOf, suggest } from "./pacing.mjs";

const steps = [
  ["image", "画面", Picture],
  ["speech", "配音", AudioLines],
  ["video", "动作", Film],
];
const title = { image: "首帧", speech: "配音", video: "视频" };

function Shots() {
  const { p, n, select, add, jobs, voiceLocked } = useStudio();
  const rail = useRef();
  useEffect(() => {
    const el = rail.current.children[n];
    const box = rail.current;
    if (el) box.scrollLeft = el.offsetLeft - (box.clientWidth - el.offsetWidth) / 2;
  }, [n]);
  return (
    <div className="flowShots" ref={rail} inert={voiceLocked}>
      {p.shots.map((x, i) => {
        const shotJobId = localStorage.getItem(jobKey(p, x));
        const job = shotJobId && jobs.find((j) => j.id === shotJobId);
        const state = job
          ? waiting(job)
            ? "生成中"
            : job.result
              ? "待采用"
              : "待处理"
          : x.video
            ? "视频"
            : x.image
              ? "静帧"
              : "缺画面";
        return (
          <button
            key={x.id}
            aria-current={n === i ? "true" : undefined}
            title={x.description}
            onClick={() => select(i)}
          >
            <div>
              {cover(x) ? <img alt="" loading="lazy" src={cover(x)} /> : <Picture size={20} />}
            </div>
            <span>
              {pad(i + 1)} <small>{state}</small>
            </span>
          </button>
        );
      })}
      <button onClick={() => add()}>
        <div>
          <Plus size={19} />
        </div>
        <span>加一镜</span>
      </button>
    </div>
  );
}

function Result({ job, dismiss, choose }) {
  const { s } = useStudio();
  const adopt = useAdopt();
  const [keep, retain] = useState(true);
  const r = job.result;
  const output = r?.outputs?.[s.id];
  if (waiting(job))
    return (
      <div className="stack" role="status">
        <div className="pulseLine" />
        <b>{job.descr}</b>
        <p>可以继续制作其他镜头，完成后回来查看。</p>
      </div>
    );
  if (!output)
    return (
      <div className="stack">
        <p className="err">{job.descr}</p>
        <B onClick={dismiss}>返回本镜</B>
      </div>
    );
  return (
    <div className="stack">
      <h3>确认新{title[r.slot]}</h3>
      <small>采用后才会更新当前镜头。</small>
      {r.warnings?.map((w, i) => (
        <p key={i}>{w}</p>
      ))}
      {r.originalSound && !s.audio && (
        <label className="row">
          <input type="checkbox" checked={keep} onChange={(e) => retain(e.target.checked)} />
          保留旧视频原声
        </label>
      )}
      <div className="row wrap">
        <B
          kind="primary"
          icon={Check}
          onClick={async () => {
            if (await adopt(r, keep)) {
              dismiss();
              choose(r.slot);
            }
          }}
        >
          采用{title[r.slot]}
        </B>
        <B onClick={dismiss}>暂不采用</B>
      </div>
    </div>
  );
}

function Generate({ slot }) {
  const { s, h, run, enableCloud } = useStudio();
  const [submitting, set] = useState(false);
  const cfg = h.slots[slot];
  const video = slot === "video";
  const ready = cfg.url && cfg.model && (cfg.provider === "custom" || h.keyPresent);
  return (
    <B
      kind="primary"
      icon={Sparkles}
      disabled={
        submitting ||
        (!s.description.trim() && (slot === "image" || !s.prompt.trim())) ||
        (video && !s.image)
      }
      onClick={async () => {
        if (!ready) return enableCloud();
        set(true);
        try {
          await run("model", slot);
        } finally {
          set(false);
        }
      }}
    >
      {video ? (cfg.provider === "wan" ? "用 Wan 生成视频" : "生成视频") : "生成首帧"}
    </B>
  );
}

function EditShot({ step, choose }) {
  const { s, edit, media, h, n, select, p, voiceLocked } = useStudio();
  const video = step === "video";
  const [redo, setRedo] = useState(false);
  useEffect(() => {
    setRedo(false);
  }, [s.video]);
  const done = video && s.video && !redo;
  const next = p.shots[n + 1];
  const description = (
    <textarea
      rows={4}
      aria-label="画面与动作"
      placeholder="写清谁在什么地方，做了什么动作。"
      value={s.description}
      onChange={(e) =>
        edit({
          description: e.target.value,
          ...(s.motionPlan
            ? direct({ ...s, description: e.target.value }, planOf(s))
            : s.prompt === s.description
              ? { prompt: "" }
              : {}),
        })
      }
    />
  );
  const uploadVideo = (
    <UploadBtn
      type="video"
      on={(x) => {
        media(x, "video");
        choose("video");
      }}
    >
      {s.video ? "替换视频" : "导入视频"}
    </UploadBtn>
  );
  return (
    <>
      <div className="flowTabs" inert={voiceLocked}>
        {steps.map(([key, name, Icon]) => (
          <button key={key} aria-pressed={step === key} onClick={() => choose(key)}>
            <Icon size={16} />
            {name}
          </button>
        ))}
      </div>
      {done ? (
        <>
          <div className="between">
            <h3 className="clipReady">
              <Check size={17} /> 视频已就绪
            </h3>
            <Optimize section="motion">优化动作</Optimize>
          </div>
          <p>{s.description || "已导入本地视频。"}</p>
          <small>
            {sec(s.duration)} 秒 ·{" "}
            {s.audio
              ? "使用已采用的配音"
              : s.videoModel?.startsWith("wan")
                ? "未添加配音"
                : "使用视频原声"}
          </small>
          <div className="row wrap">
            <B onClick={() => setRedo(true)}>重做动作</B>
            {uploadVideo}
          </div>
        </>
      ) : step === "speech" ? (
        <>
          <Field
            disabled={voiceLocked}
            label="说话人"
            value={s.speaker}
            on={(speaker) => edit({ speaker })}
            placeholder="角色名或旁白"
          />
          <Field
            disabled={voiceLocked}
            label="台词"
            area
            rows={2}
            value={s.dialogue}
            on={(dialogue) => {
              const next = { ...s, dialogue };
              edit({
                dialogue,
                ...(!s.audio && !s.video
                  ? direct(next, { ...suggest(next), join: !!s.motionPlan?.join })
                  : {}),
              });
            }}
            placeholder="无对白可直接跳过"
          />
          <VoiceTake compact />
        </>
      ) : (
        <>
          <div className="between">
            <h3>{video ? "人物怎么动" : "画面与动作"}</h3>
            <Optimize section={video ? "motion" : "image"}>
              {video ? "优化动作" : "优化画面"}
            </Optimize>
          </div>
          {description}
          {video ? (
            <>
              {!s.image ? (
                <p>请先在「画面」里添加一张首帧，也可直接导入视频。</p>
              ) : (
                <>
                  <div className="row flowSource">
                    <img src={s.image} alt="起始画面" />
                    <span>首帧 · {sec(s.duration)} 秒</span>
                    <button className="link" onClick={() => choose("image")}>
                      更换
                    </button>
                  </div>
                  {s.audio && h.slots.video.provider === "wan" && (
                    <label className="row">
                      <input
                        type="checkbox"
                        checked={!!s.wanAudio}
                        onChange={(e) => edit({ wanAudio: e.target.checked })}
                      />
                      用本镜配音驱动口型
                    </label>
                  )}
                </>
              )}
              <div className="row wrap">
                <Generate slot="video" />
                {s.video ? <B onClick={() => setRedo(false)}>返回视频</B> : uploadVideo}
              </div>
            </>
          ) : (
            <>
              <div className="row wrap">
                <Generate slot="image" />
                <UploadBtn on={(x) => media(x, "image")}>
                  {s.image ? "更换图片" : "导入图片"}
                </UploadBtn>
              </div>
              <MatchCut />
              {s.video ? (
                <small>已有视频。修改首帧或描述后，需重新生成或替换视频才能改变成片。</small>
              ) : (
                <small>首帧是一张图。到「动作」生成视频后，人物才会动。</small>
              )}
              {!s.video && (
                <div className="row wrap directMedia">
                  {uploadVideo}
                  <small>已有视频可跳过生图</small>
                </div>
              )}
            </>
          )}
        </>
      )}
      <div className="flowNext" hidden={voiceLocked}>
        {!video ? (
          <B kind="plain" onClick={() => choose(step === "image" ? "speech" : "video")}>
            {step === "image" ? "下一步 · 配音" : s.audio ? "下一步 · 动作" : "跳过配音，做动作"}
            <ArrowRight size={15} />
          </B>
        ) : next ? (
          <B onClick={() => select(n + 1)}>
            下一镜
            <ArrowRight size={15} />
          </B>
        ) : !s.video && s.image ? (
          <small>只用图片合成会保留静帧。</small>
        ) : null}
      </div>
    </>
  );
}

function Shot() {
  const { p, n, s, jobs, modal, change, select, dismissJob, voiceLocked, jobsReady } = useStudio();
  const [step, choose] = useState(
    s.video ? "video" : s.image ? (s.dialogue && !s.audio ? "speech" : "video") : "image",
  );
  const id = localStorage.getItem(jobKey(p, s));
  const job =
    !jobsReady && id ? { status: "等待", descr: "正在读取进度…" } : jobs.find((j) => j.id === id);
  const output = job?.result?.outputs?.[s.id];
  function dismiss() {
    dismissJob(s);
  }
  function remove() {
    if (!confirm("删除第 " + (n + 1) + " 镜？可在「更多 → 恢复版本」找回已保存的版本。")) return;
    change({ shots: p.shots.filter((x) => x.id !== s.id) }, "删除镜头");
    select(n);
  }
  return (
    <section className="flowWorkbench">
      <div className="flowCanvas" inert={voiceLocked}>
        {output?.kind === "video" ? (
          <video controls playsInline src={output.url} />
        ) : output?.kind === "image" ? (
          <img alt="新首帧" src={output.url} />
        ) : output?.kind === "audio" ? (
          <audio controls src={output.url} />
        ) : s.video && !(step === "image" && s.image) ? (
          <Player compact />
        ) : s.image ? (
          <img alt="本镜首帧" src={s.image} />
        ) : (
          <div className="noFrame stack">
            <Clapperboard size={37} />
            <b>第 {n + 1} 镜</b>
            <p>生成首帧，或导入本地素材</p>
          </div>
        )}
      </div>
      <div className="flowTools stack">
        <div className="between flowShotHead" inert={voiceLocked}>
          <h3>
            第 {n + 1} 镜 <small> / {p.shots.length}</small>
          </h3>
          <div className="row">
            {!!s.candidates.length && (
              <button className="fine" onClick={() => modal("candidates")}>
                历史素材
              </button>
            )}
            {p.shots.length > 1 && !job && (
              <B kind="plain" icon={Trash2} title="删除本镜" onClick={remove} />
            )}
          </div>
        </div>
        {job ? (
          <Result job={job} dismiss={dismiss} choose={choose} />
        ) : (
          <Rhythm>
            <EditShot step={step} choose={choose} />
          </Rhythm>
        )}
      </div>
    </section>
  );
}

export default function Make({ render, sending, movie }) {
  const { p, s, total, status, flush, go, voiceLocked } = useStudio();
  if (!s)
    return (
      <main className="empty">
        <B onClick={() => go("write")}>写剧本</B>
      </main>
    );
  const missing = p.shots.filter((x) => !x.image && !x.video).length;
  const stills = p.shots.filter((x) => x.image && !x.video).length;
  const ready = movie?.result?.mp4 && movie.result.rev === p.rev && status === "已保存";
  return (
    <main className="makeFlow stack">
      <div className="between wrap flowTitle" inert={voiceLocked}>
        <div className="grow">
          <h2>{p.name}</h2>
          <small>
            {p.shots.length} 镜 · {sec(total)} 秒 ·{" "}
            {missing ? missing + " 镜缺画面" : stills ? stills + " 镜为静帧" : "全部有视频"} ·{" "}
            <button onClick={() => flush().catch(() => {})}>{status}</button>
          </small>
        </div>
        <Schedule local />
        <B kind={missing ? "" : "primary"} disabled={sending} onClick={render}>
          {waiting(movie) ? "查看合成进度" : ready ? "查看成片" : "合成预览"}
          <ArrowRight size={16} />
        </B>
      </div>
      <Shot key={s.id} />
      <Shots />
    </main>
  );
}
