"""Render a JSON storyboard to H.264 video with optional motion, sound and captions."""

import argparse
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from imageio_ffmpeg import get_ffmpeg_exe
from scipy.io import wavfile

from score import RATE, music
from storyboard import Storyboard


def seconds(stamp):
    h, m, s = stamp.replace(",", ".").split(":")
    return 3600 * int(h) + 60 * int(m) + float(s)


def cues(path):
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").strip()):
        index, times, *lines = block.splitlines()
        start, end = map(seconds, times.split(" --> "))
        if not lines or not 0 <= start < end:
            raise ValueError(f"Invalid subtitle {index}")
        yield start, end, "\n".join(lines)


def stamp(t):
    minutes, cs = divmod(round(t * 100), 6000)
    return f"{minutes // 60}:{minutes % 60:02}:{cs // 100:02}.{cs % 100:02}"


def captions(spec, srt, total, work):
    """Use a fixed design grid. User text is plain text, never ASS commands."""
    font = spec.get("font", "Arial")
    if not re.fullmatch(r"[\w .-]+", font):
        raise ValueError("Use a font family name")
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1280",
        "PlayResY: 720",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
    ]
    for name, size, align, color in (
        ("Caption", 36, 2, "FAF8F3"),
        ("Title", 68, 7, "FAF8F3"),
        ("Role", 35, 5, "BFDFFF"),
        ("Name", 60, 5, "FAF8F3"),
        ("Details", 32, 5, "FAF8F3"),
    ):
        lines.append(
            f"Style: {name},{font},{size},&H00{color},&H00FFFFFF,&H00201916,&H700C0E10,-1,0,0,0,100,100,0,0,1,2,1,{align},74,74,52,1"
        )
    lines.extend(
        [
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    def event(a, b, style, text, options=""):
        if not 0 <= a < b <= total or stamp(a) == stamp(b):
            raise ValueError("Subtitle or credit outside timeline")
        if any(c in text for c in "{}\\"):
            raise ValueError("Only plain text is supported")
        text = r"\N".join(text.splitlines())
        lines.append(f"Dialogue: 0,{stamp(a)},{stamp(b)},{style},,0,0,0,,{options}{text}")

    opening = spec.get("title_seconds", 2.5) if spec.get("title") else 0
    if opening:
        event(0, opening, "Title", spec["title"], r"{\fad(350,400)}")
    if srt:
        for a, b, text in cues(srt):
            if a < opening or b > spec["duration_seconds"]:
                raise ValueError("Keep subtitles after the title and before the credits")
            event(a, b, "Caption", text)
    cursor = spec["duration_seconds"]
    for card in spec.get("credits", []):
        end = cursor + card["seconds"]
        details = card.get("lines", [])
        if len(details) > 5 or card["seconds"] < 1:
            raise ValueError("Each card needs at least one second and up to five detail lines")
        for style, y, text in [
            ("Role", 130, card["role"]),
            ("Name", 222, card["name"]),
            ("Details", 435, "\n".join(details)),
        ]:
            if text:
                event(cursor, end, style, text, rf"{{\pos(640,{y})\fad(400,450)}}")
        cursor = end
    (work / "text.ass").write_text("\n".join(lines) + "\n", encoding="utf-8")


def soundtrack(audio, score, work, length, total):
    voice = np.zeros(round(RATE * total), dtype=np.float32)
    if audio:
        data = subprocess.check_output(
            [
                get_ffmpeg_exe(),
                "-v",
                "error",
                "-i",
                str(audio.resolve()),
                "-vn",
                "-ar",
                str(RATE),
                "-ac",
                "1",
                "-f",
                "f32le",
                "-",
            ]
        )
        raw = np.frombuffer(data, dtype="<f4")
        if len(raw) > round(RATE * length) + RATE // 20:
            raise ValueError("Narration exceeds the storyboard")
        voice[: min(len(raw), len(voice))] = raw[: len(voice)]
    if score:
        music(voice, work / "sound.wav")
    else:
        wavfile.write(work / "sound.wav", RATE, np.int16(np.clip(voice, -1, 1) * 32767))


def render(cut, spec, fps, work, sound):
    width, height = cut.resolution
    duration = spec["duration_seconds"]
    tail = sum(card["seconds"] for card in spec.get("credits", []))
    total = duration + tail
    frames = round(total * fps)
    ff = get_ffmpeg_exe()
    cmd = [
        ff,
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "-",
    ]
    if sound:
        cmd += ["-i", "sound.wav", "-c:a", "aac", "-b:a", "160k"]
    filters = []
    if tail:
        filters += [
            f"tpad=stop_mode=clone:stop={frames - round(duration * fps)}",
            f"drawbox=color=black@0.52:t=fill:enable='gte(t,{duration})'",
        ]
    filters += ["ass=text.ass"]
    if tail:
        filters.append(f"fade=t=out:st={total - 0.45}:d=0.45")
    cmd += [
        "-vf",
        ",".join(filters),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "movie.mp4",
    ]
    with subprocess.Popen(cmd, cwd=work, stdin=subprocess.PIPE) as writer:
        try:
            for i, shot in enumerate(cut.shots):
                count = round(shot["end"] * fps) - round(shot["start"] * fps)
                if count < 1:
                    raise ValueError("Scene shorter than one frame")
                for j in range(count):
                    writer.stdin.write(cut.frame(i, j / fps).tobytes())
            writer.stdin.close()
            if writer.wait():
                raise RuntimeError("Video export failed")
        except BaseException:
            if writer.poll() is None:
                writer.kill()
            raise
    check = subprocess.check_output(
        [
            ff,
            "-v",
            "error",
            "-xerror",
            "-progress",
            "pipe:1",
            "-i",
            "movie.mp4",
            "-map",
            "0:v:0",
            "-f",
            "null",
            "-",
        ],
        cwd=work,
    )
    if int(re.findall(rb"frame=(\d+)", check)[-1]) != frames:
        raise ValueError("Unexpected frame count")
    print(f"Verified {frames} frames at {fps} fps")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("storyboard", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fps", type=int, choices=[24, 30])
    parser.add_argument("--motion", type=Path)
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--srt", type=Path)
    parser.add_argument("--music", action="store_true")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".mp4" or args.output.exists():
        parser.error("Choose a new .mp4 output path")
    spec = json.loads(args.storyboard.read_text(encoding="utf-8-sig"))
    fps = args.fps or spec.get("fps", 30)
    if fps not in (24, 30):
        parser.error("Choose 24 or 30 fps")
    folder = args.storyboard.parent
    if args.motion:
        from motion import MotionCut

        actions = json.loads(args.motion.read_text(encoding="utf-8-sig"))
        cut = MotionCut(spec, folder, actions, args.motion.parent)
    else:
        cut = Storyboard(spec, folder)
    duration = spec["duration_seconds"]
    total = duration + sum(card["seconds"] for card in spec.get("credits", []))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent.resolve()) as folder:
        work = Path(folder)
        captions(spec, args.srt, total, work)
        sound = bool(args.audio or args.music)
        if sound:
            soundtrack(args.audio, args.music, work, duration, total)
        render(cut, spec, fps, work, sound)
        (work / "movie.mp4").replace(args.output)


if __name__ == "__main__":
    main()
