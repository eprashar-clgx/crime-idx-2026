# ADR 0015 — All feature work in BigQuery SQL

- **Status:** Accepted
- **Date:** 2026-12-08
- **Issue:** #34
- **Related:** [ADR 0014](0014-ingestion-package-for-source-loaders.md) (ingestion layer);
  [ADR 0009](0009-deployment-artifacts-deferred.md) (artifacts);
  concept [Organising `src/` by pipeline stage](../concepts/pipeline-stage-package-layout.md);
  issues #26, #33

## Context

The SDAP handoff puts every raw source into BigQuery (ADR 0014). Today the feature work
between raw data and the model is split between SQL (the property, store and imagery
features, the 6-nearest lags) and Python:
- city crime cleaning (`load_crime_data`) and category mapping;
- the block-group join, rates and weighted scores;
- ACS crosswalk averages and the agency rollups;
- queen contiguity (`libpysal`);
- the GTFS stop features and the roadway nodes and distances;
- the model-form transforms.

Engineering would have to re-implement two languages and many geospatial libraries.
Checking each Python step found that almost all of it has a direct SQL form.

## Decision

**Once a source is in BigQuery, all feature work on it is BigQuery SQL.** "Feature work"
means everything between the raw tables and the model-ready block-group table: cleaning,
de-duplication, mapping, spatial joins, aggregation, rates and scores, the target, and the
model-form transforms.

Python is used only for:

1. **Parsing raw files at ingestion.** BigQuery can't read XLSX, `.sav`, zipped
   shapefiles or GTFS zips.
2. **Coordinate reprojection at ingestion.** BigQuery `GEOGRAPHY` is WGS84 only, and it has
   no coordinate-transform function. The loader keeps the source's original coordinates
   and adds a WGS84 point (`ingestion.bigquery.to_bq_frame`). Today this affects Sacramento
   (EPSG:2226), Columbus (EPSG:3857) and Dallas (EPSG:2276).
3. **Values fitted on training data**, such as the `_logc` centring mean in
   `transforms.py`, and anything fitted per LOCO fold. Training computes these and stores
   them with the model; SQL applies the stored value. Otherwise the features would differ
   between training and production.
4. **Model training, evaluation and prediction.**

**City settings stay in Python.** `CITIES` (`crime_blockgroup_mapping/constants.py`)
remains the source of truth. The city crime loader writes the settings that SQL needs to
BigQuery config tables on every run: code → category mappings, refine patterns,
placeholder points, year windows, de-duplication keys and delimiters.

**Results must match today's, within a tolerance.** Each ported family is compared with
today's Python output, column by column, with a stated tolerance. BigQuery measures
distances, areas and centroids on the globe; today's Python uses EPSG:5070. Any block
group whose neighbours, BG assignment or city-membership label changes is listed.

## Consequences

- #26 loads raw tables plus a WGS84 point. It no longer builds a cleaned table in Python;
  that cleaning is SQL under #33.
- Until #33 lands, the readers from #21, #26, #27 and #28 read BigQuery tables into the
  existing Python feature code.
- Regex patterns must be valid in BigQuery's regex engine (RE2), which has no lookarounds
  or backreferences.
- Queen contiguity via `ST_INTERSECTS` can count a few more neighbours than `libpysal`'s
  shared-vertex rule. #33 measures the gap.
- Where the feature SQL lives and how it is run and ordered are decided in #33.
