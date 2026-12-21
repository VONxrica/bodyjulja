#!/usr/bin/env python3
"""Jiwoo's room: an invented case, so the true size is known and the estimate can be graded.

    python3 docs/make_case.py              # photos, picked points, floor plans → docs/images, examples/jiwoo
    python3 docs/make_case.py --trials 300 # how often is the truth inside the stated ±, under which conditions?

The "photos" are projected through a virtual phone camera that is tilted and turned like a
hand-held one. The picked points are then knocked off by a few pixels, because people do not
click perfectly. calibrate.py only ever sees those points, never the true size.
"""
import argparse
import json
import math
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills/bodyjulja/scripts"))
import calibrate

W, D, H = 2760, 3240, 2330                 # the truth, in mm: known here, unknown to the scripts
HEIGHT, SHOES = 1720, 20                   # Jiwoo
SIZE = (1600, 1200)
CLICK = 2.5                                # px, standard deviation of a hand-picked point
WINDOW = (780, 1900, 1100, 2100)           # on the far wall: from, to, sill, top
PERSON = (2080, D - 380)                   # standing 38 cm in front of the far wall
LENS = 26 / 36 * calibrate.SENSOR          # Jiwoo's phone: 25 mm, as phones state focal length


class Phone:
    def __init__(self, at, yaw, pitch, roll, equiv=LENS, bend=0.0, centre=(0.0, 0.0)):
        """yaw: degrees to the left of the far wall; pitch: degrees downward; roll: degrees; equiv: focal length as phones state it.

        bend: how far the lens moves a point at the edge of the picture, as a share (negative: barrel). centre: where the lens axis meets the picture, off the middle, in pixels.
        """
        y, p, r = map(math.radians, (yaw, pitch, roll))
        self.at, self.f, self.bend, self.centre = at, equiv / calibrate.SENSOR * SIZE[0], bend, centre
        fwd = (-math.sin(y) * math.cos(p), math.cos(y) * math.cos(p), -math.sin(p))
        right = (math.cos(y), math.sin(y), 0)
        down = (-math.sin(y) * math.sin(p), math.cos(y) * math.sin(p), math.cos(p))
        down = tuple(-v if i == 2 else -v for i, v in enumerate(down))
        self.fwd = fwd
        self.right = tuple(math.cos(r) * a + math.sin(r) * b for a, b in zip(right, down))
        self.down = tuple(-math.sin(r) * a + math.cos(r) * b for a, b in zip(right, down))

    def cam(self, p):
        d = [a - b for a, b in zip(p, self.at)]
        return [sum(a * b for a, b in zip(d, axis)) for axis in (self.right, self.down, self.fwd)]

    def image(self, c):
        x, y = self.f * c[0] / c[2], self.f * c[1] / c[2]
        q = (x * x + y * y) / (SIZE[0] / 2) ** 2  # 1 at the middle of the left and right edge
        k = 1 + self.bend * q if self.bend >= 0 else 1 / math.sqrt(1 - 2 * self.bend * q)  # both keep the order of points along a ray from the centre
        return SIZE[0] / 2 + self.centre[0] + x * k, SIZE[1] / 2 + self.centre[1] + y * k

    def px(self, *p): return self.image(self.cam(p))

    def polygon(self, pts, near=60):
        """Project a 3D polygon, cut off at the lens."""
        c, out = [self.cam(p) for p in pts], []
        for a, b in zip(c, c[1:] + c[:1]):
            if a[2] >= near:
                out.append(a)
            if (a[2] >= near) != (b[2] >= near):
                t = (near - a[2]) / (b[2] - a[2])
                out.append([u + t * (v - u) for u, v in zip(a, b)])
        return [self.image(p) for p in out]


PHOTO_1 = Phone((1750, 90, 1480), yaw=9, pitch=5, roll=1.2)
PHOTO_2 = Phone((2690, 70, 1520), yaw=60, pitch=9, roll=-0.8)


def on_edge(cam, a, b, near):
    """Two well-separated points of a room edge that are inside the picture."""
    inside = [p for p in (cam.px(*[u + (v - u) * i / 200 for u, v in zip(a, b)]) for i in range(201)
                          if cam.cam([u + (v - u) * i / 200 for u, v in zip(a, b)])[2] > near)
              if 8 <= p[0] <= SIZE[0] - 8 and 8 <= p[1] <= SIZE[1] - 8]
    return [inside[0], inside[-1]]


