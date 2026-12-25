"""The picture of who and what is connected.

A page has room for some thirty names and sixty lines. The most connected items
are shown, and those that a pattern or a contradiction is about; the caption
says what was left out. Every kind has its own shape, so that the picture also works on
a black-and-white print.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict

import pymupdf

from .layout import INK, LEFT, LINE, MUTED, WIDTH, Sheet, esc, para

MOST, MOST_LINES = 32, 60
WHITE, GREY = "#ffffff", "#8a94a1"
LOOK = {  # kind -> (shape, colour, plural name)
    "person": ("circle", "#257de0", "Person"), "organization": ("square", "#257de0", "Organisation"),
    "phone": ("square", "#00b894", "Phone"), "account": ("diamond", "#f47230", "Account"),
    "vehicle": ("triangle", "#5f6b7a", "Vehicle"), "location": ("circle", "#b4bcc6", "Place"),
}
MONEY = ("TRANSFERRED_TO", "TRANSACTED_WITH")


def choose(facts) -> tuple[list[int], dict[tuple[int, int], dict], int]:
    """(items to show, lines between them, number of lines left out)"""
    kinds = {i: e.entity_type for i, e in facts.entities.items() if e.entity_type in LOOK}
    lines: dict[tuple[int, int], dict] = defaultdict(lambda: {"count": 0, "money": False})
    for link in facts.records.links:
        if link.source in kinds and link.target in kinds and link.source != link.target:
            line = lines[min(link.source, link.target), max(link.source, link.target)]
            line["count"] += link.count or 1
            line["money"] |= link.type in MONEY
    degree = Counter(i for pair in lines for i in pair)
    named = Counter(i for f in facts.findings if f.finding_type in ("SUSPICIOUS_PATTERN", "CONTRADICTION")
                    for i in f.involved_entity_ids or [])

    def weight(i: int) -> float:
        return (min(degree[i], 12) + (8 if named[i] else 0) + (4 if kinds[i] in ("person", "organization") else 0)
                - (6 if kinds[i] == "location" and not named[i] else 0))

    shown = sorted((i for i in kinds if degree[i]), key=lambda i: (-weight(i), i))[:MOST]
    while True:  # without anybody who has no line left
        inside = {i for pair in lines if pair[0] in shown and pair[1] in shown for i in pair}
        if len(inside) == len(shown):
            break
        shown = [i for i in shown if i in inside]
    kept, group = {}, {i: i for i in shown}

    def root(i: int) -> int:
        while group[i] != i:
            i = group[i]
        return i

    # the strongest lines; and always those without which an item would hang in the air
    ranked = sorted(((pair, line) for pair, line in lines.items() if pair[0] in inside and pair[1] in inside),
                    key=lambda x: (-x[1]["count"], x[0]))
    for (a, b), line in ranked:
        if root(a) != root(b):
            group[root(a)] = root(b)
            kept[a, b] = line
    for pair, line in ranked:
        if len(kept) >= MOST_LINES:
            break
        kept[pair] = line
    return shown, kept, len(ranked) - len(kept)


def arrange(items: list[int], lines, sizes: dict[int, tuple[float, float]], width: float, height: float
            ) -> dict[int, tuple[float, float]]:
    """A place for each item: linked ones close together, no name on another.
    The same case always gives the same picture."""
    neighbours = defaultdict(set)
    for a, b in lines:
        neighbours[a].add(b)
        neighbours[b].add(a)
    order, seen = [], set()
    for start in sorted(items, key=lambda i: (-len(neighbours[i]), i)):  # linked items start side by side
        queue = [start]
        while queue:
            i = queue.pop(0)
            if i not in seen:
                seen.add(i)
                order.append(i)
                queue += sorted(neighbours[i] - seen, key=lambda j: (-len(neighbours[j]), j))
    at = {i: [math.cos(2 * math.pi * n / len(order)), math.sin(2 * math.pi * n / len(order))]
          for n, i in enumerate(order)}
    ideal, heat = 1.6 / math.sqrt(len(order)), 0.25
    for _ in range(260):
        push = {i: [-0.35 * x, -0.35 * y] for i, (x, y) in at.items()}  # everything stays near the middle
        for n, a in enumerate(order):
            for b in order[n + 1:]:
                dx, dy = at[a][0] - at[b][0], at[a][1] - at[b][1]
                d2 = max(dx * dx + dy * dy, 1e-4)
                force = ideal * ideal / d2 - (math.sqrt(d2) / ideal if b in neighbours[a] else 0)
                for i, sign in ((a, 1), (b, -1)):
                    push[i][0] += sign * dx * force
                    push[i][1] += sign * dy * force
        for i, (x, y) in push.items():
            length = math.hypot(x, y) or 1
            step = min(length, heat) / length
            at[i][0] += x * step
            at[i][1] += y * step
        heat *= 0.985
    place = {}
    for axis, room in ((0, width), (1, height)):
        values = [p[axis] for p in at.values()]
        low, span = min(values), (max(values) - min(values)) or 1
        for i in order:
            half = sizes[i][axis] / 2
            place.setdefault(i, []).append(half + (at[i][axis] - low) / span * (room - 2 * half))
    for _ in range(200):  # push names apart that still overlap
        moved = False
        for n, a in enumerate(order):
            for b in order[n + 1:]:
                gap = [(sizes[a][k] + sizes[b][k]) / 2 - abs(place[a][k] - place[b][k]) for k in (0, 1)]
                if min(gap) <= 0:
                    continue
                k = gap.index(min(gap))
                sign = 1 if place[a][k] >= place[b][k] else -1
                for i, s in ((a, sign), (b, -sign)):
                    half = sizes[i][k] / 2
                    place[i][k] = min(max(place[i][k] + s * (gap[k] / 2 + 0.5), half), (width, height)[k] - half)
                moved = True
        if not moved:
            break
    done: dict[int, tuple[float, float]] = {}
    for i in order:  # in a crowd that is not enough; then the nearest free spot is taken
        done[i] = next((spot for spot in _around(place[i], sizes[i], width, height)
                        if all(abs(spot[0] - done[j][0]) >= (sizes[i][0] + sizes[j][0]) / 2 - 0.5
                               or abs(spot[1] - done[j][1]) >= (sizes[i][1] + sizes[j][1]) / 2 - 0.5 for j in done)),
                       tuple(place[i]))
    return done


def _around(start, size, width: float, height: float):
    """Spots from ``start`` outwards that lie on the picture."""
    yield tuple(start)
    for distance in range(6, int(max(width, height)), 6):
        for turn in range(24):
            x = start[0] + distance * math.cos(turn * math.pi / 12)
            y = start[1] + distance * math.sin(turn * math.pi / 12)
            if size[0] / 2 <= x <= width - size[0] / 2 and size[1] / 2 <= y <= height - size[1] / 2:
                yield x, y


def _mark(sheet: Sheet, kind: str, x: float, y: float, r: float) -> None:
    shape, fill, _ = LOOK[kind]
    if shape == "circle":
        sheet.shape("circle", (x, y), r, fill, WHITE)
    elif shape == "square":
        sheet.shape("rect", (x - r * 0.88, y - r * 0.88, x + r * 0.88, y + r * 0.88), fill, WHITE)
    else:
        points = ([(x, y - r * 1.15), (x + r * 1.15, y), (x, y + r * 1.15), (x - r * 1.15, y)] if shape == "diamond"
                  else [(x, y - r * 1.1), (x + r * 1.1, y + r * 0.85), (x - r * 1.1, y + r * 0.85)])
        sheet.shape("polygon", points, fill, WHITE)


def draw(sheet: Sheet, facts) -> None:
    items, lines, lines_left_out = choose(facts)
    if len(items) < 3:
        sheet.text(para("There are too few accepted links for a picture."))
        return
    names = {facts.name(i) for i in items}

    def label_of(i: int) -> list[str]:
        """The name; under a phone or account also its owner, when the picture does not show that person."""
        owners = [o for o in facts.owners(i) if o not in names] if facts.entities[i].entity_type != "person" else []
        return [t if len(t) <= 24 else t[:23] + "…" for t in [facts.name(i), *owners[:1]]]

    label = {i: label_of(i) for i in items}
    sizes = {i: (max(16, *(max(pymupdf.get_text_length(t, "helv", 6.8), 6.8 * 0.5 * len(t)) for t in label[i])) + 8,
                 18 + 9 * len(label[i])) for i in items}
    height = 200 + 9 * len(items)
    place = arrange(items, lines, sizes, WIDTH, height)

    def paint(top: float) -> None:
        spot = {i: (LEFT + x, top + y - sizes[i][1] / 2 + 7.5) for i, (x, y) in place.items()}
        for (a, b), line in sorted(lines.items(), key=lambda kv: kv[1]["count"]):
            thick = min(0.5 + 0.32 * math.log2(line["count"]), 2.6)
            sheet.shape("line", spot[a], spot[b], MUTED if line["money"] else GREY, thick,
                        *(["[4 2.5] 0"] if line["money"] else []))
        for i, (x, y) in spot.items():  # keeps the names readable where lines pass
            half = sizes[i][0] / 2 - 3
            sheet.shape("rect", (x - half, y + 7, x + half, y + 8 + 9 * len(label[i])), WHITE)
        for i, (x, y) in spot.items():
            _mark(sheet, facts.entities[i].entity_type, x, y, 6)
            sheet.put(para(f'<span style="color:{INK}">{"<br/>".join(esc(t) for t in label[i])}</span>', "tiny center"),
                      x - sizes[i][0] / 2, y + 7.5, sizes[i][0])

    sheet.block(height, paint, 6)

    def legend(y: float) -> None:
        x = LEFT
        for kind in LOOK:
            if any(facts.entities[i].entity_type == kind for i in items):
                _mark(sheet, kind, x + 5, y + 5, 4.5)
                name = LOOK[kind][2]
                sheet.put(para(name, "tiny"), x + 13, y + 0.5, 70)
                x += 27 + pymupdf.get_text_length(name, "helv", 6.8)
        sheet.shape("line", (LEFT, y - 4), (LEFT + WIDTH, y - 4), LINE, 0.4)

    sheet.block(14, legend, 2)
    total = sum(1 for e in facts.entities.values() if e.entity_type in LOOK)
    left_out = f" It shows {len(items)} of {total} items, the most connected ones first." if len(items) < total else ""
    money = " Dashed lines are payments." if any(line["money"] for line in lines.values()) else ""
    if lines_left_out:
        left_out += f" {lines_left_out} weaker lines are not drawn."
    sheet.text(para(f"A line means that the files connect the two. Thicker lines stand for more calls, payments or "
                    f"records.{money}{left_out}", "small muted"), 8)
