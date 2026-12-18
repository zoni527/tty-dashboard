import os
import time
import unittest
from datetime import date, datetime

from dashboard.events import by_day, days_of, has_ended, is_on, parse_events, when


def timed(title, start, end, **extra):
    return {"summary": title, "start": {"dateTime": start}, "end": {"dateTime": end}, **extra}


def all_day(title, start, end):
    return {"summary": title, "start": {"date": start}, "end": {"date": end}}


class Events(unittest.TestCase):
    # Local days depend on the time zone: pin it, so the tests pass anywhere
    def setUp(self):
        self.old_tz = os.environ.get("TZ")
        os.environ["TZ"] = "Europe/Helsinki"
        time.tzset()

    def tearDown(self):
        if self.old_tz is None:
            del os.environ["TZ"]
        else:
            os.environ["TZ"] = self.old_tz
        time.tzset()

    def parse(self, *items):
        return parse_events(list(items), "J")

    def test_timed_event(self):
        [event] = self.parse(timed("Dentist", "2026-12-16T09:00:00+02:00", "2026-12-16T10:30:00+02:00"))
        self.assertEqual(event["title"], "Dentist")
        self.assertFalse(event["all_day"])
        self.assertEqual(days_of(event), [date(2026, 12, 16)])
        self.assertEqual(when(event, date(2026, 12, 16)), "09:00-10:30")

    def test_other_time_zone_shown_in_local_time(self):
        [event] = self.parse(timed("Call", "2026-12-16T09:00:00Z", "2026-12-16T10:00:00Z"))
        self.assertEqual(when(event, date(2026, 12, 16)), "11:00-12:00")

    def test_all_day_end_is_exclusive(self):
        [event] = self.parse(all_day("Christmas", "2026-12-24", "2026-12-27"))
        self.assertEqual(days_of(event), [date(2026, 12, 24), date(2026, 12, 25), date(2026, 12, 26)])
        self.assertEqual(when(event, date(2026, 12, 25)), "all day")

    def test_past_midnight(self):
        [event] = self.parse(timed("Party", "2026-12-31T22:00:00+02:00", "2027-01-01T02:00:00+02:00"))
        self.assertEqual(when(event, date(2026, 12, 31)), "22:00-...")
        self.assertEqual(when(event, date(2027, 1, 1)), "...-02:00")

    def test_ending_at_midnight_stays_on_its_day(self):
        [event] = self.parse(timed("Late", "2026-12-16T22:00:00+02:00", "2026-12-17T00:00:00+02:00"))
        self.assertEqual(days_of(event), [date(2026, 12, 16)])
        self.assertEqual(when(event, date(2026, 12, 16)), "22:00-00:00")

    def test_middle_day_of_long_timed_event(self):
        [event] = self.parse(timed("Trip", "2026-12-16T18:00:00+02:00", "2026-12-18T12:00:00+02:00"))
        self.assertEqual(when(event, date(2026, 12, 17)), "all day")

    def test_cancelled_and_declined_left_out(self):
        events = self.parse(
            timed("Gone", "2026-12-16T09:00:00+02:00", "2026-12-16T10:00:00+02:00", status="cancelled"),
            timed("No", "2026-12-16T09:00:00+02:00", "2026-12-16T10:00:00+02:00",
                  attendees=[{"email": "x", "responseStatus": "accepted"},
                             {"self": True, "responseStatus": "declined"}]),
            timed("Yes", "2026-12-16T09:00:00+02:00", "2026-12-16T10:00:00+02:00",
                  attendees=[{"self": True, "responseStatus": "accepted"}]))
        self.assertEqual([e["title"] for e in events], ["Yes"])

    def test_no_title(self):
        [event] = self.parse({"start": {"date": "2026-12-16"}, "end": {"date": "2026-12-17"}})
        self.assertEqual(event["title"], "(no title)")

    def test_by_day_order_and_range(self):
        events = self.parse(
            timed("Late", "2026-12-16T18:00:00+02:00", "2026-12-16T19:00:00+02:00"),
            timed("Early", "2026-12-16T08:00:00+02:00", "2026-12-16T09:00:00+02:00"),
            all_day("Holiday", "2026-12-15", "2026-12-18"),
            timed("Too late", "2026-12-20T08:00:00+02:00", "2026-12-20T09:00:00+02:00"))
        days = by_day(events, date(2026, 12, 16), date(2026, 12, 17))
        self.assertEqual([d for d, _ in days], [date(2026, 12, 16), date(2026, 12, 17)])
        self.assertEqual([e["title"] for e in days[0][1]], ["Holiday", "Early", "Late"])

    def test_ended_and_ongoing(self):
        [event] = self.parse(timed("Meeting", "2026-12-16T09:00:00+02:00", "2026-12-16T10:00:00+02:00"))
        at = lambda clock: datetime.fromisoformat(f"2026-12-16T{clock}+02:00").timestamp()
        self.assertEqual((is_on(event, at("08:59:00")), has_ended(event, at("08:59:00"))), (False, False))
        self.assertEqual((is_on(event, at("09:30:00")), has_ended(event, at("09:30:00"))), (True, False))
        self.assertEqual((is_on(event, at("10:00:00")), has_ended(event, at("10:00:00"))), (False, True))
        [holiday] = self.parse(all_day("Holiday", "2026-12-16", "2026-12-17"))
        self.assertFalse(has_ended(holiday, at("23:59:00")))
        self.assertTrue(has_ended(holiday, at("23:59:00") + 120))



class EndOfNextMonth(unittest.TestCase):
    def test_short_months_and_new_year(self):
        from datetime import date

        from dashboard.events import end_of_next_month
        self.assertEqual(end_of_next_month(date(2026, 12, 18)), date(2027, 2, 1))
        self.assertEqual(end_of_next_month(date(2027, 1, 31)), date(2027, 3, 1))


if __name__ == "__main__":
    unittest.main()
