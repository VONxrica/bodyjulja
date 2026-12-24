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
SIDE = {"left": 0, "right": 1, "near": 2, "far": 3}  # which entry of (x0, x1, y0, y1) faces that wall
DOOR_TOP = 50.0  # mm a door may be higher than entered
ROOM_ESTIMATE_TOL = {"width": 200, "depth": 200, "height": 100}


FORMAT = 1  # room.json format. Files without "version" are read as version 1.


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


def _only(d, allowed, where):
    """A misspelled field would be ignored, and the check that needs it skipped. So unknown fields are errors."""
    if not isinstance(d, dict):
        raise SpecError(f"{where}: expected an object with fields, got {d!r}")
    extra = [k for k in d if k not in allowed and k not in ("note", "notes") and not str(k).startswith("_")]
    if extra:
        raise SpecError(f"{where}: unknown field {', '.join(repr(k) for k in extra)}. Known fields: {', '.join(allowed)}. "
                        "For your own remarks use \"note\" or a name that starts with _")
    return d


def _num(d, key, where, default=None, least=None, above=None):
    """A finite number, optionally with a lower limit. Text such as "730" is refused, not converted."""
    if key not in d and default is None:
        raise SpecError(f"{where}: missing \"{key}\"")
    v = d.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise SpecError(f"{where}: {key} must be a number in mm, got {v!r}")
    if least is not None and v < least:
        raise SpecError(f"{where}: {key} must be {least:g} or more, got {v!r}")
    if above is not None and v <= above:
        raise SpecError(f"{where}: {key} must be more than {above:g}, got {v!r}")
    return float(v)


def _each(raw, key, where="room.json"):
    v = raw.get(key, [])
    if not isinstance(v, list) or not all(isinstance(d, dict) for d in v):
        raise SpecError(f"{where}: {key} must be a list of objects")
    return v


def _dim(raw, where, default_source="estimated", est_tol=None, above=0):
    d = _only(raw, ("mm", "source", "tol"), where) if isinstance(raw, dict) else {"mm": raw}
    mm, source = d.get("mm"), d.get("source", default_source)
    if isinstance(mm, bool) or not isinstance(mm, (int, float)) or not math.isfinite(mm):
        raise SpecError(f"{where}: expected a number in mm or {{\"mm\": ..., \"source\": ...}}, got {raw!r}")
    if mm <= above if above is not None else mm < 0:
        raise SpecError(f"{where}: must be {'more than ' + format(above, 'g') if above is not None else '0 or more'}, got {mm!r}")
    if source not in SOURCES:
        raise SpecError(f"{where}: source must be one of {', '.join(SOURCES)}, got {source!r}")
    tol = d.get("tol")
    if tol is None:
        tol = est_tol if source == "estimated" and est_tol is not None else DEFAULT_TOL[source]
    return Dim(mm, source, _tol(tol, where))


def _pos(raw, where, source):
    """A position along a wall. A plain number is taken as exact; {"mm", "source", "tol"} says how far off it may be."""
    if isinstance(raw, dict):
        return _dim(raw, where, source, 50, above=None)
    return Dim(_num({"position": raw}, "position", where, least=0), source, 0.0)


def _span(raw, where, source):
    """The width or height of a window. Like a position: a plain number is taken as exact."""
    if isinstance(raw, dict):
        return _dim(raw, where, source, 50)
    return Dim(_num({"length": raw}, "length", where, above=0), source, 0.0)


def _need(d, key, where):
    if key not in d:
        raise SpecError(f"{where}: missing \"{key}\"")
    return d[key]


def _wall(d, where):
    w = _need(d, "wall", where)
    if w not in WALLS:
        raise SpecError(f"{where}: wall must be one of {', '.join(WALLS)}, got {w!r}")
    return w


def _source(d, where):
    s = d.get("source", "estimated")
    if s not in SOURCES:
        raise SpecError(f"{where}: source must be one of {', '.join(SOURCES)}, got {s!r}")
    return s


