"""python3 -m unittest discover tests      (standard library only)"""
import copy
import json
import math
import sys
import unittest
import xml.dom.minidom
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "skills/bodyjulja/scripts"), str(ROOT / "docs")]
import build_viewer
import calibrate
import check_points
import make_case
import render_floorplan
import roomspec
import validate_fit as fit
import version

STEPS = ("1-first-try", "2-turned-bed", "3-after-tape")


def example(step, lang=""):
    return json.loads((ROOT / f"examples/jiwoo/{step}{lang}.json").read_text(encoding="utf-8"))


DEMO = example("2-turned-bed")


def run(change=None, base=DEMO):
    d = copy.deepcopy(base)
    if change:
        change(d)
    spec = roomspec.Spec(d)
    res = fit.evaluate(spec)
    return res, {r["check"].id: r["status"] for r in res["rows"]}


def item(d, i):
    return next(x for x in d["furniture"] if x["id"] == i)


def box(i, size, place, **kw):
    return {"id": i, "size": size, "place": place, "source": "measured", "tol": 0, **kw}


def plain(**kw):
    """3 x 4 m room, all measured, door in the near wall."""
    d = {"room": {"width": 3000, "depth": 4000, "height": 2400, "source": "measured", "skirting": 0},
         "doors": [{"wall": "near", "hinge": 100, "latch": 900, "opens": "in", "source": "measured"}], "furniture": []}
    d.update(kw)
    return d


class Verdicts(unittest.TestCase):
    def test_demo_goes_from_conflict_to_measure_to_fits(self):
        self.assertEqual([run(base=example(s))[0]["verdict"] for s in STEPS], ["conflict", "measure", "fits"])
        self.assertEqual([(m["length"], m["sense"], m["limit"]) for m in run()[0]["measure_first"]],
                         [("room.depth", "min", 3200), ("doors[0].hinge", "within", 51), ("doors[0].leaf", "max", 843)])

    def test_limits_are_the_real_tipping_points(self):
        def depth(mm):
            return lambda d: d["room"].update(depth={"mm": mm, "source": "measured", "tol": 0})
        self.assertNotEqual(run(depth(3200))[1]["access:bed|0"], "conflict")
        self.assertEqual(run(depth(3198))[1]["access:bed|0"], "conflict")

    def test_room_too_small_is_a_conflict(self):
        self.assertEqual(run(lambda d: d["room"].update(depth=3100))[0]["verdict"], "conflict")

    def test_several_uncertain_lengths_are_all_reported(self):
        shelf = box("shelf", [1400, 300, 900], {"left": 0, "near": 0}, access=[{"side": "right", "mm": 900}, {"side": "far", "mm": 2000}])
        block = box("block", [600, 600, 900], {"right": 0, "near": 0})
        bench = box("bench", [1400, 500, 400], {"left": 0, "far": 0})
        room = {"width": {"mm": 3000, "source": "estimated", "tol": 200}, "depth": {"mm": 2900, "source": "estimated", "tol": 200}, "height": 2400, "skirting": 0}
        res, _ = run(base=plain(room=room, doors=[], furniture=[shelf, block, bench]))
        self.assertEqual({m["length"]: m["limit"] for m in res["measure_first"]}, {"room.width": 2900, "room.depth": 2800})

    def test_examples_match_across_languages(self):
        for s in STEPS:
            en, ko = run(base=example(s))[0], run(base=example(s, ".ko"))[0]
            self.assertEqual((en["verdict"], en["items"], [m["limit"] for m in en["measure_first"]]), (ko["verdict"], ko["items"], [m["limit"] for m in ko["measure_first"]]))


class Walkthrough(unittest.TestCase):
    """docs/how-it-works must keep saying what the scripts actually calculate."""

    def setUp(self):
        self.shots = json.loads((ROOT / "examples/jiwoo/shots.json").read_text(encoding="utf-8"))
        self.res = calibrate.calibrate(self.shots)

    def test_points_are_the_generated_ones(self):
        self.assertEqual(self.shots, json.loads(json.dumps(make_case.shots())))

    def test_estimates_feed_the_example_and_contain_the_truth(self):
        for name, key in (("width", "width"), ("depth", "depth"), ("ceiling", "height")):
            mm, tol, _ = self.res[name]
            self.assertEqual((DEMO["room"][key]["mm"], DEMO["room"][key]["tol"]), (mm, tol))
            self.assertLessEqual(abs(mm - make_case.TRUTH[name]), tol)

    def test_the_pages_quote_these_numbers(self):
        _, lens, _ = make_case.by_hand(self.shots)
        facts = [f"{self.res[n][0]:,} ± {self.res[n][1]}" for n in make_case.TRUTH] + [f"{v:,}" for v in make_case.TRUTH.values()]
        facts += [f"{make_case.pixel_ratio(self.shots):,.0f}", f"{lens:,.0f}", f"{run()[0]['measure_first'][0]['limit']:,}"]
        short = {c["id"]: -c["margin"] for c in fit.report_json(roomspec.Spec(example(STEPS[0])), run(base=example(STEPS[0]))[0])["checks"] if c["status"] == "conflict"}
        facts.append(str(short["access:wardrobe|0"]))
        for page in ("how-it-works.md", "how-it-works.ko.md"):
            text = (ROOT / "docs" / page).read_text(encoding="utf-8")
            for f in facts:
                self.assertIn(f, text, page)

    def test_the_promise_about_the_plus_minus_holds_in_a_small_sample(self):
        rows = [next(iter(make_case.PROMISED)), list(make_case.PROMISED)[-1]]
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            share = make_case.grade(32, 150, rows)
        for name in rows:
            self.assertGreaterEqual(share[name], 0.9, name)  # the full table, 400 pairs per row, is in docs/how-it-works.md

    def test_the_mathematics_page_quotes_the_code(self):
        import re
        shot = json.loads((ROOT / "examples/jiwoo/shots.json").read_text(encoding="utf-8"))["shots"][0]
        focal = calibrate.lens(shot)[0]
        cam = calibrate.Camera(shot["image"], focal, shot["horizon"], shot["vertical"], 0.0)
        ref, wall = shot["reference"], shot["heights"]["ceiling"]
        person, ceiling = cam.height_above(ref["base"], ref["top"]), cam.height_above(wall["base"], wall["top"])
        v, k = calibrate.intersect(*shot["horizon"]["lines"]), 1740 / person
        ratio = 2330 - make_case.pixel_ratio(self.shots)
        scripts = {"calibrate": calibrate, "validate_fit": fit, "check_points": check_points}
        for page in ("docs/math.md", "docs/math.ko.md"):
            text = (ROOT / page).read_text(encoding="utf-8")
            for part in (f"f={focal:.1f}", f"v=({v[0]:.1f},\\;{v[1]:.1f})", f"{person:.4f}", f"k={k:.1f}", f"{ceiling:.4f}\\times{k:.1f}={ceiling * k:.0f}",
                         "u=(" + ",\\,".join(f"{x:.3f}" for x in cam.up) + ")"):
                self.assertIn(part, text, page)
            self.assertRegex(text, rf"{ratio:.0f} ?mm")
            rows = re.findall(r"^\| `(\w+)\.(\w+)` \| ([\d.]+) \|", text, re.M)
            self.assertGreaterEqual(len(rows), 10)
            for module, name, value in rows:
                self.assertEqual(getattr(scripts[module], name), float(value), name)

    def test_the_plans_are_current(self):
        for i, s in enumerate(STEPS):
            for lang in ("", ".ko"):
                spec = roomspec.Spec(example(s, lang))
                self.assertEqual((ROOT / f"docs/images/plan-{i + 1}{lang}.svg").read_text(encoding="utf-8").strip(), render_floorplan.render(spec, fit.evaluate(spec)).strip(), s + lang)


