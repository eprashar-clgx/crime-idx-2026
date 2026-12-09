"""Run a feature family's SQL steps in order into ``crime_features``.

Steps are the files ``<sql_root>/<family>/NN_<step>.sql``, run in ``NN`` order. Each is
rendered with ``str.format`` over ``SQL_DEFAULTS`` plus any overrides.
"""
import re
import time
from collections import Counter
from dataclasses import dataclass
from graphlib import TopologicalSorter
from pathlib import Path

from features.constants import (
    FEATURE_DATASET_DESCRIPTION, FEATURE_FAMILIES, SQL_DEFAULTS, FeatureFamily,
)

SQL_ROOT = Path(__file__).resolve().parent
STEP_RE = re.compile(r"^(\d{2})_([a-z0-9_]+)\.sql$")


class TemplateError(ValueError):
    pass


@dataclass(frozen=True)
class Step:
    family: str
    order: int
    name: str
    path: Path


def family_steps(family: str, sql_root: Path = SQL_ROOT) -> list[Step]:
    """The family's ``NN_<step>.sql`` files in run order; rejects misnamed or clashing files."""
    folder = Path(sql_root) / family
    if not folder.is_dir():
        raise FileNotFoundError(f"no feature family folder {folder}")
    steps, misnamed = [], []
    for path in folder.glob("*.sql"):
        m = STEP_RE.match(path.name)
        if m:
            steps.append(Step(family, int(m[1]), m[2], path))
        else:
            misnamed.append(path.name)
    if misnamed:
        raise ValueError(f"{family}: step files must be named NN_<step>.sql: {sorted(misnamed)}")
    if not steps:
        raise ValueError(f"{family}: no NN_<step>.sql files in {folder}")
    clashes = sorted(n for n, k in Counter(s.order for s in steps).items() if k > 1)
    if clashes:
        raise ValueError(f"{family}: more than one step numbered {clashes}")
    return sorted(steps, key=lambda s: s.order)


def render(sql: str, source: str = "<sql>", **overrides) -> str:
    """Fill ``{placeholders}``; an unknown one raises ``TemplateError`` naming ``source``."""
    try:
        return sql.format(**{**SQL_DEFAULTS, **overrides})
    except KeyError as e:
        raise TemplateError(
            f"{source}: unknown placeholder {{{e.args[0]}}} (write literal braces as {{{{ }}}}); "
            f"known: {sorted({**SQL_DEFAULTS, **overrides})}"
        ) from None
    except (IndexError, ValueError) as e:
        raise TemplateError(f"{source}: {e}; write literal braces as {{{{ }}}}") from None


def family_order(family: str, families: dict[str, FeatureFamily] = FEATURE_FAMILIES,
                 with_deps: bool = False) -> list[str]:
    """``[family]``, or with ``with_deps`` the family after every family it depends on."""
    if not with_deps:
        return [family]
    graph, todo = {}, [family]
    while todo:
        name = todo.pop()
        if name in graph:
            continue
        if name not in families:
            raise KeyError(f"feature family {name!r} is not in FEATURE_FAMILIES")
        graph[name] = families[name].depends_on
        todo.extend(graph[name])
    return list(TopologicalSorter(graph).static_order())


def plan(family: str, *, with_deps: bool = False, sql_root: Path = SQL_ROOT,
         families: dict[str, FeatureFamily] = FEATURE_FAMILIES,
         **overrides) -> list[tuple[Step, str]]:
    """Every step to run with its rendered SQL. Fails before anything runs."""
    return [(step, render(step.path.read_text(), f"{f}/{step.path.name}", **overrides))
            for f in family_order(family, families, with_deps)
            for step in family_steps(f, sql_root)]


def run(family: str, *, with_deps: bool = False, dry_run: bool = False,
        sql_root: Path = SQL_ROOT, families: dict[str, FeatureFamily] = FEATURE_FAMILIES,
        **overrides) -> list[Step]:
    """Run the family's steps (and its dependencies' with ``with_deps``) in BigQuery.

    ``dry_run`` prints the rendered SQL and touches nothing.
    """
    steps = plan(family, with_deps=with_deps, sql_root=sql_root, families=families, **overrides)
    if dry_run:
        for step, sql in steps:
            print(f"-- {step.family}/{step.path.name}\n{sql}\n")
        return [s for s, _ in steps]

    from ingestion.bigquery import client, ensure_dataset

    ensure_dataset({**SQL_DEFAULTS, **overrides}["features_dataset"], FEATURE_DATASET_DESCRIPTION)
    for step, sql in steps:
        t0 = time.monotonic()
        job = client().query(sql)
        job.result()
        gb = (job.total_bytes_processed or 0) / 1e9
        print(f"{step.family}/{step.path.name}: {time.monotonic() - t0:.1f}s, {gb:.2f} GB processed")
    return [s for s, _ in steps]
