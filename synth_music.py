#!/usr/bin/env python3
"""Astral Age v3 — 3 new procedural soundtracks, 60.0 s, 48 kHz stereo.
Fixed seed 1987. No samples, no downloads, no borrowed music.
Picture unchanged: same 8 shots / cuts at 9.0/16.5/23.0/28.0/36.0/43.0/49.0 s.
"""
import numpy as np, os
SR = 48000
DUR = 60.0
N = int(SR * DUR)
rng = np.random.default_rng(1987)
OUT = os.path.dirname(os.path.abspath(__file__))
CUTS = [9.0, 16.5, 23.0, 28.0, 36.0, 43.0, 49.0]
BELL_FREQS = [880.0, 987.77, 1108.73, 1174.66, 1318.51, 1568.0, 1760.0]
t = np.arange(N) / SR

def env_adsr(n, attack, release, sustain=1.0):
    e = np.ones(n)
    a = int(attack * SR); r = int(release * SR)
    if a > 0: e[:a] = np.linspace(0, 1, a)
    if r > 0: e[-r:] = np.linspace(1, 0, r)
    return e

def add(mix, sig, start, pan=0.0):
    s = int(start * SR)
    if s >= N: return
    seg = sig[:max(0, N - s)]
    l = seg * (1 - max(0, pan) * 0.4)
    r = seg * (1 - max(0, -pan) * 0.4)
    mix[0, s:s+len(seg)] += l
    mix[1, s:s+len(seg)] += r

def tone(freq, dur, amp, attack=0.01, release=None, harmonics=((1, 1.0),)):
    n = int(dur * SR)
    tt = np.arange(n) / SR
    sig = np.zeros(n)
    for mult, a in harmonics:
        sig += a * np.sin(2 * np.pi * freq * mult * tt)
    rel = release if release is not None else dur * 0.6
    e = np.ones(n)
    a = int(attack * SR)
    if a > 0: e[:a] = np.linspace(0, 1, a)
    # exponential decay tail
    e *= np.exp(-tt / max(rel, 0.05))
    return sig * e * amp

def pad_chord(freqs, start, dur, amp, pan=0.0):
    n = int(dur * SR)
    tt = np.arange(n) / SR
    sig = np.zeros(n)
    for i, f in enumerate(freqs):
        det = 1.0 + (0.0015 if i % 2 else -0.0015)
        sig += np.sin(2 * np.pi * f * det * tt) + 0.4 * np.sin(2 * np.pi * f * 2 * tt)
    sig /= max(1, len(freqs))
    e = env_adsr(n, 1.5, 2.0)
    return sig * e * amp, start, pan

def bell(freq, amp=0.25):
    n = int(2.5 * SR); tt = np.arange(n) / SR
    sig = (np.sin(2*np.pi*freq*tt) * np.exp(-tt/0.9)
           + 0.5*np.sin(2*np.pi*freq*2.76*tt) * np.exp(-tt/0.5)
           + 0.25*np.sin(2*np.pi*freq*5.40*tt) * np.exp(-tt/0.25))
    return sig * amp

def riser(start, dur, f0=200.0, f1=1400.0, amp=0.18):
    n = int(dur * SR); tt = np.arange(n) / SR
    phase = 2 * np.pi * (f0 * tt + (f1 - f0) * tt**2 / (2 * dur))
    sig = np.sin(phase) * (tt / dur) ** 2
    noise = rng.standard_normal(n)
    noise = np.convolve(noise, np.ones(64)/64, mode='same')  # softened
    sig += 0.6 * noise * (tt / dur) ** 2
    return sig * amp

def sparkle(start, notes, step=0.12, amp=0.12):
    for i, f in enumerate(notes):
        yield tone(f, 1.2, amp, attack=0.005, release=0.5,
                   harmonics=((1, 1.0), (2, 0.4))), start + i * step, 0.3 if i % 2 else -0.3

def bells(mix, amp):
    for f, c in zip(BELL_FREQS, CUTS):
        add(mix, bell(f, amp), c, pan=0.0)

