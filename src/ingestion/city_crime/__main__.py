"""``python -m ingestion.city_crime [city ...] [--no-config | --config-only]``"""
import argparse

from crime_blockgroup_mapping.constants import CITIES
from ingestion.city_crime.load import load, load_config

parser = argparse.ArgumentParser(description="Load city crime incident files into BigQuery.")
parser.add_argument("cities", nargs="*", metavar="city", help="CITIES keys to load (default: all)")
group = parser.add_mutually_exclusive_group()
group.add_argument("--no-config", action="store_true", help="skip the city config tables")
group.add_argument("--config-only", action="store_true", help="only rewrite the config tables")
args = parser.parse_args()
if unknown := set(args.cities) - set(CITIES):
    parser.error(f"unknown cities: {sorted(unknown)}")

if args.config_only:
    load_config()
else:
    load(args.cities or None, config=not args.no_config)