class Checks(unittest.TestCase):
    def test_door_swing_on_every_wall(self):
        near = {"near": {"left": 300, "near": 300}, "far": {"left": 300, "far": 300}, "left": {"left": 300, "near": 300}, "right": {"right": 300, "near": 300}}
        for wall, place in near.items():
            door = [{"wall": wall, "hinge": 100, "latch": 900, "opens": "in", "source": "measured"}]
            _, st = run(base=plain(doors=door, furniture=[box("b", [200, 200, 500], place)]))
            self.assertEqual(st["swing:0|b"], "conflict", wall)
            far = {k: 2000 for k in place}
            self.assertEqual(run(base=plain(doors=door, furniture=[box("b", [200, 200, 500], far)]))[1]["swing:0|b"], "fits", wall)

    def test_hinge_side_matters(self):
        # 700 mm along the wall: inside the arc of a door hinged at 900, outside it only beyond the leaf
        corner = box("b", [80, 80, 500], {"left": 110, "near": 700})
        self.assertEqual(run(base=plain(furniture=[corner]))[1]["swing:0|b"], "conflict")
        flip = [{"wall": "near", "hinge": 900, "latch": 100, "opens": "in", "source": "measured"}]
        self.assertEqual(run(base=plain(doors=flip, furniture=[corner]))[1]["swing:0|b"], "fits")

    def test_outward_and_sliding_doors_sweep_nothing(self):
        for opens in ("out", "slide"):
            door = [{"wall": "near", "hinge": 100, "latch": 900, "opens": opens}]
            self.assertNotIn("swing:0|b", run(base=plain(doors=door, furniture=[box("b", [200, 200, 500], {"left": 300, "near": 300})]))[1])

    def test_sealed_off_furniture_is_found(self):
        wall = box("shelves", [2990, 300, 1800], {"left": 5, "near": 2000})
        bed = box("bed", [1000, 1500, 500], {"left": 20, "far": 20}, access=[{"side": "right", "mm": 500}])
        self.assertEqual(run(base=plain(furniture=[wall, bed]))[1]["reach:bed"], "conflict")

    def test_path_width_is_close_to_the_real_gap(self):
        for gap in (520, 600, 760):
            wall = box("shelves", [3000 - gap, 300, 1800], {"left": 0, "near": 2000})
            bed = box("bed", [1000, 1500, 500], {"left": 20, "far": 20}, access=[{"side": "right", "mm": 500}])
            spec = roomspec.Spec(plain(furniture=[wall, bed]))
            c = next(c for c in fit.checks(spec.layout(), {"reach"}) if c.id == "reach:bed")
            self.assertLessEqual(abs(c.margin + spec.path_mm - gap), fit.CELL)

    def test_switch_cannot_be_covered_but_outlet_is_a_note(self):
        fx = [{"wall": "left", "at": 2000, "z": 1200, "kind": "switch"}, {"wall": "left", "at": 2000, "z": 300, "kind": "power"}]
        res, st = run(base=plain(fixtures=fx, furniture=[box("b", [600, 400, 2000], {"left": 20, "near": 1700}, facing="right")]))
        self.assertEqual(st["fixture:0|b"], "conflict")
        self.assertEqual(len(res["power"]), 1)

    def test_things_on_a_desk_do_not_collide_with_it(self):
        desk = box("desk", [1400, 700, 720], {"right": 10, "far": 10}, category="desk", tol=50)
        mac = box("mac", [197, 197, 36], {"right": 200, "far": 200}, on="desk")
        self.assertEqual(run(base=plain(furniture=[desk, mac]))[0]["verdict"], "fits")

    def test_against_the_wall_means_against_the_skirting(self):
        raw = plain(furniture=[box("bed", [1000, 2000, 400], {"left": 0, "far": 5}), box("shelf", [500, 200, 300], {"right": 0, "near": 0}, z=1500)])
        raw["room"]["skirting"] = 12
        spec = roomspec.Spec(raw)
        bed, shelf = spec.layout().boxes
        self.assertEqual((bed.x0, spec.layout().D - bed.y1), (12, 12))
        self.assertEqual(shelf.y0, 0)  # hangs above the skirting
        for k in range(200):  # touching the skirting is fine at every room size, also after rounding
            self.assertTrue(all(c.ok for c in fit.checks(spec.layout({"room.width": 3000 + k / 7, "room.depth": 4000 + k / 11}), {"inside"})))
        self.assertNotEqual(fit.evaluate(spec)["verdict"], "conflict")

    def test_a_missing_corner_reaches_the_ceiling(self):
        corner = box("bathroom", [1000, 1200, "ceiling"], {"right": 0, "far": 0}, owned=True)
        raw = plain(furniture=[corner])
        raw["room"]["height"] = {"mm": 2300, "source": "estimated", "tol": 100}
        spec = roomspec.Spec(raw)
        self.assertEqual(fit.evaluate(spec)["verdict"], "fits")
        self.assertEqual(spec.items[0].size[2], 2300)
        self.assertEqual(spec.layout().boxes[0].y1, spec.layout().D)
        raw["furniture"].append(box("bed", [1000, 2000, 400], {"right": 0, "far": 0}))
        self.assertEqual(fit.evaluate(roomspec.Spec(raw))["verdict"], "conflict")

    def test_rotation_keeps_the_product_size(self):
        b = roomspec.Spec(plain(furniture=[box("desk", [1800, 700, 720], {"right": 0, "far": 0}, facing="left")])).layout().boxes[0]
        self.assertEqual((b.x1 - b.x0, b.y1 - b.y0), (700, 1800))

    def test_manufacturer_needs_a_link(self):
        spec = roomspec.Spec(plain(furniture=[{"id": "a", "size": [1, 1, 1], "place": {"left": 0, "near": 0}, "source": "manufacturer"}]))
        self.assertEqual(spec.items[0].source, "estimated")
        self.assertTrue(any("spec_url" in n for n in fit.notes(spec, fit.evaluate(spec))))


    def test_empty_room_is_not_called_a_fit(self):
        self.assertEqual(run(base=plain())[0]["verdict"], "empty")


