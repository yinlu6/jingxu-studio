import React, { useState } from "react";
import { ArrowRight, Film, Images, ImagePlus, SlidersHorizontal, AudioLines } from "lucide-react";
import {
  useStudio,
  api,
  stg,
  tc,
  sec,
  wanSeconds,
  B,
  Field,
  Tokens,
  UploadBtn,
  StateList,
  Issues,
} from "./shared";
import VoiceTake from "./VoiceTake";

function ShotField({ label, name, ...attr }) {
  const { s, edit } = useStudio();
  return <Field {...attr} label={label} value={s[name]} on={(value) => edit({ [name]: value })} />;
}

function Duration() {
  return <ShotField name="duration" label="镜长（秒）" number step="0.01" min={0.04} max={600} />;
}

function FrameUpload({ last = false }) {
  const { s, media } = useStudio();
  const key = last ? "endImage" : "image";
  const label = last ? "尾帧" : "首帧";
  return (
    <div className="frameUpload">
      {s[key] ? (
        <a href={s[key]} target="_blank" rel="noreferrer">
          <img src={s[key]} alt={label} />
        </a>
      ) : (
        <div>
          <ImagePlus size={21} />
        </div>
      )}
      <div className="grow">
        <b>{label}</b>
        <small>{s[key] ? "点击查看原图" : last ? "可选" : "图生视频的起点"}</small>
      </div>
      <UploadBtn on={(m) => media(m, key)}>{s[key] ? "更换" : "上传" + label}</UploadBtn>
    </div>
  );
}

export function MatchCut() {
  const { p, n, s, media, notify, flush } = useStudio();
  const [busy, wait] = useState(false);
  if (!p.shots[n - 1]?.video) return null;
  async function take() {
    if (s.image && !confirm("用上一镜剪辑后的末帧替换本镜首帧？原图会保留在版本中，已有视频不变。"))
      return;
    wait(true);
    try {
      const q = await flush();
      if (q.id !== p.id || q.shots !== p.shots) return notify("分镜已变更，请重试");
      const frame = await api("previous-frame", { pid: q.id, rev: q.rev, shot: s.id });
      if ((await flush()) !== q) return notify("取帧时项目已修改，请重新取帧");
      media(frame, "image", s.id);
      notify("已采用上一镜末帧，现有视频未更改。");
    } catch (error) {
      notify(error.message);
    } finally {
      wait(false);
    }
  }
  return (
    <B kind="plain" onClick={take} disabled={busy}>
      {busy ? "取帧中…" : "用上一镜末帧接续动作"}
    </B>
  );
}

export function PicturePanel() {
  const { p, s, edit, go, media, run, h } = useStudio();
  return (
    <>
      <ShotField label="镜头名称" name="title" />
      <div className="grid2">
        <Duration />
        <ShotField label="景别 / 运镜" name="camera" placeholder="如 近景，缓慢推近" />
      </div>
      <ShotField
        label="画面与动作"
        name="description"
        area
        rows={3}
        placeholder="如 她停下脚步，回头望向门口，慢慢攥紧手中的信。"
      />
      <div className="grid2">
        <ShotField label="场景" name="scene" placeholder="如 夜晚的车站" />
        <Tokens label="出镜角色" value={s.characters} on={(characters) => edit({ characters })} />
      </div>
      <FrameUpload />
      <div className="row wrap">
        <UploadBtn type="video" on={(m) => media(m, "video")}>
          {s.video ? "替换视频" : "导入视频"}
        </UploadBtn>
        <B icon={Images} onClick={() => go("assets")}>
          角色素材{s.refs.length ? " · " + s.refs.length : ""}
        </B>
      </div>
      <details className="fold">
        <summary>道具、站位与连续性</summary>
        <div className="stack">
          <Tokens label="关键道具" value={s.props} on={(props) => edit({ props })} />
          <ShotField
            label="站位、视线与运动方向"
            name="blocking"
            placeholder="如 甲在左侧，向右看"
          />
          <B onClick={() => go("continuity")}>
            检查连续性 <ArrowRight size={15} />
          </B>
        </div>
      </details>
      <details className="fold">
        <summary>生成关键帧与来源</summary>
        <div className="stack">
          <ShotField label="画面提示词" name="prompt" area rows={3} />
          <B icon={ImagePlus} onClick={() => run("model", "image")}>
            {h.slots.image.url && h.slots.image.model ? "生成关键帧" : "设置生图服务"}
          </B>
          {s.sourceRange && (
            <small>
              原片 {tc(s.sourceRange[0])} – {tc(s.sourceRange[1])}　{p.meta.annotationOrigin}
            </small>
          )}
          {s.sourceText && <small>拆分依据　{s.sourceText}</small>}
          {s.credit && <small>{s.credit}</small>}
        </div>
      </details>
    </>
  );
}

