import React, { useEffect, useState, useRef, createContext, useContext } from "react";
import {
  FileText,
  PanelsTopLeft,
  Images,
  ScanEye,
  Clapperboard,
  AudioLines,
  Film,
  Blocks,
  BookOpen,
  Plus,
  ChevronRight,
  ChevronLeft,
  Upload,
  LoaderCircle,
} from "lucide-react";

const StudioContext = createContext(),
  useStudio = () => useContext(StudioContext),
  uid = () => crypto.randomUUID().replaceAll("-", "").slice(0, 16);
const nav = [
  ["script", "剧本拆解", FileText],
  ["board", "分镜画面", PanelsTopLeft],
  ["voice", "角色配音", AudioLines],
  ["motion", "动作视频", Film],
  ["edit", "剪辑合成", Clapperboard],
  ["assets", "角色素材", Images],
  ["qc", "审片检查", ScanEye],
  ["models", "模型设置", Blocks],
  ["docs", "使用指南", BookOpen],
];
const dims = [
  "身份",
  "服装",
  "空间",
  "道具",
  "剧本",
  "动作完成",
  "多人互动",
  "运镜",
  "时间连续",
  "口型同步",
  "说话人",
  "画面质量",
];
const stg = ["图生视频", "文生视频", "首尾帧", "动作驱动", "多镜联合", "本地动画"];
const sec = (n) => Number((+n || 0).toFixed(2)),
  pad = (n) => String(n).padStart(2, "0"),
  tc = (t) =>
    pad(Math.floor(t / 60)) + ":" + pad(Math.floor(t % 60)) + "." + pad(Math.floor((t % 1) * 100)),
  len = (a) => a.reduce((x, s) => x + Number(s.duration), 0);
