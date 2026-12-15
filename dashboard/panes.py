"""Panes: each draws one thing inside the curses window it is given."""

import curses
import os
import time

from .departures import catch_status

# Colour pair numbers, set up in __main__.py
WARNING, PROBLEM, GOOD = 1, 2, 3


# The plain Linux console has at most 512 characters, and these aren't among them. wttr's arrow
# shows where the wind blows to, a compass point where it comes from: ↙ is a north-east wind.
CONSOLE_TEXT = str.maketrans({"↙": "NE", "↖": "SE", "↗": "SW", "↘": "NW", "⚡": "z"})


def put(win, y, x, text, attr=0):
    """Write text, cut off at the window's edge instead of raising an error."""
    height, width = win.getmaxyx()
    if 0 <= y < height and 0 <= x < width:
        try:
            win.addnstr(y, x, text, width - x, attr)
        except curses.error:
            pass  # curses complains after filling the bottom right corner, but it's drawn


def clock(timestamp):
    return time.strftime("%H:%M", time.localtime(timestamp))


def heading(win, text, place):
    put(win, 0, 1, text, curses.A_BOLD)
    put(win, 0, 1 + len(text) + 2, place)


def draw_now(win, data, config, now):
    heading(win, "NOW (wttr)", config["wttr"].get("label", config["wttr"]["place"]))
    for i, line in enumerate(data["lines"]):
        if os.environ.get("TERM") == "linux":
            line = line.translate(CONSOLE_TEXT)
        put(win, 1 + i, 1, line)


def draw_forecast(win, data, config, now):
    heading(win, "FORECAST (FMI)", config["fmi"].get("label", config["fmi"]["latlon"]))
    steps = [step for step in data if step["time"] > now]
    column, unit_width = 5, 6
    steps = steps[:max(0, (win.getmaxyx()[1] - 1 - unit_width) // column)]

    def row(y, unit, cells, attr=0):
        put(win, y, 1, "".join(f"{cell:>{column - 1}} " for cell in cells) + " " + unit, attr)

    def number(value, decimals=0):
        # + 0 turns "-0" into "0"
        return "-" if value is None else f"{round(value, decimals) + 0:.{decimals}f}"

    row(1, "", [time.strftime("%H", time.localtime(s["time"])) for s in steps], curses.A_BOLD)
    row(2, "°C", [number(s.get("temp")) for s in steps])
    row(3, "m/s", [number(s.get("wind")) for s in steps])
    row(4, "mm/h", [number(s.get("rain"), 1) for s in steps])


def draw_departures(win, data, config, now):
    height, width = win.getmaxyx()
    settings = {stop["id"]: stop for stop in config["hsl"]["stops"]}
    # Share the rows evenly: a heading per stop and an empty row between stops
    rows = max(1, (height - len(data) * 2 + 1) // max(1, len(data)))
    y = 0
    for stop in data:
        mine = settings.get(stop["id"], {})
        put(win, y, 1, mine.get("label", stop["name"]), curses.A_BOLD)
        y += 1
        walk = mine.get("walk_minutes", 0)
        coming = [d for d in stop["departures"] if d["departs_at"] >= now]
        if not coming:
            put(win, y, 2, "no departures")
        for i, d in enumerate(coming[:min(rows, mine.get("show", 6))]):
            status = catch_status(d["departs_at"], now, walk)
            # Bold, because the plain console shows normal yellow as brown
            attr = {"missed": curses.A_DIM,
                    "hurry": curses.color_pair(WARNING) | curses.A_BOLD}.get(status, 0)
            minutes = int((d["departs_at"] - now) // 60)
            # ~ marks a timetable time: the vehicle isn't reporting its position yet
            right = f"{minutes:>4} min  {clock(d['departs_at'])}{' ' if d['realtime'] else '~'}"
            if d["delay"] >= 120:
                # The time shown already includes the delay
                right = f"+{d['delay'] // 60} {right}"
            if d["cancelled"]:
                right, attr = "cancelled ", curses.color_pair(PROBLEM)
            put(win, y + i, 2, f"{d['line']:<4}", attr or curses.A_BOLD)  # dim and bold don't mix
            put(win, y + i, 7, d["headsign"][:max(0, width - 8 - len(right) - 1)], attr)
            put(win, y + i, width - len(right), right, attr)
        y += max(1, min(rows, mine.get("show", 6), len(coming))) + 1


def draw_homelab(win, data, config, now):
    height, width = win.getmaxyx()
    down = [c for c in data if not c["ok"]]
    put(win, 0, 1, "HOMELAB", curses.A_BOLD)
    if down:
        put(win, 0, 10, f"{len(down)} of {len(data)} down", curses.color_pair(PROBLEM) | curses.A_BOLD)
    else:
        put(win, 0, 10, f"all {len(data)} up", curses.color_pair(GOOD))
    # Down first, so they stay visible when the pane is too short for all of them
    shown = sorted(data, key=lambda c: c["ok"])[:height - 1]
    if len(shown) < len(data):
        shown[-1] = None  # make room for a note instead of hiding things silently
    for y, c in enumerate(shown, start=1):
        if c is None:
            put(win, y, 2, f"... {len(data) - y + 1} more", curses.A_DIM)
            break
        if c["ok"]:
            put(win, y, 2, "up", curses.color_pair(GOOD))
            right, attr = f"{c['ms']} ms", 0
        else:
            # Bold red: the plain console's normal red is hard to read on black
            put(win, y, 2, "DOWN", curses.color_pair(PROBLEM) | curses.A_BOLD)
            right, attr = c["error"], curses.color_pair(PROBLEM)
        put(win, y, 8, c["label"], curses.A_BOLD)
        right = right[:max(0, width - 8 - len(c["label"]) - 3)]
        put(win, y, width - len(right) - 1, right, attr)


# name: (source, rows needed, draw function)
PANES = {
    "now": ("wttr", 6, draw_now),
    "forecast": ("fmi", 5, draw_forecast),
    "departures": ("hsl", 9, draw_departures),
    "homelab": ("checks", 3, draw_homelab),
}
