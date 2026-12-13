import unittest

from dashboard.sources import parse_fmi, parse_stop


class Fmi(unittest.TestCase):
    def test_groups_by_time_and_handles_nan(self):
        def element(name, value):
            return (f"<b:BsWfsElement><b:Time>2026-12-13T12:00:00Z</b:Time><b:ParameterName>{name}"
                    f"</b:ParameterName><b:ParameterValue>{value}</b:ParameterValue></b:BsWfsElement>")
        xml = ('<r xmlns:b="http://xml.fmi.fi/schema/wfs/2.0">'
               + element("temperature", "-2.9") + element("Precipitation1h", "NaN") + "</r>")
        self.assertEqual(parse_fmi(xml), [{"time": 1797163200.0, "temp": -2.9, "rain": None}])


class Hsl(unittest.TestCase):
    def test_departure_after_midnight_and_delay(self):
        stop = {"name": "X", "platformCode": None, "stoptimesWithoutPatterns": [{
            "serviceDay": 1797112800, "scheduledDeparture": 90000, "realtimeDeparture": 90120,
            "realtime": True, "realtimeState": "UPDATED", "headsign": "Y",
            "trip": {"route": {"shortName": "65"}}}]}
        departure = parse_stop("HSL:1", stop)["departures"][0]
        self.assertEqual(departure["departs_at"], 1797112800 + 90120)
        self.assertEqual(departure["delay"], 120)

    def test_unknown_stop(self):
        with self.assertRaises(ValueError):
            parse_stop("HSL:nope", None)
