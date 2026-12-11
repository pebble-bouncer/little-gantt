#!/usr/bin/env python3
"""
    Standard, JSON-driven Gantt chart + project life-cycle PDF generator (A3 landscape).

    The code does ALL the scheduling maths (working-day calendar, lead/lag, forward and
    backward pass, float, critical path).  The JSON only describes the project.

    USAGE
        python gantt.py --input sample_data.json --mode combined    # Gantt + life cycle fused on ONE page
        python gantt.py --input sample_data.json                    # Gantt (p.1) + life cycle (p.2)
        python gantt.py --input sample_data.json --mode gantt       # Gantt only
        python gantt.py --input sample_data.json --mode lifecycle   # life cycle only
        python gantt.py --input sample_data.json --output out.pdf --table   # also print the schedule

    JSON LAYOUT (only the fields marked * are required)
        project:
        title*, print_title            heading printed on the chart
        theme  "classic"|"ocean"|"forest"|"plum"|"graphite", or {"base":"ocean","task":"#RRGGBB",...}
                (colours: ink grid frame page_frame header summary weekend task task_edge crit crit_edge post post_edge)
        gantt_heading                  sub-heading above the Gantt in the one-page layout (default PROJECT GANTT CHART)
        start_date*  "YYYY-MM-DD"      first day of the programme
        calendar:    working_days [0=Mon .. 6=Sun] (default [0,1,2,3,4]), holidays ["YYYY-MM-DD"],
                    shade_weekends (default true)
        layout:      row_height (default 28), show_float (default false),
                    show_link_labels (default false; prints e.g. SS+2d on the arrows)
        tasks[]:
        id*  (letters/digits/_/. only)   name*   duration* (whole working days, >= 1)
        phase (summary-row text)  phase_code (letter shown on the summary row)
        chart_note (small italic line)   progress (0-100)
        start_no_earlier_than "YYYY-MM-DD"   (a date constraint, not a link)
        predecessors: ["A1", "A1SS+2d", "B2FS-3d", {"id":"A1","type":"FF","lag":0}]
                FS finish-to-start (default)   SS start-to-start   FF finish-to-finish
                SF start-to-finish.  +n = lag (wait), -n = lead (overlap), in working days.
        lifecycle (optional, month-level view, no dates):
        title, start_month "YYYY-MM", month_labels "calendar"|"relative", total_months,
        show_critical (default false: colour items red when they contain critical-path tasks)
        sections[]: name, style ("activity"|"post"),
            items[]: id, name  and EITHER  tasks ["A1","A2"] / phase_code "A"  (months derived from
                    the computed schedule)  OR  start (month no.) + months  OR  start_after (item id) + months

    Other fields in the JSON are ignored, so you can keep your own notes in it.
"""

from __future__ import annotations

import argparse
import bisect
import json
import re
import sys
from collections import OrderedDict, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

PAGE_W, PAGE_H = landscape(A3)
MARGIN = 24

# Colour themes. Pick one per client with  "theme": "ocean"  in the JSON project block, or override
# single colours with  "theme": {"base": "ocean", "task": "#123456"}.  Default = "classic".


THEMES: dict[str, dict[str, str]] = {
    # MS Project-like: blue tasks, red critical, green post-completion
    "classic": dict(ink="#202020", grid="#D6D6D6", frame="#858585", page_frame="#777777", header="#E8EEF4",
                    summary="#F0F0F0", weekend="#F2F2F2", task="#7FB4E2", task_edge="#2D82C4",
                    crit="#E57373", crit_edge="#B71C1C", post="#8FCBA9", post_edge="#3E8E6A"),
    # Navy ink, sky-blue tasks, rose critical, mint post-completion
    "ocean": dict(ink="#18283B", grid="#DCE3EB", frame="#8797AA", page_frame="#8797AA", header="#DFE8F3",
                  summary="#E6ECF3", weekend="#EEF2F7", task="#83B8E8", task_edge="#24649A",
                  crit="#F08A92", crit_edge="#AD2442", post="#95D1B4", post_edge="#287452"),
    # Green tasks, amber critical, lavender post-completion
    "forest": dict(ink="#1E2B24", grid="#D5DED8", frame="#7C8A82", page_frame="#7C8A82", header="#E1EDE6",
                   summary="#EAF2ED", weekend="#F1F5F2", task="#84C9AA", task_edge="#23805F",
                   crit="#F4B26B", crit_edge="#B8620B", post="#C9B8E8", post_edge="#6B4FA3"),
    # Purple tasks, pink critical, teal post-completion
    "plum": dict(ink="#2A2238", grid="#DDD7E6", frame="#8E849E", page_frame="#8E849E", header="#E9E4F1",
                 summary="#EFEBF5", weekend="#F4F1F8", task="#B7A3E0", task_edge="#5E3FA3",
                 crit="#F28DB2", crit_edge="#A3174F", post="#8BD3CB", post_edge="#1F7F76"),
    # Grey tasks, red critical, green post-completion (good for black-and-white printing)
    "graphite": dict(ink="#222222", grid="#D9D9D9", frame="#808080", page_frame="#707070", header="#E6E6E6",
                     summary="#EDEDED", weekend="#F3F3F3", task="#A9B4BF", task_edge="#4B5865",
                     crit="#E57373", crit_edge="#9C1C1C", post="#A5D6A7", post_edge="#2E7D32"),
        # ----------------------------- loud set -----------------------------
    # Arcade neon: electric cyan bars, hot magenta critical, acid-lime post-completion
    "neon": dict(ink="#10112A", grid="#C4CBF2", frame="#3B3FB0", page_frame="#272A8F", header="#E4E6FF",
                 summary="#EDEEFF", weekend="#F3F2FF", task="#4FD8F5", task_edge="#0A6E96",
                 crit="#FF2E88", crit_edge="#A3004C", post="#B6FF3D", post_edge="#4E7A00"),
    # Juice-bar brights: lime bars, tangerine critical, sky post-completion
    "citrus": dict(ink="#1F1808", grid="#E6E0CC", frame="#C2410C", page_frame="#9A3412", header="#FFF3D1",
                   summary="#FFF8E5", weekend="#FFFCF2", task="#A8E63A", task_edge="#3F6212",
                   crit="#FF6B1A", crit_edge="#A83400", post="#66D9EF", post_edge="#0E7490"),
    # Sweet-shop pop: bubblegum bars, scarlet critical, mint-aqua post-completion
    "candy": dict(ink="#2A0A1C", grid="#F4D3E4", frame="#C2185B", page_frame="#8E0F45", header="#FFE1F0",
                  summary="#FFECF5", weekend="#FFF4F9", task="#FFA3D1", task_edge="#C2185B",
                  crit="#FF3D00", crit_edge="#8F1D00", post="#5FE0C0", post_edge="#0F766E"),
    # Deep violet, hot-rose critical, jade post-completion
    "ultraviolet": dict(ink="#120024", grid="#DCCBF7", frame="#6D28D9", page_frame="#4C1D95", header="#EFE2FF",
                        summary="#F5ECFF", weekend="#FAF4FF", task="#A78BFA", task_edge="#5B21B6",
                        crit="#FF2E63", crit_edge="#A4003C", post="#2DD4BF", post_edge="#0F766E"),
    # Risograph overprint: riso-blue bars with deliberately MISREGISTERED hot-pink outlines,
    # fluorescent-yellow header tint, orange critical, ink-green post-completion
    "riso": dict(ink="#0F1620", grid="#DED8CC", frame="#E5007D", page_frame="#B0005F", header="#FFF0C7",
                 summary="#FFF7DF", weekend="#FFFCF0", task="#6FB3FF", task_edge="#E5007D",
                 crit="#FF8A00", crit_edge="#B34700", post="#00C08B", post_edge="#00795B"),
    # Black-line brutalism: hollow white bars, black grid/frame, fire-engine red critical
    "brutalist": dict(ink="#000000", grid="#000000", frame="#000000", page_frame="#000000", header="#FFFFFF",
                      summary="#F2F2F2", weekend="#E6E6E6", task="#FFFFFF", task_edge="#000000",
                      crit="#FF1A1A", crit_edge="#000000", post="#5B9BFF", post_edge="#000000"),
}


