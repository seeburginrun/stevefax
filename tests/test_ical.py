"""The iCal reader: repeats, time zones, skipped and moved events."""

import datetime as dt

import pytest

from stevefax import ical


def cal(*events):
    body = "".join(f"BEGIN:VEVENT\r\nUID:{i}\r\n{e}\r\nEND:VEVENT\r\n" for i, e in enumerate(events))
    return f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\n{body}END:VCALENDAR\r\n"


def days(text, first, last):
    a, b = (dt.datetime.combine(d, dt.time()).astimezone() for d in (first, last))
    return [(s.strftime("%m-%d"), t) for s, _, _, t in ical.between(text, a, b)]


D = dt.date


@pytest.mark.parametrize(
    "start, rule, want",
    [
        ("20260105", "FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE", ["01-05", "01-07", "01-19", "01-21"]),
        ("20260101", "FREQ=DAILY;COUNT=3", ["01-01", "01-02", "01-03"]),
        ("20260101", "FREQ=DAILY;INTERVAL=10;UNTIL=20260121", ["01-01", "01-11", "01-21"]),
        ("20251130", "FREQ=MONTHLY;BYDAY=-1FR", ["01-30"]),
        ("20251202", "FREQ=MONTHLY;BYDAY=2TU", ["01-13"]),
        ("20251031", "FREQ=MONTHLY", ["01-31"]),
        ("20251031", "FREQ=MONTHLY;BYMONTHDAY=-1", ["01-31"]),
        ("20251001", "FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1", ["01-30"]),
        ("20100115", "FREQ=YEARLY", ["01-15"]),
        ("20100115", "FREQ=YEARLY;BYMONTH=1;BYDAY=3MO", ["01-19"]),
        ("20260101", "FREQ=FORTNIGHTLY", []),
    ],
)
def test_repeats(start, rule, want):
    text = cal(f"DTSTART;VALUE=DATE:{start}\r\nRRULE:{rule}\r\nSUMMARY:x")
    assert [d for d, _ in days(text, D(2026, 1, 1), D(2026, 2, 1))] == want


def test_time_zones_skips_and_moves():
    text = cal(
        "DTSTART;TZID=Europe/London:20260320T180000\r\nDTEND;TZID=Europe/London:20260320T190000\r\n"
        "RRULE:FREQ=WEEKLY\r\nEXDATE;TZID=Europe/London:20260327T180000\r\nSUMMARY:Swim\\, club"
    )
    text = text.replace(
        "END:VCALENDAR",
        "BEGIN:VEVENT\r\nUID:0\r\nRECURRENCE-ID;TZID=Europe/London:20260403T180000\r\n"
        "DTSTART;TZID=Europe/London:20260404T100000\r\nSUMMARY:Swim (mov\r\n ed)\r\nEND:VEVENT\r\nEND:VCALENDAR",
    )
    utc = dt.UTC
    got = ical.between(text, dt.datetime(2026, 3, 19, tzinfo=utc), dt.datetime(2026, 4, 11, tzinfo=utc))
    assert [(s.astimezone(utc).strftime("%m-%d %H:%M"), t) for s, _, _, t in got] == [
        ("03-20 18:00", "Swim, club"),
        ("04-04 09:00", "Swim (moved)"),
        ("04-10 17:00", "Swim, club"),
    ]  # an hour earlier in UTC


def test_long_cancelled_and_odd_events():
    text = cal(
        "DTSTART;VALUE=DATE:20260103\r\nDTEND;VALUE=DATE:20260110\r\nSUMMARY:Holiday",
        "DTSTART;VALUE=DATE:20260106\r\nSTATUS:CANCELLED\r\nSUMMARY:Off",
        "DTSTART:nonsense\r\nSUMMARY:Broken",
        "DTSTART;TZID=GMT Standard Time:20260106T090000\r\nBEGIN:VALARM\r\nSUMMARY:alarm\r\nEND:VALARM\r\nSUMMARY:Outlook",
    )
    a = dt.datetime(2026, 1, 6).astimezone()
    got = ical.between(text, a, a + dt.timedelta(days=1))
    assert [(t, s.day, all_day) for s, _, all_day, t in got] == [("Holiday", 3, True), ("Outlook", 6, False)]
    with pytest.raises(ValueError):
        ical.between("<html>Sign in</html>", a, a)
