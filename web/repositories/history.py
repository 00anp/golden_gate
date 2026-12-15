"""Processing history (Records page)."""
import json
import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class HistoryEntry:
    created_at: str
    username: str
    source_file: str
    total_rows: int
    rows_removed: int
    files_created: int
    companies: tuple[str, ...]
    rules_applied: dict[str, int]
    duration_seconds: float


def add_entry(conn: sqlite3.Connection, entry: HistoryEntry) -> None:
    conn.execute(
        "INSERT INTO history (username, source_file, total_rows, rows_removed, files_created, companies,"
        " rules_applied, duration_seconds) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (entry.username, entry.source_file, entry.total_rows, entry.rows_removed, entry.files_created,
         json.dumps(list(entry.companies)), json.dumps(entry.rules_applied), entry.duration_seconds))


def list_entries(conn: sqlite3.Connection, limit: int = 200) -> list[HistoryEntry]:
    rows = conn.execute("SELECT * FROM history ORDER BY id DESC LIMIT ?", (limit,))
    return [HistoryEntry(
        created_at=r["created_at"], username=r["username"], source_file=r["source_file"],
        total_rows=r["total_rows"], rows_removed=r["rows_removed"], files_created=r["files_created"],
        companies=tuple(json.loads(r["companies"])), rules_applied=json.loads(r["rules_applied"]),
        duration_seconds=r["duration_seconds"]) for r in rows]
