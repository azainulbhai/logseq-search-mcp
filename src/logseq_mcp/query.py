"""Query functions for the Logseq search index.

All functions take a sqlite3.Connection and return structured data (strings)
suitable for MCP tool responses.
"""

import sqlite3
from datetime import datetime


def search(conn: sqlite3.Connection, query: str, limit: int = 20) -> str:
    """Full-text search with BM25 ranking."""
    sql = """
        SELECT p.name, p.type, p.date, p.path, p.size,
               snippet(pages_fts, 1, '>>>', '<<<', '...', 64) as snippet,
               bm25(pages_fts) as rank
        FROM pages_fts
        JOIN pages p ON p.id = pages_fts.rowid
        WHERE pages_fts MATCH ?
        ORDER BY bm25(pages_fts)
        LIMIT ?
    """
    rows = conn.execute(sql, (query, min(limit, 50))).fetchall()

    if not rows:
        return f"No results for: {query}"

    lines = [f'Search results for "{query}" ({len(rows)} hits)\n']
    for i, (name, ptype, date, path, size, snippet, rank) in enumerate(rows, 1):
        date_str = f" ({date})" if date else ""
        snippet_clean = snippet.replace("\n", " ").strip()
        lines.append(f"  {i}. [{ptype}] {name}{date_str}")
        lines.append(f"     Path: {path} | Size: {size} chars")
        lines.append(f"     ...{snippet_clean}...")
        lines.append("")

    return "\n".join(lines)


def search_by_date(
    conn: sqlite3.Connection,
    query: str,
    after: str = "",
    before: str = "",
    limit: int = 20,
) -> str:
    """Full-text search with date range filtering."""
    sql = """
        SELECT p.name, p.type, p.date, p.path, p.size,
               snippet(pages_fts, 1, '>>>', '<<<', '...', 64) as snippet,
               bm25(pages_fts) as rank
        FROM pages_fts
        JOIN pages p ON p.id = pages_fts.rowid
        WHERE pages_fts MATCH ?
    """
    params: list = [query]

    if after:
        sql += " AND p.date >= ?"
        params.append(after)
    if before:
        sql += " AND p.date <= ?"
        params.append(before)

    sql += " ORDER BY bm25(pages_fts) LIMIT ?"
    params.append(min(limit, 50))

    rows = conn.execute(sql, params).fetchall()

    if not rows:
        date_info = ""
        if after:
            date_info += f" after {after}"
        if before:
            date_info += f" before {before}"
        return f"No results for: {query}{date_info}"

    date_info = ""
    if after:
        date_info += f" after {after}"
    if before:
        date_info += f" before {before}"

    lines = [f'Search results for "{query}"{date_info} ({len(rows)} hits)\n']
    for i, (name, ptype, date, path, size, snippet, rank) in enumerate(rows, 1):
        date_str = f" ({date})" if date else ""
        snippet_clean = snippet.replace("\n", " ").strip()
        lines.append(f"  {i}. [{ptype}] {name}{date_str}")
        lines.append(f"     Path: {path} | Size: {size} chars")
        lines.append(f"     ...{snippet_clean}...")
        lines.append("")

    return "\n".join(lines)


def read_page(conn: sqlite3.Connection, name: str) -> str:
    """Read a page by name (exact or partial match)."""
    row = conn.execute(
        "SELECT name, path, type, date, size, content FROM pages "
        "WHERE LOWER(name) = LOWER(?)",
        (name,),
    ).fetchone()

    if not row:
        # Try partial match
        rows = conn.execute(
            "SELECT name, path, type, date, size, content FROM pages "
            "WHERE LOWER(name) LIKE ?",
            (f"%{name.lower()}%",),
        ).fetchall()
        if not rows:
            return f"Page not found: {name}"
        if len(rows) == 1:
            row = rows[0]
        else:
            lines = [f'Multiple matches for "{name}":']
            for r in rows[:20]:
                date_str = f" ({r[3]})" if r[3] else ""
                lines.append(f"  [{r[2]}] {r[0]}{date_str}")
            return "\n".join(lines)

    return (
        f"# {row[0]}\n"
        f"Type: {row[2]} | Date: {row[3] or 'N/A'} | Size: {row[4]} chars | Path: {row[1]}\n"
        f"{'=' * 60}\n\n"
        f"{row[5]}"
    )


def get_backlinks(conn: sqlite3.Connection, topic: str) -> str:
    """Show all pages that link to the given topic."""
    rows = conn.execute(
        """
        SELECT p.name, p.type, p.date, p.path
        FROM backlinks b
        JOIN pages p ON p.id = b.source_id
        WHERE b.target_name = ?
        ORDER BY p.date DESC, p.name
        """,
        (topic,),
    ).fetchall()

    if not rows:
        # Try case-insensitive
        rows = conn.execute(
            """
            SELECT p.name, p.type, p.date, p.path
            FROM backlinks b
            JOIN pages p ON p.id = b.source_id
            WHERE LOWER(b.target_name) = LOWER(?)
            ORDER BY p.date DESC, p.name
            """,
            (topic,),
        ).fetchall()

    if not rows:
        return f"No backlinks found for: {topic}"

    lines = [f"Backlinks to [[{topic}]] ({len(rows)} pages):\n"]
    for name, ptype, date, path in rows:
        date_str = f" ({date})" if date else ""
        lines.append(f"  [{ptype}] {name}{date_str}  --  {path}")

    return "\n".join(lines)


