#!/usr/bin/env python3
"""Check whether a furniture layout fits, taking measurement error into account.

Every check runs with the numbers in room.json, and again with the uncertain lengths
anywhere in their plausible range, one at a time and all together. That gives three outcomes:

  fits      passes even in the worst case
  measure   passes on paper, but an estimate could break it; says which length to
            measure and the value it has to reach
  conflict  fails with the numbers as given

    python3 validate_fit.py --room room.json --out out

Writes fit-report.md, fit-report.json and shopping-list.md. Exits 2 when room.json is
invalid. With --strict, exits 1 unless the verdict is "fits".
"""
import argparse
import heapq
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import roomspec

CELL = 25.0          # grid for the walking-path check, so path widths are good to about this much
CHAIR_TUCK = 350.0   # how far a chair may slide under a desk
BADGE = {"measured": "🟢", "manufacturer": "🔵", "estimated": "🟡", "conflict": "🔴"}
PROBE = 75.0         # step between room sizes at which the walking path is checked
KINDS = {"inside", "ceiling", "hit", "swing", "access", "reach", "window", "fixture"}
BLOCKING = ("switch", "thermostat", "intercom", "panel")

T = {
    "en": {
        "inside": "{a} stays inside the walls", "ceiling": "{a} clears the ceiling", "hit": "{a} and {b} do not overlap",
        "swing": "Door{i} opens fully past {a}", "access": "{a}: {mm} mm free in front ({why})",
        "reach": "{a} can be reached from the door on a {mm:,} mm path", "window": "{a} stays below the window{i}", "fixture": "{b} stays usable behind {a}",
        "access_why": "access", "spare": "{m:,} mm to spare", "short": "{m:,} mm short", "narrow": "narrowest point about {w:,} mm", "sealed": "no way through",
        "sum_inside": "All {n} items stay inside the walls", "sum_ceiling": "All {n} items clear the ceiling", "sum_hit": "No overlaps between {n} item pairs", "sum_swing": "Doors open fully past everything else",
        "sum_reach": "Everything else can be reached on a path of {m:,} mm or more", "sum_window": "Nothing else blocks a window",
        "v_empty": "EMPTY ROOM", "s_empty": "Check the door side, the window wall and the proportions before adding furniture.", "v_fits": "FITS", "v_measure": "MEASURE FIRST", "v_conflict": "CONFLICT",
        "s_fits": "Everything fits even if the estimates are off by their stated error.",
        "s_measure": "It fits on paper, but some estimates are too rough to order on. Measure the lengths below first.",
        "s_conflict": "It does not fit with the current numbers. Change the layout or the product.",
        "h_room": "Room", "h_first": "Measure these first", "h_conf": "Conflicts", "h_tight": "Fits only if the estimate holds", "h_ok": "Passed", "h_note": "Notes",
        "t_first": "| Length | Now | Must be | Otherwise |\n|---|---:|---:|---|", "t_first_max": "| Length | Now | Must be | Otherwise |\n|---|---:|---:|---|", "atleast": "at least {v:,} mm", "atmost": "at most {v:,} mm",
        "h_size": "When choosing the product", "grow": "{a} can be up to {v:,} mm larger than the size used here",
        "open": "Open floor {p}%", "spot": "largest spot still free for something else {w:,} × {d:,} mm", "worst": "{a}, but {b} if the estimates are off", "worst_only": "{b} if the estimates are off",
        "width": "room width", "depth": "room depth", "long_width": "room width (left wall to right wall)", "long_depth": "room depth (near wall to far wall)", "win_width": "room width (length of the window wall)", "win_depth": "room depth (window wall to the wall opposite)", "height": "ceiling height", "leaf": "door{i} leaf width", "sill": "window{i} sill height", "item": "{a}, actual size",
        "n_unproven": "{a}: tagged manufacturer but has no spec_url, so it is treated as an estimate (±{t:g} mm)",
        "n_access": "{a}: no access zone given, so opening and standing room were not checked",
        "n_power": "{b} ends up behind {a}; check that a plug still fits",
        "n_nodoor": "No door in room.json, so door swing and walking paths were not checked",
        "legend": "🟢 measured · 🔵 manufacturer spec with link · 🟡 estimated · 🔴 conflict",
        "buy_title": "Shopping list", "buy_head": "| | Item | Product | Size W × D × H (mm) | Size from | Price |\n|---|---|---|---|---|---:|",
        "b_fits": "✅ ok to order", "b_measure": "📏 measure first", "b_conflict": "🔴 do not order", "b_size": "🔎 confirm exact product", "b_owned": "already owned", "total": "Total for items to buy", "unpriced": "{n} without a price",
        "buy_note": "Prices are what the agent saw while researching. Check the product page before paying.",
    },
    "ko": {
        "inside": "{a}: 벽 안에 들어감", "ceiling": "{a}: 천장에 닿지 않음", "hit": "{a} ↔ {b}: 겹치지 않음",
        "swing": "문{i} ↔ {a}: 문이 끝까지 열림", "access": "{a}: 앞 공간 {mm}mm ({why})",
        "reach": "{a}: 문에서 폭 {mm:,}mm 통로로 걸어갈 수 있음", "window": "{a}: 창문{i} 안 가림", "fixture": "{b} ↔ {a}: 가려지지 않음",
        "access_why": "사용 공간", "spare": "{m:,}mm 여유", "short": "{m:,}mm 부족", "narrow": "가장 좁은 곳 약 {w:,}mm", "sealed": "들어갈 길이 막힘",
        "sum_inside": "가구 {n}개 모두 벽 안에 들어감", "sum_ceiling": "가구 {n}개 모두 천장에 닿지 않음", "sum_hit": "가구 {n}쌍 겹침 없음", "sum_swing": "나머지 가구는 문 열림에 걸리지 않음",
        "sum_reach": "나머지 가구까지 폭 {m:,}mm 이상 통로 확보", "sum_window": "나머지 가구는 창을 가리지 않음",
        "v_empty": "빈 방", "s_empty": "가구를 넣기 전에 문 위치, 창문 벽, 비율이 맞는지 확인해 주세요.", "v_fits": "들어감", "v_measure": "먼저 재보기", "v_conflict": "안 맞음",
        "s_fits": "추정 오차를 최대로 잡아도 모두 들어가요.",
        "s_measure": "계산상으론 들어가지만, 주문하기엔 추정 오차가 커요. 아래 치수부터 재보세요.",
        "s_conflict": "지금 치수로는 들어가지 않아요. 배치나 제품을 바꿔야 해요.",
        "h_room": "방", "h_first": "먼저 잴 곳", "h_conf": "안 맞는 곳", "h_tight": "추정이 맞아야 들어가는 곳", "h_ok": "통과", "h_note": "참고",
        "t_first": "| 잴 곳 | 현재 값 | 필요한 값 | 모자라면 |\n|---|---:|---:|---|", "t_first_max": "| 잴 곳 | 현재 값 | 필요한 값 | 벗어나면 |\n|---|---:|---:|---|", "atleast": "{v:,}mm 이상", "atmost": "{v:,}mm 이하",
        "h_size": "제품을 고를 때", "grow": "{a}: 지금 넣은 크기보다 {v:,}mm까지 커도 됨",
        "open": "빈 바닥 {p}%", "spot": "다른 걸 더 놓을 수 있는 가장 큰 자리 {w:,} × {d:,}mm", "worst": "{a}, 오차가 최대면 {b}", "worst_only": "오차가 최대면 {b}",
        "width": "방 가로", "depth": "방 세로", "long_width": "방 가로 (왼쪽 벽~오른쪽 벽)", "long_depth": "방 세로 (앞벽~맞은편 벽)", "win_width": "방 가로 (창문 벽 길이)", "win_depth": "방 세로 (창문 벽~맞은편 벽)", "height": "천장 높이", "leaf": "방문{i} 폭", "sill": "창문{i} 창턱 높이", "item": "{a} 실제 크기",
        "n_unproven": "{a}: 제조사 규격으로 적혀 있지만 spec_url이 없어 추정치(±{t:g}mm)로 계산",
        "n_access": "{a}: 사용 공간이 지정되지 않아 여닫기·앉는 공간은 검사하지 않음",
        "n_power": "{b}: {a} 뒤에 놓임. 플러그가 들어갈 틈 확인",
        "n_nodoor": "room.json에 문이 없어 문 열림과 통로는 검사하지 않음",
        "legend": "🟢 실측 · 🔵 링크로 확인한 제조사 규격 · 🟡 추정 · 🔴 안 맞음",
        "buy_title": "구매 목록", "buy_head": "| | 품목 | 제품 | 크기 가로 × 깊이 × 높이 (mm) | 치수 출처 | 가격 |\n|---|---|---|---|---|---:|",
        "b_fits": "✅ 주문 가능", "b_measure": "📏 먼저 재보기", "b_conflict": "🔴 주문 금지", "b_size": "🔎 제품 확정 필요", "b_owned": "보유 중", "total": "살 품목 합계", "unpriced": "가격 미확인 {n}개",
        "buy_note": "가격은 조사한 시점 기준이에요. 결제 전에 제품 페이지에서 다시 확인하세요.",
    },
}


