"""The files between the fetchers (which write) and the display (which reads)."""

import json
import os
import time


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
