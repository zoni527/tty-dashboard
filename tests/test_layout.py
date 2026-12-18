import unittest

from dashboard.layout import arrange

HEIGHTS = {"now": 6, "forecast": 5, "departures": 9}
PAGE = {"left": ["now", "forecast"], "right": ["departures"]}


class Arrange(unittest.TestCase):
    def test_two_columns(self):
        boxes, middle = arrange(PAGE, HEIGHTS, 25, 85)
        self.assertEqual(middle, 42)
        self.assertEqual([b.name for b in boxes], ["now", "forecast", "departures"])

    def test_narrow_stacks_departures_first(self):
        boxes, middle = arrange(PAGE, HEIGHTS, 40, 60)
        self.assertIsNone(middle)
        self.assertEqual([b.name for b in boxes], ["departures", "now", "forecast"])

    def test_drops_what_does_not_fit(self):
        boxes, _ = arrange(PAGE, HEIGHTS, 18, 60)
        self.assertEqual([b.name for b in boxes], ["departures"])

    def test_never_overlaps_or_leaves_the_screen(self):
        for rows in range(12, 60):
            for columns in range(40, 200, 7):
                boxes, _ = arrange(PAGE, HEIGHTS, rows, columns)
                cells = [(y, x) for b in boxes
                         for y in range(b.y, b.y + b.height) for x in (b.x, b.x + b.width - 1)]
                self.assertEqual(len(cells), len(set(cells)))
                self.assertTrue(all(2 <= y < rows - 2 and x < columns for y, x in cells))

    def test_left_width(self):
        page = {**PAGE, "left_width": 23}
        boxes, middle = arrange(page, HEIGHTS, 25, 85)
        self.assertEqual(middle, 23)
        self.assertEqual(boxes[-1].width, 61)
