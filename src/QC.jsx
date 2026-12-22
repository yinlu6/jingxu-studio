import React from "react";
import { ScanEye, Check, Copy, Layers, GitBranch } from "lucide-react";
import {
  useStudio,
  dims,
  sec,
  len,
  cover,
  B,
  Field,
  Badge,
  Head,
  Empty,
  ShotNav,
  Issues,
} from "./shared";

export default function QC() {
  const { p, s, n, audit, edit, go, run, modal, notify, change, candidate } = useStudio();
  if (!s) return <Empty />;
  const fail = dims.filter((x) => s.checks[x] === "失败"),
    passed = p.shots.filter((x) => x.review === "通过").length,
    missing = dims.filter((x) => !s.checks[x]);
  function check(k, v) {
    edit({ checks: { ...s.checks, [k]: v }, review: "待审", train: false }, "人工逐项审片", false);
  }
  const tips = {
    身份: "核对原始角色参考与朝向，保留动作设定。",
    服装: "锁定本场造型，排除旧造型参考。",
    道具: "对照道具近景，核查动作前后持有人。",
    空间: "重看相邻全景，标出人物左右和视线。",
    多人互动: "拆为接近、接触、分离，分别验收状态。",
    动作完成: "补足终态关键帧，拆开难以同时完成的动作。",
    运镜: "固定镜位试拍，先减少同时运动的主体。",
    剧本: "回查原文，补上缺失事件的结果。",
    时间连续: "核对上一镜结束动作和本镜入点。",
    口型同步: "先切准声音入点，再检查口型。",
    说话人: "校对角色与声轨，单独标注画外音。",
    画面质量: "逐帧定位闪烁、变形区间，保留正确片段。",
  };
  function approve() {
    if (fail.length || missing.length || !(s.video || s.image)) return notify("请补齐检查并排除失败项");
    edit({ review: "通过" }, "核准镜头状态", false);
    notify("此镜已核准，状态已传递");
  }
  const action = p.shots.filter((x) => ["通过", "失败"].includes(x.checks["动作完成"])),
    cost = p.shots.reduce((sum, x) => sum + Number(x.cost || 0), 0),
    mins =
      len(p.shots.filter((x, i) => x.video && x.review === "通过" && !audit.shots[i]?.issues?.length)) /
      60;
  return (
    <div className="content">
      <Head
        title="审片与修订"
        desc={
          "通过 " +
          passed +
          " / " +
          p.shots.length +
          " 镜　·　" +
          audit.shots.reduce((c, x) => c + x.issues.length, 0) +
          " 项规则提示　·　画面检查由你判定"
        }
      >
        <ShotNav />
      </Head>
      <div className="qcSummary">
        <span>
          动作通过
          <b>
            {action.length
              ? action.filter((x) => x.checks["动作完成"] === "通过").length +
                " / " +
                action.length +
                " 镜"
              : "暂无检查"}
          </b>
        </span>
        <span>
          通过的视频时长　<b>{sec(mins * 60)} 秒</b>
        </span>
        <span>
          已登记成本　<b>{cost ? "¥ " + sec(cost) : "未填"}</b>
        </span>
        <span>
          每分钟通过成本　<b>{mins && cost ? "¥ " + sec(cost / mins) : "暂无数据"}</b>
        </span>
      </div>
      <div className="columns">
        <div className="stack">
          <section className="card stack">
            <div className="between">
              <h3>{s.title}</h3>
              <Badge v={s.review} />
            </div>
            {s.video ? (
              <video src={s.video} controls poster={cover(s)} className="qcVideo" />
            ) : s.image ? (
              <img src={s.image} />
            ) : (
              <p>暂无素材</p>
            )}
            <p>{s.description}</p>
            <Issues i={n} />
            <div className="row wrap">
              <B icon={Layers} onClick={() => go("board", 2)}>
                连续性
              </B>
              <B icon={ScanEye} onClick={() => run("model", "inspect")}>
                模型复检
              </B>
              <B icon={GitBranch} onClick={() => modal("candidates")}>
                版本比较
              </B>
            </div>
          </section>
          <section className="card stack">
            <h3>修订建议</h3>
            {fail.length ? (
              fail.map((k) => (
                <p key={k}>
                  <strong>{k}　</strong>
                  {tips[k]}
                </p>
              ))
            ) : (
              <p>
                将错误标为「失败」后，按对应问题显示规则建议。可以另存当前素材与提示词，再编辑新方案。
              </p>
            )}
            <div className="row wrap">
              <B
                icon={Copy}
                onClick={() => {
                  change(
                    (q) => ({
                      ...q,
                      shots: q.shots.map((x) =>
                        x.id === s.id ? candidate(x, {}, "手动保留的版本") : x,
                      ),
                    }),
                    "创建修订分支",
                  );
                  go("board", 1);
                }}
              >
                保留版本并修订
              </B>
              <B onClick={() => run("model", "repair")}>模型建议</B>
            </div>
          </section>
        </div>
        <section className="card stack">
          <div className="between">
            <h3>人工验收</h3>
            <small>剩余 {missing.length} 项</small>
          </div>
          <div className="checklist">
            {dims.map((k) => (
              <div className="between" key={k}>
                <span>{k}</span>
                <div className="switch">
                  {["通过", "失败", "不适用"].map((x) => (
                    <button
                      key={x}
                      onClick={() => check(k, s.checks[k] === x ? "" : x)}
                      className={s.checks[k] === x ? (x === "失败" ? "fail" : "on") : ""}
                    >
                      {x}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
          <Field
            label="实际画面 / 错误所在时间"
            area
            rows={2}
            value={s.observed}
            on={(observed) => edit({ observed }, "记录观察", false)}
          />
          <Field
            label="核准的离镜状态 · 每行一项 键=值"
            area
            rows={2}
            value={s.confirmed}
            on={(confirmed) => edit({ confirmed, review: "待审", train: false }, "记录状态", false)}
          />
          <Field label="修订反馈" value={s.note} on={(note) => edit({ note }, "审片反馈", false)} />
          {!missing.length && !fail.length && !Object.values(s.checks).includes("通过") && (
            <small>至少有一项需要实际检查并通过。</small>
          )}
          <div className="row">
            <B onClick={() => edit({ review: "退回", train: false }, "退回镜头", false)}>退回修改</B>
            <B
              kind="primary fill"
              icon={Check}
              disabled={
                !!(
                  fail.length ||
                  missing.length ||
                  !Object.values(s.checks).includes("通过") ||
                  !(s.video || s.image)
                )
              }
              onClick={approve}
            >
              通过并确认状态
            </B>
          </div>
        </section>
      </div>
    </div>
  );
}
