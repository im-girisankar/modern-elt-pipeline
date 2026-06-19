# CLAUDE.md — Modern ELT Pipeline

## Verify / run before marking done

Before reporting completion always run:

```bash
cd D:\Workspace\github\modern-elt-pipeline
python -m ruff check src tests
python -m pytest
```

Both must be green (zero ruff errors, zero pytest failures).

## Architecture decisions locked

| Decision | Rationale |
|---|---|
| DuckDB in-process | No server to spin up; perfect for CI and offline use |
| JSONL landing format | Streamable, appendable, human-readable |
| SQL embedded in `transform.py` | Single tested path; dbt/ mirrors it but is not required |
| Schemas: `staging.*`, `marts.*` | Clean layer separation inside one DuckDB database |
| Raw table: `raw_events` | Flat, verbatim; no business logic in ingest layer |

## Heavy / optional dependencies — ALWAYS lazy-import

- `dagster` — imported only inside `elt/dagster_defs.py`
- `dbt` — never imported by core package
- `requests` — imported only inside `generate.fetch_gharchive()`

The package must be fully importable with only `duckdb pandas numpy` installed.
Tests must run with only `duckdb pandas numpy pytest ruff` installed.

## Mart schema

### `marts.events_by_type`
| Column | Type | Notes |
|---|---|---|
| event_type | VARCHAR | Unique key |
| event_count | BIGINT | Count of events of this type |

### `marts.top_repos_by_events`
| Column | Type | Notes |
|---|---|---|
| repo_name | VARCHAR | e.g. `torvalds/linux` |
| event_count | BIGINT | Total events; ordered DESC |
| unique_actors | BIGINT | Distinct actor logins |

### `marts.daily_active_actors`
| Column | Type | Notes |
|---|---|---|
| event_date | DATE | Unique key |
| active_actors | BIGINT | Distinct actor logins on this day |
| total_events | BIGINT | Total events on this day |

## Data-quality checks

| Check | Tables | Purpose |
|---|---|---|
| `row_count_gt_zero` | all marts | Ensure no mart is empty |
| `not_null` | event_type, repo_name, event_date | Prevent NULL in key fields |
| `unique_key` | event_type (by_type), event_date (daily) | Enforce grain |
| `accepted_values` | ad hoc | Configurable; used in tests to test failure path |

## Real data source

GH Archive: <https://www.gharchive.org/>
Use `elt.generate.fetch_gharchive(hour, landing_dir)` after installing
`pip install "modern-elt-pipeline[fetch]"`.
