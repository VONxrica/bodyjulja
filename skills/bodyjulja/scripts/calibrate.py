#!/usr/bin/env python3
"""Turn pixel positions in ordinary photos into millimetres, using a person of known height.

Why not simply multiply by a pixel ratio? Nobody stands perfectly flush with a wall, and
a body 15 cm closer to the camera looks bigger than the wall behind it. This script places
every point on the floor first, so that error cancels out. Each result comes with a ±
figure obtained by disturbing clicks, focal length and camera tilt many times over, in all
photos together, so an error in the first photo carries into the ones that build on it.

    python3 calibrate.py shots.json            # human-readable table
    python3 calibrate.py shots.json --json     # for writing into room.json

See references/calibration.md for how to pick the points.
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

import version

RUNS = 1500
COVER = 0.95             # share of the simulated runs each ± has to contain
EDGE = 50.0  # mm; things on a wall have a frame, and agents who picked the wrong side of it were off by up to its width
AGAIN = " (ceiling)"  # marks the second of two measurements of one length in one shot
MIN_RELATIVE_TOL = 0.035  # lens distortion, posture and skirting are not in the simulation
CLICK = 0.0025           # how far off a picked point is, as a share of the picture's long side
SENSOR = 34.6            # mm: a 4:3 picture this wide has the diagonal of 35 mm film, which is how phones state focal length
LENS = (26.0, 0.10)      # main camera of a phone when nothing better is known: 35 mm equivalent, relative spread
LENS_STATED, LENS_EXACT = 0.03, 0.02  # spread when the photo file or the user states it
WIDE = 20.0              # below this the picture comes from an ultra-wide lens, which bends straight edges


class ShotError(Exception):
    pass


def dot(a, b): return sum(x * y for x, y in zip(a, b))
def add(a, b, k=1.0): return [x + k * y for x, y in zip(a, b)]
def scale(a, k): return [x * k for x in a]
def cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
def norm(a): return math.sqrt(dot(a, a))


def intersect(l1, l2):
    (x1, y1), (x2, y2) = l1
    (x3, y3), (x4, y4) = l2
    den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(den) < 1e-6:
        raise ShotError("the two horizon lines are parallel in the image; pick edges that visibly converge, or give horizon.y")
    p, q = x1 * y2 - y1 * x2, x3 * y4 - y3 * x4
    return (p * (x3 - x4) - (x1 - x2) * q) / den, (p * (y3 - y4) - (y1 - y2) * q) / den


class Camera:
    """Single view with a known horizon. Lengths are in units of camera height."""

    def __init__(self, size, focal, horizon, vertical, roll):
        self.cx, self.cy, self.f = size[0] / 2.0, size[1] / 2.0, focal
        vp = intersect(*horizon["lines"]) if "lines" in horizon else (self.cx, horizon["y"])
        if "lines_2" in horizon:
            # Vanishing points of two walls at a right angle fix the focal length and the tilt.
            vp2 = intersect(*horizon["lines_2"])
            f2 = -((vp[0] - self.cx) * (vp2[0] - self.cx) + (vp[1] - self.cy) * (vp2[1] - self.cy))
            if f2 <= 0:
                raise ShotError("lines and lines_2 do not look like two walls at a right angle; check the points or drop lines_2")
            self.f = math.sqrt(f2)
            up = cross(self.ray(vp), self.ray(vp2))
        elif vertical:
            up = cross(cross(self.ray(vertical[0]), self.ray(vertical[1])), self.ray(vp))
        else:
            up = cross([math.cos(roll), math.sin(roll), 0.0], self.ray(vp))
        up = scale(up, 1 / norm(up))
        # Point it up: along bottom → top of the vertical edge, or simply up the picture.
        (bx, by), (tx, ty) = vertical or ((0, 1), (0, 0))
        self.up = up if up[0] * (tx - bx) + up[1] * (ty - by) > 0 else scale(up, -1)

    def ray(self, p): return [p[0] - self.cx, p[1] - self.cy, self.f]

    def on_plane(self, p, height):
        """3D point where pixel p meets the horizontal plane `height` above the floor."""
        r = self.ray(p)
        k = dot(r, self.up)
        t = (height - 1.0) / k if abs(k) > 1e-9 else -1
        if t <= 0:
            raise ShotError(f"point {[round(v) for v in p]} is on the wrong side of the horizon for a {'floor' if height == 0 else 'ceiling'} point")
        return scale(r, t)

    def height_above(self, base, top):
        """Height of `top`, which is directly above floor pixel `base`."""
        foot = self.on_plane(base, 0.0)
        flat = add(foot, self.up, 1.0)  # drop the vertical component (foot·up = -1)
        r = self.ray(top)
        rise = dot(r, self.up)
        rh = add(r, self.up, -rise)
        return 1.0 + dot(flat, rh) / dot(rh, rh) * rise

    def on_wall(self, floor_line, p):
        """3D point where pixel p meets the vertical plane standing on floor_line."""
        a, b = (self.on_plane(q, 0.0) for q in floor_line)
        n = cross(add(b, a, -1), self.up)
        r = self.ray(p)
        t = dot(n, a) / dot(n, r)
        if t <= 0:
            raise ShotError(f"point {[round(v) for v in p]} cannot lie on the wall over that floor line; it is beyond where the wall meets the horizon")
        return scale(r, t)


def lens(shot):
    """(focal length in pixels, relative spread, where it comes from)."""
    wide = max(shot["image"])
    if shot.get("focal_px"):
        return shot["focal_px"], LENS_EXACT, "given"
    if shot.get("focal_equiv_mm"):
        return shot["focal_equiv_mm"] / SENSOR * wide, LENS_STATED, shot.get("_lens", "given")
    return LENS[0] / SENSOR * wide, LENS[1], "assumed"


def solve(shot, known, rng=None):
    """One pass over a shot. With rng, every input is disturbed within its plausible error.

    `known` holds lengths from earlier shots as plain numbers: the values of this same run when simulating.
    """
    size = shot["image"]
    click = shot.get("click_px", max(size) * CLICK)
    j = (lambda p: [p[0] + rng.gauss(0, click), p[1] + rng.gauss(0, click)]) if rng else (lambda p: list(p))
    focal, spread, _ = lens(shot)
    if rng:
        focal *= math.exp(rng.gauss(0, spread))
    hz = shot.get("horizon") or {}
    if "lines" in hz:
        hz = {k: [[j(p) for p in line] for line in hz[k]] for k in ("lines", "lines_2") if k in hz}
    elif "y" in hz:
        hz = {"y": hz["y"] + (rng.gauss(0, max(size) * 0.01) if rng else 0)}
    else:
        raise ShotError("horizon needs either lines (two edges that are parallel in the real room) or y")
    edge = [j(p) for p in shot["vertical"]] if "vertical" in shot else None
    cam = Camera(size, focal, hz, edge, math.radians(rng.gauss(0, 1.5)) if rng else 0.0)

    ref = shot["reference"]
    mm = ref["mm"]
    if isinstance(mm, str):
        if mm not in known:
            raise ShotError(f"reference \"{mm}\" has not been solved by an earlier shot")
        mm = known[mm]
    lo, hi = mm if isinstance(mm, list) else (mm, mm)
    flo, fhi = ref.get("footwear_mm", [0, 0])
    real = (rng.uniform(lo, hi) + rng.uniform(flo, fhi)) if rng else (lo + hi + flo + fhi) / 2.0
    k = real / cam.height_above(j(ref["base"]), j(ref["top"]))

    out = {"_focal": cam.f}
    for name, h in shot.get("heights", {}).items():
        out[name] = k * cam.height_above(j(h["base"]), j(h["top"]))
    for name, (a, b) in shot.get("floor_spans", {}).items():
        out[name] = k * norm(add(cam.on_plane(j(a), 0.0), cam.on_plane(j(b), 0.0), -1))
    if shot.get("ceiling_spans"):
        ceiling = out.get("ceiling") or known.get("ceiling")
        if not ceiling:
            raise ShotError("ceiling_spans need a \"ceiling\" height in this shot or an earlier one")
        for name, (a, b) in shot["ceiling_spans"].items():
            out[name + AGAIN if name in out else name] = k * norm(add(cam.on_plane(j(a), ceiling / k), cam.on_plane(j(b), ceiling / k), -1))
    for name, w in shot.get("on_wall", {}).items():
        line = [j(p) for p in w["floor_line"]]
        a, b = (cam.on_wall(line, j(p)) for p in w["points"])
        d = add(b, a, -1)
        rise = dot(d, cam.up)
        run = k * norm(add(d, cam.up, -rise))
        out[f"{name}.run"], out[f"{name}.rise"] = run, k * abs(rise)
        out[f"{name}.z"] = k * (1.0 + min(dot(a, cam.up), dot(b, cam.up)))
        if "corner" in w:  # how far along the wall the first point is, from the corner where the wall starts
            d = add(a, cam.on_plane(j(w["corner"]), 0.0), -1)
            out[f"{name}.from"] = k * norm(add(d, cam.up, -dot(d, cam.up)))
    return out


class Result(dict):
    """{name: (mm, tolerance, [(shot name, mm, tolerance), ...])}, plus remarks for whoever reads the numbers."""
    notes = ()


def spread_of(samples, mid):
    """The error that COVER of the runs stay within."""
    err = sorted(abs(s - mid) for s in samples if s is not None)
    return err[min(len(err) - 1, int(len(err) * COVER))]


def fold(rows):
    """Several shots of one length, weighted by precision: (value, one value per run)."""
    w = [1 / max(t, 1e-9) ** 2 for _, _, t, _ in rows]
    mid = sum(v * k for (_, v, _, _), k in zip(rows, w)) / sum(w)
    runs = []
    for each in zip(*(r[3] for r in rows)):
        got = [(s, k) for s, k in zip(each, w) if s is not None]
        runs.append(sum(s * k for s, k in got) / sum(k for _, k in got) if got else None)
    return mid, runs


def calibrate(doc, runs=RUNS, seed=7, base=None):
    """Solve every shot, then repeat all of them together `runs` times with disturbed inputs.

    Returns {name: (mm, tolerance, [(shot name, mm, tolerance), ...])}. `base` is the folder that photo paths are relative to.
    """
    edgy = {f"{w}.{part}" for shot in doc["shots"] for w in shot.get("on_wall", {}) for part in ("run", "rise", "z", "from")}
    floor = lambda names, mm: max(MIN_RELATIVE_TOL * abs(mm), EDGE if edgy & set(names) else 0.0)
    rows, notes = {}, []  # rows: name → [(label, mm, tolerance, [value in each run])]
    mid, each = {}, [{} for _ in range(runs)]
    for i, shot in enumerate(doc["shots"]):
        label = shot.get("name", f"shot {i + 1}")
        rng = random.Random(seed + i)
        try:
            shot = from_photo(shot, base, label, notes)
            here = solve(shot, mid)
        except KeyError as e:
            raise ShotError(f"{label}: missing {e}")
        except ShotError as e:
            raise ShotError(f"{label}: {e}")
        equiv, how = here.pop("_focal") * SENSOR / max(shot["image"]), "two walls" if "lines_2" in (shot.get("horizon") or {}) else lens(shot)[2]
        if how != "assumed" and equiv < WIDE:
            notes.append(f"{label}: this looks like an ultra-wide lens (about {equiv:.0f} mm). Its pictures bend straight edges; use a photo taken at 1x." + (
                " If it was taken at 1x, the edges in lines_2 are too short to tell: re-check them, or leave lines_2 out of this shot." if how == "two walls" else ""))
        elif how == "assumed":
            notes.append(f"{label}: focal length unknown, so a phone's main camera is assumed ({LENS[0]:.0f} mm ± {100 * LENS[1]:.0f}%). "
                         "Naming the photo file (\"photo\") or picking a second wall (\"lines_2\") makes the result tighter.")
        tries = []
        for known in each:
            try:
                tries.append(solve(shot, known, rng))
            except (ShotError, ZeroDivisionError, KeyError):
                tries.append(None)
        for n, v in here.items():
            samples = [t[n] if t else None for t in tries]
            if sum(s is not None for s in samples) < runs * 0.8:
                raise ShotError(f"{label}: \"{n}\" is too unstable to use; a point sits too close to the horizon")
            name = n.removesuffix(AGAIN)
            rows.setdefault(name, []).append((label + n[len(name):], v, max(spread_of(samples, v), floor([n], v)), samples))
        for n in dict.fromkeys(n.removesuffix(AGAIN) for n in here):  # what later shots may use as their ruler
            mid[n], line = fold(rows[n])
            for known, v in zip(each, line):
                if v is None:
                    known.pop(n, None)
                else:
                    known[n] = v
    lows = {}
    for name, routes in doc.get("sums", {}).items():
        for route in routes if isinstance(routes[0], list) else [routes]:
            parts = [(n[1:], -1) if n.startswith("-") else (n, 1) for n in route]  # "-name" is taken away
            missing = [n for n, _ in parts if n not in mid]
            if missing:
                raise ShotError(f"sums: \"{name}\" uses {', '.join(missing)}, which no shot measures")
            total = sum(k * mid[n] for n, k in parts)
            samples = [sum(k * known[n] for n, k in parts) if all(n in known for n, _ in parts) else None for known in each]
            least = floor([n for n, _ in parts], max([total] + [mid[n] for n, k in parts if k < 0]))
            lows[name] = max(lows.get(name, 0.0), least)
            rows.setdefault(name, []).append((" + ".join(route).replace("+ -", "- "), total, max(spread_of(samples, total), least), samples))
    out = Result()
    for n, r in rows.items():
        value, line = fold(r)
        shown = 10 * round(value / 10)
        # Never claim to be surer than the shots agree with each other. All of it counts from the rounded value.
        tol = max(spread_of(line, shown), floor([n], value), lows.get(n, 0.0), max(abs(v - shown) for _, v, _, _ in r))
        out[n] = (shown, 10 * math.ceil(tol / 10), [(l, v, t) for l, v, t, _ in r])
        if len(r) > 1 and max(v for _, v, _, _ in r) - min(v for _, v, _, _ in r) > 2 * min(t for _, _, t, _ in r):
            notes.append(f"{n}: shots disagree ({', '.join(f'{v:.0f}' for _, v, _, _ in r)}); re-check the points before using this")
    out.notes = notes
    return out


def from_photo(shot, base, label, notes):
    """Fill in picture size and focal length from the photo file, when the shot names one."""
    if "photo" not in shot:
        return shot
    path = Path(base or ".") / shot["photo"]
    try:
        size, equiv = exif(path.read_bytes())
    except OSError:
        raise ShotError(f"cannot read the photo {path}")
    shot = dict(shot)
    if size and "image" not in shot:
        shot["image"] = list(size)
    if equiv and size and "focal_px" not in shot and "focal_equiv_mm" not in shot:
        w, h = shot["image"]
        if abs(w * size[1] - h * size[0]) > 0.02 * w * size[1]:
            notes.append(f"{label}: the points were read from a cropped copy of {shot['photo']}, so the focal length in the file does not apply")
        else:
            shot["focal_equiv_mm"], shot["_lens"] = equiv, "photo file"
    return shot


def exif(data):
    """((width, height), 35 mm equivalent focal length) of a JPEG file, None for what it does not say."""
    size = equiv = None
    i = 2
    while data[:2] == b"\xff\xd8" and i + 4 <= len(data) and data[i] == 0xFF:
        marker, n = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
        part = data[i + 4:i + 2 + n]
        if marker == 0xE1 and part[:6] == b"Exif\0\0":
            equiv = focal_35(part[6:])
        if marker in (0xC0, 0xC1, 0xC2):
            size = int.from_bytes(part[3:5], "big"), int.from_bytes(part[1:3], "big")
        if marker == 0xDA:
            break
        i += 2 + n
    return size, equiv


def focal_35(t):
    """FocalLengthIn35mmFilm from an Exif block, unless digital zoom makes it meaningless."""
    order = "little" if t[:2] == b"II" else "big"
    u = lambda at, n: int.from_bytes(t[at:at + n], order)

    def folder(at):
        return {u(at + 2 + 12 * k, 2): (u(at + 4 + 12 * k, 2), at + 10 + 12 * k) for k in range(u(at, 2))} if 0 < at < len(t) else {}

    def value(entry):
        kind, at = entry
        if kind == 5:  # a fraction, stored elsewhere
            return u(u(at, 4), 4) / (u(u(at, 4) + 4, 4) or 1)
        return u(at, 2 if kind == 3 else 4)

    sub = folder(value(folder(u(4, 4)).get(0x8769, (4, 0))) if 0x8769 in folder(u(4, 4)) else 0)
    equiv, zoom = (value(sub[k]) if k in sub else 0 for k in (0xA405, 0xA404))
    return float(equiv) if equiv and zoom <= 1.01 else None


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    version.flag(p)
    p.add_argument("shots", help="JSON file with picked points (see references/calibration.md)")
    p.add_argument("--json", action="store_true", help="print room.json-ready values")
    a = p.parse_args()
    try:
        res = calibrate(json.loads(Path(a.shots).read_text(encoding="utf-8")), base=Path(a.shots).parent)
    except (ShotError, OSError, json.JSONDecodeError) as e:
        sys.exit(f"calibrate: {e}")
    if a.json:
        print(json.dumps({n: {"mm": mm, "source": "estimated", "tol": tol} for n, (mm, tol, _) in res.items()}, indent=2))
        for note in res.notes:
            print("! " + note, file=sys.stderr)
        return
    for n, (mm, tol, rows) in res.items():
        if n.endswith((".rise", ".run")) and mm < 50:
            continue  # two points at the same height, or one above the other
        detail = "" if len(rows) == 1 else "   from " + ", ".join(f"{l}: {v:.0f}" for l, v, _ in rows)
        print(f"{n:24s} {mm:6d} ± {tol:d} mm{detail}")
    for note in res.notes:
        print("! " + note)


if __name__ == "__main__":
    main()
