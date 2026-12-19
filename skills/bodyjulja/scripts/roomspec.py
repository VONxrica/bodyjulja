"""room.json loader shared by every Bodyjulja script. Standard library only, Python 3.9+.

Coordinates: stand with your back to the `near` wall, facing the `far` wall
(normally the main window). Origin is the near-left floor corner, +x runs right,
+y runs toward the far wall, +z runs up. Everything is in millimetres.
"""
import json
import math
from pathlib import Path

WALLS = ("near", "far", "left", "right")
SOURCES = ("measured", "manufacturer", "estimated")
# How wrong a number may be when room.json does not say. Estimates from a camera
# are rarely better than this; calibrate.py reports a tighter figure when it can.
DEFAULT_TOL = {"measured": 10, "manufacturer": 5, "estimated": 100}
ROOM_ESTIMATE_TOL = {"width": 200, "depth": 200, "height": 100}


class SpecError(Exception):
    """room.json is wrong in a way the user or agent has to fix."""


class Dim:
    """A length together with where it came from and how far off it may be."""

    def __init__(self, mm, source, tol):
        self.mm, self.source, self.tol = float(mm), source, float(tol)


def _tol(raw, where):
    """A tolerance widens the worst case. Negative or NaN would turn it into a best case."""
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw) or raw < 0:
        raise SpecError(f"{where}: tol must be 0 or a positive number in mm, got {raw!r}")
    return float(raw)


def _dim(raw, where, default_source="estimated", est_tol=None):
    d = raw if isinstance(raw, dict) else {"mm": raw}
    mm, source = d.get("mm"), d.get("source", default_source)
    if isinstance(mm, bool) or not isinstance(mm, (int, float)):
        raise SpecError(f"{where}: expected a number in mm or {{\"mm\": ..., \"source\": ...}}, got {raw!r}")
    if source not in SOURCES:
        raise SpecError(f"{where}: source must be one of {', '.join(SOURCES)}, got {source!r}")
    tol = d.get("tol")
    if tol is None:
        tol = est_tol if source == "estimated" and est_tol is not None else DEFAULT_TOL[source]
    return Dim(mm, source, _tol(tol, where))


def _need(d, key, where):
    if key not in d:
        raise SpecError(f"{where}: missing \"{key}\"")
    return d[key]


def _wall(d, where):
    w = _need(d, "wall", where)
    if w not in WALLS:
        raise SpecError(f"{where}: wall must be one of {', '.join(WALLS)}, got {w!r}")
    return w


class Item:
    def __init__(self, raw, where):
        self.raw = raw
        self.id = str(_need(raw, "id", where))
        where = f"furniture \"{self.id}\""
        self.name = raw.get("name", self.id)
        self.category = raw.get("category", "other")
        size = _need(raw, "size", where)
        if not (isinstance(size, list) and len(size) == 3 and all(isinstance(v, (int, float)) and v > 0 for v in size)):
            raise SpecError(f"{where}: size must be [width, depth, height] in mm, as printed on the product page")
        self.size = [float(v) for v in size]
        self.facing = raw.get("facing", "near")
        if self.facing not in WALLS:
            raise SpecError(f"{where}: facing must be one of {', '.join(WALLS)} (the wall its front looks at)")
        self.place = _need(raw, "place", where)
        if len(self.place) != 2 or len({"left", "right"} & set(self.place)) != 1 or len({"near", "far"} & set(self.place)) != 1:
            raise SpecError(f"{where}: place needs one of left/right and one of near/far, e.g. {{\"right\": 30, \"far\": 50}}")
        self.z = float(raw.get("z", 0))
        self.access = raw.get("access", [])
        for a in self.access:
            if a.get("side") not in WALLS or not isinstance(a.get("mm"), (int, float)):
                raise SpecError(f"{where}: each access entry needs side ({'/'.join(WALLS)}) and mm")
        self.owned = bool(raw.get("owned", False))
        self.url = raw.get("spec_url")
        if self.url and not str(self.url).lower().startswith(("https://", "http://")):
            raise SpecError(f"{where}: spec_url must start with https:// or http://")  # it becomes a clickable link
        claimed = raw.get("source", "estimated")
        if claimed not in SOURCES:
            raise SpecError(f"{where}: source must be one of {', '.join(SOURCES)}")
        # A manufacturer badge without a link is a claim nobody can check.
        self.unproven = claimed == "manufacturer" and not self.url
        self.source = "estimated" if self.unproven else claimed
        tol = raw.get("tol")
        self.tol = _tol(tol if tol is not None else {"measured": 10, "manufacturer": 5, "estimated": 50}[self.source], where)

    @property
    def movable(self):
        return self.category == "chair"