def shots(cam1=PHOTO_1, cam2=PHOTO_2, person=PERSON, seed=1, click=CLICK):
    rng = random.Random(seed)
    pick = lambda p: [round(p[0] + rng.gauss(0, click)), round(p[1] + rng.gauss(0, click))]
    more = random.Random(seed + 5000)  # points added later draw from their own sequence, so the earlier ones stay as they were
    again = lambda p: [round(p[0] + more.gauss(0, click)), round(p[1] + more.gauss(0, click))]
    line = lambda cam, a, b: [pick(p) for p in on_edge(cam, a, b, 100)]
    x0, x1, z0, z1 = WINDOW
    c1, c2 = cam1.px, cam2.px
    return {"shots": [
        {"name": "photo 1: Jiwoo near the window wall", "image": list(SIZE),
         "horizon": {"lines": [line(cam1, (0, D, H), (0, 0, H)), line(cam1, (0, D, 0), (0, 0, 0))]},
         "vertical": [pick(c1(0, D, 0)), pick(c1(0, D, H))],
         "reference": {"top": pick(c1(*person, HEIGHT + SHOES)), "base": pick(c1(*person, 0)), "mm": HEIGHT, "footwear_mm": [10, 30]},
         "heights": {"ceiling": {"base": pick(c1(0, D, 0)), "top": pick(c1(0, D, H))}},
         "floor_spans": {"width": [pick(c1(0, D, 0)), pick(c1(W, D, 0))]},
         "on_wall": {"window": {"floor_line": [pick(c1(0, D, 0)), pick(c1(W, D, 0))], "corner": again(c1(0, D, 0)), "points": [pick(c1(x0, D, z0)), pick(c1(x1, D, z1))]}}},
        {"name": "photo 2: the whole left wall", "image": list(SIZE),
         "horizon": {"lines": [line(cam2, (0, D, H), (0, 0, H)), line(cam2, (0, D, 0), (0, 0, 0))],
                     "lines_2": [line(cam2, (0, D, H), (W, D, H)), line(cam2, (0, D, 0), (W, D, 0))]},
         "reference": {"base": pick(c2(0, D, 0)), "top": pick(c2(0, D, H)), "mm": "ceiling"},
         "floor_spans": {"depth": [pick(c2(0, D, 0)), pick(c2(0, 0, 0))]}}]}


def pixel_ratio(doc, cam=PHOTO_1, person=PERSON):
    """The tempting shortcut: compare Jiwoo, in pixels, with the piece of wall right behind them."""
    ref = doc["shots"][0]["reference"]
    wall = math.dist(cam.px(person[0], D, 0), cam.px(person[0], D, H))
    return (HEIGHT + SHOES) * wall / math.dist(ref["base"], ref["top"])


def by_hand(doc):
    """The same idea as calibrate.py on the back of an envelope: no tilt, no error range."""
    s = doc["shots"][0]
    vp = calibrate.intersect(*s["horizon"]["lines"])
    ref, wall = s["reference"], s["heights"]["ceiling"]
    lens = (HEIGHT + SHOES) * (ref["base"][1] - vp[1]) / (ref["base"][1] - ref["top"][1])
    return vp, lens, lens * (wall["base"][1] - wall["top"][1]) / (wall["base"][1] - vp[1])


# ---------- pictures ----------

TEXT = {
    "en": {"you": "Jiwoo, 172 cm", "ceiling": "ceiling?", "horizon": "horizon = height of the lens", "width": "width?", "depth": "depth?",
           "ruler": "ceiling, known from photo 1", "alt1": "Drawn photo of an empty room. Jiwoo stands in front of the window wall.", "alt2": "Drawn photo of the whole left wall, seen from the opposite corner."},
    "ko": {"you": "지우 172cm", "ceiling": "천장 높이?", "horizon": "지평선 = 카메라 높이", "width": "가로?", "depth": "세로?",
           "ruler": "사진 1에서 구한 천장 높이", "alt1": "빈방을 그린 그림. 지우가 창문 벽 앞에 서 있다.", "alt2": "맞은편 구석에서 본 왼쪽 벽 전체 그림."},
}
INK, BLUE, AMBER, GREEN = "#1B262E", "#2355C4", "#B26A00", "#18794E"


