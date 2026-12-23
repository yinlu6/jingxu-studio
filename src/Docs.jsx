import React, { useEffect, useState } from "react";
import { useStudio, B } from "./shared";

export default function Docs() {
  const { guide, G } = useStudio(),
    [html, H] = useState("");
  let tabs = {
    guide: "上手指南",
    optimize: "逐步优化",
    advanced: "专业编辑器",
    characters: "角色改稿",
    research: "制作框架",
    review: "论文与平台核验",
    competitions: "竞赛前排方案",
    api: "模型接口协议",
  };
  useEffect(() => {
    let live = true;
    H("");
    fetch("/api/guide/" + guide)
      .then((r) => r.text())
      .then((x) => {
        if (live) H(x);
      });
    document.querySelector("main")?.scrollTo(0, 0);
    return () => (live = false);
  }, [guide]);
  return (
    <div className="content">
      <div className="docTabs row wrap">
        {Object.entries(tabs).map(([id, t]) => (
          <B kind={id === guide ? "lit" : ""} key={id} onClick={() => G(id)}>
            {t}
          </B>
        ))}
      </div>
      <article
        onClick={(e) => {
          if (e.target.tagName === "A") {
            e.preventDefault();
            window.open(e.target.href, "_blank", "noopener,noreferrer");
          }
        }}
        dangerouslySetInnerHTML={{ __html: html }}
      />
    </div>
  );
}
