"""Ingest landing files (JSONL) into DuckDB raw tables.

The raw layer preserves the original structure verbatim; no business logic here.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import duckdb

if TYPE_CHECKING:
    pass

# Raw table DDL — matches the flattened JSON shape produced by generate.py
_RAW_DDL = """
CREATE TABLE IF NOT EXISTS raw_events (
    id          VARCHAR,
    type        VARCHAR,
    actor_login VARCHAR,
    repo_name   VARCHAR,
    created_at  TIMESTAMPTZ,
    payload     JSON
)
"""


def _flatten_json_to_df(path: Path):  # type: ignore[return]
    """Read JSONL and flatten nested actor/repo fields into a pandas DataFrame."""
    import json

    import pandas as pd

    records = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            raw = json.loads(line)
            records.append(
                {
                    "id": raw.get("id"),
                    "type": raw.get("type"),
                    "actor_login": (raw.get("actor") or {}).get("login"),
                    "repo_name": (raw.get("repo") or {}).get("name"),
                    "created_at": raw.get("created_at"),
                    "payload": json.dumps(raw.get("payload")),
                }
            )
    return pd.DataFrame(records)


def ingest_landing(
    landing_dir: str | Path,
    conn: duckdb.DuckDBPyConnection,
    *,
    pattern: str = "*.jsonl",
    truncate: bool = False,
) -> int:
    """Load all JSONL files in *landing_dir* into the ``raw_events`` table.

    Parameters
    ----------
    landing_dir:
        Directory containing ``.jsonl`` files.
    conn:
        Open DuckDB connection (in-memory or file-based).
    pattern:
        Glob pattern for files to ingest (default ``*.jsonl``).
    truncate:
        When ``True`` the table is truncated before loading (idempotent reload).

    Returns
    -------
    int
        Total number of rows inserted across all files.
    """
    landing_dir = Path(landing_dir)
    conn.execute(_RAW_DDL)

    if truncate:
        conn.execute("DELETE FROM raw_events")

    files = sorted(landing_dir.glob(pattern))
    if not files:
        raise FileNotFoundError(f"No files matching '{pattern}' found in {landing_dir}")

    total = 0
    for file in files:
        df = _flatten_json_to_df(file)
        conn.register("_stage", df)
        conn.execute(
            """
            INSERT INTO raw_events
            SELECT
                id,
                type,
                actor_login,
                repo_name,
                created_at::TIMESTAMPTZ,
                payload::JSON
            FROM _stage
            """
        )
        conn.unregister("_stage")
        total += len(df)

    return total