class Uncertainty(unittest.TestCase):
    """Regressions fixed in v0.1.1. Each of these layouts used to get a wrong or unusable verdict."""

    def check(self, base, verdict="measure"):
        res, st = run(base=base)
        self.assertEqual(res["verdict"], verdict, {k: v for k, v in st.items() if v != "fits"})
        for lang in ("en", "ko"):
            spec = roomspec.Spec({**base, "lang": lang})
            out = fit.evaluate(spec)
            text = fit.report_md(spec, out)
            for broken in ("· ,", "inf", "nan", "None"):
                self.assertNotIn(broken, text)
            json.dumps(fit.report_json(spec, out), allow_nan=False)
        if verdict == "measure":
            self.assertTrue(res["measure_first"] or res["sizes"], "nothing to measure")
        return res, st

    def limits(self, res):
        return {(m["length"], m["sense"]): m["limit"] for m in res["measure_first"] + res["sizes"]}

    def room(self, width=3000, depth=4000, wt=0, dt=0):
        return {"width": {"mm": width, "source": "estimated", "tol": wt}, "depth": {"mm": depth, "source": "estimated", "tol": dt},
                "height": {"mm": 2400, "source": "measured", "tol": 0}, "skirting": 0}

    WINDOW = [{"wall": "far", "from": 1000, "width": 800, "sill": {"mm": 900, "source": "measured", "tol": 0}, "height": 1200}]

    # 1. Checks that exist only in the worst case

    def test_a_window_that_is_only_blocked_in_the_worst_case(self):
        shelf = box("shelf", [400, 300, 1800], {"right": 780, "far": 20})  # 20 mm clear of the window as planned
        res, st = self.check(plain(room=self.room(wt=200), windows=self.WINDOW, furniture=[shelf]))
        self.assertEqual((st["window:0|shelf"], res["items"]["shelf"]), ("measure", "measure"))
        self.assertAlmostEqual(self.limits(res)["room.width", "min"], 2980, delta=2)

    def test_two_errors_that_hide_each_other(self):
        # Less depth pushes the shelf into the window; less width as well moves it clear again.
        shelf = box("shelf", [400, 300, 1800], {"right": 1900, "near": 3350})
        res, _ = self.check(plain(room=self.room(wt=200, dt=200), windows=self.WINDOW, furniture=[shelf]))
        self.assertAlmostEqual(self.limits(res)["room.depth", "min"], 3950, delta=2)

    # 1b. The room may also be larger than estimated, or anything in between

    def test_a_larger_room_moves_an_item_in_front_of_a_window(self):
        shelf = box("shelf", [400, 300, 1800], {"right": 2020, "far": 20})  # ends 20 mm before the window, which is measured from the other wall
        res, st = self.check(plain(room=self.room(wt=200), windows=self.WINDOW, furniture=[shelf]))
        self.assertEqual(st["window:0|shelf"], "measure")
        self.assertAlmostEqual(self.limits(res)["room.width", "max"], 3020, delta=2)
        for mm, verdict in ((3018, "fits"), (3025, "conflict")):
            self.check(plain(room=self.room(width=mm), windows=self.WINDOW, furniture=[shelf]), verdict)

    def test_a_larger_room_moves_an_item_into_the_door(self):
        # Door in the left wall at 2500-3300 from the near wall; the chest is placed from the far wall.
        door = [{"wall": "left", "hinge": 2500, "latch": 3300, "opens": "in", "source": "measured", "tol": 0}]
        chest = box("chest", [400, 400, 800], {"left": 10, "far": 1620})  # as planned it ends 120 mm before the hinge
        res, st = self.check(plain(room=self.room(dt=200), doors=door, furniture=[chest]))
        self.assertEqual(st["swing:0|chest"], "measure")
        self.assertAlmostEqual(self.limits(res)["room.depth", "max"], 4120, delta=2)

    def test_a_larger_room_can_close_the_way_in(self):
        # The door is measured from the near wall, the cabinet beside it is placed from the far wall.
        door = [{"wall": "right", "hinge": 2000, "latch": 2800, "opens": "out", "source": "measured", "tol": 0}]
        cabinet = box("cabinet", [1000, 1900, 1800], {"right": 0, "far": 2100})  # ends at 1900, before the door
        rest = box("rest", [1000, 1000, 1800], {"right": 0, "near": 2850})
        bed = box("bed", [1000, 900, 400], {"left": 20, "near": 1500}, access=[{"side": "right", "mm": 500}])
        res, st = self.check(plain(room=self.room(dt=600), doors=door, furniture=[cabinet, rest, bed]))
        self.assertEqual(st["reach:bed"], "measure")
        self.assertIn(("room.depth", "max"), self.limits(res))

    def test_a_slim_item_that_passes_a_switch_halfway(self):
        # Clear of the switch as planned and in a room 200 mm wider, but not in between.
        pole = box("pole", [60, 60, 1800], {"right": 1590, "far": 0})
        switch = [{"wall": "far", "at": 1500, "z": 1200, "kind": "switch"}]
        res, st = self.check(plain(room=self.room(wt=200), fixtures=switch, furniture=[pole]))
        self.assertEqual(st["fixture:0|pole"], "measure")
        self.assertAlmostEqual(self.limits(res)["room.width", "max"], 3050, delta=2)

    def test_a_slim_item_that_blocks_the_doorway_halfway(self):
        # Beside the doorway as planned, past it in a room 300 mm wider, in the middle of it in between.
        door = [{"wall": "near", "hinge": 1000, "latch": 1900, "opens": "out", "source": "measured", "tol": 0}]
        rack = box("rack", [100, 400, 1800], {"right": 1605, "near": 0})  # 1295 to 1395, 505 mm left to walk through
        bed = box("bed", [900, 1900, 400], {"left": 20, "far": 20}, access=[{"side": "right", "mm": 500}])
        res, st = self.check(plain(room=self.room(wt=300), doors=door, furniture=[rack, bed]))
        self.assertEqual(st["reach:bed"], "measure")
        self.assertIn(("room.width", "max"), self.limits(res))

    # 1c. Thin things meet only in a narrow band of room sizes (fixed in v0.1.2)

    def test_two_thin_poles_placed_from_opposite_walls(self):
        # They overlap only while the room is 3,008 to 3,048 mm wide.
        poles = [box("a", [20, 20, 1800], {"left": 1508, "far": 500}), box("b", [20, 20, 1800], {"right": 1500, "far": 500})]
        res, st = self.check(plain(room=self.room(wt=200), furniture=poles))
        self.assertEqual(st["hit:a|b"], "measure")
        self.assertAlmostEqual(self.limits(res)["room.width", "max"], 3008, delta=1)

    def test_a_thin_lamp_in_front_of_a_slim_cabinet(self):
        cabinet = box("cabinet", [20, 600, 2000], {"left": 1510, "far": 0}, access=[{"side": "near", "mm": 600}])
        lamp = box("lamp", [30, 30, 1500], {"right": 1500, "far": 900})
        res, st = self.check(plain(room=self.room(wt=200), furniture=[cabinet, lamp]))
        self.assertEqual(st["access:cabinet|0"], "measure")

    def test_thin_things_along_the_depth_of_the_room(self):
        poles = [box("a", [20, 20, 1800], {"left": 500, "near": 2008}), box("b", [20, 20, 1800], {"left": 500, "far": 2000})]
        res, st = self.check(plain(room=self.room(dt=200), furniture=poles))
        self.assertEqual(st["hit:a|b"], "measure")
        self.assertAlmostEqual(self.limits(res)["room.depth", "max"], 4008, delta=1)

    def test_a_thin_pole_that_crosses_the_door_swing(self):
        # Placed from the right wall and 10 mm wide. The door reaches it only while the room is 3,010 to 3,060 mm wide.
        pole = box("pole", [10, 10, 1800], {"right": 2910, "near": 799})
        res, st = self.check(plain(room=self.room(wt=200), furniture=[pole]))
        self.assertEqual(st["swing:0|pole"], "measure")

    def test_a_window_higher_than_estimated_reaches_the_shelf_above(self):
        window = [{**self.WINDOW[0], "sill": {"mm": 900, "source": "estimated", "tol": 60}}]
        shelf = box("shelf", [800, 250, 200], {"left": 1000, "far": 0}, z=2130)
        res, st = self.check(plain(windows=window, furniture=[shelf]))
        self.assertEqual(st["window:0|shelf"], "measure")
        self.assertAlmostEqual(self.limits(res)["windows[0].sill", "max"], 930, delta=1)

    def test_a_room_can_be_too_small_and_too_large(self):
        shelf = box("shelf", [400, 300, 1800], {"right": 2020, "far": 20})
        bench = box("bench", [940, 400, 450], {"left": 0, "far": 600})
        block = box("block", [1990, 400, 450], {"right": 0, "far": 600})
        res, _ = self.check(plain(room=self.room(wt=200), windows=self.WINDOW, furniture=[shelf, bench, block]))
        got = self.limits(res)
        self.assertAlmostEqual(got["room.width", "min"], 2930, delta=2)
        self.assertAlmostEqual(got["room.width", "max"], 3020, delta=2)

    # 1b. Gaps an independent review of the proof found in v0.4.0: each of these was called a fit

    def test_a_smaller_item_uncovers_what_hangs_behind_its_front(self):
        def room(depth, tol):
            return plain(furniture=[box("drawers", [800, depth, 700], {"left": 20, "far": 20}, tol=tol, access=[{"side": "near", "mm": 600}]),
                                    box("cabinet", [800, 380, 700], {"left": 20, "far": 20}, z=1400)])
        self.assertEqual(run(base=room(350, 0))[1]["access:drawers|0"], "conflict")
        res, st = self.check(room(400, 50))
        self.assertEqual(st["access:drawers|0"], "measure")
        self.assertEqual(self.limits(res), {("furniture.drawers", "smaller"): 21})
        self.assertIn("must not be more than 21 mm smaller", fit.report_md(roomspec.Spec(room(400, 50)), res))
        self.assertEqual(fit.report_json(roomspec.Spec(room(400, 50)), res)["product_limits"][0]["max_smaller_mm"], 21)
        self.check(room(440, 50), "fits")

    def test_a_narrower_item_leaves_a_shorter_place_to_stand(self):
        def room(width, tol):
            return {"room": {"width": 2000, "depth": 3000, "height": 2400, "skirting": 0}, "doors": [{"wall": "near", "hinge": 1400, "latch": 1990, "opens": "out", "source": "measured", "tol": 0}],
                    "furniture": [box("drawers", [width, 500, 800], {"left": 0, "far": 0}, tol=tol, access=[{"side": "near", "mm": 100}]), box("sofa", [1480, 900, 800], {"left": 0, "far": 800})]}
        self.assertEqual(run(base=room(1650, 0))[1]["reach:drawers"], "conflict")
        self.assertEqual(self.check(room(1750, 100))[1]["reach:drawers"], "measure")

    def test_only_what_stands_on_something_moves_with_it(self):
        cabinet = box("cabinet", [800, 350, 700], {"left": 20, "far": 20}, z=1200)
        fridge = box("fridge", [600, 600, 1200], {"left": 20, "far": 20}, tol=50)
        res, st = self.check(plain(furniture=[cabinet, fridge]))
        self.assertEqual(st["hit:cabinet|fridge"], "measure")
        self.assertTrue(any('"on": "fridge"' in n for n in fit.notes(roomspec.Spec(plain(furniture=[cabinet, fridge])), res)))
        beam = box("beam", [2900, 700, "ceiling"], {"left": 0, "far": 0}, z=2000)
        self.assertEqual(self.check(plain(furniture=[beam, box("wardrobe", [1000, 600, 2000], {"left": 20, "far": 20}, tol=50)]))[1]["hit:beam|wardrobe"], "measure")
        for kw in ({"on": "fridge"}, {"on": "fridge", "z": 1200}):
            self.check(plain(furniture=[{**{k: v for k, v in cabinet.items() if k != "z"}, **kw}, fridge]), "fits")
        for wrong in ({"on": "nothing"}, {"on": "cabinet"}, {"on": "fridge", "z": 900}, {"on": "fridge", "place": {"right": 20, "near": 20}}):
            with self.assertRaises(roomspec.SpecError, msg=str(wrong)):
                roomspec.Spec(plain(furniture=[{**{k: v for k, v in cabinet.items() if k != "z"}, **wrong}, fridge]))

    def test_what_stands_on_a_lower_support_is_lower(self):
        chest = box("chest", [600, 400, 1270], {"left": 20, "far": 20}, tol=50)
        screen = box("screen", [1600, 300, 600], {"left": 20, "far": 20}, on="chest")
        switch = [{"wall": "far", "at": 1200, "z": 1200, "kind": "switch"}]
        self.assertEqual(self.check(plain(fixtures=switch, furniture=[chest, screen]))[1]["fixture:0|screen"], "measure")

    def test_a_chair_only_slides_under_a_desk(self):
        bed = box("bed", [1100, 2000, 450], {"left": 20, "far": 20})
        for category, verdict in (("bed", "measure"), ("desk", "fits")):
            chair = box("chair", [800, 600, 900], {"right": 20, "far": 20}, category="chair")
            self.check(plain(room=self.room(width=2000, wt=100), doors=[], furniture=[{**bed, "category": category}, chair]), verdict)

    def test_a_door_without_a_leaf_in_the_room_can_be_blocked_too(self):
        def room(gap, tol=0, opens="slide", wt=0):
            door = [{"wall": "near", "hinge": {"mm": 1000, "source": "estimated", "tol": tol}, "latch": 1800, "opens": opens, "source": "measured", "tol": 0}]
            return plain(room=self.room(wt=wt), doors=door, furniture=[box("a", [980, 600, 2000], {"left": 20, "near": 20}), box("b", [1980 - gap, 600, 2000], {"right": 20, "near": 20})])
        for opens in ("slide", "out"):
            self.assertEqual(run(base=room(490, opens=opens))[1]["doorway:0"], "conflict")
            self.check(room(500, opens=opens), "fits")
        self.check(room(500, tol=300), "measure")  # 500 mm free from 1,000 on: the door may start up to 300 mm earlier or later
        self.check(room(800, tol=300), "fits")
        self.check(room(540, wt=50), "measure")
        across = [box("w", [2960, 100, 2000], {"left": 20, "near": 20})]
        self.assertEqual(run(base={**room(500), "furniture": across})[1]["doorway:0"], "conflict")
        beside = [box("w", [1300, 600, 2000], {"left": 1300, "near": 20})]  # 300 mm of the opening left, and nothing on the other side
        self.assertEqual(run(base={**room(500), "furniture": beside})[1]["doorway:0"], "conflict")

    def test_an_unmeasured_door_may_be_higher(self):
        cabinet = box("cabinet", [800, 400, 300], {"left": 120, "near": 20}, z=2060)
        door = {"wall": "near", "hinge": 100, "latch": 900, "tol": 0}
        res, _ = self.check(plain(doors=[door], furniture=[cabinet]))
        self.assertAlmostEqual(self.limits(res)["doors[0].height", "max"], 2060, delta=1)
        self.check(plain(doors=[{**door, "height": 2050, "source": "measured"}], furniture=[cabinet]), "fits")

    def test_the_place_of_a_column_is_as_uncertain_as_its_size(self):
        column = box("column", [300, 300, "ceiling"], {"left": 820, "far": 0}, source="estimated", tol=50)
        self.assertEqual(self.check(plain(furniture=[box("wardrobe", [780, 600, 2000], {"left": 20, "far": 20}), column]))[1]["hit:wardrobe|column"], "measure")
        self.check(plain(furniture=[box("wardrobe", [740, 600, 2000], {"left": 20, "far": 20}), column]), "fits")
        beside = lambda left: plain(furniture=[column, box("shelf", [500, 300, 1800], {"left": left, "far": 20})])
        self.check(beside(1215), "measure")  # placed 50 mm further and 50 mm wider, the column ends at 1,220
        self.check(beside(1220), "fits")

    def test_ids_cannot_be_confused_with_each_other(self):
        for wrong in ("a|b", "a.b", "a[0]", ""):
            with self.assertRaises(roomspec.SpecError):
                roomspec.Spec(plain(furniture=[box(wrong, [100, 100, 100], {"left": 20, "near": 20})]))

    # 2. A door may be wider than estimated (swing) or narrower (walking through)

    BED = box("bed", [1000, 1500, 500], {"left": 20, "far": 20}, access=[{"side": "right", "mm": 500}])

    def door(self, width, tol, opens="in"):
        return [{"wall": "near", "hinge": 100, "latch": 100 + width, "opens": opens, "source": "estimated", "tol": tol}]

    def test_a_door_that_may_be_too_narrow_to_walk_through(self):
        for opens in ("in", "out", "slide"):
            res, st = self.check(plain(doors=self.door(520, 50, opens), furniture=[self.BED]))
            self.assertEqual(st["reach:bed"], "measure", opens)
            self.assertEqual(self.limits(res), {("doors[0].leaf", "min"): 500}, opens)

    def test_a_door_can_be_too_narrow_and_too_wide(self):
        block = box("block", [300, 200, 500], {"left": 640, "near": 0})
        res, st = self.check(plain(doors=self.door(520, 50), furniture=[self.BED, block]))
        self.assertEqual((st["reach:bed"], st["swing:0|block"]), ("measure", "measure"))
        self.assertEqual(self.limits(res), {("doors[0].leaf", "min"): 500, ("doors[0].leaf", "max"): 540})

    def test_the_path_grid_does_not_round_a_narrow_door_up(self):
        for hinge in (100, 105, 112):
            for width, status in ((490, "conflict"), (499, "conflict"), (500, "fits"), (510, "fits")):
                door = [{"wall": "near", "hinge": hinge, "latch": hinge + width, "opens": "out", "source": "measured", "tol": 0}]
                self.assertEqual(run(base=plain(doors=door, furniture=[self.BED]))[1]["reach:bed"], status, (hinge, width))

    # 3. Heights are uncertain too

    def test_a_shelf_above_a_desk_of_uncertain_height(self):
        desk = box("desk", [1400, 700, 750], {"left": 300, "far": 300}, tol=100)
        shelf = box("shelf", [800, 250, 300], {"left": 600, "far": 400}, z=800)
        res, st = self.check(plain(furniture=[desk, shelf]))
        self.assertEqual(st["hit:desk|shelf"], "measure")
        self.assertEqual(self.limits(res), {("furniture.desk", "max"): 50})

    def test_things_on_a_desk_rise_with_it(self):
        desk = box("desk", [1400, 700, 720], {"left": 300, "far": 300}, tol=50)
        monitor = box("monitor", [600, 200, 500], {"left": 600, "far": 400}, category="monitor", z=720)
        shelf = box("shelf", [800, 250, 300], {"left": 600, "far": 400}, z=1250)
        for order in ([desk, monitor, shelf], [shelf, monitor, desk]):
            res, st = self.check(plain(furniture=order))
            self.assertEqual({k for k, v in st.items() if v != "fits"}, {"hit:monitor|shelf" if order[0] is desk else "hit:shelf|monitor"})
            self.assertEqual(self.limits(res), {("furniture.desk", "max"): 30})

    # 4. Errors that only matter together

    def test_combined_errors_still_say_what_to_measure(self):
        pair = [box("a", [1450, 500, 800], {"left": 0, "far": 300}, tol=30), box("b", [1450, 500, 800], {"right": 0, "far": 300}, tol=30)]
        base = plain(room=self.room(wt=60), furniture=pair)
        res, st = self.check(base)
        self.assertEqual(st["hit:a|b"], "measure")
        self.assertEqual(self.limits(res), {("room.width", "min"): 2960})
        # Reaching the number settles it, whatever the products turn out to be.
        self.check({**base, "room": self.room(width=2960)}, "fits")
        self.check({**base, "room": self.room(width=2958)}, "measure")

    def test_combined_product_errors_give_product_limits(self):
        pair = [box("a", [1450, 500, 800], {"left": 0, "far": 300}, tol=60), box("b", [1450, 500, 800], {"right": 0, "far": 300}, tol=60)]
        res, _ = self.check(plain(room=self.room(), furniture=pair))
        self.assertEqual(set(self.limits(res)), {("furniture.a", "max"), ("furniture.b", "max")})
        for v in self.limits(res).values():
            self.assertAlmostEqual(v, 50, delta=1)

    # 5. Tolerances

    def test_impossible_tolerances_are_rejected(self):
        for tol in (-1, -0.5, float("nan"), float("inf"), "5", True):
            dim = {"mm": 2400, "source": "measured", "tol": tol}
            bad = [{"room": {"width": 3000, "depth": 4000, "height": 2400, k: dim}} for k in ("width", "depth", "height")]
            bad += [{"doors": self.door(800, tol)}, {"windows": [{**self.WINDOW[0], "sill": dim}]}, {"furniture": [box("a", [100, 100, 100], {"left": 0, "near": 0}, tol=tol)]}]
            for change in bad:
                with self.assertRaises(roomspec.SpecError, msg=(tol, change)):
                    roomspec.Spec(plain(**change))
        self.assertEqual(roomspec.Spec(plain(doors=self.door(800, 0))).doors[0]["leaf"].tol, 0)


