"""Lightweight data-quality checks for mart and staging tables.

Checks
------
not_null
    Every value in the target column must be non-NULL.
unique_key
    The target column(s) must form a unique key.
row_count_gt_zero
    The table must have at least one row.
accepted_values
    Every value in the target column must be in a known set.

Usage
-----
>>> results = run_checks(conn, checks_config)
>>> assert_no_failures(results)   # raises QualityError on first failure
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import duckdb

# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass
class CheckResult:
    """Outcome of a single data-quality check."""

    name: str
    table: str
    column: str | None
    passed: bool
    message: str
    extra: dict[str, Any] = field(default_factory=dict)


class QualityError(Exception):
    """Raised by :func:`assert_no_failures` when any check fails."""


# ---------------------------------------------------------------------------
# Individual check implementations
# ---------------------------------------------------------------------------


def check_not_null(
    conn: duckdb.DuckDBPyConnection,
    table: str,
    column: str,
) -> CheckResult:
    """Fail if *column* contains any NULL values in *table*."""
    null_count: int = conn.execute(
        f"SELECT COUNT(*) FROM {table} WHERE {column} IS NULL"
    ).fetchone()[0]  # type: ignore[index]

    passed = null_count == 0
    return CheckResult(
        name="not_null",
        table=table,
        column=column,
        passed=passed,
        message=(
            f"OK — no NULLs in {table}.{column}"
            if passed
            else f"FAIL — {null_count} NULL(s) found in {table}.{column}"
        ),
        extra={"null_count": null_count},
    )


def check_unique_key(
    conn: duckdb.DuckDBPyConnection,
    table: str,
    columns: list[str],
) -> CheckResult:
    """Fail if *columns* do not form a unique key in *table*."""
    col_expr = ", ".join(columns)
    dup_count: int = conn.execute(
        f"""
        SELECT COUNT(*) FROM (
            SELECT {col_expr}, COUNT(*) AS n
            FROM {table}
            GROUP BY {col_expr}
            HAVING n > 1
        )
        """
    ).fetchone()[0]  # type: ignore[index]

    passed = dup_count == 0
    col_str = ", ".join(columns)
    return CheckResult(
        name="unique_key",
        table=table,
        column=col_str,
        passed=passed,
        message=(
            f"OK — ({col_str}) is unique in {table}"
            if passed
            else f"FAIL — {dup_count} duplicate key(s) for ({col_str}) in {table}"
        ),
        extra={"duplicate_groups": dup_count},
    )


def check_row_count_gt_zero(
    conn: duckdb.DuckDBPyConnection,
    table: str,
) -> CheckResult:
    """Fail if *table* is empty."""
    row_count: int = conn.execute(
        f"SELECT COUNT(*) FROM {table}"
    ).fetchone()[0]  # type: ignore[index]

    passed = row_count > 0
    return CheckResult(
        name="row_count_gt_zero",
        table=table,
        column=None,
        passed=passed,
        message=(
            f"OK — {table} has {row_count} row(s)"
            if passed
            else f"FAIL — {table} is empty"
        ),
        extra={"row_count": row_count},
    )


def check_accepted_values(
    conn: duckdb.DuckDBPyConnection,
    table: str,
    column: str,
    accepted: list[str],
) -> CheckResult:
    """Fail if *column* contains values outside the *accepted* set."""
    placeholders = ", ".join(f"'{v}'" for v in accepted)
    bad_count: int = conn.execute(
        f"SELECT COUNT(*) FROM {table} WHERE {column} NOT IN ({placeholders})"
    ).fetchone()[0]  # type: ignore[index]

    passed = bad_count == 0
    return CheckResult(
        name="accepted_values",
        table=table,
        column=column,
        passed=passed,
        message=(
            f"OK — all values in {table}.{column} are accepted"
            if passed
            else f"FAIL — {bad_count} row(s) in {table}.{column} have unexpected values"
        ),
        extra={"bad_count": bad_count, "accepted": accepted},
    )


# ---------------------------------------------------------------------------
# Batch runner
# ---------------------------------------------------------------------------


CheckConfig = dict[str, Any]


def run_checks(
    conn: duckdb.DuckDBPyConnection,
    checks: list[CheckConfig],
) -> list[CheckResult]:
    """Run a list of check configurations and return results.

    Each config dict must have a ``"check"`` key naming the check type
    plus the relevant keyword arguments.

    Supported check types: ``not_null``, ``unique_key``,
    ``row_count_gt_zero``, ``accepted_values``.

    Example config
    --------------
    >>> checks = [
    ...     {"check": "not_null",          "table": "marts.events_by_type", "column": "event_type"},
    ...     {"check": "row_count_gt_zero", "table": "marts.events_by_type"},
    ...     {"check": "unique_key",        "table": "marts.events_by_type", "columns": ["event_type"]},
    ... ]
    """
    _dispatch = {
        "not_null": _run_not_null,
        "unique_key": _run_unique_key,
        "row_count_gt_zero": _run_row_count,
        "accepted_values": _run_accepted,
    }
    results: list[CheckResult] = []
    for cfg in checks:
        check_type = cfg.get("check")
        if check_type not in _dispatch:
            raise ValueError(f"Unknown check type: {check_type!r}")
        result = _dispatch[check_type](conn, cfg)
        results.append(result)
    return results


def _run_not_null(conn: duckdb.DuckDBPyConnection, cfg: CheckConfig) -> CheckResult:
    return check_not_null(conn, cfg["table"], cfg["column"])


def _run_unique_key(conn: duckdb.DuckDBPyConnection, cfg: CheckConfig) -> CheckResult:
    return check_unique_key(conn, cfg["table"], cfg["columns"])


def _run_row_count(conn: duckdb.DuckDBPyConnection, cfg: CheckConfig) -> CheckResult:
    return check_row_count_gt_zero(conn, cfg["table"])


def _run_accepted(conn: duckdb.DuckDBPyConnection, cfg: CheckConfig) -> CheckResult:
    return check_accepted_values(conn, cfg["table"], cfg["column"], cfg["accepted"])


# ---------------------------------------------------------------------------
# Assertion helper
# ---------------------------------------------------------------------------


def assert_no_failures(results: list[CheckResult]) -> None:
    """Raise :class:`QualityError` if any check failed.

    Parameters
    ----------
    results:
        List returned by :func:`run_checks`.

    Raises
    ------
    QualityError
        Contains a human-readable summary of every failed check.
    """
    failures = [r for r in results if not r.passed]
    if failures:
        lines = ["Data quality checks FAILED:"]
        for f in failures:
            lines.append(f"  [{f.name}] {f.message}")
        raise QualityError("\n".join(lines))