class Spec:
    def __init__(self, raw):
        self.raw = raw
        self.name = raw.get("name", "Bodyjulja")
        self.lang = raw.get("lang", "en")
        self.currency = raw.get("currency", "KRW")
        self.path_mm = float(raw.get("rules", {}).get("path", 500))
        room = _need(raw, "room", "room.json")
        src = room.get("source", "estimated")
        self.room = {k: _dim(_need(room, k, "room"), f"room.{k}", src, ROOM_ESTIMATE_TOL[k]) for k in ("width", "depth", "height")}
        self.skirting = float(room.get("skirting", 12))
        self.doors, self.windows, self.fixtures = [], [], []
        for i, d in enumerate(raw.get("doors", [])):
            w = f"doors[{i}]"
            opens = d.get("opens", "in")
            if opens not in ("in", "out", "slide"):
                raise SpecError(f"{w}: opens must be in, out or slide")
            s = d.get("source", "estimated")
            self.doors.append({"wall": _wall(d, w), "hinge": float(_need(d, "hinge", w)), "opens": opens,
                               "dir": 1 if _need(d, "latch", w) > d["hinge"] else -1,
                               "leaf": _dim({"mm": abs(d["latch"] - d["hinge"]), "source": s, **({"tol": d["tol"]} if "tol" in d else {})}, w, s, 50),
                               "height": float(d.get("height", 2050)), "source": s})
        for i, d in enumerate(raw.get("windows", [])):
            w = f"windows[{i}]"
            s = d.get("source", "estimated")
            self.windows.append({"wall": _wall(d, w), "from": float(_need(d, "from", w)), "width": float(_need(d, "width", w)),
                                 "sill": _dim(_need(d, "sill", w), f"{w}.sill", s), "height": float(_need(d, "height", w)), "source": s})
        for i, d in enumerate(raw.get("fixtures", [])):
            w = f"fixtures[{i}]"
            self.fixtures.append({"wall": _wall(d, w), "at": float(_need(d, "at", w)), "z": float(_need(d, "z", w)),
                                  "kind": d.get("kind", "power"), "label": d.get("label", d.get("kind", "power")),
                                  "source": d.get("source", "estimated")})
        self.items = [Item(d, f"furniture[{i}]") for i, d in enumerate(raw.get("furniture", []))]
        ids = [it.id for it in self.items]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            raise SpecError(f"furniture ids must be unique, repeated: {', '.join(sorted(dup))}")
        self.supports = self._supports()

    def _supports(self):
        """[(item, the items it stands on)], lowest first. Something at desk height beside the desk hangs on the wall."""
        W, D = self.room["width"].mm, self.room["depth"].mm
        boxes, out = [Box(it, W, D, 0.0) for it in self.items], []
        for a in sorted(boxes, key=lambda b: b.z0):
            under = [s.item for s in boxes if s is not a and abs(s.z1 - a.z0) <= 1
                     and min(a.x1, s.x1) - max(a.x0, s.x0) > 1 and min(a.y1, s.y1) - max(a.y0, s.y0) > 1]
            if under:
                out.append((a.item, under))
        return out

    def knobs(self):
        """Every uncertain length as (name, nominal, worst case, source).

        Lengths that can hurt in both directions are listed twice. A larger room moves furniture placed
        from one wall toward openings measured from the other; a wider door sweeps more floor, a narrower
        one leaves less room to walk through; a window may start lower or reach higher.
        """
        out = [(f"room.{k}", d.mm, d.mm - d.tol, d.source) for k, d in self.room.items()]
        out += [(f"room.{k}", self.room[k].mm, self.room[k].mm + self.room[k].tol, self.room[k].source) for k in ("width", "depth")]
        for i, d in enumerate(self.doors):
            leaf = d["leaf"]
            out += [(f"doors[{i}].leaf", leaf.mm, leaf.mm + leaf.tol, d["source"])] if d["opens"] == "in" else []
            out += [(f"doors[{i}].leaf", leaf.mm, max(leaf.mm - leaf.tol, 0.0), d["source"])]
        for i, w in enumerate(self.windows):
            out += [(f"windows[{i}].sill", w["sill"].mm, w["sill"].mm + s * w["sill"].tol, w["sill"].source) for s in (-1, 1)]
        return out + [(f"furniture.{it.id}", 0.0, it.tol, it.source) for it in self.items]

    def layout(self, over=None):
        """Resolve the room to plain numbers. `over` maps knob names to replacement values."""
        return Layout(self, over or {})