class Positions(unittest.TestCase):
    """Added in v0.2.0: a door, window or switch may sit a little further along its wall than the photo suggested."""

    check, limits = Uncertainty.check, Uncertainty.limits
    off = staticmethod(lambda mm, tol: {"mm": mm, "source": "estimated", "tol": tol})

    def test_a_window_that_may_start_sooner(self):
        shelf = box("shelf", [400, 300, 1800], {"left": 560, "far": 20})  # ends 40 mm before the window
        window = lambda start: [{"wall": "far", "from": start, "width": 800, "sill": 900, "height": 1200, "source": "measured"}]
        self.check(plain(windows=window(1000), furniture=[shelf]), "fits")
        self.check(plain(windows=window(self.off(1000, 30)), furniture=[shelf]), "fits")
        res, st = self.check(plain(windows=window(self.off(1000, 100)), furniture=[shelf]))
        self.assertEqual(st["window:0|shelf"], "measure")
        self.assertAlmostEqual(self.limits(res)["windows[0].from", "within"], 40, delta=2)
        self.assertIn("within", fit.report_md(roomspec.Spec(plain(windows=window(self.off(1000, 100)), furniture=[shelf])), res))

    def test_a_window_that_may_be_wider_or_taller(self):
        window = lambda **o: [{"wall": "far", "from": 500, "width": 800, "sill": 900, "height": 700, "source": "measured", **o}]
        beside = box("shelf", [400, 300, 1800], {"left": 1340, "far": 20})  # starts 40 mm after the window
        self.check(plain(windows=window(), furniture=[beside]), "fits")
        res, st = self.check(plain(windows=window(width=self.off(800, 100)), furniture=[beside]))
        self.assertEqual(st["window:0|shelf"], "measure")
        self.assertAlmostEqual(self.limits(res)["windows[0].width", "max"], 841, delta=2)
        above = box("cupboard", [400, 300, 300], {"left": 700, "far": 0}, z=1660)
        self.check(plain(windows=window(sill=self.off(900, 0)), furniture=[above]), "fits")
        res, st = self.check(plain(windows=window(sill=self.off(900, 0), height=self.off(700, 100)), furniture=[above]))
        self.assertEqual(st["window:0|cupboard"], "measure")
        self.assertIn(("windows[0].height", "max"), self.limits(res))

    def test_a_door_that_may_sit_closer_to_the_cabinet(self):
        cabinet = box("cabinet", [400, 400, 1200], {"left": 960, "near": 100})  # its corner is 66 mm outside the arc of the door
        door = lambda hinge: [{"wall": "near", "hinge": hinge, "latch": 900, "opens": "in", "source": "measured", "tol": 0}]
        self.check(plain(doors=door(100), furniture=[cabinet]), "fits")
        res, st = self.check(plain(doors=[{**door(100)[0], "hinge": self.off(100, 150)}], furniture=[cabinet]))
        self.assertEqual(st["swing:0|cabinet"], "measure")
        self.assertAlmostEqual(self.limits(res)["doors[0].hinge", "within"], 65, delta=2)

    def test_a_switch_that_may_be_behind_the_wardrobe(self):
        wardrobe = box("wardrobe", [1000, 600, 2000], {"left": 0, "near": 1000}, facing="right")
        switch = lambda at: [{"wall": "left", "at": at, "z": 1200, "kind": "switch"}]
        self.check(plain(fixtures=switch(900), furniture=[wardrobe]), "fits")
        res, st = self.check(plain(fixtures=switch(self.off(900, 120)), furniture=[wardrobe]))
        self.assertEqual(st["fixture:0|wardrobe"], "measure")
        self.assertAlmostEqual(self.limits(res)["fixtures[0].at", "within"], 60, delta=2)

    def test_the_position_and_the_room_size_can_add_up(self):
        # Neither error alone reaches the window: the room has to be 30 mm smaller and the window 30 mm further right.
        shelf = box("shelf", [400, 300, 1800], {"right": 760, "far": 20})  # starts 40 mm after the window
        window = [{"wall": "far", "from": self.off(1000, 30), "width": 800, "sill": 900, "height": 1200, "source": "measured"}]
        room = Uncertainty.room(self, wt=30)
        self.check(plain(room=room, windows=[{**window[0], "from": 1000}], furniture=[shelf]), "fits")
        res, st = self.check(plain(room=room, windows=window, furniture=[shelf]))
        self.assertEqual(st["window:0|shelf"], "measure")

    def test_an_uncertain_door_in_an_open_room_is_no_problem(self):
        # Even when the door may be anywhere within 300 mm, nothing stands near it.
        bed = box("bed", [1000, 2000, 450], {"right": 0, "far": 0}, access=[{"side": "left", "mm": 500}])
        door = [{"wall": "near", "hinge": self.off(400, 300), "latch": 1200, "opens": "in", "source": "measured", "tol": 0}]
        self.check(plain(doors=door, furniture=[bed]), "fits")

    def test_an_uncertain_door_next_to_a_cabinet_may_be_blocked(self):
        bed = box("bed", [1000, 2000, 450], {"right": 0, "far": 0}, access=[{"side": "left", "mm": 500}])
        wall = box("wall", [1800, 300, 1800], {"right": 0, "near": 0})  # leaves the doorway free only if the door is where it seems
        door = lambda hinge: [{"wall": "near", "hinge": hinge, "latch": 1150, "opens": "out", "source": "measured", "tol": 0}]
        self.check(plain(doors=door(450), furniture=[bed, wall]), "fits")
        _, st = self.check(plain(doors=[{**door(450)[0], "hinge": self.off(450, 300)}], furniture=[bed, wall]))
        self.assertEqual(st["reach:bed"], "measure")

    def test_sliding_a_door_gives_the_same_answer_as_trying_each_place(self):
        import random
        r, n = random.Random(11), 0
        for _ in range(25):
            things = [box(f"f{i}", [r.randint(200, 1400), r.randint(200, 800), 1200], {r.choice(["left", "right"]): r.randint(0, 1400), "near": r.randint(0, 900)},
                          access=[{"side": r.choice(roomspec.WALLS), "mm": r.randint(300, 700)}]) for i in range(r.randint(1, 4))]
            doors = [{"wall": "near", "hinge": 1000, "latch": 1000 + r.choice([-1, 1]) * r.randint(450, 900), "opens": "out"}] + [{"wall": "far", "hinge": 300, "latch": 1100, "opens": "out"}] * r.choice([0, 0, 1])
            spec = roomspec.Spec(plain(doors=doors, furniture=things))
            at = [1000 + r.randint(-16, 16) * 25 for _ in range(6)]
            each = [fit.reachable(spec.layout({"doors[0].hinge": v})) for v in at]
            self.assertEqual(fit.reachable_wherever(spec, {}, 0, at), {i: all(e[i] for e in each) for i in each[0]})
            n += sum(len(set(e[i] for e in each)) > 1 for i in each[0])
        self.assertGreater(n, 3)  # the door's place did matter in some of them

    def test_positions_without_a_tolerance_are_pointed_out(self):
        spec = roomspec.Spec(plain(doors=[{"wall": "near", "hinge": 100, "latch": 900}], furniture=[box("a", [300, 300, 300], {"right": 0, "far": 0})]))
        self.assertIn(fit.T["en"]["n_exact"], fit.notes(spec, fit.evaluate(spec)))
        spec = roomspec.Spec(plain(furniture=[box("a", [300, 300, 300], {"right": 0, "far": 0})]))
        self.assertNotIn(fit.T["en"]["n_exact"], fit.notes(spec, fit.evaluate(spec)))


