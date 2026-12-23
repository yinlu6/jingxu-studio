// All offsets are byte offsets into the user's local File. The project gets only
// the text the user explicitly selects, never the File or the book index.
const blockSize = 512 * 1024;
const headingBytes = 512;
const maxSelection = 3_000_000;

export const encodings = ["UTF-8", "GB18030", "UTF-16LE", "UTF-16BE"];

function detect(bytes) {
  const [a, b, c] = bytes;
  if (a === 255 && b === 254) return "UTF-16LE";
  if (a === 254 && b === 255) return "UTF-16BE";
  if (a === 239 && b === 187 && c === 191) return "UTF-8";
  // For BOM-less UTF-16, look for aligned newlines, chapter headings and spaces.
  const hints = [0, 0];
  for (let i = 0; i + 1 < bytes.length; i += 2) {
    for (const side of [0, 1]) {
      const lo = bytes[i + side],
        hi = bytes[i + 1 - side];
      if (
        (hi === 0 && (lo === 10 || lo === 13 || lo === 32)) ||
        (hi === 0x7b && lo === 0x2c) ||
        (hi === 0x7a && lo === 0xe0)
      )
        hints[side]++;
    }
  }
  if (hints[0] >= 2 && hints[0] > hints[1] * 3) return "UTF-16LE";
  if (hints[1] >= 2 && hints[1] > hints[0] * 3) return "UTF-16BE";
  try {
    // This is a sample, so a trailing partial character is permitted.
    new TextDecoder("utf-8", { fatal: true }).decode(bytes, { stream: true });
    return "UTF-8";
  } catch {
    return "GB18030";
  }
}

function ordinal(raw) {
  const digits = {
    零: 0,
    〇: 0,
    一: 1,
    二: 2,
    两: 2,
    三: 3,
    四: 4,
    五: 5,
    六: 6,
    七: 7,
    八: 8,
    九: 9,
  };
  const units = { 十: 10, 百: 100, 千: 1000, 万: 10000 };
  let big = 0,
    small = 0,
    num = 0;
  for (const ch of raw.normalize("NFKC").replace(/\s/g, "")) {
    if (ch === "万") {
      big += (small + num || 1) * 10000;
      small = num = 0;
    } else if (units[ch]) {
      small += (num || 1) * units[ch];
      num = 0;
    } else num = 10 * num + (digits[ch] ?? Number(ch));
  }
  return big + small + num;
}

function heading(row) {
  // A short standalone heading, not an inline mention of a chapter or a sentence.
  const title = row.trim().replace(/^#{1,6}\s+/, "");
  if (title.length > 72 || /[。；;“”\u0000-\u0008]/.test(title)) return;
  const match =
    /^(?:第\s*([0-9０-９一二两三四五六七八九十百千万零〇]{1,15})\s*[章节回話话集]|chapter\s+(\d+)\b)/i.exec(
      title,
    );
  if (match) return { title, number: ordinal(match[1] || match[2]), indented: /^\s/.test(row) };
}

export async function scanBook(file, { encoding, signal, onProgress } = {}) {
  if (!file.size) throw Error("文件为空，请换一份文本。");
  const first = new Uint8Array(await file.slice(0, 65536).arrayBuffer());
  if (!encoding) encoding = detect(first);
  const decoder = new TextDecoder(encoding);
  const width = encoding.startsWith("UTF-16") ? 2 : 1;
  const high = encoding === "UTF-16BE" ? 0 : 1;
  const low = width === 1 ? 0 : 1 - high;
  const headings = [],
    sections = [0];
  let start = 0;
  function possibleHeading(bytes, pos, end) {
    if (width === 2) return true;
    // Avoid decoding every line of prose in a long book. Skip common ASCII
    // and full-width indentation before checking the first byte of a heading.
    while (pos < end) {
      const b = bytes[pos];
      if (b === 32 || b === 9) pos++;
      else if (encoding === "GB18030" && b === 0xa1 && bytes[pos + 1] === 0xa1) pos += 2;
      else if (
        encoding === "UTF-8" &&
        b === 0xe3 &&
        bytes[pos + 1] === 0x80 &&
        bytes[pos + 2] === 0x80
      )
        pos += 3;
      else
        return (
          b === 35 ||
          b === 67 ||
          b === 99 ||
          b === 0xef ||
          b === (encoding === "GB18030" ? 0xb5 : 0xe7)
        );
    }
    return false;
  }
  // Keep one short overlap for headings spanning a block boundary. LF and CR
  // cannot occur inside a multibyte GB18030/UTF-8 character. UTF-16 needs alignment.
  for (let pos = 0; pos < file.size; pos += blockSize) {
    signal?.throwIfAborted();
    const offset = Math.max(0, pos - headingBytes);
    const bytes = new Uint8Array(await file.slice(offset, pos + blockSize).arrayBuffer());
    signal?.throwIfAborted();
    function endLine(end) {
      if (
        end > start &&
        end - start <= headingBytes &&
        possibleHeading(bytes, start - offset, end - offset)
      ) {
        const row = decoder.decode(bytes.subarray(start - offset, end - offset));
        const match = heading(row);
        if (match) headings.push({ ...match, start });
      }
      start = end + width;
      if (start < file.size && start - sections.at(-1) >= 24000) sections.push(start);
    }
    for (let i = pos - offset; i + width <= bytes.length; i += width) {
      const char = bytes[i + low];
      if ((char === 10 || char === 13) && (width === 1 || bytes[i + high] === 0))
        endLine(offset + i);
    }
    if (pos + blockSize >= file.size && start < file.size) endLine(file.size);
    onProgress?.(Math.min(100, Math.floor((100 * (pos + blockSize)) / file.size)));
  }
  signal?.throwIfAborted();
  // In books with consistently left-aligned titles, indented body paragraphs
  // like “第五章奉上” are not chapter breaks. All-indented books are supported.
  const left = headings.filter((x) => !x.indented);
  let parts = left.length >= 3 && left.length >= headings.length * 0.8 ? left : headings;
  const chapters = parts.length > 0;
  if (!chapters) {
    if (file.size < 160000) sections.length = 1;
    parts = sections.map((start, i) => ({
      start,
      number: i + 1,
      title: sections.length === 1 ? "单篇文本" : "文本段 " + (i + 1),
    }));
  }
  parts.forEach((part, i) => {
    part.index = i;
    part.end = parts[i + 1]?.start ?? file.size;
  });
  return { encoding, chapters, parts, file };
}

export async function readPart(book, part) {
  if (part.end - part.start > maxSelection)
    throw Error("这一段过长，请检查编码或先按段落拆分文件。");
  const bytes = await book.file.slice(part.start, part.end).arrayBuffer();
  const text = new TextDecoder(book.encoding).decode(bytes).replace(/\r\n?/g, "\n");
  // Preserve indentation throughout the body and remove only empty boundary lines.
  return text.replace(/^(?:[ \t　]*\n)+/, "").trimEnd();
}

export function searchParts(parts, input) {
  const key = input.trim().normalize("NFKC");
  if (!key) return parts;
  if (/^\d+$/.test(key)) return parts.filter((part) => part.number === Number(key));
  return parts.filter((part) => part.title.toLowerCase().includes(key.toLowerCase()));
}
