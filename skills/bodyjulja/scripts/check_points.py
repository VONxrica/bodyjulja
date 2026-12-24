#!/usr/bin/env python3
"""Draw everything picked in shots.json over the photos, so a wrong point can be seen.

A line that was picked along an edge is drawn across the whole picture. If it leaves its
edge anywhere, one of its two points is wrong, and every length from that shot with it.
The script also looks for a clearer edge next to each of these lines and names the lines
that seem to miss it. Needs ffmpeg.

    python3 check_points.py shots.json --out check
"""
import argparse
import json
import math
import pathlib
import subprocess
import sys

import version

RED, ORANGE, BLUE, GREEN, PINK, YELLOW, CYAN = (255, 30, 30), (255, 140, 0), (30, 90, 255), (0, 170, 60), (230, 0, 200), (240, 210, 0), (0, 200, 220)
AROUND, STEP = 80, 4  # px in a 1,600 px picture: how far either end is moved when looking for a clearer edge, and in what steps
TILTED = 16           # px: a clearer line that is merely shifted is usually the other side of a skirting or frame, so it is left alone


def marks(shot):
    """[(what, colour, point, point, draw it across the whole picture)]"""
    out, hz = [], shot.get("horizon") or {}
    out += [(f"horizon.{k}", c, a, b, True) for k, c in (("lines", RED), ("lines_2", ORANGE)) for a, b in hz.get(k, [])]
    if "vertical" in shot:
        out.append(("vertical", BLUE, *shot["vertical"], True))
    ref = shot.get("reference") or {}
    if "base" in ref and "top" in ref:
        out.append(("reference", GREEN, ref["base"], ref["top"], False))
    out += [(f"heights.{n}", GREEN, h["base"], h["top"], False) for n, h in shot.get("heights", {}).items()]
    out += [(f"{k}.{n}", PINK, a, b, False) for k in ("floor_spans", "ceiling_spans") for n, (a, b) in shot.get(k, {}).items()]
    for n, w in shot.get("on_wall", {}).items():
        (x0, y0), (x1, y1) = w["points"]
        out.append((f"on_wall.{n}.floor_line", YELLOW, *w["floor_line"], True))
        out.append((f"on_wall.{n}.points", PINK, [x0, y0], [x1, y1], False))
    return out


