"""Per-library user edits, independent of the replaceable audio indexes."""

from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
import sys


class Conflict(Exception):
    """The same field was edited in a different window."""


class Unavailable(OSError):
    """The edits database cannot be opened. Never replace it automatically."""


FIELDS = frozenset({"favorite", "tags", "review"})


class Preferences:
    def __init__(self, directory, paths, codes):
        self.file = directory / "preferences.sqlite"
        self.paths = set(paths)
        self.codes = set(codes)
        try:
            with closing(self.connect()) as db:
                db.execute("""CREATE TABLE IF NOT EXISTS edits (
                    path TEXT NOT NULL, field TEXT NOT NULL, value TEXT NOT NULL,
                    source TEXT NOT NULL, updated TEXT NOT NULL,
                    PRIMARY KEY(path, field))""")
                status = db.execute("PRAGMA quick_check(1)").fetchone()[0]
            if status != "ok":
                raise sqlite3.DatabaseError(status)
        except sqlite3.OperationalError as exc:
            # Locked or inaccessible, not necessarily damaged.
            raise Unavailable(
                f"Cannot open your saved edits: {self.file} ({exc}). "
                "Close other Sori Depot windows, check folder permissions and try again."
            ) from exc
        except sqlite3.DatabaseError as exc:
            raise Unavailable(
                f"Your saved edits are damaged: {self.file} ({exc}). No files were changed. "
                "Close Sori Depot and move this file to a backup folder. Then restore an earlier "
                "copy, or start Sori Depot again to create a new file."
            ) from exc

    def connect(self):
        return sqlite3.connect(self.file, timeout=5)

    def validate(self, field, value):
        if field not in FIELDS:
            raise ValueError("Unknown field")
        if value is None:
            return
        if field == "favorite":
            valid = value is True
        elif field == "tags":
            valid = (
                isinstance(value, list)
                and 0 < len(value) <= 150
                and all(isinstance(tag, str) and 0 < len(tag) <= 150 for tag in value)
            )
        else:
            valid = isinstance(value, dict) and (
                (set(value) == {"ucs"} and value["ucs"] in self.codes)
                or (set(value) == {"kept"} and (value["kept"] == "" or value["kept"] in self.codes))
            )
        if not valid:
            raise ValueError("Invalid preference")
        if field == "tags":
            for tag in value:
                tag.encode("utf-8")  # UnicodeEncodeError (a ValueError) on lone surrogates

    def write(self, path, before, changes):
        if not isinstance(changes, dict) or not changes or path not in self.paths:
            raise ValueError("Invalid edit")
        if not isinstance(before, dict) or before.keys() != changes.keys():
            raise ValueError("Expected original values")
        now = datetime.now(timezone.utc).isoformat()
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for field, value in changes.items():
                self.validate(field, value)
                row = db.execute(
                    "SELECT value FROM edits WHERE path=? AND field=?", (path, field)
                ).fetchone()
                current = json.loads(row[0]) if row else None
                if current != before[field] and current != value:
                    raise Conflict()
                # Keep explicit removals so old browser profiles cannot restore them.
                db.execute(
                    "INSERT OR REPLACE INTO edits VALUES (?,?,?,?,?)",
                    (path, field, json.dumps(value), "user", now),
                )

    def migrate(self, entries, source="browser", complete=()):
        """Import old records without replacing user edits.

        complete names the fields whose whole browser record was readable. A snapshot value
        missing from such a record was removed after the snapshot, so it is cleared.
        """
        if not isinstance(entries, dict):
            raise ValueError("Invalid import")
        if not isinstance(complete, (list, tuple)) or any(f not in FIELDS for f in complete):
            raise ValueError("Invalid field list")
        now = datetime.now(timezone.utc).isoformat()
        with closing(self.connect()) as db, db:
            for path, data in entries.items():
                if path not in self.paths:
                    continue
                if not isinstance(data, dict):
                    raise ValueError("Invalid entry")
                for field, value in data.items():
                    self.validate(field, value)
                    db.execute(
                        """INSERT INTO edits VALUES (?,?,?,?,?)
                        ON CONFLICT(path,field) DO UPDATE SET value=excluded.value,
                        source=excluded.source, updated=excluded.updated
                        WHERE edits.source IN ('snapshot','cleared')
                        AND excluded.source='browser'""",
                        (path, field, json.dumps(value), source, now),
                    )
            for field in complete:
                stale = [
                    path
                    for path, in db.execute(
                        "SELECT path FROM edits WHERE field=? AND source='snapshot'", (field,)
                    )
                    if path in self.paths and field not in entries.get(path, {})
                ]
                # Keep a marker so the snapshot is not imported again. Another browser
                # profile that still has a value may replace it.
                db.executemany(
                    """UPDATE edits SET value='null', source='cleared', updated=?
                    WHERE path=? AND field=?""",
                    [(now, path, field) for path in stale],
                )

    def read(self):
        result = {}
        latest = None
        with closing(self.connect()) as db:
            for path, field, raw, updated in db.execute(
                "SELECT path,field,value,updated FROM edits"
            ):
                if path not in self.paths:
                    continue
                if latest is None or latest < updated:
                    latest = updated
                value = json.loads(raw)
                if value is not None:
                    result.setdefault(path, {})[field] = value
        return result, latest


def legacy_mapping(path):
    """Optional legacy files must not block opening an existing library."""
    try:
        value = json.loads(path.read_bytes())
        if isinstance(value, dict):
            return value
    except FileNotFoundError:
        return {}
    except (ValueError, OSError, RecursionError):
        pass
    print(f"Ignoring unreadable {path.name}", file=sys.stderr)
    return {}


def open_library(directory, rows, codes, ids):
    store = Preferences(directory, (r[0] for r in rows), codes)
    old = directory / "agent-picks.json"
    picks = legacy_mapping(old).get("picks")
    if isinstance(picks, dict) and picks:
        entries = {}
        for row, ident in zip(rows, ids):
            item = picks.get(ident)
            if not isinstance(item, dict):
                continue
            fields = {}
            for field in ("tags", "favorite"):
                if item.get(field):
                    try:
                        store.validate(field, item[field])
                    except ValueError:
                        continue
                    fields[field] = item[field]
            if isinstance(item.get("ucs"), str) and item["ucs"] in store.codes:
                fields["review"] = {"ucs": item["ucs"]}
            entries[row[0]] = fields
        store.migrate(entries, "snapshot")
    return store