class Check:
    def __init__(self, kind, key, ok, margin, items=(), **words):
        self.kind, self.id, self.ok, self.margin, self.items, self.words = kind, f"{kind}:{key}", ok, margin, list(items), words


def nth(i, group):
    return f" {i + 1}" if len(group) > 1 else ""


def spread(lo0, hi0, lo1, hi1):
    """Gap between two intervals; negative when they overlap."""
    return max(lo0, lo1) - min(hi0, hi1)


def checks(L, kinds=None):
    """Run every check on one resolved layout. `kinds` limits the work when re-testing."""
    want = lambda k: kinds is None or k in kinds
    S, out = L.spec, []
    for b in L.boxes:
        it = b.item
        if want("inside"):
            edge = S.skirting if b.z0 < 100 and not it.movable else 0
            m = min(L.gap_to_wall(b, w) for w in roomspec.WALLS) - edge
            out.append(Check("inside", it.id, m >= 0, m, [it.id], a=it.name))
        if want("ceiling"):
            out.append(Check("ceiling", it.id, b.z1 <= L.H, L.H - b.z1, [it.id], a=it.name))
    if want("hit"):
        for i, a in enumerate(L.boxes):
            for b in L.boxes[i + 1:]:
                gx, gy = spread(a.x0, a.x1, b.x0, b.x1), spread(a.y0, a.y1, b.y0, b.y1)
                gz = spread(a.z0, a.z1, b.z0, b.z1)  # 0 when one stands on the other
                gap = max(gx, gy, gz)
                tucked = {a.item.category, b.item.category} in ({"chair", "desk"}, {"chair", "table"}) and gap >= -CHAIR_TUCK
                out.append(Check("hit", f"{a.item.id}|{b.item.id}", gap >= -1e-6 or tucked, max(gap, 0) if tucked else gap,
                                 [a.item.id, b.item.id], a=a.item.name, b=b.item.name))
    if want("swing"):
        for i, d in enumerate(L.doors):
            if d["opens"] != "in":
                continue
            for b in L.boxes:
                if b.z0 >= d["height"]:
                    continue
                u0, u1, v0, v1 = on_wall(L, b, d["wall"])
                # Work in the quarter the leaf sweeps: along the wall from the hinge, and into the room.
                a0, a1 = (u0 - d["hinge"], u1 - d["hinge"]) if d["dir"] > 0 else (d["hinge"] - u1, d["hinge"] - u0)
                m = math.hypot(max(a0, 0), max(v0, 0)) - d["leaf"] if a1 > 0 and v1 > 0 else math.inf
                out.append(Check("swing", f"{i}|{b.item.id}", m >= 0, m, [b.item.id], i=nth(i, L.doors), a=b.item.name))
    if want("access"):
        for b in L.boxes:
            for i, a in enumerate(b.item.access):
                free = L.gap_to_wall(b, a["side"])
                for o in L.boxes:
                    if o is b or o.item.movable or o.z0 > 1900 or o.z1 <= b.z0 + 1e-6:
                        continue
                    x0, x1, y0, y1 = L.zone(b, a["side"], 1e5)
                    if spread(x0, x1, o.x0, o.x1) < -1 and spread(y0, y1, o.y0, o.y1) < -1:
                        free = min(free, max(0, {"near": b.y0 - o.y1, "far": o.y0 - b.y1, "left": b.x0 - o.x1, "right": o.x0 - b.x1}[a["side"]]))
                out.append(Check("access", f"{b.item.id}|{i}", free >= a["mm"], free - a["mm"], [b.item.id],
                                 a=b.item.name, mm=f"{a['mm']:,}", why=a.get("why")))
    if want("reach") and L.doors and any(b.item.access for b in L.boxes):
        width = path_widths(L)
        for b in L.boxes:
            if b.item.access:
                w = max(widest(L, width, b, a) for a in b.item.access)
                out.append(Check("reach", b.item.id, w >= S.path_mm - CELL / 2, w - S.path_mm, [b.item.id], a=b.item.name, mm=round(S.path_mm)))
    if want("window"):
        for i, w in enumerate(L.windows):
            for b in L.boxes:
                u0, u1, v0, _ = on_wall(L, b, w["wall"])
                if v0 < 300 and b.z0 < w["sill"] + w["height"] and spread(u0, u1, w["from"], w["from"] + w["width"]) < -1:
                    out.append(Check("window", f"{i}|{b.item.id}", b.z1 <= w["sill"], w["sill"] - b.z1, [b.item.id], i=nth(i, L.windows), a=b.item.name))
    if want("fixture"):
        for i, f in enumerate(S.fixtures):
            for b in L.boxes:
                u0, u1, v0, _ = on_wall(L, b, f["wall"])
                covered = v0 < 150 and u0 < f["at"] + 40 and u1 > f["at"] - 40 and b.z0 < f["z"] + 60 and b.z1 > f["z"] - 60
                if f["kind"] in BLOCKING:
                    out.append(Check("fixture", f"{i}|{b.item.id}", not covered, None, [b.item.id], a=b.item.name, b=f["label"]))
                elif covered and kinds is None:
                    out.append(Check("power", f"{i}|{b.item.id}", True, None, [], a=b.item.name, b=f["label"]))
    return out