class Engine(unittest.TestCase):
    """Added in v0.2.0: the verdict no longer depends on which room sizes happen to be tried."""

    def test_the_quick_path_check_agrees_with_the_measured_one(self):
        import random
        r, n = random.Random(7), 0
        for _ in range(14):
            things = [box(f"f{i}", [r.randint(200, 1400), r.randint(200, 800), r.randint(300, 2000)],
                          {r.choice(["left", "right"]): r.randint(0, 1400), r.choice(["near", "far"]): r.randint(0, 1800)},
                          access=[{"side": r.choice(roomspec.WALLS), "mm": r.randint(300, 700)}]) for i in range(r.randint(1, 4))]
            spec = roomspec.Spec(plain(furniture=things, rules={"path": r.choice([450, 500, 600])}))
            for _ in range(2):
                L = spec.layout({"room.width": r.uniform(2800, 3200), "room.depth": r.uniform(3800, 4200), "doors[0].leaf": r.uniform(420, 900)})
                slow = {c.id: c.ok for c in fit.checks(L, {"reach"})}
                self.assertEqual(slow, {c.id: c.ok for c in fit.checks(L, {"reach"}, True)})
                n += len(slow)
        self.assertGreater(n, 60)

    def test_a_verdict_of_fits_survives_every_room_size(self):
        """Thin things aimed at each other from opposite walls: the band where they meet is far narrower than any sampling step."""
        import random
        r, fits = random.Random(3), 0
        for _ in range(60):
            W, tol = r.randint(2600, 3400), r.choice([40, 90])
            a = box("a", [r.randint(8, 20), r.randint(8, 20), 1500], {"left": r.randint(300, 1200), "near": r.randint(600, 1500)})
            gap = r.randint(-tol - 40, tol + 40)  # how far apart they are along the width, as estimated
            b = box("b", [r.randint(8, 20), r.randint(8, 20), 1500], {"right": W - a["place"]["left"] - a["size"][0] - gap - 14, "near": a["place"]["near"] + r.randint(-6, 6)})
            d = plain(room={"width": {"mm": W, "source": "estimated", "tol": tol}, "depth": 4000, "height": 2400, "source": "measured", "skirting": 0}, furniture=[a, b])
            spec = roomspec.Spec(d)
            if fit.evaluate(spec)["verdict"] != "fits":
                continue
            fits += 1
            for k in range(2 * tol + 1):
                self.assertTrue(all(c.ok for c in fit.checks(spec.layout({"room.width": W - tol + k}), fit.CHEAP)), (d, W - tol + k))
        self.assertGreater(fits, 5)

    def test_ten_pieces_of_furniture_do_not_take_long(self):
        things = [box("bed", [1100, 2000, 450], {"left": 20, "far": 20}, access=[{"side": "right", "mm": 500}]),
                  box("wardrobe", [1200, 600, 2000], {"right": 20, "near": 1000}, facing="left", access=[{"side": "left", "mm": 600}]),
                  box("desk", [1400, 650, 730], {"right": 20, "far": 20}, category="desk", access=[{"side": "near", "mm": 650}]),
                  box("chair", [600, 600, 900], {"right": 400, "far": 700}, category="chair"),
                  box("screen-1", [540, 200, 400], {"right": 100, "far": 60}, on="desk"), box("screen-2", [540, 200, 400], {"right": 700, "far": 60}, on="desk"),
                  box("pc", [220, 450, 480], {"right": 1450, "far": 40}), box("shelf", [800, 300, 1800], {"left": 20, "near": 1000}, facing="right", access=[{"side": "right", "mm": 500}]),
                  box("drawers", [500, 450, 700], {"left": 1140, "far": 20}, access=[{"side": "near", "mm": 500}]), box("lamp", [300, 300, 1500], {"left": 20, "near": 20})]
        for x in things:
            x.update(source="estimated", tol=30)
        est = lambda mm, tol: {"mm": mm, "source": "estimated", "tol": tol}
        spec = roomspec.Spec({"room": {"width": est(3800, 200), "depth": est(4200, 200), "height": est(2350, 100)},
                              "doors": [{"wall": "near", "hinge": 1500, "latch": 2300, "tol": 50}], "furniture": things})
        calls, real = [0], fit._search
        fit._search = lambda *a: calls.__setitem__(0, calls[0] + 1) or real(*a)
        try:
            fit._paths.clear()
            fit.evaluate(spec)
        finally:
            fit._search = real
        self.assertLess(calls[0], 12)  # v0.1.2 measured the walking path 81 times for this room

    def test_the_format_version_is_checked(self):
        roomspec.Spec(plain(version=1))
        with self.assertRaises(roomspec.SpecError):
            roomspec.Spec(plain(version=2))

    def test_a_tall_cabinet_that_cannot_be_stood_up(self):
        tall = box("tall", [1000, 600, 2350], {"left": 0, "far": 0})
        spec = roomspec.Spec(plain(furniture=[tall]))
        self.assertTrue(any("2,426" in n for n in fit.notes(spec, fit.evaluate(spec))))
        spec = roomspec.Spec(plain(furniture=[box("low", [1000, 600, 2000], {"left": 0, "far": 0})]))
        self.assertFalse(any("upright" in n for n in fit.notes(spec, fit.evaluate(spec))))


