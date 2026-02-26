"""Logseq Notes MCP Server.

Provides full-text search, backlinks, dossier generation, and more
across a Logseq knowledge graph via the Model Context Protocol.
"""

import logging
import sqlite3
import sys

from mcp.server.fastmcp import FastMCP

from .config import get_config
from .indexer import build_index, ensure_index
from .query import (
    build_dossier,
    get_backlinks,
    get_stats,
    list_pages,
    read_page,
    search,
    search_by_date,
)

# All logging to stderr — stdout is reserved for MCP JSON-RPC
logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="%(asctime)s [%(name)s] %(message)s",
)
logger = logging.getLogger("logseq-mcp")

mcp = FastMCP("logseq-notes")

# Lazy-initialized DB connection
_conn: sqlite3.Connection | None = None
_config = None


def _get_conn() -> sqlite3.Connection:
    """Return the DB connection, building the index on first call."""
    global _conn, _config
    if _conn is None:
        _config = get_config()
        logger.info("Graph path: %s", _config.graph_path)
        logger.info("DB path: %s", _config.db_path)
        _conn = ensure_index(_config.graph_path, _config.db_path)
        count = _conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
        logger.info("Index ready: %d pages", count)
    return _conn


@mcp.tool()
def search_notes(query: str, limit: int = 20) -> str:
    """Search across all Logseq notes using full-text search.

    Supports FTS5 query syntax: AND, OR, NOT operators, and "exact phrase" matching.
    Returns ranked results with contextual snippets.

    Args:
        query: Search query. Supports FTS5 syntax like: meeting AND budget,
               "quarterly review", leadership NOT hiring.
        limit: Maximum number of results (1-50, default 20).
    """
    return search(_get_conn(), query, limit)


@mcp.tool()
def search_notes_by_date(
    query: str,
    after: str = "",
    before: str = "",
    limit: int = 20,
) -> str:
    """Search journal entries within a specific date range.

    Combines full-text search with date filtering. Useful for finding
    what was written about a topic during a specific time period.

    Args:
        query: Search query (FTS5 syntax supported).
        after: Only return results on or after this date (YYYY-MM-DD).
        before: Only return results on or before this date (YYYY-MM-DD).
        limit: Maximum number of results (1-50, default 20).
    """
    return search_by_date(_get_conn(), query, after, before, limit)


@mcp.tool()
def read_note(name: str) -> str:
    """Read the full content of a specific page or journal entry.

    Supports exact match or partial/fuzzy matching. If multiple partial
    matches are found, returns the list of candidates.

    Args:
        name: Page name (exact or partial). For journals, use the date
              like '2026_02_21' or '2026-02-21'.
    """
    return read_page(_get_conn(), name)


@mcp.tool()
def find_backlinks(topic: str) -> str:
    """Find all pages that link to a given topic using [[wiki-links]].

    Shows which pages reference this topic, sorted by date (newest first).

    Args:
        topic: The topic name as it appears in [[...]] links.
    """
    return get_backlinks(_get_conn(), topic)


@mcp.tool()
def topic_dossier(topic: str, context_lines: int = 5) -> str:
    """Generate a comprehensive dossier on a topic.

    Aggregates the topic's own page content, all wiki-link backlinks, and
    full-text search mentions. Provides contextual snippets around each
    mention. Best for getting a complete picture of everything written
    about a person, project, or concept.

    Args:
        topic: Topic name to build dossier for.
        context_lines: Lines of context around each mention (default 5).
    """
    return build_dossier(_get_conn(), topic, context_lines)


@mcp.tool()
def graph_stats() -> str:
    """Get statistics about the Logseq knowledge graph.

    Returns total files, journals, pages, date range, backlink counts,
    and the top 15 most-linked topics.
    """
    return get_stats(_get_conn())


@mcp.tool()
def list_notes(
    page_type: str = "",
    name_pattern: str = "",
    limit: int = 50,
) -> str:
    """List available pages in the Logseq graph.

    Args:
        page_type: Filter by type: 'page', 'journal', or empty for all.
        name_pattern: Filter pages whose name contains this substring.
        limit: Maximum number of pages to list (1-200, default 50).
    """
    return list_pages(_get_conn(), page_type, name_pattern, limit)


@mcp.tool()
def rebuild_index() -> str:
    """Rebuild the search index from scratch.

    Re-scans all Logseq markdown files and rebuilds the SQLite FTS5 index.
    Use this if the index seems stale or after significant changes to the
    knowledge graph.
    """
    global _conn
    if _conn:
        _conn.close()
        _conn = None

    config = get_config()
    summary = build_index(config.graph_path, config.db_path)

    # Reconnect
    _conn = ensure_index(config.graph_path, config.db_path)

    return (
        f"Index rebuilt successfully.\n"
        f"  Pages indexed: {summary['pages_indexed']}\n"
        f"  Backlink edges: {summary['backlink_edges']}\n"
        f"  Unique targets: {summary['unique_targets']}\n"
        f"  Database size: {summary['db_size_kb']} KB"
    )


def main():
    """Entry point for the MCP server."""
    logger.info("Starting Logseq Notes MCP server...")
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
