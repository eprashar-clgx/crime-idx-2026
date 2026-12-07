"""Source → GCS → BigQuery loaders, one sub-package per source (decision 0014).

Import rules:
- ``ingestion`` imports only the shared foundation (``crime_blockgroup_mapping``), never a
  task package.
- Task packages (``regression_modelling``, ``carrier_eval``) may import from here: table
  ids via the ``INGEST_SOURCES`` registry, and the load helpers in ``bigquery``.
- The foundation never imports from here.

Each source sub-package (``ingestion/<source>/``) owns its raw-file parsing and its loader
(``load.py``, runnable as ``python -m ingestion.<source>``), and later its
download-from-source script (``download.py``). Feature logic does not live here; it reads
the tables this package writes.
"""