class Box:
    """One placed item as an axis-aligned box."""

    def __init__(self, item, W, D, grow, lift=0.0):
        self.item = item
        w, d, h = (v + grow for v in item.size)
        dx, dy = (w, d) if item.facing in ("near", "far") else (d, w)
        p = item.place
        self.x0 = p["left"] if "left" in p else W - p["right"] - dx
        self.y0 = p["near"] if "near" in p else D - p["far"] - dy
        self.x1, self.y1 = self.x0 + dx, self.y0 + dy
        self.z0 = item.z + lift
        self.z1 = self.z0 + h

    @property
    def rect(self):
        return self.x0, self.x1, self.y0, self.y1


class Layout:
    def __init__(self, spec, over):
        get = lambda name, dim: over.get(name, dim.mm)
        self.spec = spec
        self.W, self.D, self.H = (get(f"room.{k}", spec.room[k]) for k in ("width", "depth", "height"))
        grow = {it.id: over.get(f"furniture.{it.id}", 0.0) for it in spec.items}
        lift = {}  # what stands on a desk goes up with it when the desk is taller than entered
        for it, under in spec.supports:
            lift[it.id] = max(grow[s.id] + lift.get(s.id, 0.0) for s in under)
        self.boxes = [Box(it, self.W, self.D, grow[it.id], lift.get(it.id, 0.0)) for it in spec.items]
        self.doors = [dict(d, leaf=get(f"doors[{i}].leaf", d["leaf"])) for i, d in enumerate(spec.doors)]
        for d in self.doors:
            a, b = d["hinge"], d["hinge"] + d["dir"] * d["leaf"]
            d["lo"], d["hi"] = min(a, b), max(a, b)
        self.windows = [dict(w, sill=get(f"windows[{i}].sill", w["sill"])) for i, w in enumerate(spec.windows)]

    def wall_frame(self, wall):
        """(origin, along, inward): how to turn a position along a wall into x, y."""
        return {"near": ((0, 0), (1, 0), (0, 1)), "far": ((0, self.D), (1, 0), (0, -1)),
                "left": ((0, 0), (0, 1), (1, 0)), "right": ((self.W, 0), (0, 1), (-1, 0))}[wall]

    def wall_length(self, wall):
        return self.W if wall in ("near", "far") else self.D

    def zone(self, box, side, mm):
        """Floor rectangle of depth mm in front of one side of a box."""
        x0, x1, y0, y1 = box.rect
        return {"near": (x0, x1, y0 - mm, y0), "far": (x0, x1, y1, y1 + mm),
                "left": (x0 - mm, x0, y0, y1), "right": (x1, x1 + mm, y0, y1)}[side]

    def gap_to_wall(self, box, wall):
        return {"near": box.y0, "far": self.D - box.y1, "left": box.x0, "right": self.W - box.x1}[wall]


def load(path):
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SpecError(f"{path} does not exist")
    except json.JSONDecodeError as e:
        raise SpecError(f"{path} is not valid JSON: {e}")
    return Spec(raw)


