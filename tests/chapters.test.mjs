import test from "node:test";
import assert from "node:assert/strict";
import { scanBook, readPart, searchParts } from "../src/chapterText.mjs";

const text = "前言\r\n## 第一章 开始\r\n　　开场。\n他回看第二章。\r第二章 结束\r\n下一幕。\n";
for (const encoding of ["UTF-8", "UTF-16LE", "UTF-16BE"]) {
  for (const bom of [true, false]) {
    test(encoding + " with BOM " + bom, async () => {
      const bytes = Buffer.from(
        (bom ? "\ufeff" : "") + text,
        encoding === "UTF-8" ? "utf8" : "utf16le",
      );
      if (encoding === "UTF-16BE") bytes.swap16();
      const book = await scanBook(new Blob([bytes]));
      assert.equal(book.encoding, encoding);
      assert.deepEqual(
        book.parts.map((x) => x.number),
        [1, 2],
      );
      assert.equal(
        await readPart(book, book.parts[0]),
        "## 第一章 开始\n　　开场。\n他回看第二章。",
      );
      assert.equal(await readPart(book, book.parts[1]), "第二章 结束\n下一幕。");
    });
  }
}

test("GB18030 with Chinese chapter headings", async () => {
  const bytes = Buffer.from("b5dad2bbd5c20d0a41a1a30d0ab5dab6fed5c20a42", "hex");
  const book = await scanBook(new Blob([bytes]));
  assert.equal(book.encoding, "GB18030");
  assert.equal(await readPart(book, book.parts[0]), "第一章\nA。");
  assert.equal(await readPart(book, book.parts[1]), "第二章\nB");
});

test("titles across chunk boundaries, indented prose and duplicate numbers", async () => {
  const raw =
    "x".repeat(512 * 1024 - 5) +
    "\n第一章风\n　　第五章奉上，谢谢。\n" +
    "第二章雨\n　　第九章后来更新\n第二章雨续\n第３章雷\n第五千两百零八章终";
  const book = await scanBook(new Blob([raw]));
  assert.deepEqual(
    book.parts.map((x) => x.number),
    [1, 2, 2, 3, 5208],
  );
  assert.equal(await readPart(book, book.parts[0]), "第一章风\n　　第五章奉上，谢谢。");
  assert.equal(searchParts(book.parts, "２").length, 2);
  assert.equal(searchParts(book.parts, "雨续")[0].index, 2);
  assert.equal(searchParts(book.parts, "4").length, 0);
});

test("unheaded text uses a local excerpt and never silently truncates a long line", async () => {
  const book = await scanBook(new Blob(["给你。\n".repeat(120000)]));
  assert.equal(book.chapters, false);
  assert.ok(book.parts.length > 1);
  assert.ok((await readPart(book, book.parts[0])).length < 24000);
  const long = await scanBook(new Blob(["x".repeat(3000001)]));
  await assert.rejects(readPart(long, long.parts[0]), /过长/);
});

test("empty files and cancelled reads", async () => {
  await assert.rejects(scanBook(new Blob([])), /文件为空/);
  await assert.rejects(scanBook(new Blob([text]), { signal: AbortSignal.abort() }), {
    name: "AbortError",
  });
});
