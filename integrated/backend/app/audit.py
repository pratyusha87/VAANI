import sqlite3
from contextlib import closing
from pathlib import Path


class AuditLog:
    """Local store for application-generated event names and opaque interaction IDs."""

    def __init__(self, path: Path):
        self.path = path

    def append(self, interaction: str, event: str, timestamp: float) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS audit_events ("
                "id INTEGER PRIMARY KEY, interaction TEXT NOT NULL, "
                "event TEXT NOT NULL, timestamp REAL NOT NULL)"
            )
            db.execute(
                "INSERT INTO audit_events (interaction, event, timestamp) VALUES (?, ?, ?)",
                (interaction, event, timestamp),
            )

    def summary(self, events: tuple[str, ...]) -> dict[str, int]:
        counts = dict.fromkeys(events, 0)
        if not self.path.is_file():
            return counts
        with closing(sqlite3.connect(self.path)) as db:
            if not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'audit_events'"
            ).fetchone():
                return counts
            placeholders = ", ".join("?" for _ in events)
            counts.update(db.execute(
                f"SELECT event, COUNT(*) FROM audit_events WHERE event IN ({placeholders}) GROUP BY event",
                events,
            ))
        return counts