def apply_theme(spec: Any = "classic") -> None:
    """Set the module-level colours used by every drawing function."""
    global INK, GRID, FRAME, PAGE_FRAME, HEADER_BG, SUMMARY_BG, WEEKEND_BG
    global TASK_FILL, TASK_EDGE, CRIT_FILL, CRIT_EDGE, POST_FILL, POST_EDGE
    base, extra = (spec, {}) if isinstance(spec, str) else (spec.get("base", "classic"), spec)
    if base not in THEMES:
        raise ScheduleError(f"Unknown theme '{base}'. Available: {', '.join(THEMES)}")
    chosen = {**THEMES[base], **{k: v for k, v in extra.items() if k != "base"}}
    bad = set(chosen) - set(THEMES["classic"])
    if bad:
        raise ScheduleError(f"Unknown theme colour(s): {', '.join(sorted(bad))}")
    hx = {k: colors.HexColor(v) for k, v in chosen.items()}
    INK, GRID, FRAME, PAGE_FRAME = hx["ink"], hx["grid"], hx["frame"], hx["page_frame"]
    HEADER_BG, SUMMARY_BG, WEEKEND_BG = hx["header"], hx["summary"], hx["weekend"]
    TASK_FILL, TASK_EDGE, CRIT_FILL, CRIT_EDGE = hx["task"], hx["task_edge"], hx["crit"], hx["crit_edge"]
    POST_FILL, POST_EDGE = hx["post"], hx["post_edge"]

LINK_KINDS = ("FS", "SS", "FF", "SF")
HORIZON_DAYS = 365 * 20
LINK_RE = re.compile(r"^(?P<id>.+?)(?P<kind>FS|SS|FF|SF)?(?P<lag>[+-]\d+)?d?$")


class ScheduleError(ValueError):
    """Bad input data; the message is written for the person editing the JSON."""


apply_theme("classic")


# --------------------------------------------------------------------------- #
# Scheduling engine
# --------------------------------------------------------------------------- #
def parse_date(value: Any, what: str = "date") -> date:
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except ValueError:
        raise ScheduleError(f"Invalid {what} '{value}': use YYYY-MM-DD") from None


@dataclass(frozen=True)
class Link:
    pred: str
    kind: str = "FS"
    lag: int = 0

    def text(self) -> str:
        """MS Project style predecessor text: A1, A1SS+2d, B2FS-3d."""
        if self.kind == "FS" and self.lag == 0:
            return self.pred
        return f"{self.pred}{self.kind}{self.lag:+d}d" if self.lag else f"{self.pred}{self.kind}"

    def label(self) -> str:
        """Short label printed on the arrow; empty for a plain FS link."""
        if self.kind == "FS" and self.lag == 0:
            return ""
        return f"{self.kind}{self.lag:+d}d" if self.lag else self.kind


@dataclass
class Task:
    id: str
    name: str
    phase: str
    phase_code: str
    note: str
    duration: int
    progress: float
    snet: date | None
    links: list[Link]
    es: int = 0
    ef: int = 0
    ls: int = 0
    lf: int = 0
    slack: int = 0
    critical: bool = False
    start: date | None = None
    finish: date | None = None


class WorkCalendar:
    """Maps working-day index <-> real date, so lags/durations are counted in working days."""

    def __init__(self, start: date, working_days: list[int], holidays: list[date]):
        days = set(working_days)
        if not days or not days <= set(range(7)):
            raise ScheduleError("calendar.working_days must be a non-empty list of 0 (Mon) .. 6 (Sun)")
        self.working_days = days
        self.holidays = set(holidays)
        self.dates: list[date] = []
        d = start
        for _ in range(HORIZON_DAYS):
            if self.is_working(d):
                self.dates.append(d)
            d += timedelta(days=1)

    def is_working(self, d: date) -> bool:
        return d.weekday() in self.working_days and d not in self.holidays

    def index_on_or_after(self, d: date) -> int:
        return bisect.bisect_left(self.dates, d)

    def date_at(self, idx: int) -> date:
        try:
            return self.dates[idx]
        except IndexError:
            raise ScheduleError("Schedule runs beyond the 20-year calendar horizon") from None


def parse_links(items: Any, known: set[str], owner: str) -> list[Link]:
    links: list[Link] = []
    for item in items or []:
        if isinstance(item, dict):
            pid, kind, lag = str(item.get("id", "")), str(item.get("type", "FS")).upper(), int(item.get("lag", 0))
        else:
            text = str(item).strip().replace(" ", "")
            if text in known:
                pid, kind, lag = text, "FS", 0
            else:
                m = LINK_RE.match(text)
                if not m:
                    raise ScheduleError(f"Task {owner}: cannot read predecessor '{item}'")
                pid, kind, lag = m["id"], m["kind"] or "FS", int(m["lag"] or 0)
        if kind not in LINK_KINDS:
            raise ScheduleError(f"Task {owner}: link type '{kind}' must be one of {', '.join(LINK_KINDS)}")
        if pid not in known:
            raise ScheduleError(f"Task {owner}: predecessor '{pid}' does not exist")
        if pid == owner:
            raise ScheduleError(f"Task {owner}: a task cannot be its own predecessor")
        links.append(Link(pid, kind, lag))
    return links


def load_tasks(source: dict[str, Any]) -> list[Task]:
    raw_tasks = source.get("tasks") or []
    ids: list[str] = []
    for raw in raw_tasks:
        tid = str(raw.get("id", "")).strip()
        if not re.fullmatch(r"[A-Za-z0-9_.]+", tid):
            raise ScheduleError(f"Task id '{tid}' must use only letters, digits, '_' or '.'")
        if tid in ids:
            raise ScheduleError(f"Duplicate task id '{tid}'")
        ids.append(tid)
    known = set(ids)
    tasks: list[Task] = []
    for raw in raw_tasks:
        tid = str(raw["id"]).strip()
        dur = raw.get("duration")
        if not isinstance(dur, (int, float)) or int(dur) != dur or dur < 1:
            raise ScheduleError(f"Task {tid}: 'duration' must be a whole number of working days (>= 1)")
        snet = raw.get("start_no_earlier_than")
        tasks.append(Task(
            id=tid, name=str(raw.get("name", tid)), phase=str(raw.get("phase") or "Tasks"),
            phase_code=str(raw.get("phase_code") or "S"), note=str(raw.get("chart_note") or ""),
            duration=int(dur), progress=float(raw.get("progress") or 0),
            snet=parse_date(snet, f"start_no_earlier_than for {tid}") if snet else None,
            links=parse_links(raw.get("predecessors"), known, tid),
        ))
    return tasks


def topo_order(tasks: list[Task]) -> list[Task]:
    by_id = {t.id: t for t in tasks}
    indeg = {t.id: len({l.pred for l in t.links}) for t in tasks}
    succ: dict[str, list[str]] = defaultdict(list)
    for t in tasks:
        for pid in {l.pred for l in t.links}:
            succ[pid].append(t.id)
    queue = [t.id for t in tasks if indeg[t.id] == 0]
    order: list[Task] = []
    while queue:
        tid = queue.pop(0)
        order.append(by_id[tid])
        for sid in succ[tid]:
            indeg[sid] -= 1
            if indeg[sid] == 0:
                queue.append(sid)
    if len(order) != len(tasks):
        done = {t.id for t in order}
        raise ScheduleError("Circular predecessor links involving: " + ", ".join(t.id for t in tasks if t.id not in done))
    return order


