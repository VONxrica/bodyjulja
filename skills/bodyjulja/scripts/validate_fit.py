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
import operator
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import roomspec
import version

CELL = 25.0          # grid for the walking-path check, so path widths are good to about this much
ROUNDING = 1e-6      # mm; things that touch exactly still touch after floating-point arithmetic
CHAIR_TUCK = 350.0   # how far a chair may slide under a desk
BADGE = {"measured": "🟢", "manufacturer": "🔵", "estimated": "🟡", "conflict": "🔴"}
CHEAP = {"inside", "ceiling", "hit", "swing", "access", "window", "fixture", "doorway"}
KINDS = CHEAP | {"reach"}
BLOCKING = ("switch", "thermostat", "intercom", "panel")

T = {
    "en": {
        "inside": "{a} stays inside the walls", "ceiling": "{a} clears the ceiling", "hit": "{a} and {b} do not overlap",
        "swing": "Door{i} opens fully past {a}", "access": "{a}: {mm} mm free in front ({why})",
        "reach": "{a} can be reached from the door on a {mm:,} mm path", "window": "{a} stays below the window{i}", "doorway": "Door{i} leaves {mm:,} mm free to walk through", "fixture": "{b} stays usable behind {a}",
        "access_why": "access", "spare": "{m:,} mm to spare", "short": "{m:,} mm short", "narrow": "narrowest point about {w:,} mm", "sealed": "no way through",
        "sum_inside": "All {n} items stay inside the walls", "sum_ceiling": "All {n} items clear the ceiling", "sum_hit": "No overlaps between {n} item pairs", "sum_swing": "Doors open fully past everything else",
        "sum_reach": "Everything else can be reached on a path of {m:,} mm or more", "sum_window": "Nothing else blocks a window",
        "v_empty": "EMPTY ROOM", "s_empty": "Check the door side, the window wall and the proportions before adding furniture.", "v_fits": "FITS", "v_measure": "MEASURE FIRST", "v_conflict": "CONFLICT",
        "s_fits": "Everything fits even if the estimates are off by their stated error.",
        "s_measure": "It fits on paper, but some estimates are too rough to order on. Measure the lengths below first.",
        "s_conflict": "It does not fit with the current numbers. Change the layout or the product.",
        "h_room": "Room", "h_first": "Measure these first", "h_conf": "Conflicts", "h_tight": "Fits only if the estimate holds", "h_ok": "Passed", "h_note": "Notes",
        "t_first": "| Length | Now | Must be | Otherwise |\n|---|---:|---:|---|", "t_first_max": "| Length | Now | Must be | Otherwise |\n|---|---:|---:|---|", "atleast": "at least {v:,} mm", "atmost": "at most {v:,} mm", "within": "within {v:,} mm of {now:,} mm",
        "h_size": "When choosing the product", "grow": "{a} can be up to {v:,} mm larger than the size used here", "less": "{a} must not be more than {v:,} mm smaller than the size used here",
        "open": "Open floor {p}%", "spot": "largest spot still free for something else {w:,} × {d:,} mm", "worst": "{a}, but {b} if the estimates are off", "worst_only": "{b} if the estimates are off",
        "width": "room width", "depth": "room depth", "long_width": "room width (left wall to right wall)", "long_depth": "room depth (near wall to far wall)", "win_width": "room width (length of the window wall)", "win_depth": "room depth (window wall to the wall opposite)", "height": "ceiling height", "leaf": "door{i} leaf width", "sill": "window{i} sill height", "item": "{a}, actual size",
        "door_height": "door{i} height", "pane_width": "window{i} width", "pane_height": "window{i} height", "hinge": "door{i} position", "from": "window{i} position", "at": "{b} position", "hinge_full": "hinge side of the door", "from_full": "where the window starts", "at_full": "its centre",
        "along": "{a} ({wall} to {what})", "wall_near": "left wall", "wall_left": "near wall",
        "n_unproven": "{a}: tagged manufacturer but has no spec_url, so it is treated as an estimate (±{t:g} mm)",
        "n_access": "{a}: no access zone given, so opening and standing room were not checked",
        "n_on": "{a} starts exactly where {b} ends. It is counted as fixed to the wall at that height. If it stands on it, write \"on\": \"{id}\"",
        "n_power": "{b} ends up behind {a}; check that a plug still fits",
        "n_nodoor": "No door in room.json, so door swing and walking paths were not checked",
        "n_exact": "Door, window and switch positions and window sizes without a tolerance were used exactly as entered. If they were read from a photo, give them a tolerance.",
        "n_tilt": "{a}: {h:,} mm tall under a ceiling that may be {c:,} mm. It cannot be tipped upright in this room (that takes {d:,} mm), so it has to be assembled standing.",
        "legend": "🟢 measured · 🔵 manufacturer spec with link · 🟡 estimated · 🔴 conflict",
        "buy_title": "Shopping list", "buy_head": "| | Item | Product | Size W × D × H (mm) | Size from | Price |\n|---|---|---|---|---|---:|",
        "b_fits": "✅ ok to order", "b_measure": "📏 measure first", "b_conflict": "🔴 do not order", "b_size": "🔎 confirm exact product", "b_owned": "already owned", "total": "Total for items to buy", "unpriced": "{n} without a price",
        "buy_note": "Prices are what the agent saw while researching. Check the product page before paying.",
    },
    "ko": {
        "inside": "{a}: 벽 안에 들어감", "ceiling": "{a}: 천장에 닿지 않음", "hit": "{a} ↔ {b}: 겹치지 않음",
        "swing": "문{i} ↔ {a}: 문이 끝까지 열림", "access": "{a}: 앞 공간 {mm}mm ({why})",
        "reach": "{a}: 문에서 폭 {mm:,}mm 통로로 걸어갈 수 있음", "window": "{a}: 창문{i} 안 가림", "doorway": "문{i}: 지나갈 폭 {mm:,}mm 확보", "fixture": "{b} ↔ {a}: 가려지지 않음",
        "access_why": "사용 공간", "spare": "{m:,}mm 여유", "short": "{m:,}mm 부족", "narrow": "가장 좁은 곳 약 {w:,}mm", "sealed": "들어갈 길이 막힘",
        "sum_inside": "가구 {n}개 모두 벽 안에 들어감", "sum_ceiling": "가구 {n}개 모두 천장에 닿지 않음", "sum_hit": "가구 {n}쌍 겹침 없음", "sum_swing": "나머지 가구는 문 열림에 걸리지 않음",
        "sum_reach": "나머지 가구까지 폭 {m:,}mm 이상 통로 확보", "sum_window": "나머지 가구는 창을 가리지 않음",
        "v_empty": "빈 방", "s_empty": "가구를 넣기 전에 문 위치, 창문 벽, 비율이 맞는지 확인해 주세요.", "v_fits": "들어감", "v_measure": "먼저 재보기", "v_conflict": "안 맞음",
        "s_fits": "추정 오차를 최대로 잡아도 모두 들어가요.",
        "s_measure": "계산상으론 들어가지만, 주문하기엔 추정 오차가 커요. 아래 치수부터 재보세요.",
        "s_conflict": "지금 치수로는 들어가지 않아요. 배치나 제품을 바꿔야 해요.",
        "h_room": "방", "h_first": "먼저 잴 곳", "h_conf": "안 맞는 곳", "h_tight": "추정이 맞아야 들어가는 곳", "h_ok": "통과", "h_note": "참고",
        "t_first": "| 잴 곳 | 현재 값 | 필요한 값 | 모자라면 |\n|---|---:|---:|---|", "t_first_max": "| 잴 곳 | 현재 값 | 필요한 값 | 벗어나면 |\n|---|---:|---:|---|", "atleast": "{v:,}mm 이상", "atmost": "{v:,}mm 이하", "within": "{now:,}mm에서 {v:,}mm 이내",
        "h_size": "제품을 고를 때", "grow": "{a}: 지금 넣은 크기보다 {v:,}mm까지 커도 됨", "less": "{a}: 지금 넣은 크기보다 {v:,}mm 넘게 작으면 안 됨",
        "open": "빈 바닥 {p}%", "spot": "다른 걸 더 놓을 수 있는 가장 큰 자리 {w:,} × {d:,}mm", "worst": "{a}, 오차가 최대면 {b}", "worst_only": "오차가 최대면 {b}",
        "width": "방 가로", "depth": "방 세로", "long_width": "방 가로 (왼쪽 벽~오른쪽 벽)", "long_depth": "방 세로 (앞벽~맞은편 벽)", "win_width": "방 가로 (창문 벽 길이)", "win_depth": "방 세로 (창문 벽~맞은편 벽)", "height": "천장 높이", "leaf": "방문{i} 폭", "sill": "창문{i} 창턱 높이", "item": "{a} 실제 크기",
        "door_height": "방문{i} 높이", "pane_width": "창문{i} 폭", "pane_height": "창문{i} 높이", "hinge": "방문{i} 위치", "from": "창문{i} 위치", "at": "{b} 위치", "hinge_full": "문 경첩 쪽 끝", "from_full": "창이 시작하는 곳", "at_full": "가운데",
        "along": "{a} ({wall}~{what})", "wall_near": "왼쪽 벽", "wall_left": "앞벽",
        "n_unproven": "{a}: 제조사 규격으로 적혀 있지만 spec_url이 없어 추정치(±{t:g}mm)로 계산",
        "n_access": "{a}: 사용 공간이 지정되지 않아 여닫기·앉는 공간은 검사하지 않음",
        "n_on": "{a}: 아랫면이 {b} 윗면과 딱 맞음. 지금은 그 높이로 벽에 고정된 것으로 계산함. 위에 올려둔 거라면 \"on\": \"{id}\"를 적어야 함",
        "n_power": "{b}: {a} 뒤에 놓임. 플러그가 들어갈 틈 확인",
        "n_nodoor": "room.json에 문이 없어 문 열림과 통로는 검사하지 않음",
        "n_exact": "오차를 적지 않은 문·창문·스위치 위치와 창문 크기는 적힌 그대로 계산함. 사진에서 읽은 값이면 오차를 함께 적어야 함",
        "n_tilt": "{a}: 높이 {h:,}mm, 천장은 {c:,}mm일 수 있음. 눕혀서 조립한 뒤 세울 수 없으니({d:,}mm 필요) 세운 채로 조립해야 함",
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


def checks(L, kinds=None, quick=False):
    """Run every check on one resolved layout. `kinds` limits the work when re-testing.

    `quick` answers the walking-path check with yes or no only, which is much faster than measuring the path.
    """
    want = lambda k: kinds is None or k in kinds
    S, out = L.spec, []
    # Something standing on a desk rises when the desk is taller than entered. For everything except the things
    # it stands on, it then counts from its lowest possible underside, so no height in between is skipped.
    under = lambda b, o: b.z0 if o.item.id in S.above.get(b.item.id, ()) or b.item.id in S.above.get(o.item.id, ()) else b.zlo
    for b in L.boxes:
        it = b.item
        if want("inside"):
            edge = S.skirting if it.on_floor else 0
            m = min(L.gap_to_wall(b, w) for w in roomspec.WALLS) - edge
            out.append(Check("inside", it.id, m >= -ROUNDING, m, [it.id], a=it.name))
        if want("ceiling") and not it.built_in:
            out.append(Check("ceiling", it.id, b.z1 <= L.H + ROUNDING, L.H - b.z1, [it.id], a=it.name))
    if want("hit"):
        for i, a in enumerate(L.boxes):
            for b in L.boxes[i + 1:]:
                gx, gy = spread(a.x0, a.x1, b.x0, b.x1), spread(a.y0, a.y1, b.y0, b.y1)
                gz = spread(under(a, b), a.z1, under(b, a), b.z1)  # 0 when one stands on the other
                gap = max(gx, gy, gz)
                tucked = {a.item.category, b.item.category} in ({"chair", "desk"}, {"chair", "table"}) and gap >= -CHAIR_TUCK
                out.append(Check("hit", f"{a.item.id}|{b.item.id}", gap >= -ROUNDING or tucked, max(gap, 0) if tucked else gap,
                                 [a.item.id, b.item.id], a=a.item.name, b=b.item.name))
    if want("swing"):
        for i, d in enumerate(L.doors):
            if d["opens"] != "in":
                continue
            for b in L.boxes:
                if b.zlo >= d["height"]:
                    continue
                u0, u1, v0, v1 = on_wall(L, b, d["wall"])
                u0, u1 = u0 - d["slack"], u1 + d["slack"]  # the door may sit this much further either way
                # Work in the quarter the leaf sweeps: along the wall from the hinge, and into the room.
                a0, a1 = (u0 - d["hinge"], u1 - d["hinge"]) if d["dir"] > 0 else (d["hinge"] - u1, d["hinge"] - u0)
                m = math.hypot(max(a0, 0), max(v0, 0)) - d["leaf"] if a1 > 0 and v1 > 0 else math.inf
                out.append(Check("swing", f"{i}|{b.item.id}", m >= -ROUNDING, m, [b.item.id], i=nth(i, L.doors), a=b.item.name))
    if want("access"):
        for b in L.boxes:
            for i, a in enumerate(b.item.access):
                free = L.gap_to_wall(b, a["side"])
                side = roomspec.SIDE[a["side"]]
                for o in L.boxes:
                    if o is b or o.item.movable or o.zlo > 1900 or o.z1 <= under(b, o) + 1e-6:
                        continue
                    # In front of it is whatever reaches beyond its face at its smallest. Something that stands on it counts
                    # only if it already sticks out at the size entered.
                    face = (b.core if b.item.id in S.above.get(o.item.id, ()) else b.inner)[side]
                    beyond = face - o.rect[side] if side % 2 == 0 else o.rect[side] - face
                    if beyond > 1 and spread(*across(b.rect, side), *across(o.rect, side)) < -1:
                        free = min(free, max(0, {"near": b.y0 - o.y1, "far": o.y0 - b.y1, "left": b.x0 - o.x1, "right": o.x0 - b.x1}[a["side"]]))
                out.append(Check("access", f"{b.item.id}|{i}", free >= a["mm"] - ROUNDING, free - a["mm"], [b.item.id],
                                 a=b.item.name, mm=f"{a['mm']:,}", why=a.get("why")))
    if want("reach") and L.doors and any(b.item.access for b in L.boxes):
        if quick:
            can = reachable(L)
            out += [Check("reach", b.item.id, can[b.item.id], None, [b.item.id], a=b.item.name, mm=round(S.path_mm)) for b in L.boxes if b.item.access]
        else:
            width = path_widths(L)
            for b in L.boxes:
                if b.item.access:
                    w = max(widest(L, width, b, a) for a in b.item.access)
                    out.append(Check("reach", b.item.id, w >= S.path_mm - CELL / 2, w - S.path_mm, [b.item.id], a=b.item.name, mm=round(S.path_mm)))
    if want("doorway"):
        for i, d in enumerate(L.doors):
            if d["opens"] != "in" and L.boxes:  # a door that opens into the room is covered by its swing
                need, stuck = passable(L, d)
                out.append(Check("doorway", str(i), not stuck, None, stuck, i=nth(i, L.doors), mm=round(need)))
    if want("window"):
        for i, w in enumerate(L.windows):
            for b in L.boxes:
                u0, u1, v0, _ = on_wall(L, b, w["wall"])
                if v0 < 300 and b.zlo < w["top"] and spread(u0, u1, w["from"], w["from"] + w["width"]) < -1:
                    out.append(Check("window", f"{i}|{b.item.id}", b.z1 <= w["sill"] + ROUNDING, w["sill"] - b.z1, [b.item.id], i=nth(i, L.windows), a=b.item.name))
    if want("fixture"):
        for i, f in enumerate(L.fixtures):
            for b in L.boxes:
                u0, u1, v0, _ = on_wall(L, b, f["wall"])
                covered = v0 < 150 and u0 < f["at"] + f["half"] and u1 > f["at"] - f["half"] and b.zlo < f["z"] + 60 and b.z1 > f["z"] - 60
                if f["kind"] in BLOCKING:
                    out.append(Check("fixture", f"{i}|{b.item.id}", not covered, None, [b.item.id], a=b.item.name, b=f["label"]))
                elif covered and kinds is None:
                    out.append(Check("power", f"{i}|{b.item.id}", True, None, [], a=b.item.name, b=f["label"]))
    return out


def across(rect, side):
    """The extent of a footprint along the face at this index."""
    return rect[2:] if side < 2 else rect[:2]


def passable(L, d):
    """Can a person step through a doorway that no door leaf keeps clear? (width needed, ids of the items in the way)

    Wherever the door sits within its tolerance, one free stretch of the wall has to overlap the opening by the width
    of the path. For one stretch those positions are an interval, so it is enough to see whether the intervals join up.
    """
    path = L.spec.path_mm
    at = lambda hinge: sorted((hinge, hinge + d["dir"] * d["narrow"]))
    lo, hi = at(d["hinge"])
    need, t = min(path, hi - lo), d["slack"]
    end = max(L.wall_length(d["wall"]), hi + t)  # the wall is at least long enough for its own door
    front = [(u0, u1, b.item.id) for b in L.boxes if not b.item.movable and b.zlo < 1900 and b.z1 > 100 for u0, u1, v0, _ in [on_wall(L, b, d["wall"])] if v0 < path - ROUNDING]
    pos, stretches = 0.0, []
    for u0, u1, _ in sorted(front) + [(end, math.inf, "")]:
        if u0 - pos >= need - ROUNDING:
            stretches.append((pos + need - hi, u0 - need - lo))
        pos = max(pos, u1)
    reached, any_way = -t, False
    for a, b in stretches:  # already in order along the wall
        if a <= reached + ROUNDING and b >= reached - ROUNDING:
            reached, any_way = max(reached, b), True
    if any_way and reached >= t - ROUNDING:
        return need, []
    return need, [i for u0, u1, i in front if u1 > lo - t and u0 < hi + t]


def on_wall(L, b, wall):
    """Box footprint as (along0, along1, inward0, inward1) relative to a wall."""
    x0, x1, y0, y1 = b.rect
    return {"near": (x0, x1, y0, y1), "far": (x0, x1, L.D - y1, L.D - y0),
            "left": (y0, y1, x0, x1), "right": (y0, y1, L.W - x1, L.W - x0)}[wall]


def obstacles(L, closed=None):
    """What a walking person cannot pass: furniture, and the walls beside the doorways. `closed` walls up one door."""
    solid = [b.rect for b in L.boxes if not b.item.movable and b.zlo < 1900 and b.z1 > 100]
    for wall in roomspec.WALLS:
        pos, n = 0.0, L.wall_length(wall)
        for d in sorted((d for i, d in enumerate(L.doors) if d["wall"] == wall and i != closed), key=lambda d: d["lo"]) + [None]:
            end = d["lo"] if d else n
            if end > pos:
                solid.append({"near": (pos, end, 0, 0), "far": (pos, end, L.D, L.D), "left": (0, 0, pos, end), "right": (L.W, L.W, pos, end)}[wall])
            pos = d["hi"] if d else n
    return solid


def doorway(L, d, nx, ny):
    """Grid cells in a doorway."""
    last = (nx if d["wall"] in ("near", "far") else ny) - 1
    return [{"near": (k, 0), "far": (k, ny - 1), "left": (0, k), "right": (nx - 1, k)}[d["wall"]] for k in range(max(0, int(math.ceil(d["lo"] / CELL))), min(last, int(d["hi"] // CELL)) + 1)]


def path_widths(L):
    """For each grid cell, the widest body that can get there from a doorway.

    Every cell knows its distance to the nearest obstacle; a best-first search from the
    doorways then keeps the route whose tightest spot is widest.
    """
    solid = obstacles(L)
    key = (L.W, L.D, L.spec.path_mm, tuple(solid), tuple((d["wall"], d["lo"], d["hi"]) for d in L.doors))
    if key not in _paths:  # many what-if runs (ceiling height, chairs, sills) share one floor plan
        _paths[key] = _search(L, solid)
    return _paths[key]


_paths = {}


def _search(L, solid):
    nx, ny = int(L.W // CELL) + 1, int(L.D // CELL) + 1
    # Squared distance from each column and each row to each obstacle; a cell adds one of each.
    col = [[max(x0 - i * CELL, 0, i * CELL - x1) ** 2 for x0, x1, _, _ in solid] for i in range(nx)]
    row = [[max(y0 - j * CELL, 0, j * CELL - y1) ** 2 for _, _, y0, y1 in solid] for j in range(ny)]
    cache = {}

    def room_at(c):
        if c not in cache:
            cache[c] = math.sqrt(min(map(operator.add, col[c[0]], row[c[1]])))
        return cache[c]

    best, heap = {}, []
    for d in L.doors:
        # The grid is too coarse to tell 490 from 500, but the width of a door is known exactly.
        cap = math.inf if d["hi"] - d["lo"] >= L.spec.path_mm else max(d["hi"] - d["lo"] - CELL, 0) / 2
        for c in doorway(L, d, nx, ny):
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


def standing(L, b, a):
    """Floor where a person stands to use one side of an item.

    It is as wide as the item at its smallest (but at least two grid cells), and reaches as far out as it would in front of the largest
    size the item may have. A larger item then only takes floor away, which makes the largest size the worst case.
    """
    side = a["side"]
    depth = max(a["mm"], L.spec.path_mm / 2 + 2 * CELL) + (0 if side in b.item.place else b.item.tol)
    (x0, x1, y0, y1), (X0, X1, Y0, Y1) = b.core, b.rect
    slim = lambda lo, hi, LO, HI: (lo, hi) if hi - lo >= min(2 * CELL, HI - LO) else ((LO + HI) / 2 - min(CELL, (HI - LO) / 2), (LO + HI) / 2 + min(CELL, (HI - LO) / 2))
    if side in ("near", "far"):
        x0, x1 = slim(*b.inner[:2], x0, x1)
    else:
        y0, y1 = slim(*b.inner[2:], y0, y1)
    return {"near": (x0, x1, y0 - depth, Y0), "far": (x0, x1, Y1, y1 + depth), "left": (x0 - depth, X0, y0, y1), "right": (X1, x1 + depth, y0, y1)}[side]


def widest(L, width, b, a):
    """Widest path that ends where a person stands to use this side of the item."""
    x0, x1, y0, y1 = standing(L, b, a)
    here = [w for (i, j), w in width.items() if x0 <= i * CELL <= x1 and y0 <= j * CELL <= y1]
    return 2 * max(here) + CELL / 2 if here else 0.0


def reachable(L):
    """{item id: can a person walk there on a path of the required width}, for items with an access side.

    The same answer as path_widths() compared with the required width. Instead of measuring every route it
    blocks all cells too close to an obstacle and floods the rest from the doorways.
    """
    shut, nx, ny, wide = _mask(L, obstacles(L))
    mark = bytearray(len(shut))
    _flood(shut, mark, [c for d in L.doors for c in _seeds(L, d, nx, ny, wide)], wide, 1)
    return {i: any(1 in mark[a:z] for a, z in rows) for i, rows in _zones(L, nx, ny, wide).items()}


def reachable_wherever(spec, over, i, hinges):
    """{item id: can it be reached with door i at every one of these positions along its wall}.

    Moving a door only changes the floor right in front of it. So the rest of the room is flooded once, with
    this doorway walled up, and each position then only needs the few cells between the doorway and that rest.
    """
    name = f"doors[{i}]"
    at = lambda v: spec.layout({**over, name + ".slack": 0.0, name + ".hinge": v})
    L = at(hinges[0])
    shut, nx, ny, wide = _mask(L, obstacles(L, i))
    mark = bytearray(len(shut))  # 1: reached from another door; 2 and up: parts of the room found so far; 255: in front of this door
    _flood(shut, mark, [c for k, d in enumerate(L.doors) if k != i for c in _seeds(L, d, nx, ny, wide)], wide, 1)
    zones, parts = _zones(L, nx, ny, wide), 1
    ok = dict.fromkeys(zones, True)
    for v in hinges:
        L = at(v)
        closed = _mask(L, obstacles(L))[0]
        got, front, todo = {1, 255}, [], _seeds(L, L.doors[i], nx, ny, wide)
        while todo:
            c = todo.pop()
            if closed[c] or mark[c] == 255:
                continue
            if not shut[c]:  # back in the part of the room that does not depend on this door
                if not mark[c]:
                    parts += 1
                    if parts > 250:
                        return dict.fromkeys(zones, False)
                    _flood(shut, mark, [c], wide, parts)
                got.add(mark[c])
                continue
            mark[c] = 255
            front.append(c)
            todo += (c + 1, c - 1, c + wide, c - wide)
        for b, rows in zones.items():
            if ok[b] and not any(got.intersection(mark[a:z]) for a, z in rows):
                ok[b] = False
        for c in front:
            mark[c] = 0
    return ok


def _mask(L, solid):
    """The floor as a grid with a 1 wherever the middle of a person cannot be, and a closed border around it."""
    need = (L.spec.path_mm - CELL) / 2  # clearance on each side, with half a cell of grace as in path_widths
    nx, ny = int(L.W // CELL) + 1, int(L.D // CELL) + 1
    wide = nx + 2
    shut = bytearray(b"\x01") * (wide * (ny + 2))
    for j in range(ny):
        shut[(j + 1) * wide + 1:(j + 1) * wide + 1 + nx] = bytes(nx)
    for x0, x1, y0, y1 in solid:
        for j in range(max(0, int(math.ceil((y0 - need) / CELL))), min(ny - 1, int((y1 + need) // CELL)) + 1):
            dy = max(y0 - j * CELL, 0, j * CELL - y1)
            if dy >= need:
                continue
            h = math.sqrt(need * need - dy * dy)
            i0, i1 = max(0, int((x0 - h) // CELL) + 1), min(nx - 1, int(math.ceil((x1 + h) / CELL)) - 1)
            if i0 <= i1:
                shut[(j + 1) * wide + 1 + i0:(j + 1) * wide + 2 + i1] = b"\x01" * (i1 - i0 + 1)
    return shut, nx, ny, wide


def _seeds(L, d, nx, ny, wide):
    """Where a person steps in, unless the door itself is too narrow."""
    return [(j + 1) * wide + 1 + i for i, j in doorway(L, d, nx, ny)] if d["hi"] - d["lo"] >= L.spec.path_mm else []


def _flood(shut, mark, todo, wide, k):
    while todo:
        c = todo.pop()
        if not shut[c] and not mark[c]:
            mark[c] = k
            todo += (c + 1, c - 1, c + wide, c - wide)


def _zones(L, nx, ny, wide):
    """{item id: stretches of grid cells where a person stands to use it}."""
    out = {}
    for b in L.boxes:
        for a in b.item.access:
            x0, x1, y0, y1 = standing(L, b, a)
            i0, i1 = max(0, int(math.ceil(x0 / CELL))), min(nx - 1, int(x1 // CELL))
            rows = out.setdefault(b.item.id, [])
            if i0 <= i1:
                rows += [((j + 1) * wide + 1 + i0, (j + 1) * wide + 2 + i1) for j in range(max(0, int(math.ceil(y0 / CELL))), min(ny - 1, int(y1 // CELL)) + 1)]
    return out


def terms(L, side, reach, walk=False):
    """Every distance along one direction that a check compares with zero.

    Furniture is placed from a wall, so each of these is a straight-line function of the room size, and of
    where a door, window or switch sits along its wall. A check can only change its answer where one of them
    crosses zero. `reach` is how far things can still move in the other direction; pairs that stay apart by
    more than that are left out. `walk` lists the distances that decide the walking path instead.
    """
    ax = 0 if side == "width" else 1
    S, size, grow = L.spec, (L.W, L.D)[ax], sum(it.tol for it in L.spec.items)
    low, high = ("left", "right") if ax == 0 else ("near", "far")
    lo, hi = (lambda b: b.rect[2 * ax]), (lambda b: b.rect[2 * ax + 1])
    inward = lambda b, wall: lo(b) if wall == low else size - hi(b)
    across = lambda a, b: spread(*a.rect[2 - 2 * ax:4 - 2 * ax], *b.rect[2 - 2 * ax:4 - 2 * ax])
    out = []
    if walk:
        p = S.path_mm
        solid = [b for b in L.boxes if not b.item.movable and b.zlo < 1900 and b.z1 > 100]
        for i, a in enumerate(solid):
            out += [v - q for v in (lo(a), size - hi(a)) for q in (p, p - CELL)]
            for b in solid[i + 1:]:
                far = across(a, b)
                if far <= reach + p:
                    out += [v - q for v in (lo(a) - hi(b), lo(b) - hi(a)) for q in (0, p, p - CELL)]
                    # Two corners that face each other diagonally leave a gap of sqrt(dx² + dy²).
                    out += [v - math.sqrt(q * q - far * far) for v in (lo(a) - hi(b), lo(b) - hi(a)) for q in (p, p - CELL) if 0 < far < q]
        for d in L.doors:
            for b in solid:
                if d["wall"] in (low, high):
                    out += [inward(b, d["wall"]) - p, inward(b, d["wall"]) - (p - CELL)]
                else:
                    out += [lo(b) - d["lo"] - p, d["hi"] - hi(b) - p, lo(b) - d["hi"], hi(b) - d["lo"], lo(b) + hi(b) - d["lo"] - d["hi"]]
        return out
    for b in L.boxes:
        out += [lo(b) - S.skirting, size - hi(b) - S.skirting, lo(b), size - hi(b)]
    for i, a in enumerate(L.boxes):
        for b in L.boxes[i + 1:]:
            if across(a, b) <= reach and spread(a.zlo, a.z1, b.zlo, b.z1) <= grow:
                out += [lo(a) - hi(b), lo(b) - hi(a), lo(a) - hi(b) + CHAIR_TUCK, lo(b) - hi(a) + CHAIR_TUCK]
    in_front = [b for b in L.boxes if not b.item.movable and b.zlo < 1900 and b.z1 > 100]
    for d in L.doors:
        if d["opens"] == "in":
            continue
        if d["wall"] in (low, high):
            out += [inward(b, d["wall"]) - S.path_mm for b in in_front]
            continue
        e0, e1 = sorted((d["hinge"], d["hinge"] + d["dir"] * d["narrow"]))
        need = min(S.path_mm, e1 - e0)
        for t in (-d["slack"], d["slack"]):
            out += [v for b in in_front for v in (lo(b) - need - e0 - t, e1 + t - need - hi(b))]
        ends = [(0.0, 0.0)] + [(lo(b), hi(b)) for b in in_front] + [(size, size), (e1 + d["slack"],) * 2]
        # A free stretch may become too narrow, or stop joining the next one.
        out += [v for a in ends for b in ends if a is not b for v in (b[0] - a[1] - need, b[0] - a[1] - 2 * need + (e1 - e0))]
    for b in L.boxes:
        for a in b.item.access:
            if a["side"] in (low, high):
                out.append((lo(b) if a["side"] == low else size - hi(b)) - a["mm"])
            for o in L.boxes:
                if o is b or o.item.movable:
                    continue
                if a["side"] == low:
                    out += [lo(o) - f[2 * ax] + 1 for f in (b.inner, b.core)] + [lo(b) - hi(o) - a["mm"]]
                elif a["side"] == high:
                    out += [f[2 * ax + 1] - hi(o) + 1 for f in (b.inner, b.core)] + [lo(o) - hi(b) - a["mm"]]
                else:
                    out += [lo(b) - hi(o) + 1, lo(o) - hi(b) + 1]
    for d in L.doors:
        if d["opens"] == "in":
            out += [v for b in L.boxes for v in ((lo(b) - d["slack"] - d["hinge"], hi(b) + d["slack"] - d["hinge"]) if d["wall"] not in (low, high) else (inward(b, d["wall"]),))]
    for w in L.windows:
        for b in L.boxes:
            out += [inward(b, w["wall"]) - 300] if w["wall"] in (low, high) else [lo(b) - w["from"] - w["width"] + 1, w["from"] + 1 - hi(b)]
    for f in L.fixtures:
        for b in L.boxes:
            out += [inward(b, f["wall"]) - 150] if f["wall"] in (low, high) else [lo(b) - f["at"] - f["half"], hi(b) - f["at"] + f["half"]]
    return out


def runs_along(spec, name):
    """The direction a length moves things in: room width, or a position along the near or far wall, moves them left and right."""
    if name.startswith("room."):
        return name[5:] if name[5:] in ("width", "depth") else None
    if name.endswith((".hinge", ".from", ".at")):
        group, i = name[:name.index("[")], int(name[name.index("[") + 1:name.index("]")])
        return "width" if getattr(spec, group)[i]["wall"] in ("near", "far") else "depth"
    return None


def critical(spec, name, a, b, over, walk=False):
    """Values of one length between a and b to check so that no narrow band is missed.

    These are the values where two edges meet exactly, plus one value between each neighbouring two.
    Between two such values no check can change, so trying one value there is enough.
    """
    if a == b:
        return [a]
    side = runs_along(spec, name)
    other = spec.room["depth" if side == "width" else "width"]
    at = [terms(spec.layout({**over, name: v}), side, 2 * other.tol + 1, walk) for v in (a, b)]
    meet = sorted({a, b} | {round(a + (b - a) * p / (p - q), 6) for p, q in zip(*at) if p != q and min(p, q) <= 0 <= max(p, q)})
    return sorted(meet + [(u + v) / 2 for u, v in zip(meet, meet[1:])])


def evaluate(spec):
    """Verdict for the whole range of every uncertain length, and which lengths to measure.

    The cheap checks get an exact answer: room width and depth are tried at every value where a check can
    change; every other length only makes things worse in one direction, so its worst end is enough.
    The walking path is checked on a 25 mm grid at the room sizes where a gap reaches the path width.
    """
    knobs = [k for k in spec.knobs() if k[1] != k[2]]
    both = spec.together()
    now, source = {**{k[0]: k[1] for k in knobs}, **{k[0]: k[1] for k in both}}, {**{k[0]: k[3] for k in knobs}, **{k[0]: k[3] for k in both}}
    real = {k[0]: (k[4], k[5]) for k in both}
    place = lambda n: n.endswith((".hinge", ".from", ".at"))
    look = lambda over, kinds=None, quick=True: {c.id: c for c in checks(spec.layout(over), kinds, quick)}
    nominal = look({}, None, False)
    slides = lambda n: runs_along(spec, n) is not None
    worst = lambda keep: {n: far for n, nom, far, _ in knobs if not slides(n) and keep(n, nom, far)}
    stand_in = {k[0]: k[2] for k in both}
    # A: everything that crowds the room. B: everything that narrows the way in.
    A = {**worst(lambda n, nom, far: not n.startswith("doors") or far > nom), **worst(lambda n, nom, far: n.startswith("windows") and far < nom), **stand_in}
    B = {**worst(lambda n, nom, far: not n.startswith(("doors", "windows")) or (n.startswith("doors") and far < nom)), **{n: v for n, v in stand_in.items() if n.startswith("doors") or n.endswith(".less")}}
    ends = {k: (spec.room[k].mm - spec.room[k].tol, spec.room[k].mm + spec.room[k].tol) for k in ("width", "depth")}
    grid = lambda over: [[{**over, "room.width": w, "room.depth": d} for d in critical(spec, "room.depth", *ends["depth"], over)]
                         for w in critical(spec, "room.width", *ends["width"], over)]

    def walk_grid(over):
        """A diagonal gap depends on both sizes, so each depth gets its own list of widths."""
        widths = sorted({*ends["width"], spec.room["width"].mm})
        depths = sorted({d for w in widths for d in critical(spec, "room.depth", *ends["depth"], {**over, "room.width": w}, True)})
        return [[{**over, "room.width": w, "room.depth": d} for w in critical(spec, "room.width", *ends["width"], {**over, "room.depth": d}, True)] for d in depths]

    joint = [(over, look(over, CHEAP)) for line in grid(A) for over in line]
    walking = bool(spec.doors) and any(it.access for it in spec.items)
    measured = set()  # walking paths that already have a number for the report

    def walk(over):
        found = look(over, {"reach"})
        for n in [n for n in over if n.startswith("doors") and n.endswith(".slack")] if not all(c.ok for c in found.values()) else ():
            # Counting only the part of the doorway that is open wherever the door sits was too strict here.
            # Slide this door along its wall one grid cell at a time instead; the other doors stay narrowed.
            t, here = over[n], now[n[:-5] + "hinge"]
            fine = reachable_wherever(spec, over, int(n[6:n.index("]")]), [here - t + k * CELL for k in range(int(2 * t // CELL) + 1)] + [here + t])
            found = {i: Check("reach", c.items[0], True, None, c.items, **c.words) if not c.ok and fine[c.items[0]] else c for i, c in found.items()}
        if any(not c.ok and i not in measured for i, c in found.items()):
            found = look(over, {"reach"}, False)
            measured.update(i for i, c in found.items() if not c.ok)
        return found

    if walking:
        cells = walk_grid(B)
        corners = [cells[i][j] for i in (0, -1) for j in (0, -1)]
        joint += [(over, walk(over)) for over in corners + [over for line in cells for over in line if over not in corners]]
    # Each length is also tried alone, to find out which one to measure.
    single = []
    for name, nom, far, src in knobs:
        if slides(name):
            cheap = set(critical(spec, name, nom, far, {})) - {nom}
            paths = set(critical(spec, name, nom, far, {}, True)) - {nom} if walking and name.startswith(("room", "doors")) else set()
            values = sorted(cheap | paths, key=lambda v: abs(v - nom))
            tries = [(v, look({name: v}, (CHEAP if v in cheap else set()) | ({"reach"} if v in paths else set()))) for v in values]
        else:
            still = name.startswith(("windows", "fixtures")) or name == "room.height" or not walking
            tries = [(far, look({name: far}, CHEAP if still else KINDS))]
        single.append(((name, nom, far, src), tries))
    runs = [found for _, found in joint] + [found for _, tries in single for _, found in tries]
    stated = {**{n: abs(nom - far) for n, nom, far, _ in knobs}, **{k[0]: abs(k[1] - k[2]) for k in both}}
    rows, limits, tried = [], {}, {}

    def limit(c, name, nom, far, src, need):
        share = abs(need - nom) / stated[name]  # how much of the stated error has to come true before it breaks
        if place(name):  # a position is fine up to some distance either way
            need, nom, far = abs(need - nom), 0.0, 1.0
        name, sense = real.get(name, (name, "within" if place(name) else "min" if far < nom else "max"))
        if sense == "within":
            nom = getattr(spec, name[:name.index("[")])[int(name[name.index("[") + 1:name.index("]")])]["pos"].mm
        best = limits.get((name, sense))
        if best is None or share < best["share"]:
            limits[name, sense] = {"length": name, "now": nom, "source": src, "limit": need, "sense": sense, "because": c, "share": share}
        return {"length": name, "limit": need, "sense": sense}

    def off(over):
        """Which lengths a layout has moved, and which way."""
        return {real.get(n, (n, "within" if place(n) else "min" if v < now[n] else "max")) for n, v in over.items() if n in now and v != now[n]}

    # A check may exist only in a worst case, e.g. when an item reaches the window only in a smaller room.
    for key in dict.fromkeys(i for found in [nominal] + runs for i in found):
        seen = [found[key] for found in runs if key in found]
        c = nominal.get(key) or Check(seen[0].kind, key.split(":", 1)[1], True, None, seen[0].items, **seen[0].words)
        if c.kind == "power":
            continue
        status, blame, bad = "fits", [], None
        # Chairs get pushed around; a tight chair is covered by the access zone beside it.
        loose = c.kind == "hit" and {i.category for i in spec.items if i.id in c.items} in ({"chair", "desk"}, {"chair", "table"}, {"chair"})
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
                        tried[name, mid, c.kind] = look({name: mid}, {c.kind})
                    hit = tried[name, mid, c.kind].get(key)
                    good, broken = (mid, broken) if hit is None or hit.ok else (good, mid)
                blame.append(limit(c, name, nom, far, src, math.ceil(good - 0.5) if far < nom else math.floor(good + 0.5)))
            # Combinations that break it without any of the lengths named so far being off in that direction.
            for over, found in joint:
                if key in found and not found[key].ok and not off(over) & {(b["length"], b["sense"]) for b in blame}:
                    moved = [(n, now[n], v, source[n]) for n, v in over.items() if n in now and v != now[n]]
                    blame += [limit(c, *k) for k in together(spec, key, c.kind, moved)]
        rows.append({"check": c, "status": status, "blame": blame, "worst": bad})
    verdict = "conflict" if any(r["status"] == "conflict" for r in rows) else "measure" if any(r["status"] == "measure" for r in rows) else "fits"
    if not spec.items:
        verdict = "empty"
    per_item = {}
    rank = {"fits": 0, "measure": 1, "conflict": 2}
    for it in spec.items:
        own = [r["status"] for r in rows if it.id in r["check"].items]
        per_item[it.id] = max(own, key=rank.get) if own else "fits"
    first = sorted(limits.values(), key=lambda m: m["share"])  # most fragile first
    return {"verdict": verdict, "rows": rows, "measure_first": [m for m in first if not m["length"].startswith("furniture.")],
            "sizes": [m for m in first if m["length"].startswith("furniture.")], "items": per_item,
            "power": [c for c in nominal.values() if c.kind == "power"], "space": free_space(spec.layout())}


def together(spec, key, kind, knobs):
    """Limits for a check that no single error breaks, but several do together.

    Returns (name, nominal, worst, source, limit) for a small set of lengths. When all of them
    stay within their limit the check passes, with everything else as wrong as in `knobs`.
    """
    def ok(values):
        c = {x.id: x for x in checks(spec.layout(values), {kind}, True)}.get(key)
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
    group, i, field = name[:name.index("[")], int(name[name.index("[") + 1:name.index("]")]), name[name.index(".") + 1:]
    things = getattr(spec, group)
    label = t[{"width": "pane_width", "height": "door_height" if group == "doors" else "pane_height"}.get(field, field)].format(i=nth(i, things), b=things[i].get("label"))
    if full and field in ("hinge", "from", "at"):
        return t["along"].format(a=label, wall=t["wall_near" if things[i]["wall"] in ("near", "far") else "wall_left"], what=t[field + "_full"])
    return label


def say(t, c):
    w = dict(c.words)
    if "why" in w:
        w["why"] = w["why"] or t["access_why"]
    return t[c.kind].format(**w)


def margin_text(spec, t, c):
    if c.margin is None or math.isinf(c.margin):
        return ""
    if c.kind == "reach":
        w = c.margin + spec.path_mm
        return t["narrow"].format(w=int(10 * round(w / 10))) if w > CELL else t["sealed"]
    return t["spare" if c.margin >= 0 else "short"].format(m=round(abs(c.margin)))


def both_margins(spec, t, r):
    """As planned, and with every estimate at its worst."""
    a = margin_text(spec, t, r["check"])
    b = margin_text(spec, t, r["worst"]) if r["status"] == "measure" else ""
    return t["worst" if a else "worst_only"].format(a=a, b=b) if b else a


def size_text(spec, t, m):
    return t["less" if m["sense"] == "smaller" else "grow"].format(a=next(i.name for i in spec.items if i.id == m["length"][10:]), v=int(m["limit"]))


def need_text(t, m):
    return t[{"min": "atleast", "max": "atmost"}.get(m["sense"], "within")].format(v=int(m["limit"]), now=int(m["now"]))


def notes(spec, res):
    t = words(spec)
    out = [t["n_unproven"].format(a=i.name, t=i.tol) for i in spec.items if i.unproven]
    out += [t["n_access"].format(a=i.name) for i in spec.items if not i.access and i.category in ("desk", "bed", "wardrobe", "table", "sofa")]
    out += [t["n_power"].format(**c.words) for c in res["power"]]
    out += [t["n_on"].format(a=a.name, b=b.name, id=b.id) for a, b in spec.touching]
    low = spec.room["height"].mm - spec.room["height"].tol
    for i in spec.items:  # a tall cabinet built lying down swings through its diagonal when it is stood up
        w, d, h = i.size
        if i.z == 0 and not i.built_in and low < math.hypot(h, min(w, d)) and h <= spec.room["height"].mm and h >= 1500:
            out.append(t["n_tilt"].format(a=i.name, h=round(h), c=round(low), d=math.ceil(math.hypot(h, min(w, d)))))
    if spec.items and any(d.tol == 0 and d.source != "measured" for d in [x["pos"] for x in spec.doors + spec.windows + spec.fixtures] + [w["wide"] for w in spec.windows]):
        out.append(t["n_exact"])
    return out + ([] if spec.doors else [t["n_nodoor"]])


def passed_lines(spec, res):
    """One line per kind of check, naming its tightest case."""
    t, ok = words(spec), [r["check"] for r in res["rows"] if r["status"] == "fits"]
    out = []
    for kind in ("inside", "ceiling", "hit", "swing", "doorway", "window", "reach"):
        group = [c for c in ok if c.kind == kind]
        if not group:
            continue
        if kind in ("inside", "ceiling", "hit") and any(r["status"] != "fits" for r in res["rows"] if r["check"].kind == kind):
            continue  # "all of them" would be untrue, and the failures are listed above
        if kind == "doorway":
            out += [say(t, c) for c in group]
            continue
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
        out += [f"## 📏 {t['h_first']}", "", t["t_first_max" if any(m["sense"] != "min" for m in res["measure_first"]) else "t_first"]]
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
            "product_limits": [{"item": m["length"][10:], "max_smaller_mm" if m["sense"] == "smaller" else "max_extra_mm": m["limit"], "text": size_text(spec, t, m)} for m in res["sizes"]],
            "checks": [{"id": r["check"].id, "status": r["status"], "text": say(t, r["check"]), "margin": None if r["check"].margin is None or math.isinf(r["check"].margin) else round(r["check"].margin),
                        "detail": both_margins(spec, t, r), "items": r["check"].items, "depends_on": list(dict.fromkeys(b["length"] for b in r["blame"]))} for r in res["rows"]],
            "notes": notes(spec, res)}


def main():
    p = argparse.ArgumentParser(description="Check a furniture layout against a room, including measurement error.")
    version.flag(p)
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
