import tempfile
import unittest
from pathlib import Path

from dashboard.battery import read


class Battery(unittest.TestCase):
    def supplies(self, **supplies):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name, files in supplies.items():
            (Path(folder.name) / name).mkdir()
            for file, text in files.items():
                (Path(folder.name) / name / file).write_text(text + "\n")
        return Path(folder.name)

    def test_plugged_in(self):
        folder = self.supplies(AC0={"type": "Mains"},
                               BAT0={"type": "Battery", "capacity": "87", "status": "Charging"})
        self.assertEqual(read(folder), (87, False))

    def test_on_battery(self):
        folder = self.supplies(BAT0={"type": "Battery", "capacity": "9", "status": "Discharging"})
        self.assertEqual(read(folder), (9, True))

    def test_no_battery(self):
        self.assertIsNone(read(self.supplies(AC0={"type": "Mains"})))
        self.assertIsNone(read(Path("/does/not/exist")))
