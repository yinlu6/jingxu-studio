import React, { useState } from "react";
import { ArrowRight, Pin } from "lucide-react";
import { useStudio, uid, pad, B, Field, Head, UploadBtn, ShotNav, StateList } from "./shared";

export default function Assets() {
  const { p, s, n, go, change, edit, audit, notify } = useStudio(),
    [filter, F] = useState(""),
    [kind, K] = useState("角色"),
    [name, N] = useState(""),
    [tags, T] = useState(""),
    [image, I] = useState(""),
    [credit, Cr] = useState("");
  function add() {
    change(
      (q) => ({
        ...q,
        assets: [
          ...q.assets,
          {
            id: uid(),
            type: kind,
            name,
            tags,
            image,
            credit,
            origin: q.shots.find((x) => [x.image, x.endImage, x.poster].includes(image))?.id || "",
          },
        ],
      }),
      "新增资产",
    );
    I("");
    N("");
    T("");
    Cr("");
    notify("资产已保存");
  }
  let list = p.assets
    .map((a) => {
      let hits = [...(s?.characters || []), ...(s?.props || []), s?.scene].filter(
        (x) => x && (a.tags + "、" + a.name).includes(x),
      );
      let i = p.shots.findIndex((x) => x.id === a.origin);
      let score = hits.length * 10 + (i >= 0 && i < n && p.shots[i].review === "通过" ? 5 : 0);
      return { ...a, i, hits, score: score + (s?.refs.includes(a.id) ? 10000 : 0) };
    })
    .filter((a) => (a.name + a.tags + a.type).includes(filter))
    .sort((a, b) => b.score - a.score);
  function toggle(a) {
    edit(
      { refs: s.refs.includes(a.id) ? s.refs.filter((x) => x !== a.id) : [...s.refs, a.id] },
      "变更锁定参考",
    );
  }
  return (
    <div className="content">
      <Head title="资产与状态" desc="按角色、道具、场景文字匹配排序。只把主动锁定的参考图送入当前镜头。">
        {s && <ShotNav />}
      </Head>
      <div className="assetLayout">
        <div className="stack">
          <div className="between">
            <input
              style={{ maxWidth: 320 }}
              placeholder="搜索资产、标签、场景"
              value={filter}
              onChange={(e) => F(e.target.value)}
            />
            <small>已锁定 {s?.refs.length || 0} 张</small>
          </div>
          <div className="gallery">
            {list.map((a) => (
              <div className={"asset " + (s?.refs.includes(a.id) ? "pinned" : "")} key={a.id}>
                <a href={a.image} target="_blank" rel="noreferrer">
                  <img src={a.image} />
                </a>
                <div className="stack">
                  <div className="between">
                    <b>{a.name}</b>
                    <small>{a.type}</small>
                  </div>
                  <small>{a.tags || "未标记"}</small>
                  <div className="fine">
                    {a.i >= 0 &&
                      "第 " + pad(a.i + 1) + " 镜 · " + (a.i < n ? p.shots[a.i].review : "本镜或后续")}
                    <br />
                    {a.hits.length ? "匹配 " + a.hits.join("、") : "无相同标签"}
                  </div>
                  <B
                    icon={Pin}
                    kind={s?.refs.includes(a.id) ? "lit" : ""}
                    disabled={!s}
                    onClick={() => toggle(a)}
                  >
                    {s?.refs.includes(a.id) ? "已锁定 · 解除" : "锁定到本镜"}
                  </B>
                </div>
              </div>
            ))}
          </div>
          {!list.length && <p>没有匹配的资产。可以上传参考图并添加标签。</p>}
        </div>
        <div className="stack">
          <section className="card stack">
            <h3>添加参考图</h3>
            {s && (
              <div className="row wrap">
                {[
                  ["image", "首帧"],
                  ["endImage", "尾帧"],
                  ["poster", "代表帧"],
                ].map(
                  ([k, l]) =>
                    s[k] && (
                      <B
                        key={k}
                        kind="plain"
                        onClick={() => {
                          I(s[k]);
                          N(s.title + " · " + l);
                          T([...s.characters, ...s.props, s.scene].join("、"));
                          Cr(s.credit || p.credit);
                          K("构图");
                        }}
                      >
                        用{l}
                      </B>
                    ),
                )}
              </div>
            )}
            <Field
              label="类型"
              options={["角色", "服装", "场景", "道具", "构图", "姿态", "风格", "掩码"]}
              value={kind}
              on={K}
            />
            <Field label="名称" value={name} on={N} />
            <Field label="索引标签" placeholder="角色名、造型、物件" value={tags} on={T} />
            <Field label="来源与使用范围" value={credit} on={Cr} />
            {image && <img className="thumb" src={image} />}
            <div className="row">
              <UploadBtn on={(x) => I(x.url)}>选图</UploadBtn>
              <B kind="primary fill" disabled={!name.trim() || !image} onClick={add}>
                加入资产库
              </B>
            </div>
          </section>
          <section className="card stack">
            <h3>本镜开始前</h3>
            <StateList data={audit.shots[n]?.prior} />
            <B onClick={() => go("board", 2)} icon={ArrowRight}>
              编辑入镜与离镜状态
            </B>
          </section>
        </div>
      </div>
    </div>
  );
}
