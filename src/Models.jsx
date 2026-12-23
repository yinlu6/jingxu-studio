import React, { useState } from "react";
import { AudioLines, BookOpen, Database, Film, Save, ArrowLeft, Image } from "lucide-react";
import { useStudio, api, B, Field, Head } from "./shared";

const nativeTitles = {
  image: ["分镜首帧", "千问 Image 2.0", Image],
  speech: ["角色配音", "千问 3.1", AudioLines],
  video: ["动作视频", "Wan 2.6 Flash", Film],
};

function CustomFields({ row, put }) {
  return (
    <>
      {[
        ["url", "请求地址", "完整 POST 地址"],
        ["model", "模型 ID", "服务中的模型名称"],
        ["env", "令牌变量名", "JX_TOKEN（可选）"],
      ].map(([key, label, placeholder]) => (
        <Field
          key={key}
          label={label}
          placeholder={placeholder}
          value={row[key]}
          on={(value) => put({ [key]: value })}
        />
      ))}
    </>
  );
}

function Provider({ slot, row, preset, put }) {
  const [custom, keep] = useState(row.provider === "custom" ? row : null);
  const [mode, choose] = useState(
    row.provider !== "custom" ? row.provider : row.url || row.model || row.env ? "custom" : "off",
  );
  const [title, label, Icon] = nativeTitles[slot];
  const active = mode === preset.provider;
  const host = new URL(preset.url).host;
  const workspace = active && row.url !== preset.url ? new URL(row.url).hostname.split(".")[0] : "";
  const [workspaceId, setWorkspace] = useState(workspace);
  const withWorkspace = (id) =>
    id ? preset.url.replace(host, id + ".cn-beijing.maas.aliyuncs.com") : preset.url;
  function change(value) {
    if (mode === "custom") keep(row);
    choose(value);
    if (value === preset.provider) {
      put({
        provider: value,
        url: withWorkspace(workspaceId),
        model: preset.models[0],
        env: preset.env,
      });
    } else {
      put(
        value === "custom" && custom ? custom : { provider: "custom", url: "", model: "", env: "" },
      );
    }
  }
  return (
    <section className="card stack">
      <h3>
        <Icon size={18} />
        {title}
      </h3>
      <label className="field">
        <span>服务</span>
        <select aria-label={title + "服务"} value={mode} onChange={(e) => change(e.target.value)}>
          <option value="off">仅本地导入{slot === "speech" ? " / Windows 试音" : ""}</option>
          <option value={preset.provider}>{label} · 阿里云百炼（北京）</option>
          <option value="custom">自部署 · jingxu/1</option>
        </select>
      </label>
      {active ? (
        <>
          {preset.models.length > 1 ? (
            <Field
              label="配音模型"
              value={row.model}
              options={preset.models}
              on={(model) => put({ model })}
              hint="Plus 提供 4 个音色，Flash 提供 8 个音色。"
            />
          ) : slot === "image" ? (
            <small>{row.model} · 每次根据画面描述生成一张首帧。</small>
          ) : (
            <small>{row.model} · 720P · 2–15 秒。按首帧比例生成，配音驱动最短 3 秒。</small>
          )}
          <Field
            label="北京业务空间 ID（可选）"
            value={workspaceId}
            placeholder="留空使用公共域名"
            maxLength={63}
            on={(v) => {
              if (!/^[a-zA-Z0-9-]*$/.test(v) || /^sk-/i.test(v)) return;
              setWorkspace(v);
              put({ url: withWorkspace(v) });
            }}
          />
          <small>{row.url}</small>
        </>
      ) : mode === "custom" ? (
        <CustomFields row={row} put={put} />
      ) : (
        <p>
          {slot === "speech"
            ? "选择千问可逐句控制情绪，给同一角色固定音色。"
            : slot === "image"
              ? "选择千问可从画面描述生成首帧，也可以导入图片。"
              : "选择 Wan 可从一张首帧图生成连续动作。也可以导入已有视频。"}
        </p>
      )}
    </section>
  );
}

export default function Models() {
  const { h, H, docs, go, returnPage, notify } = useStudio();
  const [cfg, update] = useState(h.slots);
  const [saving, wait] = useState(false);
  const dirty = cfg !== h.slots;
  function put(key, patch) {
    update((prev) => ({ ...prev, [key]: { ...prev[key], ...patch } }));
  }
  async function save() {
    try {
      wait(true);
      const slots = await api("models", cfg);
      update(slots);
      H({ ...h, slots });
      notify("设置已保存在本机。尚未调用模型。");
    } catch (e) {
      notify(e.message);
    } finally {
      wait(false);
    }
  }
  return (
    <div className="content">
      <Head
        title="模型设置"
        desc="设置适用于本机所有项目。保存设置不会发起请求，云端生成按用量计费。"
      >
        <B
          icon={ArrowLeft}
          disabled={saving}
          onClick={() => {
            if (!dirty || confirm("放弃尚未保存的模型设置并返回？")) go(returnPage);
          }}
        >
          返回制作
        </B>
        <B kind="primary" icon={Save} onClick={save} disabled={!dirty || saving}>
          保存设置
        </B>
      </Head>
      <div className="columns">
        {Object.keys(nativeTitles).map((key) => (
          <Provider
            key={key}
            slot={key}
            row={cfg[key]}
            preset={h.cloud[key]}
            put={(patch) => put(key, patch)}
          />
        ))}
      </div>
      <section className="card stack">
        <div className="between wrap">
          <h3>使用百炼北京服务</h3>
          <span className={"badge " + (h.keyPresent ? "ok" : "")}>
            {h.keyPresent ? "已读取密钥 · 尚未验证" : "未检测到密钥"}
          </span>
        </div>
        <p>
          加 <code>--cloud</code> 启动，在终端按提示输入密钥。也可以预设环境变量{" "}
          <code>{h.cloud.speech.env}</code>。密钥只放在终端，请勿粘贴到网页。
          选择需要的服务并保存，再回到分镜试做一镜。请求前会提示发送内容。
        </p>
        <details className="fold">
          <summary>查看启动命令</summary>
          <div className="stack">
            <small>在项目根目录运行</small>
            <pre>python start.py --cloud</pre>
            <small>
              先在原终端按 Ctrl+C 停止服务，重启后刷新本页。直接输入的密钥随进程退出清除。
            </small>
          </div>
        </details>
      </section>
      <details className="card fold">
        <summary>高级设置 · 规划、审核与训练</summary>
        <div className="stack">
          <p>这些服务须支持 jingxu/1 协议。训练服务仅保存配置。自部署令牌变量名应以 JX_ 开头。</p>
          {Object.entries(cfg)
            .filter(([key]) => !(key in nativeTitles))
            .map(([key, row]) => (
              <div key={key} className="modelRow">
                <div>
                  <b>{row.label}</b>
                  <small>{key}</small>
                </div>
                <CustomFields row={row} put={(patch) => put(key, patch)} />
              </div>
            ))}
          <B kind="primary" onClick={save} disabled={!dirty || saving} icon={Save}>
            保存设置
          </B>
        </div>
      </details>
      <div className="row wrap">
        <B icon={BookOpen} onClick={docs}>
          接口协议
        </B>
        <B icon={Database} onClick={() => go("train")}>
          训练中心
        </B>
      </div>
    </div>
  );
}
