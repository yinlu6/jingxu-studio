"""Editable motion-comic captions. All cue times use seconds on the project timeline."""

import re
from bisect import bisect_right

FIELDS = ("id", "trim", "duration", "speaker", "dialogue", "video", "audio")
CLOCK = r"(\d{1,3}):(\d{2}):(\d{2})[,.](\d{3})"
WINDOW = re.compile(CLOCK + r"\s*-->\s*" + CLOCK + r"(?:[ \t].*)?$")
BREAKS = "，。！？、；：…,!?; "


def _time(parts):
    h, m, s, ms = map(int, parts)
    return h * 3600 + m * 60 + s + ms / 1000


def read_cues(srt):
    for block in re.split(r"\n[ \t]*\n+", srt.lstrip("\ufeff").replace("\r\n", "\n").strip()):
        lines = block.splitlines()
        if not lines:
            continue
        if lines[0].strip().isdigit():
            lines.pop(0)
        match = WINDOW.fullmatch(lines.pop(0).strip()) if lines else None
        if not match or not lines:
            raise ValueError("字幕格式不正确，请检查 SRT 时间码与台词")
        times = match.groups()
        start, end = _time(times[:4]), _time(times[4:])
        if end <= start:
            raise ValueError("字幕结束时间须晚于开始时间")
        yield start, end, "\n".join(lines).strip()


def split_words(text):
    """Use punctuation or explicit line breaks for short, single-line Chinese cues."""
    for line in text.splitlines():
        line = line.strip()
        while len(line) > 12:
            pos = next((k for k in range(12, 5, -1) if line[k - 1] in BREAKS), 12)
            if pos < len(line) and line[pos] in BREAKS:
                pos += 1
            if len(line) - pos < 3 and len(line) < 16:
                pos = (len(line) + 1) // 2
            yield line[:pos].strip()
            line = line[pos:].strip()
        if line:
            yield line


def split_time(start, end, lines):
    marks = [max(2, len(x)) for x in lines]
    total = sum(marks)
    position, previous = 0, start
    for mark, line in zip(marks, lines, strict=True):
        position += mark
        boundary = start + (end - start) * position / total
        if boundary > previous:
            yield previous, boundary, line
        previous = boundary


def episode_cues(p, authored):
    """Recover clip-local timecodes by immutable shot ID before applying the current cut."""
    indexes, original, ends = {}, {}, []
    if authored:
        t = 0
        records = authored.get("timing", [])
        for row in records:
            if not isinstance(row, list) or len(row) != len(FIELDS):
                raise ValueError("镜头字幕时间线不完整")
            sid = row[0]
            indexes[sid] = (t, dict(zip(FIELDS, row, strict=True)))
            original[sid] = []
            t += row[2]
            ends.append(t)
        if ends:
            for a, b, text in read_cues(authored.get("srt", "")):
                # The midpoint prevents millisecond rounding from assigning a cue to a prior shot.
                k = min(len(ends) - 1, bisect_right(ends, (a + b) * 0.5))
                sid = records[k][0]
                origin = indexes[sid][0]
                original[sid].append((a - origin, b - origin, text))

    t = 0
    for shot in p["shots"]:
        sid, duration = shot["id"], shot["duration"]
        lead, end = shot.get("voiceLead", 0), duration - shot.get("voiceTail", 0)
        line = shot["dialogue"].strip()
        base = indexes.get(sid, (0, {}))[1]
        cues = original.get(sid, [])
        if base and (
            shot["trim"] != base["trim"]
            or shot["video"] != base["video"]
            or shot["audio"] != base["audio"]
        ):
            cues = []
        if cues and (lead or end < duration):
            # Preserve relative pauses inside this shot without changing any other shot.
            origin, limit = cues[0][0], cues[-1][1]
            if limit > origin:
                scale = (end - lead) / (limit - origin)
                cues = [
                    (lead + (a - origin) * scale, lead + (b - origin) * scale, text)
                    for a, b, text in cues
                ]
        if line == base.get("dialogue", "").strip() and cues:
            # Unedited dialogue keeps sub-shot timing, including multiple distinct cues.
            for a, b, text in cues:
                if a < duration and b > 0:
                    yield t + max(a, 0), t + min(b, duration), text
        elif line:
            lines = list(split_words(line))
            if cues and len(cues) == len(lines) and cues[-1][1] <= duration + 0.001:
                for (a, b, _), caption in zip(cues, lines, strict=True):
                    yield t + max(a, 0), t + min(b, duration), caption
            else:
                a, b = (max(lead, cues[0][0]), min(cues[-1][1], end)) if cues else (lead, end)
                if b <= a:
                    a, b = lead, end
                yield from split_time(t + a, t + b, lines)
        t += duration


def _ass_clock(seconds):
    ticks = round(seconds * 100)
    return f"{ticks // 360000}:{ticks // 6000 % 60:02d}:{ticks // 100 % 60:02d}.{ticks % 100:02d}"


def clip_ass(cues, start, length, width, height):
    """Create a safe, local ASS track for just this shot, including any spanning cues."""
    lines = []
    anchor_x, anchor_y = width // 2, round(height * 0.805)
    # libass sizes in font-cell height. YaHei's CJK outlines fill about 75% of that cell.
    size = round(min(width, height) * 52 / 720)
    for a, b, text in cues:
        begin, end = max(0, a - start), min(length, b - start)
        if begin >= end:
            continue
        for v, w, line in split_time(begin, end, list(split_words(text))):
            if _ass_clock(v) == _ass_clock(w):
                continue
            plain = line.translate(str.maketrans({"\\": "＼", "{": "｛", "}": "｝"}))
            plain = "".join(ch for ch in plain if ord(ch) >= 32)
            lines.append(
                f"Dialogue: 0,{_ass_clock(v)},{_ass_clock(w)},Main,,0,0,0,,"
                f"{{\\an5\\pos({anchor_x},{anchor_y})}}{plain}\n"
            )
    if not lines:
        return ""
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.601

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Microsoft YaHei,{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H70000000,-1,0,0,0,100,100,1,0,1,3,2,5,34,34,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "".join(lines)
