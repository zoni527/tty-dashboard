"""Can you still catch it?"""


def catch_status(departs_at, now, walk_minutes):
    """Say whether a departure can be caught, starting to walk now.

    departs_at and now are Unix timestamps in seconds, walk_minutes is the walk to the stop.

    Returns one of:
      "missed"  it leaves before you could get there
      "hurry"   you can make it, with 2 minutes or less to spare
      "ok"      you have more time than that
    """

    spare_seconds = departs_at - now - walk_minutes * 60

    if spare_seconds < 0:
        return "missed"
    if spare_seconds <= 60 * 2:
        return "hurry"
    return "ok"
