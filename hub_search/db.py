"""SQLite FTS5 index for collection search."""

import json
import logging
import re
import sqlite3
from pathlib import Path
from typing import Optional

from .client import CollectionInfo

logger = logging.getLogger(__name__)

_FTS_QUERY_TOKEN = re.compile(r'"(?:[^"]|"")*"|[a-zA-Z0-9_.\x1a\u0080-\U0010ffff]+')

SCHEMA = """
CREATE TABLE IF NOT EXISTS collections (
    fqcn TEXT PRIMARY KEY,
    namespace TEXT NOT NULL,
    name TEXT NOT NULL,
    version TEXT NOT NULL,
    description TEXT,
    tags TEXT,
    contents TEXT,
    content_names TEXT,
    dependencies TEXT,
    download_count INTEGER DEFAULT 0,
    repository TEXT,
    server_name TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS collections_fts USING fts5(
    fqcn,
    namespace,
    name,
    description,
    tags,
    content_names,
    content='collections',
    content_rowid='rowid'
);

CREATE TRIGGER IF NOT EXISTS collections_ai AFTER INSERT ON collections BEGIN
    INSERT INTO collections_fts(rowid, fqcn, namespace, name, description, tags, content_names)
    VALUES (new.rowid, new.fqcn, new.namespace, new.name, new.description, new.tags, new.content_names);
END;

CREATE TRIGGER IF NOT EXISTS collections_ad AFTER DELETE ON collections BEGIN
    INSERT INTO collections_fts(collections_fts, rowid, fqcn, namespace, name, description, tags, content_names)
    VALUES ('delete', old.rowid, old.fqcn, old.namespace, old.name, old.description, old.tags, old.content_names);
END;

CREATE TABLE IF NOT EXISTS index_meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


class SearchDB:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def clear(self, server_name: Optional[str] = None):
        """Remove all indexed data, optionally filtered by server."""
        if server_name:
            self.conn.execute("DELETE FROM collections WHERE server_name = ?", (server_name,))
        else:
            self.conn.execute("DELETE FROM collections")
        self.conn.commit()
        self.conn.execute("INSERT INTO collections_fts(collections_fts) VALUES('rebuild')")
        self.conn.commit()

    def upsert(self, info: CollectionInfo):
        content_names = " ".join(c.get("name", "") for c in info.contents)
        self.conn.execute(
            """INSERT OR REPLACE INTO collections
               (fqcn, namespace, name, version, description, tags, contents,
                content_names, dependencies, download_count, repository, server_name)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                info.fqcn,
                info.namespace,
                info.name,
                info.version,
                info.description,
                " ".join(info.tags),
                json.dumps(info.contents),
                content_names,
                json.dumps(info.dependencies),
                info.download_count,
                info.repository,
                info.server_name,
            ),
        )

    def commit(self):
        self.conn.commit()
        self.conn.execute("INSERT INTO collections_fts(collections_fts) VALUES('rebuild')")
        self.conn.commit()

    def search(self, query: str, limit: int = 20) -> list[dict]:
        """Full-text search across collection names, descriptions, tags, and content names."""
        logger.debug("Search query: %r", query)
        # FTS5 requires quotes around bare terms containing a period.
        fts_query = _FTS_QUERY_TOKEN.sub(
            lambda token: f'"{token[0]}"' if "." in token[0] and not token[0].startswith('"') else token[0],
            query,
        )
        logger.debug("FTS5 query: %r (limit %d)", fts_query, limit)
        rows = self.conn.execute(
            """SELECT c.fqcn, c.version, c.description, c.tags, c.contents,
                      c.repository, c.server_name, c.download_count
               FROM collections_fts f
               JOIN collections c ON c.rowid = f.rowid
               WHERE collections_fts MATCH ?
               ORDER BY rank
               LIMIT ?""",
            (fts_query, limit),
        ).fetchall()
        logger.debug("Search results: %d", len(rows))
        return [dict(r) for r in rows]

    def list_all(self, server_name: Optional[str] = None) -> list[dict]:
        """List all indexed collections."""
        if server_name:
            rows = self.conn.execute(
                "SELECT fqcn, version, description, repository, server_name FROM collections WHERE server_name = ? ORDER BY fqcn",
                (server_name,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT fqcn, version, description, repository, server_name FROM collections ORDER BY fqcn"
            ).fetchall()
        return [dict(r) for r in rows]

    def stats(self) -> dict[str, int]:
        """Return counts per server/repo."""
        rows = self.conn.execute(
            "SELECT server_name, repository, COUNT(*) as count FROM collections GROUP BY server_name, repository"
        ).fetchall()
        return {f"{r['server_name']} ({r['repository']})": r["count"] for r in rows}

    def set_meta(self, key: str, value: str):
        self.conn.execute(
            "INSERT OR REPLACE INTO index_meta (key, value) VALUES (?, ?)", (key, value)
        )
        self.conn.commit()

    def get_meta(self, key: str) -> Optional[str]:
        row = self.conn.execute(
            "SELECT value FROM index_meta WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else None

    def close(self):
        self.conn.close()
