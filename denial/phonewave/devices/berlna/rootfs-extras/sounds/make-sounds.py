#!/usr/bin/env python3
"""Make berlna's own notification chime and ringtone (original, public domain).

Usage: make-sounds.py OUTDIR   -> OUTDIR/notification.wav, OUTDIR/ringtone.wav
A soft two-note glass/marimba tone: a sine with a few decaying partials.
"""
import math, struct, sys, wave

RATE = 48000

def note(freq, dur, amp=0.5, decay=6.0):
    n = int(RATE * dur)
    partials = ((1.0, 1.0), (2.0, 0.28), (3.01, 0.10), (4.2, 0.05))
    out = []
    for i in range(n):
        t = i / RATE
        attack = min(1.0, t / 0.004)          # 4 ms attack, no click
        env = attack * math.exp(-decay * t)
        s = sum(a * math.sin(2 * math.pi * freq * k * t) * math.exp(-decay * (k - 1) * 0.6 * t)
                for k, a in partials)
        out.append(amp * env * s / 1.43)
    return out

def mix(track, sound, at):
    start = int(RATE * at)
    need = start + len(sound)
    if len(track) < need:
        track.extend([0.0] * (need - len(track)))
    for i, v in enumerate(sound):
        track[start + i] += v

def save(path, track, tail=0.05):
    track = track + [0.0] * int(RATE * tail)
    peak = max(abs(v) for v in track) or 1.0
    gain = 0.89 / peak
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(v * gain * 32767)) for v in track))

out = sys.argv[1]
# Notification: two quick rising notes (B5 -> E6), about 0.6 s.
t = []
mix(t, note(987.77, 0.45, 0.45, 9.0), 0.0)
mix(t, note(1318.51, 0.55, 0.55, 7.5), 0.11)
save(f"{out}/notification.wav", t)
# Ringtone: a gentle 4-note phrase, then a pause; played in a loop (about 2.4 s).
r = []
for i, (f, at) in enumerate(((1318.51, 0.0), (1567.98, 0.16), (1975.53, 0.32), (1567.98, 0.48),
                             (1318.51, 0.80), (1567.98, 0.96), (1975.53, 1.12), (2637.02, 1.28))):
    mix(r, note(f, 0.6, 0.5, 6.5), at)
save(f"{out}/ringtone.wav", r, tail=2.4 - len(r) / RATE if len(r) / RATE < 2.4 else 0.3)