def on_wall(L, b, wall):
    """Box footprint as (along0, along1, inward0, inward1) relative to a wall."""
    x0, x1, y0, y1 = b.rect
    return {"near": (x0, x1, y0, y1), "far": (x0, x1, L.D - y1, L.D - y0),
            "left": (y0, y1, x0, x1), "right": (y0, y1, L.W - x1, L.W - x0)}[wall]


def path_widths(L):
    """For each grid cell, the widest body that can get there from a doorway.

    Every cell knows its distance to the nearest obstacle; a best-first search from the
    doorways then keeps the route whose tightest spot is widest.
    """
    solid = [b.rect for b in L.boxes if not b.item.movable and b.z0 < 1900 and b.z1 > 100]
    for wall in roomspec.WALLS:
        pos, n = 0.0, L.wall_length(wall)
        for d in sorted((d for d in L.doors if d["wall"] == wall), key=lambda d: d["lo"]) + [None]:
            end = d["lo"] if d else n
            if end > pos:
                solid.append({"near": (pos, end, 0, 0), "far": (pos, end, L.D, L.D), "left": (0, 0, pos, end), "right": (L.W, L.W, pos, end)}[wall])
            pos = d["hi"] if d else n
    key = (L.W, L.D, L.spec.path_mm, tuple(solid), tuple((d["wall"], d["lo"], d["hi"]) for d in L.doors))
    if key not in _paths:  # many what-if runs (ceiling height, chairs, sills) share one floor plan
        _paths[key] = _search(L, solid)
    return _paths[key]


