# modern-elt-pipeline

An end-to-end ELT data pipeline on GitHub-events-style data, powered by DuckDB + pandas — built as a portfolio project for AI/data engineers.

## ELT Flow

```mermaid
flowchart LR
    A[GH Archive\ngharchive.org] -->|fetch_gharchive\n[fetch] extra| B[Landing Dir\n*.jsonl]
    G[Synthetic Generator\ngenerate_events] -->|offline / CI| B
    B -->|ingest.py| C[(DuckDB\nraw_events)]
    C -->|transform.py| D[(staging\nstg_events)]
    D -->|transform.py| E[(marts\nevents_by_type\ntop_repos_by_events\ndaily_active_actors)]
    E -->|quality.py| F{Quality\nChecks}
    F -->|pass| H[Pipeline\nResult]
    F -->|fail| I[QualityError]
```

## Quickstart — offline synthetic run (no network needed)

```bash
pip install duckdb pandas numpy
pip install -e .          # install the package

# Run the full pipeline on 500 synthetic events
elt run --rows 500

# Or via Python
python -m elt.cli run --rows 500 --seed 42
```

## Quickstart — real GH Archive data

```bash
pip install "modern-elt-pipeline[fetch]"

python - <<'EOF'
from elt.generate import fetch_gharchive
from elt.ingest import ingest_landing
from elt.transform import run_transforms
import duckdb, pathlib

landing = pathlib.Path("/tmp/elt_landing")
fetch_gharchive("2024-01-15-12", landing)   # downloads 2024-01-15 12:00 UTC hour

conn = duckdb.connect("/tmp/ghevents.duckdb")
ingest_landing(landing, conn)
run_transforms(conn)
print(conn.execute("SELECT * FROM marts.events_by_type ORDER BY event_count DESC").df())
EOF
```

Real dataset: **GH Archive** — <https://www.gharchive.org/>

## Mart / Schema Reference

### `marts.events_by_type`

| Column | Type | Description |
|---|---|---|
| `event_type` | VARCHAR | GitHub event type (e.g. `PushEvent`) — unique key |
| `event_count` | BIGINT | Total events of this type |

### `marts.top_repos_by_events`

| Column | Type | Description |
|---|---|---|
| `repo_name` | VARCHAR | Repository slug (`owner/name`) |
| `event_count` | BIGINT | Total events; table ordered DESC |
| `unique_actors` | BIGINT | Distinct contributors |

### `marts.daily_active_actors`

| Column | Type | Description |
|---|---|---|
| `event_date` | DATE | Calendar day — unique key |
| `active_actors` | BIGINT | Distinct actor logins on that day |
| `total_events` | BIGINT | Total events on that day |

## Data-Quality Checks

| Check | What it tests |
|---|---|
| `row_count_gt_zero` | Table is not empty |
| `not_null` | Named column has no NULL values |
| `unique_key` | Named column(s) form a unique key |
| `accepted_values` | Column only contains values from a known set |

Checks are run via `elt.quality.run_checks(conn, checks)`.  
`elt.quality.assert_no_failures(results)` raises `QualityError` on any failure.

## Synthetic Generator vs Real Source

| | Synthetic (`generate_events`) | Real (`fetch_gharchive`) |
|---|---|---|
| Network | None — fully offline | Downloads from gharchive.org |
| Determinism | Yes — seeded RNG | No |
| Used in tests/CI | Yes | No |
| Extra required | None | `[fetch]` |
| Output format | JSONL | gzip JSONL |

## Development

```bash
pip install "modern-elt-pipeline[dev]"
pip install -e . --no-deps

python -m ruff check src tests   # lint
python -m pytest                  # test (all offline)
```

## Optional extras

| Extra | Installs | Enables |
|---|---|---|
| `[fetch]` | `requests` | Real GH Archive download |
| `[orchestration]` | `dagster` | `elt.dagster_defs` asset graph |
| `[dbt]` | `dbt-duckdb` | optional dbt mirror (not implemented; tested transforms live in `transform.py`) |
| `[dev]` | `pytest`, `ruff` | Tests and linting |
