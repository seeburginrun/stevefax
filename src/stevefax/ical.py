"""Read an iCal (.ics) calendar with the standard library: what happens between two moments.

Covers what calendar apps write: all-day and timed events, time zones, repeats (daily, weekly, monthly
and yearly, with their usual options), skipped dates, and moved or cancelled repeats.
"""

import calendar
import datetime as dt
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DAY = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
MAX_PERIODS = 20000  # a daily event for 50 years; stops a rule that never matches


def _lines(text):
    """(name, params, value) for each line, with folded lines joined."""
    for line in re.sub(r"\r?\n[ \t]", "", text).splitlines():
        m = re.match(r'([A-Za-z0-9-]+)((?:;[^=;:]+=(?:"[^"]*"|[^;:]*)(?:,"[^"]*")*)*):(.*)$', line)
        if m:
            params = dict(p.split("=", 1) for p in re.findall(r';([^=;:]+=(?:"[^"]*"|[^;:]*))', m[2]))
            yield m[1].upper(), {k.upper(): v.strip('"') for k, v in params.items()}, m[3]


def _when(value, params):
    """A date for an all-day event, else a local time with its time zone. A zone nobody knows (Outlook
    writes its own names) counts as local time."""
    value = value.strip()
    if "T" not in value:
        return dt.datetime.strptime(value[:8], "%Y%m%d").date()
    t = dt.datetime.strptime(value.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        return t.replace(tzinfo=dt.UTC)
    try:
        return t.replace(tzinfo=ZoneInfo(params["TZID"]))
    except (KeyError, ValueError, OSError, ZoneInfoNotFoundError):
        return t.astimezone()


def _text(value):
    return re.sub(r"\\([\\;,nN])", lambda m: " " if m[1] in "nN" else m[1], value).strip()


def _duration(value):
    m = re.fullmatch(r"\+?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value.strip())
    w, d, h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0, 0, 0)
    return dt.timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)


def events(text):
    """Every VEVENT as a dict. Events that can't be read are left out."""
    out, ev, depth = [], None, 0
    for name, params, value in _lines(text):
        if name == "BEGIN":
            if value.upper() == "VEVENT":
                ev, depth = {"exdate": set(), "summary": "", "uid": ""}, 0
            elif ev is not None:
                depth += 1  # an alarm inside the event has its own lines
        elif name == "END":
            if value.upper() == "VEVENT":
                if ev and "start" in ev:
                    out.append(ev)
                ev = None
            elif ev is not None:
                depth -= 1
        elif ev is not None and depth == 0:
            try:
                if name in ("DTSTART", "DTEND", "RECURRENCE-ID"):
                    ev[{"DTSTART": "start", "DTEND": "end", "RECURRENCE-ID": "moved"}[name]] = _when(value, params)
                elif name == "EXDATE":
                    ev["exdate"] |= {_when(v, params) for v in value.split(",")}
                elif name == "DURATION":
                    ev["length"] = _duration(value)
                elif name == "RRULE":
                    ev["rule"] = dict(p.upper().split("=", 1) for p in value.split(";") if "=" in p)
                elif name in ("SUMMARY", "UID", "STATUS"):
                    ev[name.lower()] = _text(value)
            except ValueError:
                continue
    return out


def _days(year, month, rule, first):
    """The dates in one month that a monthly or yearly rule picks."""
    last = calendar.monthrange(year, month)[1]
    dates = [dt.date(year, month, d) for d in range(1, last + 1)]
    picked = dates
    if "BYMONTHDAY" in rule:
        want = {int(d) if int(d) > 0 else last + 1 + int(d) for d in rule["BYMONTHDAY"].split(",")}
        picked = [d for d in picked if d.day in want]
    if "BYDAY" in rule:
        keep = set()
        for n, name in re.findall(r"([+-]?\d*)([A-Z]{2})", rule["BYDAY"]):
            same = [d for d in dates if d.weekday() == DAY.get(name)]
            i = int(n) if n not in ("", "+", "-") else 0
            keep |= set(same) if not i else set(same[i - 1 : i] if i > 0 else same[i:][:1] if -i <= len(same) else [])
        picked = [d for d in picked if d in keep]
    if "BYDAY" not in rule and "BYMONTHDAY" not in rule:
        picked = [d for d in dates if d.day == first.day]
    return picked


