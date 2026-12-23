import React, { useEffect, useState } from "react";
import { X } from "lucide-react";
import { useStudio, api, B } from "./shared";

const tips = {
  guide: ["上手指南"],
  script: ["优化剧本"],
  image: ["优化画面", "board", "画面参数"],
  voice: ["优化配音", "voice", "配音参数"],
  motion: ["优化动作", "motion", "动作参数"],
  export: ["优化成片", "edit", "剪辑与混音"],
};

function Guide({ section }) {
  const { go } = useStudio();
  const [body, setBody] = useState("");
  const [title, page, detail] = tips[section];
  useEffect(() => {
    const ctrl = new AbortController();
    const guide = section === "guide";
    fetch("/api/guide/" + (guide ? "guide" : "optimize"), { signal: ctrl.signal })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.text();
      })
      .then((text) => {
        const doc = new DOMParser().parseFromString(text, "text/html");
        if (guide) {
          doc.querySelector("h1")?.remove();
          setBody(doc.body.innerHTML);
          return;
        }
        const start = [...doc.querySelectorAll("h2")].find((el) => el.textContent === title);
        if (!start) throw Error();
        let html = "";
        for (
          let el = start.nextElementSibling;
          el && el.tagName !== "H2";
          el = el.nextElementSibling
        )
          html += el.outerHTML;
        setBody(html);
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setBody("指南读取失败，请重新打开。");
      });
    return () => ctrl.abort();
  }, [section, title]);
  return (
    <>
      <article dangerouslySetInnerHTML={{ __html: body || "读取中…" }} />
      {section === "image" && <B disabled>图片模型训练 · 暂未开放</B>}
      {page && <B onClick={() => go(page)}>在专业编辑器中打开{detail}</B>}
    </>
  );
}

function Cloud() {
  const { h, H, modal, notify, go } = useStudio();
  const [busy, setBusy] = useState(false);
  const settings = { ...h.slots };
  const enabled = [];
  for (const [slot, cfg] of Object.entries(h.cloud)) {
    const existing = settings[slot];
    if (existing.url || existing.model || existing.env) continue;
    settings[slot] = {
      ...existing,
      provider: cfg.provider,
      env: cfg.env,
      url: cfg.url,
      model: cfg.models[0],
    };
    enabled.push({ image: "首帧", speech: "配音", video: "动作视频" }[slot]);
  }
  async function save() {
    setBusy(true);
    try {
      const slots = await api("models", settings);
      H({ ...h, slots });
      modal("");
      notify("已保存。点击生成并确认后才会发送请求。");
    } catch (e) {
      notify(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <h3>阿里云百炼 · 北京</h3>
      {h.keyPresent ? (
        <p>已检测到密钥，尚未验证权限。</p>
      ) : (
        <>
          <p>
            未检测到密钥。先在终端按 Ctrl+C
            停止服务，再运行下方命令，按提示输入北京地域密钥并刷新网页。
          </p>
          <code>python start.py --cloud</code>
        </>
      )}
      {enabled.length ? (
        <p>
          启用后，本机所有项目都能使用{enabled.join("、")}
          ，保留已配置的服务。每次生成前会请你确认，云端可能计费。
        </p>
      ) : (
        <p>已配置服务，生成时才会发起请求。可在详细设置中更改。</p>
      )}
      <div className="row wrap">
        {!h.keyPresent ? (
          <B kind="primary" onClick={() => modal("")}>
            先用本地素材
          </B>
        ) : (
          !!enabled.length && (
            <B disabled={busy} kind="primary" onClick={save}>
              启用云端生成
            </B>
          )
        )}
        <B disabled={busy} onClick={() => go("models")}>
          详细设置
        </B>
      </div>
      <small>只用本地素材时可以关闭此窗口，直接导入图片、视频或录音。</small>
    </>
  );
}

export function FlowDialog() {
  const { dialog, modal } = useStudio();
  const section = dialog.slice(5);
  const title = dialog === "cloud" ? "云端设置" : tips[section][0];
  const close = () => modal("");
  useEffect(() => {
    const esc = (e) => {
      if (e.key === "Escape") close();
    };
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, []);
  return (
    <div
      className="shade"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <section className="dialog flowDialog" role="dialog" aria-modal="true" aria-label={title}>
        <div className="between">
          <h2>{title}</h2>
          <B icon={X} title="关闭" kind="plain" onClick={close} />
        </div>
        <div className="dialogBody stack">
          {dialog === "cloud" ? <Cloud /> : <Guide section={section} />}
        </div>
      </section>
    </div>
  );
}
