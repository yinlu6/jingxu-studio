import { forSpeech } from "./pronunciation.mjs";

// All edit points are quantized once, at the same 24 fps used by the renderer.
const frame = (n) => Math.ceil(n * 24 - 1e-7) / 24;
const tidy = (n) => +n.toFixed(2);
export const beats = {
  交代: ["看清环境和人物方位", "跟随主体移动，交代空间关系", "停在下一个视线目标上"],
  对白: [
    "眼神先落到对方身上，轻吸气",
    "自然说话，按语气停连，避免重复点头",
    "闭口，保留呼吸和对方的反应",
  ],
  动作: [
    "对准目标，重心后移蓄力",
    "蹬地发力，躯干带动手臂，动作从慢到快",
    "顺惯性减速，落稳后再切",
  ],
  反应: ["听见声响，目光先动", "缓慢转头，表情随视线变化", "视线停住，情绪落定"],
  转场: ["延续环境声", "保持方位，逐步揭示新环境", "稳定构图，留出辨认时间"],
};
function infer(s) {
  if (s.dialogue) return "对白";
  if (/挥|砸|劈|斩|跨|冲|扑|飞跃|奔|跳|刺|击|撞|掠过|蹬|抡|横扫|踢/.test(s.description))
    return "动作";
  if (/回头|反应|沉默|抬眼|顿住|停住|怔|惊|皱|愣|凝视|看向|闭眼/.test(s.description)) return "反应";
  return /夜幕|次日|翌日|转场|清晨|天亮|黄昏|入夜/.test(s.description) ? "转场" : "交代";
}
function estimate(line) {
  let n = 0;
  const parts = line.match(/[a-z]+(?:'[a-z]+)?|[.。！？?!…]+|./giu) || [];
  for (const part of parts) {
    if (/^[a-z]/i.test(part)) n += 0.36;
    else if (/^[…]/.test(part)) n += 0.58;
    else if (/^[，、,:：；;]/.test(part)) n += 0.19;
    else if (/^[.。！？?!]/.test(part)) n += 0.27;
    else if (/\S/.test(part)) n += 0.226;
  }
  return Math.max(0.68, n);
}
export function suggest(s, kind = infer(s)) {
  const len = s.description?.length || 0;
  const [lead, body, tail] = {
    交代: [0.6, 2.3 + Math.min(3, len / 20), 0.7],
    对白: [0.45, 1.5, /[?？…]$/.test(s.dialogue) ? 1.1 : 0.8],
    动作: [0.38, 1.05 + Math.min(3.6, len / 16), 0.6],
    反应: [0.26, 1.16, 1.18],
    转场: [0.72, 2.65, 1.02],
  }[kind];
  return {
    kind,
    lead,
    tail,
    join: false,
    body:
      s.audio && s.voiceSeconds > 0
        ? s.voiceSeconds
        : s.dialogue
          ? tidy(Math.max(kind === "对白" ? 0 : body, estimate(s.dialogue)))
          : tidy(body),
  };
}
export function planOf(s) {
  if (s.motionPlan && Object.hasOwn(beats, s.motionPlan.kind)) return s.motionPlan;
  const plan = suggest(s);
  const lead = s.voiceLead || 0,
    tail = s.voiceTail || 0;
  return { ...plan, lead, tail, body: Math.max(0, s.duration - lead - tail) };
}
export function direct(s, input = suggest(s)) {
  const { kind, lead, body, tail, join } = input;
  if (
    ![lead, body, tail].every((x) => Number.isFinite(x) && x >= 0) ||
    !body ||
    lead + body + tail > 600 ||
    !Object.hasOwn(beats, kind)
  )
    throw new Error("请检查起势、表演和收势时长，合计需在 0 至 600 秒之间。");
  const duration = frame(lead + body + tail);
  const motionPlan = { kind, lead, body, tail, join: !!join };
  const [before, action, after] = beats[kind];
  const scene = s.description?.trim() || s.title || "";
  const basePrompt =
    s.motionPlan && s.prompt === s.generatedPrompt
      ? s.basePrompt || ""
      : s.prompt && s.prompt !== s.description
        ? s.prompt
        : "";
  const prompt = [
    basePrompt,
    scene,
    join ? "从上一镜末帧接续，保持空间方位、持物手和运动方向。" : "",
    "单一连续镜头，人物、服饰和背景稳定，无跳切。按秒表演，",
    lead ? "前" + tidy(lead) + "秒" + before + "。" : "",
    tidy(lead) + "至" + tidy(lead + body) + "秒" + action + "，按画面描述完成主体动作。",
    tail ? "最后" + tidy(tail) + "秒" + after + "，保持细微自然运动。" : "",
  ]
    .filter(Boolean)
    .join(" ");
  const hasLine = s.audio || s.dialogue;
  return {
    duration,
    motionPlan,
    prompt,
    generatedPrompt: prompt,
    basePrompt,
    voiceLead: hasLine ? lead : 0,
    voiceTail: hasLine ? tail : 0,
  };
}
// Do not discard a sound tail when the adopted recording is longer than the estimate.
export function recorded(s, seconds) {
  if (!s.motionPlan || !Number.isFinite(seconds) || seconds <= 0) return {};
  const plan = planOf(s);
  const body = plan.kind === "对白" ? seconds : Math.max(seconds, plan.body);
  if (plan.lead + body + plan.tail > 600) throw Error("配音超过单镜限制，请分句录制。");
  return { ...direct({ ...s, audio: true }, { ...plan, body }), voiceSeconds: seconds };
}
const entry = /^(.{1,12}?)[：:]\s*(.+)$/u;
const dialogue = /[“「『"]([^”」』"]+)[”」』"]/gu;
function parseLine(line) {
  const index = line.search(/[｜|]/);
  const matched = (index < 0 ? line : line.slice(index + 1).trim()).match(entry);
  if (
    matched &&
    !/[。！？，“”]/u.test(matched[1]) &&
    (index >= 0 ||
      (!/(?:说|问|道|喊|回答|提醒)$/.test(matched[1]) && !/[”」』"].+[“「『"]/.test(matched[2])))
  ) {
    const speaker = matched[1].trim();
    return [
      {
        description: (index < 0 ? "" : line.slice(0, index).trim()) || speaker + "开口说话。",
        speaker,
        dialogue: matched[2].replace(/^[“「『"](.+)[”」』"]$/u, "$1"),
      },
    ];
  }
  const result = [];
  let start = 0;
  for (const m of line.matchAll(dialogue)) {
    const visual = line.slice(start, m.index).trim();
    const subject = visual.match(
      /^([\u3400-\u9fff]{2,3}?)(?=抬起|皱眉|回头|接过|摇头|转身|点头|看着|望向|低头|握紧|走到|抽出|推开|淡笑|没回答)/u,
    )?.[1];
    const named = visual.match(
      /(?:^|[，。！？、\s])([\u3400-\u9fff]{2,4}?)(?:(?:低声|冷冷|淡淡|轻声|笑着|大声|忽然)?(?:说道|说|问道|问|道|喊道|喊|答道|提醒|笑道))[，。：:]?$/u,
    );
    const name = named?.[1];
    const speaker = /^(轻声|冷冷|淡淡|笑着|低声|大声|忽然|淡笑|继续|缓缓|小声|轻轻|咬牙)$/.test(
      name,
    )
      ? subject || ""
      : name || subject || "";
    result.push({ description: visual || "说话者停顿后开口。", speaker, dialogue: m[1] });
    start = m.index + m[0].length;
  }
  const tail = line.slice(start).trim();
  if (tail && !/^[。！？，、]+$/u.test(tail))
    result.push({ description: tail, speaker: "", dialogue: "" });
  return result;
}
export function breakdown(source) {
  const rows = [];
  let scene = "";
  for (const line of source
    .split(/\r?\n/)
    .map((x) => x.trim())
    .filter(Boolean)) {
    if (/^【[^】]+】$|^第[一二三四五六七八九十百零〇\d]+[章节集回].{0,20}$/u.test(line)) {
      scene = line.replace(/^【|】$/g, "");
      continue;
    }
    for (const row of parseLine(line)) {
      let desc = row.description;
      // Split prose only at clause boundaries, never inside quoted speech.
      while (desc.length > 54) {
        const stops = [...desc.slice(0, 54).matchAll(/[。；！？]/g)];
        const split = stops.at(-1)?.index ?? desc.lastIndexOf("，", 53);
        if (split < 10 || split >= desc.length - 1) break;
        rows.push({ description: desc.slice(0, split + 1), speaker: "", dialogue: "", scene });
        desc = desc.slice(split + 1).trim();
      }
      rows.push({ ...row, description: desc, scene });
    }
  }
  return rows.map((s) => {
    const plan = suggest(s);
    return plan.lead + plan.body + plan.tail > 600
      ? { ...s, tooLong: true, duration: plan.body }
      : { ...s, ...direct(s, plan) };
  });
}
export function shotList(p) {
  let f = 0;
  return {
    format: "jingxu-takes/1",
    name: p.name,
    ratio: p.ratio,
    fps: 24,
    shots: p.shots.map((s, i) => {
      const startFrame = f;
      f += s.duration * 24;
      return {
        index: i + 1,
        id: s.id,
        scene: s.scene,
        title: s.title,
        description: s.description,
        speaker: s.speaker,
        dialogue: s.dialogue,
        spoken:
          s.reading?.source === s.dialogue && s.reading.text?.trim()
            ? s.reading.text.trim()
            : forSpeech(s.dialogue, p.meta?.pronunciation),
        plan: planOf(s),
        startFrame: Math.round(startFrame),
        frames: Math.round(f) - Math.round(startFrame),
        voiceLead: s.voiceLead || 0,
        voiceTail: s.voiceTail || 0,
        prompt: s.prompt,
        hasImage: !!s.image,
        hasVideo: !!s.video,
        hasVoice: !!s.audio,
      };
    }),
  };
}
