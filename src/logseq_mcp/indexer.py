"""SQLite FTS5 index building for Logseq graphs."""

import logging
import sqlite3
from pathlib import Path

from .parser import (
    clean_content,
    extract_wikilinks,
    iter_md_files,
    page_name,
    parse_journal_date,
)

logger = logging.getLogger(__name__)


def init_db(conn: sqlite3.Connection):
    """Create tables (drops existing ones for clean reindex)."""
    conn.executescript("""
        DROP TABLE IF EXISTS pages_fts;
        DROP TABLE IF EXISTS backlinks;
        DROP TABLE IF EXISTS pages;

        CREATE TABLE pages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            path TEXT NOT NULL,
            type TEXT NOT NULL,
            date TEXT,
            size INTEGER NOT NULL,
            modified_time REAL,
            content TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE pages_fts USING fts5(
            name,
            content,
            content=pages,
            content_rowid=id,
            tokenize='porter unicode61'
        );

        CREATE TABLE backlinks (
            source_id INTEGER NOT NULL,
            target_name TEXT NOT NULL,
            FOREIGN KEY (source_id) REFERENCES pages(id)
        );

        CREATE INDEX idx_backlinks_target ON backlinks(target_name);
        CREATE INDEX idx_pages_name ON pages(name);
        CREATE INDEX idx_pages_date ON pages(date);
        CREATE INDEX idx_pages_type ON pages(type);
    """)


def build_index(graph_path: Path, db_path: Path) -> dict:
    """Scan the graph and build the database from scratch.

    Returns a summary dict with counts.
    """
    if db_path.exists():
        db_path.unlink()

    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=DELETE")
    init_db(conn)

    page_count = 0
    backlink_count = 0

    for rel, full in iter_md_files(graph_path):
        name = page_name(rel)
        raw_text = full.read_text(encoding="utf-8", errors="replace")
        content = clean_content(raw_text)
        file_type = "journal" if str(rel).startswith("journals") else "page"
        date = parse_journal_date(name) if file_type == "journal" else None
        size = len(raw_text)
        mtime = full.stat().st_mtime

        conn.execute(
            "INSERT INTO pages (name, path, type, date, size, modified_time, content) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, str(rel), file_type, date, size, mtime, content),
        )
        page_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        links = extract_wikilinks(raw_text)
        for target in links:
            conn.execute(
                "INSERT INTO backlinks (source_id, target_name) VALUES (?, ?)",
                (page_id, target),
            )
            backlink_count += 1

        page_count += 1

    # Populate FTS index
    conn.execute(
        "INSERT INTO pages_fts(rowid, name, content) "
        "SELECT id, name, content FROM pages"
    )
    conn.commit()

    distinct_targets = conn.execute(
        "SELECT COUNT(DISTINCT target_name) FROM backlinks"
    ).fetchone()[0]
    db_size = db_path.stat().st_size

    conn.close()

    summary = {
        "pages_indexed": page_count,
        "backlink_edges": backlink_count,
        "unique_targets": distinct_targets,
        "db_size_kb": db_size // 1024,
    }
    logger.info("Index built: %s", summary)
    return summary


def ensure_index(graph_path: Path, db_path: Path) -> sqlite3.Connection:
    """Return a DB connection, building the index if it doesn't exist."""
    if not db_path.exists():
        logger.info("No index found, building from scratch...")
        build_index(graph_path, db_path)

    conn = sqlite3.connect(str(db_path))
    # Quick sanity check
    try:
        count = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
        if count == 0:
            conn.close()
            logger.info("Index is empty, rebuilding...")
            build_index(graph_path, db_path)
            conn = sqlite3.connect(str(db_path))
    except sqlite3.OperationalError:
        conn.close()
        logger.info("Index is corrupt, rebuilding...")
        build_index(graph_path, db_path)
        conn = sqlite3.connect(str(db_path))

    return conn
