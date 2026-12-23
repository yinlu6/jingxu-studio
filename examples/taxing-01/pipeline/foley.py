"""Offline mono action Foley. No recordings, score, voices or network calls."""

from math import isfinite

import numpy as np
from scipy.signal import butter, sosfilt

SR = 48000
KEYS = (
    "wind",
    "fire",
    "growl",
    "howl",
    "metal",
    "slash",
    "hit",
    "quake",
    "radio",
    "sweep",
    "steps",
    "boom",
    "paper",
    "pulse",
)


def _unit(x):
    return x / max(float(np.sqrt(np.mean(x * x))), 1.0e-6)


def _band(x, a, b, order=2):
    if a:
        filt = butter(order, (a, b), btype="bandpass", fs=SR, output="sos")
    else:
        filt = butter(order, b, btype="lowpass", fs=SR, output="sos")
    return sosfilt(filt, x).astype("f4")


def _effect(key, sec, seed):
    n = round(sec * SR)
    rng = np.random.default_rng([seed & 0xFFFFFFFF, KEYS.index(key)])
    U = rng.uniform
    t = np.arange(n, dtype="f4") / SR
    tau = t / sec
    g = np.zeros(n, dtype="f4")

    def noise(a, b, size=n):
        return _unit(_band(rng.standard_normal(size, dtype="f4"), a, b))

    def drift(hz):
        count = max(4, int(sec * hz + 3))
        return np.interp(t, np.arange(count) / hz, rng.uniform(-1, 1, count)).astype("f4")

    def transient(at, attack, decay):
        x = np.maximum(t - at, 0)
        return np.exp(-x / decay) * (1 - np.exp(-x / attack))

    def plume(center, left, right):
        return np.exp(-(((tau - center) / np.where(tau < center, left, right)) ** 2)).astype("f4")

    def chirp(f):
        phase = np.cumsum(np.broadcast_to(f, n), dtype=np.float64) * (2 * np.pi / SR)
        return np.sin(phase).astype("f4")

    def specks(out, count, lo, hi, amp, width, band, grain=1, at=None):
        # Tiny collisions at uneven intervals. Filter once after the event train.
        raw = np.zeros(n, dtype="f4")
        for _ in range(int(count)):
            i = round(U(lo, hi) * SR)
            m = min(n - i, round(U(0.4, 1.6) * width * SR))
            if m <= 1:
                continue
            u = np.arange(m, dtype="f4") / m
            snap = rng.standard_normal(m, dtype="f4") * np.exp(-u * 5.6)
            if grain < 1:
                snap = grain * snap + (1 - grain) * np.exp(-u * 6) * np.sin(U(4.0, 18.0) * u)
            raw[i : i + m] += snap * U(0.18, 1) ** 2 * (1 if at is None else at[i])
        out += _band(raw, *band) * amp

    def thunk(out, at, amp, start, bottom, decay, rough=0.5):
        # Transient impact with a downward-moving shell resonance.
        x = np.maximum(t - at, 0)
        env = transient(at, 0.0016, decay)
        f = bottom + (start - bottom) * np.exp(-x / (decay * 0.208))
        out += amp * env * (chirp(f) + rough * noise(49, 297) * 0.83)
        out += amp * rough * transient(at, 0.0005, 0.023) * noise(230, 1530)

    if key == "wind":
        gust = np.clip(0.6 + 0.28 * drift(0.47) + 0.18 * drift(1.42) + 0.09 * drift(5), 0.12, 1)
        g += 0.34 * noise(38, 126) + gust * (0.66 * noise(106, 363) + 0.22 * noise(280, 935))
        g += (0.72 + 0.6 * drift(0.91)) * (0.095 * noise(430, 614) + 0.05 * noise(760, 1130))
        g += 0.03 * noise(1060, 3600) * gust**2
    elif key == "fire":
        flicker = np.clip(0.69 + 0.27 * drift(2) + 0.2 * drift(11), 0.15, 1)
        g += (0.43 * noise(42, 173) + 0.19 * noise(180, 515) + 0.13 * noise(440, 1385)) * flicker
        g += 0.045 * noise(1000, 4340) * (0.7 + 0.4 * drift(7))
        specks(g, sec * 76 + 5, 0, sec, 5.4, 0.014, (740, 5800), 0.85, flicker)
        specks(g, sec * 5 + 2, 0, sec, 8.2, 0.046, (240, 3200), 0.65, flicker)
    elif key in ("growl", "howl"):
        # Two unstable folds produce the rough, nonlinear onset of a canine snarl.
        bark = key == "howl"
        if bark:
            contour = plume(0.162, 0.09, 0.255) + 0.32 * plume(0.46, 0.14, 0.22)
            f = 81 + 93 * plume(0.15, 0.14, 0.23) + 16 * drift(14)
            volume = transient(0.024 * sec, 0.015, min(0.42 * sec, 0.68)) * (0.4 + contour)
        else:
            contour = 0.63 + 0.31 * drift(3.2) + 0.16 * drift(7.7)
            f = 48 + 13 * contour + 7 * drift(4) + 3 * drift(31)
            volume = np.clip(8 * tau, 0, 1) * np.clip(5 * (1 - tau), 0, 1) * contour
        f = f * (1 + 0.082 * noise(4, 45))
        phase = np.cumsum(f, dtype=np.float64) / SR
        cycle = (phase % 1).astype("f4")
        throat = np.exp(-cycle * 13) - 0.25 * np.exp(-cycle * 2)
        throat *= 1 + 0.29 * drift(77) + 0.31 * np.sin(np.pi * phase)
        throat += 0.116 * (1 + np.exp(-cycle * 10)) * noise(210, 2420)
        throat = np.tanh(throat * 3)
        rumble = _unit(_band(throat, 49, 259))
        chest = _unit(_band(throat, 240 if bark else 157, 584 if bark else 359))
        snarl = _unit(_band(throat, 684 if bark else 454, 1120 if bark else 731))
        crack = _unit(_band(throat, 1380, 2430))
        g += volume * (
            0.88 * rumble + 0.67 * chest + (0.52 if bark else 0.26) * snarl + 0.15 * crack
        )
        g += volume * (0.13 + 0.06 * drift(18)) * noise(390, 4180)
        if bark:
            g += 0.31 * transient(0.04 * sec, 0.001, 0.069) * noise(245, 1500)
            g += 0.1 * plume(0.58, 0.16, 0.24) * noise(240, 1940)
        else:
            g += (0.052 + 0.036 * drift(4)) * noise(130, 1200)
    elif key == "metal":
        # Inharmonic decays of a clamped bar with sliding grit.
        scrape = plume(0.34, 0.25, 0.22)
        g += scrape * (0.09 * noise(1320, 4950) + 0.065 * noise(480, 1760)) * (1 + 0.64 * drift(39))
        for at, a in ((0.016, 1), (0.31, 0.51), (0.59, 0.37)):
            at *= sec
            g += a * transient(at, 0.00065, 0.014) * noise(900, 6800)
            for freq, level, duration in (
                (531, 0.36, 0.16),
                (1306, 0.27, 0.165),
                (2391, 0.12, 0.282),
                (4097, 0.069, 0.075),
            ):
                g += level * a * transient(at, 0.0012, duration) * chirp(freq * U(0.985, 1.015))
        specks(g, 19, 0, sec * 0.61, 0.71, 0.007, (1520, 6950))
    elif key in ("slash", "sweep"):
        sharp = key == "slash"
        k = 0.61 if sharp else 0.55
        g += 0.83 * plume(k, 0.164 if sharp else 0.34, 0.108 if sharp else 0.19) * noise(61, 243)
        g += (
            0.8
            * plume(k - 0.086, 0.17 if sharp else 0.285, 0.09 if sharp else 0.175)
            * noise(218, 824)
        )
        g += (
            0.38
            * plume(k - 0.14, 0.12 if sharp else 0.26, 0.075 if sharp else 0.115)
            * noise(730, 2830)
        )
        g += 0.12 * plume(k - 0.125, 0.15, 0.07) * noise(2050, 5500)
        g += 0.16 * plume(k + 0.11, 0.074, 0.19) * noise(130, 504)
        if sharp:
            g += 0.19 * plume(k - 0.075, 0.115, 0.046) * noise(570, 890)
    elif key == "hit":
        thunk(g, 0.008, 1.65, 232, 54, 0.124, 0.96)
        thunk(g, 0.046, 0.71, 146, 49, 0.165, 0.68)
        g += transient(0.007, 0.00075, 0.015) * noise(590, 5040) * 0.95
        g += transient(0.013, 0.009, 0.178) * noise(62, 175) * 0.45
        specks(g, 20, 0.014, min(sec, 0.172), 1.57, 0.018, (250, 2311))
    elif key in ("quake", "boom"):
        blast = key == "boom"
        if blast:
            thunk(g, 0.018, 1.35, 121, 38, 0.325, 0.77)
            g += 1.23 * transient(0.017, 0.006, 0.235) * noise(67, 244)
            g += 0.66 * transient(0.024, 0.001, 0.164) * noise(240, 1170)
            g += 0.17 * transient(0.019, 0.002, 0.052) * noise(1190, 3280)
            env = transient(0.055, 0.078, min(1.6, sec * 0.38))
        else:
            env = (0.61 + 0.23 * drift(2) + 0.23 * drift(6)) * np.minimum(1, tau * 12)
            for at in (0.022, 0.203, 0.42, 0.49, 0.707):
                thunk(
                    g,
                    at * sec,
                    U(0.62, 1.26),
                    U(110, 249),
                    U(39, 75),
                    U(0.09, 0.22),
                    0.86,
                )
            specks(g, sec * 54 + 11, 0, sec, 8.6, 0.075, (170, 1850), 0.8, env)
            specks(g, sec * 96 + 13, 0, sec, 2.27, 0.033, (780, 3220), 0.98, env)
        g += env * (
            1.11 * noise(28, 87)
            + 0.71 * noise(82, 177)
            + 0.21 * noise(172, 652)
            + 0.042 * noise(690, 2150)
        )
    elif key == "radio":
        gate = np.clip(0.71 + 0.52 * drift(24) + 0.17 * drift(61), 0, 1)
        g += gate * (0.32 * noise(450, 1900) + 0.18 * noise(1640, 3730))
        for at in (0.009, 0.063, sec * 0.86, sec * 0.935):
            g += transient(at, 0.00055, 0.014) * (
                0.88 * noise(300, 1570) + 0.54 * noise(1280, 4100)
            )
        specks(g, sec * 26 + 5, 0, sec, 1.88, 0.013, (770, 4010))
    elif key == "steps":
        for at in np.arange(0.012, sec, 0.515):
            k = U(0.77, 1)
            thunk(g, at, k, 136, 57, 0.094, 0.75)
            thunk(g, at + 0.068, k * 0.59, 160, 76, 0.066, 0.75)
            specks(g, 17, at, min(sec, at + 0.18), 2.13 * k, 0.022, (510, 2760))
            g += 0.17 * transient(at, 0.004, 0.066) * noise(300, 1950)
    elif key == "paper":
        fold = (
            plume(0.26, 0.156, 0.085)
            + 0.89 * plume(0.51, 0.16, 0.126)
            + 0.55 * plume(0.8, 0.09, 0.13)
        )
        g += (
            fold
            * (0.52 * noise(257, 1036) + 0.52 * noise(940, 3000) + 0.26 * noise(2570, 6340))
            * (1 + 0.6 * drift(52))
        )
        specks(g, sec * 75 + 9, 0, sec, 3, 0.012, (1540, 7050), 0.84, fold)
        g += 0.95 * transient(0.55 * sec, 0.0008, 0.042) * noise(110, 933)
    elif key == "pulse":
        for at in np.arange(0.015, sec, 0.784):
            thunk(g, at, 1.1, 109, 54, 0.063, 0.36)
            thunk(g, at + min(0.172, sec * 0.43), 0.77, 132, 62, 0.049, 0.34)
        g = _band(g, 28, 206)
    return g


