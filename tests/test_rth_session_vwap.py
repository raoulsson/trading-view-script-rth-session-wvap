"""Pine-formula replay checks, not a substitute for compiling/running Pine."""

from datetime import datetime, time, timedelta, timezone
import json
import math
from pathlib import Path
import unittest
from zoneinfo import ZoneInfo


def stamp(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc)


def clock(hhmm):
    return time(int(hhmm[:2]), int(hhmm[2:]))


def session_anchor(tm, hours, zone, skip_weekends=False):
    """Port f_sessionAnchor plus the single-window time() membership mask.

    skip_weekends ports the ':23456' day mask ("Skip weekends", on by default in Pine): an
    occurrence counts only when it opens Monday-Friday in its own zone.
    """
    local = tm.astimezone(ZoneInfo(zone))
    start, end = map(clock, hours.split("-"))
    wall = local.time().replace(tzinfo=None)
    inside = (start == end or start <= wall < end) if start <= end else (wall >= start or wall < end)
    if not inside:
        return None
    day = local.date() - timedelta(days=wall < start)
    if skip_weekends and day.weekday() >= 5:
        return None
    return datetime.combine(day, start, tzinfo=ZoneInfo(zone))


def replay(bars, hours="0930-1600", zone="America/New_York", legacy=False, skip_weekends=False, cash=None):
    """Port the existing session price/volume and Welford recurrences.

    cash ports "Follow cash calendar": the reference symbol's daily bars as (open, close) pairs.
    A bar outside every pair is outside the session, as on a holiday or after an early close.
    """
    previous = None
    pv = total = moment = mean = math.nan
    result = []
    for tm, price, volume in bars:
        anchor = session_anchor(tm, hours, zone, skip_weekends)
        if cash is not None and not any(opened <= tm < closed for opened, closed in cash):
            anchor = None
        reset = anchor is not None and (previous is None or (not legacy and anchor != previous))
        old_mean, old_total = mean, total
        weight = math.nan if volume is None else volume
        pv = price * weight if reset else pv + price * weight
        total = weight if reset else total + weight
        mean = pv / total if total != 0 else math.nan
        moment = 0 if reset or (not legacy and old_total == 0) else moment + weight * (price - old_mean) * (price - mean)
        deviation = math.sqrt(moment / total) if total != 0 else math.nan
        result.append((anchor, mean, deviation, reset))
        previous = anchor
    return result


def daily_replay(bars):
    """Port Daily first-bar initialization and the existing second moments."""
    previous = None
    pv = total = square = math.nan
    result = []
    for day, price, weight in bars:
        reset = previous is None or day != previous
        pv = price * weight if reset else pv + price * weight
        total = weight if reset else total + weight
        square = weight * price * price if reset else square + weight * price * price
        mean = pv / total if total else math.nan
        deviation = math.sqrt(max(0, square / total - mean * mean)) if total else math.nan
        result.append((mean, deviation))
        previous = day
    return result