const wanSeconds = (s) => Math.max(s.wanAudio ? 3 : 2, Math.ceil(s.duration));
const cover = (s) => s?.poster || s?.image;
const filetypes = {
  image: ".png,.jpg,.jpeg,.webp",
  video: ".mp4,.webm,.m4v,.mov",
  audio: ".mp3,.m4a,.wav,.ogg,.flac",
};
async function api(route, data) {
  const res = await fetch(
    "/api/" + route,
    data === undefined
      ? {}
      : data instanceof FormData
        ? { method: "POST", body: data, headers: { "X-Jingxu": "1" } }
        : {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-Jingxu": "1" },
            body: JSON.stringify(data),
          },
  );
  if (!res.ok) {
    let t = await res.text();
    try {
      t = JSON.parse(t).detail || t;
    } catch {}
    throw Error(typeof t == "string" ? t : "请求失败，请核对输入");
  }
  return res.json();
}
function download(name, object) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(object, null, 2)], { type: "application/json" }),
  );
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function B({ icon: I, children, kind = "", ...props }) {
  return (
    <button
      aria-label={!children ? props.title : undefined}
      className={"btn " + kind + (!children ? " icon" : "")}
      {...props}
    >
      {I && <I size={16} />}
      {children}
    </button>
  );
}
function Field({ label, value, on, area = false, options, number = false, hint, ...attr }) {
  let E = options ? "select" : area ? "textarea" : "input";
  return (
    <label className="field">
      <span>{label}</span>
      <E
        {...attr}
        type={number ? "number" : undefined}
        value={value ?? ""}
        onChange={(e) => on(number && e.target.value !== "" ? +e.target.value : e.target.value)}
      >
        {options?.map((x) => (
          <option key={x}>{x}</option>
        ))}
      </E>
      {hint && <small>{hint}</small>}
    </label>
  );
}
function Tokens({ label, value, on }) {
  let [v, set] = useState(value.join("、"));
  useEffect(() => {
    if (
      v
        .split(/[、,，\n]/)
        .map((x) => x.trim())
        .filter(Boolean)
        .join("、") !== value.join("、")
    )
      set(value.join("、"));
  }, [value]);
  return (
    <Field
      label={label}
      placeholder="用顿号分隔"
      value={v}
      on={(x) => {
        set(x);
        on(
          x
            .split(/[、,，\n]/)
            .map((x) => x.trim())
            .filter(Boolean),
        );
      }}
    />
  );
}
function Badge({ v }) {
  return <span className={"badge " + (v === "通过" ? "ok" : v === "退回" ? "bad" : "")}>{v}</span>;
}
function Head({ title, desc, children }) {
  return (
    <div className="head">
      <div>
        <h2>{title}</h2>
        <p>{desc}</p>
      </div>
      <div className="row">{children}</div>
    </div>
  );
}
function UploadBtn({ type = "image", on, children, kind = "", title }) {
  const { notify } = useStudio(),
    ip = useRef(),
    [busy, set] = useState(false);
  async function up(e) {
    const f = e.target.files[0];
    if (!f) return;
    ip.current.value = "";
    if (f.size > 524288000) return notify("文件超过 500 MB");
    try {
      set(true);
      let form = new FormData();
      form.append("file", f);
      let x = await api("upload", form);
      if (x.kind !== type) throw Error("文件类型有误");
      on(x);
    } catch (err) {
      notify(err.message);
    } finally {
      set(false);
    }
  }
  return (
    <>
      <input hidden ref={ip} type="file" accept={filetypes[type]} onChange={up} />
      <B
        kind={kind}
        icon={busy ? LoaderCircle : Upload}
        title={title}
        disabled={busy}
        onClick={() => ip.current.click()}
      >
        {busy ? "导入中" : children}
      </B>
    </>
  );
}
function Empty() {
  const { add, go } = useStudio();
  return (
    <div className="empty">
      <Clapperboard size={44} />
      <h2>从第一个镜头开始</h2>
      <p>粘贴剧本生成初稿，或手动插入镜头并上传本地素材。</p>
      <div className="row">
        <B onClick={() => go("script")} icon={FileText}>
          去拆剧本
        </B>
        <B kind="primary" onClick={() => add()} icon={Plus}>
          添加镜头
        </B>
      </div>
    </div>
  );
}
function ShotNav() {
  const { n, p, select } = useStudio();
  return (
    <div className="row">
      <B icon={ChevronLeft} title="上一镜" disabled={!n} onClick={() => select(n - 1)} />
      <select className="shotSelect" value={n} onChange={(e) => select(+e.target.value)}>
        {p.shots.map((x, i) => (
          <option key={x.id} value={i}>
            {pad(i + 1)}　{x.title}
          </option>
        ))}
      </select>
      <B
        title="下一镜"
        icon={ChevronRight}
        disabled={n === p.shots.length - 1}
        onClick={() => select(n + 1)}
      />
    </div>
  );
}
function StateList({ data }) {
  return !data || !Object.keys(data).length ? (
    <p className="fine">暂无已确认状态</p>
  ) : (
    <div className="list">
      {Object.entries(data).map(([k, v]) => (
        <div className="between" key={k}>
          <span>{k}</span>
          <b>{v}</b>
        </div>
      ))}
    </div>
  );
}
function Issues({ i }) {
  const { audit } = useStudio(),
    list = audit.shots[i]?.issues || [];
  return list.length ? (
    <div className="warning">
      {list.map((x, i) => (
        <div key={i}>· {x}</div>
      ))}
    </div>
  ) : (
    <div className="note">当前规则未检出冲突。画面、动作和声音仍需审片。</div>
  );
}

export {
  StudioContext,
  useStudio,
  uid,
  nav,
  dims,
  stg,
  sec,
  pad,
  tc,
  len,
  cover,
  wanSeconds,
  api,
  download,
  B,
  Field,
  Tokens,
  Badge,
  Head,
  UploadBtn,
  Empty,
  ShotNav,
  StateList,
  Issues,
};
