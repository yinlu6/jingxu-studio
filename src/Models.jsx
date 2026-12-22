import React, { useState } from "react";
import { BookOpen, Save } from "lucide-react";
import { useStudio, api, B, Field, Head } from "./shared";

export default function Models() {
  const { h, H, docs, notify } = useStudio(),
    [cfg, M] = useState(h.slots),
    [dirty, D] = useState(false);
  function put(key, field, value) {
    D(true);
    M({ ...cfg, [key]: { ...cfg[key], [field]: value } });
  }
  async function save() {
    try {
      const slots = await api("models", cfg);
      M(slots);
      H({ ...h, slots });
      D(false);
      notify("接口配置已保存在本机，没有发出模型请求");
    } catch (e) {
      notify(e.message);
    }
  }
  return (
    <div className="content">
      <Head title="模型接口" desc="默认全部留空。按独立任务连接你部署的服务，调用前会显示目标地址。">
        <B icon={BookOpen} onClick={docs}>
          接口约定
        </B>
        <B kind="primary" icon={Save} onClick={save} disabled={!dirty}>
          保存配置
        </B>
      </Head>
      <div className="note">
        使用工作台定义的 jingxu/1 JSON 协议。令牌只从启动时的 JX_
        环境变量读取。填写配置不会测试连接。训练行只保存位置。
      </div>
      <section className="card stack">
        {Object.entries(cfg).map(([k, r]) => (
          <div key={k} className="modelRow">
            <div>
              <b>{r.label}</b>
              <small>
                {k}　·　{k === "train" ? "占位" : r.model && r.url ? "已填写，未验证" : "未配置"}
              </small>
            </div>
            {[
              ["url", "请求地址", "完整 POST 地址"],
              ["model", "模型 ID", "留空"],
              ["env", "令牌变量名", "JX_TOKEN（可选）"],
            ].map(([key, l, placeholder]) => (
              <Field
                key={key}
                label={l}
                placeholder={placeholder}
                value={r[key]}
                on={(v) => put(k, key, v)}
              />
            ))}
          </div>
        ))}
      </section>
    </div>
  );
}