def schedule(project: dict[str, Any], tasks: list[Task]) -> WorkCalendar:
    """Critical Path Method. Fills es/ef/ls/lf/slack/critical/start/finish on every task."""
    if "start_date" not in project:
        raise ScheduleError("project.start_date (YYYY-MM-DD) is required")
    cfg = project.get("calendar", {})
    cal = WorkCalendar(
        parse_date(project["start_date"], "project.start_date"),
        cfg.get("working_days", [0, 1, 2, 3, 4]),
        [parse_date(h, "holiday") for h in cfg.get("holidays", [])],
    )
    order = topo_order(tasks)

    for t in order:  # forward pass
        es = cal.index_on_or_after(t.snet) if t.snet else 0
        for l in t.links:
            p = next(x for x in tasks if x.id == l.pred)
            if l.kind == "FS":
                bound = p.ef + 1 + l.lag
            elif l.kind == "SS":
                bound = p.es + l.lag
            elif l.kind == "FF":
                bound = p.ef + l.lag - t.duration + 1
            else:  # SF
                bound = p.es + l.lag - t.duration + 1
            es = max(es, bound)
        t.es = max(es, 0)
        t.ef = t.es + t.duration - 1

    finish = max(t.ef for t in tasks)
    succs: dict[str, list[tuple[Task, Link]]] = defaultdict(list)
    for t in tasks:
        for l in t.links:
            succs[l.pred].append((t, l))

    for t in reversed(order):  # backward pass
        lf = finish
        for s, l in succs[t.id]:
            if l.kind == "FS":
                lf = min(lf, s.ls - 1 - l.lag)
            elif l.kind == "SS":
                lf = min(lf, s.ls - l.lag + t.duration - 1)
            elif l.kind == "FF":
                lf = min(lf, s.lf - l.lag)
            else:  # SF
                lf = min(lf, s.lf - l.lag + t.duration - 1)
        t.lf = lf
        t.ls = lf - t.duration + 1
        t.slack = t.ls - t.es
        t.critical = t.slack <= 0

    for t in tasks:
        t.start, t.finish = cal.date_at(t.es), cal.date_at(t.ef)
    return cal


def is_driving(link: Link, pred: Task, succ: Task) -> bool:
    """True when this link is what fixes the successor's dates (zero slack on the link)."""
    if link.kind == "FS":
        return succ.es == pred.ef + 1 + link.lag
    if link.kind == "SS":
        return succ.es == pred.es + link.lag
    if link.kind == "FF":
        return succ.ef == pred.ef + link.lag
    return succ.ef == pred.es + link.lag


def critical_path_text(tasks: list[Task]) -> str:
    crit = sorted((t for t in tasks if t.critical), key=lambda t: (t.es, t.ef))
    return " > ".join(t.id for t in crit) if crit else "none"


# --------------------------------------------------------------------------- #
# Small drawing helpers
# --------------------------------------------------------------------------- #
def fit_text(text: str, max_width: float, font: str, size: float) -> str:
    text = str(text)
    if stringWidth(text, font, size) <= max_width:
        return text
    while text and stringWidth(text + "…", font, size) > max_width:
        text = text[:-1]
    return text + "…"


def cell_text(c: canvas.Canvas, text: str, x: float, y_mid: float, width: float, *,
              font: str = "Helvetica", size: float = 7.0, padding: float = 5, color=INK) -> None:
    c.setFont(font, size)
    c.setFillColor(color)
    c.drawString(x + padding, y_mid - size * 0.34, fit_text(text, width - 2 * padding, font, size))


def task_name_note(c: canvas.Canvas, name: str, note: str, x: float, y_bottom: float,
                   width: float, height: float) -> None:
    """Bold task name with a small italic explanation underneath, centred in the row."""
    avail = max(1.0, width - 8)
    name = fit_text(name, avail, "Helvetica-Bold", 7.4)

    def build(n: str):
        markup = f'<font name="Helvetica-Bold" size="7.4">{escape(name)}</font>'
        if n:
            markup += f'<br/><font name="Helvetica-Oblique" size="6.0">{escape(n)}</font>'
        para = Paragraph(markup, ParagraphStyle("TN", fontName="Helvetica", fontSize=7.4, leading=8.4, textColor=INK))
        _, h = para.wrap(avail, 1000)
        return para, h

    para, h = build(note)
    if h > height - 2:  # note too long for the row: keep it on one line
        para, h = build(fit_text(note, avail, "Helvetica-Oblique", 6.0))
    para.drawOn(c, x + 4, y_bottom + (height - h) / 2)


def new_page(c: canvas.Canvas, title: str) -> None:
    c.setStrokeColor(PAGE_FRAME)
    c.setLineWidth(0.7)
    c.rect(MARGIN, 28, PAGE_W - 2 * MARGIN, PAGE_H - 56, stroke=1, fill=0)
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(PAGE_W / 2, PAGE_H - 43, fit_text(title, PAGE_W - 2 * MARGIN - 40, "Helvetica-Bold", 13))
    c.setStrokeColor(GRID)
    c.setLineWidth(0.5)
    c.line(MARGIN, PAGE_H - 55, PAGE_W - MARGIN, PAGE_H - 55)


def arrow_head(c: canvas.Canvas, x: float, y: float, direction: int) -> None:
    """Filled arrow head with its tip at (x, y); direction +1 points right, -1 points left."""
    p = c.beginPath()
    p.moveTo(x, y)
    p.lineTo(x - 4 * direction, y + 2.3)
    p.lineTo(x - 4 * direction, y - 2.3)
    p.close()
    c.drawPath(p, stroke=0, fill=1)


def link_label(c: canvas.Canvas, x: float, y: float, text: str, color) -> None:
    """Small label sitting on the arrow, on a white patch so grid lines don't strike through it."""
    c.setFont("Helvetica-Bold", 5.8)
    w = stringWidth(text, "Helvetica-Bold", 5.8) + 4
    c.setFillColor(colors.white)
    c.rect(x - w / 2, y - 3.5, w, 7, stroke=0, fill=1)
    c.setFillColor(color)
    c.drawCentredString(x, y - 2.0, text)


def clear_x(x: float, bars: list[tuple[float, float]], direction: int, gap: float,
            limit: float | None = None) -> float | None:
    """Nudge a vertical line sideways so it does not slice through bars in the rows it passes.
    Returns None if it cannot be cleared without going past `limit`."""
    for _ in range(len(bars) + 1):
        hit = [b for b in bars if b[0] - 1 <= x <= b[1] + 1]
        if not hit:
            return x
        x = max(b[1] for b in hit) + gap if direction > 0 else min(b[0] for b in hit) - gap
        if direction > 0 and limit is not None and x > limit:
            return None
    return x


def route_link(kind: str, sx: float, sy: float, tx: float, ty: float, row_h: float,
               between: list[tuple[float, float]] | None = None, gap: float = 5.0):
    """Elbow route for one dependency. Returns (points, head_direction, label_xy).
    `between` holds the (x0, x1) of bars in rows the vertical segment passes through."""
    between = between or []
    down = ty < sy
    y_between = sy - row_h / 2 if down else sy + row_h / 2      # row boundary next to the source
    y_near_target = ty + row_h / 2 if down else ty - row_h / 2   # row boundary next to the target
    if kind == "FS":
        if tx - sx >= 2 * gap:
            xm = sx + gap
            alt = clear_x(xm, between, 1, gap, limit=tx - gap)
            xm = xm if alt is None else alt
            return [(sx, sy), (xm, sy), (xm, ty), (tx, ty)], 1, (xm, y_near_target)
        pts = [(sx, sy), (sx + gap, sy), (sx + gap, y_between), (tx - gap, y_between), (tx - gap, ty), (tx, ty)]
        return pts, 1, ((sx + tx) / 2, y_between)
    if kind == "SS":
        xl = clear_x(min(sx, tx) - gap, between, -1, gap)
        return [(sx, sy), (xl, sy), (xl, ty), (tx, ty)], 1, (xl, y_near_target)
    if kind == "FF":
        xr = clear_x(max(sx, tx) + gap, between, 1, gap)
        return [(sx, sy), (xr, sy), (xr, ty), (tx, ty)], -1, (xr, y_near_target)
    xs, xt = sx - gap, tx + gap  # SF
    pts = [(sx, sy), (xs, sy), (xs, y_between), (xt, y_between), (xt, ty), (tx, ty)]
    return pts, -1, ((xs + xt) / 2, y_between)


