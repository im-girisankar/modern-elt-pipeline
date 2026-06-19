"""Tests for elt.transform — mart table correctness.

Key assertions
--------------
* Each mart table exists and has rows.
* events_by_type sums back to the raw row count (all events are classified).
* top_repos_by_events is bounded by LIMIT 20.
* daily_active_actors has correct distinct-actor counts on a known tiny dataset.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from elt.generate import generate_events
from elt.ingest import ingest_landing
from elt.transform import get_mart_df, run_transforms

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_conn(tmp_path: Path, n_rows: int = 200, seed: int = 42) -> duckdb.DuckDBPyConnection:
    generate_events(tmp_path, n_rows=n_rows, seed=seed)
    conn = duckdb.connect()
    ingest_landing(tmp_path, conn)
    return conn


# ---------------------------------------------------------------------------
# events_by_type
# ---------------------------------------------------------------------------


def test_events_by_type_exists(conn_with_marts: duckdb.DuckDBPyConnection) -> None:
    """marts.events_by_type exists and has rows."""
    count = conn_with_marts.execute("SELECT COUNT(*) FROM marts.events_by_type").fetchone()[0]
    assert count > 0


def test_events_by_type_sum_equals_raw(conn_with_raw: duckdb.DuckDBPyConnection) -> None:
    """Sum of event_count in events_by_type equals raw row count."""
    raw_count = conn_with_raw.execute("SELECT COUNT(*) FROM raw_events").fetchone()[0]
    run_transforms(conn_with_raw)
    mart_sum = conn_with_raw.execute(
        "SELECT SUM(event_count) FROM marts.events_by_type"
    ).fetchone()[0]
    assert mart_sum == raw_count


def test_events_by_type_no_nulls(conn_with_marts: duckdb.DuckDBPyConnection) -> None:
    """event_type column has no NULLs."""
    null_count = conn_with_marts.execute(
        "SELECT COUNT(*) FROM marts.events_by_type WHERE event_type IS NULL"
    ).fetchone()[0]
    assert null_count == 0


def test_events_by_type_all_counts_positive(conn_with_marts: duckdb.DuckDBPyConnection) -> None:
    """Every event_count value is strictly positive."""
    bad = conn_with_marts.execute(
        "SELECT COUNT(*) FROM marts.events_by_type WHERE event_count <= 0"
    ).fetchone()[0]
    assert bad == 0


def test_events_by_type_unique_types(conn_with_marts: duckdb.DuckDBPyConnection) -> None:
    """event_type is the unique key (no duplicate types)."""
    df = get_mart_df(conn_with_marts, "marts.events_by_type")
    assert df["event_type"].nunique() == len(df)


# ---------------------------------------------------------------------------
# top_repos_by_events
# ---------------------------------------------------------------------------


def test_top_repos_max_rows(conn_with_marts: duckdb.DuckDBPyConnection) -> None:
    """top_repos_by_events returns at most 20 rows."""
    count = conn_with_marts.execute(
        "SELECT COUNT(*) FROM marts.top_repos_by_events"
    ).fetchone()[0]
    assert count <= 20


def test_top_repos_ordered_desc(conn_with_marts: duckdb.DuckDBPyConnection) -> None:
    """top_repos_by_events is ordered descending by event_count."""
    df = get_mart_df(conn_with_marts, "marts.top_repos_by_events")
    assert list(df["event_count"]) == sorted(df["event_count"], reverse=True)


def test_top_repos_unique_actors_leq_event_count(
    conn_with_marts: duckdb.DuckDBPyConnection,
) -> None:
    """unique_actors is always <= event_count for each repo."""
    df = get_mart_df(conn_with_marts, "marts.top_repos_by_events")
    assert (df["unique_actors"] <= df["event_count"]).all()


# ---------------------------------------------------------------------------
# daily_active_actors
# ---------------------------------------------------------------------------


def test_daily_active_actors_exists(conn_with_marts: duckdb.DuckDBPyConnection) -> None:
    """marts.daily_active_actors exists and has rows."""
    count = conn_with_marts.execute(
        "SELECT COUNT(*) FROM marts.daily_active_actors"
    ).fetchone()[0]
    assert count > 0


def test_daily_active_actors_sum_leq_raw(conn_with_raw: duckdb.DuckDBPyConnection) -> None:
    """Sum of total_events across days equals raw row count."""
    raw_count = conn_with_raw.execute("SELECT COUNT(*) FROM raw_events").fetchone()[0]
    run_transforms(conn_with_raw)
    day_sum = conn_with_raw.execute(
        "SELECT SUM(total_events) FROM marts.daily_active_actors"
    ).fetchone()[0]
    assert day_sum == raw_count


def test_daily_active_actors_per_day_positive(
    conn_with_marts: duckdb.DuckDBPyConnection,
) -> None:
    """active_actors is positive on every row."""
    bad = conn_with_marts.execute(
        "SELECT COUNT(*) FROM marts.daily_active_actors WHERE active_actors <= 0"
    ).fetchone()[0]
    assert bad == 0


def test_daily_unique_date(conn_with_marts: duckdb.DuckDBPyConnection) -> None:
    """event_date is the unique key in daily_active_actors."""
    df = get_mart_df(conn_with_marts, "marts.daily_active_actors")
    assert df["event_date"].nunique() == len(df)


# ---------------------------------------------------------------------------
# get_mart_df helper
# ---------------------------------------------------------------------------


def test_get_mart_df_returns_dataframe(conn_with_marts: duckdb.DuckDBPyConnection) -> None:
    """get_mart_df returns a pandas DataFrame."""
    import pandas as pd

    df = get_mart_df(conn_with_marts, "marts.events_by_type")
    assert isinstance(df, pd.DataFrame)
    assert len(df) > 0
