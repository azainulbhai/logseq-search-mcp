# logseq-search-mcp

An MCP (Model Context Protocol) server that provides full-text search across a [Logseq](https://logseq.com/) knowledge graph. Designed to be used with Claude Desktop and Claude co-work sessions.

## Tools

| Tool | Description |
|------|-------------|
| `search_notes` | Full-text search with FTS5 syntax (AND, OR, NOT, phrases) |
| `search_notes_by_date` | Search with date range filtering |
| `read_note` | Read full content of a page by name |
| `find_backlinks` | Find all pages linking to a topic via [[wikilinks]] |
| `topic_dossier` | Comprehensive topic aggregation: own page + backlinks + FTS matches |
| `graph_stats` | Index statistics: counts, date range, top linked topics |
| `list_notes` | List available pages with optional type/name filtering |
| `rebuild_index` | Force rebuild the search index from scratch |

## Setup

### Prerequisites

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) package manager
- A Logseq graph directory with markdown files

### Install

```bash
git clone https://github.com/YOUR_USERNAME/logseq-search-mcp.git
cd logseq-search-mcp
uv sync
```

### Configure Claude Desktop

Add to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "logseq-notes": {
      "command": "uv",
      "args": ["--directory", "/path/to/logseq-search-mcp", "run", "logseq-search-mcp"],
      "env": {
        "LOGSEQ_GRAPH_PATH": "/path/to/your/logseq/graph"
      }
    }
  }
}
```

Restart Claude Desktop. The tools will appear in co-work sessions.

### Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `LOGSEQ_GRAPH_PATH` | Yes | Path to the root of your Logseq graph directory |
| `LOGSEQ_DB_PATH` | No | Custom path for the SQLite database (default: `~/.logseq-search-mcp/logseq.db`) |

## How It Works

The server builds a SQLite FTS5 (full-text search) index from all `.md` files in your Logseq graph's `pages/` and `journals/` directories. The index is stored outside the graph directory to avoid sync conflicts.

On the first tool call, the index is built automatically (~5 seconds for ~2000 files). Use `rebuild_index` to manually refresh after major changes.

## License

MIT
