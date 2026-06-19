"""Shared pytest fixtures.

All fixtures are offline — no network access required.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from elt.generate import generate_events
from elt.ingest import ingest_landing
from elt.transform import run_transforms


@pytest.fixture
def landing_dir(tmp_path: Path) -> Path:
    """A temporary landing directory with 200 synthetic events."""
    generate_events(tmp_path, n_rows=200, seed=7)
    return tmp_path


@pytest.fixture
def conn_with_raw(landing_dir: Path) -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB connection with raw_events populated."""
    conn = duckdb.connect()
    ingest_landing(landing_dir, conn)
    return conn


@pytest.fixture
def conn_with_marts(conn_with_raw: duckdb.DuckDBPyConnection) -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB with staging + mart tables built."""
    run_transforms(conn_with_raw)
    return conn_with_raw
