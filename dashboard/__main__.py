"""The display: python3 -m dashboard. Only reads files, never the network."""

import argparse
import curses
import locale
import time

from . import battery
from . import config as settings
from . import store
from .layout import MIN_HEIGHT, MIN_WIDTH, arrange
from .panes import GOOD, PANES, PROBLEM, WARNING, put

# A number key stops the cycling for this long, so a page doesn't vanish while being read
CYCLE_PAUSE = 60


def age(seconds):
    if seconds < 60:
        return f"{int(seconds)} s"
    if seconds < 3600:
        return f"{int(seconds // 60)} min"
    return f"{int(seconds // 3600)} h"


def draw_header(screen, title, now, columns):
    put(screen, 0, 1, title, curses.A_BOLD)
    date = time.strftime("%a %d %b  %H:%M:%S", time.localtime(now))
    x = columns - len(date) - 1
    put(screen, 0, x, date, curses.A_BOLD)

    level = battery.cached()
    if level is None:
        return
    percent, on_battery = level
    text, attr = f"battery {percent}%", 0
    if on_battery:  # power cut or loose plug
        text, attr = f"ON BATTERY {percent}%", curses.color_pair(WARNING) | curses.A_BOLD
        if percent < 20:
            attr = curses.color_pair(PROBLEM) | curses.A_BOLD
    x -= len(text) + 3
    if x > len(title) + 2:  # a narrow terminal has no room for it
        put(screen, 0, x, text, attr)


def draw_separators(screen, boxes, middle, rows, columns):
    for y in (1, rows - 2):
        screen.hline(y, 0, curses.ACS_HLINE, columns)
    if middle is not None:
        screen.vline(2, middle, curses.ACS_VLINE, rows - 4)
        screen.addch(1, middle, curses.ACS_TTEE)
        screen.addch(rows - 2, middle, curses.ACS_BTEE)
    for box in boxes:
        if box.y > 2:
            screen.hline(box.y - 1, box.x, curses.ACS_HLINE, box.width)
            if middle is not None:
                # Pane left of the middle line: ┤, right of it: ├
                screen.addch(box.y - 1, middle, curses.ACS_RTEE if box.x == 0 else curses.ACS_LTEE)


def draw(screen, config, page_number, cycling, now):
    screen.erase()
    rows, columns = screen.getmaxyx()
    if rows < MIN_HEIGHT or columns < MIN_WIDTH:
        put(screen, 0, 0, f"Terminal too small (need {MIN_WIDTH}x{MIN_HEIGHT})")
        return

    pages = config["pages"]
    page = pages[page_number]
    boxes, middle = arrange(page, {name: pane[1] for name, pane in PANES.items()}, rows, columns)

    draw_header(screen, config.get("title", "dashboard").upper(), now, columns)
    draw_separators(screen, boxes, middle, rows, columns)

    for box in boxes:
        source, _, draw_pane = PANES[box.name]
        window = screen.derwin(box.height, box.width, box.y, box.x)
        data, _ = store.load(config["data_dir"], source)
        if data is None:
            put(window, 0, 1, box.name.upper(), curses.A_BOLD)
            put(window, 1, 1, "no data yet")
            continue
        try:
            draw_pane(window, data, config, now)
        except Exception as error:  # a bad file spoils one pane, not the whole screen
            put(window, 1, 1, f"{type(error).__name__}: {error}", curses.color_pair(PROBLEM))

    x = 1
    for i, p in enumerate(pages):
        label = f"[{i + 1}] {p['title']}"
        put(screen, rows - 1, x, label, curses.A_BOLD if i == page_number else 0)
        x += len(label) + 2
    if cycling:
        put(screen, rows - 1, x, "cycling", curses.color_pair(GOOD))

    # Age of every source on this page, red when older than its stale_minutes
    x = columns - 1
    for source in reversed(list(dict.fromkeys(PANES[box.name][0] for box in boxes))):
        _, fetched_at = store.load(config["data_dir"], source)
        stale = fetched_at is None or now - fetched_at > config[source].get("stale_minutes", 60) * 60
        label = f"{source} {'-' if fetched_at is None else age(max(0, now - fetched_at))}"
        x -= len(label)
        put(screen, rows - 1, x, label, curses.color_pair(PROBLEM) if stale else 0)
        x -= 2


def run(screen, config, cycle):
    curses.curs_set(0)
    curses.use_default_colors()
    curses.init_pair(WARNING, curses.COLOR_YELLOW, -1)
    curses.init_pair(PROBLEM, curses.COLOR_RED, -1)
    curses.init_pair(GOOD, curses.COLOR_GREEN, -1)

    pages = config["pages"]
    page = 0
    cycling = cycle is not None
    interval = cycle or 20
    next_turn = time.monotonic() + interval
    while True:
        if cycling and len(pages) > 1 and time.monotonic() >= next_turn:
            page = (page + 1) % len(pages)
            next_turn = time.monotonic() + interval
        draw(screen, config, page, cycling, time.time())
        screen.refresh()  # sends only the characters that changed
        # Wait for a key, but only until the next full second, so the clock doesn't skip any
        screen.timeout(1001 - int(time.time() % 1 * 1000))
        key = screen.getch()
        if key == ord("q"):
            return
        if key == ord("c"):
            cycling = not cycling
            next_turn = time.monotonic() + interval
        elif ord("1") <= key <= ord("9") and key - ord("1") < len(pages):
            page = key - ord("1")
            next_turn = time.monotonic() + max(CYCLE_PAUSE, interval)


def main():
    parser = argparse.ArgumentParser(prog="dashboard", description="Terminal dashboard")
    parser.add_argument("--config", default=settings.DEFAULT_PATH)
    parser.add_argument("--cycle", type=int, metavar="SECONDS", help="switch pages automatically")
    args = parser.parse_args()
    if args.cycle is not None and args.cycle < 1:
        parser.error("--cycle needs at least 1 second")
    locale.setlocale(locale.LC_CTYPE, "")  # without this curses garbles ä, ö and °
    try:
        curses.wrapper(run, settings.load(args.config), args.cycle)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
