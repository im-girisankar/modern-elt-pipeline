"""Plain-Python DAG runner: generate → ingest → transform → quality.

This is the *tested* orchestrator.  It has zero external dependencies beyond
the core deps (duckdb, pandas, numpy).

An optional Dagster wrapper lives in ``elt/dagster_defs.py`` and is imported
lazily — see that module for details.
"""

from __future__ import annotations

import logging
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb

from elt.generate import generate_events
from elt.ingest import ingest_landing
from elt.quality import CheckConfig, assert_no_failures, run_checks
from elt.transform import run_transforms

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Default quality checks applied to every pipeline run
# ---------------------------------------------------------------------------

DEFAULT_CHECKS: list[CheckConfig] = [
    # events_by_type
    {"check": "row_count_gt_zero", "table": "marts.events_by_type"},
    {"check": "not_null", "table": "marts.events_by_type", "column": "event_type"},
    {"check": "unique_key", "table": "marts.events_by_type", "columns": ["event_type"]},
    # top_repos_by_events
    {"check": "row_count_gt_zero", "table": "marts.top_repos_by_events"},
    {"check": "not_null", "table": "marts.top_repos_by_events", "column": "repo_name"},
    # daily_active_actors
    {"check": "row_count_gt_zero", "table": "marts.daily_active_actors"},
    {"check": "not_null", "table": "marts.daily_active_actors", "column": "event_date"},
]


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------


@dataclass
class PipelineResult:
    """Summary produced by a completed pipeline run."""

    rows_ingested: int
    mart_row_counts: dict[str, int]
    quality_passed: bool
    quality_failures: list[str] = field(default_factory=list)
    landing_dir: str = ""
    db_path: str = ":memory:"
    extra: dict[str, Any] = field(default_factory=dict)

    def summary(self) -> str:
        """Human-readable one-page summary."""
        lines = [
            "=== ELT Pipeline Summary ===",
            f"  Rows ingested : {self.rows_ingested}",
            "  Mart row counts:",
        ]
        for table, cnt in self.mart_row_counts.items():
            lines.append(f"    {table}: {cnt}")
        status = "PASSED" if self.quality_passed else "FAILED"
        lines.append(f"  Quality checks: {status}")
        if self.quality_failures:
            for msg in self.quality_failures:
                lines.append(f"    - {msg}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main runner
# ---------------------------------------------------------------------------


def run_pipeline(
    *,
    n_rows: int = 500,
    seed: int = 42,
    landing_dir: str | Path | None = None,
    db_path: str = ":memory:",
    quality_checks: list[CheckConfig] | None = None,
    raise_on_quality_failure: bool = True,
) -> PipelineResult:
    """Run the full ELT pipeline end-to-end.

    Parameters
    ----------
    n_rows:
        Number of synthetic events to generate.
    seed:
        Random seed for the generator.
    landing_dir:
        Where to write raw JSONL files.  A temp directory is used when
        ``None`` (default).
    db_path:
        DuckDB database path.  Defaults to ``":memory:"``.
    quality_checks:
        List of check configs; defaults to :data:`DEFAULT_CHECKS`.
    raise_on_quality_failure:
        When ``True`` (default) :class:`~elt.quality.QualityError` is raised
        on any failing check.  Set ``False`` to collect failures without
        raising.

    Returns
    -------
    PipelineResult
        Structured summary of the run.
    """
    checks = quality_checks if quality_checks is not None else DEFAULT_CHECKS

    # --- step 1: generate ---------------------------------------------------
    _tmp_ctx = None
    if landing_dir is None:
        _tmp_ctx = tempfile.TemporaryDirectory(prefix="elt_landing_")
        landing_dir = Path(_tmp_ctx.name)
    else:
        landing_dir = Path(landing_dir)

    try:
        logger.info("Generating %d synthetic events (seed=%d) ...", n_rows, seed)
        landing_file = generate_events(landing_dir, n_rows=n_rows, seed=seed)
        logger.info("Landing file: %s", landing_file)

        # --- step 2: ingest -------------------------------------------------
        conn = duckdb.connect(db_path)
        logger.info("Ingesting landing files ...")
        rows_ingested = ingest_landing(landing_dir, conn)
        logger.info("Ingested %d rows", rows_ingested)

        # --- step 3: transform ----------------------------------------------
        logger.info("Running transforms ...")
        mart_counts = run_transforms(conn)
        logger.info("Mart row counts: %s", mart_counts)

        # --- step 4: quality ------------------------------------------------
        logger.info("Running %d quality checks ...", len(checks))
        results = run_checks(conn, checks)
        failures = [r.message for r in results if not r.passed]
        quality_passed = len(failures) == 0

        if raise_on_quality_failure:
            assert_no_failures(results)

        return PipelineResult(
            rows_ingested=rows_ingested,
            mart_row_counts=mart_counts,
            quality_passed=quality_passed,
            quality_failures=failures,
            landing_dir=str(landing_dir),
            db_path=db_path,
        )
    finally:
        if _tmp_ctx is not None:
            _tmp_ctx.cleanup()
