"""Calendar events: Google's format to ours, and which days each event falls on.

No network and no curses here, so it's easy to test. All-day events keep plain dates
("2026-12-24"), events with a time keep Unix timestamps, and both are turned into local
days only when drawn.
"""

from datetime import date, datetime, timedelta


def parse_events(items, label):
    """Google's event list -> our events. Keeps only what the screen needs.

    Cancelled events and ones you have declined are left out. Google gives the end of an
    all-day event as the day after it, and so do we.
    """
    events = []
    for item in items:
        if item.get("status") == "cancelled":
            continue
        if any(a.get("self") and a.get("responseStatus") == "declined" for a in item.get("attendees", [])):
            continue
        start, end = item["start"], item["end"]
        all_day = "date" in start
        events.append({
            "calendar": label,
            "title": item.get("summary") or "(no title)",
            "all_day": all_day,
            "start": start["date"] if all_day else datetime.fromisoformat(start["dateTime"]).timestamp(),
            "end": end["date"] if all_day else datetime.fromisoformat(end["dateTime"]).timestamp(),
        })
    return events


def days_of(event):
    """The local dates an event is on, first to last."""
    if event["all_day"]:
        first = date.fromisoformat(event["start"])
        last = date.fromisoformat(event["end"]) - timedelta(days=1)
    else:
        first = datetime.fromtimestamp(event["start"]).date()
        # An event that ends at midnight doesn't reach the next day
        last = datetime.fromtimestamp(max(event["start"], event["end"] - 1)).date()
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def by_day(events, first_day, last_day):
    """[(date, events)] for the days between first_day and last_day that have events.

    An event lasting several days is listed on each of them. All-day events come first,
    then the rest by start time.
    """
    days = {}
    for event in events:
        for day in days_of(event):
            if first_day <= day <= last_day:
                days.setdefault(day, []).append(event)
    order = lambda e: (not e["all_day"], 0 if e["all_day"] else e["start"], e["title"])
    return [(day, sorted(days[day], key=order)) for day in sorted(days)]


def end_of_next_month(day):
    """The first day after next month. Any month is at most 31 days, so +32 always leaves it."""
    for _ in range(2):
        day = (day.replace(day=1) + timedelta(days=32)).replace(day=1)
    return day


def when(event, day):
    """The time to show for an event on a given day, e.g. "09:00-10:30", "22:00-..." or "all day"."""
    if event["all_day"]:
        return "all day"
    days = days_of(event)
    begins = datetime.fromtimestamp(event["start"]).strftime("%H:%M") if days[0] == day else "..."
    # days_of counts an end at midnight as the day before, so that shows as "-00:00"
    ends = datetime.fromtimestamp(event["end"]).strftime("%H:%M") if days[-1] == day else "..."
    if begins == "..." and ends == "...":
        return "all day"  # the middle day of a timed event lasting several days
    return f"{begins}-{ends}"


def has_ended(event, now):
    if event["all_day"]:
        return date.fromisoformat(event["end"]) <= datetime.fromtimestamp(now).date()
    return event["end"] <= now


def is_on(event, now):
    """Is a timed event happening right now?"""
    return not event["all_day"] and event["start"] <= now < event["end"]
