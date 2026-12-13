import unittest

from dashboard.departures import catch_status

NOW = 1_000_000


class CatchStatus(unittest.TestCase):
    def check(self, seconds_until, walk_minutes, expected):
        self.assertEqual(catch_status(NOW + seconds_until, NOW, walk_minutes), expected)

    def test_plenty_of_time(self):
        self.check(20 * 60, 5, "ok")

    def test_leaves_before_you_get_there(self):
        self.check(4 * 60, 5, "missed")

    def test_exactly_on_time_is_a_hurry(self):
        self.check(5 * 60, 5, "hurry")

    def test_two_minutes_to_spare_is_still_a_hurry(self):
        self.check(7 * 60, 5, "hurry")

    def test_one_second_more_is_ok(self):
        self.check(7 * 60 + 1, 5, "ok")

    def test_one_second_short_is_missed(self):
        self.check(5 * 60 - 1, 5, "missed")
