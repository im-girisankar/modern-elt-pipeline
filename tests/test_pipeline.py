"""Integration tests for elt.pipeline — end-to-end pipeline runner.

All tests use synthetic data; no network or cloud services required.
"""

from __future__ import annotations

import pytest

from elt.pipeline import PipelineResult, run_pipeline
from elt.quality import QualityError

# ---------------------------------------------------------------------------
# Happy-path end-to-end
# ---------------------------------------------------------------------------


def test_pipeline_runs_end_to_end(tmp_path) -> None:
    """Full generate→ingest→transform→quality pipeline completes without error."""
    result = run_pipeline(n_rows=100, seed=42, landing_dir=tmp_path / "landing")
    assert isinstance(result, PipelineResult)


def test_pipeline_ingests_expected_rows(tmp_path) -> None:
    """rows_ingested matches n_rows passed to run_pipeline."""
    result = run_pipeline(n_rows=150, seed=1, landing_dir=tmp_path / "landing")
    assert result.rows_ingested == 150


def test_pipeline_mart_counts_are_positive(tmp_path) -> None:
    """All mart tables have at least one row after a successful run."""
    result = run_pipeline(n_rows=200, seed=2, landing_dir=tmp_path / "landing")
    for table, count in result.mart_row_counts.items():
        assert count > 0, f"Mart table {table} is empty"


def test_pipeline_quality_passes(tmp_path) -> None:
    """Quality checks all pass on clean synthetic data."""
    result = run_pipeline(n_rows=300, seed=3, landing_dir=tmp_path / "landing")
    assert result.quality_passed is True
    assert result.quality_failures == []


def test_pipeline_produces_all_three_marts(tmp_path) -> None:
    """All three expected mart tables appear in the result."""
    result = run_pipeline(n_rows=100, seed=4, landing_dir=tmp_path / "landing")
    expected = {
        "marts.events_by_type",
        "marts.top_repos_by_events",
        "marts.daily_active_actors",
    }
    assert expected <= set(result.mart_row_counts.keys())


# ---------------------------------------------------------------------------
# Failure path — bad quality checks
# ---------------------------------------------------------------------------


def test_pipeline_raises_on_quality_failure(tmp_path) -> None:
    """run_pipeline raises QualityError when a check fails and raise_on_quality_failure=True."""
    # Inject a check that will always fail (accepted_values on a column with many values)
    bad_checks = [
        {
            "check": "accepted_values",
            "table": "marts.events_by_type",
            "column": "event_type",
            "accepted": ["NonExistentEventType"],  # guaranteed to fail
        }
    ]
    with pytest.raises(QualityError):
        run_pipeline(
            n_rows=100,
            seed=5,
            landing_dir=tmp_path / "landing",
            quality_checks=bad_checks,
            raise_on_quality_failure=True,
        )


def test_pipeline_no_raise_collects_failures(tmp_path) -> None:
    """raise_on_quality_failure=False collects failures without raising."""
    bad_checks = [
        {
            "check": "accepted_values",
            "table": "marts.events_by_type",
            "column": "event_type",
            "accepted": ["NonExistentEventType"],
        }
    ]
    result = run_pipeline(
        n_rows=100,
        seed=6,
        landing_dir=tmp_path / "landing",
        quality_checks=bad_checks,
        raise_on_quality_failure=False,
    )
    assert result.quality_passed is False
    assert len(result.quality_failures) > 0


# ---------------------------------------------------------------------------
# Pipeline result summary
# ---------------------------------------------------------------------------


def test_pipeline_summary_contains_key_info(tmp_path) -> None:
    """PipelineResult.summary() includes row count and mart names."""
    result = run_pipeline(n_rows=50, seed=7, landing_dir=tmp_path / "landing")
    summary = result.summary()
    assert "50" in summary
    assert "events_by_type" in summary
    assert "daily_active_actors" in summary
