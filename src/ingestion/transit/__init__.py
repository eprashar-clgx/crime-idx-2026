"""GTFS transit feeds: GCS zips → BigQuery ``transit.gtfs_*`` tables (#27).

Run ``python -m ingestion.transit``. The loader is in ``load.py``; the per-stop features
that read these tables stay in ``regression_modelling.data_wrangling.transit``.
"""