class BadInput(unittest.TestCase):
    def test_mistakes_are_rejected(self):
        bad = [{"place": {"left": 1, "right": 1}}, {"place": {"left": 1}}, {"size": [100, 100]}, {"size": [100, -5, 100]}, {"facing": "north"}, {"source": "guess"}, {"spec_url": "javascript:alert(1)"}]
        for change in bad:
            with self.assertRaises(roomspec.SpecError, msg=change):
                roomspec.Spec(plain(furniture=[{**box("b", [100, 100, 100], {"left": 0, "near": 0}), **change}]))
        with self.assertRaises(roomspec.SpecError):
            roomspec.Spec(plain(furniture=[box("b", [1, 1, 1], {"left": 0, "near": 0})] * 2))


    def test_misspelled_and_unknown_fields_are_rejected(self):
        # A misspelled "access" used to be ignored, so the check was skipped and the verdict said fits.
        item = box("b", [100, 100, 100], {"left": 0, "near": 0})
        door = plain()["doors"][0]
        window = {"wall": "far", "from": 500, "width": 900, "sill": 900, "height": 1000}
        switch = {"wall": "left", "at": 500, "z": 1200, "kind": "switch"}
        bad = [{"furniture": [{**item, "acess": [{"side": "near", "mm": 600}]}]}, {"furniture": [{**item, "category": "bedd"}]},
               {"furniture": [{**item, "access": [{"side": "near", "mm": 600, "reason": "x"}]}]}, {"furnitures": []},
               {"doors": [{**door, "open": "in"}]}, {"windows": [{**window, "sil": 900}]}, {"fixtures": [{**switch, "kind": "swich"}]},
               {"room": {"width": 3000, "depth": 4000, "height": 2400, "skirtting": 10}}, {"rules": {"paths": 600}}, {"lang": "kr"}]
        for change in bad:
            with self.assertRaises(roomspec.SpecError, msg=change):
                roomspec.Spec(plain(**change))
        roomspec.Spec(plain(note="free text", furniture=[{**item, "note": "bought in 2020", "_colour": "oak"}]))  # notes are welcome

    def test_impossible_numbers_are_rejected(self):
        item = box("b", [100, 100, 100], {"left": 0, "near": 0})
        door = plain()["doors"][0]
        window = {"wall": "far", "from": 500, "width": 900, "sill": 900, "height": 1000}
        switch = {"wall": "left", "at": 500, "z": 1200, "kind": "switch"}
        room = {"width": 3000, "depth": 4000, "height": 2400}
        bad = [{"room": {**room, "width": 0}}, {"room": {**room, "depth": float("nan")}}, {"room": {**room, "height": "2400"}}, {"room": {**room, "skirting": -5}},
               {"room": {**room, "width": {"mm": 3000, "source": "estimated", "tol": 3000}}},
               {"doors": [{**door, "hinge": "100"}]}, {"doors": [{**door, "latch": 100}]}, {"doors": [{**door, "hinge": 2500, "latch": 3300}]}, {"doors": [{**door, "height": 0}]},
               {"windows": [{**window, "from": 2500}]}, {"windows": [{**window, "width": -900}]}, {"windows": [{**window, "from": -10}]}, {"windows": [{**window, "height": 0}]},
               {"fixtures": [{**switch, "at": 9000}]}, {"fixtures": [{**switch, "z": float("inf")}]},
               {"furniture": [{**item, "access": [{"side": "near", "mm": -600}]}]}, {"furniture": [{**item, "z": -1}]}, {"furniture": [{**item, "z": "730"}]},
               {"furniture": [{**item, "place": {"left": "0", "near": 0}}]}, {"furniture": [{**item, "size": [100, float("nan"), 100]}]}, {"furniture": [{**item, "price": "cheap"}]},
               {"rules": {"path": 0}}, {"furniture": {"id": "b"}}, {"doors": "none"}]
        for change in bad:
            with self.assertRaises(roomspec.SpecError, msg=change):
                roomspec.Spec(plain(**change))


