import React, { useState } from "react";
import { FolderPlus, Plus, Workflow } from "lucide-react";
import { useStudio, pad, api, B, Field, Head } from "./shared";
import ChapterPicker from "./ChapterPicker";

export default function Script() {
  const { p, h, change, go, run, select, notify, flush, modal, add } = useStudio(),
    [mode, M] = useState("sentence"),
    [result, D] = useState(null),
    [splitting, setSplitting] = useState(false);
  const draft = result?.story === p.story && result.mode === mode ? result.shots : null;
  const canPlan = h?.slots?.plan?.url && h.slots.plan.model;

  async function loadStory(text, append) {
    if (
      !append &&
      p.story.trim() &&
      !confirm("替换当前剧本文字？原文会保存在本机历史版本，现有分镜不变。")
    )
      return false;
    try {
      const current = await flush();
      if (current.id !== p.id || current.story !== p.story) {
        notify("项目或剧本已变动，请重新确认。");
        return false;
      }
      change(
        { story: append ? p.story + "\n\n" + text : text },
        append ? "追加剧本文字" : "导入剧本文字",
      );
      D(null);
      notify("文字已载入，可继续编辑或预览拆分。现有分镜未变。");
      return true;
    } catch (error) {
      notify(error.message);
      return false;
    }
  }

  async function split() {
    try {
      setSplitting(true);
      const shots = await api("split", { story: p.story, mode });
      D({ story: p.story, mode, shots });
    } catch (e) {
      notify(e.message);
    } finally {
      setSplitting(false);
    }
  }
  async function use(append) {
    if (append && p.shots.length + draft.length > 1000)
      return notify("追加后超过单项目 1000 镜上限，请分集建项目。");
    if (!append && p.shots.length && !confirm("用初稿替换现有镜头？当前序列将保留在历史版本。"))
      return;
    try {
      const current = await flush();
      if (current.id !== p.id || current.story !== p.story || current.shots !== p.shots)
        return notify("项目已变动，请重新预览。");
      change({ shots: append ? [...p.shots, ...draft] : draft }, "规则拆分");
      select(append ? p.shots.length : 0);
      go("board");
    } catch (error) {
      notify(error.message);
    }
  }
  const list = draft || p.shots;
  return (
    <div className="content">
      <Head title="剧本拆解" desc="保留原文，再逐镜补全角色、动作和场景。">
        <B icon={FolderPlus} onClick={() => modal("projects")}>
          新建 / 切换项目
        </B>
      </Head>
      <div className="columns">
        <section className="card stack">
          <div className="grid2">
            <Field label="项目名称" value={p.name} on={(name) => change({ name })} />
            <Field
              label="画幅"
              options={["9:16", "16:9", "1:1"]}
              value={p.ratio}
              on={(ratio) => change({ ratio })}
            />
          </div>
          <Field
            label="全片风格与制作要求"
            value={p.style}
            on={(style) => change({ style })}
            placeholder="如 水彩国漫，暖色逆光，角色服装保持一致"
          />
          <ChapterPicker
            label={p.meta.license ? "原片观察记录" : "小说 / 剧本文本"}
            hasStory={!!p.story.trim()}
            onImport={loadStory}
          />
          {p.meta.license || p.source ? (
            <small>
              {p.credit}{" "}
              <a href={p.source} target="_blank" rel="noreferrer">
                来源 ↗
              </a>
            </small>
          ) : (
            <Field
              label="对外署名（随视频导出）"
              value={p.credit}
              on={(credit) => change({ credit })}
              placeholder="仅填写可以公开的创作者和授权署名"
            />
          )}
          <textarea
            aria-label="剧本草稿"
            rows={13}
            value={p.story}
            placeholder="粘贴文本。使用“角色：台词”的单独一行可识别说话人。"
            onChange={(e) => {
              change({ story: e.target.value });
              D(null);
            }}
          />
          <div className="row wrap">
            <select
              value={mode}
              onChange={(e) => {
                M(e.target.value);
                D(null);
              }}
            >
              <option value="sentence">按句末标点</option>
              <option value="paragraph">按行拆分</option>
            </select>
            <B kind="primary" disabled={!p.story.trim() || splitting} onClick={split}>
              {splitting ? "拆分中…" : "预览拆分"}
            </B>
            <B icon={Plus} disabled={p.shots.length >= 1000} onClick={() => add()}>
              手动加镜
            </B>
            <B
              icon={Workflow}
              disabled={!p.story.trim() || !canPlan}
              title={canPlan ? "调用已配置的规划服务" : "请先在模型设置的高级设置中配置规划服务"}
              onClick={() => run("model", "plan")}
            >
              模型规划
            </B>
          </div>
          <p>
            本地规则按标点或换行拆分，无需配置模型。预览后可追加镜头，再到「分镜画面」补充动作和首帧。每镜默认
            4 秒。
          </p>
        </section>
        <section className="card stack">
          <div className="between">
            <h3>
              {draft ? "拆分预览" : "现有分镜"} · {list.length}
            </h3>
            {draft && (
              <div className="row">
                <B onClick={() => D(null)}>取消</B>
                <B hidden={!p.shots.length} disabled={!draft.length} onClick={() => use(true)}>
                  追加
                </B>
                <B kind="primary" disabled={!draft.length} onClick={() => use(false)}>
                  {p.shots.length ? "替换序列" : "采用分镜"}
                </B>
              </div>
            )}
          </div>
          {list.map((x, i) => (
            <button
              className="lineitem"
              key={x.id}
              onClick={() => {
                if (!draft) {
                  select(i);
                  go("board");
                }
              }}
            >
              <span className="num">{pad(i + 1)}</span>
              <div>
                <b>{x.title}</b>
                <p>{x.description}</p>
              </div>
            </button>
          ))}
          {!list.length && <p>导入文字并预览后，可在这里检查分镜初稿。</p>}
        </section>
      </div>
    </div>
  );
}