def svg(cam, doc, which, lang):
    t, shot = TEXT[lang], doc["shots"][which]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SIZE[0]} {SIZE[1]}" width="800" height="600" role="img" aria-label="{t["alt" + str(which + 1)]}" '
           'font-family="-apple-system,\'Apple SD Gothic Neo\',\'Noto Sans KR\',\'Segoe UI\',sans-serif" font-size="34" font-weight="650">'
           f'<clipPath id="c"><rect width="{SIZE[0]}" height="{SIZE[1]}" rx="18"/></clipPath><g clip-path="url(#c)"><rect width="{SIZE[0]}" height="{SIZE[1]}" fill="#DDE3E6"/>']

    def face(pts, fill, stroke="#A9B4BB", w=2):
        p = cam.polygon(pts)
        if len(p) > 2:
            out.append(f'<path d="M{"L".join(f"{x:.1f} {y:.1f}" for x, y in p)}Z" fill="{fill}" stroke="{stroke}" stroke-width="{w}"/>')

    def line(a, b, c, w=5, dash=""):
        out.append(f'<path d="M{a[0]:.1f} {a[1]:.1f}L{b[0]:.1f} {b[1]:.1f}" stroke="{c}" stroke-width="{w}" fill="none" stroke-linecap="round"' + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")

    def dot(p, c): out.append(f'<circle cx="{p[0]}" cy="{p[1]}" r="9" fill="{c}" stroke="#fff" stroke-width="3"/>')

    def label(x, y, s, c, anchor="start"):
        out.append(f'<text x="{x:.0f}" y="{y:.0f}" fill="{c}" text-anchor="{anchor}" stroke="#fff" stroke-width="9" stroke-linejoin="round" paint-order="stroke">{s}</text>')

    face([(0, 0, H), (W, 0, H), (W, D, H), (0, D, H)], "#EEF1F3")
    face([(0, 0, 0), (W, 0, 0), (W, D, 0), (0, D, 0)], "#E5D6C0")
    for i in range(1, 22):
        if i * 130 < W:
            face([(i * 130, 0, 0), (i * 130 + 3, 0, 0), (i * 130 + 3, D, 0), (i * 130, D, 0)], "#D5C3A8", "none", 0)
    face([(0, 0, 0), (0, D, 0), (0, D, H), (0, 0, H)], "#E6EAED")
    face([(W, 0, 0), (W, D, 0), (W, D, H), (W, 0, H)], "#E0E5E8")
    face([(0, D, 0), (W, D, 0), (W, D, H), (0, D, H)], "#FAFBFB")
    x0, x1, z0, z1 = WINDOW
    face([(x0, D, z0), (x1, D, z0), (x1, D, z1), (x0, D, z1)], "#CFE3EF", "#8FA3AF", 7)
    face([((x0 + x1) / 2 - 15, D, z0), ((x0 + x1) / 2 + 15, D, z0), ((x0 + x1) / 2 + 15, D, z1), ((x0 + x1) / 2 - 15, D, z1)], "#8FA3AF", "none", 0)

    lines = shot["horizon"]["lines"]
    vp = calibrate.intersect(*lines)
    c, s = (shot["reference"]["base"], shot["reference"]["top"])
    if which == 0:
        # a flat figure, as wide and tall as a real person at that spot
        px, py = PERSON
        for lo, hi, z_lo, z_hi, r in ((-165, -15, 0, 850, 30), (15, 165, 0, 850, 30), (-215, 215, 790, 1450, 80), (-290, -215, 830, 1420, 35), (215, 290, 830, 1420, 35)):
            a, b = cam.px(px + lo, py, z_hi), cam.px(px + hi, py, z_lo)
            k = (b[0] - a[0]) / (hi - lo)
            out.append(f'<rect x="{a[0]:.1f}" y="{a[1]:.1f}" width="{b[0] - a[0]:.1f}" height="{b[1] - a[1]:.1f}" rx="{r * k:.1f}" fill="#3B4A55"/>')
        a, b = cam.px(px, py, HEIGHT + SHOES), cam.px(px, py, 1490)
        out.append(f'<ellipse cx="{(a[0] + b[0]) / 2:.1f}" cy="{(a[1] + b[1]) / 2:.1f}" rx="{(b[1] - a[1]) * .4:.1f}" ry="{(b[1] - a[1]) / 2:.1f}" fill="#3B4A55"/>')
    for l in lines:
        near_vp = min(l, key=lambda p: math.dist(p, vp))
        line(*l, BLUE)
        line(near_vp, vp, BLUE, 3, "10 10")
    if which == 0:
        # the horizon runs through the vanishing point, at a right angle to the room's vertical
        roll = math.radians(1.2)
        y = lambda x: vp[1] - (x - vp[0]) * math.tan(roll)
        line((0, y(0)), (SIZE[0], y(SIZE[0])), BLUE, 3, "3 10")
        label(24, y(24) - 18, t["horizon"], BLUE)
        off = cam.px(PERSON[0] + 350, PERSON[1], 0)[0] - cam.px(*PERSON, 0)[0]
        a, b = (c[0] + off, c[1]), (s[0] + off, s[1])
        line(a, b, AMBER, 7)
        for p in (a, b):
            line((p[0] - 16, p[1]), (p[0] + 16, p[1]), AMBER, 7)
        label(c[0], s[1] - 26, t["you"], AMBER, "middle")
        h = shot["heights"]["ceiling"]
        line(h["base"], h["top"], INK, 7)
        label(h["top"][0] + 24, h["top"][1] + 150, t["ceiling"], INK)
        a, b = shot["floor_spans"]["width"]
        line(a, b, GREEN, 7)
        label(a[0] + (b[0] - a[0]) * .36, (a[1] + b[1]) / 2 + 62, t["width"], GREEN, "middle")
        marks = [(p, BLUE) for l in lines for p in l] + [(h["base"], INK), (h["top"], INK), (c, AMBER), (s, AMBER), (a, GREEN), (b, GREEN)]
    else:
        for l in shot["horizon"]["lines_2"]:
            line(*l, BLUE)
        line(c, s, AMBER, 7)
        label(c[0] - 26, (c[1] + s[1]) / 2, t["ruler"], AMBER, "end")
        a, b = shot["floor_spans"]["depth"]
        line(a, b, GREEN, 7)
        label((a[0] + b[0]) / 2 + 20, (a[1] + b[1]) / 2 + 62, t["depth"], GREEN)
        marks = [(p, BLUE) for k in ("lines", "lines_2") for l in shot["horizon"][k] for p in l] + [(c, AMBER), (s, AMBER), (a, GREEN), (b, GREEN)]
    for p, col in marks:
        dot(p, col)
    return "".join(out) + "</g></svg>\n"


# ---------- grading ----------

TRUTH = {"ceiling": H, "width": W, "depth": D}


# What the ± is promised for. Every row changes one thing from the first; the last one changes several.
PROMISED = {
    "phone main camera (24-28 mm), points off by 2.5 px": {},
    "wider lens, 22 mm": {"lens": (22, 22)},
    "narrower lens or cropped video, 30 mm": {"lens": (30, 30)},
    "focal length read from the photo file": {"stated": True},
    "points off by 4 px": {"click": 4.0},
    "person stands 20 mm shorter than stated": {"slouch": (20, 20)},
    "lens axis up to 2% off the middle": {"shift": 0.02},
    "barrel distortion, 3% at the edge": {"bend": -0.03},
    "small room, 2.4 x 2.8 m": {"room": (2400, 2800, 2300)},
    "large room, 4.5 x 6.0 m": {"room": (4500, 6000, 2400)},
    "several at once: 4 px, 20 mm shorter, barrel 1%, axis 1.5% off": {"click": 4.0, "slouch": (0, 20), "bend": -0.01, "shift": 0.015},
}
# Outside the promise: shown so that nobody has to guess what happens there.
BEYOND = {
    "points off by 8 px": {"click": 8.0},
    "ultra-wide lens, 13 mm": {"lens": (13, 13)},
    "person stands 50 mm shorter than stated": {"slouch": (50, 50)},
}


def trial(arg):
    """Another phone, another spot, another set of sloppy clicks."""
    global W, D, H, WINDOW, HEIGHT
    name, seed, runs = arg
    c = {**PROMISED, **BEYOND}[name]
    keep = W, D, H, WINDOW, HEIGHT
    W, D, H = c.get("room", keep[:3])
    WINDOW = (W * .28, W * .69, 1100, 2100)
    r = random.Random(10_000 + seed)
    look = {"equiv": r.uniform(*c.get("lens", (24, 28))), "bend": c.get("bend", 0.0), "centre": [r.uniform(-1, 1) * c.get("shift", 0) * SIZE[0] for _ in "xy"]}
    cam1 = Phone((W * r.uniform(.56, .71), r.uniform(60, 160), r.uniform(1350, 1600)), r.uniform(5, 12), r.uniform(2, 8), r.gauss(0, 1.5), **look)
    cam2 = Phone((W - r.uniform(50, 120), r.uniform(50, 120), r.uniform(1400, 1600)), math.degrees(math.atan2(W, D)) + r.uniform(18, 22), r.uniform(7, 11), r.gauss(0, 1.5), **look)
    person = (W * r.uniform(.69, .82), D - r.uniform(150, 700))
    HEIGHT = keep[4] - r.uniform(*c.get("slouch", (0, 0)))  # how tall the person stands in the picture
    try:
        doc = shots(cam1, cam2, person, seed, c.get("click", CLICK))
        doc["shots"][0]["reference"]["mm"] = keep[4]  # what the person says
        if c.get("stated"):
            for s in doc["shots"]:
                s["focal_equiv_mm"] = round(look["equiv"])
        res = calibrate.calibrate(doc, runs=runs)
        return {n: (res[n][0] - v, res[n][1]) for n, v in {"ceiling": H, "width": W, "depth": D}.items()}, pixel_ratio(doc, cam1, person) - H
    except (calibrate.ShotError, IndexError, ZeroDivisionError):
        return None  # a corner fell outside the picture, or the points made no sense
    finally:
        W, D, H, WINDOW, HEIGHT = keep


def grade(n, runs=400, rows=None):
    """{condition: share of photo pairs where all three lengths are inside their ±}, printed as a table."""
    out = {}
    with ProcessPoolExecutor() as pool:
        for name in rows or [*PROMISED, *BEYOND]:
            good = [r for r in pool.map(trial, [(name, i, runs) for i in range(n)], chunksize=8) if r]
            if name == next(iter(PROMISED)):
                naive = sorted(abs(r[1]) for r in good)
                print(f"ceiling by pixel ratio: typical error {naive[len(naive) // 2]:.0f} mm, 90% within {naive[int(len(naive) * .9)]:.0f} mm\n")
                print(f"{'':66s}        typical error / typical ± / inside ±\n{'':66s} solved   {'ceiling':17s}{'width':17s}{'depth':17s}all three inside")
            if name == next(iter(BEYOND)):
                print("outside what the ± is promised for:")
            cells = []
            for k in ("ceiling", "width", "depth"):
                err, tol = sorted(abs(r[0][k][0]) for r in good), sorted(r[0][k][1] for r in good)
                cells.append(f"{err[len(err) // 2]:3.0f} /{tol[len(tol) // 2]:4.0f} /{100 * sum(abs(r[0][k][0]) <= r[0][k][1] for r in good) / len(good):4.0f}%")
            out[name] = sum(all(abs(e) <= t for e, t in r[0].values()) for r in good) / len(good)
            print(f"{name:66s} {len(good):4d}    {'  '.join(cells)}   {100 * out[name]:3.0f}%", flush=True)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--trials", type=int, help="grade this many simulated photo pairs per condition instead of writing the case")
    a = p.parse_args()
    if a.trials:
        return grade(a.trials)
    doc = shots()
    (ROOT / "examples/jiwoo/shots.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    images = ROOT / "docs/images"
    images.mkdir(exist_ok=True)
    for lang in ("en", "ko"):
        for i, cam in enumerate((PHOTO_1, PHOTO_2)):
            (images / f"photo-{i + 1}{'.ko' if lang == 'ko' else ''}.svg").write_text(svg(cam, doc, i, lang), encoding="utf-8")
    res = calibrate.calibrate(doc)
    (vx, vy), lens, ceiling = by_hand(doc)
    print(f"pixel ratio: ceiling {pixel_ratio(doc):.0f}")
    print(f"by hand: lines meet at ({vx:.0f}, {vy:.0f}), lens at {lens:.0f}, ceiling {ceiling:.0f}")
    for n in ("ceiling", "width", "depth"):
        print(f"{n:8s} estimated {res[n][0]} ± {res[n][1]}   true {TRUTH[n]}")


if __name__ == "__main__":
    main()