def _dates(first, rule):
    """The dates a rule gives, in order, from the first event on."""
    freq, step = rule.get("FREQ"), max(1, int(rule.get("INTERVAL", 1)))
    months = {int(m) for m in rule["BYMONTH"].split(",")} if "BYMONTH" in rule else None
    byday = {DAY[d] for d in re.findall(r"[A-Z]{2}", rule.get("BYDAY", "")) if d in DAY}
    for n in range(MAX_PERIODS):
        try:
            if freq == "DAILY":
                found = [first + dt.timedelta(days=n * step)]
                found = [d for d in found if (not byday or d.weekday() in byday) and (not months or d.month in months)]
            elif freq == "WEEKLY":
                monday = first - dt.timedelta(days=first.weekday()) + dt.timedelta(weeks=n * step)
                found = [monday + dt.timedelta(days=i) for i in sorted(byday or {first.weekday()})]
                found = [d for d in found if not months or d.month in months]
            elif freq == "MONTHLY":
                y, m = divmod(first.year * 12 + first.month - 1 + n * step, 12)
                found = _days(y, m + 1, rule, first) if not months or m + 1 in months else []
            elif freq == "YEARLY":
                found = [
                    d for m in sorted(months or {first.month}) for d in _days(first.year + n * step, m, rule, first)
                ]
            else:
                return
        except (OverflowError, ValueError):
            return
        if "BYSETPOS" in rule and found:
            found = sorted(
                {found[p - 1 if p > 0 else p] for p in map(int, rule["BYSETPOS"].split(",")) if abs(p) <= len(found)}
            )
        yield from (d for d in found if d >= first)


def _starts(ev, end):
    """When the event starts, each time it repeats, up to ``end``."""
    start, rule = ev["start"], ev.get("rule")
    if not rule:
        yield start
        return
    timed = isinstance(start, dt.datetime)
    until = _when(rule["UNTIL"], {}) if "UNTIL" in rule else None
    left = int(rule["COUNT"]) if "COUNT" in rule else None
    for day in _dates(start.date() if timed else start, rule):
        at = dt.datetime.combine(day, start.timetz()) if timed else day
        if left == 0 or _instant(at) >= end:
            return
        if until is not None and (
            _instant(at) > _instant(until)
            if isinstance(until, dt.datetime) and timed
            else day > (until.date() if isinstance(until, dt.datetime) else until)
        ):
            return
        yield at
        left = left - 1 if left is not None else None


def _instant(at):
    """The moment something starts: midnight here for an all-day date."""
    return at if isinstance(at, dt.datetime) else dt.datetime.combine(at, dt.time()).astimezone()


def between(text, start, end):
    """[(start, end, all day?, summary)] for what happens between two moments with time zones, in
    order. All times come back in local time."""
    if "BEGIN:VCALENDAR" not in text[:2000].upper():
        raise ValueError("that address doesn't give an iCal calendar")
    all_events = events(text)
    moved = {(e["uid"], _instant(e["moved"])) for e in all_events if "moved" in e}
    out = []
    for ev in all_events:
        all_day = not isinstance(ev["start"], dt.datetime)
        length = ev.get("length") or (
            ev["end"] - ev["start"]
            if "end" in ev and isinstance(ev["end"], dt.datetime) != all_day
            else dt.timedelta(days=1)
            if all_day
            else dt.timedelta(0)
        )
        if ev.get("status", "").upper() == "CANCELLED":
            continue
        skipped = {_instant(d) for d in ev["exdate"]}
        for at in _starts(ev, end):
            begin = _instant(at)
            if begin in skipped or ("moved" not in ev and (ev["uid"], begin) in moved):
                continue
            finish = _instant(at + length)
            if begin < end and (finish > start or begin >= start):
                out.append((begin.astimezone(), finish.astimezone(), all_day, ev["summary"]))
    return sorted(out, key=lambda e: (e[0], not e[2], e[3]))
