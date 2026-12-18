"""Panes: each draws one thing inside the curses window it is given."""

import calendar
import curses
import os
import re
import textwrap
import time
from datetime import datetime, timedelta

from .departures import catch_status
from .events import by_day, end_of_next_month, has_ended, is_on, when

# Colour pair numbers, set up in __main__.py
WARNING, PROBLEM, GOOD = 1, 2, 3


# The plain Linux console has at most 512 characters, and these aren't among them. wttr's arrow
# shows where the wind blows to, a compass point where it comes from: ↙ is a north-east wind.
CONSOLE_TEXT = str.maketrans({"↙": "NE", "↖": "SE", "↗": "SW", "↘": "NW", "⚡": "z"})

# Symbols and emoji, the invisible characters that join them, and the space after them
EMOJI = re.compile("[\u2600-\u27bf\u2b00-\u2bff\ufe0e\ufe0f\u200d\U0001f000-\U0001faff]+ *")

# Invisible characters that change the emoji before them (style, joining, skin tone). curses and
# the terminal disagree on how wide the result is, which shifts the rest of the line.
EMOJI_MODIFIERS = re.compile("[\ufe0e\ufe0f\u200d\U0001f3fb-\U0001f3ff]")


def without_emoji(text):
    """The text without emoji, or unchanged if nothing else would be left."""
    return EMOJI.sub("", text).strip() or text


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


def draw_now(win, data, config, now, view):
    heading(win, "NOW (wttr)", config["wttr"].get("label", config["wttr"]["place"]))
    for i, line in enumerate(data["lines"]):
        if os.environ.get("TERM") == "linux":
            line = line.translate(CONSOLE_TEXT)
        put(win, 1 + i, 1, line)


def draw_forecast(win, data, config, now, view):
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


def draw_departures(win, data, config, now, view):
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


def draw_homelab(win, data, config, now, view):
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


def title_of(event):
    if os.environ.get("TERM") == "linux":
        return without_emoji(event["title"])
    return EMOJI_MODIFIERS.sub("", event["title"])


def event_line(event, day, label_width):
    """("09:00-10:30 J Dentist", attr). label_width 0: only one calendar, so no label."""
    label = f"{event['calendar']:<{label_width}}   " if label_width else ""
    return f"{when(event, day):<11} {label}{title_of(event)}"


def event_attr(event, now):
    if is_on(event, now):
        return curses.color_pair(GOOD) | curses.A_BOLD
    if has_ended(event, now):
        return curses.A_DIM
    return 0


def label_width(config):
    calendars = config["calendar"]["calendars"]
    return max(len(c.get("label", "")) for c in calendars) if len(calendars) > 1 else 0


def holiday_labels(config):
    return {c.get("label", "") for c in config["calendar"]["calendars"] if c.get("holidays")}


def day_name(day, today):
    extra = {0: "  today", 1: "  tomorrow"}.get((day - today).days, "")
    return day.strftime("%a %d %b") + extra


