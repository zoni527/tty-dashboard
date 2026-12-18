"""One function per source: takes its config section, returns data that fits in JSON.

They raise on any problem. fetch.py then leaves the previous file in place.
"""

import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .events import end_of_next_month, parse_events

TIMEOUT = 20
# Say who we are: Digitransit's Cloudflare answers 403 to Python's default name
USER_AGENT = "tty-dashboard"


def _get(url, headers=None, body=None):
    request = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read().decode("utf-8")


def wttr(config):
    place = urllib.parse.quote(config["place"])
    # 0: only current weather, Q: no caption, T: no colour codes, m: metric, M: wind in m/s
    # wttr.in sends HTML unless the client looks like curl
    text = _get(f"https://wttr.in/{place}?0QTmM", {"User-Agent": "curl"})
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    if not lines or len(lines) > 10:
        raise ValueError(f"unexpected answer from wttr.in: {text[:80]!r}")
    return {"lines": lines}


FMI_PARAMETERS = {"temperature": "temp", "windspeedms": "wind", "precipitation1h": "rain"}


def fmi(config):
    start = datetime.now(timezone.utc)
    query = urllib.parse.urlencode({
        "service": "WFS",
        "version": "2.0.0",
        "request": "getFeature",
        "storedquery_id": "fmi::forecast::harmonie::surface::point::simple",
        "latlon": config["latlon"],
        "parameters": ",".join(FMI_PARAMETERS),
        "timestep": 180,
        "starttime": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "endtime": (start + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })
    return parse_fmi(_get(f"https://opendata.fmi.fi/wfs?{query}"))


def parse_fmi(xml):
    """One XML element per time and parameter -> one dict per time."""
    ns = {"b": "http://xml.fmi.fi/schema/wfs/2.0"}
    times = {}
    for element in ET.fromstring(xml).iter("{%s}BsWfsElement" % ns["b"]):
        name = element.findtext("b:ParameterName", namespaces=ns).lower()
        value = float(element.findtext("b:ParameterValue", namespaces=ns))
        when = datetime.fromisoformat(element.findtext("b:Time", namespaces=ns)).timestamp()
        # FMI writes NaN for missing values, and NaN is the only number not equal to itself
        times.setdefault(when, {})[FMI_PARAMETERS[name]] = value if value == value else None
    if not times:
        raise ValueError("no forecast in FMI's answer")
    return [{"time": when, **values} for when, values in sorted(times.items())]


HSL_URL = "https://api.digitransit.fi/routing/v2/hsl/gtfs/v1"
HSL_STOP = """
  stop%d: stop(id: %s) {
    name
    platformCode
    stoptimesWithoutPatterns(numberOfDepartures: %d, omitNonPickups: true) {
      serviceDay scheduledDeparture realtimeDeparture realtime realtimeState headsign
      trip { route { shortName } }
    }
  }"""


def hsl(config):
    key = Path(config["key_file"]).expanduser().read_text().strip()
    stops = config["stops"]
    # All stops in one request. json.dumps gives a correctly quoted string
    query = "{%s\n}" % "".join(
        HSL_STOP % (i, json.dumps(stop["id"]), stop.get("fetch", 12)) for i, stop in enumerate(stops))
    answer = json.loads(_get(
        HSL_URL,
        {"Content-Type": "application/json", "digitransit-subscription-key": key},
        json.dumps({"query": query}).encode()))
    if answer.get("errors"):
        raise ValueError(f"HSL: {answer['errors']}")
    return [parse_stop(stop["id"], answer["data"][f"stop{i}"]) for i, stop in enumerate(stops)]


def parse_stop(stop_id, stop):
    if stop is None:
        raise ValueError(f"HSL doesn't know the stop {stop_id}")
    return {
        "id": stop_id,
        "name": stop["name"],
        "platform": stop["platformCode"],
        "departures": [{
            "line": d["trip"]["route"]["shortName"],
            "headsign": d["headsign"] or "",
            # Seconds from the start of the service day, can pass 24 h: night buses just work
            "departs_at": d["serviceDay"] + d["realtimeDeparture"],
            "delay": d["realtimeDeparture"] - d["scheduledDeparture"],
            "realtime": d["realtime"],
            "cancelled": d["realtimeState"] == "CANCELED",
        } for d in stop["stoptimesWithoutPatterns"]],
    }


CHECK_TIMEOUT = 5


def checks(config):
    """Is each target answering? A target that is down is data, not an error."""
    targets = config["targets"]
    timeout = config.get("timeout", CHECK_TIMEOUT)
    # In parallel: one target that times out mustn't hold up the rest
    with ThreadPoolExecutor(max_workers=min(8, len(targets) or 1)) as pool:
        return list(pool.map(lambda target: check(target, timeout), targets))


def check(target, timeout):
    """Check one target, {"tcp": "host:port"} or {"http": "url"}, and say how it went."""
    kind = "tcp" if "tcp" in target else "http"
    result = {"label": target["label"], "kind": kind, "ok": False, "ms": None, "error": None}
    started = time.monotonic()
    try:
        if kind == "tcp":
            host, _, port = target["tcp"].rpartition(":")
            socket.create_connection((host, int(port)), timeout=timeout).close()
        else:
            http_status(target["http"], timeout)
        result["ok"] = True
    except Exception as error:
        result["error"] = describe(error)
    result["ms"] = round((time.monotonic() - started) * 1000)
    return result


def http_status(url, timeout):
    """Any answer below 500 means the service is up: a login page answers 401 or 302.

    A 502 or 503 is usually the reverse proxy saying the service behind it is down.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status
    except urllib.error.HTTPError as error:
        if error.code < 500:
            return error.code
        raise


def describe(error):
    """A short reason that fits on one line of the pane."""
    if isinstance(error, urllib.error.HTTPError):
        return f"HTTP {error.code}"
    if isinstance(error, urllib.error.URLError):
        error = error.reason if isinstance(error.reason, Exception) else error
    if isinstance(error, (socket.timeout, TimeoutError)):
        return "timeout"
    if isinstance(error, socket.gaierror):
        return "unknown name"
    if isinstance(error, ConnectionRefusedError):
        return "refused"
    if isinstance(error, OSError) and error.strerror:
        return error.strerror.lower()
    return str(error) or type(error).__name__


GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/%s/events"
# Only what the screen shows, so less of the calendar ends up on the dashboard's disk
GOOGLE_FIELDS = ("nextPageToken,items(status,summary,start,end,"
                 "attendees(self,responseStatus))")


def calendar(config):
    """Events from today to the end of next month, and enough after it to fill the list or the
    week that starts on its last day."""
    access = google_access_token(config)
    today = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    query = {
        "timeMin": today.isoformat(),
        "timeMax": (end_of_next_month(today) + timedelta(days=max(7, config.get("days", 14)))).isoformat(),
        "singleEvents": "true",  # Google turns repeating events into single ones
        "orderBy": "startTime",
        "maxResults": 250,
        "fields": GOOGLE_FIELDS,
    }
    events = []
    for cal in config["calendars"]:
        url = GOOGLE_EVENTS_URL % urllib.parse.quote(cal["id"], safe="")
        page = None
        while True:
            answer = json.loads(_get(
                f"{url}?{urllib.parse.urlencode({**query, **({'pageToken': page} if page else {})})}",
                {"Authorization": f"Bearer {access}"}))
            events += parse_events(answer.get("items", []), cal.get("label", ""))
            page = answer.get("nextPageToken")
            if not page:
                break
    return events


def google_access_token(config):
    """Trade the long-lived refresh token for an access token that works for an hour."""
    client = json.loads(Path(config["client_file"]).expanduser().read_text())
    client = client.get("installed", client)  # Google's download wraps it in "installed"
    token = json.loads(Path(config["token_file"]).expanduser().read_text())
    body = urllib.parse.urlencode({
        "grant_type": "refresh_token",
        "refresh_token": token["refresh_token"],
        "client_id": client["client_id"],
        "client_secret": client["client_secret"],
    }).encode()
    try:
        return json.loads(_get(GOOGLE_TOKEN_URL, {}, body))["access_token"]
    except urllib.error.HTTPError as error:
        if error.code not in (400, 401):
            raise
        try:
            reason = json.loads(error.read()).get("error", "")
        except ValueError:
            reason = ""
        if reason == "invalid_client":
            raise ValueError(f"Google doesn't know the client in {config['client_file']}") from None
        # invalid_grant: revoked, unused for 6 months, or the app was left in testing mode (7 days)
        raise ValueError(f"Google refused the calendar token ({reason or error.code}): run "
                         "python3 -m dashboard.google_auth again and copy the new token over") from None


SOURCES = {"wttr": wttr, "fmi": fmi, "hsl": hsl, "checks": checks, "calendar": calendar}
# For fetch --due, when the config has no refresh_minutes
REFRESH_MINUTES = {"wttr": 30, "fmi": 30, "hsl": 1, "checks": 1, "calendar": 15}
