"""Tests for elt.ingest — loading JSONL into DuckDB raw_events."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from elt.generate import generate_events
from elt.ingest import ingest_landing


def test_ingest_row_count(tmp_path: Path) -> None:
    """Ingested row count matches generated row count."""
    n = 150
    generate_events(tmp_path, n_rows=n, seed=5)
    conn = duckdb.connect()
    inserted = ingest_landing(tmp_path, conn)
    assert inserted == n


def test_ingest_creates_raw_events_table(tmp_path: Path) -> None:
    """raw_events table is created and queryable after ingest."""
    generate_events(tmp_path, n_rows=10, seed=6)
    conn = duckdb.connect()
    ingest_landing(tmp_path, conn)
    count = conn.execute("SELECT COUNT(*) FROM raw_events").fetchone()[0]
    assert count == 10


def test_ingest_expected_columns(tmp_path: Path) -> None:
    """raw_events has the expected column names."""
    generate_events(tmp_path, n_rows=5, seed=7)
    conn = duckdb.connect()
    ingest_landing(tmp_path, conn)
    cols = {row[0] for row in conn.execute("DESCRIBE raw_events").fetchall()}
    assert {"id", "type", "actor_login", "repo_name", "created_at", "payload"} <= cols


def test_ingest_no_files_raises(tmp_path: Path) -> None:
    """ingest_landing raises when the landing dir contains no matching files."""
    conn = duckdb.connect()
    with pytest.raises(FileNotFoundError):
        ingest_landing(tmp_path, conn)


def test_ingest_truncate(tmp_path: Path) -> None:
    """truncate=True resets the table between loads (idempotent reload)."""
    generate_events(tmp_path, n_rows=20, seed=8)
    conn = duckdb.connect()
    ingest_landing(tmp_path, conn)
    # second load with truncate — should still have 20, not 40
    ingest_landing(tmp_path, conn, truncate=True)
    count = conn.execute("SELECT COUNT(*) FROM raw_events").fetchone()[0]
    assert count == 20


def test_ingest_multiple_files(tmp_path: Path) -> None:
    """Multiple JSONL files in landing dir are all ingested."""
    generate_events(tmp_path, n_rows=30, seed=9, filename="a.jsonl")
    generate_events(tmp_path, n_rows=20, seed=10, filename="b.jsonl")
    conn = duckdb.connect()
    total = ingest_landing(tmp_path, conn)
    assert total == 50
    count = conn.execute("SELECT COUNT(*) FROM raw_events").fetchone()[0]
    assert count == 50
