import React, { useState } from "react";
import { FolderPlus, Workflow } from "lucide-react";
import { useStudio, pad, api, B, Field, Head } from "./shared";

export default function Script() {
  const { p, change, go, run, select, notify, flush, modal } = useStudio(),
    [mode, M] = useState("sentence"),
    [draft, D] = useState(null);
  async function split() {
    try {
      D(await api("split", { story: p.story, mode }));
    } catch (e) {
      notify(e.message);
    }
  }
  async function use(append) {
    if (!append && p.shots.length && !confirm("用初稿替换现有镜头？当前序列将保留在历史版本。")) return;
    await flush();
    change({ shots: append ? [...p.shots, ...draft] : draft }, "规则拆分");
    select(append ? p.shots.length : 0);
    go("board");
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
          <Field label="项目名称" value={p.name} on={(name) => change({ name })} />
          <Field
            label="全片风格与制作要求"
            value={p.style}
            on={(style) => change({ style })}
            placeholder="供自部署模型统一使用"
          />
          <div className="between">
            <h3>{p.meta.license ? "原片观察记录" : "小说 / 剧本文本"}</h3>
            <label className="link">
              读取 TXT
              <input
                type="file"
                hidden
                accept=".txt,.md"
                onChange={async (e) => {
                  let f = e.target.files[0];
                  if (f) {
                    if (f.size > 3000000) return notify("请按章节导入");
                    change({ story: await f.text() });
                    D(null);
                  }
                }}
              />
            </label>
          </div>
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
            <B kind="primary" disabled={!p.story.trim()} onClick={split}>
              预览拆分
            </B>
            <B icon={Workflow} disabled={!p.story.trim()} onClick={() => run("model", "plan")}>
              模型规划
            </B>
          </div>
          <p>本地规则只按标点或换行拆分，不会推断情节、镜头语言或人物关系。时长初值为 4 秒。</p>
        </section>
        <section className="card stack">
          <div className="between">
            <h3>
              {draft ? "拆分预览" : "现有分镜"} · {list.length}
            </h3>
            {draft && (
              <div className="row">
                <B onClick={() => D(null)}>取消</B>
                <B disabled={!draft.length} onClick={() => use(true)}>
                  追加
                </B>
                <B kind="primary" disabled={!draft.length} onClick={() => use(false)}>
                  替换序列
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
