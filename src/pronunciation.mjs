// Produce a separate spoken line. Never rewrite the source subtitle or the project dictionary.
const digits = "零一二三四五六七八九";
const spell = (s) => s.replace(/\d/g, (d) => digits[d]);
const units = [
  [1e8, "亿"],
  [1e4, "万"],
  [1000, "千"],
  [100, "百"],
  [10, "十"],
];

function cardinal(n) {
  if (n < 10) return digits[n];
  const [k, unit] = units.find(([k]) => n >= k);
  const rest = n % k;
  return (
    cardinal(Math.floor(n / k)) + unit + (rest ? (rest < k / 10 ? "零" : "") + cardinal(rest) : "")
  );
}

// Keep 一十 inside 一百一十. Only the initial 一 in 十六 is silent.
const count = (s) => cardinal(Number(s)).replace(/^一十/, "十");
const identifier = /(?:编号|代号|序列号|尾号|号码|电话|密码|验证码|房号|呼号)(?:是|为)?[：:]?\s*$/;
const measure =
  /^(?:公里|千米|厘米|米|公斤|千克|斤|秒|分钟|小时|天|年(?!级)|周|个|只|辆|名|人|岁|次|层|份|本|位|百|千|万|亿|点(?!\d)|点(?=\d{1,2}分))/;

function clock(value) {
  const [hour, minute, second] = value.split(/[:：]/);
  if (+hour > 23 || +minute > 59 || +second > 59) return value;
  const part = (s) => (s[0] === "0" && s !== "00" ? "零" : "") + count(s);
  const start = (+hour === 2 ? "两" : count(hour)) + "点";
  if (minute === "00" && !second) return start + "整";
  return start + part(minute) + "分" + (second ? part(second) + "秒" : "");
}

function number(raw, index, text) {
  const left = text.slice(Math.max(0, index - 16), index);
  const right = text.slice(index + raw.length, index + raw.length + 10);
  // Leave version strings, model names, paths, ratios and unsupported dates intact.
  if (/[A-Za-z_/.]$/.test(left) || /^[A-Za-z_/]/.test(right)) return raw;
  const value = raw.normalize("NFKC");
  if (/^\d{1,2}[:：]\d\d(?:[:：]\d\d)?$/.test(value)) {
    return /(?:比分|比例|比值)(?:为|是)?\s*$/.test(left) ? value : clock(value);
  }
  const match = /^(-?)(\d+|\d{1,3}(?:,\d{3})+)(?:\.(\d+))?([ \t]*[%％])?$/.exec(value);
  if (!match) return raw;
  const [, minus, whole, fraction, percent] = match;
  const integer = whole.replaceAll(",", "");
  if (identifier.test(left) || (/^\d{4}$/.test(value) && /^年/.test(right))) return spell(value);
  if (integer.length > 12) return value;
  if (/^0\d/.test(integer) && !/^[月日号]/.test(right)) return spell(value);
  const pair = value === "2" && !/第\s*$/.test(left) && measure.test(right);
  return (
    (minus ? "负" : "") +
    (percent ? "百分之" : "") +
    (pair ? "两" : count(integer)) +
    (fraction ? "点" + spell(fraction) : "")
  );
}

function lexicon(text, rules) {
  if (!Array.isArray(rules) || !rules.length) return text;
  const words = rules
    .filter(
      (r) =>
        typeof r?.from === "string" && r.from.trim() && typeof r.to === "string" && r.to.trim(),
    )
    .sort((a, b) => b.from.length - a.from.length);
  let result = "";
  // Walk the input once. Literal matches only, and never revisit replacement text.
  for (let i = 0; i < text.length;) {
    const word = words.find((r) => text.startsWith(r.from, i));
    result += word ? word.to : text[i];
    i += word ? word.from.length : 1;
  }
  return result;
}

export function forSpeech(text, rules = []) {
  return lexicon(String(text ?? ""), rules)
    .replace(/[“”‘’「」『』"＂]|(?<![A-Za-z])'|'(?![A-Za-z])/g, "")
    .replace(/(?<=[零一二三四五六七八九〇])〇|〇(?=[零一二三四五六七八九〇])/g, "零")
    .replace(/[ \t]*(?:[—―]+|-{2,})[ \t]*/g, "，")
    .replace(
      /(?<=(?:编号|代号|号码|尾号|电话|密码|验证码|房号|呼号)[是为：:]?)[ \t]+(?=[\d０-９])/g,
      "",
    )
    .replace(/(?<=[\d０-９])[ \t]+(?=公里|千米|厘米|米|公斤|千克|斤|秒|分钟|小时|年|月|日|号)/g, "")
    .replace(/(?<=[\d０-９][年月])[ \t]+(?=[\d０-９]{1,2}[月日号])/g, "")
    .replace(/-?[\d０-９]+(?:[.．:：,\/-][\d０-９]+)*(?:[ \t]*[%％])?/g, number)
    .replace(/(?<=[，。？！?!、：；…])，+|，+(?=[。？！?!、：；…])|(?<=[。？！?!…])。/g, "")
    .trim()
    .replace(/^，+|，+$/g, "");
}
