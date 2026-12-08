"""``python -m features <family> [--with-deps] [--dry-run] [--sql-root DIR] [--set key=value]``."""
import argparse
from pathlib import Path

from features.runner import SQL_ROOT, run


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m features",
                                description="Run a feature family's SQL steps into crime_features.")
    p.add_argument("family")
    p.add_argument("--with-deps", action="store_true",
                   help="run the families it depends on first (FEATURE_FAMILIES)")
    p.add_argument("--dry-run", action="store_true", help="print the rendered SQL; run nothing")
    p.add_argument("--sql-root", type=Path, default=SQL_ROOT,
                   help="folder holding <family>/NN_<step>.sql (default: src/features)")
    p.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                   help="override a SQL placeholder, e.g. --set features_dataset=scratch")
    args = p.parse_args(argv)
    overrides = {}
    for kv in args.set:
        key, sep, value = kv.partition("=")
        if not sep:
            p.error(f"--set needs KEY=VALUE, got {kv!r}")
        overrides[key] = value
    run(args.family, with_deps=args.with_deps, dry_run=args.dry_run,
        sql_root=args.sql_root, **overrides)


if __name__ == "__main__":
    main()
