"""Tests for elt.generate — offline synthetic data generation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from elt.generate import generate_events


def test_generate_creates_file(tmp_path: Path) -> None:
    """generate_events writes a file to the landing dir."""
    out = generate_events(tmp_path, n_rows=50, seed=1)
    assert out.exists(), "Output file was not created"
    assert out.suffix == ".jsonl"


def test_generate_row_count(tmp_path: Path) -> None:
    """The generated file contains exactly n_rows records."""
    n = 123
    out = generate_events(tmp_path, n_rows=n, seed=2)
    lines = [ln for ln in out.read_text().splitlines() if ln.strip()]
    assert len(lines) == n


def test_generate_required_fields(tmp_path: Path) -> None:
    """Each record has the required top-level keys."""
    out = generate_events(tmp_path, n_rows=20, seed=3)
    for line in out.read_text().splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        for key in ("id", "type", "actor", "repo", "created_at", "payload"):
            assert key in record, f"Missing key {key!r} in record"


def test_generate_is_deterministic(tmp_path: Path) -> None:
    """Same seed produces identical output."""
    a = generate_events(tmp_path / "a", n_rows=30, seed=99)
    b = generate_events(tmp_path / "b", n_rows=30, seed=99)
    assert a.read_bytes() == b.read_bytes(), "Output differs with same seed"


def test_generate_different_seeds_differ(tmp_path: Path) -> None:
    """Different seeds produce different output."""
    a = generate_events(tmp_path / "a", n_rows=50, seed=10)
    b = generate_events(tmp_path / "b", n_rows=50, seed=11)
    assert a.read_bytes() != b.read_bytes()


def test_fetch_gharchive_requires_requests(tmp_path: Path) -> None:
    """fetch_gharchive raises ImportError when requests is absent (mocked)."""
    import sys
    import unittest.mock as mock

    # Temporarily hide the requests module
    with mock.patch.dict(sys.modules, {"requests": None}):
        from elt.generate import fetch_gharchive

        with pytest.raises(ImportError, match="requests"):
            fetch_gharchive("2024-01-01-0", tmp_path)
