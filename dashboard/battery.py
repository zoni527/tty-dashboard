"""Battery level of the machine the dashboard runs on, from Linux's /sys."""

import time
from pathlib import Path

POWER_SUPPLIES = Path("/sys/class/power_supply")
KEEP = 10  # seconds: the level changes slowly, and old laptops can be slow to answer

_last = (float("-inf"), None)


def read(folder=POWER_SUPPLIES):
    """Return (percent, on_battery), or None without a battery."""
    for supply in sorted(folder.glob("*")):
        try:
            if (supply / "type").read_text().strip() != "Battery":
                continue
            percent = int((supply / "capacity").read_text())
            return percent, (supply / "status").read_text().strip() == "Discharging"
        except (OSError, ValueError):
            continue  # taken out, or it doesn't report its level
    return None


def cached():
    global _last
    if time.monotonic() - _last[0] > KEEP:
        _last = time.monotonic(), read()
    return _last[1]
