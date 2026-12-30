import importlib.util
from pathlib import Path

_path = Path(__file__).resolve().parents[1] / "scripts/bigquery_table_log.py"
_spec = importlib.util.spec_from_file_location("bigquery_table_log", _path)
log = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(log)


def _row(name, **changes):
    dataset, table = name.split(".")
    row = dict(zip(log.COLUMNS, [dataset, table, "1", "1", "load.py", "cleaning", "Eshan",
                                 "A table", "2026-01-01"]))
    return {**row, **changes}


def _live(*names):
    facts = {"Rows": "2,000", "Columns": "3", "Last updated": "2026-02-02"}
    return {n: {"facts": facts, "description": ""} for n in names}


def test_refresh_updates_facts_keeps_written_fields_and_adds_todo_rows():
    rows = log.refresh([_row("d.a")], _live("d.a", "d.b"))
    text = log.render("# Log", rows, "after")
    before, parsed, after = log.parse(text)
    assert (before, after) == ("# Log", "after")
    a, b = parsed
    assert (a["Rows"], a["Last updated"], a["Description"]) == ("2,000", "2026-02-02", "A table")
    assert b["Table"] == "b" and b["Stage"] == b["Source script"] == log.TODO


def test_problems_reports_each_kind(tmp_path):
    (tmp_path / "load.py").touch()
    rows = [_row("d.ok"), _row("d.gone"), _row("d.stage", Stage="raw"),
            _row("d.script", **{"Source script": "moved.sql"}), _row("d.todo", Author=log.TODO),
            _row("d.theirs", Author="Jonathan", **{"Source script": "other repo: x.sql"})]
    found = log.problems(rows, _live("d.ok", "d.stage", "d.script", "d.todo", "d.theirs", "d.new"),
                         repo=tmp_path)
    assert sorted(p.split(":")[0] for p in found) == ["d.gone", "d.new", "d.script", "d.stage", "d.todo"]


def test_only_ignores_other_open_issues_tables(tmp_path):
    (tmp_path / "load.py").touch()
    rows, live = [_row("d.bg_transit")], _live("d.bg_transit", "d.bg_roadway")
    only = ("d.bg_transit",)
    assert log.refresh(rows, live, only)[-1]["Table"] == "bg_transit"
    assert log.problems(rows, live, only, repo=tmp_path) == []
