"""Feature SQL: BigQuery tables between the ingested sources and the model (ADR 0015, 0021).

Layout: one folder per feature family, ``features/<family>/NN_<step>.sql``. The runner
(``python -m features <family>``) fills the ``{placeholders}`` and runs the steps in their
``NN_`` order. Every table lands in the ``crime_features`` dataset:

- ``stg_<family>_<step>``: cleaned or intermediate tables;
- ``bg_<family>``: the family's block-group features, keyed on ``geoid``;
- ``legacy_<family>``: the legacy output (today's Python), written by
  ``data_diff.write_legacy`` and compared with ``bg_<family>`` by ``data_diff.diff``.

Families and the families they depend on are listed in ``constants.FEATURE_FAMILIES``.

Import rules: ``features`` imports only ``ingestion`` and the foundation
(``crime_blockgroup_mapping``). Task packages may import it; it never imports a task.
"""