def parts(item):
    """Split an item into simple boxes so 3D views read as furniture, not crates.

    Returns (u0, u1, v0, v1, z0, z1, colour) with u along the width, v from back to
    front. The outline always equals the product's outer size, so it is safe to swap
    these for a detailed model later.
    """
    w, d, h = item.size
    c = item.category
    if c in ("desk", "table"):
        t, leg = min(30, h * .1), min(50, w * .08, d * .12)
        legs = [(u, u + leg, v, v + leg, 0, h - t, "metal") for u in (0, w - leg) for v in (0, d - leg)]
        return [(0, w, 0, d, h - t, h, "wood")] + legs
    if c == "bed":
        base = min(260, h * .35)
        top = min(base + 210, h)
        out = [(0, w, 40, d, 0, base, "wood"), (12, w - 12, 45, d - 12, base, top, "linen"),
               (6, w - 6, d * .42, d - 4, top - 60, top + min(25, h - top), "fabric")]
        if h > top + 80:
            out += [(0, w, 0, 40, 0, h, "wood"), (w * .16, w * .84, 70, 400, top, min(top + 110, h), "white")]
        return out
    if c == "wardrobe":
        n = max(1, int(round(w / 450.0)))
        out = [(0, w, 0, d - 22, 0, h, "white")]
        for i in range(n):
            a, b = w * i / n + 3, w * (i + 1) / n - 3
            grip = b - 46 if i % 2 == 0 and i < n - 1 else a + 30
            out += [(a, b, d - 20, d - 5, 60, h - 6, "panel"), (grip, grip + 16, d - 5, d, h * .42, h * .55, "wood")]
        return out
    if c == "shelf":
        t, n = 20, max(2, int(round(h / 380.0)))
        out = [(0, t, 0, d, 0, h, "wood"), (w - t, w, 0, d, 0, h, "wood"), (t, w - t, 0, 8, 0, h, "panel")]
        return out + [(t, w - t, 8, d, (h - t) * i / n, (h - t) * i / n + t, "wood") for i in range(n + 1)]
    if c == "chair":
        seat = min(470, h * .55)
        m = min(w, d) * .5
        return [(0, w, d / 2 - 25, d / 2 + 25, 0, 50, "metal"), (w / 2 - 25, w / 2 + 25, 0, d, 0, 50, "metal"),
                (m - 28, m + 28, d / 2 - 28, d / 2 + 28, 50, seat - 70, "metal"),
                (w * .1, w * .9, d * .14, d * .92, seat - 70, seat, "fabric"), (w * .14, w * .86, d * .04, d * .13, seat + 40, h, "fabric")]
    if c == "sofa":
        arm, seat = min(160, w * .1), min(430, h * .55)
        return [(0, w, 0, d, 60, seat - 130, "fabric"), (arm, w - arm, d * .28, d, seat - 130, seat, "linen"),
                (0, w, 0, d * .28, seat - 130, h, "fabric"), (0, arm, d * .28, d, seat - 130, min(h, seat + 170), "fabric"),
                (w - arm, w, d * .28, d, seat - 130, min(h, seat + 170), "fabric")]
    if c == "monitor":
        return [(w * .35, w * .65, 0, d, 0, 12, "metal"), (w * .47, w * .53, d * .35, d * .55, 12, h * .5, "metal"),
                (0, w, d * .5, d * .5 + 30, h * .2, h, "dark")]
    if c == "pc":
        return [(0, w, 0, d - 6, 0, h, "dark"), (w * .1, w * .9, d - 6, d, h * .1, h * .9, "glass")]
    return [(0, w, 0, d, 0, h, "panel")]


def placed_parts(box):
    """parts() in room coordinates: (x0, x1, y0, y1, z0, z1, colour)."""
    f = box.item.facing
    out = []
    for u0, u1, v0, v1, z0, z1, col in parts(box.item):
        if f == "far":
            r = (box.x0 + u0, box.x0 + u1, box.y0 + v0, box.y0 + v1)
        elif f == "near":
            r = (box.x0 + u0, box.x0 + u1, box.y1 - v1, box.y1 - v0)
        elif f == "right":
            r = (box.x0 + v0, box.x0 + v1, box.y0 + u0, box.y0 + u1)
        else:
            r = (box.x1 - v1, box.x1 - v0, box.y0 + u0, box.y0 + u1)
        out.append(r + (box.z0 + z0, box.z0 + z1, col))
    return out