def finish(mix, name):
    # fade in 1 s / fade out 2 s
    fi = int(1.0 * SR); fo = int(2.0 * SR)
    mix[:, :fi] *= np.linspace(0, 1, fi)
    mix[:, -fo:] *= np.linspace(1, 0, fo)
    peak = np.max(np.abs(mix))
    mix *= 0.89 / peak
    wav = (np.clip(mix, -1, 1).T * 32767).astype(np.int16)
    import wave
    p = os.path.join(OUT, name)
    with wave.open(p, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(wav.tobytes())
    rms = float(np.sqrt(np.mean(mix**2)))
    print(f"{name}: peak {peak:.3f} -> normalised, RMS {rms:.4f} ({20*np.log10(rms+1e-9):.1f} dBFS)")
    return p

# ---------------- Variant A: Synthwave drive, A minor, 100 BPM ----------------
def build_A():
    mix = np.zeros((2, N))
    chords = [  # per shot: root, triad (Hz)
        ([110.0, 261.63, 329.63], 9.0),   # Am
        ([87.31, 220.0, 261.63], 7.5),   # F
        ([130.81, 329.63, 392.0], 6.5),   # C
        ([98.0, 246.94, 293.66], 5.0),    # G (quiet shot)
        ([110.0, 261.63, 329.63], 8.0),   # Am portal
        ([87.31, 220.0, 261.63], 7.0),    # F
        ([130.81, 329.63, 392.0], 6.0),   # C phoenix
        ([110.0, 261.63, 329.63], 11.0),  # Am dawn
    ]
    starts = [0, 9.0, 16.5, 23.0, 28.0, 36.0, 43.0, 49.0]
    for (freqs, dur), s in zip(chords, starts):
        amp = 0.10 if s != 23.0 else 0.06
        sig, _, _ = pad_chord(freqs, s, dur, amp)
        add(mix, sig, s)
    # bass pulse: quarter notes 0.6 s, root an octave below chord root
    for (freqs, dur), s in zip(chords, starts):
        root = freqs[0]
        nbeats = int(dur / 0.6)
        for b in range(nbeats):
            amp = 0.26 if s != 23.0 else 0.14
            add(mix, tone(root, 0.55, amp, attack=0.01, release=0.4,
                          harmonics=((1, 1.0), (3, 0.3))), s + b * 0.6)
    # arpeggio: 8th notes 0.3 s, chord tones up/down, alternating pan
    arp_notes = {
        0: [220.0, 261.63, 329.63, 440.0], 1: [174.61, 220.0, 261.63, 349.23],
        2: [261.63, 329.63, 392.0, 523.25], 3: [196.0, 246.94, 293.66, 392.0],
        4: [220.0, 261.63, 329.63, 440.0], 5: [174.61, 220.0, 261.63, 349.23],
        6: [261.63, 329.63, 392.0, 523.25], 7: [220.0, 261.63, 329.63, 440.0],
    }
    for si, s in enumerate(starts):
        dur = chords[si][1]
        pat = arp_notes[si]
        for k in range(int(dur / 0.3)):
            f = pat[k % 4] if (k // 4) % 2 == 0 else pat[3 - (k % 4)]
            add(mix, tone(f, 0.28, 0.11, attack=0.005, release=0.2,
                          harmonics=((1, 1.0), (2, 0.5))), s + k * 0.3,
                pan=0.4 if k % 2 else -0.4)
    # lead melody: phrase returns in shot 1 and shot 8, fuller in shot 5
    lead1 = [(1.0, 440.0, 0.6), (1.6, 523.25, 0.6), (2.2, 659.25, 1.2),
             (3.4, 587.33, 0.6), (4.0, 523.25, 0.6), (4.6, 440.0, 1.2),
             (6.0, 392.0, 0.6), (6.6, 440.0, 1.2)]
    for st, f, d in lead1:
        add(mix, tone(f, d, 0.22, attack=0.02, release=0.5,
                      harmonics=((1, 1.0), (2, 0.35))), st, pan=0.1)
    lead5 = [(28.5, 659.25, 0.5), (29.0, 783.99, 0.5), (29.5, 880.0, 0.5),
             (30.0, 783.99, 0.5), (30.5, 659.25, 0.5), (31.0, 587.33, 0.5),
             (31.5, 523.25, 1.0), (33.0, 659.25, 0.5), (33.5, 783.99, 1.0)]
    for st, f, d in lead5:
        add(mix, tone(f, d, 0.24, attack=0.02, release=0.5,
                      harmonics=((1, 1.0), (2, 0.35))), st, pan=0.1)
    for st, f, d in lead1:
        add(mix, tone(f, d, 0.22, attack=0.02, release=0.5,
                      harmonics=((1, 1.0), (2, 0.35))), 49.0 + st, pan=0.1)
    # riser before portal, sparkle after portal + at dawn
    add(mix, riser(26.0, 2.0, 200, 1400, 0.16), 26.0)
    for sig, st, pan in sparkle(36.2, [1046.5, 1318.5, 1568.0, 2093.0], 0.12, 0.12):
        add(mix, sig, st, pan=pan)
    bells(mix, 0.25)
    return finish(mix, "music-A-synthwave.wav")

# ---------------- Variant B: New Age ambient, musical, C major ----------------
def build_B():
    mix = np.zeros((2, N))
    chords = [([130.81, 164.81, 196.0, 246.94], 9.0),   # Cmaj7
              ([110.0, 130.81, 164.81, 196.0], 7.5),    # Am7
              ([87.31, 110.0, 130.81, 164.81], 6.5),    # Fmaj7
              ([98.0, 123.47, 146.83, 164.81], 5.0),    # G6
              ([130.81, 164.81, 196.0, 246.94], 8.0),
              ([110.0, 130.81, 164.81, 196.0], 7.0),
              ([87.31, 110.0, 130.81, 164.81], 6.0),
              ([130.81, 164.81, 196.0, 246.94], 11.0)]
    starts = [0, 9.0, 16.5, 23.0, 28.0, 36.0, 43.0, 49.0]
    for (freqs, dur), s in zip(chords, starts):
        sig, _, _ = pad_chord(freqs, s, dur, 0.14)
        add(mix, sig, s)
    # low drone, glides up into the portal (23-36 s)
    n = int(36 * SR); tt = np.arange(n) / SR
    freq = np.where(tt < 23, 65.41, 65.41 + (98.0 - 65.41) * np.clip((tt - 23) / 13, 0, 1))
    phase = 2 * np.pi * np.cumsum(freq) / SR
    drone = np.sin(phase) * 0.11 * np.minimum(1, tt / 3)
    add(mix, drone, 0.0)
    # one answering phrase per shot (pluck/bell, long decay, melody ABOVE pad)
    phrases = {
        0: [(0.8, 329.63, 2.0), (2.8, 392.0, 2.0), (4.8, 523.25, 3.0)],
        1: [(9.8, 293.66, 2.0), (11.8, 329.63, 2.0), (13.8, 392.0, 2.5)],
        2: [(17.3, 523.25, 1.5), (18.8, 493.88, 1.5), (20.3, 440.0, 2.0)],
        3: [(24.5, 329.63, 3.5)],  # pause: one note, then space
        4: [(28.8, 523.25, 1.5), (30.3, 587.33, 1.5), (31.8, 659.25, 1.5), (33.3, 783.99, 2.5)],
        5: [(36.8, 440.0, 2.0), (38.8, 392.0, 2.0), (40.8, 329.63, 2.5)],
        6: [(43.8, 1046.5, 1.5), (45.3, 987.77, 1.5), (46.8, 783.99, 2.0)],
        7: [(49.8, 329.63, 2.5), (52.3, 392.0, 2.5), (54.8, 523.25, 4.5)],
    }
    for si, notes in phrases.items():
        for st, f, d in notes:
            add(mix, tone(f, d, 0.30, attack=0.01, release=1.8,
                          harmonics=((1, 1.0), (2, 0.45), (3, 0.15))), st, pan=0.15)
    # riser before portal (quieter, airy), shimmer after phoenix
    add(mix, riser(26.0, 2.0, 150, 900, 0.10), 26.0)
    for sig, st, pan in sparkle(43.5, [1568.0, 2093.0, 2637.0], 0.25, 0.08):
        add(mix, sig, st, pan=pan)
    bells(mix, 0.20)
    return finish(mix, "music-B-newage.wav")

# ---------------- Variant C: Starfall dream, E major, music-box ----------------
def build_C():
    mix = np.zeros((2, N))
    chords = [([82.41, 164.81, 207.65, 246.94], 9.0),
              ([110.0, 164.81, 207.65, 246.94], 7.5),
              ([123.47, 185.0, 246.94, 311.13], 6.5),
              ([82.41, 164.81, 207.65, 246.94], 5.0),
              ([82.41, 164.81, 207.65, 246.94], 8.0),
              ([110.0, 164.81, 207.65, 246.94], 7.0),
              ([123.47, 185.0, 246.94, 311.13], 6.0),
              ([82.41, 164.81, 207.65, 246.94], 11.0)]
    starts = [0, 9.0, 16.5, 23.0, 28.0, 36.0, 43.0, 49.0]
    for (freqs, dur), s in zip(chords, starts):
        sig, _, _ = pad_chord(freqs, s, dur, 0.07)
        add(mix, sig, s)
    # soft bass, half notes
    for (freqs, dur), s in zip(chords, starts):
        for b in range(int(dur / 1.2)):
            add(mix, tone(freqs[0], 1.1, 0.14, attack=0.02, release=0.8,
                          harmonics=((1, 1.0), (2, 0.2))), s + b * 1.2)
    # music-box theme: E F# G# B A G# F# E, gentle 8ths
    theme = [659.25, 739.99, 830.61, 987.77, 880.0, 830.61, 739.99, 659.25]
    def play_theme(start, step=0.45, amp=0.26, octave=1.0):
        for i, f in enumerate(theme):
            add(mix, tone(f * octave, 0.9, amp, attack=0.003, release=0.6,
                          harmonics=((1, 1.0), (3, 0.35), (5, 0.1))), start + i * step,
                pan=0.3 if i % 2 else -0.3)
    play_theme(0.5)
    play_theme(9.5)
    play_theme(16.8, amp=0.24)
    # shot 4: pause — only two sparse notes
    add(mix, tone(659.25, 1.5, 0.22, attack=0.003, release=0.8,
                  harmonics=((1, 1.0), (3, 0.35))), 24.0)
    add(mix, tone(987.77, 1.5, 0.20, attack=0.003, release=0.8,
                  harmonics=((1, 1.0), (3, 0.35))), 26.5)
    # rising arpeggio into the portal 23-36 s
    arp = [329.63, 415.30, 493.88, 659.25, 830.61, 987.77, 1318.5]
    for k in range(28):
        f = arp[k % len(arp)] * (2 if k >= 21 else 1)
        add(mix, tone(f, 0.7, 0.16, attack=0.005, release=0.4,
                      harmonics=((1, 1.0), (2, 0.4))), 28.0 + k * 0.28,
            pan=0.35 if k % 2 else -0.35)
    play_theme(36.5, amp=0.22)
    play_theme(43.5, amp=0.24, octave=1.0)
    play_theme(49.5, amp=0.26)
    # high shimmer throughout, very light
    for st in np.arange(0, 60, 3.0):
        add(mix, tone(2637.0, 1.5, 0.03, attack=0.3, release=1.0), float(st))
    # riser before portal, sparkle after portal, soft chime ending
    add(mix, riser(26.0, 2.0, 300, 1800, 0.12), 26.0)
    for sig, st, pan in sparkle(36.2, [1318.5, 1760.0, 2093.0, 2637.0], 0.15, 0.10):
        add(mix, sig, st, pan=pan)
    for i, f in enumerate([2637.0, 1975.5, 1661.2, 1318.5]):
        add(mix, tone(f, 2.0, 0.18, attack=0.005, release=1.2,
                      harmonics=((1, 1.0), (2, 0.4))), 57.0 + i * 0.7)
    bells(mix, 0.22)
    return finish(mix, "music-C-starfall.wav")

if __name__ == "__main__":
    for fn in (build_A, build_B, build_C):
        fn()
    print("done")