class Calibration(unittest.TestCase):
    """Project a room of known size through a virtual camera, then try to get it back."""
    W, D, H, F = 2500, 3200, 2300, 850

    def px(self, x, y, z, pitch=math.radians(6), yaw=math.radians(-8), cam=(1300, 200, 1500), roll=0.0):
        x, y, z = x - cam[0], y - cam[1], z - cam[2]
        x, y = x * math.cos(yaw) - y * math.sin(yaw), x * math.sin(yaw) + y * math.cos(yaw)
        d = y * math.cos(pitch) - z * math.sin(pitch)
        u, v = self.F * x / d, -self.F * (z * math.cos(pitch) + y * math.sin(pitch)) / d
        return [324 + u * math.cos(roll) - v * math.sin(roll), 576 + u * math.sin(roll) + v * math.cos(roll)]

    def shot(self, off_wall):
        p, W, D, H = self.px, self.W, self.D, self.H
        return {"image": [648, 1152], "focal_px": self.F, "horizon": {"lines": [[p(0, 1200, 0), p(0, D, 0)], [p(0, 1200, H), p(0, D, H)]]},
                "reference": {"base": p(800, D - off_wall, 0), "top": p(800, D - off_wall, 1720), "mm": 1720},
                "heights": {"ceiling": {"base": p(800, D, 0), "top": p(800, D, H)}}, "floor_spans": {"width": [p(0, D, 0), p(W, D, 0)]},
                "ceiling_spans": {"width": [p(0, D, H), p(W, D, H)]},
                "on_wall": {"window": {"floor_line": [p(0, D, 0), p(W, D, 0)], "points": [p(520, D, 1100), p(1970, D, 2300)]}}}

    def test_recovers_the_room_however_far_the_person_stands_from_the_wall(self):
        for off in (0, 150, 800):
            r = calibrate.calibrate({"shots": [self.shot(off)]}, runs=200)
            for name, true in (("ceiling", 2300), ("width", 2500), ("window.run", 1450), ("window.rise", 1200), ("window.z", 1100)):
                self.assertLessEqual(abs(r[name][0] - true), 10, (name, off))
                self.assertGreater(r[name][1], 0)

    def test_second_shot_can_use_the_ceiling_as_its_ruler(self):
        second = self.shot(0)
        h = second.pop("heights")["ceiling"]
        second["reference"] = {**h, "mm": "ceiling"}
        second.pop("ceiling_spans")
        r = calibrate.calibrate({"shots": [self.shot(150), second]}, runs=200)
        self.assertLessEqual(abs(r["width"][0] - 2500), 20)

    def test_a_vertical_edge_cancels_camera_tilt_even_sideways(self):
        p, W, D, H = self.px, self.W, self.D, self.H
        for deg in (5, -12, 90):
            q = lambda x, y, z: p(x, y, z, roll=math.radians(deg))
            shot = {"image": [648, 1152], "focal_px": self.F, "horizon": {"lines": [[q(0, 1200, 0), q(0, D, 0)], [q(0, 1200, H), q(0, D, H)]]},
                    "vertical": [q(0, D, 0), q(0, D, H)], "reference": {"base": q(800, D - 200, 0), "top": q(800, D - 200, 1720), "mm": 1720},
                    "heights": {"ceiling": {"base": q(800, D, 0), "top": q(800, D, H)}}, "floor_spans": {"width": [q(0, D, 0), q(W, D, 0)]}}
            r = calibrate.calibrate({"shots": [shot]}, runs=100)
            self.assertEqual((r["ceiling"][0], r["width"][0]), (2300, 2500), deg)

    def test_two_walls_reveal_the_focal_length(self):
        q = lambda x, y, z: self.px(x, y, z, yaw=math.radians(-40), pitch=math.radians(8), roll=math.radians(3))
        W, D, H = self.W, self.D, self.H
        shot = {"image": [648, 1152], "focal_equiv_mm": 40,  # wrong on purpose
                "horizon": {"lines": [[q(W, 2000, 0), q(W, D, 0)], [q(W, 2000, H), q(W, D, H)]], "lines_2": [[q(1500, D, 0), q(W, D, 0)], [q(1500, D, H), q(W, D, H)]]},
                "reference": {"base": q(W, D, 0), "top": q(W, D, H), "mm": 2300}, "floor_spans": {"part": [q(1500, D, 0), q(W, D, 0)]}}
        self.assertEqual(calibrate.calibrate({"shots": [shot]}, runs=100)["part"][0], 1000)

    def test_partial_spans_add_up(self):
        p, D = self.px, self.D
        s = self.shot(0)
        s["floor_spans"] = {"a": [p(0, D, 0), p(900, D, 0)], "b": [p(900, D, 0), p(2500, D, 0)]}
        s.pop("ceiling_spans")
        r = calibrate.calibrate({"shots": [s], "sums": {"width": ["a", "b"]}}, runs=200)
        self.assertEqual(r["width"][0], 2500)
        self.assertGreaterEqual(r["width"][1], max(r["a"][1], r["b"][1]))
        with self.assertRaises(calibrate.ShotError):
            calibrate.calibrate({"shots": [s], "sums": {"width": ["a", "nope"]}}, runs=20)

    # Added in v0.3.0

    @staticmethod
    def jpeg(width, height, equiv=None, zoom=None):
        """The smallest file that says what a phone says about a photo."""
        entries = [(0xA405, 3, equiv)] if equiv else []
        tiff = b"II*\0" + (8).to_bytes(4, "little") + (1).to_bytes(2, "little") + (0x8769).to_bytes(2, "little") + (4).to_bytes(2, "little") + (1).to_bytes(4, "little") + (26).to_bytes(4, "little") + bytes(4)
        extra = b""
        if zoom:
            at = 26 + 2 + 12 * (len(entries) + 1) + 4
            entries.append((0xA404, 5, at))
            extra = int(zoom * 100).to_bytes(4, "little") + (100).to_bytes(4, "little")
        tiff += len(entries).to_bytes(2, "little") + b"".join(tag.to_bytes(2, "little") + kind.to_bytes(2, "little") + (1).to_bytes(4, "little") + v.to_bytes(4, "little") for tag, kind, v in entries) + bytes(4) + extra
        app1 = b"Exif\0\0" + tiff
        frame = b"\x08" + height.to_bytes(2, "big") + width.to_bytes(2, "big") + b"\x01\x01\x11\x00"
        return b"\xff\xd8\xff\xe1" + (len(app1) + 2).to_bytes(2, "big") + app1 + b"\xff\xc0" + (len(frame) + 2).to_bytes(2, "big") + frame + b"\xff\xda\x00\x02"

    def test_the_photo_file_states_the_focal_length(self):
        import tempfile
        self.assertEqual(calibrate.exif(self.jpeg(4032, 3024, 26)), ((4032, 3024), 26.0))
        self.assertEqual(calibrate.exif(self.jpeg(4032, 3024, 26, zoom=2.0)), ((4032, 3024), None))  # digital zoom: the number no longer describes the picture
        self.assertEqual(calibrate.exif(b"not a picture"), (None, None))
        shot = self.shot(150)
        del shot["focal_px"], shot["floor_spans"]
        blind = calibrate.calibrate({"shots": [shot]}, runs=300)
        self.assertTrue(any("focal length unknown" in n for n in blind.notes))
        with tempfile.TemporaryDirectory() as d:
            Path(d, "a.jpg").write_bytes(self.jpeg(648, 1152, 26))  # 850 px is 25.5 mm on this picture
            Path(d, "cut.jpg").write_bytes(self.jpeg(648, 900, 26))
            told = calibrate.calibrate({"shots": [{**shot, "photo": "a.jpg"}]}, runs=300, base=d)
            self.assertEqual(told.notes, [])
            self.assertLess(told["width"][2][0][2], blind["width"][2][0][2])
            self.assertLessEqual(abs(told["width"][0] - 2500), told["width"][1])
            cut = calibrate.calibrate({"shots": [{**shot, "photo": "cut.jpg"}]}, runs=50, base=d)
            self.assertTrue(any("cropped" in n for n in cut.notes))
            with self.assertRaises(calibrate.ShotError):
                calibrate.calibrate({"shots": [{**shot, "photo": "missing.jpg"}]}, runs=20, base=d)

    def test_a_point_behind_the_lens_is_not_on_the_wall(self):
        cam = calibrate.Camera((1600, 1200), 1200, {"y": 600}, None, 0.0)
        line = [(200, 1100), (500, 800)]  # this wall runs to the vanishing point (700, 600)
        self.assertGreater(cam.on_wall(line, (300, 700))[2], 0)
        with self.assertRaises(calibrate.ShotError):
            cam.on_wall(line, (900, 700))

    def test_rounding_the_length_does_not_eat_into_the_tolerance(self):
        lines, real = [], calibrate.fold
        calibrate.fold = lambda rows: lines.append(real(rows)) or lines[-1]
        try:
            res = calibrate.calibrate(json.loads((ROOT / "examples/jiwoo/shots.json").read_text(encoding="utf-8")))
        finally:
            calibrate.fold = real
        for (name, (mm, tol, _)), (_, line) in zip(res.items(), lines[-len(res):]):
            self.assertGreaterEqual(sum(abs(v - mm) <= tol for v in line), calibrate.COVER * len(line), name)

    def test_where_a_window_starts_along_its_wall(self):
        s = self.shot(150)
        s["on_wall"]["window"]["corner"] = self.px(0, self.D, 0)
        r = calibrate.calibrate({"shots": [s]}, runs=200)
        self.assertLessEqual(abs(r["window.from"][0] - 520), 10)
        self.assertGreaterEqual(r["window.from"][1], 10)

    def test_things_on_a_wall_get_room_for_the_wrong_edge_of_the_frame(self):
        r = calibrate.calibrate({"shots": [self.shot(150)]}, runs=200)
        for part in ("run", "rise", "z"):
            self.assertGreaterEqual(r["window." + part][1], calibrate.EDGE)

    def test_floor_and_ceiling_edge_of_one_wall_are_two_measurements(self):
        s = self.shot(150)
        self.assertEqual(len(calibrate.calibrate({"shots": [s]}, runs=200)["width"][2]), 2)
        s["ceiling_spans"]["width"][1] = self.px(self.W - 500, self.D, self.H)
        self.assertTrue(any("disagree" in n for n in calibrate.calibrate({"shots": [s]}, runs=200).notes))

    def test_a_distance_from_the_far_corner_is_taken_from_the_wall_length(self):
        s = self.shot(150)
        w = s["on_wall"]["window"]
        s["on_wall"] = {"end": {**w, "points": w["points"][::-1], "corner": self.px(self.W, self.D, 0)}}
        r = calibrate.calibrate({"shots": [s], "sums": {"window.to": [["width", "-end.from"]]}}, runs=200)
        self.assertLessEqual(abs(r["window.to"][0] - 1970), 20)
        self.assertGreaterEqual(r["window.to"][1], calibrate.EDGE)

    def test_an_error_in_the_first_photo_carries_into_the_second(self):
        def width_tol(height):
            first, second = self.shot(150), self.shot(0)
            first["reference"]["mm"] = height
            first.pop("floor_spans"), first.pop("ceiling_spans"), first.pop("on_wall")
            h = second.pop("heights")["ceiling"]
            second["reference"] = {**h, "mm": "ceiling"}
            second.pop("ceiling_spans"), second.pop("on_wall")
            r = calibrate.calibrate({"shots": [first, second]}, runs=400)
            return r["ceiling"][1] / r["ceiling"][0], r["width"][1] / r["width"][0]
        sure, unsure = width_tol(1720), width_tol([1620, 1820])
        self.assertGreater(unsure[0], 0.045)  # nobody knows the person's height to better than 10 cm here
        self.assertGreater(unsure[1], 0.045)  # so the width measured with that ceiling cannot be surer
        self.assertLess(sure[1], unsure[1])

    def test_an_ultra_wide_lens_is_pointed_out(self):
        self.F = 540  # 16 mm on this picture
        try:
            q = lambda x, y, z: self.px(x, y, z, yaw=math.radians(-40), pitch=math.radians(8))
            W, D, H = self.W, self.D, self.H
            shot = {"image": [648, 1152], "horizon": {"lines": [[q(W, 2000, 0), q(W, D, 0)], [q(W, 2000, H), q(W, D, H)]], "lines_2": [[q(1500, D, 0), q(W, D, 0)], [q(1500, D, H), q(W, D, H)]]},
                    "reference": {"base": q(W, D, 0), "top": q(W, D, H), "mm": 2300}, "floor_spans": {"part": [q(1500, D, 0), q(W, D, 0)]}}
            self.assertTrue(any("ultra-wide" in n for n in calibrate.calibrate({"shots": [shot]}, runs=50).notes))
        finally:
            del self.F

    def test_picked_points_are_drawn_over_the_photo(self):
        shot = {**self.shot(150), "vertical": [self.px(0, self.D, 0), self.px(0, self.D, self.H)]}
        drawn = check_points.marks(shot)
        self.assertEqual({m[0] for m in drawn}, {"horizon.lines", "vertical", "reference", "heights.ceiling", "floor_spans.width", "ceiling_spans.width",
                                                 "on_wall.window.floor_line", "on_wall.window.points"})
        pixels = bytearray(3 * 60 * 40)
        check_points.draw(pixels, 60, 40, [20, 10], [30, 15], (255, 0, 0), True, 1)
        at = lambda x, y: bytes(pixels[3 * (y * 60 + x):3 * (y * 60 + x) + 3])
        self.assertEqual({at(2, 1), at(20, 10), at(50, 25)}, {b"\xff\0\0"})  # all along the line, beyond the two points as well
        self.assertEqual(at(50, 5), b"\0\0\0")

    def test_a_line_that_leaves_its_edge_is_named(self):
        w, h, edge = 400, 300, lambda x: 100 + x / 4  # a wall that is a little darker above a sloping edge
        gray = [200 if y > edge(x) else 196 for y in range(h) for x in range(w)]
        self.assertIsNone(check_points.clearer(gray, w, h, [50, edge(50)], [350, edge(350)]))
        a, b = check_points.clearer(gray, w, h, [50, edge(50) + 15], [350, edge(350)])
        self.assertLess(abs(a[1] - edge(a[0])), 4)
        self.assertLess(abs(b[1] - edge(b[0])), 4)
        self.assertIsNone(check_points.clearer([200] * (w * h), w, h, [50, 100], [350, 150]))  # bare wall: nothing to go by

    def test_impossible_points_are_refused(self):
        s = self.shot(0)
        s["floor_spans"]["width"][0] = [10, 10]
        with self.assertRaises(calibrate.ShotError):
            calibrate.calibrate({"shots": [s]}, runs=20)


