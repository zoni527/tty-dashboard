"""One function per source: takes its config section, returns data that fits in JSON.

They raise on any problem. fetch.py then leaves the previous file in place.
"""

import json
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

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


SOURCES = {"wttr": wttr, "fmi": fmi, "hsl": hsl}
# For fetch --due, when the config has no refresh_minutes
REFRESH_MINUTES = {"wttr": 30, "fmi": 30, "hsl": 1}
