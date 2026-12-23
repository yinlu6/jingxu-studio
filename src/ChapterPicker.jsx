import React, { useEffect, useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, FileText, X } from "lucide-react";
import { B } from "./shared";
import { encodings, readPart, scanBook, searchParts } from "./chapterText.mjs";

export default function ChapterPicker({ label, hasStory, onImport }) {
  const input = useRef(null);
  const [source, setSource] = useState(null);
  const [book, setBook] = useState(null);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);

  function choose(file, encoding = "") {
    setBook(null);
    setPreview(null);
    setProgress(0);
    setQuery("");
    setIndex(0);
    setError("");
    setSource(file ? { file, encoding } : null);
  }

  useEffect(() => {
    if (!source) return;
    const controller = new AbortController();
    scanBook(source.file, {
      signal: controller.signal,
      encoding: source.encoding,
      onProgress: setProgress,
    }).then(
      (result) => {
        if (!controller.signal.aborted) setBook(result);
      },
      (err) => {
        if (!controller.signal.aborted) setError(err.message);
      },
    );
    return () => controller.abort();
  }, [source]);

  const matches = useMemo(() => (book ? searchParts(book.parts, query) : []), [book, query]);
  const part = matches[index];
  useEffect(() => {
    if (!part) return;
    let live = true;
    readPart(book, part).then(
      (text) => {
        if (live) setPreview({ part, text });
      },
      (err) => {
        if (live) setPreview({ part, error: err.message });
      },
    );
    return () => {
      live = false;
    };
  }, [book, part]);

  const text = part && preview?.part === part ? preview.text : "";
  const offset = Math.max(0, index - 25);
  const unit = book?.chapters ? "章" : "段";
  async function apply(append) {
    if (!text || busy) return;
    setBusy(true);
    try {
      if (await onImport(text, append)) choose(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="between wrap">
        <h3>{label}</h3>
        <B icon={FileText} kind="lit" disabled={busy} onClick={() => input.current.click()}>
          {source ? "换文件" : "读取 TXT / MD"}
        </B>
        <input
          ref={input}
          type="file"
          aria-label="选择本机小说或剧本"
          hidden
          accept=".txt,.md,.markdown"
          onChange={(event) => {
            const file = event.target.files[0];
            if (file) choose(file);
            event.target.value = "";
          }}
        />
      </div>
      {source && (
        <div
          className="stack"
          style={{ gap: 10, borderLeft: "2px solid var(--accent)", paddingLeft: 12 }}
        >
          <div className="between">
            <strong className="grow" style={{ overflowWrap: "anywhere" }}>
              {source.file.name}
            </strong>
            <select
              aria-label="文本编码"
              disabled={busy}
              value={source.encoding}
              onChange={(event) => choose(source.file, event.target.value)}
            >
              <option value="">{book ? "自动 · " + book.encoding : "自动识别"}</option>
              {encodings.map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
            <B
              icon={X}
              kind="plain"
              aria-label="取消读取"
              disabled={busy}
              onClick={() => choose(null)}
            />
          </div>
          {error ? (
            <p role="alert">{error}</p>
          ) : !book ? (
            <p role="status">正在本机识别章节 · {progress}%</p>
          ) : (
            <>
              <small>
                {book.chapters
                  ? "识别到 " + book.parts.length.toLocaleString("zh-CN") + " 个章节标题"
                  : book.parts.length === 1
                    ? "未检测到章节标题，预览全文"
                    : "未检测到章节标题，已按段落分组"}
                {" · "}仅载入选中文字，保留现有分镜
              </small>
              {book.parts.length > 1 && (
                <>
                  <input
                    type="search"
                    aria-label="按编号或标题查找"
                    placeholder={book.chapters ? "输入章号或章名，如 1 或 第一章" : "输入段号"}
                    value={query}
                    disabled={busy}
                    onChange={(event) => {
                      setQuery(event.target.value);
                      setIndex(0);
                    }}
                  />
                  {matches.length === 0 ? (
                    <small role="status">没有匹配项，请清空搜索或换个关键词。</small>
                  ) : (
                    <div className="row">
                      <B
                        icon={ChevronLeft}
                        aria-label="上一项"
                        disabled={busy || !index}
                        onClick={() => setIndex(index - 1)}
                      />
                      <select
                        aria-label="选择章节"
                        className="grow"
                        value={index}
                        disabled={busy}
                        onChange={(e) => setIndex(Number(e.target.value))}
                      >
                        {matches.slice(offset, offset + 80).map((item, i) => (
                          <option key={item.start} value={offset + i}>
                            {item.title}
                          </option>
                        ))}
                      </select>
                      <small>
                        {index + 1} / {matches.length}
                      </small>
                      <B
                        icon={ChevronRight}
                        aria-label="下一项"
                        disabled={busy || index === matches.length - 1}
                        onClick={() => setIndex(index + 1)}
                      />
                    </div>
                  )}
                </>
              )}
              {part &&
                (preview?.part !== part ? (
                  <small role="status">正在读取…</small>
                ) : preview.error ? (
                  <p role="alert">{preview.error}</p>
                ) : (
                  <>
                    <textarea
                      key={part.start}
                      rows={5}
                      readOnly
                      aria-label="所选文本预览"
                      value={text}
                    />
                    <div className="between wrap">
                      <small>{text.length.toLocaleString("zh-CN")} 字符 · 载入后可编辑</small>
                      <div className="row wrap">
                        {hasStory && (
                          <B disabled={busy || !text.trim()} onClick={() => apply(true)}>
                            追加文字
                          </B>
                        )}
                        <B
                          kind="primary"
                          disabled={busy || !text.trim()}
                          onClick={() => apply(false)}
                        >
                          {book.parts.length === 1 && !book.chapters ? "载入剧本" : "载入此" + unit}
                        </B>
                      </div>
                    </div>
                    {text.includes("\uFFFD") && (
                      <small>有无法解码的字符，请核对预览或切换编码。</small>
                    )}
                  </>
                ))}
            </>
          )}
        </div>
      )}
    </>
  );
}
