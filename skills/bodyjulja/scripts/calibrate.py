#!/usr/bin/env python3
"""Turn pixel positions in ordinary photos into millimetres, using a person of known height.

Why not simply multiply by a pixel ratio? Nobody stands perfectly flush with a wall, and
a body 15 cm closer to the camera looks bigger than the wall behind it. This script places
every point on the floor first, so that error cancels out. Each result comes with a ±
figure obtained by disturbing clicks, focal length and camera tilt many times over.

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

RUNS = 1500
MIN_RELATIVE_TOL = 0.03  # lens distortion, posture and skirting are not in the simulation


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
        return scale(r, dot(n, a) / dot(n, r))


def solve(shot, known, rng=None):
    """One pass over a shot. With rng, every input is disturbed within its plausible error."""
    size = shot["image"]
    click = shot.get("click_px", max(size) * 0.0025)
    j = (lambda p: [p[0] + rng.gauss(0, click), p[1] + rng.gauss(0, click)]) if rng else (lambda p: list(p))
    focal = shot.get("focal_px") or shot.get("focal_equiv_mm", 28) / 36.0 * max(size)
    if rng:
        focal *= rng.gauss(1, 0.02 if shot.get("focal_px") else 0.08)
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
        mm = [known[mm][0] - known[mm][1], known[mm][0] + known[mm][1]]
    lo, hi = mm if isinstance(mm, list) else (mm, mm)
    flo, fhi = ref.get("footwear_mm", [0, 0])
    real = (rng.uniform(lo, hi) + rng.uniform(flo, fhi)) if rng else (lo + hi + flo + fhi) / 2.0
    k = real / cam.height_above(j(ref["base"]), j(ref["top"]))

    out = {}
    for name, h in shot.get("heights", {}).items():
        out[name] = k * cam.height_above(j(h["base"]), j(h["top"]))
    for name, (a, b) in shot.get("floor_spans", {}).items():
        out[name] = k * norm(add(cam.on_plane(j(a), 0.0), cam.on_plane(j(b), 0.0), -1))
    if shot.get("ceiling_spans"):
        ceiling = out.get("ceiling") or (known["ceiling"][0] if "ceiling" in known else None)
        if not ceiling:
            raise ShotError("ceiling_spans need a \"ceiling\" height in this shot or an earlier one")
        for name, (a, b) in shot["ceiling_spans"].items():
            out[name] = k * norm(add(cam.on_plane(j(a), ceiling / k), cam.on_plane(j(b), ceiling / k), -1))
    for name, w in shot.get("on_wall", {}).items():
        line = [j(p) for p in w["floor_line"]]
        a, b = (cam.on_wall(line, j(p)) for p in w["points"])
        d = add(b, a, -1)
        rise = dot(d, cam.up)
        run = k * norm(add(d, cam.up, -rise))
        out[f"{name}.run"], out[f"{name}.rise"] = run, k * abs(rise)
        out[f"{name}.z"] = k * (1.0 + min(dot(a, cam.up), dot(b, cam.up)))
    return out


def calibrate(doc, runs=RUNS, seed=7):
    """Return {name: (mm, tolerance, [(shot name, mm, tolerance), ...])}."""
    results, known = {}, {}
    for i, shot in enumerate(doc["shots"]):
        label = shot.get("name", f"shot {i + 1}")
        rng = random.Random(seed + i)
        try:
            mid = solve(shot, known)
        except KeyError as e:
            raise ShotError(f"{label}: missing {e}")
        except ShotError as e:
            raise ShotError(f"{label}: {e}")
        samples = {n: [] for n in mid}
        for _ in range(runs):
            try:
                for n, v in solve(shot, known, rng).items():
                    samples[n].append(v)
            except (ShotError, ZeroDivisionError):
                pass
        for n, v in mid.items():
            err = sorted(abs(s - v) for s in samples[n])
            if len(err) < runs * 0.8:
                raise ShotError(f"{label}: \"{n}\" is too unstable to use; a point sits too close to the horizon")
            results.setdefault(n, []).append((label, v, max(err[int(len(err) * 0.9)], MIN_RELATIVE_TOL * v)))
        known = {n: combine(r)[:2] for n, r in results.items()}
    for name, routes in doc.get("sums", {}).items():
        for route in routes if isinstance(routes[0], list) else [routes]:
            missing = [n for n in route if n not in known]
            if missing:
                raise ShotError(f"sums: \"{name}\" uses {', '.join(missing)}, which no shot measures")
            total = sum(known[n][0] for n in route)
            # Clicks are independent between pieces; the shared ruler is not, hence the floor.
            tol = max(math.sqrt(sum(known[n][1] ** 2 for n in route)), MIN_RELATIVE_TOL * total)
            results.setdefault(name, []).append((" + ".join(route), total, tol))
    return {n: combine(r) for n, r in results.items()}


def combine(rows):
    """Weight shots by precision, but never claim to be surer than they agree with each other."""
    w = [1 / t ** 2 for _, _, t in rows]
    mm = sum(v * k for (_, v, _), k in zip(rows, w)) / sum(w)
    tol = max(min(t for _, _, t in rows), max(abs(v - mm) for _, v, _ in rows))
    return 10 * round(mm / 10), 10 * math.ceil(tol / 10), rows


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("shots", help="JSON file with picked points (see references/calibration.md)")
    p.add_argument("--json", action="store_true", help="print room.json-ready values")
    a = p.parse_args()
    try:
        res = calibrate(json.loads(Path(a.shots).read_text(encoding="utf-8")))
    except (ShotError, OSError, json.JSONDecodeError) as e:
        sys.exit(f"calibrate: {e}")
    if a.json:
        print(json.dumps({n: {"mm": mm, "source": "estimated", "tol": tol} for n, (mm, tol, _) in res.items()}, indent=2))
        return
    for n, (mm, tol, rows) in res.items():
        if n.endswith((".rise", ".run")) and mm < 50:
            continue  # two points at the same height, or one above the other
        detail = "" if len(rows) == 1 else "   from " + ", ".join(f"{l}: {v:.0f}" for l, v, _ in rows)
        print(f"{n:24s} {mm:6d} ± {tol:d} mm{detail}")
        if len(rows) > 1 and max(v for _, v, _ in rows) - min(v for _, v, _ in rows) > 2 * min(t for _, _, t in rows):
            print(f"{'':24s} ! shots disagree; re-check the points before using this")


if __name__ == "__main__":
    main()
