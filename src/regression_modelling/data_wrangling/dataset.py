"""Build the per-city model table: crime target ⋈ predictor features, inside-city, imputed."""
import numpy as np
import pandas as pd

from crime_blockgroup_mapping.config import INTERIM_DIR, PROCESSED_DIR
from crime_blockgroup_mapping.constants import CITIES
from crime_blockgroup_mapping.boundaries import (
    load_city_boundary, load_state_block_groups, label_bgs_within_city,
)
from crime_blockgroup_mapping.crime import (
    load_crime_data, sjoin_crimes_to_bgs, map_crime_categories,
    aggregate_by_bg_category, merge_all_bgs_with_crimes,
)
from crime_blockgroup_mapping.rates import (
    load_model_data, merge_model_with_actuals, normalize_actuals, load_lodes_bg,
)
from crime_blockgroup_mapping.scores import compute_weighted_scores
from regression_modelling.constants import (
    CRIME_BACKEND, TARGET_CATEGORIES, PREDICTOR_COLS, ZERO_FILL, MEDIAN_FILL,
    PROPERTY_MODEL_TRANSFORMS,
    DEMOGRAPHIC_MODEL_TRANSFORMS, ACS_TRANSIT_MODEL_TRANSFORMS, ROADWAY_MODEL_TRANSFORMS,
    ROADWAY_MORPHOLOGY_MODEL_TRANSFORMS, NEIGHBOURHOOD_MODEL_TRANSFORMS,
    DIVISION_DUMMIES, APPROVED_EXISTING_PREDICTORS, AGENCY_ANCHOR_COL,
)
from regression_modelling.data_wrangling.features import assemble_features
from regression_modelling.data_wrangling.lagged_agency import build_lagged_agency_anchor
from regression_modelling.feature_engineering.transforms import apply_transforms
from features.tables import read_bg
from ingestion.bigquery import client, table_id
from ingestion.city_crime.constants import DATASET as CRIME_DATASET, RAW_TABLES


def pull_raw_incidents(city: str, refresh: bool = False) -> pd.DataFrame:
    """The city's raw incident table in BigQuery (issue #26), as published, in file order.

    Drops the loader's WGS84 ``geom``: ``load_crime_data`` rebuilds points from the
    published columns. Caches to data/interim/crime_incidents/{city}.parquet.
    """
    path = INTERIM_DIR / "crime_incidents" / f"{city}.parquet"
    if path.exists() and not refresh:
        return pd.read_parquet(path)
    tid = table_id(CRIME_DATASET, RAW_TABLES[city])
    fields = [f for f in client().get_table(tid).schema if f.name != "geom"]
    df = (client().list_rows(tid, selected_fields=fields).to_dataframe()
          .sort_values("source_row").reset_index(drop=True))
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path)
    return df


def _python_bg_counts(city: str, refresh: bool) -> pd.DataFrame:
    """The analysis set with its counts, cleaned and joined by the frozen Python."""
    cfg = CITIES[city]
    city_gdf = load_city_boundary(cfg)
    bg_gdf   = load_state_block_groups(cfg)
    bg_gdf   = label_bgs_within_city(bg_gdf, city_gdf)

    raw       = pull_raw_incidents(city, refresh=refresh).drop(columns="source_row")
    crime_gdf = load_crime_data(cfg, raw=raw)
    crime_bg  = sjoin_crimes_to_bgs(crime_gdf, bg_gdf)
    crime_bg  = map_crime_categories(crime_bg, cfg)
    bg_cat    = aggregate_by_bg_category(crime_bg)
    return merge_all_bgs_with_crimes(bg_gdf, bg_cat)


def _sql_bg_counts(city: str) -> pd.DataFrame:
    """The same analysis set from ``crime_features.bg_crime_counts`` (src/features/crime)."""
    df = read_bg("crime_counts")
    df = df[df["city"] == city].sort_values("geoid").reset_index(drop=True)
    if df.empty:
        raise ValueError(f"bg_crime_counts has no rows for {city}")
    counts = [c for c in df.columns if c.endswith("_count")]
    df = df.drop(columns=["city", "county_fips"])
    return df.astype(dict.fromkeys(counts, "float64") | {"within_city": bool})


