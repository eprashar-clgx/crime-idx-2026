"""Parity checks: the frozen Python output (``baseline_<family>``) vs the SQL (``bg_<family>``).

ADR 0015: each ported family must match today's Python output column by column, within a
stated tolerance, and every key whose value changes is listed. ``compare_frames`` is the
pure-pandas core; ``write_baseline`` and ``compare`` do the BigQuery reads and writes.
"""
from collections.abc import Sequence
from dataclasses import dataclass, field

import pandas as pd

from features.constants import FEATURE_DATASET
from features.tables import baseline_table, bg_table, read_table


@dataclass(frozen=True)
class Tolerance:
    """A value matches when ``|baseline - candidate| <= abs + rel * |baseline|``."""
    abs: float = 0.0
    rel: float = 0.0


@dataclass
class ParityReport:
    key: list[str]
    columns: pd.DataFrame                   # one row per compared column
    mismatches: dict[str, pd.DataFrame]     # column -> key + baseline + candidate values
    only_in_baseline: pd.DataFrame          # keys missing from the candidate
    only_in_candidate: pd.DataFrame         # keys missing from the baseline
    missing_columns: list[str] = field(default_factory=list)   # baseline columns not in candidate
    extra_columns: list[str] = field(default_factory=list)     # candidate columns not in baseline

    @property
    def ok(self) -> bool:
        return (not self.missing_columns and self.only_in_baseline.empty
                and self.only_in_candidate.empty and not self.mismatches)

    def summary(self) -> str:
        lines = [f"parity {'OK' if self.ok else 'FAILED'} on key {self.key}: "
                 f"{len(self.only_in_baseline)} keys only in baseline, "
                 f"{len(self.only_in_candidate)} only in candidate"]
        if self.missing_columns:
            lines.append(f"missing columns: {self.missing_columns}")
        if self.extra_columns:
            lines.append(f"extra columns (not compared): {self.extra_columns}")
        lines.append(self.columns.to_string(index=False))
        return "\n".join(lines)


def compare_frames(baseline: pd.DataFrame, candidate: pd.DataFrame,
                   key: str | Sequence[str] = "geoid",
                   tolerances: dict[str, Tolerance] | None = None,
                   default: Tolerance = Tolerance(),
                   columns: Sequence[str] | None = None) -> ParityReport:
    """Compare two tables row by row on ``key`` (one column or several).

    Numeric columns match within their ``Tolerance`` (``tolerances[col]``, else ``default``);
    other columns must be equal. NaN matches NaN. ``columns`` limits what is compared
    (default: every non-key baseline column). Duplicate keys raise ``ValueError``.
    """
    keys = [key] if isinstance(key, str) else list(key)
    tolerances = tolerances or {}
    for name, df in (("baseline", baseline), ("candidate", candidate)):
        missing = [k for k in keys if k not in df.columns]
        if missing:
            raise KeyError(f"{name} has no key column(s) {missing}")
    b, c = baseline.set_index(keys), candidate.set_index(keys)
    for name, df in (("baseline", b), ("candidate", c)):
        if df.index.has_duplicates:
            raise ValueError(f"{name} has duplicate keys on {keys}")

    cols = list(columns) if columns is not None else list(b.columns)
    missing_cols = [col for col in cols if col not in c.columns]
    extra_cols = [col for col in c.columns if col not in b.columns]
    common = b.index.intersection(c.index)

    rows, mismatches = [], {}
    for col in cols:
        if col in missing_cols:
            continue
        tol = tolerances.get(col, default)
        x, y = b[col].reindex(common), c[col].reindex(common)
        both_na = x.isna() & y.isna()
        numeric = (pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y))
        if numeric:
            xf, yf = x.astype("float64"), y.astype("float64")
            diff = (xf - yf).abs()
            match = both_na | (diff <= tol.abs + tol.rel * xf.abs())
            max_diff = diff.max()
        else:
            match = both_na | (x == y).fillna(False).astype(bool)
            max_diff = float("nan")
        bad = ~match
        rows.append({"column": col, "n_compared": len(common), "n_mismatch": int(bad.sum()),
                     "max_abs_diff": max_diff, "abs_tol": tol.abs, "rel_tol": tol.rel})
        if bad.any():
            mismatches[col] = pd.DataFrame({"baseline": x[bad], "candidate": y[bad]}).reset_index()

    return ParityReport(
        key=keys,
        columns=pd.DataFrame(rows, columns=["column", "n_compared", "n_mismatch",
                                            "max_abs_diff", "abs_tol", "rel_tol"]),
        mismatches=mismatches,
        only_in_baseline=b.index.difference(c.index).to_frame(index=False),
        only_in_candidate=c.index.difference(b.index).to_frame(index=False),
        missing_columns=missing_cols,
        extra_columns=extra_cols,
    )


def write_baseline(family: str, df: pd.DataFrame, *, description: str | None = None):
    """Replace ``crime_features.baseline_<family>`` with the family's frozen Python output.

    The caller runs the Python builder (e.g. ``build_all_roadway()``) and passes its
    output, so ``features`` never imports a task package. A named index is written as columns.
    """
    from ingestion.bigquery import load_dataframe

    if any(n is not None for n in df.index.names):
        df = df.reset_index()
    return load_dataframe(
        df, FEATURE_DATASET, baseline_table(family),
        description=description or f"Frozen Python output of feature family {family} "
                                   f"(parity baseline, ADR 0021).")


def compare(family: str, key: str | Sequence[str] = "geoid",
            tolerances: dict[str, Tolerance] | None = None, *,
            default: Tolerance = Tolerance(), columns: Sequence[str] | None = None,
            baseline: str | None = None, candidate: str | None = None) -> ParityReport:
    """Pull ``baseline_<family>`` and ``bg_<family>`` (or the named tables) and compare them."""
    return compare_frames(read_table(baseline or baseline_table(family)),
                          read_table(candidate or bg_table(family)),
                          key, tolerances, default, columns)