export function VoicePanel() {
  const { p, n, select } = useStudio();
  const next = p.shots.findIndex((x, i) => i > n && x.dialogue.trim() && !x.audio);
  return (
    <>
      <div className="grid2">
        <ShotField label="说话人" name="speaker" placeholder="角色名或旁白" />
        <Duration />
      </div>
      <ShotField
        label="台词 / 字幕"
        name="dialogue"
        area
        rows={3}
        placeholder="一句台词尽量只表达一个情绪，停顿处加标点。"
      />
      <VoiceTake />
      {next >= 0 && (
        <B kind="plain" onClick={() => select(next)}>
          下一句未单独配音的台词 <ArrowRight size={15} />
        </B>
      )}
    </>
  );
}

export function MotionPanel() {
  const { h, p, s, go, run, edit, media, modal, jobs, candidate } = useStudio();
  const [waiting, wait] = useState(false);
  const slot = s.strategy === "多镜联合" ? "joint" : s.strategy === "动作驱动" ? "motion" : "video";
  const cfg = h.slots[slot];
  const wan = cfg.provider === "wan";
  const ready = !!(cfg.url && cfg.model);
  const compatible = ["图生视频", "本地动画"].includes(s.strategy);
  const open = jobs.some(
    (j) => j.result?.outputs?.[s.id]?.kind === "video" && j.result.outputs[s.id].url !== s.video,
  );
  const problem = !s.image
    ? "先上传一张首帧图"
    : !compatible
      ? "请选择图生视频"
      : !s.prompt.trim() && !s.description.trim()
        ? "请写明本镜人物动作"
        : !s.duration || s.duration > 15
          ? "请将单镜时长设在 15 秒以内"
          : s.wanAudio && !s.audio
            ? "请先采用配音，或关闭配音驱动"
            : "";
  async function submit() {
    wait(true);
    try {
      await run("model", slot);
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <FrameUpload />
      <MatchCut />
      <ShotField
        label="动作与表情"
        name="description"
        area
        rows={3}
        placeholder="如 她猛地转过头，视线停在门口，嘴角的笑容渐渐消失。"
      />
      {s.dialogue && s.description === s.sourceText && (
        <small>如果这里只写了台词，请补上可见的动作。旁白或内心独白不必驱动口型。</small>
      )}
      <div className="grid2">
        <Duration />
        <ShotField label="运镜" name="camera" placeholder="如 固定机位" />
      </div>
      <ShotField
        name="prompt"
        label="生成提示词"
        area
        rows={2}
        placeholder="补充人物细节或环境变化，避免一镜内连续切景。"
      />
      {wan && (
        <>
          <div className="between wrap">
            <b>Wan 2.6 Flash</b>
            <small>
              720P · 生成 {wanSeconds(s)} 秒 · 取前 {sec(s.duration)} 秒
            </small>
          </div>
          <small>
            只用首帧决定画幅，建议与项目 {p.ratio} 一致。动作、提示词、站位、运镜和画风会一起发送。
          </small>
          {!compatible && <B onClick={() => edit({ strategy: "图生视频" })}>切换为图生视频</B>}
          {s.audio || s.wanAudio ? (
            <label className="row check">
              <input
                type="checkbox"
                checked={!!s.wanAudio}
                onChange={(e) => edit({ wanAudio: e.target.checked }, "切换配音驱动", false)}
              />
              上传本镜配音驱动口型（有声计费）
            </label>
          ) : (
            <B kind="plain" icon={AudioLines} onClick={() => go("voice")}>
              有对白？先配音再驱动口型
            </B>
          )}
          {problem && <p className="warning">{problem}</p>}
          {!h.keyPresent && <p className="warning">未检测到密钥，请按模型设置中的步骤重启服务。</p>}
        </>
      )}
      {slot !== "video" && h.slots.video.provider === "wan" && (
        <B onClick={() => edit({ strategy: "图生视频" })}>改用 Wan 图生视频</B>
      )}
      {!ready && (
        <p>
          在模型设置选用 Wan 图生视频，也可以直接导入拍好或生成好的视频。单独上传图片只能预览静帧。
        </p>
      )}
      {ready && !(wan && !h.keyPresent) ? (
        <B icon={Film} kind="primary" disabled={waiting || !!(wan && problem)} onClick={submit}>
          {waiting ? "正在提交…" : wan ? "用 Wan 生成视频" : "生成视频 · " + cfg.model}
        </B>
      ) : (
        <B icon={SlidersHorizontal} kind="primary" onClick={() => go("models")}>
          {slot === "video" ? "设置视频模型" : "设置" + cfg.label + "服务"}
        </B>
      )}
      {ready && (
        <small>提交后可在「任务」预览候选。采用后保留旧版本，画面与配音请在合成后复核。</small>
      )}
      {open && <B onClick={() => modal("jobs")}>查看任务中的视频</B>}
      <div className="row wrap">
        <UploadBtn type="video" on={(m) => media(m, "video")}>
          导入视频
        </UploadBtn>
        <B kind="plain" onClick={() => go("models")}>
          模型设置
        </B>
      </div>
      <details className="fold">
        <summary>更多生成参数与本地素材</summary>
        <div className="stack">
          <ShotField label="视频策略" name="strategy" options={stg} />
          {s.strategy === "多镜联合" && (
            <>
              <ShotField name="group" label="联合生成组" placeholder="同组镜头填写相同编号" />
              <small>
                同组 {p.shots.filter((x) => s.group && s.group === x.group).length} 镜，整组采用。
              </small>
            </>
          )}
          <ShotField name="blocking" label="站位与运动方向" />
          <B onClick={() => edit({ prompt: s.description })}>用画面与动作替换提示词</B>
          <div className="grid2">
            <ShotField name="seed" label="随机种子" />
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
          <FrameUpload last />
          <small>尾帧与额外参考图仅用于支持这些条件的自部署服务。</small>
          <B icon={Images} onClick={() => go("assets")}>
            参考图 · {s.refs.length}
          </B>
          {s.video && s.image && (
            <B
              onClick={() =>
                edit(candidate(s, { video: "", poster: "", videoModel: "", trim: 0 }, "改用静帧前"))
              }
            >
              只保留静帧预览
            </B>
          )}
        </div>
      </details>
    </>
  );
}

export function ContinuityPanel() {
  const { n, s, edit, audit } = useStudio();
  return (
    <>
      <h4>此前已确认的状态</h4>
      <StateList data={audit.shots[n]?.prior} />
      <p>每行填写一项，如 道具持有人=甲。审片通过后才会传给后续镜头。</p>
      <ShotField name="before" label="入镜要求" area rows={2} />
      <ShotField name="after" label="离镜目标" area rows={2} />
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
        on={(confirmed) => edit({ confirmed, review: "待审", train: false }, "待复核状态", false)}
      />
      <Issues i={n} />
    </>
  );
}
