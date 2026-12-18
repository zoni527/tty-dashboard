import unittest
from datetime import date
from unittest import mock

from dashboard.view import FORGET_AFTER, View

TODAY = date(2026, 12, 18)


class Selection(unittest.TestCase):
    def test_moves_and_returns(self):
        view = View()
        self.assertEqual(view.selected(TODAY), TODAY)
        view.move(7, TODAY)
        view.move(-1, TODAY)
        self.assertEqual(view.selected(TODAY), date(2026, 12, 24))
        view.today()
        self.assertEqual(view.selected(TODAY), TODAY)

    def test_stays_in_range(self):
        view = View()
        view.move(-1, TODAY)
        self.assertEqual(view.selected(TODAY), TODAY)
        for _ in range(20):
            view.move(7, TODAY)
        self.assertEqual(view.selected(TODAY), date(2027, 1, 31))

    def test_forgets_after_a_while(self):
        view = View()
        with mock.patch("time.monotonic", return_value=1000):
            view.move(3, TODAY)
        with mock.patch("time.monotonic", return_value=1000 + FORGET_AFTER + 1):
            self.assertEqual(view.selected(TODAY), TODAY)

    def test_past_selection_becomes_today(self):
        view = View()
        view.move(1, TODAY)
        self.assertEqual(view.selected(date(2026, 12, 20)), date(2026, 12, 20))
