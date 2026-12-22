import React from "react";
import { ScanEye, Download, PackageOpen, PenLine } from "lucide-react";
import { useStudio, pad, cover, B, Field, Badge, Head } from "./shared";

export default function Train() {
  const { p, change, run, h, go, modify, select } = useStudio(),
    t = p.train,
    chosen = p.shots.filter((x) => x.train),
    m = h.sample;
  const patch = (k, v) => change({ train: { ...t, [k]: v } }, "训练配方");
  return (
    <div className="content">
      <Head title="训练中心" desc="整理媒体、标注与授权，导出训练清单。当前没有加载权重或运行训练。">
        <B onClick={() => run("sample")} icon={Download}>
          下载真实样例包
        </B>
      </Head>
      <section className="sampleCard">
        <img src={"/sample/" + m.shots[6].image} />
        <div className="stack">
          <h3>
            {m.title}　<Badge v="仅演示" />
          </h3>
          <p>{m.notes}</p>
          <div className="row wrap">
            <small>8 个视频　·　24 张原片帧　·　808 帧　·　33.67 秒</small>
            <a href={m.source} target="_blank">
              原片授权 ↗
            </a>
            <a href={m.licenseUrl} target="_blank">
              {m.license} ↗
            </a>
            <a href="/sample/manifest.json" target="_blank">
              原始清单 ↗
            </a>
          </div>
          <small>{m.credit}</small>
        </div>
      </section>
      <div className="assetLayout">
        <section className="card stack">
          <div className="between">
            <h3>当前项目 · {chosen.length} 条入选</h3>
            <B onClick={() => go("qc")} icon={ScanEye}>
              去审片
            </B>
          </div>
          <p>
            只有通过人工审核的镜头可以入选。展示用样本与正式训练包分开。请把同一作品保留在同一个集合里。
          </p>
          {p.shots.map((x, i) => (
            <div className="trainLine" key={x.id}>
              <input
                type="checkbox"
                checked={x.train}
                disabled={x.review !== "通过"}
                onChange={(e) => modify(x.id, { train: e.target.checked }, "选择训练样本", false)}
              />
              {cover(x) && <img src={cover(x)} />}
              <div className="grow">
                <div className="between">
                  <b>
                    {pad(i + 1)}　{x.title}
                  </b>
                  <Badge v={x.review} />
                </div>
                <p>{x.description}</p>
                <input
                  value={x.tags}
                  placeholder="训练标签，按需填写"
                  onChange={(e) => modify(x.id, { tags: e.target.value }, "标注", false)}
                />
              </div>
              <B
                kind="plain"
                title="修改镜头信息"
                icon={PenLine}
                onClick={() => {
                  select(i);
                  go("board");
                }}
              />
            </div>
          ))}
        </section>
        <section className="card stack">
          <h3>
            训练配方 <Badge v="占位" />
          </h3>
          <Field
            label="训练任务"
            value={t.kind}
            options={["视频 LoRA", "图像 LoRA", "分镜 SFT", "多镜视频微调", "审片分类"]}
            on={(v) => patch("kind", v)}
          />
          <Field
            label="基座模型 ID 或路径"
            value={t.base}
            on={(v) => patch("base", v)}
            placeholder="待接入"
          />
          <div className="grid2">
            <Field label="轮数" value={t.epochs} number min="1" on={(v) => patch("epochs", v)} />
            <Field label="批量" value={t.batch} number min="1" on={(v) => patch("batch", v)} />
          </div>
          <Field
            label="作品分组"
            value={t.split}
            options={["仅开发样例", "train", "validation", "test"]}
            on={(v) => patch("split", v)}
          />
          <Field
            label="授权来源与允许的用途"
            area
            rows={4}
            placeholder="记录作品、素材与声音的来源、许可和训练使用范围"
            value={p.rights}
            on={(rights) => change({ rights })}
          />
          <B
            kind="primary"
            disabled={!p.rights.trim() || !chosen.length}
            icon={PackageOpen}
            onClick={() => run("training")}
          >
            导出训练数据 ZIP
          </B>
          <small>包括 JSONL、媒体、SHA-256、署名和配方。当前只生成通用数据包，训练器需另行适配。</small>
          <B disabled>启动训练 · 未接入</B>
        </section>
      </div>
    </div>
  );
}
