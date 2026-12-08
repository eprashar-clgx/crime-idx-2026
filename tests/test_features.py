from graphlib import CycleError
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from features.constants import FEATURE_FAMILIES, SQL_DEFAULTS, FeatureFamily
from features.parity import Tolerance, compare_frames
from features.runner import SQL_ROOT, TemplateError, family_order, family_steps, plan, render

FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "features_sql"


def _family(root: Path, name: str, *files: str) -> None:
    (root / name).mkdir(parents=True)
    for f in files:
        (root / name / f).write_text("SELECT 1")


# --- templating ---

def test_render_fills_defaults_overrides_and_escaped_braces():
    sql = render("SELECT '{bq_project}', '{features_dataset}', JSON '{{\"a\": 1}}'",
                 features_dataset="scratch")
    assert sql == f"SELECT '{SQL_DEFAULTS['bq_project']}', 'scratch', JSON '{{\"a\": 1}}'"


def test_render_unknown_placeholder_names_the_file():
    with pytest.raises(TemplateError, match=r"x/01_a.sql: unknown placeholder \{nope\}"):
        render("SELECT {nope}", "x/01_a.sql")


def test_render_single_literal_brace_is_an_error():
    with pytest.raises(TemplateError, match="literal braces"):
        render("SELECT JSON '{\"a\": 1}'")


# --- step ordering ---

def test_steps_run_in_prefix_order_not_name_order(tmp_path):
    _family(tmp_path, "fam", "10_alpha.sql", "02_zulu.sql", "README.md")
    assert [(s.order, s.name) for s in family_steps("fam", tmp_path)] == [(2, "zulu"), (10, "alpha")]


@pytest.mark.parametrize("files, match", [
    (("01_a.sql", "1_b.sql"), "must be named"),
    (("01_a.sql", "01_b.sql"), r"more than one step numbered \[1\]"),
    (("README.md",), "no NN_<step>.sql"),
])
def test_bad_step_files_are_rejected(tmp_path, files, match):
    _family(tmp_path, "fam", *files)
    with pytest.raises(ValueError, match=match):
        family_steps("fam", tmp_path)


def test_fixture_family_plan_renders_every_step_in_order():
    steps = plan("fixture", sql_root=FIXTURE_ROOT, features_dataset="scratch")
    assert [s.name for s, _ in steps] == ["stage", "bg"]
    stage_sql, bg_sql = (sql for _, sql in steps)
    assert f"`{SQL_DEFAULTS['bq_project']}.scratch.stg_fixture_stage`" in stage_sql
    assert """JSON '{"source": "fixture"}'""" in bg_sql


def test_family_order_puts_dependencies_first():
    fams = {"city_bgs": FeatureFamily("city_bgs"),
            "transit": FeatureFamily("transit", ("city_bgs",)),
            "neighbourhood": FeatureFamily("neighbourhood", ("transit", "city_bgs"))}
    assert family_order("neighbourhood", fams) == ["neighbourhood"]
    assert family_order("neighbourhood", fams, with_deps=True) == ["city_bgs", "transit", "neighbourhood"]


def test_family_order_rejects_cycles_and_unregistered_dependencies():
    cyclic = {"a": FeatureFamily("a", ("b",)), "b": FeatureFamily("b", ("a",))}
    with pytest.raises(CycleError):
        family_order("a", cyclic, with_deps=True)
    with pytest.raises(KeyError, match="'b'"):
        family_order("a", {"a": FeatureFamily("a", ("b",))}, with_deps=True)


def test_registered_families_have_sql_and_registered_dependencies():
    for name, fam in FEATURE_FAMILIES.items():
        assert fam.name == name
        assert family_steps(name, SQL_ROOT)
        assert set(fam.depends_on) <= FEATURE_FAMILIES.keys()


# --- parity ---

def test_parity_passes_within_tolerance_and_lists_mismatches():
    base = pd.DataFrame({"geoid": ["a", "b", "c"], "dist_m": [100.0, 200.0, np.nan],
                         "label": ["x", "y", None]})
    cand = pd.DataFrame({"geoid": ["c", "b", "a"], "dist_m": [np.nan, 203.0, 100.5],
                         "label": [None, "y", "z"]})
    report = compare_frames(base, cand, tolerances={"dist_m": Tolerance(abs=1.0)})
    assert not report.ok
    assert list(report.mismatches) == ["dist_m", "label"]
    assert report.mismatches["dist_m"]["geoid"].tolist() == ["b"]
    assert report.mismatches["label"].to_dict("records") == [
        {"geoid": "a", "baseline": "x", "candidate": "z"}]

    loose = compare_frames(base, cand, tolerances={"dist_m": Tolerance(rel=0.02)}, columns=["dist_m"])
    assert loose.ok


def test_parity_composite_key_reports_missing_keys_and_columns():
    base = pd.DataFrame({"geoid": ["a", "a", "b"], "category": ["burglary", "robbery", "burglary"],
                         "count": [1, 2, 3], "old": [0, 0, 0]})
    cand = pd.DataFrame({"geoid": ["a", "a", "c"], "category": ["robbery", "burglary", "burglary"],
                         "count": [2, 1, 3], "new": [0, 0, 0]})
    report = compare_frames(base, cand, key=["geoid", "category"])
    assert report.only_in_baseline.to_dict("records") == [{"geoid": "b", "category": "burglary"}]
    assert report.only_in_candidate.to_dict("records") == [{"geoid": "c", "category": "burglary"}]
    assert report.missing_columns == ["old"] and report.extra_columns == ["new"]
    assert "count" not in report.mismatches and not report.ok


def test_parity_rejects_duplicate_keys():
    df = pd.DataFrame({"geoid": ["a", "a"], "v": [1, 2]})
    with pytest.raises(ValueError, match="duplicate keys"):
        compare_frames(df, df)


# --- backend switch ---

def test_pull_source_features_backend_reads_bg_table_and_caches(tmp_path, monkeypatch):
    from regression_modelling.constants import FeatureSource
    from regression_modelling.data_wrangling import sources

    calls = []
    monkeypatch.setattr(sources, "read_bg", lambda fam: calls.append(fam) or pd.DataFrame({"geoid": ["a"]}))
    monkeypatch.setattr(sources, "source_parquet", lambda name: tmp_path / f"{name}.parquet")
    src = FeatureSource(name="roadway", backend="features", location="roadway")
    assert sources.pull_source(src)["geoid"].tolist() == ["a"]
    assert sources.pull_source(src)["geoid"].tolist() == ["a"]
    assert calls == ["roadway"]
