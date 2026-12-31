import json
import sqlite3
from contextlib import contextmanager, closing
from pathlib import Path
from datetime import datetime

VERSION = "1.0"


def dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False)


class Library:
    def __init__(self, root: Path):
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "library.sqlite3"
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS items (
                    id TEXT PRIMARY KEY, platform TEXT, content_id TEXT, created TEXT,
                    data TEXT, snapshot TEXT, UNIQUE(platform,content_id));
                CREATE TABLE IF NOT EXISTS aliases (alias TEXT PRIMARY KEY, id TEXT);
                CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(id UNINDEXED, content, tokenize='trigram');
            """)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            yield db

    def read(self, key: str) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT data FROM items WHERE id=?", (key,)).fetchone()
            return json.loads(row[0]) if row else None

    def cached(self, alias: str) -> str | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT items.id FROM items JOIN aliases USING(id) WHERE alias=? AND json_extract(data,'$.version')=?",
                (alias, VERSION),
            ).fetchone()
            return row[0] if row else None

    def _index(self, db, item):
        content = "\n".join(
            [item.get(k) or "" for k in ("title", "body", "author")]
            + [s["text"] for s in item.get("transcript", [])]
            + item.get("image_text", [])
            + [dump(item["notes"])]
        )
        db.execute("DELETE FROM search WHERE id=?", (item["id"],))
        db.execute("INSERT INTO search VALUES (?,?)", (item["id"], content))

    def save(self, item: dict, aliases: list[str]):
        raw = item.pop("raw", {})
        item.update(
            version=VERSION,
            created_at=datetime.now().astimezone().isoformat(timespec="seconds"),
            favorite=False,
        )
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT data FROM items WHERE id=?", (item["id"],)
            ).fetchone()
            if row:
                prev = json.loads(row[0])
                item["favorite"] = prev["favorite"]
                if prev.get("edited"):
                    item.update(notes=prev["notes"], edited=True)
            db.execute(
                "INSERT OR REPLACE INTO items VALUES (?,?,?,?,?,?)",
                (
                    item["id"],
                    item["platform"],
                    item["content_id"],
                    item["created_at"],
                    dump(item),
                    dump(raw),
                ),
            )
            db.executemany(
                "INSERT OR REPLACE INTO aliases VALUES (?,?)",
                [(a, item["id"]) for a in aliases],
            )
            self._index(db, item)

    def patch(self, key: str, fields: dict):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT data FROM items WHERE id=?", (key,)).fetchone()
            if not row:
                return None
            item = json.loads(row[0])
            item.update(fields)
            if "notes" in fields:
                item["edited"] = True
            db.execute("UPDATE items SET data=? WHERE id=?", (dump(item), key))
            self._index(db, item)
            return item

    def search(
        self,
        q="",
        platform="",
        author="",
        tag="",
        date_from="",
        date_to="",
        favorite=False,
    ):
        sql = """SELECT json_remove(data,'$.body','$.transcript','$.chapters','$.image_text') FROM items WHERE 1"""
        args = []
        if q.strip():
            term = q.strip()
            if len(term) >= 3:
                sql += " AND id IN (SELECT id FROM search WHERE search MATCH ?)"
                args.append('"' + term.replace('"', '""') + '"')
            else:
                sql += " AND id IN (SELECT id FROM search WHERE instr(lower(content),lower(?)))"
                args.append(term)
        for expr, value in [
            ("platform=?", platform),
            ("instr(lower(json_extract(data,'$.author')),lower(?))", author),
            ("EXISTS(SELECT 1 FROM json_each(data,'$.notes.tags') WHERE value=?)", tag),
            ("substr(created,1,10)>=?", date_from),
            ("substr(created,1,10)<=?", date_to),
            ("json_extract(data,'$.favorite')=?", favorite),
        ]:
            if value:
                sql += " AND " + expr
                args.append(value)
        with self.connect() as db:
            return [
                json.loads(row[0])
                for row in db.execute(sql + " ORDER BY created DESC,rowid DESC", args)
            ]
