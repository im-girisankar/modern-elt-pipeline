"""CLI entry point: ``python -m elt.cli run [--rows N] [--seed N] [--db PATH]``.

Also exposed as the ``elt`` console script via pyproject.toml.
"""

from __future__ import annotations

import argparse
import sys


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="elt",
        description="Modern ELT Pipeline — synthetic GitHub events → DuckDB marts",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Run the full ELT pipeline")
    run_p.add_argument(
        "--rows",
        type=int,
        default=500,
        metavar="N",
        help="Number of synthetic events to generate (default: 500)",
    )
    run_p.add_argument(
        "--seed",
        type=int,
        default=42,
        metavar="N",
        help="Random seed for the generator (default: 42)",
    )
    run_p.add_argument(
        "--db",
        default=":memory:",
        metavar="PATH",
        help="DuckDB database path (default: :memory:)",
    )
    run_p.add_argument(
        "--landing-dir",
        default=None,
        metavar="DIR",
        help="Landing directory for JSONL files (default: auto temp dir)",
    )
    run_p.add_argument(
        "--no-raise",
        action="store_true",
        help="Print quality failures instead of raising on them",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the ``elt`` console script.

    Parameters
    ----------
    argv:
        Argument list (defaults to ``sys.argv[1:]``).

    Returns
    -------
    int
        Exit code (0 = success, 1 = quality failure, 2 = error).
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        return _cmd_run(args)

    parser.print_help()
    return 2


def _cmd_run(args: argparse.Namespace) -> int:
    from elt.pipeline import run_pipeline
    from elt.quality import QualityError

    print(f"Starting ELT pipeline: rows={args.rows}, seed={args.seed}, db={args.db}")

    try:
        result = run_pipeline(
            n_rows=args.rows,
            seed=args.seed,
            landing_dir=args.landing_dir,
            db_path=args.db,
            raise_on_quality_failure=not args.no_raise,
        )
    except QualityError as exc:
        print(f"\nQuality checks FAILED:\n{exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"\nPipeline error: {exc}", file=sys.stderr)
        return 2

    print(result.summary())
    return 0


if __name__ == "__main__":
    sys.exit(main())