def effect(key, seconds, seed=0):
    """Mono @48 kHz, duration rounded to nearest sample, nominal peak 0.85."""
    if key not in KEYS:
        raise ValueError(f"Unknown Foley cue {key!r}.")
    sec = float(seconds)
    if not isfinite(sec) or sec <= 0:
        raise ValueError("Expected a positive, finite duration.")
    n = round(sec * SR)
    if n < 3:
        return np.zeros(n, dtype=np.float32)
    data = _effect(key, sec, int(seed))
    # Small, diffuse early reflections for foreground cues only.
    if key not in ("wind", "fire", "radio", "pulse"):
        source = data.copy()
        for interval, scale in (
            (0.031, 0.132),
            (0.053, 0.085),
            (0.079, 0.072),
            (0.136, 0.049),
            (0.198, 0.031),
        ):
            lag = round(interval * SR)
            if lag < n:
                data[lag:] += source[:-lag] * scale
    data = _band(data, 26, 8200)
    data = np.tanh(data * (0.619 / max(np.sqrt(np.mean(data * data)), 0.0001)))
    ambient = key in ("wind", "fire")
    a = max(1, min(n // 8, round((0.05 if ambient else 0.004) * SR)))
    b = max(1, min(n // 5, round((0.115 if ambient else 0.044) * SR)))
    data[:a] *= np.linspace(0, 1, a, dtype="f4") ** 2
    data[-b:] *= np.linspace(0, 1, b, dtype="f4")[::-1] ** 2
    data *= 0.85 / max(float(np.abs(data).max()), 0.0000001)
    return data.astype("f4", copy=False)
