import json
import subprocess
from math import cos, exp, sin
from pathlib import Path

import cv2
import imageio_ffmpeg
import moderngl as gl
import numpy as np
from workspace import select_workspace

ROOT, selected = select_workspace(allow_selection=True)
shots = json.loads((ROOT / "episode.json").read_text(encoding="utf-8-sig"))["shots"]
(ROOT / "scenes").mkdir(exist_ok=True)

FF = imageio_ffmpeg.get_ffmpeg_exe()
D = Path(__file__).resolve().parent
W, H = 720, 1280
V = """#version 330
out vec2 uv;
void main(){
 vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
 uv=p;
 gl_Position=vec4(p*2.-1.,0.,1.);
}"""
C = gl.create_standalone_context()
print(C.info["GL_RENDERER"], flush=True)
fbo = C.simple_framebuffer((W, H), components=4, dtype="f1")
fbo.use()
P = C.program(vertex_shader=V, fragment_shader=(D / "lens.frag").read_text())
quad = C.vertex_array(P, [])
A = C.program(
    vertex_shader=(D / "ash.vert").read_text(), fragment_shader=(D / "ash.frag").read_text()
)
buf = C.buffer(np.random.default_rng(32).random((985, 4), dtype=np.float32).tobytes())
ash = C.vertex_array(A, [(buf, "4f", "seed")])
C.enable(gl.PROGRAM_POINT_SIZE)
C.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
tiles = {}


