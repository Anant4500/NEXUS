"""Puts a report on A4 pages: headings, text, tables, boxes and charts.

PyMuPDF sets the text. It is the PDF tool here that writes Hindi, Marathi and
Urdu correctly (joined letters, right to left), and it brings the fonts along,
so a report looks the same on every computer.

Text is placed piece by piece. A table row is therefore never cut in two, its
heading is repeated on the next page, and a heading never stands alone at the
bottom of a page. Lines, colours and page numbers are added at the end, when
the number of pages is known.
"""

from __future__ import annotations

import html
import io
import re

import pymupdf

PAGE = pymupdf.paper_rect("a4")
LEFT, RIGHT, TOP, BOTTOM = 46, PAGE.width - 46, 66, PAGE.height - 56
WIDTH, ROOM = RIGHT - LEFT, BOTTOM - TOP

INK, NAVY, MUTED = "#22282f", "#12263f", "#5f6b7a"
LINE, TINT, AMBER, BLUE = "#d5dbe3", "#f3f6fa", "#fdf5e2", "#257de0"

CSS = f"""
body {{ margin: 0; font-family: sans-serif; font-size: 9px; line-height: 1.4; color: {INK}; }}
p {{ margin: 0; }}
ul {{ margin: 0; padding-left: 11px; }}
li {{ margin: 0 0 2px 0; }}
.title {{ font-size: 21px; font-weight: bold; color: {NAVY}; line-height: 1.2; }}
.h1 {{ font-size: 14px; font-weight: bold; color: {NAVY}; }}
.h2 {{ font-size: 10.5px; font-weight: bold; color: {NAVY}; }}
.h3 {{ font-size: 9.5px; font-weight: bold; color: {INK}; }}
.small, .cell {{ font-size: 8px; line-height: 1.35; }}
.th {{ font-size: 7px; font-weight: bold; color: {MUTED}; }}
.tiny {{ font-size: 6.8px; color: {MUTED}; line-height: 1.25; }}
.muted {{ color: {MUTED}; }}
.mono {{ font-family: monospace; font-size: 7px; }}
.right {{ text-align: right; }}
.center {{ text-align: center; }}
.figure {{ font-size: 17px; font-weight: bold; color: {NAVY}; line-height: 1.1; }}
"""

_LONG = re.compile(r"\S{23,}")  # shorter words fit everywhere, and stay whole for a search in the PDF
_BREAK = "\u200b"  # the line may end here
_RTL = re.compile("[\u0590-\u08ff]")
_LTR = re.compile("[A-Za-z\u0900-\u097f]")


def esc(value) -> str:
    """Text for a page. Everything that comes from a case goes through here, so
    a file named ``<img src=...>`` is printed and not carried out. Long words
    get places where the line may break."""
    def breakable(match) -> str:
        parts = re.split(r"(?<=[_/\\.@-])(?=\w)", match.group(0))
        return _BREAK.join(_BREAK.join(p[i:i + 14] for i in range(0, len(p), 14)) if len(p) > 18 else p for p in parts)

    text = _LONG.sub(breakable, str(value or ""))
    return html.escape("".join(c for c in text if c >= " " or c in "\n\t"))


def para(text: str, cls: str = "", rtl: bool = False) -> str:
    return f'<p class="{cls}"{" dir=" + chr(34) + "rtl" + chr(34) if rtl else ""}>{text}</p>'


def mostly_rtl(text: str) -> bool:
    return len(_RTL.findall(text)) > len(_LTR.findall(text))


def bullets(items: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


def colour(value: str) -> tuple:
    return tuple(int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))


