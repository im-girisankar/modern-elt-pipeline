"""Optional Dagster asset definitions for the ELT pipeline.

This module is intentionally NOT imported by the core package.  It is only
loaded when Dagster is available (``pip install modern-elt-pipeline[orchestration]``).

Usage
-----
Point Dagster at this module::

    dagster dev -m elt.dagster_defs

or reference it in ``dagster_cloud.yaml`` / ``workspace.yaml``.
"""

from __future__ import annotations


def _require_dagster():
    try:
        import dagster  # noqa: F401  # lazy import
    except ImportError as exc:
        raise ImportError(
            "Dagster is not installed.  "
            "Run: pip install 'modern-elt-pipeline[orchestration]'"
        ) from exc
    return dagster


def build_dagster_definitions():
    """Build and return a Dagster ``Definitions`` object.

    Returns
    -------
    dagster.Definitions
        All pipeline assets wired together.
    """
    dagster = _require_dagster()

    @dagster.asset
    def synthetic_events(config: dagster.Config):  # type: ignore[override]
        """Generate synthetic GitHub events to the landing directory."""
        from elt.generate import generate_events

        return generate_events(
            landing_dir=getattr(config, "landing_dir", "/tmp/elt_landing"),
            n_rows=getattr(config, "n_rows", 500),
        )

    @dagster.asset(deps=[synthetic_events])
    def raw_events_table():
        """Ingest landing JSONL into DuckDB raw_events."""
        import duckdb

        from elt.ingest import ingest_landing

        conn = duckdb.connect()
        return ingest_landing("/tmp/elt_landing", conn)

    @dagster.asset(deps=[raw_events_table])
    def mart_tables():
        """Run SQL transforms producing staging + mart tables."""
        import duckdb

        from elt.transform import run_transforms

        conn = duckdb.connect()
        return run_transforms(conn)

    @dagster.asset(deps=[mart_tables])
    def quality_report():
        """Run data-quality checks and surface results."""
        import duckdb

        from elt.pipeline import DEFAULT_CHECKS
        from elt.quality import run_checks

        conn = duckdb.connect()
        return run_checks(conn, DEFAULT_CHECKS)

    return dagster.Definitions(
        assets=[synthetic_events, raw_events_table, mart_tables, quality_report]
    )


# Make this module usable as a Dagster entry point when Dagster IS installed.
try:
    _defs = build_dagster_definitions()
except ImportError:
    _defs = None  # type: ignore[assignment]

__all__ = ["build_dagster_definitions"]