def build_dossier(
    conn: sqlite3.Connection, topic: str, context_lines: int = 5
) -> str:
    """Generate a dossier aggregating all mentions of a topic."""
    sections = []

    # 1. The topic's own page (if it exists)
    own = conn.execute(
        "SELECT name, content, path FROM pages WHERE LOWER(name) = LOWER(?)",
        (topic,),
    ).fetchone()
    if own:
        sections.append(f"## {own[0]} (own page: {own[2]})\n\n{own[1].strip()}")

    # 2. Full-text search matches
    fts_rows = conn.execute(
        """
        SELECT p.name, p.content, p.path, p.date, p.type
        FROM pages_fts
        JOIN pages p ON p.id = pages_fts.rowid
        WHERE pages_fts MATCH ?
        AND LOWER(p.name) != LOWER(?)
        ORDER BY bm25(pages_fts)
        LIMIT 50
        """,
        (topic, topic),
    ).fetchall()

    # 3. Wikilink backlinks
    bl_rows = conn.execute(
        """
        SELECT p.name, p.content, p.path, p.date, p.type
        FROM backlinks b
        JOIN pages p ON p.id = b.source_id
        WHERE LOWER(b.target_name) = LOWER(?)
        ORDER BY p.date DESC
        """,
        (topic,),
    ).fetchall()

    # Merge and dedup by page name
    seen = set()
    if own:
        seen.add(own[0].lower())

    all_mentions = []
    for row in bl_rows:
        key = row[0].lower()
        if key not in seen:
            seen.add(key)
            all_mentions.append(("backlink", row))
    for row in fts_rows:
        key = row[0].lower()
        if key not in seen:
            seen.add(key)
            all_mentions.append(("fts", row))

    # Cap total output size
    total_chars = 0
    max_chars = 50000

    for source_type, (name, content, path, date, ptype) in all_mentions:
        if total_chars > max_chars:
            sections.append(
                f"\n_... output truncated at {max_chars // 1000}KB. "
                f"{len(all_mentions)} total mentions found._"
            )
            break

        text_lines = content.splitlines()
        snippets = []
        topic_lower = topic.lower()

        for i, line in enumerate(text_lines):
            if topic_lower in line.lower():
                start = max(0, i - context_lines)
                end = min(len(text_lines), i + context_lines + 1)
                snippets.append("\n".join(text_lines[start:end]))

        if snippets:
            joined = "\n\n---\n\n".join(snippets)
            date_str = f" ({date})" if date else ""
            tag = "[[backlink]]" if source_type == "backlink" else "text match"
            section = (
                f"## Mentioned in: {name}{date_str} [{tag}]\n"
                f"Source: {path}\n\n{joined}"
            )
            sections.append(section)
            total_chars += len(section)

    header = (
        f"# Dossier: {topic}\n\n"
        f"**Total mentions:** {len(all_mentions)} pages\n"
        f"**Own page exists:** {'Yes' if own else 'No'}\n"
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n---\n\n"
    )

    body = "\n\n---\n\n".join(sections) if sections else "_No content found._"
    return header + body


def get_stats(conn: sqlite3.Connection) -> str:
    """Return graph statistics."""
    total = conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    journals = conn.execute(
        "SELECT COUNT(*) FROM pages WHERE type='journal'"
    ).fetchone()[0]
    pages = conn.execute(
        "SELECT COUNT(*) FROM pages WHERE type='page'"
    ).fetchone()[0]
    total_size = conn.execute("SELECT SUM(size) FROM pages").fetchone()[0] or 0
    unique_targets = conn.execute(
        "SELECT COUNT(DISTINCT target_name) FROM backlinks"
    ).fetchone()[0]
    total_edges = conn.execute("SELECT COUNT(*) FROM backlinks").fetchone()[0]
    date_range = conn.execute(
        "SELECT MIN(date), MAX(date) FROM pages WHERE date IS NOT NULL"
    ).fetchone()

    lines = [
        "Logseq Graph Statistics",
        "=======================",
        f"  Total files indexed: {total}",
        f"  Pages: {pages}",
        f"  Journal entries: {journals}",
        f"  Date range: {date_range[0]} to {date_range[1]}",
        f"  Total content: {total_size / 1024:.0f} KB",
        f"  Unique backlink targets: {unique_targets}",
        f"  Total backlink edges: {total_edges}",
        "",
        "Top 15 most-linked topics:",
    ]

    top = conn.execute(
        """
        SELECT target_name, COUNT(*) as cnt
        FROM backlinks
        GROUP BY target_name
        ORDER BY cnt DESC
        LIMIT 15
        """
    ).fetchall()

    for i, (name, cnt) in enumerate(top, 1):
        has_page = conn.execute(
            "SELECT 1 FROM pages WHERE LOWER(name) = LOWER(?)", (name,)
        ).fetchone()
        marker = " *" if has_page else ""
        lines.append(f"  {i:2d}. {name} ({cnt} links){marker}")

    lines.append("\n  (* = has its own page)")
    return "\n".join(lines)


def list_pages(
    conn: sqlite3.Connection,
    page_type: str = "",
    name_pattern: str = "",
    limit: int = 50,
) -> str:
    """List available pages with optional filtering."""
    sql = "SELECT name, type, date, size FROM pages WHERE 1=1"
    params: list = []

    if page_type:
        sql += " AND type = ?"
        params.append(page_type)
    if name_pattern:
        sql += " AND LOWER(name) LIKE ?"
        params.append(f"%{name_pattern.lower()}%")

    sql += " ORDER BY COALESCE(date, '9999') DESC, name LIMIT ?"
    params.append(min(limit, 200))

    rows = conn.execute(sql, params).fetchall()

    if not rows:
        return "No pages found matching the criteria."

    lines = [f"Pages ({len(rows)} results):\n"]
    for name, ptype, date, size in rows:
        date_str = f" ({date})" if date else ""
        lines.append(f"  [{ptype}] {name}{date_str} — {size} chars")

    return "\n".join(lines)
