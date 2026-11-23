"""Version 1 (synth-pop pulse). Synthesised soundtrack for the OpenRAGE trailer (no samples, no licences needed).

100 BPM, Am - F - C - G. Bars 0-2 pad only, hit at bar 2 (logo),
drums from bar 4, riser into bar 19 (end card), fade out.
"""
import sys
import wave

import numpy as np

SR = 44100
BPM = 100
BEAT = 60 / BPM
BAR = 4 * BEAT
BARS = 22
DUR = BARS * BAR + 1.5
N = int(DUR * SR)
t_all = np.arange(N) / SR
L = np.zeros(N)
R = np.zeros(N)


def note(n):  # midi -> Hz
    return 440 * 2 ** ((n - 69) / 12)


def add(sig, start, gain=1.0, pan=0.0):
    i = int(start * SR)
    if i >= N:
        return
    sig = sig[: N - i]
    L[i : i + len(sig)] += sig * gain * (1 - max(pan, 0))
    R[i : i + len(sig)] += sig * gain * (1 + min(pan, 0))


def env(n, a, d, s, r, hold):
    tot = int((hold + r) * SR)
    e = np.zeros(tot)
    ai, di, hi = int(a * SR), int(d * SR), int(hold * SR)
    e[:ai] = np.linspace(0, 1, ai, endpoint=False)
    e[ai : ai + di] = np.linspace(1, s, di, endpoint=False)
    e[ai + di : hi] = s
    e[hi:] = np.linspace(e[hi - 1] if hi > 0 else s, 0, tot - hi)
    return e


def saw(f, t, detune=0.0):
    out = 0
    for d in (-detune, 0, detune):
        ph = (f * (1 + d) * t) % 1.0
        out = out + (2 * ph - 1)
    return out / 3


def lp_fast(x, cutoff, passes=2):
    """Low-pass via FFT (one-pole magnitude response, applied `passes` times)."""
    n = len(x)
    X = np.fft.rfft(x, 2 * n)
    f = np.fft.rfftfreq(2 * n, 1 / SR)
    H = 1 / np.sqrt(1 + (f / cutoff) ** 2)
    return np.fft.irfft(X * H**passes)[:n]


CHORDS = [
    [57, 60, 64],  # Am
    [53, 57, 60],  # F
    [48, 52, 55, 60],  # C
    [55, 59, 62],  # G
]
ROOTS = [45, 41, 36, 43]

# --- pad: whole song, one chord per bar
for bar in range(BARS - 1):
    ch = CHORDS[bar % 4]
    hold = BAR
    t = np.arange(int((hold + 1.2) * SR)) / SR
    e = env(None, 0.6, 0.3, 0.8, 1.2, hold)
    sig = sum(saw(note(n), t, 0.004) for n in ch) / len(ch)
    sig = lp_fast(sig, 900 if bar < 4 else 1400)
    add(sig * e, bar * BAR, 0.32, pan=-0.3)
    add(sig * e, bar * BAR + 0.012, 0.32, pan=0.3)

# --- bass: eighths from bar 2
for bar in range(2, BARS - 2):
    r = ROOTS[bar % 4]
    for k in range(8):
        if bar < 4 and k % 2:
            continue
        t = np.arange(int(BEAT / 2 * SR)) / SR
        f = note(r + (12 if k in (3, 7) and bar >= 4 else 0))
        sig = np.tanh(2.5 * saw(f, t)) * np.exp(-t * 6)
        sig = lp_fast(sig, 500, 1)
        add(sig, bar * BAR + k * BEAT / 2, 0.42)

# --- arp from bar 8
for bar in range(8, BARS - 3):
    ch = CHORDS[bar % 4]
    seq = [ch[0] + 12, ch[1] + 12, ch[2] + 12, ch[1] + 24]
    for k in range(16):
        t = np.arange(int(BEAT / 4 * SR * 1.6)) / SR
        f = note(seq[k % 4])
        sig = (2 * ((f * t) % 1) - 1) * 0.5 + np.sign(np.sin(2 * np.pi * f * t)) * 0.3
        sig *= np.exp(-t * 14)
        sig = lp_fast(sig, 2500, 1)
        add(sig, bar * BAR + k * BEAT / 4, 0.12, pan=0.5 if k % 2 else -0.5)


def kick():
    t = np.arange(int(0.45 * SR)) / SR
    f = 50 + 110 * np.exp(-t * 30)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-t * 7) * 1.0


def snare():
    t = np.arange(int(0.25 * SR)) / SR
    n = np.random.default_rng(1).uniform(-1, 1, len(t))
    return (n * 0.7 + np.sin(2 * np.pi * 190 * t) * 0.5) * np.exp(-t * 16)


def hat(open_=False):
    t = np.arange(int((0.18 if open_ else 0.05) * SR)) / SR
    n = np.random.default_rng(2).uniform(-1, 1, len(t))
    n = n - lp_fast(n, 6000, 1)
    return n * np.exp(-t * (18 if open_ else 70))


K, S, H, HO = kick(), snare(), hat(), hat(True)

# --- drums: bars 4..18, half-time feel on the rapid cards (16-19) gets busier
for bar in range(4, 19):
    b0 = bar * BAR
    for beat in range(4):
        tb = b0 + beat * BEAT
        add(K, tb, 0.9) if beat in (0, 2) or (bar >= 16) else None
        if beat in (1, 3):
            add(S, tb, 0.45)
        add(H, tb + BEAT / 2, 0.22, pan=0.3)
        if bar >= 8:
            add(H, tb, 0.12, pan=0.3)
    if bar % 4 == 3:
        add(HO, b0 + 3.5 * BEAT, 0.25)

# --- hits: logo (bar 2) and end card (bar 19)
def hit():
    t = np.arange(int(3.5 * SR)) / SR
    n = np.random.default_rng(3).uniform(-1, 1, len(t))
    boom = np.sin(2 * np.pi * (40 + 60 * np.exp(-t * 8)) * t) * np.exp(-t * 1.5)
    wash = lp_fast(n, 3000, 1) * np.exp(-t * 2.2)
    ch = sum(saw(note(n_), t, 0.006) for n_ in (45, 57, 64, 69)) / 4 * np.exp(-t * 0.9)
    return boom * 1.1 + wash * 0.35 + lp_fast(ch, 1800, 1) * 0.5


HIT = hit()
add(HIT, 2 * BAR, 0.8)
add(HIT, 19 * BAR, 0.9)

# --- risers (noise sweep) into both hits
def riser(length):
    t = np.arange(int(length * SR)) / SR
    n = np.random.default_rng(4).uniform(-1, 1, len(t))
    up = (t / length) ** 2
    return (n - lp_fast(n, 1500, 1)) * up


add(riser(BAR), 1 * BAR, 0.35)
add(riser(BAR * 1.5), 17.5 * BAR, 0.45)

# --- master
mix = np.stack([L, R], axis=1)
fade_in = np.clip(t_all / 1.5, 0, 1)
end = 21.2 * BAR
fade_out = np.clip(1 - (t_all - end) / (DUR - end), 0, 1)
mix *= (fade_in * fade_out)[:, None]
mix = np.tanh(mix * 1.2)
mix /= np.max(np.abs(mix)) / 0.89
pcm = (mix * 32767).astype(np.int16)

with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print("music", DUR, "s")