def draw_swatch(c: canvas.Canvas, kind: str, x: float, yc: float, w: float = 30) -> None:
    c.setLineWidth(0.6)
    if kind in ("task", "critical", "post"):
        fill, edge = {"task": (TASK_FILL, TASK_EDGE), "critical": (CRIT_FILL, CRIT_EDGE),
                      "post": (POST_FILL, POST_EDGE)}[kind]
        c.setFillColor(fill)
        c.setStrokeColor(edge)
        c.rect(x, yc - 4, w, 8, stroke=1, fill=1)
    elif kind == "summary":
        c.setStrokeColor(INK)
        c.setLineWidth(1.5)
        c.line(x, yc, x + w, yc)
        c.line(x, yc - 3.5, x, yc + 3.5)
        c.line(x + w, yc - 3.5, x + w, yc + 3.5)
    elif kind in ("dep", "critdep"):
        col = TASK_EDGE if kind == "dep" else CRIT_EDGE
        c.setStrokeColor(col)
        c.setFillColor(col)
        c.setLineWidth(0.9)
        c.line(x, yc, x + w - 4, yc)
        arrow_head(c, x + w, yc, 1)
    elif kind == "linklabel":
        c.setStrokeColor(TASK_EDGE)
        c.setLineWidth(0.9)
        c.line(x, yc, x + w, yc)
        link_label(c, x + w / 2, yc, "SS+2d", TASK_EDGE)
    elif kind == "weekend":
        c.setFillColor(WEEKEND_BG)
        c.setStrokeColor(GRID)
        c.rect(x, yc - 4, w, 8, stroke=1, fill=1)
    elif kind == "grid":
        c.setStrokeColor(GRID)
        c.setLineWidth(0.6)
        c.line(x, yc, x + w, yc)


def draw_footer(c: canvas.Canvas, footer_y: float, footer_h: float, left_rows: list[tuple[str, str]],
                legend: list[tuple[str, str]], key_line: str | None, page_no: int, page_total: int) -> None:
    """Footer: 4 evenly spaced rows. Left = metadata, right = legend (3 items per column)."""
    left_w, fs = 520, 7.6
    c.setStrokeColor(FRAME)
    c.setLineWidth(0.6)
    c.rect(MARGIN, footer_y, PAGE_W - 2 * MARGIN, footer_h, stroke=1, fill=0)
    c.line(MARGIN + left_w, footer_y, MARGIN + left_w, footer_y + footer_h)
    ys = [footer_y + footer_h * k / 8 for k in (7, 5, 3, 1)]

    def text(x, yc, s, font="Helvetica", size=fs, right=False):
        c.setFillColor(INK)
        c.setFont(font, size)
        (c.drawRightString if right else c.drawString)(x, yc - size * 0.34, s)

    label_w = max(stringWidth(lab, "Helvetica-Bold", fs) for lab, _ in left_rows)
    lx = MARGIN + 10
    vx = lx + label_w + 10
    for yc, (lab, val) in zip(ys, left_rows):
        text(lx, yc, lab, "Helvetica-Bold")
        text(vx, yc, fit_text(val, MARGIN + left_w - 10 - vx, "Helvetica", fs))

    x0, col_w = MARGIN + left_w + 20, 200
    for i, (kind, label) in enumerate(legend):
        col, row = divmod(i, 3)
        draw_swatch(c, kind, x0 + col * col_w, ys[row])
        text(x0 + col * col_w + 40, ys[row], label)

    right = PAGE_W - MARGIN - 10
    by = "BY ____________________"
    text(right, ys[3], by, "Helvetica-Bold", right=True)
    if key_line:
        avail = right - stringWidth(by, "Helvetica-Bold", fs) - 14 - x0
        text(x0, ys[3], fit_text(key_line, avail, "Helvetica", 6.8), size=6.8)

    c.setFont("Helvetica", 6.8)
    c.setFillColor(INK)
    c.drawCentredString(PAGE_W / 2, 31, f"Page {page_no} of {page_total}")


# --------------------------------------------------------------------------- #
# Gantt page
# --------------------------------------------------------------------------- #
@dataclass
class Row:
    kind: str  # "summary" | "task"
    id: str
    name: str
    note: str
    start: date
    finish: date
    duration: str
    preds: str
    slack: str
    critical: bool
    progress: float = 0.0
    task: Task | None = None


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def build_rows(tasks: list[Task], day1: date) -> list[Row]:
    phase_order: list[str] = []
    by_phase: dict[str, list[Task]] = {}
    for t in tasks:
        if t.phase not in by_phase:
            by_phase[t.phase] = []
            phase_order.append(t.phase)
        by_phase[t.phase].append(t)
    rows: list[Row] = []
    for phase in phase_order:
        group = by_phase[phase]
        s, f = min(t.start for t in group), max(t.finish for t in group)
        rows.append(Row("summary", group[0].phase_code, phase, "", s, f,
                        f"Days {(s - day1).days + 1}-{(f - day1).days + 1}", "", "",
                        any(t.critical for t in group)))
        for t in group:
            rows.append(Row("task", t.id, t.name, t.note, t.start, t.finish, plural(t.duration, "day"),
                            ", ".join(l.text() for l in t.links), plural(t.slack, "day"),
                            t.critical, t.progress, t))
    return rows


def gantt_metrics(project: dict[str, Any], tasks: list[Task]) -> dict[str, Any]:
    """Rows, register columns and timeline scale (shared by the Gantt page and the one-page layout)."""
    show_float = bool(project.get("layout", {}).get("show_float", False))
    first, last = min(t.start for t in tasks), max(t.finish for t in tasks)
    tl_start, tl_end = first - timedelta(days=1), last + timedelta(days=1)  # one spare day each side
    day_count = (tl_end - tl_start).days + 1
    rows = build_rows(tasks, first)

    # Register columns (widths adapt to the predecessor text).
    heads = ["ID", "Task Name", "Duration", "Start", "Finish", "Predecessors"]
    pred_w = max(62.0, max(stringWidth(r.preds, "Helvetica", 7.0) for r in rows) + 14)
    col_w = [30, 244, 54, 70, 70, pred_w]
    if show_float:
        heads.append("Float")
        col_w.append(46)
    left_x, left_w = MARGIN, sum(col_w)
    tl_x = left_x + left_w
    tl_w = PAGE_W - MARGIN - tl_x
    day_w = tl_w / day_count
    detail = day_w >= 14  # wide days: show weekday letter + date number on every day
    return {"first": first, "last": last, "tl_start": tl_start, "day_count": day_count, "rows": rows,
            "heads": heads, "col_w": col_w, "left_x": left_x, "left_w": left_w, "tl_x": tl_x, "tl_w": tl_w,
            "day_w": day_w, "detail": detail, "month_h": 19, "tick_h": 26 if detail else 19}


