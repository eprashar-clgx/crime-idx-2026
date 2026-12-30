from graphlib import CycleError
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from features.constants import FEATURE_FAMILIES, SQL_DEFAULTS, FeatureFamily
from features.data_diff import Tolerance, diff_frames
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
        assert plan(name, sql_root=SQL_ROOT)   # has steps, and every placeholder is known
        assert set(fam.depends_on) <= FEATURE_FAMILIES.keys()


@pytest.mark.parametrize("name", FEATURE_FAMILIES)
def test_registered_family_sql_renders(name):
    assert all("{" not in sql for _, sql in plan(name))


def test_sources_read_from_sql_have_every_column_in_the_family_output():
    from regression_modelling.constants import FEATURE_SOURCES

    for src in FEATURE_SOURCES.values():
        if src.backend == "features":
            sql = plan(src.location)[-1][1]
            assert f".bg_{src.location}`" in sql
            assert [c for c in src.feature_cols if c not in sql] == []


# --- data diff ---

def test_data_diff_passes_within_tolerance_and_lists_mismatches():
    base = pd.DataFrame({"geoid": ["a", "b", "c"], "dist_m": [100.0, 200.0, np.nan],
                         "label": ["x", "y", None]})
    cand = pd.DataFrame({"geoid": ["c", "b", "a"], "dist_m": [np.nan, 203.0, 100.5],
                         "label": [None, "y", "z"]})
    report = diff_frames(base, cand, tolerances={"dist_m": Tolerance(abs=1.0)})
    assert not report.ok
    assert list(report.mismatches) == ["dist_m", "label"]
    assert report.mismatches["dist_m"]["geoid"].tolist() == ["b"]
    assert report.mismatches["label"].to_dict("records") == [
        {"geoid": "a", "legacy": "x", "new": "z"}]

    loose = diff_frames(base, cand, tolerances={"dist_m": Tolerance(rel=0.02)}, columns=["dist_m"])
    assert loose.ok


def test_data_diff_composite_key_reports_missing_keys_and_columns():
    base = pd.DataFrame({"geoid": ["a", "a", "b"], "category": ["burglary", "robbery", "burglary"],
                         "count": [1, 2, 3], "old": [0, 0, 0]})
    cand = pd.DataFrame({"geoid": ["a", "a", "c"], "category": ["robbery", "burglary", "burglary"],
                         "count": [2, 1, 3], "new": [0, 0, 0]})
    report = diff_frames(base, cand, key=["geoid", "category"])
    assert report.only_in_legacy.to_dict("records") == [{"geoid": "b", "category": "burglary"}]
    assert report.only_in_new.to_dict("records") == [{"geoid": "c", "category": "burglary"}]
    assert report.missing_columns == ["old"] and report.extra_columns == ["new"]
    assert "count" not in report.mismatches and not report.ok


def test_data_diff_rejects_duplicate_keys():
    df = pd.DataFrame({"geoid": ["a", "a"], "v": [1, 2]})
    with pytest.raises(ValueError, match="duplicate keys"):
        diff_frames(df, df)


# --- backend switch ---

def test_pull_source_features_backend_ignores_and_keeps_the_python_cache(tmp_path, monkeypatch):
    from regression_modelling import config
    from regression_modelling.constants import FeatureSource
    from regression_modelling.data_wrangling import sources

    calls = []
    monkeypatch.setattr(sources, "read_bg", lambda fam: calls.append(fam) or pd.DataFrame({"geoid": ["a"]}))
    monkeypatch.setattr(config, "INTERIM_DIR", tmp_path)
    python_cache = config.source_parquet("roadway")
    python_cache.parent.mkdir(parents=True)
    pd.DataFrame({"geoid": ["python"]}).to_parquet(python_cache)
    src = FeatureSource(name="roadway", backend="features", location="roadway")
    assert sources.pull_source(src)["geoid"].tolist() == ["a"]
    assert sources.pull_source(src)["geoid"].tolist() == ["a"]
    assert calls == ["roadway"]
    assert sources.pull_source(src, refresh=True)["geoid"].tolist() == ["a"]
    assert pd.read_parquet(python_cache)["geoid"].tolist() == ["python"]


