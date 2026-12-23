import { recorded } from "./pacing.mjs";
import { useStudio } from "./shared";

export default function useAdopt() {
  const { p, flush, notify, change, select, go, candidate, simple, modal } = useStudio();
  return async function adopt(r, keepSound) {
    try {
      const latest = await flush();
      if (latest.id !== p.id || latest.shots !== p.shots)
        return notify("项目已变更，请重新选择候选");
      if (
        r.rev !== latest.rev &&
        !confirm("此任务基于旧版本，采用后会保留当前素材作为候选。继续吗？")
      )
        return;
    } catch {
      return;
    }
    if (r.shots) {
      if (
        !confirm(
          "采用模型规划的 " + r.shots.length + " 镜并替换现有分镜？历史中会保留之前保存的版本。",
        )
      )
        return;
      change({ shots: r.shots }, "采用模型规划");
      select(0);
    } else if (r.outputs) {
      if (Object.keys(r.outputs).some((id) => !p.shots.find((x) => x.id === id)))
        return notify("原镜头已移除，请核对历史版本");
      change(
        {
          shots: p.shots.map((x) => {
            let y = r.outputs[x.id];
            return !y
              ? x
              : candidate(
                  x,
                  y.kind === "video"
                    ? {
                        video: y.url,
                        videoSeconds: y.seconds || 0,
                        poster: y.image || "",
                        trim: 0,
                        videoModel: r.model,
                        ...(r.provider === "wan" ? { strategy: "图生视频" } : {}),
                        ...(!x.audio && keepSound && r.originalSound
                          ? { audio: r.originalSound, voiceLead: 0, voiceTail: 0, preTimed: true }
                          : {}),
                      }
                    : y.kind === "image"
                      ? { image: y.url, poster: "" }
                      : {
                          audio: y.url,
                          preTimed: false,
                          wanAudio: false,
                          voiceSeconds: y.seconds || 0,
                          ...recorded(x, y.seconds),
                        },
                  "采用 " + r.model + " 前",
                );
          }),
        },
        "采用模型候选",
      );
    }
    if (r.outputs) select(p.shots.findIndex((x) => r.outputs[x.id]));
    if (simple) modal("");
    else go(r.slot === "speech" ? "voice" : r.provider === "wan" ? "motion" : "board");
    return true;
  };
}
