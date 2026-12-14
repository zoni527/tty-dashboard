"""Run by cron or a systemd timer: python3 -m dashboard.fetch --due hsl wttr fmi"""

import argparse
import sys

from . import config as settings
from . import store
from .sources import REFRESH_MINUTES, SOURCES


def main():
    parser = argparse.ArgumentParser(prog="dashboard.fetch", description="Fetch data for the dashboard")
    parser.add_argument("--config", default=settings.DEFAULT_PATH)
    parser.add_argument("--due", action="store_true",
                        help="skip sources whose data is newer than their refresh_minutes")
    parser.add_argument("source", nargs="+", choices=sorted(SOURCES))
    args = parser.parse_args()
    config = settings.load(args.config)

    failed = False
    for name in args.source:
        try:
            refresh = config[name].get("refresh_minutes", REFRESH_MINUTES[name])
            if args.due and not store.is_due(config["data_dir"], name, refresh):
                continue
            store.mark_attempt(config["data_dir"], name)
            store.save(config["data_dir"], name, SOURCES[name](config[name]))
        except Exception as error:  # one broken source must not stop the others
            print(f"{name}: {type(error).__name__}: {error}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