CATEGORIES = ("desk", "table", "bed", "wardrobe", "shelf", "chair", "sofa", "monitor", "pc", "other")
FIXTURES = ("switch", "thermostat", "intercom", "panel", "power", "comms")
ITEM_FIELDS = ("id", "name", "category", "brand", "model", "size", "source", "spec_url", "tol", "place", "facing", "access", "z", "on", "owned", "price")


class Item:
    def __init__(self, raw, where):
        self.raw = raw
        self.id = str(_need(_only(raw, ITEM_FIELDS, where), "id", where))
        where = f"furniture \"{self.id}\""
        if not self.id or set(self.id) & set("|.[]"):
            raise SpecError(f"{where}: an id cannot be empty or contain | . [ ]; use letters, digits and -")
        self.name = raw.get("name", self.id)
        self.category = raw.get("category", "other")
        if self.category not in CATEGORIES:
            raise SpecError(f"{where}: category must be one of {', '.join(CATEGORIES)}, got {self.category!r}")
        size = _need(raw, "size", where)
        self.built_in = isinstance(size, list) and len(size) == 3 and size[2] == "ceiling"  # part of the room: a column, a missing corner, a fitted cupboard
        if self.built_in:
            size = [*size[:2], 1.0]  # Spec fills in the height
        if not (isinstance(size, list) and len(size) == 3 and all(not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and v > 0 for v in size)):
            raise SpecError(f"{where}: size must be [width, depth, height] in mm, as printed on the product page; height may be \"ceiling\" for something built in")
        self.size = [float(v) for v in size]
        self.facing = raw.get("facing", "near")
        if self.facing not in WALLS:
            raise SpecError(f"{where}: facing must be one of {', '.join(WALLS)} (the wall its front looks at)")
        self.place = _need(raw, "place", where)
        if not isinstance(self.place, dict) or len(self.place) != 2 or len({"left", "right"} & set(self.place)) != 1 or len({"near", "far"} & set(self.place)) != 1:
            raise SpecError(f"{where}: place needs one of left/right and one of near/far, e.g. {{\"right\": 30, \"far\": 50}}")
        self.place = {k: _num(self.place, k, f"{where} place") for k in self.place}
        self.z = _num(raw, "z", where, 0, least=0)
        self.on = raw.get("on")
        if self.on is not None and not isinstance(self.on, str):
            raise SpecError(f"{where}: on must be the id of the item it stands on")
        self.access = raw.get("access", [])
        if not isinstance(self.access, list):
            raise SpecError(f"{where}: access must be a list, e.g. [{{\"side\": \"near\", \"mm\": 600}}]")
        for a in self.access:
            if _only(a, ("side", "mm", "why"), f"{where} access").get("side") not in WALLS:
                raise SpecError(f"{where}: each access entry needs side ({'/'.join(WALLS)}) and mm")
            _num(a, "mm", f"{where} access", least=0)
        self.owned = raw.get("owned", False)
        if not isinstance(self.owned, bool):
            raise SpecError(f"{where}: owned must be true or false")
        if "price" in raw:
            _num(raw, "price", where, least=0)
        self.url = raw.get("spec_url")
        if self.url and not str(self.url).lower().startswith(("https://", "http://")):
            raise SpecError(f"{where}: spec_url must start with https:// or http://")  # it becomes a clickable link
        claimed = _source(raw, where)
        # A manufacturer badge without a link is a claim nobody can check.
        self.unproven = claimed == "manufacturer" and not self.url
        self.source = "estimated" if self.unproven else claimed
        tol = raw.get("tol")
        self.tol = _tol(tol if tol is not None else {"measured": 10, "manufacturer": 5, "estimated": 50}[self.source], where)

    @property
    def on_floor(self):
        """Low enough to touch the skirting, and not pushed around like a chair."""
        return self.z < 100 and not self.movable and not self.built_in

    @property
    def movable(self):
        return self.category == "chair"


