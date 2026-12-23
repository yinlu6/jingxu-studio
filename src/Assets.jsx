import React, { useState } from "react";
import { ArrowLeft, ArrowRight, Check, Download, Images, Pin, Sparkles, X } from "lucide-react";
import { useStudio, api, uid, pad, B, Field, Head, UploadBtn, ShotNav, StateList } from "./shared";

function RoleEditor({ role, close }) {
  const { p, h, jobs, change, flush, poll, notify, go, select } = useStudio();
  const active = role.active ?? 0;
  const versions = role.versions || [
    { image: role.image, prompt: role.prompt || "", source: "初始参考", credit: role.credit },
  ];
  const [pick, choose] = useState(active === versions.length - 1 ? Math.max(0, active - 1) : versions.length - 1);
  const [busy, wait] = useState(false);
  const [tracked, track] = useState("");
  const selected = versions[pick] ? pick : active;
  const draft = role.roleDraft || {
    base: active, prompt: versions[active].prompt, feedback: "", reference: "", credit: "",
  };
  const cfg = h.slots.image;
  const wired = cfg.provider === "custom" && cfg.url && cfg.model;
  const linked = p.shots
    .map((x, i) => ({ ...x, index: i }))
    .filter((x) => x.refs.includes(role.id) || x.characters.includes(role.name));
  const task = jobs.find((j) => j.id === tracked);
  const output = jobs.filter((j) => j.result?.asset === role.id);
  const ready = output.filter((j) =>
    j.result.roleVersion && !versions.some((v) => v.image === j.result.roleVersion.image),
  );
  const latest = output.find((j) => j.result.zip);
  const running = task && ["运行", "等待"].includes(task.status);
  const blocked = busy || running;

  function setDraft(values) {
    change((q) => {
      if (q.id !== p.id) return q;
      return {
        ...q,
        assets: q.assets.map((a) => a.id === role.id
          ? { ...a, roleDraft: { ...(a.roleDraft || draft), ...values } }
          : a),
      };
    }, "角色改稿 · " + role.name);
  }

  async function revise(action, data) {
    if (action === "adopt" && !confirm(
      "将「" + role.name + "」切换至 v" + (selected + 1) + "，当前改稿单将重置。" +
      (linked.length ? "\n" + linked.length + " 个关联镜头将转为待审并取消训练勾选，需复核身份和服装。" : "") +
      "\n原视频、静帧及旧版本均保留。继续吗？",
    )) return;
    wait(true);
    try {
      const snapshot = await flush();
      if (snapshot.id !== p.id) return;
      const updated = await api("role/preview", {
        pid: p.id, rev: snapshot.rev, role: role.id, action, ...data,
      });
      if (snapshot !== await flush()) throw Error("项目已变更，请核对后重试");
      change(() => updated, (action === "adopt" ? "采用角色版本 · " : "新增角色候选 · ") + role.name);
      const target = updated.assets.find((a) => a.id === role.id);
      choose(action === "adopt" ? active : target.versions.length - 1);
      await flush();
      notify(action === "adopt"
        ? "已更换参考，保留原片。待复核 " + linked.length + " 镜"
        : "已加入候选，当前角色造型保持不变");
    } catch (e) {
      notify(e.message);
    } finally {
      wait(false);
    }
  }

  async function submit(model) {
    wait(true);
    try {
      const q = await flush();
      if (q.id !== p.id) return;
      const roleTask = { pid: q.id, rev: q.rev, role: role.id };
      if (model) {
        const photos = draft.reference ? "底图及补充参考图" : "底图";
        if (!confirm("发送「" + role.name + "」的" + photos + "、角色名、提示词、改稿意见、画幅和风格至\n" +
          cfg.url + "\n模型 " + cfg.model + "\n只生成候选，不改变当前版本。确认发送？")) return;
        Object.assign(roleTask, { kind: "model", slot: "image", expected: cfg, confirmed: true });
      } else {
        roleTask.kind = "role_zip";
      }
      const job = await api("jobs", roleTask);
      track(job.id);
      await poll();
    } catch (e) {
      notify(e.message);
    } finally {
      wait(false);
    }
  }

  function preview(i) {
    const v = versions[i];
    return (
      <div className="rolePane" key={i}>
        <div className="between">
          <b>{i === active ? "当前采用" : "对比版本"}　v{i + 1}</b>
          <small>{v.source || "导入"}</small>
        </div>
        <a href={v.image} target="_blank" rel="noreferrer" title="打开原图">
          <img src={v.image} alt={role.name + " v" + (i + 1)} />
        </a>
        <div className="roleDetail">
          <p>{v.prompt || "原图未附提示词"}</p>
          {v.feedback && <p><b>改稿意见　</b>{v.feedback}</p>}
          {v.reference && <a href={v.reference} target="_blank" rel="noreferrer">查看补充参考</a>}
          <small>{v.base != null && "基于 v" + (v.base + 1) + "　"}{v.when}</small>
          {v.credit && <small>{v.credit}</small>}
        </div>
        <div className="row wrap">
          <B kind={draft.base === i ? "lit" : ""} disabled={busy || draft.base === i}
            onClick={() => setDraft({ base: i, prompt: v.prompt })}>
            {draft.base === i ? "改稿底图" : "用此版改稿"}
          </B>
          {i !== active && (
            <B icon={Check} kind="primary" disabled={busy}
              onClick={() => revise("adopt", { version: i })}>
              {i < active ? "恢复" : "采用"} v{i + 1}
            </B>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="content roleEditor">
      <Head title={role.name + " · 角色改稿"} desc="点击图片看原图。比较候选后再采用，已有视频和静帧保持原样。">
        <B icon={ArrowLeft} disabled={busy} onClick={close}>返回资产</B>
      </Head>
      <div className="roleGrid">
        <div className="stack">
          <section className="card stack">
            <div className="between">
              <h3><Images size={17} /> 造型版本</h3>
              <small>{versions.length} 版　·　当前 v{active + 1}</small>
            </div>
            <div className="roleStrip">
              {versions.map((v, i) => (
                <button key={i} className={selected === i ? "selected" : ""} onClick={() => choose(i)}
                  aria-pressed={selected === i} title={"查看 v" + (i + 1)}>
                  <img src={v.image} alt="" />
                  <span>v{i + 1}{i === active && " · 在用"}</span>
                </button>
              ))}
            </div>
            <div className={"rolePair" + (active === selected ? " solo" : "")}>
              {preview(active)}
              {active !== selected && preview(selected)}
            </div>
          </section>
          <section className="card stack">
            <h3>关联镜头　{linked.length}</h3>
            <p>采用或恢复时，已锁定该参考图或角色名相同的镜头需复核身份和服装。</p>
            <div className="row wrap">
              {linked.map((x) => (
                <B key={x.id} title={"打开审片 · " + x.title}
                  onClick={() => { select(x.index); go("qc"); }}>
                  {pad(x.index + 1)} · {x.review}
                </B>
              ))}
            </div>
          </section>
        </div>
        <section className="card stack roleForm">
          <div className="between"><h3>改稿单</h3><small>底图 v{draft.base + 1}</small></div>
          <div className="roleRefs">
            <a href={versions[draft.base].image} target="_blank" rel="noreferrer">
              <img alt="改稿底图" src={versions[draft.base].image} />
            </a>
            {draft.reference && (
              <a href={draft.reference} target="_blank" rel="noreferrer">
                <img alt="补充参考图" src={draft.reference} />
              </a>
            )}
            <UploadBtn on={(x) => setDraft({ reference: x.url })}>
              {draft.reference ? "更换参考" : "补充参考图"}
            </UploadBtn>
            {draft.reference && <B icon={X} title="移除补充参考" onClick={() => setDraft({ reference: "" })} />}
          </div>
          <Field label="角色提示词" area rows={3} maxLength={12000} value={draft.prompt}
            placeholder="描述要保留的五官、服装和画风" on={(prompt) => setDraft({ prompt })} />
          <Field label="这次想怎么改" area rows={3} maxLength={6000} value={draft.feedback}
            placeholder="例如，保留五官，眼神更冷，突出前臂绷带" on={(feedback) => setDraft({ feedback })} />
          <Field label="新图来源与使用范围" value={draft.credit} on={(credit) => setDraft({ credit })} />
          {wired ? (
            <B icon={Sparkles} kind="primary" disabled={blocked} onClick={() => submit(true)}>生成候选图</B>
          ) : (
            <small>角色改稿需自部署图像接口。也可打包改稿单，完成后导入图片。
              <button className="link" onClick={() => go("models")}>配置接口</button>
            </small>
          )}
          <div className="row wrap">
            <B icon={Download} kind={wired ? "" : "primary"} disabled={blocked} onClick={() => submit(false)}>
              打包改稿单
            </B>
            {!busy && <UploadBtn on={(x) => revise("import", { image: x.url })}>导入候选图</UploadBtn>}
          </div>
          {running && <p>{task.kind} · {task.status}　{task.descr}</p>}
          {task?.status === "失败" && <p className="err">{task.descr}</p>}
          {latest && (
            <a className="btn" href={"/exports/" + latest.result.zip}
              download={role.name + "-改稿单-v" + latest.result.rev + ".zip"}>
              <Download size={15} /> 下载 ZIP · 项目 v{latest.result.rev}
            </a>
          )}
          {ready.map((j) => (
            <div className="roleResult" key={j.id}>
              <a href={j.result.roleVersion.image} target="_blank" rel="noreferrer">
                <img src={j.result.roleVersion.image} alt="已生成的候选" />
              </a>
              <div className="stack">
                <small>项目 v{j.result.rev}　{j.result.roleVersion.source}</small>
                <B disabled={busy} onClick={() => revise("collect", { job: j.id })}>加入版本对比</B>
              </div>
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}

export default function Assets() {
  const { p, s, n, go, change, edit, audit, notify, media } = useStudio(),
    [filter, F] = useState(""),
    [kind, K] = useState("角色"),
    [name, N] = useState(""),
    [tags, T] = useState(""),
    [image, I] = useState(""),
    [prompt, Pr] = useState(""),
    [roleId, openRole] = useState(""),
    [credit, Cr] = useState("");
  const role = p.assets.find((a) => a.type === "角色" && a.id === roleId);
  if (role) return <RoleEditor key={role.id} role={role} close={() => openRole("")} />;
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
            ...(kind === "角色" ? { prompt } : {}),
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
    Pr("");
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
      <Head title="角色素材" desc="为当前镜头选择首帧。锁定的额外参考图供自部署服务使用。">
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
                {a.type === "角色" ? (
                  <button className="roleCover" onClick={() => openRole(a.id)} title={"改稿 · " + a.name}>
                    <img src={a.image} alt={a.name} />
                  </button>
                ) : (
                  <a href={a.image} target="_blank" rel="noreferrer">
                    <img src={a.image} alt={a.name} />
                  </a>
                )}
                <div className="stack">
                  <div className="between">
                    <b>{a.name}</b>
                    <small>{a.type}</small>
                  </div>
                  <small>{a.tags || "未标记"}</small>
                  {a.type === "角色" && (
                    <B icon={Images} kind="lit" onClick={() => openRole(a.id)}>
                      角色改稿 · {a.versions?.length || 1} 版
                    </B>
                  )}
                  <div className="fine">
                    {a.i >= 0 &&
                      "第 " + pad(a.i + 1) + " 镜 · " + (a.i < n ? p.shots[a.i].review : "本镜或后续")}
                    <br />
                    {a.hits.length ? "匹配 " + a.hits.join("、") : "无相同标签"}
                  </div>
                  {s && a.image && (
                    <B disabled={s.image === a.image} onClick={() => {
                      if (s.image && !confirm("更换本镜首帧？原图保存在镜头版本中，已有视频不变。")) return;
                      media({ url: a.image }, "image");
                      go("board");
                    }}>
                      {s.image === a.image ? "当前首帧" : "用作首帧"}
                    </B>
                  )}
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
            {kind === "角色" && <Field label="角色提示词" area rows={3} value={prompt} on={Pr} />}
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
            <B onClick={() => go("continuity")} icon={ArrowRight}>
              编辑入镜与离镜状态
            </B>
          </section>
        </div>
      </div>
    </div>
  );
}