def draw_gantt_page(c: canvas.Canvas, project: dict[str, Any], tasks: list[Task], cal: WorkCalendar,
                    page_no: int, page_total: int, today: date,
                    block: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """One Gantt page. With `block` ({"header_top", "row_h"}) only the chart itself is drawn (no page
    frame, no footer) and its measurements are returned, for the one-page layout."""
    title = project.get("print_title") or project.get("title") or "Project Gantt Chart"
    layout = project.get("layout", {})
    show_labels = bool(layout.get("show_link_labels", False))
    shade_weekends = bool(project.get("calendar", {}).get("shade_weekends", True))
    show_float = bool(layout.get("show_float", False))
    if block is None:
        new_page(c, title)

    def shaded(d: date) -> bool:
        return (shade_weekends and d.weekday() >= 5) or not cal.is_working(d)

    g = gantt_metrics(project, tasks)
    first, last, tl_start, day_count, rows = g["first"], g["last"], g["tl_start"], g["day_count"], g["rows"]
    heads, col_w, left_x, left_w = g["heads"], g["col_w"], g["left_x"], g["left_w"]
    tl_x, tl_w, day_w, detail = g["tl_x"], g["tl_w"], g["day_w"], g["detail"]

    # ---- header (two tiers) ------------------------------------------------
    header_top = PAGE_H - 55 if block is None else block["header_top"]
    month_h, tick_h = g["month_h"], g["tick_h"]
    header_bottom = header_top - month_h - tick_h
    c.setFillColor(HEADER_BG)
    c.rect(left_x, header_bottom, left_w, month_h + tick_h, stroke=0, fill=1)
    c.rect(tl_x, header_top - month_h, tl_w, month_h, stroke=0, fill=1)

    for off in range(day_count):  # day tier
        d = tl_start + timedelta(days=off)
        x = tl_x + off * day_w
        if shaded(d):
            c.setFillColor(WEEKEND_BG)
            c.rect(x, header_bottom, day_w, tick_h, stroke=0, fill=1)
        c.setStrokeColor(GRID)
        c.setLineWidth(0.25)
        c.line(x, header_bottom, x, header_bottom + tick_h)
        c.setFillColor(INK)
        if detail:
            c.setFont("Helvetica", 5.6)
            c.drawCentredString(x + day_w / 2, header_bottom + tick_h - 9, "MTWTFSS"[d.weekday()])
            c.setFont("Helvetica", 6.6)
            c.drawCentredString(x + day_w / 2, header_bottom + 5, str(d.day))
        elif d.weekday() == 0:
            c.setFont("Helvetica", 6.2)
            c.drawCentredString(x + day_w / 2, header_bottom + tick_h / 2 - 2.1, str(d.day))

    groups: OrderedDict[tuple[int, int], list[int]] = OrderedDict()
    for off in range(day_count):
        d = tl_start + timedelta(days=off)
        groups.setdefault((d.year, d.month), []).append(off)
    spill_prev = False
    for gi, ((year, month), offs) in enumerate(groups.items()):  # month tier
        x, w = tl_x + offs[0] * day_w, len(offs) * day_w
        full, short = date(year, month, 1).strftime("%B %Y"), date(year, month, 1).strftime("%b %Y")
        label, mode = short, ("right" if gi == len(groups) - 1 and gi > 0 else "left")
        for cand in (full, short):
            if stringWidth(cand, "Helvetica-Bold", 7.4) + 8 <= w:
                label, mode = cand, "center"
                break
        c.setStrokeColor(GRID)
        c.setLineWidth(0.4)
        if not spill_prev and mode != "right":
            c.line(x, header_top, x, header_top - month_h)
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 7.4)
        y = header_top - month_h / 2 - 7.4 * 0.34
        if mode == "center":
            c.drawCentredString(x + w / 2, y, label)
        elif mode == "left":
            c.drawString(x + 3, y, label)
        else:
            c.drawRightString(tl_x + tl_w - 3, y, label)
        spill_prev = mode == "left"
    c.setStrokeColor(GRID)
    c.line(tl_x, header_top - month_h, PAGE_W - MARGIN, header_top - month_h)

    xh = left_x
    for i, label in enumerate(heads):
        cell_text(c, label, xh, header_bottom + (month_h + tick_h) / 2, col_w[i], font="Helvetica-Bold", size=7.8)
        xh += col_w[i]

    # ---- rows ----------------------------------------------------------------
    footer_y, footer_h = 39, 84
    rows_top = header_bottom
    if block is None:
        row_h = min(float(layout.get("row_height", 28)), (rows_top - (footer_y + footer_h)) / len(rows))
        if row_h < 16:
            print(f"Warning: {len(rows)} rows on one page; rows squeezed to {row_h:.1f} pt.", file=sys.stderr)
    else:
        row_h = block["row_h"]
    bar_h = min(10.2, row_h * 0.4)
    ends: dict[str, tuple[float, float, float, float]] = {}  # id -> (x_start, x_end, y_mid, y_bottom)
    row_index: dict[str, int] = {}                            # task id -> row number
    row_bars: dict[int, tuple[float, float]] = {}             # row number -> (bar x0, bar x1)
    y_top = rows_top

    for ri, row in enumerate(rows):
        y_bottom = y_top - row_h
        y_mid = (y_top + y_bottom) / 2
        summary = row.kind == "summary"
        c.setFillColor(SUMMARY_BG if summary else colors.white)
        c.rect(left_x, y_bottom, PAGE_W - 2 * MARGIN, row_h, stroke=0, fill=1)

        vals = [row.id, row.name, row.duration, row.start.strftime("%a %d/%m/%y"),
                row.finish.strftime("%a %d/%m/%y"), row.preds] + ([row.slack] if show_float else [])
        x = left_x
        for i, val in enumerate(vals):
            if i == 1 and not summary:
                task_name_note(c, row.name, row.note, x, y_bottom, col_w[i], row_h)
            else:
                cell_text(c, val, x, y_mid, col_w[i], font="Helvetica-Bold" if summary else "Helvetica",
                          size=7.4 if i == 1 else 7.0)
            x += col_w[i]

        for off in range(day_count):  # weekend shading + daily grid
            d = tl_start + timedelta(days=off)
            xx = tl_x + off * day_w
            if shaded(d):
                c.setFillColor(WEEKEND_BG)
                c.rect(xx, y_bottom, day_w, row_h, stroke=0, fill=1)
            c.setStrokeColor(GRID)
            c.setLineWidth(0.22)
            c.line(xx, y_bottom, xx, y_top)
        c.setStrokeColor(GRID)
        c.setLineWidth(0.4)
        c.line(left_x, y_bottom, PAGE_W - MARGIN, y_bottom)

        x0 = tl_x + (row.start - tl_start).days * day_w
        x1 = tl_x + ((row.finish - tl_start).days + 1) * day_w
        if summary:
            cap = bar_h * 0.4
            c.setStrokeColor(INK)
            c.setLineWidth(1.6)
            c.line(x0 + 1, y_mid, x1 - 1, y_mid)
            c.line(x0 + 1, y_mid - cap, x0 + 1, y_mid + cap)
            c.line(x1 - 1, y_mid - cap, x1 - 1, y_mid + cap)
        else:
            fill, edge = (CRIT_FILL, CRIT_EDGE) if row.critical else (TASK_FILL, TASK_EDGE)
            bw = max(2.0, x1 - x0 - 2)
            c.setFillColor(fill)
            c.setStrokeColor(edge)
            c.setLineWidth(0.8 if row.critical else 0.4)
            c.rect(x0 + 1, y_mid - bar_h / 2, bw, bar_h, stroke=1, fill=1)
            if row.progress > 0:
                c.setFillColor(edge)
                c.rect(x0 + 1, y_mid - bar_h / 2, bw * min(row.progress, 100) / 100, bar_h, stroke=0, fill=1)
            ends[row.id] = (x0 + 1, x1 - 1, y_mid, y_bottom)
            row_index[row.id] = ri
            row_bars[ri] = (x0 + 1, x1 - 1)
        y_top = y_bottom

    rows_bottom = y_top
    c.setStrokeColor(FRAME)
    c.setLineWidth(0.55)
    c.rect(left_x, rows_bottom, PAGE_W - 2 * MARGIN, header_top - rows_bottom, stroke=1, fill=0)
    xd = left_x
    for w in col_w:
        xd += w
        c.line(xd, rows_bottom, xd, header_top)
    c.line(left_x, header_bottom, PAGE_W - MARGIN, header_bottom)

    # ---- dependency arrows (clipped to the chart area, never over the register) ----
    by_id = {t.id: t for t in tasks}
    jobs = []
    for t in tasks:
        for l in t.links:
            p = by_id[l.pred]
            jobs.append((l, p, t, p.critical and t.critical and is_driving(l, p, t)))
    c.saveState()
    clip = c.beginPath()
    clip.rect(tl_x, rows_bottom, tl_w, rows_top - rows_bottom)
    c.clipPath(clip, stroke=0, fill=0)
    for crit_pass in (False, True):  # red arrows last so they sit on top
        for l, p, t, crit in jobs:
            if crit != crit_pass:
                continue
            px0, px1, py, _ = ends[p.id]
            tx0, tx1, ty, _ = ends[t.id]
            sx = px1 if l.kind in ("FS", "FF") else px0
            tx = tx0 if l.kind in ("FS", "SS") else tx1
            lo, hi = sorted((row_index[p.id], row_index[t.id]))
            between = [row_bars[k] for k in range(lo + 1, hi) if k in row_bars]
            pts, head, lab = route_link(l.kind, sx, py, tx, ty, row_h, between)
            col = CRIT_EDGE if crit else TASK_EDGE
            pts[-1] = (tx - 4 * head, ty)
            c.setStrokeColor(col)
            c.setFillColor(col)
            c.setLineWidth(1.0 if crit else 0.85)
            path = c.beginPath()
            path.moveTo(*pts[0])
            for pt in pts[1:]:
                path.lineTo(*pt)
            c.drawPath(path, stroke=1, fill=0)
            arrow_head(c, tx, ty, head)
            if show_labels and l.label():
                link_label(c, lab[0], lab[1], l.label(), col)
    c.restoreState()

    # ---- footer ----------------------------------------------------------------
    cal_days = (last - first).days + 1
    work_days = max(t.ef for t in tasks) + 1
    if block is not None:  # one-page layout draws its own shared footer
        return {"rows_bottom": rows_bottom, "left_w": left_w, "first": first, "last": last, "cal_days": cal_days,
                "work_days": work_days, "show_labels": show_labels, "weekend_working": {5, 6} <= cal.working_days}
    legend = [("task", "Task"), ("critical", "Critical task"), ("summary", "Summary"),
              ("dep", "Dependency"), ("critdep", "Critical dependency")]
    if show_labels:
        legend.append(("linklabel", "Link label (type, lag/lead)"))
    weekend_working = {5, 6} <= cal.working_days
    legend.append(("weekend", "Weekend (counted as work time)" if weekend_working else "Weekend / non-working day"))
    legend.append(("grid", "Calendar-day grid"))
    key = ("FS finish-to-start | SS start-to-start | FF finish-to-finish | SF start-to-finish | "
           "+n lag, -n lead (working days)") if show_labels else None
    draw_footer(c, footer_y, footer_h, [
        ("Project:", title),
        ("Date:", today.strftime("%a %d/%m/%y")),
        ("Schedule period:", f"{first.strftime('%a %d/%m/%y')} – {last.strftime('%a %d/%m/%y')}"
                             f"  ({cal_days} calendar days, {work_days} working days)"),
        ("Critical path:", critical_path_text(tasks)),
    ], legend, key, page_no, page_total)


