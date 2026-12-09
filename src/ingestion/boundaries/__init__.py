"""Boundaries source: Census cartographic boundary files -> BigQuery `crime_boundaries`.

`load.py` loads the national 1:500k block groups (`cb_bg_2025`) and places
(`cb_place_2024`) from the GCS copy of `data/raw/boundaries/`. They are the polygons
today's Python reads from local files (`crime_blockgroup_mapping.boundaries`), so SQL
features can join to block groups in BigQuery.
"""