class Spec:
    def __init__(self, raw):
        self.raw = _only(raw, ("version", "name", "lang", "currency", "room", "doors", "windows", "fixtures", "furniture", "rules"), "room.json")
        if raw.get("version", FORMAT) != FORMAT:
            raise SpecError(f"room.json: this is format version {raw['version']!r}, but these scripts read version {FORMAT}. Update the skill.")
        self.name = raw.get("name", "Bodyjulja")
        self.lang = raw.get("lang", "en")
        if self.lang not in ("en", "ko"):
            raise SpecError(f"room.json: lang must be en or ko, got {self.lang!r}")
        self.currency = raw.get("currency", "KRW")
        self.path_mm = _num(_only(raw.get("rules", {}), ("path",), "rules"), "path", "rules", 500, least=300)
        room = _only(_need(raw, "room", "room.json"), ("width", "depth", "height", "skirting", "source"), "room")
        src = _source(room, "room")
        self.room = {k: _dim(_need(room, k, "room"), f"room.{k}", src, ROOM_ESTIMATE_TOL[k]) for k in ("width", "depth", "height")}
        for k, d in self.room.items():
            if d.tol >= d.mm:
                raise SpecError(f"room.{k}: tol ({d.tol:g}) must be smaller than the length itself ({d.mm:g})")
        self.skirting = _num(room, "skirting", "room", 12, least=0)
        length = lambda wall: self.room["width" if wall in ("near", "far") else "depth"].mm
        self.doors, self.windows, self.fixtures = [], [], []
        for i, d in enumerate(_each(raw, "doors")):
            w = f"doors[{i}]"
            _only(d, ("wall", "hinge", "latch", "height", "opens", "source", "tol"), w)
            opens = d.get("opens", "in")
            if opens not in ("in", "out", "slide"):
                raise SpecError(f"{w}: opens must be in, out or slide")
            s, wall = _source(d, w), _wall(d, w)
            pos = _pos(_need(d, "hinge", w), f"{w}.hinge", s)
            hinge, latch = pos.mm, _num(d, "latch", w, least=0)
            if hinge == latch or max(hinge, latch) > length(wall):
                raise SpecError(f"{w}: hinge and latch are the two edges of the door along the {wall} wall, between 0 and {length(wall):g}; got {hinge:g} and {latch:g}")
            self.doors.append({"wall": wall, "hinge": hinge, "pos": pos, "opens": opens, "dir": 1 if latch > hinge else -1,
                               "leaf": _dim({"mm": abs(latch - hinge), "source": s, **({"tol": d["tol"]} if "tol" in d else {})}, w, s, 50),
                               "height": _num(d, "height", w, 2050, above=0), "source": s})
            self.doors[-1]["top_tol"] = 0.0 if s == "measured" and "height" in d else DOOR_TOP  # rarely measured, so only a tape makes it exact
        for i, d in enumerate(_each(raw, "windows")):
            w = f"windows[{i}]"
            _only(d, ("wall", "from", "width", "sill", "height", "source"), w)
            s, wall = _source(d, w), _wall(d, w)
            pos = _pos(_need(d, "from", w), f"{w}.from", s)
            wide, tall = (_span(_need(d, k, w), f"{w}.{k}", s) for k in ("width", "height"))
            start, width = pos.mm, wide.mm
            if start + width > length(wall):
                raise SpecError(f"{w}: from + width ({start + width:g}) is longer than the {wall} wall ({length(wall):g})")
            self.windows.append({"wall": wall, "from": start, "pos": pos, "width": width, "wide": wide, "tall": tall, "sill": _dim(_need(d, "sill", w), f"{w}.sill", s, above=None),
                                 "height": tall.mm, "source": s})
        for i, d in enumerate(_each(raw, "fixtures")):
            w = f"fixtures[{i}]"
            _only(d, ("wall", "at", "z", "kind", "label", "source"), w)
            wall, kind = _wall(d, w), d.get("kind", "power")
            if kind not in FIXTURES:
                raise SpecError(f"{w}: kind must be one of {', '.join(FIXTURES)}, got {kind!r}")
            pos = _pos(_need(d, "at", w), f"{w}.at", _source(d, w))
            at = pos.mm
            if at > length(wall):
                raise SpecError(f"{w}: at ({at:g}) is beyond the end of the {wall} wall ({length(wall):g})")
            self.fixtures.append({"wall": wall, "at": at, "pos": pos, "z": _num(d, "z", w, least=0), "kind": kind, "label": d.get("label", kind), "source": _source(d, w)})
        self.items = [Item(d, f"furniture[{i}]") for i, d in enumerate(_each(raw, "furniture"))]
        ids = [it.id for it in self.items]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            raise SpecError(f"furniture ids must be unique, repeated: {', '.join(sorted(dup))}")
        for it in self.items:
            self._stand(it, {i.id: i for i in self.items}, ())
        for it in self.items:
            if it.built_in:
                it.size[2] = self.room["height"].mm - it.z
                if it.size[2] <= 0:
                    raise SpecError(f"furniture \"{it.id}\": z ({it.z:g}) is above the ceiling")
            elif it.on_floor:  # it cannot get closer to a wall than the skirting lets it
                it.place = {k: max(v, self.skirting) for k, v in it.place.items()}
        self.supports = self._supports()
        self.touching = self._touching()
        self.above = {}  # id: everything it stands on, directly or through something else
        for it, under in self.supports:
            self.above[it.id] = {s.id for s in under} | {x for s in under for x in self.above.get(s.id, ())}

    def _touching(self):
        """[(item, other)]: the item starts where the other one ends, but nothing says that it stands on it."""
        W, D = self.room["width"].mm, self.room["depth"].mm
        boxes, known = [Box(it, W, D, 0.0) for it in self.items if not it.built_in], {it.id for it, _ in self.supports}
        return [(a.item, s.item) for a in boxes for s in boxes if a.item.id not in known and s is not a and s.item.tol and abs(s.z1 - a.z0) <= 1
                and min(a.x1, s.x1) - max(a.x0, s.x0) > 1 and min(a.y1, s.y1) - max(a.y0, s.y0) > 1]

    def _stand(self, it, by_id, seen):
        """Put an item that names its support on top of it."""
        if it.on is None:
            return
        where = f"furniture \"{it.id}\""
        if it.on not in by_id or by_id[it.on].built_in or it.built_in:
            raise SpecError(f"{where}: on must be the id of another item, not built in; got {it.on!r}")
        if it.on == it.id or it.on in seen:
            raise SpecError(f"{where}: these items stand on each other in a circle")
        under = by_id[it.on]
        self._stand(under, by_id, (*seen, it.id))
        top = under.z + under.size[2]
        if "z" in it.raw and abs(it.z - top) > 1:
            raise SpecError(f"{where}: z is {it.z:g}, but the top of \"{it.on}\" is at {top:g}. Leave z out.")
        it.z = top

    def _supports(self):
        """[(item, the items it stands on)], lowest first.

        Only what says so with `on`, and screens and computers, which never hang at exactly the height of a desk by
        chance. A wall cabinet that starts where the fridge ends stays where it is when the fridge is taller.
        """
        W, D = self.room["width"].mm, self.room["depth"].mm
        boxes, out = [Box(it, W, D, 0.0) for it in self.items], []
        for a in sorted(boxes, key=lambda b: b.z0):
            if a.item.on is not None:
                s = next(b for b in boxes if b.item.id == a.item.on)
                if min(a.x1, s.x1) - max(a.x0, s.x0) <= 0 or min(a.y1, s.y1) - max(a.y0, s.y0) <= 0:
                    raise SpecError(f"furniture \"{a.item.id}\": it is on \"{a.item.on}\", but its place is not above it")
                out.append((a.item, [s.item]))
                continue
            under = [] if a.item.category not in ("monitor", "pc") else [s.item for s in boxes if s is not a and not s.item.built_in and abs(s.z1 - a.z0) <= 1
                     and min(a.x1, s.x1) - max(a.x0, s.x0) > 1 and min(a.y1, s.y1) - max(a.y0, s.y0) > 1]
            if under:
                out.append((a.item, under))
        return out

    def knobs(self):
        """Every uncertain length as (name, nominal, worst case, source).

        Lengths that can hurt in both directions are listed twice. A larger room moves furniture placed
        from one wall toward openings measured from the other; a wider door sweeps more floor, a narrower
        one leaves less room to walk through; a window may start lower or reach higher. A window counts wider and
        taller only, since a smaller one is never in the way. A door, window or
        switch may sit further along its wall either way.
        """
        out = [(f"room.{k}", d.mm, d.mm - d.tol, d.source) for k, d in self.room.items()]
        out += [(f"room.{k}", self.room[k].mm, self.room[k].mm + self.room[k].tol, self.room[k].source) for k in ("width", "depth")]
        for i, d in enumerate(self.doors):
            leaf = d["leaf"]
            out += [(f"doors[{i}].leaf", leaf.mm, leaf.mm + leaf.tol, d["source"])] if d["opens"] == "in" else []
            out += [(f"doors[{i}].leaf", leaf.mm, max(leaf.mm - leaf.tol, 0.0), d["source"])]
            out += [(f"doors[{i}].height", d["height"], d["height"] + d["top_tol"], "estimated")] if d["opens"] == "in" else []
        for i, w in enumerate(self.windows):
            out += [(f"windows[{i}].sill", w["sill"].mm, w["sill"].mm + s * w["sill"].tol, w["sill"].source) for s in (-1, 1)]
            out += [(f"windows[{i}].{k}", w[d].mm, w[d].mm + w[d].tol, w[d].source) for k, d in (("width", "wide"), ("height", "tall"))]
        for group, field in (("doors", "hinge"), ("windows", "from"), ("fixtures", "at")):
            for i, d in enumerate(getattr(self, group)):
                out += [(f"{group}[{i}].{field}", d["pos"].mm, d["pos"].mm + s * d["pos"].tol, d["pos"].source) for s in (-1, 1)]
        return out + [(f"furniture.{it.id}", 0.0, it.tol, it.source) for it in self.items]

    def together(self):
        """Stand-ins that put both directions of one length into a single layout, as (name, nominal, worst, source, real name, sense).

        `slack` lets a position be anywhere within that distance at once: the window is drawn wider, the door
        sweeps a wider strip, and only the part of the doorway that is open wherever the door sits counts.
        `sill_hi` raises the top of a window while `sill` lowers its bottom. `narrow` is the least a door leaves open
        while `leaf` is the most it sweeps. `less` lets an item be smaller than entered as well as larger: that never
        makes it collide, but it uncovers what stands behind its front and lowers what stands on it.
        """
        out = [(f"windows[{i}].sill_hi", w["sill"].mm, w["sill"].mm + w["sill"].tol, w["sill"].source, f"windows[{i}].sill", "max") for i, w in enumerate(self.windows)]
        for group, field in (("doors", "hinge"), ("windows", "from"), ("fixtures", "at")):
            out += [(f"{group}[{i}].slack", 0.0, d["pos"].tol, d["pos"].source, f"{group}[{i}].{field}", "within") for i, d in enumerate(getattr(self, group))]
        out += [(f"doors[{i}].narrow", d["leaf"].mm, max(d["leaf"].mm - d["leaf"].tol, 0.0), d["source"], f"doors[{i}].leaf", "min") for i, d in enumerate(self.doors)]
        out += [(f"furniture.{it.id}.less", 0.0, it.tol, it.source, f"furniture.{it.id}", "smaller") for it in self.items]
        return [k for k in out if k[1] != k[2]]

    def layout(self, over=None):
        """Resolve the room to plain numbers. `over` maps knob names to replacement values."""
        return Layout(self, over or {})


