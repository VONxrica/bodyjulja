#!/usr/bin/env python3
"""Try to catch the checker calling something a fit that is not one.

Builds random rooms with random errors. Wherever the verdict is "fits", it draws other room sizes, door positions
and furniture sizes from inside the stated ± and runs the plain checks on them. All of them have to pass. Every
"measure first" has to say what to measure.

    python3 tests/fuzz.py 1500        # number of rooms; add a number to start from another seed
"""
import collections
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills/bodyjulja/scripts"))
import roomspec
import validate_fit as fit


def make(r):
    W, D = r.randint(2300, 4200), r.randint(2600, 5000)
    wall = lambda: r.choice(roomspec.WALLS)
    length = lambda w: W if w in ("near", "far") else D
    about = lambda v, t: {"mm": v, "source": "estimated", "tol": r.choice([0, t // 3, t])}
    pos = lambda v: about(v, 90) if r.random() < .5 else v
    gap = lambda n: r.choice([0, 5, r.randint(12, n // 2)])
    items = []
    for i in range(r.randint(1, 3)):
        items.append({"id": f"f{i}", "category": r.choice(["bed", "wardrobe", "other", "chair", "shelf"]),
                      "size": [r.randint(200, 1300), r.randint(200, 800), r.randint(300, 2200)], "source": "estimated", "tol": r.choice([0, 20, 50]),
                      "facing": wall(), "place": {r.choice(["left", "right"]): gap(W), r.choice(["near", "far"]): gap(D)}})
        if r.random() < .3:
            items[-1]["access"] = [{"side": wall(), "mm": r.randint(300, 700)}]
    if r.random() < .3:  # a desk with a screen on it
        h, side, place = r.randint(650, 800), wall(), {r.choice(["left", "right"]): gap(W), r.choice(["near", "far"]): gap(D)}
        items += [{"id": "desk", "category": "desk", "size": [1200, 600, h], "source": "estimated", "tol": r.choice([0, 20, 50]), "facing": side, "place": place},
                  {"id": "screen", "size": [400, 200, 400], "source": "estimated", "tol": r.choice([0, 10]), "z": h, "facing": side, "place": {k: v + 60 for k, v in place.items()}}]
    if r.random() < .2:
        items.append({"id": "column", "size": [r.randint(200, 900), r.randint(200, 900), "ceiling"], "source": "measured", "owned": True,
                      "place": {r.choice(["left", "right"]): 0, r.choice(["near", "far"]): 0}})
    d, w, f = wall(), wall(), wall()
    leaf = r.randint(480, 900)
    a = r.randint(130, length(d) - 1250)
    a, b = (a, a + leaf) if r.random() < .5 else (a + leaf, a)
    return {"room": {"width": about(W, 150), "depth": about(D, 150), "height": about(2350, 80), "skirting": r.choice([0, 12])},
            "doors": [{"wall": d, "hinge": pos(a), "latch": b, "opens": r.choice(["in", "in", "out", "slide"]), "tol": r.choice([0, 20, 50])}],
            "windows": [{"wall": w, "from": pos(r.randint(130, length(w) - 1200)), "width": about(900, 60), "sill": about(r.choice([700, 1000]), 60), "height": about(1100, 60)}],
            "fixtures": [{"wall": f, "at": pos(r.randint(130, length(f) - 300)), "z": r.choice([300, 1200]), "kind": r.choice(["switch", "power"])}],
            "furniture": items}


def one(seed):
    r = random.Random(seed)
    spec = roomspec.Spec(make(r))
    fit._paths.clear()
    if any(not c.ok for c in fit.checks(spec.layout(), fit.CHEAP)):
        return "conflict", None  # most rooms; nothing to learn from them
    res = fit.evaluate(spec)
    if res["verdict"] == "measure" and not (res["measure_first"] or res["sizes"]):
        return "measure", f"seed {seed}: says measure first, but not what"
    if res["verdict"] != "fits":
        return res["verdict"], None
    chairs, ends = {i.id for i in spec.items if i.movable}, collections.defaultdict(list)
    for name, now, far, _ in spec.knobs():
        ends[name].append((now, far))
    for n in range(80):
        over = {}
        for name, options in ends.items():
            now, far = r.choice(options)
            over[name] = now + (far - now) * (r.choice([0, 1, 1]) if n < 30 else r.random())
        for c in fit.checks(spec.layout(over), None if n % 4 == 0 else fit.CHEAP):
            loose = c.kind == "hit" and chairs & set(c.items)  # chairs get pushed around
            rough = c.kind == "reach" and c.margin > -2 * fit.CELL  # the walking path is only as fine as its grid
            if not c.ok and not loose and not rough:
                return "fits", f"seed {seed}: called a fit, but {c.id} fails at {over}"
    return "fits", None


def main():
    rooms, start = (int(v) for v in (sys.argv[1:] + ["1500", "0"][len(sys.argv) - 1:])[:2])
    count, wrong = collections.Counter(), []
    with ProcessPoolExecutor() as pool:
        for verdict, trouble in pool.map(one, range(start, start + rooms), chunksize=10):
            count[verdict] += 1
            wrong += [trouble] if trouble else []
    print(f"{rooms} rooms: {dict(sorted(count.items()))}, {len(wrong)} wrong")
    print("\n".join(wrong[:10]))
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
