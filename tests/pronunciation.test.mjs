import test from "node:test";
import assert from "node:assert/strict";
import { forSpeech } from "../src/pronunciation.mjs";

test("years, calendar dates and quantities have distinct readings", () => {
  assert.equal(forSpeech("2200年2月3号。"), "二二零零年二月三号。");
  assert.equal(forSpeech("2026 年 02 月 03 日"), "二零二六年二月三日");
  assert.equal(forSpeech("2年级，2点半上课。"), "二年级，两点半上课。");
  assert.equal(forSpeech("等了2年，排在第2位。"), "等了两年，排在第二位。");
  assert.equal(forSpeech("103 公里，10分钟，2小时。"), "一百零三公里，十分钟，两小时。");
});

test("identifiers preserve each digit, including leading zeroes", () => {
  assert.equal(forSpeech("一〇三，编号 103，代号为007。"), "一零三，编号一零三，代号为零零七。");
  assert.equal(
    forSpeech("尾号是03，电话12345678901。"),
    "尾号是零三，电话一二三四五六七八九零一。",
  );
  assert.equal(forSpeech("二〇〇一年，〇号。"), "二零零一年，〇号。");
});

test("numbers retain decimal precision and Chinese place values", () => {
  assert.equal(
    forSpeech("0.05，12.50 %，-3.2度，100％"),
    "零点零五，百分之十二点五零，负三点二度，百分之一百",
  );
  assert.equal(forSpeech("10、11、20、110、1,010"), "十、十一、二十、一百一十、一千零一十");
  assert.equal(forSpeech("10001和100000001"), "一万零一和一亿零一");
});

test("times are distinct from ratios and malformed clock values", () => {
  assert.equal(forSpeech("08:05，9：00，16:30:01。"), "八点零五分，九点整，十六点三十分零一秒。");
  assert.equal(
    forSpeech("０２：１５，１２．５％，A１０３。"),
    "两点十五分，百分之十二点五，A１０３。",
  );
  assert.equal(forSpeech("比分是12:10，2:1，24:77"), "比分是12:10，2:1，24:77");
});

test("do not guess readings for codes, dates or versions in unfamiliar formats", () => {
  const text = "A103、XR-12、v2.1.0、2026-02-03、1/3、12km、127.0.0.1";
  assert.equal(forSpeech(text), text);
});

test("strip quotation marks, keeping natural pauses, contractions and emphasis", () => {
  assert.equal(forSpeech(" ——「等一下 —— 你听！」。 "), "等一下，你听！");
  assert.equal(forSpeech("“别走！”——‘等等……’"), "别走！等等……");
  assert.equal(forSpeech("“Wait, don't!”"), "Wait, don't!");
  assert.equal(forSpeech("她说，——『好。』"), "她说，好。");
  assert.equal(forSpeech(null), "");
});

test("longest literal wins and output never triggers another dictionary rule", () => {
  const rules = Object.freeze([
    { from: "重", to: "仲" },
    { from: "重楼", to: "崇楼" },
    { from: "崇楼", to: "另一个词" },
    { from: "a+b", to: "甲乙" },
  ]);
  const line = Object.freeze({ subtitle: "“重楼”与崇楼，重和a+b。" });
  assert.equal(forSpeech(line.subtitle, rules), "崇楼与另一个词，仲和甲乙。");
  assert.equal(line.subtitle, "“重楼”与崇楼，重和a+b。");
  assert.equal(forSpeech(line.subtitle), "重楼与崇楼，重和a+b。");
});

test("empty or incomplete rules have no effect", () => {
  assert.equal(
    forSpeech("北风", [null, {}, { from: "", to: "风" }, { from: "北", to: "" }]),
    "北风",
  );
  assert.equal(forSpeech("北风", null), "北风");
});
