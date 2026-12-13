"""Settings: one TOML file per host, so nothing host-specific lives in the code."""

import tomllib
from pathlib import Path

DEFAULT_PATH = "~/.config/tty-dashboard/config.toml"


def load(path=DEFAULT_PATH):
    with open(Path(path).expanduser(), "rb") as f:
        config = tomllib.load(f)
    config["data_dir"] = Path(config.get("data_dir", "~/.local/state/tty-dashboard")).expanduser()
    return config