# --------------------------------------------------------------------------- #
# Life-cycle page (month level, no dates)
# --------------------------------------------------------------------------- #
def month_name(base: date | None, i: int, relative: bool) -> str:
    if relative or base is None:
        return f"Month {i}"
    idx = base.month - 1 + i - 1
    return date(base.year + idx // 12, idx % 12 + 1, 1).strftime("%b %Y")


def build_lifecycle(source: dict[str, Any], tasks: list[Task]) -> dict[str, Any]:
    lc = source.get("lifecycle")
    if not lc:
        raise ScheduleError("No 'lifecycle' block in the JSON (needed for --mode lifecycle / both)")
    relative = lc.get("month_labels") == "relative"
    base: date | None = None
    if lc.get("start_month"):
        try:
            y, m = str(lc["start_month"]).split("-")
            base = date(int(y), int(m), 1)
        except ValueError:
            raise ScheduleError(f"lifecycle.start_month '{lc['start_month']}' must be YYYY-MM") from None
    elif tasks:
        f = min(t.start for t in tasks)
        base = date(f.year, f.month, 1)
    by_id = {t.id: t for t in tasks}
    resolved: dict[str, dict[str, Any]] = {}
    sections, n = [], 0
    for sec in lc.get("sections", []):
        items = []
        for it in sec.get("items", []):
            n += 1
            refs = it.get("tasks") or ([t.id for t in tasks if t.phase_code == it["phase_code"]]
                                       if it.get("phase_code") else None)
            critical = False
            if refs:
                if base is None:
                    raise ScheduleError("Life-cycle items built from tasks need tasks or lifecycle.start_month")
                try:
                    ts = [by_id[r] for r in refs]
                except KeyError as e:
                    raise ScheduleError(f"Life-cycle item '{it.get('name')}' refers to unknown task {e}") from None
                mi = lambda d: (d.year - base.year) * 12 + d.month - base.month + 1  # noqa: E731
                start = mi(min(t.start for t in ts))
                months = mi(max(t.finish for t in ts)) - start + 1
                critical = any(t.critical for t in ts) and bool(lc.get("show_critical", False))
            else:
                if "months" not in it:
                    raise ScheduleError(f"Life-cycle item '{it.get('name')}' needs 'months' (or tasks/phase_code)")
                months = int(it["months"])
                if "start_after" in it:
                    if it["start_after"] not in resolved:
                        raise ScheduleError(f"start_after '{it['start_after']}' must name an earlier item id")
                    ref = resolved[it["start_after"]]
                    start = ref["start"] + ref["months"]
                else:
                    start = int(it["start"])
            if start < 1 or months < 1:
                raise ScheduleError(f"Life-cycle item '{it.get('name')}': start and months must be >= 1")
            item = {"id": str(it.get("id", f"#{n}")), "no": n, "name": str(it.get("name", "")),
                    "start": start, "months": months, "critical": critical, "style": sec.get("style", "activity")}
            resolved[item["id"]] = item
            items.append(item)
        sections.append({"name": str(sec.get("name", "")), "style": sec.get("style", "activity"), "items": items})
    all_items = [i for s in sections for i in s["items"]]
    if not all_items:
        raise ScheduleError("lifecycle.sections has no items")
    total = max(max(i["start"] + i["months"] - 1 for i in all_items), int(lc.get("total_months", 0)))
    return {"title": lc.get("title"), "base": base, "relative": relative or base is None,
            "sections": sections, "total": total}


def draw_lifecycle_page(c: canvas.Canvas, project: dict[str, Any], lc: dict[str, Any],
                        page_no: int, page_total: int, today: date,
                        block: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Life-cycle page. With `block` ({"header_top", "row_h", "left_w"}) only the chart is drawn (no page
    frame, no footer), register width matched to the Gantt above it, and its measurements are returned."""
    base, rel, total = lc["base"], lc["relative"], lc["total"]
    ptitle = project.get("print_title") or project.get("title") or "Project"
    title = lc["title"] or f"{ptitle} - Project Life Cycle"
    if block is None:
        new_page(c, title)

    heads, col_w = ["No.", "Activity", "Duration", "Period"], [34, 262, 70, 160]
    if block is not None:
        col_w[1] = block["left_w"] - (34 + 70 + 160)  # same register width as the Gantt => aligned timelines
    left_x, left_w = MARGIN, sum(col_w)
    tl_x = left_x + left_w
    tl_w = PAGE_W - MARGIN - tl_x
    mw = tl_w / total

    header_top = PAGE_H - 55 if block is None else block["header_top"]
    month_h, tick_h = 19, 19
    header_bottom = header_top - month_h - tick_h
    c.setFillColor(HEADER_BG)
    c.rect(left_x, header_bottom, left_w, month_h + tick_h, stroke=0, fill=1)
    c.rect(tl_x, header_bottom, tl_w, month_h + tick_h, stroke=0, fill=1)

    # tier 1: years (or "Project month"); tier 2: month names
    tops: list[tuple[str, int, int]] = []
    for i in range(1, total + 1):
        label = "Project month" if rel else month_name(base, i, False).split()[1]
        if tops and tops[-1][0] == label:
            tops[-1] = (label, tops[-1][1], i)
        else:
            tops.append((label, i, i))
    c.setFillColor(INK)
    for label, a, b in tops:
        x = tl_x + (a - 1) * mw
        c.setStrokeColor(FRAME)
        c.setLineWidth(0.6)
        c.line(x, header_top, x, header_bottom)
        c.setFont("Helvetica-Bold", 7.6)
        c.drawCentredString(x + (b - a + 1) * mw / 2, header_top - month_h / 2 - 2.6, label)
    c.setStrokeColor(GRID)
    c.setLineWidth(0.4)
    c.line(tl_x, header_top - month_h, PAGE_W - MARGIN, header_top - month_h)
    for i in range(1, total + 1):
        x = tl_x + (i - 1) * mw
        c.setStrokeColor(GRID)
        c.line(x, header_bottom, x, header_bottom + tick_h)
        label = str(i) if rel else month_name(base, i, False).split()[0]
        c.setFillColor(INK)
        c.setFont("Helvetica", 7.0)
        c.drawCentredString(x + mw / 2, header_bottom + tick_h / 2 - 2.4, label)
    xh = left_x
    for i, label in enumerate(heads):
        cell_text(c, label, xh, header_bottom + (month_h + tick_h) / 2, col_w[i], font="Helvetica-Bold", size=7.8)
        xh += col_w[i]

    def period(a: int, months: int) -> str:
        b = a + months - 1
        if rel:
            return f"Month {a}" if months == 1 else f"Month {a} - {b}"
        return month_name(base, a, False) if months == 1 else f"{month_name(base, a, False)} – {month_name(base, b, False)}"

    rows = []
    for s in lc["sections"]:
        if not s["items"]:
            continue
        a = min(i["start"] for i in s["items"])
        b = max(i["start"] + i["months"] - 1 for i in s["items"])
        rows.append(("section", {"name": s["name"], "start": a, "months": b - a + 1}))
        rows.extend(("item", i) for i in s["items"])

    footer_y, footer_h = 39, 84
    rows_top = header_bottom
    row_h = min(28.0, (rows_top - (footer_y + footer_h)) / len(rows)) if block is None else block["row_h"]
    bar_h = min(12.0, row_h * 0.42)
    y_top = rows_top
    for kind, r in rows:
        y_bottom = y_top - row_h
        y_mid = (y_top + y_bottom) / 2
        sec = kind == "section"
        c.setFillColor(SUMMARY_BG if sec else colors.white)
        c.rect(left_x, y_bottom, PAGE_W - 2 * MARGIN, row_h, stroke=0, fill=1)
        vals = ["", r["name"], plural(r["months"], "month"), period(r["start"], r["months"])] if sec else \
               [str(r["no"]), r["name"], plural(r["months"], "month"), period(r["start"], r["months"])]
        x = left_x
        for i, v in enumerate(vals):
            cell_text(c, v, x, y_mid, col_w[i], font="Helvetica-Bold" if sec else "Helvetica", size=7.6)
            x += col_w[i]
        for i in range(total + 1):
            c.setStrokeColor(GRID)
            c.setLineWidth(0.4)
            c.line(tl_x + i * mw, y_bottom, tl_x + i * mw, y_top)
        c.setLineWidth(0.4)
        c.line(left_x, y_bottom, PAGE_W - MARGIN, y_bottom)
        x0 = tl_x + (r["start"] - 1) * mw
        w = r["months"] * mw
        if sec:
            c.setStrokeColor(INK)
            c.setLineWidth(1.6)
            c.line(x0 + 3, y_mid, x0 + w - 3, y_mid)
            c.line(x0 + 3, y_mid - bar_h * 0.4, x0 + 3, y_mid + bar_h * 0.4)
            c.line(x0 + w - 3, y_mid - bar_h * 0.4, x0 + w - 3, y_mid + bar_h * 0.4)
        else:
            fill, edge = (CRIT_FILL, CRIT_EDGE) if r["critical"] else \
                         (POST_FILL, POST_EDGE) if r["style"] == "post" else (TASK_FILL, TASK_EDGE)
            c.setFillColor(fill)
            c.setStrokeColor(edge)
            c.setLineWidth(0.8 if r["critical"] else 0.5)
            c.rect(x0 + 3, y_mid - bar_h / 2, w - 6, bar_h, stroke=1, fill=1)
            label = plural(r["months"], "month")
            if stringWidth(label, "Helvetica", 6.6) + 6 <= w - 6:
                c.setFillColor(INK)
                c.setFont("Helvetica", 6.6)
                c.drawCentredString(x0 + w / 2, y_mid - 2.2, label)
        y_top = y_bottom

    rows_bottom = y_top
    c.setStrokeColor(FRAME)
    c.setLineWidth(0.55)
    c.rect(left_x, rows_bottom, PAGE_W - 2 * MARGIN, header_top - rows_bottom, stroke=1, fill=0)
    xd = left_x
    for w in col_w:
        xd += w
        c.line(xd, rows_bottom, xd, header_top)
    c.line(left_x, header_bottom, PAGE_W - MARGIN, header_bottom)

    if block is not None:  # one-page layout draws its own shared footer
        return {"rows_bottom": rows_bottom, "span": period(1, total), "title": title}
    items = [i for s in lc["sections"] for i in s["items"]]
    legend = [("task", "Implementation activity")]
    if any(i["critical"] for i in items):
        legend.append(("critical", "Critical (has critical-path tasks)"))
    if any(i["style"] == "post" for i in items):
        legend.append(("post", "Post-completion period"))
    legend += [("summary", "Section span"), ("grid", "Month grid")]
    draw_footer(c, footer_y, footer_h, [
        ("Project:", ptitle),
        ("Date:", today.strftime("%a %d/%m/%y")),
        ("Life-cycle period:", f"{period(1, total)}  ({plural(total, 'month')})"),
        ("Basis:", "Month-level view; activities are shown to the nearest whole month, no calendar dates implied"),
    ], legend, None, page_no, page_total)


# --------------------------------------------------------------------------- #
# One-page layout: Gantt on top, life cycle underneath, one shared footer and legend
# --------------------------------------------------------------------------- #
def section_heading(c: canvas.Canvas, text: str, y_top: float, band_h: float) -> None:
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 8.6)
    c.drawString(MARGIN + 8, y_top - band_h / 2 - 8.6 * 0.34,
                 fit_text(text, PAGE_W - 2 * MARGIN - 20, "Helvetica-Bold", 8.6))


def draw_footer_combined(c: canvas.Canvas, footer_y: float, footer_h: float, left_rows: list[tuple[str, str]],
                         legend: list[tuple[str, str]], note: str, page_no: int, page_total: int) -> None:
    """Footer for the one-page layout: 5 metadata rows at left, titled 3-column legend at right."""
    left_w, fs = 520, 7.6
    c.setStrokeColor(FRAME)
    c.setLineWidth(0.6)
    c.rect(MARGIN, footer_y, PAGE_W - 2 * MARGIN, footer_h, stroke=1, fill=0)
    c.line(MARGIN + left_w, footer_y, MARGIN + left_w, footer_y + footer_h)

    def text(x, yc, s, font="Helvetica", size=fs):
        c.setFillColor(INK)
        c.setFont(font, size)
        c.drawString(x, yc - size * 0.34, s)

    label_w = max(stringWidth(lab, "Helvetica-Bold", fs) for lab, _ in left_rows)
    lx = MARGIN + 10
    vx = lx + label_w + 10
    for k, (lab, val) in zip((9, 7, 5, 3, 1), left_rows):
        yc = footer_y + footer_h * k / 10
        text(lx, yc, lab, "Helvetica-Bold")
        text(vx, yc, fit_text(val, MARGIN + left_w - 10 - vx, "Helvetica", fs))

    x0 = MARGIN + left_w + 18
    text(x0, footer_y + footer_h - 14, "COMBINED LEGEND", "Helvetica-Bold", 8.2)
    leg_ys = [footer_y + footer_h * f for f in (0.66, 0.46, 0.26)]
    for i, (kind, label) in enumerate(legend):
        col, row = divmod(i, 3)
        draw_swatch(c, kind, x0 + col * 200, leg_ys[row])
        text(x0 + col * 200 + 40, leg_ys[row], label)
    text(x0, footer_y + 9, fit_text(note, PAGE_W - MARGIN - 10 - x0, "Helvetica", 6.8), size=6.8)
    c.setFont("Helvetica", 6.8)
    c.setFillColor(INK)
    c.drawCentredString(PAGE_W / 2, 31, f"Page {page_no} of {page_total}")


def draw_combined_page(c: canvas.Canvas, project: dict[str, Any], tasks: list[Task], cal: WorkCalendar,
                       lc: dict[str, Any], page_no: int, page_total: int, today: date) -> None:
    """Both charts on one page. Uses the same drawing code as the separate pages."""
    title = project.get("print_title") or project.get("title") or "Project Gantt Chart"
    new_page(c, title)
    g = gantt_metrics(project, tasks)
    n_life = sum(len(s["items"]) + 1 for s in lc["sections"] if s["items"])
    top, sub_g, sub_l, life_hdr = PAGE_H - 55, 22, 28, 38
    footer_y, footer_h = 39, 98
    fixed = sub_g + g["month_h"] + g["tick_h"] + sub_l + life_hdr
    row_h = min(float(project.get("layout", {}).get("row_height", 28)),
                (top - (footer_y + footer_h) - fixed) / (len(g["rows"]) + n_life))
    if row_h < 16:
        print(f"Warning: {len(g['rows']) + n_life} rows on one page; rows squeezed to {row_h:.1f} pt.", file=sys.stderr)

    section_heading(c, project.get("gantt_heading", "PROJECT GANTT CHART"), top, sub_g)
    gi = draw_gantt_page(c, project, tasks, cal, page_no, page_total, today,
                         {"header_top": top - sub_g, "row_h": row_h})
    life_title = lc["title"] or f"{title} - Project Life Cycle"
    section_heading(c, life_title, gi["rows_bottom"], sub_l)
    li = draw_lifecycle_page(c, project, lc, page_no, page_total, today,
                             {"header_top": gi["rows_bottom"] - sub_l, "row_h": row_h, "left_w": gi["left_w"]})

    legend = [("task", "Task / implementation activity"), ("critical", "Critical task / activity"),
              ("summary", "Phase / section span"), ("dep", "Dependency"), ("critdep", "Critical dependency")]
    if gi["show_labels"]:
        legend.append(("linklabel", "Link label (type, lag/lead)"))
    legend += [("weekend", "Weekend / non-working (shaded)"), ("grid", "Day / month grid")]
    if any(i["style"] == "post" for s in lc["sections"] for i in s["items"]):
        legend.append(("post", "DLP / post-completion"))
    note = ("FS finish-to-start | SS start-to-start | FF finish-to-finish | SF start-to-finish | "
            "+n lag, -n lead (working days)") if gi["show_labels"] else \
        "Gantt: working-day schedule. Life cycle / DLP: whole-month view."
    draw_footer_combined(c, footer_y, footer_h, [
        ("Project:", title),
        ("Date:", today.strftime("%a %d/%m/%y")),
        ("Schedule:", f"{gi['first']:%d/%m/%y} - {gi['last']:%d/%m/%y}  "
                      f"({gi['cal_days']} calendar / {gi['work_days']} working days)"),
        ("Life cycle / DLP:", li["span"]),
        ("Critical path:", critical_path_text(tasks)),
    ], legend, note, page_no, page_total)


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def print_table(tasks: list[Task]) -> None:
    print(f"{'ID':<6}{'Start':<12}{'Finish':<12}{'Days':>5}{'Float':>7}  Critical  Predecessors")
    for t in tasks:
        print(f"{t.id:<6}{t.start:%a %d/%m/%y}  {t.finish:%a %d/%m/%y}{t.duration:>5}{t.slack:>7}  "
              f"{'YES' if t.critical else '-':<8}  {', '.join(l.text() for l in t.links)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, required=True, help="Project JSON")
    parser.add_argument("--output", type=Path, help="PDF path (default: beside the JSON)")
    parser.add_argument("--mode", choices=["gantt", "lifecycle", "both", "combined"], default="both",
                        help="both = 2 pages (default); combined = Gantt + life cycle on ONE page")
    parser.add_argument("--table", action="store_true", help="Print the computed schedule")
    args = parser.parse_args()
    try:
        with args.input.open("r", encoding="utf-8") as fh:
            source = json.load(fh)
        project = source.get("project", {})
        apply_theme(project.get("theme", "classic"))
        tasks = load_tasks(source)
        need_tasks = args.mode != "lifecycle" or any(
            i.get("tasks") or i.get("phase_code")
            for s in source.get("lifecycle", {}).get("sections", []) for i in s.get("items", []))
        if need_tasks and not tasks:
            raise ScheduleError("No tasks found in the JSON")
        cal = schedule(project, tasks) if tasks else None
        pages = {"gantt": ["gantt"], "lifecycle": ["lifecycle"], "both": ["gantt", "lifecycle"],
                 "combined": ["combined"]}[args.mode]
        if args.mode in ("both", "combined") and not source.get("lifecycle"):
            print("Note: no 'lifecycle' block in the JSON, so only the Gantt page was made.")
            pages = ["gantt"]
        lifecycle = build_lifecycle(source, tasks) if ("lifecycle" in pages or "combined" in pages) else None
    except (ScheduleError, OSError, json.JSONDecodeError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    suffix = {"gantt": "_gantt", "lifecycle": "_lifecycle", "both": "", "combined": "_combined"}[args.mode]
    out = args.output or args.input.with_name(args.input.stem + suffix + ".pdf")
    c = canvas.Canvas(str(out), pagesize=landscape(A3), pageCompression=1)
    c.setTitle(project.get("print_title") or project.get("title") or "Project programme")
    c.setAuthor("Project schedule")
    today = date.today()
    for n, page in enumerate(pages, start=1):
        if page == "gantt":
            draw_gantt_page(c, project, tasks, cal, n, len(pages), today)
        elif page == "combined":
            draw_combined_page(c, project, tasks, cal, lifecycle, n, len(pages), today)
        else:
            draw_lifecycle_page(c, project, lifecycle, n, len(pages), today)
        c.showPage()
    c.save()

    if args.table and tasks:
        print_table(tasks)
    if tasks:
        print(f"Critical path: {critical_path_text(tasks)}")
    print(f"Created: {out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())