def contrast(gray, width, height, a, b, side):
    """How steadily one side of a line is brighter than the other: about 0 for bare wall, up to 6 along a clean edge."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    size = math.hypot(dx, dy)
    ux, uy, total, seen = -dy / size * side, dx / size * side, 0, 0
    for i in range(40):
        t = 0.05 + 0.9 * i / 39
        x, y = a[0] + dx * t, a[1] + dy * t
        x0, y0, x1, y1 = int(x + ux + .5), int(y + uy + .5), int(x - ux + .5), int(y - uy + .5)
        if min(x0, x1, y0, y1) >= 0 and max(x0, x1) < width and max(y0, y1) < height:
            total += max(-6, min(6, gray[y0 * width + x0] - gray[y1 * width + x1]))  # capped, so that one dark object does not decide
            seen += 1
    return abs(total) / seen if seen >= 20 else 0.0


def clearer(gray, width, height, a, b):
    """The two points of a clearly better edge that runs at another angle close to this line, or None."""
    unit = max(width, height) / 1600
    size = math.hypot(b[0] - a[0], b[1] - a[1])
    if size < 60 * unit:
        return None
    ux, uy = -(b[1] - a[1]) / size, (b[0] - a[0]) / size
    moved = lambda p, k: (p[0] + ux * k * unit, p[1] + uy * k * unit)
    score = lambda i, j: contrast(gray, width, height, moved(a, i), moved(b, j), 4 * unit)
    mine = max(score(i, j) for i in (-4, 0, 4) for j in (-4, 0, 4))
    steps = range(-AROUND, AROUND + 1, STEP)
    best, i, j = max((score(i, j) * (1 - 0.3 * max(abs(i), abs(j)) / AROUND), i, j) for i in steps for j in steps)
    if best < 1.5 or mine > 0.75 * best or abs(i - j) <= TILTED:
        return None
    return [[round(v) for v in moved(p, k)] for p, k in ((a, i), (b, j))]


def draw(pixels, width, height, a, b, colour, whole, thick):
    """A line from a to b, or right across the picture; its two points get a cross."""
    def dot(x, y, r):
        for yy in range(max(0, int(y) - r), min(height, int(y) + r + 1)):
            for xx in range(max(0, int(x) - r), min(width, int(x) + r + 1)):
                pixels[3 * (yy * width + xx):3 * (yy * width + xx) + 3] = bytes(colour)
    dx, dy = b[0] - a[0], b[1] - a[1]
    size = max(abs(dx), abs(dy))
    if size:
        reach = range(-2 * int(max(width, height)), 2 * int(max(width, height))) if whole else range(int(size) + 1)
        for i in reach:
            x, y = a[0] + dx * i / size, a[1] + dy * i / size
            if 0 <= x < width and 0 <= y < height:
                dot(x, y, thick // 2)
    for x, y in (a, b):
        for i in range(-6 * thick, 6 * thick + 1):
            for u, v in ((x + i, y), (x, y + i)):
                if 0 <= u < width and 0 <= v < height:
                    dot(u, v, thick // 2)


def main():
    p = argparse.ArgumentParser(description="Draw the picked points and lines over the photos.")
    version.flag(p)
    p.add_argument("shots")
    p.add_argument("--photo", action="append", default=[], help="the pictures in the order of the shots, for shots that do not name one")
    p.add_argument("--out", default="check", help="folder for the pictures (default: check)")
    a = p.parse_args()
    here = pathlib.Path(a.shots)
    try:
        shots = json.loads(here.read_text(encoding="utf-8"))["shots"]
    except (OSError, ValueError, KeyError, TypeError) as e:
        sys.exit(f"check_points: cannot read {here}: {e}")
    out, spare = pathlib.Path(a.out), list(a.photo)
    out.mkdir(parents=True, exist_ok=True)
    for i, shot in enumerate(shots, 1):
        name = shot.get("name", f"shot {i}")
        photo = here.parent / shot["photo"] if "photo" in shot else pathlib.Path(spare.pop(0)) if spare else None
        if photo is None:
            print(f"{name}: no \"photo\" named; add it to the shot or pass --photo")
            continue
        width, height = shot["image"]
        try:
            raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(photo), "-vf", f"scale={width}:{height}", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                 capture_output=True, check=True).stdout
        except FileNotFoundError:
            sys.exit("check_points: ffmpeg not found")
        except subprocess.CalledProcessError:
            sys.exit(f"check_points: cannot read {photo}")
        gray = [(raw[k] + 2 * raw[k + 1] + raw[k + 2]) // 4 for k in range(0, 3 * width * height, 3)]
        pixels, thick, doubts = bytearray(raw), 1 + 2 * (max(width, height) // 1600), []
        try:
            for what, colour, p0, p1, whole in marks(shot):
                draw(pixels, width, height, p0, p1, colour, whole, thick)
                better = clearer(gray, width, height, p0, p1) if whole else None
                if better:
                    draw(pixels, width, height, *better, CYAN, False, thick)
                    doubts.append(f"  ! {what} {p0} to {p1} does not follow the clearest edge there; {better[0]} to {better[1]} (cyan) fits better. Zoom in on both ends.")
        except (KeyError, TypeError, ValueError) as e:
            sys.exit(f"check_points: {name}: a point is missing or not [x, y] ({e})")
        target = out / f"check-{i}.png"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-i", "-", str(target)], input=bytes(pixels), check=True)
        print(f"{name} → {target}")
        print("\n".join(dict.fromkeys(doubts)) or "  every line follows an edge")
    print("red, orange: horizon lines · blue: vertical · yellow: floor lines (all drawn across the picture) · green: heights · pink: spans and points")


if __name__ == "__main__":
    main()
