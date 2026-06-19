"""Tests for elt.quality — data-quality checks (happy path AND failure path).

Critical: tests must assert that bad data causes checks to FAIL loudly.
"""

from __future__ import annotations

import duckdb
import pytest

from elt.quality import (
    CheckResult,
    QualityError,
    assert_no_failures,
    check_accepted_values,
    check_not_null,
    check_row_count_gt_zero,
    check_unique_key,
    run_checks,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def clean_conn() -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB with a small clean sample table."""
    conn = duckdb.connect()
    conn.execute(
        """
        CREATE TABLE sample (
            id      INTEGER,
            label   VARCHAR,
            value   DOUBLE
        )
        """
    )
    conn.execute(
        """
        INSERT INTO sample VALUES
            (1, 'a', 1.0),
            (2, 'b', 2.0),
            (3, 'a', 3.0)
        """
    )
    return conn


@pytest.fixture
def dirty_conn() -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB with intentionally dirty data."""
    conn = duckdb.connect()
    conn.execute(
        """
        CREATE TABLE dirty (
            id      INTEGER,
            label   VARCHAR,
            value   DOUBLE
        )
        """
    )
    conn.execute(
        """
        INSERT INTO dirty VALUES
            (1,    'a',   1.0),
            (2,    NULL,  2.0),   -- NULL in label
            (2,    'b',   3.0),   -- duplicate id
            (3,    'z',   4.0)    -- 'z' is not accepted
        """
    )
    return conn


@pytest.fixture
def empty_conn() -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB with an empty table."""
    conn = duckdb.connect()
    conn.execute("CREATE TABLE empty_table (id INTEGER, name VARCHAR)")
    return conn


# ---------------------------------------------------------------------------
# check_not_null — happy path
# ---------------------------------------------------------------------------


def test_not_null_passes_on_clean(clean_conn: duckdb.DuckDBPyConnection) -> None:
    result = check_not_null(clean_conn, "sample", "label")
    assert result.passed


def test_not_null_returns_check_result(clean_conn: duckdb.DuckDBPyConnection) -> None:
    result = check_not_null(clean_conn, "sample", "id")
    assert isinstance(result, CheckResult)
    assert result.name == "not_null"


# ---------------------------------------------------------------------------
# check_not_null — FAILURE path (deliberately bad input)
# ---------------------------------------------------------------------------


def test_not_null_FAILS_on_null_values(dirty_conn: duckdb.DuckDBPyConnection) -> None:
    """check_not_null must detect and report NULLs in dirty data."""
    result = check_not_null(dirty_conn, "dirty", "label")
    assert not result.passed, "Expected check to FAIL — label contains NULLs"
    assert result.extra["null_count"] == 1
    assert "FAIL" in result.message


# ---------------------------------------------------------------------------
# check_unique_key — happy path
# ---------------------------------------------------------------------------


def test_unique_key_passes_on_clean(clean_conn: duckdb.DuckDBPyConnection) -> None:
    result = check_unique_key(clean_conn, "sample", ["id"])
    assert result.passed


# ---------------------------------------------------------------------------
# check_unique_key — FAILURE path
# ---------------------------------------------------------------------------


def test_unique_key_FAILS_on_duplicates(dirty_conn: duckdb.DuckDBPyConnection) -> None:
    """check_unique_key must detect duplicate keys in dirty data."""
    result = check_unique_key(dirty_conn, "dirty", ["id"])
    assert not result.passed, "Expected check to FAIL — id=2 is duplicated"
    assert result.extra["duplicate_groups"] >= 1
    assert "FAIL" in result.message


# ---------------------------------------------------------------------------
# check_row_count_gt_zero — happy path
# ---------------------------------------------------------------------------


def test_row_count_passes_on_populated(clean_conn: duckdb.DuckDBPyConnection) -> None:
    result = check_row_count_gt_zero(clean_conn, "sample")
    assert result.passed
    assert result.extra["row_count"] == 3


# ---------------------------------------------------------------------------
# check_row_count_gt_zero — FAILURE path
# ---------------------------------------------------------------------------


def test_row_count_FAILS_on_empty_table(empty_conn: duckdb.DuckDBPyConnection) -> None:
    """check_row_count_gt_zero must FAIL when the table is empty."""
    result = check_row_count_gt_zero(empty_conn, "empty_table")
    assert not result.passed, "Expected check to FAIL — table is empty"
    assert result.extra["row_count"] == 0
    assert "FAIL" in result.message


# ---------------------------------------------------------------------------
# check_accepted_values — happy path
# ---------------------------------------------------------------------------


def test_accepted_values_passes_on_clean(clean_conn: duckdb.DuckDBPyConnection) -> None:
    result = check_accepted_values(clean_conn, "sample", "label", ["a", "b"])
    assert result.passed


# ---------------------------------------------------------------------------
# check_accepted_values — FAILURE path
# ---------------------------------------------------------------------------


def test_accepted_values_FAILS_on_unexpected_value(
    dirty_conn: duckdb.DuckDBPyConnection,
) -> None:
    """check_accepted_values must detect values outside the accepted set."""
    result = check_accepted_values(dirty_conn, "dirty", "label", ["a", "b"])
    assert not result.passed, "Expected check to FAIL — 'z' is not in ['a', 'b']"
    assert result.extra["bad_count"] >= 1
    assert "FAIL" in result.message


# ---------------------------------------------------------------------------
# run_checks — batch runner
# ---------------------------------------------------------------------------


def test_run_checks_all_pass(clean_conn: duckdb.DuckDBPyConnection) -> None:
    checks = [
        {"check": "not_null", "table": "sample", "column": "id"},
        {"check": "row_count_gt_zero", "table": "sample"},
        {"check": "unique_key", "table": "sample", "columns": ["id"]},
    ]
    results = run_checks(clean_conn, checks)
    assert all(r.passed for r in results)


def test_run_checks_mixed_pass_fail(dirty_conn: duckdb.DuckDBPyConnection) -> None:
    """Batch runner collects both passing and failing results."""
    checks = [
        {"check": "row_count_gt_zero", "table": "dirty"},          # should PASS
        {"check": "not_null", "table": "dirty", "column": "label"}, # should FAIL
        {"check": "unique_key", "table": "dirty", "columns": ["id"]},  # should FAIL
    ]
    results = run_checks(dirty_conn, checks)
    assert results[0].passed is True
    assert results[1].passed is False
    assert results[2].passed is False


def test_run_checks_unknown_type_raises(clean_conn: duckdb.DuckDBPyConnection) -> None:
    with pytest.raises(ValueError, match="Unknown check type"):
        run_checks(clean_conn, [{"check": "nonexistent_check", "table": "sample"}])


# ---------------------------------------------------------------------------
# assert_no_failures
# ---------------------------------------------------------------------------


def test_assert_no_failures_passes_silently(clean_conn: duckdb.DuckDBPyConnection) -> None:
    checks = [{"check": "row_count_gt_zero", "table": "sample"}]
    results = run_checks(clean_conn, checks)
    assert_no_failures(results)  # must not raise


def test_assert_no_failures_RAISES_on_bad_data(dirty_conn: duckdb.DuckDBPyConnection) -> None:
    """assert_no_failures must raise QualityError when any check fails."""
    checks = [
        {"check": "not_null", "table": "dirty", "column": "label"},
    ]
    results = run_checks(dirty_conn, checks)
    with pytest.raises(QualityError) as exc_info:
        assert_no_failures(results)
    assert "FAIL" in str(exc_info.value)


def test_quality_error_message_lists_all_failures(
    dirty_conn: duckdb.DuckDBPyConnection,
) -> None:
    """QualityError message enumerates every failing check."""
    checks = [
        {"check": "not_null", "table": "dirty", "column": "label"},
        {"check": "unique_key", "table": "dirty", "columns": ["id"]},
    ]
    results = run_checks(dirty_conn, checks)
    with pytest.raises(QualityError) as exc_info:
        assert_no_failures(results)
    msg = str(exc_info.value)
    assert "not_null" in msg
    assert "unique_key" in msg
