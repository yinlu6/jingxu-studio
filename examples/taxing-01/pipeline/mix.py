"""Frame-locked local mix for the 24 fps episode. Run with Python and SciPy."""

import json

import numpy as np
from foley import SR, effect
from scipy.io import wavfile
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import butter, sosfilt
from workspace import select_workspace

ROOT, _ = select_workspace()
OUT = ROOT / "mix"
OUT.mkdir(exist_ok=True)
FPS = 24
FRAME = SR // FPS
SHOTS = json.loads((ROOT / "episode.json").read_text(encoding="utf8"))["shots"]
END = sum(s["frames"] for s in SHOTS)
N = END * FRAME
assert len(SHOTS) == 36
for i, shot in enumerate(SHOTS):
    assert sum(x["frames"] for x in SHOTS[:i]) == shot["start"]
    assert sum(a[2] for a in shot["art"]) == shot["frames"]


def db(x):
    return 10 ** (x / 20)


def rms(x):
    return np.sqrt(np.mean(np.square(x))) + 1e-10


def band(x, lo, hi, order=2):
    sos = butter(order, [lo, hi], btype="bandpass", fs=SR, output="sos")
    return sosfilt(sos, x).astype("f4")


def spread(out, x, start, gain=1.0, pan=0.0):
    """Equal power with a centre gain of one on each channel."""
    i = max(-start, 0)
    j = min(N - start, len(x))
    if j <= i:
        return
    part = out[start + i : start + j]
    if isinstance(pan, tuple):
        pan = np.linspace(*pan, j - i, dtype="f4")
    if isinstance(gain, np.ndarray):
        gain = gain[i:j]
    part[:, 0] += x[i:j] * gain * np.sqrt(1 - pan)
    part[:, 1] += x[i:j] * gain * np.sqrt(1 + pan)


def voice_track():
    track = np.zeros((N, 2), "f4")
    key = np.zeros(N, "f4")
    examples = []
    for shot in SHOTS:
        n = shot["voice"]
        if not n:
            continue
        rate, x = wavfile.read(ROOT / "voice" / f"{n:02d}.wav")
        assert rate == SR and x.ndim == 1 and x.dtype == np.int16
        x = x.astype("f4") / 32768
        start = FRAME * (shot["start"] + shot["offset"])
        assert len(x) <= FRAME * (shot["frames"] - shot["offset"]), (n, len(x))
        inner = "内心" in shot["speaker"]
        radio = shot["speaker"] == "电台"
        warning = n in (3, 14, 16)
        deep = n in (21, 22, 23, 24)
        # Gentle presence and low-mid shaping. Never change spoken timing.
        dry = band(x, 80 if inner else 90, 10600)
        dry += 0.091 * band(x, 130, 335) + 0.14 * band(x, 1470, 4230)
        if radio:
            thin = band(x, 374, 3440, 3)
            thin = np.tanh(2.25 * thin) * 0.82
            dry = band(thin, 262, 3710, 3) + 0.16 * dry + 0.15 * band(thin, 1080, 1480)
        elif n == 14:
            dry = 0.59 * dry + 0.63 * band(dry, 298, 5100, 3)
        elif inner:
            dry += 0.13 * band(x, 92, 255)
        elif deep:
            dry += 0.18 * band(x, 98, 290)
        # Measure active speech, excluding pauses. Centre the level at -15 dBFS.
        env = np.sqrt(np.maximum(0, uniform_filter1d(dry * dry, round(SR * 0.034))))
        active = env > max(0.001, env.max() * 0.07)
        assert active.any()
        target = -0.1 if inner else (1.4 if warning else -0.5)
        if radio or n in (10, 25):
            target = -1.55
        if n == 22:
            target = 1.7
        scale = db(-15.4 + target) / rms(dry[active])
        dry = 0.91 * np.tanh(dry * scale / 0.91)
        dry[:80] *= np.linspace(0, 1, 80)
        dry[-220:] *= np.linspace(1, 0, 220)
        pan = {
            5: 0.11,
            10: -0.124,
            14: 0.068,
            17: -0.086,
            21: -0.109,
            23: -0.105,
            25: 0.075,
        }.get(n, 0.0)
        spread(track, dry, start, pan=pan)
        key[start : start + len(dry)] = np.abs(dry)
        # Diffuse early reflections and a short, band-limited perspective tail.
        air = band(dry, 190, 4700 if not radio else 2600)
        wet = 0.036 if inner else (0.097 if warning else (0.056 if n != 25 else 0.029))
        if radio:
            wet = 0.083
        for ms, level, p in (
            (19, 0.82, -0.67),
            (25, 0.7, 0.68),
            (42, 0.52, 0.44),
            (53, -0.46, -0.59),
            (76, 0.33, -0.87),
            (103, 0.26, 0.72),
            (148, 0.12, 0.05),
        ):
            spread(track, air, start + ms * 48, wet * level, p)
        if warning or n == 22:
            for ms, level, p in (
                (121, 0.053, -0.54),
                (176, 0.041, 0.42),
                (233, 0.025, 0.67),
                (301, 0.013, -0.41),
            ):
                spread(track, air, start + ms * 48, level, p)
        examples.append((n, start, len(dry), active))
    # Read ahead 40 ms. Hold into the end of each word to avoid pumping.
    e = maximum_filter1d(key, size=round(0.165 * SR), origin=round(0.040 * SR))
    gate = uniform_filter1d(np.clip((e - 0.037) * 6, 0, 1), size=round(SR * 0.092))
    return track, gate, examples


