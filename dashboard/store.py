"""The files between the fetchers (which write) and the display (which reads)."""

import json
import os
import time

# After a failed fetch, wait this long (or refresh_minutes, if shorter) before trying again
RETRY_MINUTES = 5
# Cron runs aren't exactly a minute apart: without this, every other one would come just too early
SLACK = 30


def save(data_dir, name, data):
    data_dir.mkdir(parents=True, exist_ok=True)
    tmp = data_dir / f".{name}.{os.getpid()}.tmp"
    tmp.write_text(json.dumps({"fetched_at": time.time(), "data": data}))
    # Renaming is atomic: the display sees the old file or the new one, never half of one
    os.replace(tmp, data_dir / f"{name}.json")


def load(data_dir, name):
    """Return (data, fetched_at), or (None, None) if there is nothing usable yet."""
    try:
        saved = json.loads((data_dir / f"{name}.json").read_text())
        return saved["data"], saved["fetched_at"]
    except (OSError, ValueError, KeyError):
        return None, None


def mark_attempt(data_dir, name):
    """Remember when a fetch was last tried, whether or not it works."""
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / f".{name}.attempt").write_text(str(time.time()))


def is_due(data_dir, name, refresh_minutes, now=None):
    """Is the data old enough to fetch again, and the last attempt long enough ago?"""
    now = time.time() if now is None else now

    def passed(since, minutes):
        # A time in the future means the clock was wrong back then, so don't trust it
        return since is None or since > now or now - since >= minutes * 60 - SLACK

    try:
        attempted_at = float((data_dir / f".{name}.attempt").read_text())
    except (OSError, ValueError):
        attempted_at = None
    _, fetched_at = load(data_dir, name)
    return passed(fetched_at, refresh_minutes) and passed(attempted_at, min(RETRY_MINUTES, refresh_minutes))