class Box:
    """One placed item as an axis-aligned box.

    The box itself is the item at its largest. `inner` holds its faces at the smallest, `less` below the size entered.
    """

    def __init__(self, item, W, D, grow, lift=0.0, less=0.0, drop=0.0):
        self.item = item
        w, d, h = (v + grow for v in item.size)
        dx, dy = (w, d) if item.facing in ("near", "far") else (d, w)
        p, z = item.place, item.z
        gx, gy = (0, grow) if "left" in p else (grow, 0), (0, grow) if "near" in p else (grow, 0)
        if item.built_in and grow:  # nobody can put a column where the plan says: its place and underside are as uncertain as its size
            # The near edge moves by the error in the place, the far edge by that and the error in the size.
            q, z = {k: max(v - grow, 0.0) for k, v in p.items()}, max(z - grow, 0.0)
            (near_x, far_x), (near_y, far_y) = (next((p[k] - q[k], 2 * grow if p[k] else grow) for k in pair if k in p) for pair in (("left", "right"), ("near", "far")))
            dx, dy, p = dx - grow + near_x + far_x, dy - grow + near_y + far_y, q
            gx, gy = (near_x, far_x) if "left" in p else (far_x, near_x), (near_y, far_y) if "near" in p else (far_y, near_y)
        self.x0 = p["left"] if "left" in p else W - p["right"] - dx
        self.y0 = p["near"] if "near" in p else D - p["far"] - dy
        self.x1, self.y1 = self.x0 + dx, self.y0 + dy
        self.core = self.x0 + gx[0], self.x1 - gx[1], self.y0 + gy[0], self.y1 - gy[1]  # its footprint at the size entered
        a, b, c, d = self.core
        left, near = "left" in p, "near" in p
        self.inner = (a if left else min(a + less, b)), (max(b - less, a) if left else b), (c if near else min(c + less, d)), (max(d - less, c) if near else d)
        self.zlo, self.z0 = z - drop, z + lift  # its underside at the lowest and at the highest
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
        less, drop = {it.id: over.get(f"furniture.{it.id}.less", 0.0) for it in spec.items}, {}
        for it, under in spec.supports:
            drop[it.id] = max(less[s.id] + drop.get(s.id, 0.0) for s in under)
        self.boxes = [Box(it, self.W, self.D, grow[it.id], lift.get(it.id, 0.0), less[it.id], drop.get(it.id, 0.0)) for it in spec.items]
        self.doors = [dict(d, height=over.get(f"doors[{i}].height", d["height"]), leaf=get(f"doors[{i}].leaf", d["leaf"]), narrow=min(get(f"doors[{i}].leaf", d["leaf"]), over.get(f"doors[{i}].narrow", math.inf)), hinge=over.get(f"doors[{i}].hinge", d["hinge"]), slack=over.get(f"doors[{i}].slack", 0.0))
                      for i, d in enumerate(spec.doors)]
        for d in self.doors:
            a, b = d["hinge"], d["hinge"] + d["dir"] * d["leaf"]
            d["lo"], d["hi"] = min(a, b) + d["slack"], max(a, b) - d["slack"]  # the part that is open wherever the door sits
            if d["lo"] > d["hi"]:
                d["lo"] = d["hi"] = (a + b) / 2
        self.windows = []
        for i, w in enumerate(spec.windows):
            sill, slack = get(f"windows[{i}].sill", w["sill"]), over.get(f"windows[{i}].slack", 0.0)
            wide, tall = get(f"windows[{i}].width", w["wide"]), get(f"windows[{i}].height", w["tall"])
            self.windows.append(dict(w, sill=sill, top=over.get(f"windows[{i}].sill_hi", sill) + tall, height=tall, width=wide + 2 * slack,
                                     **{"from": over.get(f"windows[{i}].from", w["from"]) - slack}))
        self.fixtures = [dict(f, at=over.get(f"fixtures[{i}].at", f["at"]), half=40.0 + over.get(f"fixtures[{i}].slack", 0.0)) for i, f in enumerate(spec.fixtures)]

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
