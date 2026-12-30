"""Keep ``docs/bigquery_table_log.md`` in step with BigQuery (ADR 0026).

People write the source script, stage, author and description. This script fills in rows,
columns and last-updated, adds a ``TODO`` row for every unlogged table in the project's
datasets, and exits 1 while anything needs attention.

    poetry run python scripts/bigquery_table_log.py                      # refresh every row
    poetry run python scripts/bigquery_table_log.py --check              # report only
    poetry run python scripts/bigquery_table_log.py --only crime_features.bg_transit crime_features.stg_transit

``--only`` limits the run to tables starting with those prefixes, so a PR isn't flagged for
tables another open issue is building.
"""
import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

LOG = REPO / "docs" / "bigquery_table_log.md"
COLUMNS = ["Dataset", "Table", "Rows", "Columns", "Source script", "Stage", "Author",
           "Description", "Last updated"]
STAGES = ("onboarding", "reference", "cleaning", "feature engineering", "model-ready",
          "validation")
REPO_AUTHOR = "Eshan"        # source scripts by this author are paths in this repo
TODO = "TODO"
# Every table in these datasets must be logged. Shared datasets (work_eprashar, fbi_crime,
# us_census_*) hold unrelated tables, so there only the logged ones are checked.
OWNED_DATASETS = ("crime_boundaries", "crime_features", "crime_incidents", "roadway", "transit")

Row = dict[str, str]


def key(row: Row) -> str:
    return f"{row['Dataset']}.{row['Table']}"


def parse(text: str) -> tuple[str, list[Row], str]:
    """Split the document into the text before the table, its rows, and the text after."""
    lines = text.splitlines()
    header = "| " + " | ".join(COLUMNS) + " |"
    start = lines.index(header)
    end = start
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    rows = []
    for line in lines[start + 2:end]:
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if len(cells) != len(COLUMNS):
            raise ValueError(f"expected {len(COLUMNS)} cells, got {len(cells)}: {line}")
        rows.append(dict(zip(COLUMNS, cells)))
    return "\n".join(lines[:start]), rows, "\n".join(lines[end:])


def render(before: str, rows: list[Row], after: str) -> str:
    code = {"Dataset", "Table"}
    out = ["| " + " | ".join(COLUMNS) + " |",
           "|" + "|".join("---:" if c in ("Rows", "Columns") else "---" for c in COLUMNS) + "|"]
    for row in sorted(rows, key=key):
        out.append("| " + " | ".join(f"`{row[c]}`" if c in code else row[c] for c in COLUMNS) + " |")
    return before + "\n" + "\n".join(out) + "\n" + (after + "\n" if after else "")


def refresh(rows: list[Row], live: dict[str, dict], only: tuple[str, ...] = ()) -> list[Row]:
    """Rows with BigQuery's numbers, plus a TODO row per unlogged table in ``live``."""
    out = [{**r, **live[key(r)]["facts"]} if _selected(key(r), only) and key(r) in live else r
           for r in rows]
    for name in sorted(set(live) - {key(r) for r in rows}):
        if _selected(name, only):
            dataset, table = name.split(".")
            out.append({"Dataset": dataset, "Table": table, **live[name]["facts"],
                        "Source script": TODO, "Stage": TODO, "Author": TODO,
                        "Description": live[name]["description"] or TODO})
    return out


def problems(rows: list[Row], live: dict[str, dict], only: tuple[str, ...] = (),
             repo: Path = REPO) -> list[str]:
    found = []
    names = [key(r) for r in rows]
    found += [f"{n}: logged more than once" for n in sorted({n for n in names if names.count(n) > 1})]
    found += [f"{n}: in BigQuery but not in the log" for n in sorted(set(live) - set(names))]
    for row in rows:
        name = key(row)
        if name not in live:
            found.append(f"{name}: in the log but not in BigQuery")
        found += [f"{name}: {c} is not filled in" for c in COLUMNS if row[c] in ("", TODO)]
        if row["Stage"] not in (*STAGES, "", TODO):
            found.append(f"{name}: unknown stage {row['Stage']!r}; use one of {', '.join(STAGES)}")
        if row["Author"] == REPO_AUTHOR and row["Source script"] not in ("", TODO) \
                and not (repo / row["Source script"]).is_file():
            found.append(f"{name}: source script {row['Source script']} does not exist")
    return [p for p in found if _selected(p.split(":")[0], only)]


def _selected(name: str, only: tuple[str, ...]) -> bool:
    return not only or name.startswith(tuple(only))


def fetch_live(rows: list[Row], only: tuple[str, ...] = ()) -> dict[str, dict]:
    """BigQuery facts for every table in the owned datasets plus every logged table."""
    from google.api_core.exceptions import NotFound

    from ingestion.bigquery import client, table_id
    from ingestion.constants import INGEST_SOURCES

    names = {key(r) for r in rows} | {t for s in INGEST_SOURCES.values() for t in s.tables}
    for dataset in OWNED_DATASETS:
        names |= {f"{dataset}.{t.table_id}" for t in client().list_tables(table_id(dataset, "x")[:-2])}
    live = {}
    for name in sorted(n for n in names if _selected(n, only)):
        try:
            t = client().get_table(table_id(*name.split(".")))
        except NotFound:
            continue
        live[name] = {
            "facts": {"Rows": f"{t.num_rows:,}" if t.table_type == "TABLE" else t.table_type.lower(),
                      "Columns": str(len(t.schema)), "Last updated": f"{t.modified:%Y-%m-%d}"},
            "description": " ".join((t.description or "").replace("|", "/").split()),
        }
    return live


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Refresh or check docs/bigquery_table_log.md.")
    p.add_argument("--check", action="store_true", help="report problems without writing the log")
    p.add_argument("--only", nargs="+", default=[], metavar="PREFIX",
                   help="limit to tables whose dataset.table starts with a prefix")
    args = p.parse_args(argv)
    only = tuple(args.only)

    before, rows, after = parse(LOG.read_text())
    live = fetch_live(rows, only)
    if not args.check:
        rows = refresh(rows, live, only)
        LOG.write_text(render(before, rows, after))
    found = problems(rows, live, only)
    print("\n".join(found) if found else f"{len(live)} tables checked, no problems")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
