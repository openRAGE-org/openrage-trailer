"""Version 2 (dark cinematic / trap). Synthesised soundtrack, same grid as version 1.

100 BPM, 22 bars of 2.4 s, D minor: Dm - Bb - Gm - A.
Bars 0-2 drone and ticking, braam on bar 2 (logo), half-time trap drums with
808 slides from bar 4, bell melody from bar 10, double-time on the rapid
cards (16-19), braam on bar 19 (end card), tail.
"""
import sys
import wave

import numpy as np

SR = 44100
BPM = 100
BEAT = 60 / BPM
BAR = 4 * BEAT
BARS = 22
DUR = BARS * BAR + 2.0
N = int(DUR * SR)
t_all = np.arange(N) / SR
L = np.zeros(N)
R = np.zeros(N)
rng = np.random.default_rng(7)


def note(n):
    return 440 * 2 ** ((n - 69) / 12)


def add(sig, start, gain=1.0, pan=0.0):
    i = int(start * SR)
    if i >= N or i < 0:
        return
    sig = sig[: N - i]
    L[i : i + len(sig)] += sig * gain * (1 - max(pan, 0))
    R[i : i + len(sig)] += sig * gain * (1 + min(pan, 0))


def lp(x, cutoff, passes=2):
    n = len(x)
    X = np.fft.rfft(x, 2 * n)
    f = np.fft.rfftfreq(2 * n, 1 / SR)
    return np.fft.irfft(X / np.sqrt(1 + (f / cutoff) ** 2) ** passes)[:n]


def hp(x, cutoff):
    return x - lp(x, cutoff, 1)


def saw(f, t, detune=0.0, voices=3):
    out = 0
    for k in range(voices):
        d = detune * (k - (voices - 1) / 2)
        out = out + 2 * ((f * (1 + d) * t + 0.37 * k) % 1.0) - 1
    return out / voices


def adsr(length, a, r):
    n = int(length * SR)
    e = np.ones(n)
    ai, ri = min(int(a * SR), n), min(int(r * SR), n)
    e[:ai] = np.linspace(0, 1, ai)
    if ri:
        e[-ri:] *= np.linspace(1, 0, ri)
    return e


CHORDS = [[50, 53, 57], [46, 50, 53], [43, 46, 50], [45, 49, 52]]  # Dm Bb Gm A
ROOTS = [38, 34, 31, 33]

# --- drone: low D throughout, swelling
t = np.arange(int((BARS * BAR) * SR)) / SR
drone = lp(saw(note(26), t, 0.003, 5) + 0.5 * saw(note(38), t, 0.005, 3), 220)
drone *= 0.6 + 0.4 * np.sin(2 * np.pi * t / (2 * BAR)) ** 2
add(drone * adsr(len(t) / SR, 3.0, 2.5), 0, 0.35)

# --- string ostinato (16ths), filtered, from bar 2; opens up over time
for bar in range(2, 19):
    ch = CHORDS[bar % 4]
    pattern = [ch[0], ch[0] + 12, ch[1], ch[0] + 12, ch[2], ch[0] + 12, ch[1], ch[0] + 12]
    cutoff = 700 + 160 * (bar - 2)
    for k in range(16):
        n = pattern[k % 8]
        tt = np.arange(int(BEAT / 4 * SR * 1.3)) / SR
        s = saw(note(n), tt, 0.006) * np.exp(-tt * 9)
        add(lp(s, cutoff, 1), bar * BAR + k * BEAT / 4, 0.16 if bar >= 4 else 0.09, pan=-0.35 if k % 2 else 0.35)

# --- pad: sustained chords, wide
for bar in range(4, 19):
    ch = CHORDS[bar % 4]
    tt = np.arange(int((BAR + 1.0) * SR)) / SR
    s = sum(saw(note(n + 12), tt, 0.008, 4) for n in ch) / 3
    s = lp(s, 1100) * adsr(len(tt) / SR, 0.8, 1.0)
    add(s, bar * BAR, 0.13, -0.5)
    add(s, bar * BAR + 0.015, 0.13, 0.5)


# --- 808 with slides
def b808(f0, f1, length):
    tt = np.arange(int(length * SR)) / SR
    f = f1 + (f0 - f1) * np.exp(-tt * 18)
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) + 0.25 * np.sin(2 * ph)
    return np.tanh(2.2 * s) * adsr(length, 0.003, 0.15)


for bar in range(4, 19):
    r = ROOTS[bar % 4]
    nxt = ROOTS[(bar + 1) % 4]
    f = note(r)
    add(b808(f * 1.5, f, BEAT * 1.5), bar * BAR, 0.42)
    add(b808(f, f, BEAT * 0.5), bar * BAR + 1.75 * BEAT, 0.34)
    add(b808(f, note(nxt) if bar % 2 else f * 2 ** (3 / 12), BEAT * 1.5), bar * BAR + 2.5 * BEAT, 0.38)


def kick():
    tt = np.arange(int(0.3 * SR)) / SR
    f = 45 + 160 * np.exp(-tt * 45)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 10)


