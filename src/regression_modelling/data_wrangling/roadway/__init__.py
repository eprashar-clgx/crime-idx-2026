"""Roadway / road-network feature ingestion (TIGER + FHWA HPMS). See build.build_all_roadway.

FROZEN (ADR 0021): being ported to SQL in `src/features/roadway/` (#48).
Don't edit this module; change the SQL. Kept until the final model-level check (#51).

Companion to data_wrangling.transit, same out-of-band FeatureSource(backend="file") design
— see docs/features/roadway_plan.md. All sources are public domain.
"""
from regression_modelling.data_wrangling.roadway.build import build_all_roadway, build_roadway

__all__ = ["build_all_roadway", "build_roadway"]
