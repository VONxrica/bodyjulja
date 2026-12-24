#!/usr/bin/env python3
"""Pull still frames out of room-tour videos, plus one contact sheet per video.

Look at the contact sheets first to find useful moments, then open only those frames.
Frame names carry the timestamp in seconds (t0009.50.jpg). Needs ffmpeg.

    python3 extract_frames.py tour1.mp4 tour2.mp4 --out frames
    python3 extract_frames.py tour1.mp4 --out frames --start 8 --end 10 --fps 10   # zoom in on a moment
"""
import argparse
import math
import shutil
import subprocess
import sys
from pathlib import Path

import version


def main():
    p = argparse.ArgumentParser(description="Extract timestamped frames and a contact sheet from videos.")
    version.flag(p)
    p.add_argument("videos", nargs="+")
    p.add_argument("--out", default="frames")
    p.add_argument("--fps", type=float, default=2.0)
    p.add_argument("--start", type=float, default=0.0, help="seconds")
    p.add_argument("--end", type=float, help="seconds")
    p.add_argument("--columns", type=int, default=6)
    a = p.parse_args()
    if not shutil.which("ffmpeg"):
        sys.exit("extract_frames: ffmpeg not found (brew install ffmpeg / apt install ffmpeg)")
    for n, video in enumerate(a.videos, 1):
        src = Path(video)
        if not src.is_file():
            sys.exit(f"extract_frames: {src} not found")
        dest = Path(a.out) / f"v{n}_{src.stem[:24]}"
        dest.mkdir(parents=True, exist_ok=True)
        for old in dest.glob("_raw_*.jpg"):
            old.unlink()
        span = ["-ss", str(a.start)] + (["-to", str(a.end)] if a.end else [])
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *span, "-i", str(src), "-vf", f"fps={a.fps}:round=up", "-q:v", "2", str(dest / "_raw_%05d.jpg")], check=True)
        frames = []
        for i, f in enumerate(sorted(dest.glob("_raw_*.jpg"))):
            frames.append(f.rename(dest / f"t{a.start + i / a.fps:07.2f}.jpg"))
        if not frames:
            sys.exit(f"extract_frames: no frames in {src}; check --start and --end")
        rows = math.ceil(len(frames) / a.columns)
        listing = dest / "_sheet.txt"
        listing.write_text("".join(f"file '{f.name}'\nduration 1\n" for f in frames))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-i", str(listing), "-vf", f"fps=1,scale=220:-2,tile={a.columns}x{rows}:padding=6:color=white",
                        "-frames:v", "1", "-q:v", "4", str(dest / "sheet.jpg")], check=True)
        listing.unlink()
        print(f"{dest}/sheet.jpg  {len(frames)} frames, {a.columns} per row, left to right from {a.start:g}s, one every {1 / a.fps:.2f}s")


if __name__ == "__main__":
    main()
