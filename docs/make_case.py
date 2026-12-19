#!/usr/bin/env python3
"""Jiwoo's room: an invented case, so the true size is known and the estimate can be graded.

    python3 docs/make_case.py              # photos, picked points, floor plans → docs/images, examples/jiwoo
    python3 docs/make_case.py --trials 500 # how often is the truth inside the stated ±?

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


class Phone:
    def __init__(self, at, yaw, pitch, roll, equiv=26):
        """yaw: degrees to the left of the far wall; pitch: degrees downward; roll: degrees."""
        y, p, r = map(math.radians, (yaw, pitch, roll))
        self.at, self.f = at, equiv / 36 * SIZE[0]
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

    def image(self, c): return SIZE[0] / 2 + self.f * c[0] / c[2], SIZE[1] / 2 + self.f * c[1] / c[2]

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
         "on_wall": {"window": {"floor_line": [pick(c1(0, D, 0)), pick(c1(W, D, 0))], "points": [pick(c1(x0, D, z0)), pick(c1(x1, D, z1))]}}},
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


def trial(seed):
    """Another phone, another spot, another set of sloppy clicks in the same room."""
    r = random.Random(10_000 + seed)
    eq = r.uniform(24, 29)
    cam1 = Phone((r.uniform(1550, 1950), r.uniform(60, 160), r.uniform(1350, 1600)), r.uniform(5, 12), r.uniform(2, 8), r.gauss(0, 1.5), eq)
    cam2 = Phone((r.uniform(2640, 2710), r.uniform(50, 120), r.uniform(1400, 1600)), r.uniform(58, 62), r.uniform(7, 11), r.gauss(0, 1.5), eq)
    person = (r.uniform(1900, 2250), D - r.uniform(150, 700))
    doc = shots(cam1, cam2, person, seed)
    try:
        res = calibrate.calibrate(doc, runs=400)
    except calibrate.ShotError:
        return None
    return {n: (res[n][0] - v, res[n][1]) for n, v in TRUTH.items()}, pixel_ratio(doc, cam1, person) - H


def grade(n):
    with ProcessPoolExecutor() as pool:
        rows = [r for r in pool.map(trial, range(n), chunksize=8)]
    good = [r for r in rows if r]
    print(f"{len(good)} of {n} simulated photo pairs solved")
    for k in TRUTH:
        err = sorted(abs(r[0][k][0]) for r in good)
        inside = sum(abs(r[0][k][0]) <= r[0][k][1] for r in good) / len(good)
        tol = sorted(r[0][k][1] for r in good)[len(good) // 2]
        print(f"{k:8s} typical error {err[len(err) // 2]:4.0f} mm   90% within {err[int(len(err) * .9)]:4.0f} mm   typical ± {tol:4.0f} mm   truth inside ±: {100 * inside:.0f}%")
    naive = sorted(abs(r[1]) for r in good)
    print(f"ceiling by pixel ratio: typical error {naive[len(naive) // 2]:.0f} mm, 90% within {naive[int(len(naive) * .9)]:.0f} mm")


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--trials", type=int)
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
