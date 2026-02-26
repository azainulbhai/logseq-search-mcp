"""Configuration management via environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Config:
    graph_path: Path
    db_path: Path


def get_config() -> Config:
    """Build config from environment variables.

    LOGSEQ_GRAPH_PATH (required): Path to the Logseq graph directory.
    LOGSEQ_DB_PATH (optional): Path to store the SQLite database.
        Defaults to ~/.logseq-search-mcp/logseq.db
    """
    graph_str = os.environ.get("LOGSEQ_GRAPH_PATH")
    if not graph_str:
        raise RuntimeError(
            "LOGSEQ_GRAPH_PATH environment variable is required. "
            "Set it to the root of your Logseq graph directory."
        )

    graph_path = Path(graph_str)
    if not graph_path.is_dir():
        raise RuntimeError(f"LOGSEQ_GRAPH_PATH does not exist: {graph_path}")

    db_str = os.environ.get("LOGSEQ_DB_PATH")
    if db_str:
        db_path = Path(db_str)
    else:
        db_dir = Path.home() / ".logseq-search-mcp"
        db_dir.mkdir(parents=True, exist_ok=True)
        db_path = db_dir / "logseq.db"

    return Config(graph_path=graph_path, db_path=db_path)
