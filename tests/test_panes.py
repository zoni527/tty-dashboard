import unittest
from unittest import mock

from dashboard.panes import fit, title_of, without_emoji


class WithoutEmoji(unittest.TestCase):
    def test_removes_emoji_and_the_space_after(self):
        self.assertEqual(without_emoji("🎄 Jouluaatto"), "Jouluaatto")
        self.assertEqual(without_emoji("☀️ Talvipäivänseisaus"), "Talvipäivänseisaus")

    def test_keeps_ordinary_text(self):
        self.assertEqual(without_emoji("Äiti & Öljy → 50 °C – ok"), "Äiti & Öljy → 50 °C – ok")

    def test_only_emoji_stays(self):
        self.assertEqual(without_emoji("🎂"), "🎂")

    def test_invisible_modifiers_are_removed_everywhere(self):
        with mock.patch.dict("os.environ", TERM="xterm-256color"):
            self.assertEqual(title_of({"title": "\u2600\ufe0f Talvi"}), "\u2600 Talvi")
            self.assertEqual(title_of({"title": "🎄 Jouluaatto"}), "🎄 Jouluaatto")


class Fit(unittest.TestCase):
    def test_everything_fits_exactly(self):
        blocks = [["a", "b"], ["c"]]  # 2 + empty row + 1
        self.assertEqual(fit(blocks, 4), (blocks, 0))

    def test_leaves_a_row_for_the_count(self):
        self.assertEqual(fit([["a", "b"], ["c"], ["d"]], 5), ([["a", "b"], ["c"]], 1))
        self.assertEqual(fit([["a", "b"], ["c"], ["d"]], 4), ([["a", "b"]], 2))
        self.assertEqual(fit([["a", "b", "c"]], 2), ([], 1))

    def test_no_events(self):
        self.assertEqual(fit([], 5), ([], 0))