def fx_track(gate):
    track = np.zeros((N, 2), "f4")

    def place(i, sub=0, delta=0):
        s = SHOTS[i - 1]
        return (s["start"] + sum(x[2] for x in s["art"][:sub]) + delta) * FRAME

    def bed(key, begin, finish, gain, seed, range_shift=0.0):
        lo = max(0, round(place(begin) - 0.37 * SR))
        hi = min(N, round((place(finish + 1) if finish < len(SHOTS) else N) + 0.36 * SR))
        sec = (hi - lo) / SR
        shape = np.ones(hi - lo, "f4")
        f = min(len(shape) // 3, round(0.71 * SR))
        shape[:f] = np.linspace(0, 1, f)
        shape[-f:] = np.linspace(1, 0, f)
        for n, p in enumerate((-0.73, 0.73)):
            a = effect(key, sec, seed + n)
            spread(track, a, lo, shape * gain * 0.7, p + range_shift)

    # Independent stereo ambience tails continue across each scene.
    bed("wind", 1, 7, 0.050, 23)
    bed("wind", 8, 16, 0.015, 31)
    bed("wind", 17, 22, 0.053, 83)
    bed("wind", 23, 26, 0.025, 55)
    bed("wind", 27, 36, 0.012, 47)
    bed("fire", 2, 4, 0.025, 71, -0.14)
    bed("fire", 7, 10, 0.039, 33, 0.19)
    bed("fire", 12, 12, 0.016, 29)
    bed("fire", 13, 16, 0.047, 51, -0.175)
    bed("fire", 24, 24, 0.031, 18, 0.08)
    bed("fire", 26, 27, 0.031, 7, -0.09)
    bed("fire", 28, 32, 0.014, 28, 0.02)
    bed("fire", 33, 36, 0.036, 84, 0.12)
    print("Ambiences ready", flush=True)

    events = []

    def cue(i, key, dur, gain, pan=0.0, sub=0, dt=0.0, lead=0.0):
        """Start at the given art cut and frame offset, compensating the acoustic onset."""
        where = round(place(i, sub, dt) - SR * lead)
        events.append((where, key, dur, gain, pan))

    def sw(i, sub, dur, gain, pan=(-0.59, 0.66), dt=0, key="slash"):
        cue(
            i,
            key,
            dur,
            gain,
            pan,
            sub,
            dt,
            lead=dur * (0.55 if key == "slash" else 0.51),
        )

    def slam(i, sub, gain, dt=0, pan=0.0):
        cue(i, "hit", 0.61, gain, pan, sub, dt, lead=0.009)

    def tread(i, sub, gain, dt=0, pan=0.0):
        cue(i, "steps", 0.385, gain, pan, sub, dt, lead=0.011)

    def walk(i, dt, num, interval, gain, pan):
        for j in range(num):
            tread(
                i,
                0,
                gain * (0.85 + 0.15 * (j % 2)),
                dt + j * interval,
                pan + 0.055 * (-1) ** j,
            )

    # Prologue, pan through the fleeing crowd, crack before cutting back.
    cue(1, "sweep", 0.72, 0.132, (-0.32, 0.29))
    walk(1, 3, 8, 7, 0.114, -0.32)
    walk(1, 28, 8, 6, 0.136, 0.48)
    sw(1, 1, 0.54, 0.121, key="sweep")
    cue(1, "quake", 1.27, 0.258, (-0.4, 0.36), 2, -3)
    slam(1, 2, 0.226)
    sw(2, 0, 1.05, 0.183, (0.42, -0.55), key="sweep")
    walk(2, 4, 8, 10.3, 0.065, 0.35)
    cue(2, "boom", 2.41, 0.102, -0.6, dt=16)
    cue(3, "fire", 1.67, 0.108, -0.42, dt=-6)
    cue(3, "growl", 1.12, 0.343, 0.27, dt=-1)
    cue(3, "pulse", 0.69, 0.206, 0, 1)
    sw(3, 1, 0.41, 0.134)
    cue(4, "howl", 0.958, 0.463, (0.36, -0.14), 0, -1)
    tread(4, 1, 0.254, pan=0.2)
    sw(4, 3, 0.61, 0.276, (0.35, -0.24))
    sw(4, 4, 0.43, 0.344)
    # Foot loading, stick draw, launch, diagonal stroke, then landing.
    tread(5, 0, 0.314, dt=1)
    cue(5, "metal", 0.712, 0.176, -0.13, 1)
    slam(5, 2, 0.237)
    sw(5, 3, 0.701, 0.341, (-0.36, 0.58))
    cue(6, "growl", 0.51, 0.197, 0.46, 0, -3)
    sw(6, 1, 0.448, 0.342, (0.52, -0.57))
    slam(6, 2, 0.579, pan=-0.03)
    cue(6, "metal", 0.55, 0.221, 0.23, 2)
    cue(6, "boom", 1.06, 0.311, 0, 2)
    sw(6, 3, 0.366, 0.28, (-0.64, 0.58))
    tread(6, 4, 0.346, dt=1, pan=-0.20)
    slam(6, 5, 0.41, dt=2, pan=0.33)
    cue(6, "quake", 0.75, 0.144, 0.49, 5, 1)
    cue(7, "metal", 0.47, 0.156, -0.19)
    cue(7, "metal", 0.49, 0.069, -0.21, dt=43)
    # Two radio messages, including the transmitter release after the last word.
    for i in (8, 23):
        s = SHOTS[i - 1]
        d = wavfile.read(ROOT / "voice" / f"{s['voice']:02d}.wav", mmap=True)[1].shape[0] / SR
        pos = 0.147 if i == 8 else -0.171
        cue(i, "radio", 0.243, 0.147, pos, dt=s["offset"] - 5.8)
        cue(i, "radio", d, 0.021, pos, dt=s["offset"])
        cue(i, "radio", 0.186, 0.126, pos, dt=s["offset"] + d * 24 - 0.8)
    cue(8, "metal", 0.26, 0.037, 0.21, 1)
    sw(9, 0, 0.84, 0.071, key="sweep")
    cue(10, "steps", 0.53, 0.135, -0.28, dt=-1)
    slam(10, 0, 0.191, dt=4, pan=0.15)
    cue(11, "growl", 0.627, 0.159, 0.54)
    sw(11, 0, 0.652, 0.325, (0.55, -0.63), dt=13)
    slam(11, 0, 0.252, dt=17)
    cue(11, "metal", 0.37, 0.104, -0.22, dt=18)
    cue(12, "paper", 0.762, 0.139, (-0.44, 0.12), dt=-2)
    sw(12, 1, 1.36, 0.146, (0.38, -0.38), key="sweep")
    cue(12, "boom", 2.43, 0.078, -0.12, 1)
    sw(13, 0, 0.79, 0.093, key="sweep")
    # Close quarters. Short foley highlights leave the exchange room to breathe.
    cue(14, "steps", 0.43, 0.069, -0.49)
    cue(14, "fire", 1.4, 0.022, 0.23, 1)
    cue(15, "paper", 0.36, 0.031, -0.28, dt=-3)
    cue(16, "fire", 0.65, 0.077, 0.23)
    sw(16, 1, 0.43, 0.203, (-0.62, 0.55))
    cue(16, "metal", 0.54, 0.148, 0.17, 1, 1)
    slam(16, 1, 0.178, dt=2, pan=0.23)
    sw(16, 2, 0.452, 0.076, dt=0, key="sweep")
    sw(17, 0, 1.12, 0.153, (0.32, -0.41), key="sweep")
    for j in (1, 4, 7, 10):
        tread(17, j, 0.182, dt=1, pan=0.09 * (-1) ** j)
    walk(17, 2, 8, 9.4, 0.044, -0.47)
    cue(18, "radio", 0.183, 0.093, 0.18)
    walk(18, 16, 5, 6.9, 0.086, 0.48)
    sw(18, 1, 0.433, 0.134, key="sweep")
    cue(19, "pulse", 1.64, 0.123, 0.03, 0, 3)
    sw(19, 1, 0.62, 0.13, key="sweep")
    walk(19, 23, 5, 5.7, 0.137, -0.4)
    # Roots break the road at art panels 2 and 4, then a clockwise whip.
    cue(20, "quake", 1.986, 0.278, (-0.37, 0.39), 0, -6)
    slam(20, 1, 0.397)
    sw(20, 2, 0.68, 0.274, (0.38, -0.28), key="sweep")
    cue(20, "boom", 1.521, 0.332, -0.12, 3)
    slam(20, 3, 0.277, dt=1)
    sw(20, 4, 0.67, 0.246, (-0.64, 0.52))
    cue(21, "quake", 2.23, 0.208, (0.27, -0.39))
    sw(21, 1, 0.738, 0.291, (0.63, -0.69))
    slam(21, 2, 0.247, pan=-0.47)
    walk(21, 23, 6, 5.6, 0.155, 0.39)
    walk(21, 26, 5, 6.3, 0.136, -0.38)
    sw(21, 4, 0.69, 0.277, (-0.68, 0.64))
    slam(21, 5, 0.238, pan=0.24)
    cue(21, "boom", 0.96, 0.199, -0.14, 6)
    cue(22, "wind", 1.871, 0.048, (-0.49, 0.42))
    cue(22, "paper", 0.611, 0.031, -0.39, dt=5)
    # Silence under the bag, transmitter, the hero remembers the burning city.
    cue(23, "steps", 1.773, 0.058, (-0.48, 0.13), 1, 8)
    cue(24, "pulse", 1.42, 0.204, -0.07, 0, 3)
    cue(24, "paper", 0.432, 0.041, -0.24, 1)
    sw(25, 0, 1.193, 0.186, (-0.56, 0.44), key="sweep")
    cue(25, "wind", 1.98, 0.075, 0.18, 0, -6)
    sw(25, 1, 1.21, 0.193, (0.51, -0.47), key="sweep")
    cue(25, "boom", 2.38, 0.365, -0.19, 1)
    cue(25, "quake", 1.769, 0.168, 0.37, 1, 4)
    cue(26, "fire", 1.71, 0.089, (-0.35, 0.46), 0, -1)
    sw(26, 1, 0.816, 0.122, key="sweep")
    # Threat, glance, three rushing contacts, held breath under the hero's line.
    walk(27, 1, 3, 12.15, 0.131, -0.39)
    cue(27, "paper", 0.416, 0.054, -0.28, 1)
    sw(27, 2, 0.421, 0.126, (0.33, -0.25))
    cue(28, "pulse", 1.02, 0.236, -0.09, 0, 1)
    sw(28, 2, 0.55, 0.13, key="sweep")
    tread(29, 0, 0.379, dt=1, pan=-0.39)
    slam(29, 1, 0.24, pan=-0.19)
    sw(29, 2, 0.476, 0.276, (-0.74, 0.67))
    sw(29, 3, 0.654, 0.302, (-0.58, 0.66), dt=2, key="sweep")
    cue(29, "metal", 0.717, 0.228, (-0.29, 0.47), 4, 1)
    slam(29, 5, 0.39, pan=0.11)
    cue(30, "pulse", 0.755, 0.148, 0, 1, 2)
    cue(31, "pulse", 1.84, 0.097, -0.084, 1, -8)
    cue(32, "metal", 0.507, 0.068, -0.27, 1, -1)
    tread(32, 3, 0.096, dt=5, pan=-0.35)
    walk(33, 1, 2, 10, 0.14, -0.28)
    walk(33, 21, 3, 12.3, 0.117, 0.48)
    cue(34, "paper", 0.368, 0.021, 0.36, 1)
    sw(34, 4, 0.705, 0.068, (-0.28, 0.32), key="sweep")
    cue(34, "pulse", 1.477, 0.084, -0.07, 4, 3)
    sw(34, 5, 0.62, 0.053, (0.23, -0.22), key="sweep")
    cue(35, "fire", 1.64, 0.03, 0.46, dt=0)
    cue(35, "pulse", 0.945, 0.104, -0.07, 0, -1)
    sw(36, 0, 1.44, 0.179, (0.51, -0.33), dt=10, key="sweep")
    cue(36, "boom", 1.87, 0.239, -0.07, dt=13)
    cue(36, "fire", 1.143, 0.095, (-0.11, 0.49), dt=8)
    for k, (where, key, dur, gain, pan) in enumerate(events):
        src = effect(key, dur, seed=k + 690)
        spread(track, src, where, gain, pan)
    print(len(events), "synchronized effects placed", flush=True)
    # Speech-keyed gain reduction and a short release, including ambience.
    track *= 1 - 0.58 * gate[:, None]
    track[-int(0.47 * SR) :] *= np.linspace(1, 0, int(0.47 * SR), dtype="f4")[:, None] ** 1.4
    track[:1300] *= np.linspace(0, 1, 1300, dtype="f4")[:, None]
    return track


def pcm(x):
    assert np.isfinite(x).all() and np.max(np.abs(x)) < 1
    return np.rint(x * 32767).astype("<i2")


def render():
    voice, gate, examples = voice_track()
    print("Voices", len(examples), "frames", END, "samples", N, flush=True)
    effects = fx_track(gate)
    ratios = []
    for k, start, length, active in examples:
        v = rms(voice[start : start + length][active])
        f = rms(effects[start : start + length][active])
        ratios.append((round(20 * np.log10(v / f), 2), k))
    print("Voice/bed minimum active ratio dB", sorted(ratios)[:5], flush=True)
    # Linked stereo 6 ms lookahead, 60 ms release. No per-shot normalization.
    mix = voice + effects
    peak = np.max(abs(mix), axis=1)
    anticip = maximum_filter1d(peak, size=3600, origin=1140)
    coeff = np.minimum(1, 0.826 / np.maximum(0.00001, anticip))
    coeff = uniform_filter1d(coeff, size=1040)
    result = pcm(mix * coeff[:, None])
    raw = pcm(effects * min(1, 0.89 / (np.max(abs(effects)) + 0.00001)))
    wavfile.write(OUT / "master.wav", SR, result)
    wavfile.write(OUT / "foley.wav", SR, raw)
    offset = 0
    for s in SHOTS:
        ns = s["frames"] * FRAME
        piece = result[offset : offset + ns]
        path = OUT / (s["id"] + ".wav")
        wavfile.write(path, SR, piece)
        rate, fin = wavfile.read(path)
        assert rate == SR and len(fin) == ns and fin.shape == (ns, 2)
        assert fin.dtype == np.int16 and np.array_equal(fin, piece)
        offset += ns
    assert offset == len(result) == N
    print(
        "Checked all 36 stereo PCM16 WAVs. Peak",
        np.max(abs(result)) / 32767,
        "RMS dBFS",
        20 * np.log10(rms(result.astype("f4") / 32767)),
        flush=True,
    )


if __name__ == "__main__":
    render()