def tile(name, i):
    if name not in tiles:
        frame = cv2.imdecode(np.fromfile("images/" + name + ".png", np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError(f"原画无法解码 images/{name}.png")
        h, w = frame.shape[:2]
        tex = C.texture((w, h), 3, frame.tobytes(), alignment=1)
        tex.filter = (gl.LINEAR, gl.LINEAR)
        tex.repeat_x = False
        tex.repeat_y = False
        nx, ny = (
            (2, 1)
            if name in ["lu", "lu2", "side"]
            else (
                (3, 2)
                if name in "cut charge clash vine blink rush warn stride panic camp".split()
                else (2, 2)
            )
        )
        tiles[name] = (tex, nx, ny, w, h)
    tex, nx, ny, w, h = tiles[name]
    tex.use()
    P["uvstep"].value = 1 / w, 1 / h
    P["cell"].value = ((i - 1) % nx / nx, (i - 1) // nx / ny, 1 / nx, 1 / ny)
    return w * ny / (h * nx)


def ease(x):
    x = max(0, min(x, 1))
    return x * x * (3 - 2 * x)


# These are focal points in the painted camera field. Coordinates outside safe crops are clamped below.
tracks = {
    "wilderness1": (0.52, 0.49, 1.04, 0.47, 0.43, 1.31),
    "wilderness2": (0.49, 0.54, 1.05, 0.55, 0.45, 1.56),
    "wilderness3": (0.47, 0.51, 1.1, 0.52, 0.49, 1.02),
    "wilderness4": (0.405, 0.54, 1.15, 0.38, 0.46, 1.05),
    "rest1": (0.5, 0.495, 1.04, 0.65, 0.42, 1.34),
    "rest2": (0.46, 0.48, 1.18, 0.52, 0.45, 1.05),
    "rest3": (0.52, 0.58, 1.08, 0.54, 0.42, 1.21),
    "rest4": (0.53, 0.50, 1.02, 0.52, 0.41, 1.17),
    "eve1": (0.49, 0.52, 1.04, 0.50, 0.485, 1.08),
    "eve2": (0.35, 0.46, 1, 0.64, 0.65, 1.56),
    "eve3": (0.51, 0.46, 1.06, 0.59, 0.64, 1.54),
    "eve4": (0.47, 0.50, 1.01, 0.48, 0.47, 1.41),
    "watch1": (0.46, 0.42, 1.33, 0.50, 0.50, 1.06),
    "watch2": (0.46, 0.44, 1.27, 0.55, 0.49, 1.05),
    "watch3": (0.388, 0.52, 1.12, 0.536, 0.49, 1.04),
    "watch4": (0.50, 0.5, 1.05, 0.58, 0.41, 1.33),
    "day2": (0.59, 0.43, 1.23, 0.55, 0.47, 1.07),
    "day3": (0.57, 0.45, 1.1, 0.66, 0.32, 1.42),
    "day4": (0.52, 0.51, 1.05, 0.58, 0.43, 1.18),
    "monsters1": (0.47, 0.5, 1.02, 0.51, 0.59, 1.31),
    "monsters2": (0.545, 0.54, 1.28, 0.54, 0.495, 1.04),
    "monsters4": (0.435, 0.58, 1.26, 0.49, 0.52, 1.06),
    "saint2": (0.51, 0.43, 1.38, 0.49, 0.47, 1.04),
    "saint3": (0.48, 0.47, 1.03, 0.58, 0.55, 1.25),
    "saint4": (0.65, 0.43, 1.57, 0.61, 0.54, 1.25),
    "conflict1": (0.29, 0.52, 1.08, 0.73, 0.49, 1.12),
    "conflict2": (0.55, 0.47, 1.14, 0.52, 0.40, 1.32),
    "conflict3": (0.455, 0.47, 1.03, 0.56, 0.46, 1.06),
    "conflict4": (0.51, 0.46, 1.18, 0.5, 0.51, 1.05),
    "finish1": (0.49, 0.42, 1.15, 0.48, 0.49, 1.06),
    "finish2": (0.60, 0.51, 1.06, 0.335, 0.45, 1.14),
    "finish3": (0.49, 0.47, 1.04, 0.405, 0.37, 1.32),
    "finish4": (0.53, 0.44, 1.05, 0.595, 0.375, 1.415),
    "lu1": (0.55, 0.39, 1.34, 0.50, 0.48, 1.035),
    "lu21": (0.5, 0.49, 1.045, 0.585, 0.31, 1.40),
    "lu22": (0.47, 0.58, 1.14, 0.51, 0.45, 1.36),
    "side2": (0.49, 0.39, 1.2, 0.51, 0.407, 1.33),
    "side1": (0.54, 0.33, 1.28, 0.52, 0.47, 1.09),
}
fast = {4, 5, 6, 20, 21, 28, 29}


def sample(s, n):
    num = int(s["id"])
    total = s["frames"]
    u = n / max(1, total - 1)
    f = n
    for cell in s["art"]:
        name, index, dur = cell
        if f < dur:
            break
        f -= dur
    else:
        raise ValueError("镜头缺少对应画格")
    key = name + str(index)
    v = f / max(dur - 1, 1)
    aspect = tile(name, index)
    z = 0.26 * v + 0.74 * ease(v)
    aa, bb, cc, xx, yy, zz = tracks.get(key, (0.5, 0.49, 1.035, 0.52, 0.458, 1.137))
    x = aa + (xx - aa) * z
    y = bb + (yy - bb) * z
    zoom = cc + (zz - cc) * z
    t = (s["start"] + n) / 24
    angle = 0.0
    speed = flash = slash = dx = 0.0
    heat = 0.0
    haze = 0.06
    gain = 1.0
    energy = 0.0
    age = -1
    bx, by = 0.5, 0.7
    fx = s["fx"]
    if num in range(3, 17) or num >= 23:
        heat = 0.73
    if fx in ["haze", "dust", "quake", "dawn"]:
        haze = 0.215
    if fx == "nova":
        heat = 1.0
    if fx == "space" and index == 4:
        heat = 0
        haze = 0
    if num in [3, 4, 5, 6, 20, 21, 28, 29] and dur < 18:
        zoom = 1.045 + 0.055 * v
        x = 0.5
        y = 0.493
    # Controlled camera moves across successive keys
    if num in (14, 15) and name == "camp":
        zoom = 1.017 + 0.047 * u
        y = 0.528
    if name == "stride":
        zoom = 1.03 + 0.075 * u
        x = 0.5
        y = 0.5
    if num == 1:
        if n < 7:
            gain = 0.69 + 0.31 * ease(n / 6)
        if n >= 80:
            angle = 0.012 * sin(17 * n)
            zoom = 1.2 + 0.17 * v
            y = 0.66
    if num == 2:
        flash = 0.32 * exp(-n * 0.38)
    if num == 3 and n > 11:
        speed = 0.65
    if num in (4, 5, 6, 29):
        speed = 0.42 + 0.22 * sin(n * 0.8)
        angle = 0.017 * sin(n * 0.75)
        if num == 4 and n > 24:
            flash = 0.23 * exp(-abs(n - 26) * 0.66)
        if num == 5 and index in (3, 4):
            y = 0.37
            zoom = 1.04
        if num == 6:
            age = (n - 8) / 24
            energy = 1
            bx = 0.5
            by = 0.61
            flash = 0.81 * exp(-abs(n - 9) * 1.1)
            slash = 1.66 * exp(-abs(n - 9) * 0.46)
            if n >= 16:
                speed = 0.04
        if num == 29:
            dx = 0.83 * exp(-abs(n - 11) * 0.39)
            speed *= 0.34
            flash = 0.38 * exp(-abs(n - 19) * 0.8)
            age = n / 24
            energy = 1.3
            bx = 0.29
            by = 0.68
    if num == 11:
        speed = 0.43 * ease(u)
        slash = 0.9 * exp(-abs(n - 25) * 0.79)
        gain *= 1 - 0.76 * ease((n - 25) / 3)
    if num == 12 and n >= 31:
        flash = 0.43 * exp(-(n - 31) * 0.29)
    if num == 13:
        x = 0.48
        y = 0.29 + 0.21 * ease(u)
        zoom = 1.47 - 0.425 * u
    if num == 16:
        age = (n - 13) / 24
        energy = 0.99
        bx = 0.56
        by = 0.31
        flash = 0.53 * exp(-abs(n - 13) * 0.73)
        speed = 0.56 if n < 21 else 0.0
        gain *= 1 - 0.73 * ease((u - 0.81) / 0.19)
    if num == 17:
        flash = 0.32 * exp(-n * 0.23)
    if num in [20, 21]:
        age = (n - (10 if num == 20 else 23)) / 24
        energy = 1.4
        by = 0.77
        haze = 0.27
        angle = 0.021 * sin(n * 7.9) * (0.54 + 0.4 * sin(n * 0.3))
        speed = 0.36 + sin(n * 0.6) * 0.18
        flash = 0.22 * exp(-abs(n - 12) * 0.61) if num == 20 else 0.0
    if num == 25:
        flash = 0.36 * exp(-min(n, abs(n - 40)) * 0.28)
        if n >= 39:
            angle = 0.021 * sin(n * 4.2) * exp(-(n - 39) / 18)
    if num == 26 and index == 4:
        y = 0.41
    if num == 28:
        zoom = 1.26 - 0.1 * u
        x = 0.55
        y = 0.393
    if num == 30 and n >= 8:
        zoom = 1.19 + 0.08 * u
        x = 0.465
        y = 0.36
    if num == 31 and name == "rush":
        zoom = 1.065 + 0.08 * u
        x = 0.52
        y = 0.42
    if num == 32 and name == "blink":
        zoom = 1.27 - 0.05 * u
        x = 0.45
        y = 0.38
    if num == 34 and name == "warn":
        zoom = 1.09 + 0.048 * u
        x = 0.555
        y = 0.45
    if num == 35:
        gain *= 1 - 0.75 * ease((u - 0.8) / 0.21)
    if num == 36:
        zoom = 1.08 + u * 0.24
        y = 0.5 - 0.14 * u
        gain = 0.33 * (1 - ease((u - 0.7) / 0.30))
        heat = 0
    # View gate; no stretching and no cels bleeding into one another
    sx = min(1, 0.5625 / aspect) / zoom * 0.975
    sy = min(1, aspect / 0.5625) / zoom * 0.975
    vib = 0.0017
    if num in [20, 21] or num == 6 and n in range(8, 17):
        vib = 0.014
    x += vib * sin(t * 67.1)
    y += vib * 0.79 * cos(52.31 * t)
    x = max(0.012 + sx / 2, min(0.988 - sx / 2, x))
    y = max(0.012 + sy / 2, min(0.988 - sy / 2, y))
    P["lens"].value = x, y, sx, sy
    P["action"].value = angle, speed, slash, flash
    P["sky"].value = heat, haze, t, gain
    light = (0.21, 0.87, 0.06 * heat, dx)
    if key == "rest2":
        light = (0.655, 0.36, 0.28 + 0.27 * sin(n * 1.54), 0.0)
    if key == "rest1":
        light = (0.84, 0.38, 0.39 * exp(-abs(f - 49) * 0.12), 0.0)
    if key == "saint2":
        light = (0.51, 0.19, 0.29 + 0.15 * sin(n * 0.39), 0.0)
    if key == "saint3":
        light = (0.39 + 0.21 * sin(n * 0.3), 0.34, 0.31 + 0.16 * sin(n * 0.75), 0.0)
    if key == "wilderness4":
        light = (0.4, 0.32, 0.16, 0.0)
    P["light"].value = light
    C.disable(gl.BLEND)
    quad.render(mode=gl.TRIANGLES, vertices=3)
    ember = heat > 0.1 and not fx == "haze"
    intensity = (1.07 if ember else 0.46) * min(1.0, gain * 2)
    vel = 1.45 if num in fast or fx == "quake" else 0.52
    A["wind"].value = t, vel if ember else 0.23, 0.39 * vel, intensity
    A["cam"].value = angle, (x - 0.5) * 2, (y - 0.5) * 2, zoom * 0.36 - 0.42
    A["burst"].value = age, energy, bx, by
    C.enable(gl.BLEND | gl.PROGRAM_POINT_SIZE)
    ash.render(mode=gl.POINTS)
    return fbo.read(components=4, alignment=1)


def typography(s):
    i = int(s["id"])
    text = []
    if i == 2:
        text = [
            (358, 227, 88, "STXingkai", "踏  星", 1),
            (356, 313, 33, "Microsoft YaHei", "第 一 集   ·   陆 隐", 0),
            (357, 930, 31, "Microsoft YaHei", "前 一 日   /   黄 昏", 0),
        ]
    if i == 9:
        text = [
            (161, 826, 75, "STXingkai", "陆 隐", 1),
            (185, 893, 29, "Microsoft YaHei", "进化者    103", 0),
        ]
    if i == 12:
        text = [(357, 168, 30, "Microsoft YaHei", "2200.02.03    /    海王星", 0)]
    if i == 17:
        text = [(364, 151, 30, "Microsoft YaHei", "次 日    /    前 往 金 陵", 0)]
    if i == 25:
        text = [(361, 860, 43, "Microsoft YaHei", "光圣   ·   刘少歌", 0)]
    if i == 27:
        text = [(135, 826, 64, "STXingkai", "张 桐", 1)]
    if i == 36:
        text = [
            (360, 495, 175, "STXingkai", "踏 星", 1),
            (360, 660, 38, "Microsoft YaHei", "第 一 集   ·   陆 隐", 0),
            (361, 842, 32, "Microsoft YaHei", "未  完  待  续", 1),
            (360, 1110, 23, "Microsoft YaHei", "原著  随散飘风     /     镜序动态漫", 0),
        ]
    if not text:
        return []
    data = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: T,Microsoft YaHei,38,&H00FFFFFF,&H000000FF,&H6020180C,&H90000000,-1,0,0,0,100,100,1,0,1,1.2,2,5,15,15,10,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    for x, y, size, font, subtitle, gold in text:
        c = "&HA1DEFF&" if gold else "&HF3F9FF&"
        endtime = (s["frames"] - 2) / 24
        if i == 12:
            endtime = 3.56
        if i == 25:
            endtime = 1.6
        if i == 27:
            endtime = 1.58
        data += (
            rf"Dialogue: 0,0:00:00.05,0:00:{endtime:05.2f},T,,0,0,0,,{{\pos({x},{y})\fad(180,240)\fn{font}\fs{size}\1c{c}\blur0.2}}{subtitle}"
            + "\n"
        )
    path = "scenes/" + s["id"] + ".ass"
    Path(path).write_text(data, "utf-8-sig")
    return ["-vf", "ass=" + path]


def render(s):
    sid = s["id"]
    target = "scenes/" + sid + ".mp4"
    args = [
        FF,
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgba",
        "-s",
        "720x1280",
        "-framerate",
        "24",
        "-i",
        "pipe:0",
        *typography(s),
        "-an",
        "-c:v",
        "libx264",
        "-threads",
        "4",
        "-preset",
        "veryfast",
        "-crf",
        "15",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "faststart",
        target,
    ]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as proc:
        for j in range(s["frames"]):
            proc.stdin.write(sample(s, j))
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("视频渲染失败 " + sid)
    print(sid, s["name"], s["frames"], flush=True)


if __name__ == "__main__":
    todo = selected
    for s in shots:
        if todo and s["id"] not in todo:
            continue

        render(s)