class Sheet:
    def __init__(self, left: str, right: str, foot: str):
        self.running = (left, right, foot)
        self.out = io.BytesIO()
        self.writer = pymupdf.DocumentWriter(self.out)
        self.device = None
        self.shapes: list[list[tuple]] = []    # per page, drawn behind the text
        self.headings: list[tuple[int, str, int, float]] = []
        self.waiting: list[tuple] = []         # headings that wait for what follows
        self.contents_at: tuple[int, float] | None = None
        self.new_page()

    # -- pages ----------------------------------------------------------------
    def new_page(self) -> None:
        if self.device is not None:
            self.writer.end_page()
        self.device = self.writer.begin_page(PAGE)
        self.shapes.append([])
        left, right, foot = self.running
        self.put(para(left, "tiny"), LEFT, 34, WIDTH * 0.62)
        self.put(para(right, "tiny right"), LEFT + WIDTH * 0.62, 34, WIDTH * 0.38)
        self.put(para(foot, "tiny"), LEFT, PAGE.height - 38, WIDTH * 0.85)
        self.shape("line", (LEFT, 47), (RIGHT, 47), LINE, 0.6)
        self.shape("line", (LEFT, PAGE.height - 43), (RIGHT, PAGE.height - 43), LINE, 0.6)
        self.y = TOP

    @property
    def page(self) -> int:
        return len(self.shapes) - 1

    def shape(self, kind: str, *what) -> None:
        self.shapes[-1].append((kind, *what))

    # -- text -----------------------------------------------------------------
    @staticmethod
    def story(content: str):
        return pymupdf.Story(content, user_css=CSS)

    @staticmethod
    def height(story, width: float) -> float:
        return story.place(pymupdf.Rect(0, 0, width, 50_000))[1][3]

    def put(self, content, x: float, y: float, width: float) -> float:
        """Draw text at a fixed place; returns its height."""
        story = self.story(content) if isinstance(content, str) else content
        h = self.height(story, width)
        story.place(pymupdf.Rect(x, y, x + width, y + h + 2))
        story.draw(self.device)
        return h

    def block(self, height: float, draw, gap: float = 0, with_next: bool = False) -> None:
        """Something that stays in one piece. ``draw(y)`` puts it on the page."""
        self.waiting.append((height, draw, gap))
        if not with_next:
            self._settle()

    def _settle(self, more: float = 0) -> None:
        """Place what waits, on a new page when it and ``more`` do not fit."""
        if self.y > TOP and self.y + sum(h + g for h, _, g in self.waiting) + more > BOTTOM:
            self.new_page()
        for h, draw, gap in self.waiting:
            draw(self.y)
            self.y += h + gap
        self.waiting = []

    def text(self, content: str, gap: float = 5, with_next: bool = False) -> None:
        story = self.story(content)
        h = self.height(story, WIDTH)
        if h <= ROOM * 0.6:
            self.block(h, lambda y: self.put(story, LEFT, y, WIDTH), gap, with_next)
            return
        self._settle(60)
        more = 1
        while more:
            more, filled = story.place(pymupdf.Rect(LEFT, self.y, RIGHT, BOTTOM))
            story.draw(self.device)
            self.y = filled[3] + gap
            if more:
                self.new_page()

    def space(self, points: float) -> None:
        if self.y > TOP:
            self.y += points

    def heading(self, text: str, level: int = 1) -> None:
        if level < 3:
            self.space(14 if level == 1 else 7)
        story = self.story(para(esc(text), f"h{level}"))
        h = self.height(story, WIDTH)

        def draw(y: float) -> None:
            self.put(story, LEFT, y, WIDTH)
            if level < 3:
                self.headings.append((level, text, self.page, y))
            if level == 1:
                self.shape("line", (LEFT, y + h + 3), (RIGHT, y + h + 3), NAVY, 0.9)

        self.block(h, draw, {1: 9, 2: 4, 3: 2}[level], with_next=True)

    def contents(self, lines: int) -> None:
        """Room for the list of contents, which is filled in at the end."""
        def draw(y: float) -> None:
            self.contents_at = (self.page, y)
        self.block(lines * 13, draw, 6)

    # -- tables ---------------------------------------------------------------
    def table(self, columns: list[tuple[str, float, str]], rows: list[list[str]], gap: float = 9) -> None:
        """columns: (heading, share of the width, "" or "right"); rows: cells
        that are ready to print (see ``esc``)."""
        share = sum(c[1] for c in columns)
        widths = [c[1] / share * WIDTH for c in columns]
        starts = [LEFT + sum(widths[:i]) for i in range(len(widths))]
        # space to the next column; numbers stand close to it, so they get more
        room = [w - (0 if i == len(widths) - 1 else 13 if columns[i][2] == "right" else 6) for i, w in enumerate(widths)]

        def measured(cells: list[str], cls: str):
            stories = [self.story(para(c, f"{cls} {columns[i][2]}")) for i, c in enumerate(cells)]
            return stories, max(self.height(s, room[i]) for i, s in enumerate(stories)) + 5

        def drawer(stories, height: float, line: str, weight: float):
            def draw(y: float) -> None:
                for i, story in enumerate(stories):
                    self.put(story, starts[i], y + 2, room[i])
                self.shape("line", (LEFT, y + height), (RIGHT, y + height), line, weight)
            return draw

        head = [c[0] for c in columns]
        for i, cells in enumerate(rows):
            stories, h = measured(cells, "cell")
            if i == 0 or self.y + h > BOTTOM:
                if i:
                    self.new_page()
                titles, head_h = measured(head, "th")
                self.block(head_h, drawer(titles, head_h, MUTED, 0.7), with_next=True)
            self.block(h, drawer(stories, h, LINE, 0.4))
        self.y += gap

    # -- boxes and charts -----------------------------------------------------
    def box(self, content: str, fill: str = TINT, bar: str = BLUE, gap: float = 9) -> None:
        story = self.story(content)
        h = self.height(story, WIDTH - 26)
        if h > ROOM * 0.6:
            self.text(content, gap)
            return

        def draw(y: float) -> None:
            self.shape("rect", (LEFT, y, RIGHT, y + h + 14), fill)
            self.shape("rect", (LEFT, y, LEFT + 2.5, y + h + 14), bar)
            self.put(story, LEFT + 13, y + 7, WIDTH - 26)

        self.block(h + 14, draw, gap)

    def tiles(self, figures: list[tuple[str, str]]) -> None:
        width = (WIDTH - 6 * (len(figures) - 1)) / len(figures)

        def draw(y: float) -> None:
            for i, (number, label) in enumerate(figures):
                x = LEFT + i * (width + 6)
                self.shape("rect", (x, y, x + width, y + 46), TINT)
                self.put(para(number, "figure"), x + 8, y + 7, width - 12)
                self.put(para(esc(label), "tiny"), x + 8, y + 29, width - 10)

        self.block(46, draw, 12)

    def bars(self, title: str, values: list[int], ticks: dict[int, str], height: float = 58) -> None:
        """Columns for a count over time. ``ticks``: which columns get a label."""
        top = max(values)
        slot = WIDTH / len(values)
        wide = min(slot - min(2, slot * 0.25), 22)

        def draw(y: float) -> None:
            self.put(para(esc(title), "small muted"), LEFT, y, WIDTH)
            base = y + 24 + height
            self.shape("line", (LEFT, base), (RIGHT, base), MUTED, 0.6)
            for i, v in enumerate(values):
                x = LEFT + i * slot + (slot - wide) / 2
                if v:
                    self.shape("rect", (x, base - v / top * height, x + wide, base), BLUE)
                if v == top and i == values.index(top):
                    self.put(para(f"{v:,}", "tiny center"), x + wide / 2 - 20, base - height - 10, 40)
            for i, label in ticks.items():
                centre = LEFT + (i + 0.5) * slot
                x = min(max(centre - 40, LEFT), RIGHT - 80)
                side = "" if x == LEFT else "right" if x == RIGHT - 80 else "center"
                self.put(para(esc(label), f"tiny {side}"), x, base + 3, 80)

        self.block(height + 38, draw, 8)

    # -- finishing ------------------------------------------------------------
    def finish(self, title: str, author: str) -> tuple[bytes, int]:
        """(the PDF, its number of pages)"""
        self._settle()
        self.writer.end_page()
        self.writer.close()
        doc = pymupdf.open(stream=self.out.getvalue(), filetype="pdf")
        for number, page in enumerate(doc):
            self._behind(page, self.shapes[number])
            text = f"Page {number + 1} of {len(doc)}"
            wide = pymupdf.get_text_length(text, "helv", 6.8)
            page.insert_text((RIGHT - wide, PAGE.height - 31), text, fontname="helv", fontsize=6.8, color=colour(MUTED))
        if self.contents_at:
            self._fill_contents(doc)
        chapters = [n for n, h in enumerate(self.headings) if h[0] == 1]
        if chapters:  # the bookmarks of the PDF, without the headings of the first page
            doc.set_toc([[level, text, page_no + 1] for level, text, page_no, _ in self.headings[chapters[0]:]])
        doc.set_metadata({"title": title, "author": author, "creator": "NEXUS", "producer": "NEXUS",
                          "subject": "Investigation report"})
        doc.subset_fonts()
        data = doc.tobytes(garbage=4, deflate=True)
        pages = len(doc)
        doc.close()
        return data, pages

    @staticmethod
    def _behind(page, shapes: list[tuple]) -> None:
        drawing = page.new_shape()
        for kind, *what in shapes:
            if kind == "line":
                a, b, ink, weight, *dashes = what
                drawing.draw_line(a, b)
                drawing.finish(color=colour(ink), width=weight, dashes=dashes[0] if dashes else None, closePath=False)
            elif kind == "rect":
                area, fill, *edge = what
                drawing.draw_rect(pymupdf.Rect(area))
                drawing.finish(color=colour(edge[0]) if edge else None, fill=colour(fill), width=0.8 if edge else 0)
            elif kind == "circle":
                centre, radius, fill, edge = what
                drawing.draw_circle(centre, radius)
                drawing.finish(color=colour(edge), fill=colour(fill), width=1.2)
            elif kind == "polygon":
                points, fill, edge = what
                drawing.draw_polyline([*points, points[0]])
                drawing.finish(color=colour(edge), fill=colour(fill), width=1.2, closePath=True)
        drawing.commit(overlay=False)

    def _fill_contents(self, doc) -> None:
        page_no, y = self.contents_at
        page = doc[page_no]
        for text, target, at in [(t, p, y0) for level, t, p, y0 in self.headings if level == 1]:
            y += 13
            number = str(target + 1)
            page.insert_text((LEFT, y - 3), text, fontname="helv", fontsize=9, color=colour(INK))
            x = RIGHT - pymupdf.get_text_length(number, "helv", 9)
            page.insert_text((x, y - 3), number, fontname="helv", fontsize=9, color=colour(INK))
            start = LEFT + pymupdf.get_text_length(text, "helv", 9) + 6
            page.draw_line((start, y - 5), (x - 6, y - 5), color=colour(LINE), width=0.5)
            page.insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(LEFT, y - 12, RIGHT, y),
                              "page": target, "to": pymupdf.Point(0, max(at - 20, 0))})
