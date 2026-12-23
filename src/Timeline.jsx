import React from "react";
import { Download, ArrowUp, ArrowDown, AudioLines } from "lucide-react";
import {
  useStudio,
  sec,
  pad,
  tc,
  len,
  cover,
  B,
  Field,
  Badge,
  Head,
  UploadBtn,
  Empty,
} from "./shared";

export default function Timeline() {
  const { s, n, p, select, move, edit, total, change, media, go, modal, jobs } = useStudio();
  if (!s) return <Empty />;
  const done = jobs.find((x) => x.result?.mp4 && x.result.rev === p.rev);
  return (
    <div className="content">
      <Head
        title="剪辑合成"
        desc={
          p.shots.length + " 个镜头　·　" + sec(total) + " 秒　·　24 fps　·　按画幅等比缩放，留黑边"
        }
      >
        <B onClick={() => modal("export")} kind="primary" icon={Download}>
          合成与导出
        </B>
      </Head>
      <div className="assetLayout">
        <div className="stack">
          {done?.result.warnings?.length > 0 && (
            <div className="warning">{done.result.warnings.join("\n")}</div>
          )}
          {done && <video className="movie" controls src={"/exports/" + done.result.mp4} />}
          <section className="card stack">
            <div className="between">
              <h3>时间线</h3>
              <small>00:00.00 — {tc(total)}</small>
            </div>
            <div className="tracks">
              {p.shots.map((x, i) => (
                <button
                  key={x.id}
                  style={{ width: (100 * x.duration) / total + "%" }}
                  title={x.title}
                  className={n === i ? "highlight" : ""}
                  onClick={() => select(i)}
                >
                  {cover(x) && <img src={cover(x)} />}
                  <span>{pad(i + 1)}</span>
                </button>
              ))}
            </div>
            {p.shots.map((x, i) => (
              <div
                key={x.id}
                className={"cut " + (i === n ? "highlight" : "")}
                onClick={() => select(i)}
              >
                <span className="num">{pad(i + 1)}</span>
                {cover(x) && <img src={cover(x)} />}
                <div className="grow">
                  <b>{x.title}</b>
                  <small>
                    {tc(len(p.shots.slice(0, i)))}　·　{sec(x.duration)}s　·
                    {x.video ? "视频" : x.image ? "静帧" : "缺素材"}　{x.dialogue && "有字幕"}
                  </small>
                </div>
                <Badge v={x.review} />
                <B
                  icon={ArrowUp}
                  kind="plain"
                  title="上移"
                  disabled={!i}
                  onClick={(e) => {
                    e.stopPropagation();
                    move(i, i - 1);
                  }}
                />
                <B
                  icon={ArrowDown}
                  title="下移"
                  kind="plain"
                  disabled={i === p.shots.length - 1}
                  onClick={(e) => {
                    e.stopPropagation();
                    move(i, i + 1);
                  }}
                />
              </div>
            ))}
          </section>
        </div>
        <div className="stack">
          <section className="card stack">
            <h3>
              {pad(n + 1)}　{s.title}
            </h3>
            <div className="grid2">
              {[
                ["视频入点（秒）", "trim"],
                ["镜长（秒）", "duration"],
              ].map(([label, k]) => (
                <Field
                  label={label}
                  key={k}
                  value={s[k]}
                  on={(v) => edit({ [k]: v })}
                  number
                  step=".01"
                  min={k === "trim" ? 0 : 0.04}
                />
              ))}
            </div>
            <Field label="说话人" value={s.speaker} on={(speaker) => edit({ speaker })} />
            <Field
              label="字幕 / 对白"
              area
              rows={2}
              value={s.dialogue}
              on={(dialogue) => edit({ dialogue })}
            />
            <div className="row wrap">
              <UploadBtn type="audio" on={(x) => media(x, "audio")}>
                替换声音
              </UploadBtn>
              <B icon={AudioLines} onClick={() => go("voice")}>
                配音
              </B>
            </div>
            {s.audio && (
              <>
                <audio controls src={s.audio} />
                <B onClick={() => media({ url: "" }, "audio")}>改用视频声音</B>
              </>
            )}
            <label className="field">
              <span>本镜音量　{Math.round(s.audioGain * 100)}%</span>
              <input
                type="range"
                value={s.audioGain}
                min={0}
                max={2}
                step={0.01}
                onChange={(e) => edit({ audioGain: +e.target.value })}
              />
            </label>
            <p>配音从本镜起点播放。配音过长或视频过短时，预览会标出截断或定格，审定版需先修正。</p>
            <B onClick={() => go("motion")}>{s.video ? "调整动作视频" : "为本镜生成或导入视频"}</B>
          </section>
          <section className="card stack">
            <Field
              label="输出画幅"
              value={p.ratio}
              on={(ratio) => change({ ratio })}
              options={["16:9", "9:16", "1:1"]}
            />
            <Field
              label="字幕模式"
              value={p.meta.kind === "motion-comic" ? "动态漫对白" : "按镜头导出"}
              on={(value) =>
                change(
                  (project) => ({
                    ...project,
                    meta: {
                      ...project.meta,
                      kind: value === "动态漫对白" ? "motion-comic" : "",
                    },
                  }),
                  "修改字幕模式",
                )
              }
              options={["按镜头导出", "动态漫对白"]}
              hint="动态漫对白不显示说话人，支持分句，并可在导出时写入画面。"
            />
          </section>
          <section className="card stack">
            <h3>全片混音</h3>
            {[
              ["normalizeVoice", "统一配音响度"],
              ["duckMusic", "有配音时自动降低配乐"],
            ].map(([key, label]) => (
              <label className="row check" key={key}>
                <input
                  type="checkbox"
                  checked={!!p[key]}
                  onChange={(e) => change({ [key]: e.target.checked }, label)}
                />
                {label}
              </label>
            ))}
            <small>只对独立音轨生效，原片内的声音不触发。导出预览后试听。</small>
            <UploadBtn type="audio" on={(x) => change({ bgm: x.url })}>
              导入全片配乐
            </UploadBtn>
            {p.bgm && (
              <>
                <audio controls src={p.bgm} />
                <label className="field">
                  <span>配乐音量　{Math.round(p.bgmGain * 100)}%</span>
                  <input
                    type="range"
                    min="0"
                    max="1"
                    step=".01"
                    value={p.bgmGain}
                    onChange={(e) => change({ bgmGain: +e.target.value })}
                  />
                </label>
                <B onClick={() => change({ bgm: "" })}>移除配乐</B>
              </>
            )}
            <p>
              配乐循环至片尾。
              {p.meta.kind === "motion-comic"
                ? "对白分句输出 SRT。已有精细时间码的镜头会沿用原计时。"
                : "字幕按镜头时长另存 SRT。"}
              请在合成后核听混音。
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