class RthSessionVwapTest(unittest.TestCase):
    def test_regular_only_restarts_after_weekend_and_dst(self):
        bars = [(stamp(tm), price, 1) for tm, price in [
            ("2026-10-30T09:30:00-04:00", 100),
            ("2026-10-30T15:30:00-04:00", 200),
            ("2026-11-02T09:30:00-05:00", 300),
            ("2026-11-02T10:00:00-05:00", 400),
        ]]
        self.assertEqual([row[1] for row in replay(bars)], [100, 150, 300, 350])
        self.assertEqual(replay(bars, legacy=True)[2][1], 200)

    def test_market_zones_and_manila_dst_conversion(self):
        for value, expected in [
            ("2026-03-06T22:30:00+08:00", "2026-03-06T09:30:00-05:00"),
            ("2026-03-09T21:30:00+08:00", "2026-03-09T09:30:00-04:00"),
            ("2026-10-30T21:30:00+08:00", "2026-10-30T09:30:00-04:00"),
            ("2026-11-02T22:30:00+08:00", "2026-11-02T09:30:00-05:00"),
        ]:
            self.assertEqual(session_anchor(stamp(value), "0930-1600", "America/New_York"), stamp(expected))
        for zone, hours, first, second in [
            ("Asia/Tokyo", "0800-1700", "2026-11-02T08:00:00+09:00", "2026-11-03T08:00:00+09:00"),
            ("Europe/London", "0800-1630", "2026-03-27T08:00:00+00:00", "2026-03-30T08:00:00+01:00"),
        ]:
            self.assertEqual([r[3] for r in replay([(stamp(first), 100, 1), (stamp(second), 200, 1)], hours, zone)], [True, True])

    def test_overnight_midnight_year_rollover_and_dst_repeated_hour(self):
        cases = [
            ("2026-12-31T18:00:00-05:00", "2027-01-01T02:00:00-05:00"),
            ("2026-03-07T18:00:00-05:00", "2026-03-08T04:00:00-04:00"),
            ("2026-10-31T18:00:00-04:00", "2026-11-01T01:30:00-04:00"),
            ("2026-10-31T18:00:00-04:00", "2026-11-01T01:30:00-05:00"),
        ]
        for start, later in cases:
            with self.subTest(later=later):
                result = replay([(stamp(start), 100, 1), (stamp(later), 200, 3)], "1800-0930")
                self.assertEqual(result[0][0], result[1][0])
                self.assertFalse(result[1][3])
                self.assertEqual(result[1][1], 175)
        self.assertIsNone(session_anchor(stamp("2026-11-02T09:30:00-05:00"), "1800-0930", "America/New_York"))

    def test_full_day_windows_reset_at_configured_open(self):
        for hours, values, expected in [
            ("1800-1800", ["2026-11-01T18:00:00-05:00", "2026-11-02T00:00:00-05:00", "2026-11-02T18:00:00-05:00"], [True, False, True]),
            ("0000-0000", ["2026-11-01T00:00:00-04:00", "2026-11-01T23:00:00-05:00", "2026-11-02T00:00:00-05:00"], [True, False, True]),
        ]:
            self.assertEqual([r[3] for r in replay([(stamp(tm), 100, 1) for tm in values], hours)], expected)

    def test_skip_weekends_uses_the_opening_day_in_the_session_zone(self):
        for value, hours, zone, expected in [
            ("2026-12-05T10:00:00-05:00", "0930-1600", "America/New_York", False),  # Saturday
            ("2026-12-06T10:00:00-05:00", "0930-1600", "America/New_York", False),  # Sunday
            ("2026-12-07T10:00:00-05:00", "0930-1600", "America/New_York", True),
            ("2026-12-06T18:30:00-05:00", "0800-1700", "Asia/Tokyo", True),  # Monday 08:30 in Tokyo
            ("2026-12-05T02:00:00-05:00", "1800-0930", "America/New_York", True),  # opened Friday
            ("2026-12-06T19:00:00-05:00", "1800-0930", "America/New_York", False),  # opens Sunday
        ]:
            with self.subTest(value=value, hours=hours):
                self.assertEqual(session_anchor(stamp(value), hours, zone, True) is not None, expected)
                self.assertIsNotNone(session_anchor(stamp(value), hours, zone))

    def test_cash_calendar_drops_the_holiday_and_stops_at_the_early_close(self):
        # Thanksgiving 2026: no bar on the 26th, 13:00 close on the 27th.
        cash = [(stamp(opened), stamp(closed)) for opened, closed in [
            ("2026-11-25T09:30:00-05:00", "2026-11-25T16:00:00-05:00"),
            ("2026-11-27T09:30:00-05:00", "2026-11-27T13:00:00-05:00"),
            ("2026-11-30T09:30:00-05:00", "2026-11-30T16:00:00-05:00"),
        ]]
        bars = [(stamp(tm), price, 1) for tm, price in [
            ("2026-11-25T15:30:00-05:00", 100),
            ("2026-11-26T10:00:00-05:00", 900),
            ("2026-11-27T09:30:00-05:00", 200),
            ("2026-11-27T12:30:00-05:00", 300),
            ("2026-11-27T13:00:00-05:00", 900),
            ("2026-11-30T09:30:00-05:00", 400),
        ]]
        rows = replay(bars, skip_weekends=True, cash=cash)
        self.assertEqual([row[0] is not None for row in rows], [True, False, True, True, False, True])
        self.assertEqual([row[3] for row in rows], [True, False, True, False, False, True])
        self.assertEqual([rows[i][1] for i in (0, 2, 3, 5)], [100, 200, 250, 400])

    def test_zero_volume_start_and_missing_volume_recovery(self):
        bars = [(stamp(tm), price, volume) for tm, price, volume in [
            ("2026-11-02T09:30:00-05:00", 10, 0),
            ("2026-11-02T10:00:00-05:00", 15, 0),
            ("2026-11-02T10:30:00-05:00", 20, 2),
            ("2026-11-02T11:00:00-05:00", 30, 2),
            ("2026-11-02T11:30:00-05:00", 25, None),
            ("2026-11-02T12:00:00-05:00", 40, 2),
            ("2026-11-03T09:30:00-05:00", 50, 2),
        ]]
        rows = replay(bars)
        self.assertTrue(math.isnan(rows[0][1]))
        self.assertEqual(rows[2][1:3], (20, 0))
        self.assertEqual(rows[3][1:3], (25, 5))
        self.assertTrue(math.isnan(rows[4][1]) and math.isnan(rows[5][1]))
        self.assertEqual(rows[6][1:3], (50, 0))

    def test_initial_partial_history_and_daily_first_bar(self):
        bars = [(stamp(tm), price, volume) for tm, price, volume in [
            ("2026-11-02T13:00:00-05:00", 100, 1),
            ("2026-11-02T13:30:00-05:00", 200, 3),
            ("2026-11-03T09:30:00-05:00", 300, 2),
        ]]
        self.assertEqual([r[1] for r in replay(bars)], [100, 175, 300])
        self.assertEqual(daily_replay([("day1", 100, 1), ("day1", 200, 3), ("day2", 300, 2)]), [(100, 0), (175, math.sqrt(1875)), (300, 0)])

    def test_synthetic_regular_and_extended_feed_match_independent_groups(self):
        data = json.loads((Path(__file__).parent / "fixtures/synthetic_30m_dst_2026.json").read_text())
        bars = [(datetime.fromtimestamp(row["t"], timezone.utc), (row["h"] + row["l"] + row["c"]) / 3, row["v"]) for row in data["bars"]]
        ny = ZoneInfo("America/New_York")
        regular = [bar for bar in bars if time(9, 30) <= bar[0].astimezone(ny).time().replace(tzinfo=None) < time(16)]
        extended_rows = {tm: row for (tm, _, _), row in zip(bars, replay(bars))}
        buckets = {}
        for (tm, price, volume), row in zip(regular, replay(regular)):
            day = tm.astimezone(ny).date()
            group = buckets.setdefault(day, [])
            group.append((price, volume))
            total = math.fsum(v for _, v in group)
            expected = math.fsum(p * v for p, v in group) / total
            deviation = math.sqrt(math.fsum(v * (p - expected) ** 2 for p, v in group) / total)
            self.assertAlmostEqual(row[1], expected, places=8)
            self.assertAlmostEqual(row[2], deviation, places=7)
            self.assertAlmostEqual(extended_rows[tm][1], expected, places=8)
        self.assertEqual(set(map(str, buckets)), {"2026-10-29", "2026-10-30", "2026-11-02", "2026-11-03"})
        self.assertEqual(len(bars), 210)
        self.assertEqual(len(regular), 52)


if __name__ == "__main__":
    unittest.main()