def clap():
    tt = np.arange(int(0.3 * SR)) / SR
    n = hp(rng.uniform(-1, 1, len(tt)), 900)
    e = np.exp(-tt * 14)
    for d in (0.008, 0.017):  # flams
        e[int(d * SR) :] += 0.6 * np.exp(-tt[: len(tt) - int(d * SR)] * 60)
    return lp(n * e, 6000, 1)


def hat(dec=80):
    tt = np.arange(int(0.06 * SR)) / SR
    return hp(rng.uniform(-1, 1, len(tt)), 7000) * np.exp(-tt * dec)


def tick():
    tt = np.arange(int(0.03 * SR)) / SR
    return np.sin(2 * np.pi * 2400 * tt) * np.exp(-tt * 200)


K, C, HT, TK = kick(), clap(), hat(), tick()

# intro: clock ticks
for k in range(int(2 * BAR / (BEAT / 2))):
    add(TK, k * BEAT / 2, 0.25 if k % 2 == 0 else 0.12, pan=0.2)

for bar in range(4, 19):
    b0 = bar * BAR
    fast = bar >= 16
    # kicks (half-time) / double-time on rapid cards
    kicks = [0, 0.75, 2.5] if not fast else [0, 0.75, 1, 2, 2.5, 3]
    for k in kicks:
        add(K, b0 + k * BEAT, 0.8)
    for c in ([2] if not fast else [1, 3]):
        add(C, b0 + c * BEAT, 0.55)
    # hats in 8ths, 16ths later, triplet rolls at the end of every 2nd bar
    sub = 4 if bar >= 8 else 2
    for k in range(4 * sub):
        if bar % 2 == 1 and k >= 3 * sub and bar >= 6:
            continue
        add(HT, b0 + k * BEAT / sub, 0.18 if k % sub == 0 else 0.1, pan=0.4)
    if bar % 2 == 1 and bar >= 6:
        for k in range(6):
            add(HT, b0 + 3 * BEAT + k * BEAT / 6, 0.08 + 0.02 * k, pan=0.4)

# --- bell melody (bars 10-18)
MEL = [74, None, 77, 76, 74, None, 72, None, 70, None, 69, None, 70, 72, 69, None]
for bar in range(10, 19):
    for k, n in enumerate(MEL):
        if n is None:
            continue
        if bar % 2 == 1 and k >= 8:
            n = n - 2 if k % 3 else n + 3
        tt = np.arange(int(1.2 * SR)) / SR
        f = note(n)
        s = (np.sin(2 * np.pi * f * tt) + 0.4 * np.sin(2 * np.pi * f * 2.76 * tt) * np.exp(-tt * 6)
             + 0.2 * np.sin(2 * np.pi * f * 5.4 * tt) * np.exp(-tt * 12)) * np.exp(-tt * 3.5)
        add(s, bar * BAR + k * BEAT / 2, 0.075, pan=-0.2)
        add(s, bar * BAR + k * BEAT / 2 + 3 * BEAT / 4, 0.03, pan=0.5)  # echo


# --- braam: big detuned brass stack with a falling sub
def braam(length=4.0):
    tt = np.arange(int(length * SR)) / SR
    s = sum(saw(note(n), tt, 0.012, 5) for n in (26, 38, 45, 50, 53)) / 5
    s = np.tanh(3 * s)
    sweep = lp(s, 260, 1) * 0.5 + lp(s, 900, 2) * 0.5
    sub = np.sin(2 * np.pi * (note(26) * (1 + 0.5 * np.exp(-tt * 6))) * tt)
    imp = hp(rng.uniform(-1, 1, len(tt)), 200) * np.exp(-tt * 5)
    return (sweep * 1.3 + sub * 0.8 + imp * 0.4) * adsr(length, 0.02, 2.5)


BR = braam()
add(BR, 2 * BAR, 0.85)
add(BR, 19 * BAR, 0.95)
for bar in (8, 12):  # softer accents on scene changes
    add(BR[: int(2.0 * SR)] * adsr(2.0, 0.01, 1.2), bar * BAR, 0.3)


def riser(length):
    tt = np.arange(int(length * SR)) / SR
    n = rng.uniform(-1, 1, len(tt))
    s = hp(n, 800) * (tt / length) ** 3
    tone = saw(note(62) * (1 + tt / length), tt, 0.01) * (tt / length) ** 2
    return s + 0.25 * lp(tone, 3000, 1)


add(riser(BAR), 1 * BAR, 0.4)
add(riser(1.5 * BAR), 17.5 * BAR, 0.5)

# reverse-ish swell right before each braam: drop-out
for at in (2 * BAR, 19 * BAR):
    i, j = int((at - 0.25) * SR), int(at * SR)
    L[i:j] *= np.linspace(1, 0.2, j - i)
    R[i:j] *= np.linspace(1, 0.2, j - i)

# --- master
mix = np.stack([L, R], axis=1)
fade_in = np.clip(t_all / 1.0, 0, 1)
end = 21.0 * BAR
fade_out = np.clip(1 - (t_all - end) / (DUR - end), 0, 1)
mix *= (fade_in * fade_out)[:, None]
mix = np.tanh(mix * 1.1)
mix /= np.max(np.abs(mix)) / 0.89
pcm = (mix * 32767).astype(np.int16)
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print("music v2", DUR, "s")
