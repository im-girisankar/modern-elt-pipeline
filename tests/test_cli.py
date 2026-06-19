"""Tests for elt.cli — command-line interface."""

from __future__ import annotations

import pytest

from elt.cli import main


def test_cli_run_exits_zero(tmp_path) -> None:
    """elt run exits with code 0 on a clean synthetic run."""
    rc = main(["run", "--rows", "50", "--seed", "42", "--landing-dir", str(tmp_path)])
    assert rc == 0


def test_cli_run_no_raise_with_bad_checks(tmp_path, monkeypatch) -> None:
    """elt run --no-raise exits 0 even when quality checks fail (failures printed)."""
    # Monkeypatch run_pipeline to inject a failing check
    from elt import pipeline as pipeline_mod

    original_run = pipeline_mod.run_pipeline

    def _patched_run(**kwargs):
        kwargs["quality_checks"] = [
            {
                "check": "accepted_values",
                "table": "marts.events_by_type",
                "column": "event_type",
                "accepted": ["NonExistent"],
            }
        ]
        kwargs["raise_on_quality_failure"] = False
        return original_run(**kwargs)

    monkeypatch.setattr(pipeline_mod, "run_pipeline", _patched_run)

    rc = main(["run", "--rows", "30", "--no-raise", "--landing-dir", str(tmp_path)])
    assert rc == 0


def test_cli_missing_command_exits_nonzero() -> None:
    """Calling elt without a subcommand exits non-zero."""
    with pytest.raises(SystemExit) as exc_info:
        main([])
    assert exc_info.value.code != 0