def build_bg_crime(city: str, refresh: bool = False, backend: str | None = None) -> pd.DataFrame:
    """BG-level crime target (counts, rates, population) for one city.

    ``backend`` picks where the counts come from (default ``CRIME_BACKEND``): ``"python"``
    cleans the raw incident table in Python; ``"features"`` reads the SQL counts (#49).
    Each has its own cache, data/interim/bg_crime/ and data/interim/bg_crime_features/;
    ``refresh`` rebuilds it (and re-pulls the incidents for ``"python"``)."""
    backend = backend or CRIME_BACKEND
    if backend not in ("python", "features"):
        raise ValueError(f"unknown crime backend {backend!r}; use 'python' or 'features'")
    folder = "bg_crime" if backend == "python" else "bg_crime_features"
    path = INTERIM_DIR / folder / f"{city}.parquet"
    if path.exists() and not refresh:
        return pd.read_parquet(path)

    bg_all = _python_bg_counts(city, refresh) if backend == "python" else _sql_bg_counts(city)

    # population (from crime-risk model, inner join) + rate normalization (pop and pop+jobs)
    crisk      = load_model_data(bg_all)
    comparison = merge_model_with_actuals(bg_all, crisk)
    comparison = normalize_actuals(comparison, lodes_bg=load_lodes_bg())

    out = pd.DataFrame(comparison.drop(
        columns=[c for c in ["geometry", "bg_geo"] if c in comparison.columns]))
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(path)
    return out


