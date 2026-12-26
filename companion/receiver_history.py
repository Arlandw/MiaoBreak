"""Local, per-receiver battery measurements. Run on Companion's serial worker."""
from contextlib import closing
from dataclasses import dataclass
import json
import sqlite3


MODES = ("Balanced", "Performance", "Endurance")
TARGETS = ((7.5, 30), (7.5, 0), (30, 9))
DAY = 86400
WEEK = 7 * DAY
LIMIT = 2880


def percent(value):
    return value if type(value) is int and 0 <= value <= 100 else None


def confirmed_modes(radio):
    """A requested mode can take several seconds to reach either satellite."""
    mode = radio.get("mode")
    if type(mode) is not int or mode not in range(len(MODES)):
        return None, None
    links = radio.get("links", (False, False))
    intervals = radio.get("intervals", (None, None))
    latency = radio.get("latencies", (None, None))
    return tuple(mode if links[i] and (intervals[i], latency[i]) == TARGETS[mode] else None
                 for i in range(2))


def rate(seconds, drop):
    minutes = seconds // 60
    if seconds < 1800:
        return "Collecting readings"
    if drop < 2:
        return f"Down {drop} pt in {minutes} min" if drop else f"Steady for {minutes} min"
    return f"↓ {drop * 3600 / seconds:.1f} pts/h  ·  {minutes} min"


@dataclass(frozen=True)
class Snapshot:
    rows: list             # Graph: last day, including older readings without a mode.
    rates: tuple           # Live: uninterrupted time since the last break per slot.
    totals: list           # Week: [mode][slot] = [measured seconds, percentage points lost].


def summarize(records, now):
    totals = [[[0, 0], [0, 0]] for _ in MODES]
    current = [[0, 0], [0, 0]]
    rows = []
    prev = None
    for row in records:
        if row[0] >= now - DAY:
            rows.append(row[:3])
        if prev is not None:
            dt = row[0] - prev[0]
            for i in range(2):
                level, mode = row[1+i], row[3+i]
                before = prev[1+i]
                if (not 0 < dt < 65 or level is None or before is None or level > before
                        or mode not in range(len(MODES)) or prev[3+i] != mode
                        or prev[5+i] != row[5+i]):
                    current[i] = [0, 0]
                    continue
                # Count only adjacent, comparable samples. Pool time, never percentages
                # across sleep, reconnects, mode changes or a rising gauge.
                for counter in (current[i], totals[mode][i]):
                    counter[0] += dt
                    counter[1] += before - level
        prev = row
    rates = tuple("No reading" if prev is None or prev[i+1] is None else
                  "Mode unconfirmed" if prev[i+3] is None else rate(*current[i])
                  for i in range(2))
    return Snapshot(rows[-LIMIT:], rates, totals)


def legacy_rows(path, now):
    """Keep the 0.7 preview's old graph, without guessing historical modes."""
    try:
        with path.open("rb") as file:
            data = json.loads(file.read(256 * 1024))
    except (FileNotFoundError, ValueError, RecursionError):
        return
    if not isinstance(data, list):
        return
    last = now - DAY - 1
    for row in data[-LIMIT:]:
        if not isinstance(row, list) or len(row) != 3:
            continue
        stamp, left, right = row
        if type(stamp) is int and last < stamp <= now:
            yield stamp, percent(left), percent(right)
            last = stamp


class ReceiverHistory:
    """One bounded SQLite log per USB receiver. Never write to old JSON files."""
    def __init__(self, path):
        self.path = path
        self.last = self.snapshot = None

    def record(self, now, levels, modes=(None, None), disconnects=(None, None)):
        sample = (now, *levels, *modes, *disconnects)
        if (self.last and 0 <= now - self.last[0] < 30 and self.last[1:] == sample[1:]):
            return self.snapshot
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with closing(sqlite3.connect(self.path, timeout=.2)) as db, db:
                if self.last is None:
                    db.execute("""CREATE TABLE IF NOT EXISTS samples (
                        stamp INTEGER NOT NULL, a INTEGER, b INTEGER,
                        mode_a INTEGER, mode_b INTEGER, disconnects_a INTEGER, disconnects_b INTEGER
                    )""")
                    db.execute("CREATE INDEX IF NOT EXISTS by_time ON samples(stamp)")
                    if not db.execute("SELECT 1 FROM samples LIMIT 1").fetchone():
                        db.executemany("INSERT INTO samples(stamp,a,b) VALUES(?,?,?)",
                                       legacy_rows(self.path.with_suffix(".json"), now))
                db.execute("DELETE FROM samples WHERE stamp < ?", (now - WEEK,))
                db.execute("DELETE FROM samples WHERE stamp > ?", (now,))
                # A disconnect in the same second must not overwrite the last valid level.
                latest = db.execute("SELECT * FROM samples ORDER BY stamp DESC, rowid DESC LIMIT 1").fetchone()
                if latest != sample:
                    db.execute("INSERT INTO samples VALUES (?,?,?,?,?,?,?)", sample)
                snapshot = summarize(db.execute("SELECT * FROM samples ORDER BY stamp, rowid"), now)
        except sqlite3.Error as exc:
            raise OSError("Could not update receiver history.") from exc
        self.last, self.snapshot = sample, snapshot
        return snapshot