class Version(unittest.TestCase):
    def test_the_same_version_everywhere(self):
        import re
        skill, log = ((ROOT / f).read_text(encoding="utf-8") for f in ("skills/bodyjulja/SKILL.md", "CHANGELOG.md"))
        self.assertEqual(re.search(r'^  version: "(.+)"$', skill, re.M).group(1), version.VERSION)
        self.assertEqual(re.search(r"^## v(\S+)", log, re.M).group(1), version.VERSION)

    def test_every_script_states_it(self):
        import subprocess
        for f in sorted((ROOT / "skills/bodyjulja/scripts").glob("*.py")):
            if "argparse.ArgumentParser" in f.read_text(encoding="utf-8") and f.stem != "blender_scene":
                said = subprocess.run([sys.executable, str(f), "--version"], capture_output=True, text=True).stdout
                self.assertEqual(said.strip(), f"Bodyjulja {version.VERSION}", f.name)


class VirtualRooms(unittest.TestCase):
    """Points an agent picked in rendered photos of rooms whose size is known."""

    def test_the_true_size_is_inside_the_plus_minus(self):
        for room in "abc":
            folder = ROOT / f"examples/virtual/room-{room}"
            truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))["room"]
            got = calibrate.calibrate(json.loads((folder / "shots.json").read_text(encoding="utf-8")), runs=400, base=folder)
            for name, key in (("ceiling", "height"), ("width", "width"), ("depth", "depth")):
                self.assertLessEqual(abs(got[name][0] - truth[key]), got[name][1], (room, name))

    def test_a_wrong_point_is_found_in_the_photo(self):
        import contextlib, io, shutil, tempfile
        from unittest import mock
        if not shutil.which("ffmpeg"):
            self.skipTest("needs ffmpeg")
        folder = ROOT / "examples/virtual/room-b"
        doc = json.loads((folder / "shots.json").read_text(encoding="utf-8"))
        for s in doc["shots"]:
            s["photo"] = str(folder / s["photo"])

        def said():
            with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as out:
                (Path(d) / "shots.json").write_text(json.dumps(doc), encoding="utf-8")
                with mock.patch.object(sys, "argv", ["check_points.py", f"{d}/shots.json", "--out", f"{d}/check"]):
                    check_points.main()
                self.assertEqual(len(list(Path(d, "check").glob("*.png"))), 3)
            return out.getvalue()
        self.assertNotIn("!", said())
        doc["shots"][2]["horizon"]["lines"][0] = [[160, 126], [322, 201]]  # what the agent picked at first
        self.assertIn("! horizon.lines [160, 126]", said())


class Outputs(unittest.TestCase):
    def test_plan_viewer_and_list_build_in_both_languages(self):
        for lang in ("en", "ko"):
            d = copy.deepcopy(DEMO)
            d["lang"], d["name"] = lang, "A <b> & \"c\""
            spec = roomspec.Spec(d)
            res = fit.evaluate(spec)
            xml.dom.minidom.parseString(render_floorplan.render(spec, res))
            html = build_viewer.build(spec)
            self.assertNotIn("__DATA__", html)
            self.assertNotIn("http://", html)
            json.loads(html.split('id="data">')[1].split("</script>")[0])
            self.assertIn(fit.T[lang]["v_measure"], fit.report_md(spec, res))
            self.assertIn("www.ikea.com", fit.shopping_md(spec, res))
            empty = roomspec.Spec({**d, "furniture": []})
            xml.dom.minidom.parseString(render_floorplan.render(empty, fit.evaluate(empty)))
            self.assertIn(fit.T[lang]["v_empty"], build_viewer.build(empty))

    def test_parts_never_exceed_the_product(self):
        for c in ("desk", "table", "bed", "wardrobe", "shelf", "chair", "sofa", "monitor", "pc", "other"):
            for size in ([1000, 600, 750], [450, 450, 400], [2000, 900, 2100]):
                it = roomspec.Item({"id": "x", "category": c, "size": size, "place": {"left": 0, "near": 0}}, "t")
                for u0, u1, v0, v1, z0, z1, _ in roomspec.parts(it):
                    self.assertTrue(-.01 <= u0 < u1 <= size[0] + .01 and -.01 <= v0 < v1 <= size[1] + .01 and -.01 <= z0 < z1 <= size[2] + .01, (c, size, (u0, u1, v0, v1, z0, z1)))


if __name__ == "__main__":
    unittest.main()
