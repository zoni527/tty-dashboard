import json
import tempfile
import unittest
from pathlib import Path

from dashboard.store import is_due

NOW = 1797163200


class IsDue(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def due(self, refresh, fetched=None, attempted=None):
        """Both times are in seconds before NOW."""
        if fetched is not None:
            (self.dir / "x.json").write_text(json.dumps({"fetched_at": NOW - fetched, "data": []}))
        if attempted is not None:
            (self.dir / ".x.attempt").write_text(str(NOW - attempted))
        return is_due(self.dir, "x", refresh, NOW)

    def test_never_fetched(self):
        self.assertTrue(self.due(30))

    def test_fresh_and_old_data(self):
        self.assertFalse(self.due(30, fetched=20 * 60, attempted=20 * 60))
        self.assertTrue(self.due(30, fetched=9 * 3600, attempted=9 * 3600))

    def test_every_cron_run_counts_when_refreshing_each_minute(self):
        self.assertTrue(self.due(1, fetched=58, attempted=59))

    def test_waits_before_retrying_after_a_failure(self):
        self.assertFalse(self.due(30, fetched=9 * 3600, attempted=60))
        self.assertTrue(self.due(30, fetched=9 * 3600, attempted=5 * 60))

    def test_time_in_the_future_is_not_trusted(self):
        self.assertTrue(self.due(30, fetched=-3600, attempted=-3600))


if __name__ == "__main__":
    unittest.main()
