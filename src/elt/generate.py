"""Synthetic GitHub-events generator and optional real GH Archive fetcher.

Offline / CI usage
------------------
Call :func:`generate_events` to produce deterministic synthetic data written
as newline-delimited JSON to a *landing directory*.  No network is required.

Real data (optional)
--------------------
Call :func:`fetch_gharchive` to download a real GH Archive hourly dump.
Requires the ``[fetch]`` extra (``pip install modern-elt-pipeline[fetch]``).
The ``requests`` library is imported lazily so the package stays importable
without it.

GH Archive: https://www.gharchive.org/
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_EVENT_TYPES: list[str] = [
    "PushEvent",
    "PullRequestEvent",
    "IssuesEvent",
    "WatchEvent",
    "ForkEvent",
    "CreateEvent",
    "DeleteEvent",
    "IssueCommentEvent",
    "ReleaseEvent",
]

_REPOS: list[str] = [
    "octocat/Hello-World",
    "torvalds/linux",
    "python/cpython",
    "rust-lang/rust",
    "microsoft/vscode",
    "tensorflow/tensorflow",
    "pytorch/pytorch",
    "openai/openai-python",
    "anthropics/anthropic-sdk-python",
    "duckdb/duckdb",
    "astral-sh/ruff",
    "dagster-io/dagster",
    "apache/spark",
    "apache/arrow",
    "dbt-labs/dbt-core",
]

_ACTORS: list[str] = [
    f"user_{i:04d}" for i in range(1, 201)
]


# ---------------------------------------------------------------------------
# Synthetic generator
# ---------------------------------------------------------------------------


def _make_event(rng: random.Random, ts: datetime) -> dict[str, Any]:
    """Build one synthetic GitHub-event record."""
    event_type = rng.choice(_EVENT_TYPES)
    repo = rng.choice(_REPOS)
    actor = rng.choice(_ACTORS)
    return {
        "id": str(abs(hash((actor, repo, ts.isoformat())))),
        "type": event_type,
        "actor": {"login": actor},
        "repo": {"name": repo},
        "created_at": ts.isoformat(),
        "payload": {
            "action": rng.choice(["opened", "closed", "merged", "created", None]),
            "size": int(rng.expovariate(1 / 5)),  # commit size / PR size proxy
        },
    }


def generate_events(
    landing_dir: str | Path,
    n_rows: int = 500,
    seed: int = 42,
    *,
    start: datetime | None = None,
    filename: str = "events.jsonl",
) -> Path:
    """Generate *n_rows* deterministic synthetic GitHub events as JSONL.

    Parameters
    ----------
    landing_dir:
        Directory where the output file is written (created if absent).
    n_rows:
        Number of event records to generate.
    seed:
        Random seed for full reproducibility.
    start:
        Earliest timestamp; defaults to ``2024-01-01T00:00:00Z``.
    filename:
        Output filename inside *landing_dir*.

    Returns
    -------
    Path
        Absolute path of the written file.
    """
    landing_dir = Path(landing_dir)
    landing_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    np.random.seed(seed)

    if start is None:
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)

    span_seconds = 30 * 24 * 3600  # 30 days
    out_path = landing_dir / filename

    with out_path.open("w", encoding="utf-8") as fh:
        for _ in range(n_rows):
            offset = rng.randint(0, span_seconds)
            ts = start + timedelta(seconds=offset)
            record = _make_event(rng, ts)
            fh.write(json.dumps(record) + "\n")

    return out_path


# ---------------------------------------------------------------------------
# Optional real-data fetcher (requires [fetch] extra)
# ---------------------------------------------------------------------------


def fetch_gharchive(
    hour: str,
    landing_dir: str | Path,
) -> Path:
    """Download one hourly GH Archive dump (requires ``pip install modern-elt-pipeline[fetch]``).

    Parameters
    ----------
    hour:
        UTC hour string in the format ``YYYY-MM-DD-H`` (e.g. ``"2024-01-15-14"``).
    landing_dir:
        Directory where the ``.json.gz`` file is saved.

    Returns
    -------
    Path
        Path to the downloaded gzip file.

    Raises
    ------
    ImportError
        If ``requests`` is not installed.
    RuntimeError
        If the download fails (non-200 HTTP status).
    """
    try:
        import requests  # lazy import — optional dep
    except ImportError as exc:
        raise ImportError(
            "The 'requests' package is required for fetch_gharchive. "
            "Install it with: pip install 'modern-elt-pipeline[fetch]'"
        ) from exc

    url = f"https://data.gharchive.org/{hour}.json.gz"
    landing_dir = Path(landing_dir)
    landing_dir.mkdir(parents=True, exist_ok=True)
    dest = landing_dir / f"{hour}.json.gz"

    response = requests.get(url, stream=True, timeout=60)
    if response.status_code != 200:
        raise RuntimeError(
            f"Failed to fetch {url}: HTTP {response.status_code}"
        )

    with dest.open("wb") as fh:
        for chunk in response.iter_content(chunk_size=65536):
            fh.write(chunk)

    return dest
