"""Table names in ``crime_features`` and a reader for them."""
import pandas as pd

from features.constants import FEATURE_DATASET
from ingestion.bigquery import client, table_id


def bg_table(family: str) -> str:
    return f"bg_{family}"


def baseline_table(family: str) -> str:
    return f"baseline_{family}"


def stg_table(family: str, step: str) -> str:
    return f"stg_{family}_{step}"


def read_table(table: str, dataset: str = FEATURE_DATASET) -> pd.DataFrame:
    return client().query(f"SELECT * FROM `{table_id(dataset, table)}`").to_dataframe()


def read_bg(family: str) -> pd.DataFrame:
    """The family's block-group features (``crime_features.bg_<family>``)."""
    return read_table(bg_table(family))
