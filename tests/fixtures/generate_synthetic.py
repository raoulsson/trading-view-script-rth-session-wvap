"""Write synthetic_30m_dst_2026.json: invented 30m bars on a futures-style session grid.

No market data is involved. The timestamps follow a Sunday-Friday 18:00-17:00 New York
session across the November 2026 DST change; prices and volumes come from a fixed
integer recurrence, so the file is identical on every run and every Python version.
"""

from datetime import datetime, time, timedelta, timezone
import json
from pathlib import Path
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
FIRST = datetime(2026, 10, 29, 0, 0, tzinfo=timezone.utc)
LAST = datetime(2026, 11, 4, 13, 30, tzinfo=timezone.utc)
TICK = 0.25
START_PRICE = 20000.0


def trading(moment):
    """Sunday 18:00 to Friday 17:00 New York, with the daily 17:00-18:00 break."""
    local = moment.astimezone(NEW_YORK)
    wall = local.time().replace(tzinfo=None)
    session_day = (local + timedelta(hours=6)).weekday()  # an evening belongs to the next day
    return session_day < 5 and not time(17) <= wall < time(18)


class Sequence:
    """Linear congruential generator: the same numbers everywhere, no library dependence."""

    def __init__(self, seed):
        self.state = seed

    def below(self, bound):
        self.state = (self.state * 6364136223846793005 + 1442695040888963407) % 2**64
        return (self.state >> 33) % bound


def bars():
    numbers = Sequence(20261101)
    close = START_PRICE
    moment = FIRST
    while moment <= LAST:
        if trading(moment):
            local = moment.astimezone(NEW_YORK).time().replace(tzinfo=None)
            regular = time(9, 30) <= local < time(16)
            opened = close
            close = opened + (numbers.below(161) - 80) * TICK
            high = max(opened, close) + numbers.below(60) * TICK
            low = min(opened, close) - numbers.below(60) * TICK
            volume = (9000 if regular else 1500) + numbers.below(12000 if regular else 4000)
            yield {"t": int(moment.timestamp()), "o": opened, "h": high, "l": low, "c": close, "v": volume}
        moment += timedelta(minutes=30)


if __name__ == "__main__":
    document = {
        "source": "tests/fixtures/generate_synthetic.py",
        "notice": "Synthetic bars. Prices and volumes are invented; this is not market data.",
        "interval": "30m",
        "bars": list(bars()),
    }
    target = Path(__file__).with_name("synthetic_30m_dst_2026.json")
    target.write_text(json.dumps(document, indent=1) + "\n")
    print(f"{target.name}: {len(document['bars'])} bars")
