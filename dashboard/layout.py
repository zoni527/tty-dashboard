"""Where each pane goes. Only arithmetic, no curses, so it's easy to test."""

from typing import NamedTuple

TWO_COLUMNS_FROM = 80
MIN_WIDTH, MIN_HEIGHT = 40, 12


class Box(NamedTuple):
    name: str
    y: int
    x: int
    height: int
    width: int


def stack(names, heights, y, x, height, width):
    """Put panes on top of each other with a free row between them for the separator.

    Panes that don't fit are left out, starting from the end: list the important ones first.
    The last pane that fits gets the rows left over.
    """
    boxes = []
    bottom = y + height
    for name in names:
        top = boxes[-1].y + boxes[-1].height + 1 if boxes else y
        if top + heights[name] > bottom:
            break
        boxes.append(Box(name, top, x, heights[name], width))
    if boxes:
        boxes[-1] = boxes[-1]._replace(height=bottom - boxes[-1].y)
    return boxes


def arrange(page, heights, rows, columns):
    """Return (boxes, column of the vertical separator or None)."""
    # Header and its line on top, line and footer at the bottom
    y, height = 2, rows - 4
    left, right = page.get("left", []), page.get("right", [])
    if columns >= TWO_COLUMNS_FROM and left and right:
        # left_width: for a narrow pane such as "month", otherwise half the screen
        middle = min(page.get("left_width", columns // 2), columns - 20)
        return (stack(left, heights, y, 0, height, middle)
                + stack(right, heights, y, middle + 1, height, columns - middle - 1)), middle
    # Narrow terminal: one column. "right" first, because departures matter the most
    return stack(right + left, heights, y, 0, height, columns), None
