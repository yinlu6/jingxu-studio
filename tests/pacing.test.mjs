import test from "node:test";
import assert from "node:assert/strict";
import { breakdown, direct, planOf, recorded, shotList, suggest } from "../src/pacing.mjs";

test("mixed script and prose preserve speakers and quoted pauses", () => {
  const rows = breakdown(
    "【站台】\n小雨抬起头，轻声说道：“等一下。你还在吗？”\n他跨下台阶。\n他回头。｜阿明：我在。",
  );
  assert.equal(rows.length, 3);
  assert.equal(rows[0].speaker, "小雨");
  assert.equal(rows[0].dialogue, "等一下。你还在吗？");
  assert.equal(rows[1].motionPlan.kind, "动作");
  assert.equal(rows[2].scene, "站台");
  assert.equal(rows[2].speaker, "阿明");
  assert.notEqual(rows[0].duration, rows[2].duration);
  assert(rows[0].motionPlan.tail > rows[2].motionPlan.tail);
});
test("headings and empty paragraphs do not create shots", () => {
  assert.deepEqual(breakdown("第一章 来客\n【雨后】\n "), []);
  assert.equal(breakdown("他问：“谁？”她说：“我。”").length, 2);
  assert.equal(breakdown("【清晨】\n她愣住了。")[0].motionPlan.kind, "反应");
  assert.equal(breakdown("小明：“好。”")[0].dialogue, "好。");
});
test("importing speech uses its measured length and does not stretch it", () => {
  const [s] = breakdown("她抬头。｜小雨：嗯。");
  const data = recorded(s, 5.013);
  assert.equal(data.voiceLead, 0.45);
  assert.equal(data.voiceTail, 0.8);
  assert.equal(data.duration * 24, 151);
  assert.equal(data.motionPlan.body, 5.013);
  assert.match(data.prompt, /自然说话/);
  assert.deepEqual(recorded({ ...s, motionPlan: null }, 4), {});
  assert.throws(() => recorded(s, 600));
});
test("changing pacing is idempotent and preserves authored prompt", () => {
  const s = { description: "提起行李", prompt: "光从左边照过来", dialogue: "" };
  const plan = { ...suggest(s), join: true, kind: "动作" };
  const a = direct(s, plan);
  assert.match(a.prompt, /上一镜末帧/);
  assert.match(a.prompt, /光从左边/);
  assert.equal(a.voiceLead, 0);
  assert.deepEqual(a, direct({ ...s, ...a }, plan));
  for (const body of [0, Infinity, -1, NaN, 601]) assert.throws(() => direct(s, { ...plan, body }));
  assert.equal(planOf({ duration: 2 }).body, 2);
});
test("a portable shot list contains no media blobs, original text stays available", () => {
  const shots = breakdown("【雨】\n转身，握紧雨伞。\n雨停了。｜阿明：代号103。");
  shots[0].video = "blob:local-only";
  const list = shotList({ name: "夜", shots });
  assert.equal(list.shots[0].frames, list.shots[1].startFrame);
  assert.equal(list.shots[1].spoken, "代号一零三。");
  assert.equal(list.shots[1].dialogue, "代号103。");
  assert(!JSON.stringify(list).includes("local-only"));
});
