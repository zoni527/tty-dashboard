"""What the user has chosen on the calendar page: a day, and month or week."""

import time
from datetime import timedelta

from .events import end_of_next_month

# Without a key press the selection goes back to today, so the screen isn't left in next month
FORGET_AFTER = 60


class View:
    def __init__(self):
        self.week = False
        self._day = None  # None: today, also after midnight
        self._moved_at = 0

    def selected(self, today):
        if self._day is not None and (self._day <= today or time.monotonic() - self._moved_at > FORGET_AFTER):
            self._day = None
        return self._day or today

    def move(self, days, today):
        """Stays between today and the end of next month: that's what is fetched."""
        last = end_of_next_month(today) - timedelta(days=1)
        self._day = min(max(self.selected(today) + timedelta(days=days), today), last)
        self._moved_at = time.monotonic()

    def today(self):
        self._day = None