def draw_calendar(win, data, config, now, view):
    """The coming days, flowing into as many columns as fit, like a newspaper."""
    height, width = win.getmaxyx()
    today = datetime.fromtimestamp(now).date()
    start = view.selected(today)
    days = by_day(data, start, start + timedelta(days=config["calendar"].get("days", 14) - 1))
    if start != today and (not days or days[0][0] != start):
        days.insert(0, (start, []))  # show the selected day even when it's empty
    put(win, 0, 1, "CALENDAR", curses.A_BOLD)
    hint = "arrows: day  t: today" + ("  w: week" if view.has_week else "")
    if width > len(hint) + 12:
        put(win, 0, width - len(hint) - 1, hint, curses.A_DIM)
    if not days:
        put(win, 1, 1, "nothing coming up")
        return
    labels = label_width(config)
    columns = max(1, width // 40)
    column_width = width // columns
    top, column, y = 1, 0, 1
    for day, events in days:
        block = 1 + max(1, len(events))
        # Start a day in the next column if it would fit there but not here
        if y > top and y + block > height and block <= height - top:
            column, y = column + 1, top
        if column >= columns:
            break
        x = column * column_width + 1
        put(win, y, x, day_name(day, today)[:column_width - 2], curses.A_BOLD)
        y += 1
        if not events:
            put(win, y, x + 1, "nothing", curses.A_DIM)
            y += 1
        for event in events:
            if y >= height:
                column, y = column + 1, top
                if column >= columns:
                    break
                x = column * column_width + 1
            put(win, y, x + 1, event_line(event, day, labels)[:column_width - 3], event_attr(event, now))
            y += 1
        y += 1  # empty row between days
        if y >= height:
            column, y = column + 1, top


def draw_month(win, data, config, now, view):
    """This month and, if it fits, the next. Days with events in yellow, holidays in red.

    The selected day is highlighted. Today gets [ ] when another day is selected.
    """
    height, _ = win.getmaxyx()
    today = datetime.fromtimestamp(now).date()
    holidays = holiday_labels(config)
    busy = dict(by_day(data, today, end_of_next_month(today)))
    selected = view.selected(today)

    def attr(day):
        if day < today:
            return curses.A_DIM
        events = busy.get(day, [])
        look = curses.A_REVERSE if day == selected else 0
        if any(event["calendar"] in holidays for event in events):
            return look | curses.color_pair(PROBLEM) | curses.A_BOLD
        if events:
            return look | curses.color_pair(WARNING) | curses.A_BOLD
        return look

    def weeks_of(first):
        return calendar.Calendar().monthdatescalendar(first.year, first.month)

    months = [today.replace(day=1), (end_of_next_month(today) - timedelta(days=1)).replace(day=1)]
    if sum(len(weeks_of(first)) + 3 for first in months) - 1 > height:
        months = [selected.replace(day=1)]  # only one fits
    y = 0
    for first in months:
        weeks = weeks_of(first)
        put(win, y, 1, first.strftime("%B %Y").upper(), curses.A_BOLD)
        put(win, y + 1, 1, "Mo Tu We Th Fr Sa Su")
        for row, week in enumerate(weeks, y + 2):
            for column, day in enumerate(week):
                if day.month == first.month:
                    put(win, row, 1 + column * 3, f"{day.day:>2}", attr(day))
                    if day == today != selected:
                        put(win, row, column * 3, "[")
                        put(win, row, column * 3 + 3, "]")
        y += len(weeks) + 3


def fit(blocks, rows):
    """Which blocks of lines fit in the rows, with an empty row between them.

    Returns (the ones that fit, how many don't). If some don't, the last row stays free for
    saying so.
    """
    used = 0
    for i, block in enumerate(blocks):
        used += len(block) + (1 if i else 0)
        if used + (0 if i == len(blocks) - 1 else 1) > rows:
            return blocks[:i], len(blocks) - i
    return blocks, 0


def draw_week(win, data, config, now, view):
    """Seven days side by side from the selected one, fewer on a narrow terminal. Titles wrap."""
    height, width = win.getmaxyx()
    today = datetime.fromtimestamp(now).date()
    # 11 characters hold "09:00-10:30", and there's a line between the days
    count = max(1, min(7, (width - 1) // 12))
    column_width = (width - 1 - count) // count
    start = view.selected(today)
    busy = dict(by_day(data, start, start + timedelta(days=count - 1)))
    several, holidays = label_width(config) > 0, holiday_labels(config)
    for i in range(count):
        day = start + timedelta(days=i)
        x = 1 + i * (column_width + 1)
        put(win, 0, x, day.strftime("%a %d %b").ljust(column_width),
            curses.A_BOLD | (curses.A_REVERSE if i == 0 else 0))
        if i:
            win.vline(0, x - 1, curses.ACS_VLINE, height)
        events = busy.get(day, [])
        blocks = []
        for event in events:
            time_line = [] if event["all_day"] else [when(event, day)]
            tag = f"{event['calendar']} " if several else ""
            blocks.append(time_line + textwrap.wrap(tag + title_of(event), column_width))
        shown, hidden = fit(blocks, height - 2)
        y = 2
        for event, block in zip(events, shown):
            attr = event_attr(event, now)
            if event["calendar"] in holidays:
                attr = curses.color_pair(PROBLEM) | curses.A_BOLD
            for line in block:
                put(win, y, x, line, attr)
                y += 1
            y += 1
        if hidden:
            put(win, height - 1, x, f"+{hidden} more", curses.A_BOLD)


def draw_agenda(win, data, config, now, view):
    """Today and tomorrow, for a corner of another page. Finished events are left out."""
    height, width = win.getmaxyx()
    today = datetime.fromtimestamp(now).date()
    labels = label_width(config)
    days = dict(by_day(data, today, today + timedelta(days=1)))
    y = 0
    for day in (today, today + timedelta(days=1)):
        if y >= height:
            break
        put(win, y, 1, "TODAY" if day == today else "TOMORROW", curses.A_BOLD)
        y += 1
        events = [e for e in days.get(day, []) if not has_ended(e, now)]
        if not events:
            put(win, y, 2, "nothing left" if day == today and day in days else "nothing", curses.A_DIM)
            y += 1
        for event in events:
            if y >= height:
                break
            put(win, y, 2, event_line(event, day, labels), event_attr(event, now))
            y += 1


# name: (source, rows needed, draw function)
PANES = {
    "now": ("wttr", 6, draw_now),
    "forecast": ("fmi", 5, draw_forecast),
    "departures": ("hsl", 9, draw_departures),
    "homelab": ("checks", 3, draw_homelab),
    "calendar": ("calendar", 8, draw_calendar),
    "month": ("calendar", 8, draw_month),
    "week": ("calendar", 8, draw_week),
    "agenda": ("calendar", 3, draw_agenda),
}
