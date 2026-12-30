"""Roadway source: TIGER/Line ROADS and EDGES (Census) and HPMS (FHWA) -> BigQuery `roadway`.

`load.py` loads the raw files from GCS.
`download.py` holds the original download-from-source code (Census zips, the HPMS ArcGIS
service) that produced those files. Features are built in SQL in `src/features/roadway/`.
"""
