#!/usr/bin/env python3
"""Magnify spots in a frame so pixel coordinates can be read and double-checked.

Each --at becomes one tile with a red cross exactly on that pixel and a thin line every
10 px (100 px when the radius is above 100). If the cross is not on the edge you meant, count lines, correct and run again.
Needs ffmpeg.

    python3 zoom.py frames/v1_tour/t0009.00.jpg --at 380,468 --at 452,943 --out pick.png

White walls: add --boost to stretch the contrast of each tile. To find a spot at all,
start with a large --radius such as 200.
"""
import argparse
import subprocess
import sys

import version

TILE = 480


def main():
    p = argparse.ArgumentParser(description="Magnify spots in a frame to read pixel coordinates.")
    version.flag(p)
    p.add_argument("image")
    p.add_argument("--at", action="append", required=True, metavar="X,Y")
    p.add_argument("--radius", type=int, default=30, help="pixels shown on each side (default 30)")
    p.add_argument("--boost", action="store_true", help="stretch the contrast of each tile, for faint edges such as white on white")
    p.add_argument("--out", default="pick.png")
    a = p.parse_args()
    if not 5 <= a.radius <= TILE // 2:
        p.error(f"--radius must be from 5 to {TILE // 2}")
    k, step = TILE // (2 * a.radius), 100 if a.radius > 100 else 10
    boost = "normalize=smoothing=0," if a.boost else ""
    side = 2 * a.radius * k
    n, chains = len(a.at), []
    for i, at in enumerate(a.at):
        try:
            x, y = (int(round(float(v))) for v in at.split(","))
        except ValueError:
            p.error(f"--at takes X,Y, got {at!r}")
        mid = a.radius * k + k // 2
        # Pad first, so spots at the picture's edge keep the cross in the centre.
        chains.append(f"[0:v]pad=iw+{2 * a.radius}:ih+{2 * a.radius}:{a.radius}:{a.radius}:gray,crop={2 * a.radius}:{2 * a.radius}:{x}:{y}:exact=1,{boost}scale={side}:{side}:flags=neighbor,format=rgb24,"
                      f"drawgrid=w={step * k}:h={step * k}:x={mid % (step * k)}:y={mid % (step * k)}:t=1:c=white@0.45,"
                      f"drawbox=x={mid}:y=0:w=1:h={side}:c=red:t=fill,drawbox=x=0:y={mid}:w={side}:h=1:c=red:t=fill,pad=iw+6:ih:0:0:black[t{i}]")
        print(f"tile {i + 1}: cross at {x},{y}; shows x {x - a.radius} to {x + a.radius - 1}, y {y - a.radius} to {y + a.radius - 1}")
    join = "".join(f"[t{i}]" for i in range(n)) + f"hstack=inputs={n}[o]" if n > 1 else "[t0]null[o]"
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", a.image, "-filter_complex", ";".join(chains + [join]), "-map", "[o]", "-frames:v", "1", a.out], check=True)
    except FileNotFoundError:
        sys.exit("zoom: ffmpeg not found")
    except subprocess.CalledProcessError:
        sys.exit("zoom: ffmpeg could not read the image or the spot lies outside it")
    print(f"→ {a.out}")


if __name__ == "__main__":
    main()
