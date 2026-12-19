"""Optional synthesized keyboard cue for the opening and closing shots."""

import numpy as np
from scipy.io import wavfile
from scipy.signal import fftconvolve

RATE = 48000


def music(voice, output):
    duration = len(voice) / RATE
    # Reprise the opening motif in the final 30 seconds of longer films.
    rng = np.random.default_rng(19)
    rate = 24000
    bed = np.zeros(round(rate * duration))

    def key(at, midi, vel):
        f = 440 * 2 ** ((midi - 69) / 12)
        start = round(at * rate)
        if start >= len(bed):
            return
        t = np.arange(min(7 * rate, len(bed) - start)) / rate
        note = np.zeros_like(t)
        for k, g in enumerate([1, 0.45, 0.155, 0.10, 0.046, 0.021, 0.009], 1):
            hz = f * k * (1 + 0.00006 * (k * k - 1))
            phase = t * 2 * np.pi * hz
            env = g * np.exp(-t * (0.59 + 0.18 * k) * (f / 280) ** 0.34)
            note += env * (0.62 * np.sin(phase) + 0.38 * np.sin(phase * 1.00095))
        bed[start : start + len(t)] += (
            note * vel * (1 - np.exp(-100 * t)) * np.clip((t[-1] - t) / 0.45, 0, 1)
        )

    def phrase(at, notes):
        for d, m, v in notes:
            key(at + d, m, v)

    opening = [
        (0.18, 50, 0.43),
        (0.25, 57, 0.27),
        (0.42, 66, 0.51),
        (1.42, 69, 0.45),
        (2.24, 76, 0.34),
        (3.68, 50, 0.23),
        (3.79, 57, 0.16),
        (4.14, 74, 0.21),
    ]
    phrase(0, opening)
    if duration >= 42:
        phrase(duration - 30, opening)
        phrase(
            duration - 23.55,
            [
                (0, 43, 0.39),
                (0.15, 50, 0.3),
                (0.58, 59, 0.32),
                (1.1, 66, 0.36),
                (2.07, 69, 0.47),
                (3.55, 71, 0.37),
            ],
        )
        phrase(
            duration - 18.9,
            [
                (0, 47, 0.36),
                (0.13, 54, 0.27),
                (0.55, 62, 0.4),
                (1.22, 69, 0.37),
                (2.5, 66, 0.33),
                (3.1, 62, 0.26),
            ],
        )
        phrase(
            duration - 14.4,
            [
                (0, 40, 0.38),
                (0.23, 47, 0.27),
                (0.54, 59, 0.39),
                (1.6, 64, 0.35),
                (2.4, 66, 0.35),
                (3.4, 69, 0.4),
            ],
        )
        phrase(
            duration - 9.95,
            [(0, 45, 0.39), (0.21, 52, 0.32), (0.62, 62, 0.36), (1.52, 64, 0.4), (2.39, 61, 0.26)],
        )
        phrase(
            duration - 6.3,
            [
                (0, 38, 0.44),
                (0.14, 50, 0.29),
                (0.43, 57, 0.3),
                (0.66, 66, 0.37),
                (1.15, 69, 0.27),
                (1.83, 74, 0.30),
            ],
        )
    from scipy.signal import resample_poly

    bed = resample_poly(bed, 2, 1).astype(np.float32)
    bed = np.pad(bed, (0, max(0, len(voice) - len(bed))))[: len(voice)]
    bed *= 0.109 / max(0.001, np.max(np.abs(bed)))
    bed[-RATE * 2 :] *= np.linspace(1, 0, min(len(bed), RATE * 2))
    mix = []
    for ch in (0, 1):
        t = np.arange(int(1.7 * RATE)) / RATE
        impulse = rng.normal(size=len(t)) * np.exp(-4.1 * t) * np.minimum(1, t * 36)
        impulse *= 0.31 / np.linalg.norm(impulse)
        wet = fftconvolve(bed, impulse.astype(np.float32))[: len(bed)]
        mix.append(voice * 1.21 + bed + wet)
    track = np.stack(mix, axis=1)
    track[-RATE:] *= np.linspace(1, 0, min(len(track), RATE))[:, None]
    track = np.clip(track, -0.90, 0.90)
    wavfile.write(output, RATE, (track * 32767).round().astype(np.int16))
