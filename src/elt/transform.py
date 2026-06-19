"""DuckDB SQL transforms: raw → staging → marts.

Layer design
------------
staging.stg_events
    Cleaned, typed view of raw_events (deduped, NULL-safe actor/repo).

marts.events_by_type
    Row count per event type.

marts.top_repos_by_events
    Top repositories ranked by total event volume.

marts.daily_active_actors
    Count of distinct actors per calendar day.

All SQL is embedded here and executed directly against DuckDB so there is no
external dependency on dbt.  An optional dbt project (``dbt/``) mirrors these
transforms but is not required for tests.
"""

from __future__ import annotations

import duckdb

# ---------------------------------------------------------------------------
# DDL / SQL
# ---------------------------------------------------------------------------

_STAGING_SQL = """
CREATE SCHEMA IF NOT EXISTS staging;

CREATE OR REPLACE VIEW staging.stg_events AS
SELECT
    id,
    type                                        AS event_type,
    COALESCE(actor_login, 'unknown')            AS actor_login,
    COALESCE(repo_name,   'unknown/unknown')    AS repo_name,
    created_at::DATE                            AS event_date,
    created_at                                  AS event_ts,
    payload
FROM raw_events
WHERE id IS NOT NULL
  AND type IS NOT NULL
QUALIFY ROW_NUMBER() OVER (PARTITION BY id ORDER BY event_ts) = 1
"""

_MARTS_SQL = """
CREATE SCHEMA IF NOT EXISTS marts;

CREATE OR REPLACE TABLE marts.events_by_type AS
SELECT
    event_type,
    COUNT(*)   AS event_count
FROM staging.stg_events
GROUP BY event_type
ORDER BY event_count DESC;

CREATE OR REPLACE TABLE marts.top_repos_by_events AS
SELECT
    repo_name,
    COUNT(*)         AS event_count,
    COUNT(DISTINCT actor_login) AS unique_actors
FROM staging.stg_events
GROUP BY repo_name
ORDER BY event_count DESC
LIMIT 20;

CREATE OR REPLACE TABLE marts.daily_active_actors AS
SELECT
    event_date,
    COUNT(DISTINCT actor_login) AS active_actors,
    COUNT(*)                    AS total_events
FROM staging.stg_events
GROUP BY event_date
ORDER BY event_date;
"""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def run_transforms(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Execute all staging + mart transforms against *conn*.

    Parameters
    ----------
    conn:
        Open DuckDB connection with ``raw_events`` populated.

    Returns
    -------
    dict[str, int]
        Mapping of mart table name → row count for quick sanity checks.
    """
    conn.execute(_STAGING_SQL)
    conn.execute(_MARTS_SQL)

    mart_tables = [
        "marts.events_by_type",
        "marts.top_repos_by_events",
        "marts.daily_active_actors",
    ]
    return {
        name: conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]  # type: ignore[index]
        for name in mart_tables
    }


def get_mart_df(conn: duckdb.DuckDBPyConnection, table: str):
    """Return the contents of a mart table as a pandas DataFrame.

    Parameters
    ----------
    conn:
        Open DuckDB connection.
    table:
        Fully-qualified table name, e.g. ``"marts.events_by_type"``.
    """

    return conn.execute(f"SELECT * FROM {table}").df()