@pytest.fixture
def bg_crime_env(tmp_path, monkeypatch):
    from regression_modelling.data_wrangling import dataset

    counts = pd.DataFrame({"city": ["x", "x", "y"], "geoid": ["b", "a", "c"],
                           "county_fips": ["0", "0", "0"],
                           "within_city": pd.array([True, False, True], dtype="boolean"),
                           "total_count": pd.array([2, 1, 9], dtype="Int64")})
    monkeypatch.setattr(dataset, "INTERIM_DIR", tmp_path)
    monkeypatch.setattr(dataset, "read_bg", lambda family: counts)
    monkeypatch.setattr(dataset, "_python_bg_counts", lambda city, refresh: pd.DataFrame(
        {"geoid": ["a"], "within_city": [True], "total_count": [7.0]}))
    monkeypatch.setattr(dataset, "load_model_data", lambda bg: None)
    monkeypatch.setattr(dataset, "merge_model_with_actuals", lambda bg, crisk: bg)
    monkeypatch.setattr(dataset, "load_lodes_bg", lambda: None)
    monkeypatch.setattr(dataset, "normalize_actuals", lambda df, lodes_bg: df)
    return dataset


def test_bg_crime_backends_read_their_own_counts_and_caches(bg_crime_env):
    for _ in range(2):   # the second pass reads each backend's cache
        sql = bg_crime_env.build_bg_crime("x", backend="features")
        py = bg_crime_env.build_bg_crime("x", backend="python")
        assert sql["geoid"].tolist() == ["a", "b"] and sql["total_count"].tolist() == [1.0, 2.0]
        assert sql["within_city"].dtype == bool and "county_fips" not in sql
        assert py["total_count"].tolist() == [7.0]


def test_bg_crime_rejects_unknown_backend_and_missing_city(bg_crime_env):
    with pytest.raises(ValueError, match="unknown crime backend"):
        bg_crime_env.build_bg_crime("x", backend="sql")
    with pytest.raises(ValueError, match="no rows for z"):
        bg_crime_env.build_bg_crime("z", backend="features")


def test_incumbent_is_scored_on_the_default_backend_counts(monkeypatch):
    from crime_blockgroup_mapping.scores import PRIMARY_CRIMES
    from regression_modelling.models import incumbent

    bg = pd.DataFrame({"geoid": ["a", "b"], "within_city": [True, False], "population": [900, 900],
                       "property_pt_ct": [3.0, 4.0], **{f"{c}_rate": [1.0, 1.0] for c in PRIMARY_CRIMES}})
    monkeypatch.setattr(incumbent, "build_bg_crime", lambda city: bg)
    run = incumbent.existing_model_run("wprop", cities=["x"])
    assert run.scored["y_pred"].tolist() == [np.log1p(3.0)]


# --- crime family (#49) ---

def test_crime_steps_render_in_order_into_the_target_dataset():
    steps = plan("crime", features_dataset="scratch")
    assert [s.name for s, _ in steps] == ["incidents", "counts"]
    for (_, sql), table in zip(steps, ("stg_crime_incidents", "bg_crime_counts")):
        assert f"`{SQL_DEFAULTS['bq_project']}.scratch.{table}`" in sql
        assert "crime_features" not in sql


def test_crime_diff_steps_carry_forward_the_steps_a_city_skips(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import diff_crime_counts as dc

    log = "year_filter 2025: kept 90 of 100\ncrime data: 80 rows with valid coords\nMatched to BG: 75"
    steps = dc.parse_steps(log)
    assert steps == {"in_year": 90, "with_point": 80, "matched_to_bg": 75}

    skipped = dict.fromkeys(["split", "placeholder_out", "deduplicated"], np.nan)
    pd.DataFrame([{"city": "x", "raw": 100, **skipped, **steps}]).to_parquet(tmp_path / "steps.parquet")
    monkeypatch.setattr(dc, "LEGACY_DIR", tmp_path)
    monkeypatch.setattr(dc, "read_table", lambda table: pd.DataFrame([{
        "city": "x", "raw": 100, "in_year": 90, "split": 90, "real_point": 90,
        "deduplicated": 90, "with_point": 80, "matched_to_bg": 74}]))
    table = dc.step_table()
    differs = table.xs("python", axis=1, level=1) != table.xs("sql", axis=1, level=1)
    assert differs.columns[differs.loc["x"]].tolist() == ["matched_to_bg"]
