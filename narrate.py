"""Optional voice synthesis from a timed script. Requires a local Supertonic 3 model."""

import argparse
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

import numpy as np
from imageio_ffmpeg import get_ffmpeg_exe
from scipy import signal
from scipy.io import wavfile

from render import cues
from score import RATE

MODEL = "supertonic-3"
VOICE = "M2"
STEPS = 12
SPEED = 0.88


@dataclass(frozen=True)
class Cue:
    number: int
    start: float
    end: float
    text: str


def ffmpeg(*args, input=None, cwd=None):
    return subprocess.run(
        [get_ffmpeg_exe(), "-hide_banner", "-v", "error", *map(str, args)],
        input=input,
        capture_output=True,
        check=True,
        cwd=cwd,
    ).stdout


def filtered(samples, lo, hi, rate=RATE):
    sos = signal.butter(2, (lo, hi), "bandpass", fs=rate, output="sos")
    return signal.sosfilt(sos, samples, axis=0).astype(np.float32)


def rms_level(samples, db):
    rms = np.sqrt(np.mean(samples**2))
    assert rms > 1e-6
    return samples * (10 ** (db / 20) / rms)


def sample_at(seconds):
    return round(seconds * RATE)


@lru_cache(maxsize=1)
def speaker():
    from supertonic import TTS

    tts = TTS(model=MODEL, auto_download=False, intra_op_num_threads=6, inter_op_num_threads=1)
    return tts, tts.get_voice_style(VOICE)


def synthesize(text, number, speed, *, lang="ko"):
    tts, style = speaker()
    np.random.seed(70 + number)
    generated, _ = tts.synthesize(text, style, lang=lang, speed=speed, total_steps=STEPS)
    raw = np.asarray(generated, dtype=np.float32).ravel()
    rate = tts.sample_rate
    raw = filtered(raw, 75, 11500, rate)
    active = np.flatnonzero(np.abs(raw) > np.max(np.abs(raw)) * 0.012)
    if not active.size:
        raise ValueError(f"No speech in cue {number}")
    return rate, raw[max(0, active[0] - round(0.055 * rate)) : active[-1] + round(0.085 * rate)]


def read_aloud(first, *, lang):
    text = " ".join(first.text.split())
    pronunciation = (
        text.replace("“", "")
        .replace("”", "")
        .replace("2학기", "이 학기")
        .replace("2학년", "이 학년")
    )
    start = first.start + 0.065
    window = first.end - start - 0.15
    speed = SPEED if lang == "ko" else 0.94
    if window < 0.25:
        raise ValueError(f"Extend cue {first.number}")
    rate, clip = synthesize(pronunciation, first.number, speed, lang=lang)
    tempo = len(clip) / rate / window
    if tempo > 1.18:
        rate, clip = synthesize(
            pronunciation, first.number, min(1.18, speed * tempo / 1.07), lang=lang
        )
        tempo = len(clip) / rate / window
    stretch = max(1.0, tempo * 1.012) if tempo > 1 else 1.0
    if stretch > 1.5:
        raise ValueError(f"Extend cue {first.number} or shorten its text")
    result = ffmpeg(
        "-f",
        "f32le",
        "-ar",
        rate,
        "-ac",
        1,
        "-i",
        "pipe:0",
        "-af",
        f"atempo={stretch:.5f},aresample={RATE}",
        "-f",
        "f32le",
        "pipe:1",
        input=clip.tobytes(),
    )
    samples = rms_level(np.frombuffer(result, dtype=np.float32), -19.5)
    samples *= min(1.0, 0.83 / np.max(np.abs(samples)))
    fade = np.linspace(0.0, 1.0, sample_at(0.012), dtype=np.float32)
    samples[: len(fade)] *= fade
    samples[-len(fade) :] *= fade[::-1]
    return sample_at(start), samples, stretch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--lang", choices=["ko", "en"], default="en")
    args = parser.parse_args()
    if args.output.exists() or args.output.suffix.lower() != ".wav":
        parser.error("Choose a new .wav output path")
    lines = [Cue(i, *row) for i, row in enumerate(cues(args.script), 1)]
    if not lines or any(a.end > b.start for a, b in pairwise(lines)):
        parser.error("Provide non-overlapping cues in chronological order")
    track = np.zeros(sample_at(lines[-1].end), dtype=np.float32)
    for cue in lines:
        start, samples, _ = read_aloud(cue, lang=args.lang)
        end = start + len(samples)
        if end > sample_at(cue.end):
            raise ValueError(f"Speech overruns cue {cue.number}")
        track[start:end] = samples
    wavfile.write(args.output, RATE, np.rint(track * 32767).astype(np.int16))


if __name__ == "__main__":
    main()