_paths = {}


def _search(L, solid):
    nx, ny = int(L.W // CELL) + 1, int(L.D // CELL) + 1
    cache = {}

    def room_at(c):
        if c not in cache:
            x, y = c[0] * CELL, c[1] * CELL
            cache[c] = math.sqrt(min(max(x0 - x, 0, x - x1) ** 2 + max(y0 - y, 0, y - y1) ** 2 for x0, x1, y0, y1 in solid))
        return cache[c]

    best, heap = {}, []
    for d in L.doors:
        # The grid is too coarse to tell 490 from 500, but the width of a door is known exactly.
        cap = math.inf if d["leaf"] >= L.spec.path_mm else max(d["leaf"] - CELL, 0) / 2
        for k in range(int(math.ceil(d["lo"] / CELL)), int(d["hi"] // CELL) + 1):
            c = {"near": (k, 0), "far": (k, ny - 1), "left": (0, k), "right": (nx - 1, k)}[d["wall"]]
            heapq.heappush(heap, (-min(room_at(c), cap), c))
    while heap:
        w, c = heapq.heappop(heap)
        if c in best or w == 0:
            continue
        best[c] = -w
        for n in ((c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1)):
            if n not in best and 0 <= n[0] < nx and 0 <= n[1] < ny:
                heapq.heappush(heap, (max(w, -room_at(n)), n))
    return best


def widest(L, width, b, a):
    """Widest path that ends where a person stands to use this side of the item."""
    x0, x1, y0, y1 = L.zone(b, a["side"], max(a["mm"], L.spec.path_mm / 2 + 2 * CELL))
    here = [w for (i, j), w in width.items() if x0 <= i * CELL <= x1 and y0 <= j * CELL <= y1]
    return 2 * max(here) + CELL / 2 if here else 0.0


def worst_cases(spec, knobs):
    """Layouts with everything wrong at once, as (values, kinds of check to run on them).

    Width and depth go through their whole range, because an item can be clear of a switch, a
    window or a doorway at both ends and be in front of it in between.
    """
    low = {n: far for n, nom, far, _ in knobs if far < nom}
    high = {n: far for n, nom, far, _ in knobs if far > nom}
    both = {n: v for d in (low, high) for n, v in d.items() if not n.startswith(("doors", "windows", "room.width", "room.depth"))}
    pick = lambda d, s: {n: v for n, v in d.items() if n.startswith(s)}
    ends = {k: (spec.room[k].mm - spec.room[k].tol, spec.room[k].mm + spec.room[k].tol) for k in ("width", "depth")}
    width, depth = (sizes(spec, k, *ends[k]) for k in ("width", "depth"))
    for w in sorted({*width, *critical(spec, "width", *ends["width"], both)}):
        for d in sorted({*depth, *critical(spec, "depth", *ends["depth"], both)}):
            room = {"room.width": w, "room.depth": d}
            yield {**both, **pick(high, "doors"), **pick(low, "windows"), **room}, KINDS - {"reach"}
            # The walking path is slow to compute, so sizes in between are skipped when nothing can slide past anything.
            path = w in width and d in depth and (w in ends["width"] or slides(spec, "width")) and (d in ends["depth"] or slides(spec, "depth"))
            yield {**both, **pick(low, "doors"), **pick(high, "windows"), **room}, {"window", "reach"} if path else {"window"}


def terms(L, side, reach):
    """Every distance along one direction that a check compares with zero.

    Furniture is placed from a wall, so each of these is a straight-line function of the room size.
    A check can only change its answer where one of them crosses zero. `reach` is how far things can
    still move in the other direction; pairs that stay apart by more than that are left out.
    """
    ax = 0 if side == "width" else 1
    S, size, grow = L.spec, (L.W, L.D)[ax], sum(it.tol for it in L.spec.items)
    low, high = ("left", "right") if ax == 0 else ("near", "far")
    lo, hi = (lambda b: b.rect[2 * ax]), (lambda b: b.rect[2 * ax + 1])
    inward = lambda b, wall: lo(b) if wall == low else size - hi(b)
    apart = lambda a, b: spread(*a.rect[2 - 2 * ax:4 - 2 * ax], *b.rect[2 - 2 * ax:4 - 2 * ax]) > reach or spread(a.z0, a.z1, b.z0, b.z1) > grow
    out = []
    for b in L.boxes:
        out += [lo(b) - S.skirting, size - hi(b) - S.skirting, lo(b), size - hi(b)]
    for i, a in enumerate(L.boxes):
        for b in L.boxes[i + 1:]:
            if not apart(a, b):
                out += [lo(a) - hi(b), lo(b) - hi(a), lo(a) - hi(b) + CHAIR_TUCK, lo(b) - hi(a) + CHAIR_TUCK]
    for b in L.boxes:
        for a in b.item.access:
            if a["side"] in (low, high):
                out.append((lo(b) if a["side"] == low else size - hi(b)) - a["mm"])
            for o in L.boxes:
                if o is b or o.item.movable:
                    continue
                if a["side"] == low:
                    out += [lo(o) - lo(b) + 1, lo(b) - hi(o) - a["mm"]]
                elif a["side"] == high:
                    out += [hi(b) - hi(o) + 1, lo(o) - hi(b) - a["mm"]]
                else:
                    out += [lo(b) - hi(o) + 1, lo(o) - hi(b) + 1]
    for d in L.doors:
        if d["opens"] == "in":
            out += [v for b in L.boxes for v in ((lo(b) - d["hinge"], hi(b) - d["hinge"]) if d["wall"] not in (low, high) else (inward(b, d["wall"]),))]
    for w in L.windows:
        for b in L.boxes:
            out += [inward(b, w["wall"]) - 300] if w["wall"] in (low, high) else [lo(b) - w["from"] - w["width"] + 1, w["from"] + 1 - hi(b)]
    for f in S.fixtures:
        for b in L.boxes:
            out += [inward(b, f["wall"]) - 150] if f["wall"] in (low, high) else [lo(b) - f["at"] - 40, hi(b) - f["at"] + 40]
    return out


def critical(spec, side, a, b, over):
    """Room sizes between a and b to check so that no narrow band is missed.

    These are the sizes where two edges meet exactly, plus one size between each neighbouring two.
    Between two such sizes no check can change, so trying one size there is enough.
    """
    if a == b:
        return [a]
    other = spec.room["depth" if side == "width" else "width"]
    at = [terms(spec.layout({**over, f"room.{side}": v}), side, 2 * other.tol + 1) for v in (a, b)]
    meet = {a, b} | {round(a + (b - a) * p / (p - q), 6) for p, q in zip(*at) if p != q and min(p, q) <= 0 <= max(p, q)}
    meet = sorted(meet)
    return meet + [(u + v) / 2 for u, v in zip(meet, meet[1:])]


def slides(spec, side):
    """Items placed from the wall that moves when the room is larger. Everything else counts from the opposite wall."""
    return [it for it in spec.items if {"width": "right", "depth": "far"}[side] in it.place]


def sizes(spec, side, a, b):
    """Room sizes to try from a to b: small steps, plus those that put a sliding item right in the middle of a doorway."""
    if a == b:
        return [a]
    n = math.ceil(abs(b - a) / PROBE)
    out = {a + (b - a) * i / n for i in range(n)} | {b}
    wall, axis = {"width": ("right", 0), "depth": ("far", 1)}[side]
    for box in spec.layout().boxes:
        if wall in box.item.place:
            middle = spec.room[side].mm - (box.rect[2 * axis] + box.rect[2 * axis + 1]) / 2
            out |= {d["hinge"] + d["dir"] * d["leaf"].mm / 2 + middle for d in spec.doors if d["wall"] in (("near", "far") if side == "width" else ("left", "right"))}
    return sorted((v for v in out if min(a, b) <= v <= max(a, b)), reverse=b < a)


def evaluate(spec):
    knobs = [k for k in spec.knobs() if k[1] != k[2]]
    layout = lambda over, kinds=None: {c.id: c for c in checks(spec.layout(over), kinds)}
    nominal = layout({})
    joint = [(over, layout(over, kinds)) for over, kinds in worst_cases(spec, knobs)]
    # Each length is also tried alone, because two errors can hide each other: an item pushed toward
    # a window by one and past it by the other.
    single = []
    for k in knobs:
        side = k[0][5:] if k[0] in ("room.width", "room.depth") else None
        walk = [v for v in sizes(spec, side, k[1], k[2]) if slides(spec, side) or v == k[2]] if side else [k[2]]
        values = sorted({*walk, *critical(spec, side, k[1], k[2], {})} - {k[1]}, key=lambda v: abs(v - k[1])) if side else walk
        single.append((k, [(v, layout({k[0]: v}, KINDS if v in walk else KINDS - {"reach"})) for v in values]))
    runs = [found for _, found in joint] + [found for _, tries in single for _, found in tries]
    stated = {n: abs(nom - far) for n, nom, far, _ in knobs}
    now, source = {k[0]: k[1] for k in knobs}, {k[0]: k[3] for k in knobs}
    rows, limits, tried = [], {}, {}

    def limit(c, name, nom, far, src, need):
        sense = "min" if far < nom else "max"
        best = limits.get((name, sense))
        if best is None or (need > best["limit"] if sense == "min" else need < best["limit"]):
            limits[name, sense] = {"length": name, "now": nom, "source": src, "limit": need, "sense": sense, "because": c, "tol": stated[name]}
        return {"length": name, "limit": need, "sense": sense}

    # A check may exist only in a worst case, e.g. when an item reaches the window only in a smaller room.
    for key in dict.fromkeys(i for found in [nominal] + runs for i in found):
        seen = [found[key] for found in runs if key in found]
        c = nominal.get(key) or Check(seen[0].kind, key.split(":", 1)[1], True, None, seen[0].items, **seen[0].words)
        if c.kind == "power":
            continue
        status, blame, bad = "fits", [], None
        # Chairs get pushed around; a tight chair is covered by the access zone beside it.
        loose = c.kind == "hit" and any(i.movable for i in spec.items if i.id in c.items)
        if not c.ok:
            status = "conflict"
        elif not loose and any(not x.ok for x in seen):
            status = "measure"
            bad = min((x for x in seen if not x.ok), key=lambda x: math.inf if x.margin is None else x.margin)
            for (name, nom, far, src), tries in single:
                broken = next((v for v, found in tries if key in found and not found[key].ok), None)
                if broken is None:
                    continue
                good = nom  # bisect for the value where the check flips
                while abs(good - broken) > 1:
                    mid = (good + broken) / 2
                    if (name, mid, c.kind) not in tried:
                        tried[name, mid, c.kind] = layout({name: mid}, {c.kind})
                    hit = tried[name, mid, c.kind].get(key)
                    good, broken = (mid, broken) if hit is None or hit.ok else (good, mid)
                blame.append(limit(c, name, nom, far, src, math.ceil(good - 0.5) if far < nom else math.floor(good + 0.5)))
            # Combinations that break it without any of the lengths named so far being off in that direction.
            for over, found in joint:
                moved = lambda b: over.get(b["length"], 0) < now[b["length"]] if b["sense"] == "min" else over.get(b["length"], 0) > now[b["length"]]
                if key in found and not found[key].ok and not any(moved(b) for b in blame):
                    off = [(n, now[n], v, source[n]) for n, v in over.items() if n in now and v != now[n]]
                    blame += [limit(c, *k) for k in together(spec, key, c.kind, off)]
        rows.append({"check": c, "status": status, "blame": blame, "worst": bad})
    verdict = "conflict" if any(r["status"] == "conflict" for r in rows) else "measure" if any(r["status"] == "measure" for r in rows) else "fits"
    if not spec.items:
        verdict = "empty"
    per_item = {}
    rank = {"fits": 0, "measure": 1, "conflict": 2}
    for it in spec.items:
        own = [r["status"] for r in rows if it.id in r["check"].items]
        per_item[it.id] = max(own, key=rank.get) if own else "fits"
    # Most fragile first: how much of the stated error has to come true before it breaks.
    first = sorted(limits.values(), key=lambda m: abs(m["limit"] - m["now"]) / m["tol"])
    return {"verdict": verdict, "rows": rows, "measure_first": [m for m in first if not m["length"].startswith("furniture.")],
            "sizes": [m for m in first if m["length"].startswith("furniture.")], "items": per_item,
            "power": [c for c in nominal.values() if c.kind == "power"], "space": free_space(spec.layout())}


def together(spec, key, kind, knobs):
    """Limits for a check that no single error breaks, but several do together.

    Returns (name, nominal, worst, source, limit) for a small set of lengths. When all of them
    stay within their limit the check passes, with everything else as wrong as in `knobs`.
    """
    def ok(values):
        c = {x.id: x for x in checks(spec.layout(values), {kind})}.get(key)
        return c is None or c.ok

    worst = {k[0]: k[2] for k in knobs}
    # A tape measure settles a room length; a product's size is harder to pin down. So first look
    # for limits on the room alone, with every product at its largest.
    free = [k for k in knobs if not k[0].startswith("furniture.")]
    if not free or not ok({**worst, **{k[0]: k[1] for k in free}}):
        free = knobs
    part = lambda s: {n: nom + s * (far - nom) for n, nom, far, _ in free}
    good, broken = 0.0, 1.0  # share of the stated error that is still fine
    while (broken - good) * max(abs(k[1] - k[2]) for k in free) > 0.02:
        mid = (good + broken) / 2
        good, broken = (mid, broken) if ok({**worst, **part(mid)}) else (good, mid)
    while True:
        value = {}
        for n, nom, far, _ in free:  # whole millimetres, rounded to the safe side
            v = part(good)[n]
            value[n] = min(math.ceil(v - 0.05), nom) if far < nom else max(math.floor(v + 0.05), nom)
        if good == 0 or ok({**worst, **value}):
            break
        good = max(0.0, good - 0.05)
    for n, nom, far, _ in sorted(free, key=lambda k: abs(k[1] - k[2])):  # drop lengths that do not matter
        rest = {m: v for m, v in value.items() if m != n}
        if rest and ok({**worst, **rest}):
            value = rest
    return [(*k, value[k[0]]) for k in free if k[0] in value]


def free_space(L):
    """Share of open floor, and the biggest rectangle nothing needs: no furniture, door swing or access zone."""
    floor = [b.rect for b in L.boxes if b.z0 < 100 and not b.item.movable]
    cells = sum(1 for i in range(int(L.W // 50)) for j in range(int(L.D // 50))
                if not any(x0 < i * 50 + 25 < x1 and y0 < j * 50 + 25 < y1 for x0, x1, y0, y1 in floor))
    total = int(L.W // 50) * int(L.D // 50) or 1
    taken = list(floor)
    for d in L.doors:
        if d["opens"] == "in":
            lo, hi, r = d["lo"], d["hi"], d["leaf"]
            taken.append({"near": (lo, hi, 0, r), "far": (lo, hi, L.D - r, L.D), "left": (0, r, lo, hi), "right": (L.W - r, L.W, lo, hi)}[d["wall"]])
    taken += [b.rect for b in L.boxes if b.item.movable]
    taken += [L.zone(b, a["side"], a["mm"]) for b in L.boxes for a in b.item.access]
    xs = sorted({0, L.W} | {min(max(v, 0), L.W) for r in taken for v in r[:2]})
    ys = sorted({0, L.D} | {min(max(v, 0), L.D) for r in taken for v in r[2:]})
    best = (0, 0, 0, 0, 0)
    for i, x0 in enumerate(xs):
        for x1 in xs[i + 1:]:
            for j, y0 in enumerate(ys):
                for y1 in ys[j + 1:]:
                    area = (x1 - x0) * (y1 - y0)
                    if area > best[0] and all(spread(x0, x1, a, b) >= 0 or spread(y0, y1, c, d) >= 0 for a, b, c, d in taken):
                        best = (area, x0, x1, y0, y1)
    return {"open_pct": round(100.0 * cells / total), "largest_rect": [round(v) for v in best[1:]]}


# ---------- reports ----------

def words(spec):
    return T.get(spec.lang, T["en"])


def length_name(spec, t, name, full=False):
    """`full` adds which walls to measure between."""
    if name.startswith("room."):
        k = name[5:]
        if full and k != "height":
            return t[("win_" if any(w["wall"] == "far" for w in spec.windows) else "long_") + k]
        return t[k]
    if name.startswith("furniture."):
        return t["item"].format(a=next(i.name for i in spec.items if i.id == name[10:]))
    i, door = int(name[name.index("[") + 1:name.index("]")]), name.startswith("doors")
    return t["leaf" if door else "sill"].format(i=nth(i, spec.doors if door else spec.windows))


def say(t, c):
    w = dict(c.words)
    if "why" in w:
        w["why"] = w["why"] or t["access_why"]
    return t[c.kind].format(**w)


def margin_text(spec, t, c):
    if c.kind == "reach":
        w = c.margin + spec.path_mm
        return t["narrow"].format(w=int(10 * round(w / 10))) if w > CELL else t["sealed"]
    if c.margin is None or math.isinf(c.margin):
        return ""
    return t["spare" if c.margin >= 0 else "short"].format(m=round(abs(c.margin)))


def both_margins(spec, t, r):
    """As planned, and with every estimate at its worst."""
    a = margin_text(spec, t, r["check"])
    b = margin_text(spec, t, r["worst"]) if r["status"] == "measure" else ""
    return t["worst" if a else "worst_only"].format(a=a, b=b) if b else a


def size_text(spec, t, m):
    return t["grow"].format(a=next(i.name for i in spec.items if i.id == m["length"][10:]), v=int(m["limit"]))


def need_text(t, m):
    return t["atleast" if m["sense"] == "min" else "atmost"].format(v=int(m["limit"]))


def notes(spec, res):
    t = words(spec)
    out = [t["n_unproven"].format(a=i.name, t=i.tol) for i in spec.items if i.unproven]
    out += [t["n_access"].format(a=i.name) for i in spec.items if not i.access and i.category in ("desk", "bed", "wardrobe", "table", "sofa")]
    out += [t["n_power"].format(**c.words) for c in res["power"]]
    return out + ([] if spec.doors else [t["n_nodoor"]])


def passed_lines(spec, res):
    """One line per kind of check, naming its tightest case."""
    t, ok = words(spec), [r["check"] for r in res["rows"] if r["status"] == "fits"]
    out = []
    for kind in ("inside", "ceiling", "hit", "swing", "window", "reach"):
        group = [c for c in ok if c.kind == kind]
        if not group:
            continue
        if kind in ("inside", "ceiling", "hit") and any(r["status"] != "fits" for r in res["rows"] if r["check"].kind == kind):
            continue  # "all of them" would be untrue, and the failures are listed above
        line = t["sum_" + kind].format(n=len(group), m=round(spec.path_mm))
        tight = min((c for c in group if c.kind in ("ceiling", "swing", "window") and not math.isinf(c.margin)), key=lambda c: c.margin, default=None)
        out.append(line + (f" ({say(t, tight).split(':')[0]}: {margin_text(spec, t, tight)})" if tight else ""))
    return out + [f"{say(t, c)} · {margin_text(spec, t, c)}" for c in ok if c.kind == "access"]


def report_md(spec, res):
    t = words(spec)
    icon = {"fits": "🟢", "measure": "📏", "conflict": "🔴", "empty": "⬜"}[res["verdict"]]
    dim = lambda k: f"{BADGE[spec.room[k].source]} {t[k]} {spec.room[k].mm:,.0f} ± {spec.room[k].tol:,.0f} mm"
    x0, x1, y0, y1 = res["space"]["largest_rect"]
    out = [f"# {spec.name}", "", f"## {icon} {t['v_' + res['verdict']]}", "", t["s_" + res["verdict"]], "",
           f"**{t['h_room']}** · " + " · ".join(dim(k) for k in ("width", "depth", "height")), "",
           t["open"].format(p=res["space"]["open_pct"]) + (" · " + t["spot"].format(w=x1 - x0, d=y1 - y0) if spec.items and min(x1 - x0, y1 - y0) >= 200 else ""), ""]
    bad = [r for r in res["rows"] if r["status"] == "conflict"]
    if bad:
        out += [f"## 🔴 {t['h_conf']}", ""] + [f"- {say(t, r['check'])} → **{margin_text(spec, t, r['check']) or '✗'}**" for r in bad] + [""]
    if res["measure_first"]:
        out += [f"## 📏 {t['h_first']}", "", t["t_first_max" if any(m["sense"] == "max" for m in res["measure_first"]) else "t_first"]]
        for m in res["measure_first"]:
            out.append(f"| **{length_name(spec, t, m['length'], True)}** | {BADGE[m['source']]} {m['now']:,.0f} | **{need_text(t, m)}** | {say(t, m['because'])} ✗ |")
        out.append("")
    tight = [r for r in res["rows"] if r["status"] == "measure"]
    if tight:
        out += [f"## 🟡 {t['h_tight']}", ""]
        out += [f"- {say(t, r['check'])}" + (f" · {both_margins(spec, t, r)}" if both_margins(spec, t, r) else "")
                + (" ← " + ", ".join(dict.fromkeys(length_name(spec, t, b["length"]) for b in r["blame"])) if r["blame"] else "") for r in tight] + [""]
    if res["sizes"]:
        out += [f"## 🔎 {t['h_size']}", ""] + ["- " + size_text(spec, t, m) for m in res["sizes"]] + [""]
    ok = passed_lines(spec, res)
    if ok:
        out += [f"## 🟢 {t['h_ok']}", ""] + [f"- {l}" for l in ok] + [""]
    n = notes(spec, res)
    if n:
        out += [f"## {t['h_note']}", ""] + [f"- {l}" for l in n] + [""]
    return "\n".join(out + ["---", t["legend"], ""])


def buy_status(spec, res, it):
    s = res["items"][it.id]
    return "owned" if it.owned else "size" if s != "conflict" and it.source == "estimated" else s


def money(v, cur):
    return {"KRW": "₩", "USD": "$", "EUR": "€", "JPY": "¥", "GBP": "£"}.get(cur, cur + " ") + f"{v:,.0f}"


def shopping_md(spec, res):
    t = words(spec)
    out, total, unpriced = [f"# {t['buy_title']} · {spec.name}", "", t["buy_head"]], 0, 0
    for it in spec.items:
        r, price = it.raw, it.raw.get("price")
        product = " ".join(x for x in (r.get("brand"), r.get("model")) if x) or "–"
        if it.url:
            product = f"[{product}]({it.url})"
        if not it.owned:
            total, unpriced = total + (price or 0), unpriced + (0 if price else 1)
        out.append(f"| {t['b_' + buy_status(spec, res, it)]} | **{it.name}** | {product} | {' × '.join(f'{v:,.0f}' for v in it.size)} | {BADGE[it.source]} {it.source} | "
                   f"{'' if it.owned else money(price, spec.currency) if price else '–'} |")
    extra = f" ({t['unpriced'].format(n=unpriced)})" if unpriced else ""
    return "\n".join(out + ["", f"**{t['total']}: {money(total, spec.currency)}**{extra}", "", t["buy_note"], "", t["legend"], ""])


def report_json(spec, res):
    t = words(spec)
    return {"name": spec.name, "verdict": res["verdict"], "summary": t["s_" + res["verdict"]], "items": res["items"], "space": res["space"],
            "measure_first": [{"length": m["length"], "label": length_name(spec, t, m["length"], True), "now": m["now"], "limit": m["limit"], "sense": m["sense"],
                               "need": need_text(t, m), "because": say(t, m["because"])} for m in res["measure_first"]],
            "product_limits": [{"item": m["length"][10:], "max_extra_mm": m["limit"], "text": size_text(spec, t, m)} for m in res["sizes"]],
            "checks": [{"id": r["check"].id, "status": r["status"], "text": say(t, r["check"]), "margin": None if r["check"].margin is None or math.isinf(r["check"].margin) else round(r["check"].margin),
                        "detail": both_margins(spec, t, r), "items": r["check"].items, "depends_on": list(dict.fromkeys(b["length"] for b in r["blame"]))} for r in res["rows"]],
            "notes": notes(spec, res)}


def main():
    p = argparse.ArgumentParser(description="Check a furniture layout against a room, including measurement error.")
    p.add_argument("--room", required=True, help="room.json")
    p.add_argument("--out", default="out", help="output folder")
    p.add_argument("--strict", action="store_true", help="exit 1 unless the verdict is 'fits'")
    a = p.parse_args()
    try:
        spec = roomspec.load(a.room)
    except roomspec.SpecError as e:
        print(f"validate_fit: {e}", file=sys.stderr)
        sys.exit(2)
    res = evaluate(spec)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    md = report_md(spec, res)
    (out / "fit-report.md").write_text(md, encoding="utf-8")
    (out / "fit-report.json").write_text(json.dumps(report_json(spec, res), ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "shopping-list.md").write_text(shopping_md(spec, res), encoding="utf-8")
    print(md)
    print(f"→ {out}/fit-report.md, fit-report.json, shopping-list.md")
    if a.strict and res["verdict"] != "fits":
        sys.exit(1)


if __name__ == "__main__":
    main()
