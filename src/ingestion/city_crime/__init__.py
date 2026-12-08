"""City crime incident files → BigQuery ``crime_incidents`` (#26, ADRs 0015 and 0019).

Run ``python -m ingestion.city_crime``. The loader is in ``load.py``; table names and the
snapshot are in ``constants.py``. Cleaning stays in ``crime_blockgroup_mapping.crime`` until
it moves to SQL (#33).
"""
