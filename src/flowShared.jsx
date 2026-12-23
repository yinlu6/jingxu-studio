import React from "react";
import { SlidersHorizontal } from "lucide-react";
import { useStudio, B } from "./shared";
export const jobKey = (p, s) => "jx.job." + p.id + "." + (s?.id || "draft");
export const waiting = (job) => ["等待", "运行"].includes(job?.status);
export function Optimize({ section, children }) {
  const { optimize } = useStudio();
  return (
    <B kind="plain" icon={SlidersHorizontal} onClick={() => optimize(section)}>
      {children}
    </B>
  );
}