def build_model_table(city: str, refresh: bool = False,
                      inside_city_only: bool = True) -> pd.DataFrame:
    """Join features to the city crime target, filter to inside-city BGs, impute, log-transform."""
    target = build_bg_crime(city, refresh=refresh)
    feats  = assemble_features(refresh=False)   # national BG predictor matrix

    count_cols   = [f"{c}_count" for c in TARGET_CATEGORIES]
    rate_cols    = [f"{c}_rate"  for c in TARGET_CATEGORIES]
    # daytime-adjusted rate (per 1K of population + LODES jobs) kept alongside the plain
    # population rate so the two denominators can be A/B-compared as modeling targets.
    daytime_cols = [f"{c}_rate_daytime" for c in TARGET_CATEGORIES]
    exposure_cols = ["daytime_pop", "c000"]
    keep = (["geoid", "within_city", "population"]
            + [c for c in count_cols + rate_cols + daytime_cols + exposure_cols
               if c in target.columns])

    df = feats.merge(target[keep], on="geoid", how="inner")
    if inside_city_only:
        df = df[df["within_city"] == True].copy()

    # explicit per-column imputation of RAW predictors (incl. raw transit/property transform
    # inputs). Restricted to columns actually present so the spatial-lag columns stay dormant
    # until the BQ ingestion adds them (config-over-hardcoding; mirrors the file-backed skip).
    zero_fill = [c for c in ZERO_FILL if c in df.columns]
    median_fill = [c for c in MEDIAN_FILL if c in df.columns]
    df[zero_fill]   = df[zero_fill].fillna(0)
    df[median_fill] = df[median_fill].fillna(df[median_fill].median())

    # derive transit model-form predictors from the imputed raw columns: hurdle form
    # (transit_has_transit + service_intensity log1p centered on the served mass) plus
    # log1p distance/supply. These are the transit entries of PREDICTOR_COLS.
    # See docs/features/transit_stats.md.
    df, _ = apply_transforms(df, hurdle=True)
    # property model forms: log1p the distress shares + their spatial lags (no has_transit
    # indicator / hurdle — those are transit-only). Missing lag inputs are skipped.
    df, _ = apply_transforms(df, spec=PROPERTY_MODEL_TRANSFORMS, has_transit_from=None)
    # demographic model form: log1p the right-skewed 5-mile population ring count into
    # pop_est_5mile_log (ADR 0006) — raw scale destabilises the log1p-target fit.
    df, _ = apply_transforms(df, spec=DEMOGRAPHIC_MODEL_TRANSFORMS, has_transit_from=None)
    # ACS-transit variant model form: log1p the commute-by-transit share + zero-vehicle
    # household share (transit_pct_log / veh0_pct_log). Skipped if the raw ACS columns are
    # absent (e.g. an older cached feature matrix); rebuild features to populate them.
    df, _ = apply_transforms(df, spec=ACS_TRANSIT_MODEL_TRANSFORMS, has_transit_from=None)
    # roadway model form: log1p distances/densities/ramp count -> roadway_*_log
    # (the "ours+risky+roadway" A/B set).
    df, _ = apply_transforms(df, spec=ROADWAY_MODEL_TRANSFORMS, has_transit_from=None)
    # street-network morphology: x_ratio raw, deadend_share -> roadway_deadend_share_sqrt.
    df, _ = apply_transforms(df, spec=ROADWAY_MORPHOLOGY_MODEL_TRANSFORMS, has_transit_from=None)
    # neighbourhood context: log1p neighbour store totals, store densities and BG area.
    df, _ = apply_transforms(df, spec=NEIGHBOURHOOD_MODEL_TRANSFORMS, has_transit_from=None)

    # log(count + 1) targets (primary); *_rate kept as validators
    for c in count_cols:
        if c in df.columns:
            df[c.replace("_count", "_logcount")] = np.log1p(df[c])

    # single modeling target: log of the weighted total rate (ADR 0003/0005). The weighted
    # rate is a population-denominator construct (national *_pt_u benchmarks are per-resident),
    # so it is built from the plain population *_rate columns, not the daytime variant.
    df = compute_weighted_scores(df)                     # adds wtotal_rel/rate, wprop_rel/rate
    df["wtotal_lograte"] = np.log1p(df["wtotal_rate"])
    df["wprop_lograte"]  = np.log1p(df["wprop_rate"])

    # ── existing-model (Department-approved) BETWEEN-city LEVEL features: Census-division
    # dummies (POC idea #1). Constant within a city → only shift cross-city level (the
    # incumbent's analog of the agency anchor). in_household_pct / det_pct (within-city
    # varying) already arrive from the ACS feature pull.
    for name, code in DIVISION_DUMMIES.items():
        df[name] = (df["Division"] == code).astype("float64") if "Division" in df.columns else 0.0

    # ── observed lagged UCR agency crime anchor (Model D leveller, ADR 0007): broadcast the
    # city's prior-year weighted crime level to every BG (constant within city). Target-paired
    # columns (wtotal / wprop). Skipped if the city is absent from the anchor table.
    try:
        anchor = build_lagged_agency_anchor()
        if city in anchor.index:
            df[AGENCY_ANCHOR_COL["wtotal"]] = float(np.log1p(anchor.loc[city, "wtotal_rate"]))
            df[AGENCY_ANCHOR_COL["wprop"]] = float(np.log1p(anchor.loc[city, "wprop_rate"]))
    except Exception as exc:  # anchor is an optional experiment input; never block the build
        print(f"  note: agency anchor unavailable for {city} ({exc}); anchor columns skipped")

    out = PROCESSED_DIR / "regression_modelling" / f"{city}_model_table.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    extra = [c for c in (APPROVED_EXISTING_PREDICTORS + list(AGENCY_ANCHOR_COL.values()))
             if c in df.columns]
    predictors = [c for c in PREDICTOR_COLS if c in df.columns]
    missing = [c for c in PREDICTOR_COLS if c not in df.columns]
    if missing:
        print(f"  note: {len(missing)} predictor(s) not yet available (skipped): {missing}")
    df[predictors + extra] = (df[predictors + extra]
                              .apply(pd.to_numeric, errors="coerce").astype("float64"))
    df.to_parquet(out)
    print(f"{city}: model table {df.shape} → {out.relative_to(PROCESSED_DIR.parent.parent)}")
    return df
