"""Load US Census TIGER/Line county layers: ROADS (ramps/interstates) and EDGES (junctions).

FROZEN (ADR 0021): being ported to SQL in `src/features/roadway/` (#48).
Don't edit this module; change the SQL. Kept until the final model-level check (#51).

Public-domain source (see docs/features/roadway_plan.md §5). Read per county from the
BigQuery analysis tables `roadway.tiger_{roads,edges}_2024_analysis` (loaded by
`ingestion.roadway`) and cached to data/interim/roadway/, so repeat builds run offline.

ROADS — one record per named road feature. MTFCC codes kept: S1100 (primary road /
interstate & limited-access), S1200 (secondary road), S1630 (ramp). Local streets (S1400)
etc. are dropped immediately after read.

EDGES — the topological layer: every edge is split at every node and carries from/to node
ids (TNIDF/TNIDT). Junction degree = number of public-street edges (S1200 + S1400) incident
on a node. ROADS can't provide this (its records cross at interior vertices, not shared
endpoints). Limited-access roads (S1100) and ramps (S1630) are excluded on purpose: TIGER
topology is planar, so an overpass would otherwise register as a false junction.
"""
from __future__ import annotations

import geopandas as gpd
import pandas as pd
import shapely

from ingestion.roadway.constants import TIGER_ANALYSIS, TIGER_YEAR
from regression_modelling.config import (
    roadway_tiger_county_parquet, roadway_tiger_edge_ends_parquet, roadway_tiger_junctions_parquet,
)
from regression_modelling.data_wrangling.roadway.bq import pull_county

# MTFCC classes this pipeline uses (see roadway_plan.md §5 "Technical notes for the build").
# The analysis tables keep only these rows (ingestion/roadway/sql/), so keep the two in step.
MTFCC_RAMP = "S1630"
MTFCC_INTERSTATE = "S1100"
MTFCC_SECONDARY = "S1200"
MTFCC_LOCAL = "S1400"
_KEEP_MTFCC = (MTFCC_RAMP, MTFCC_INTERSTATE, MTFCC_SECONDARY)
# Edges counted toward junction degree: at-grade public streets.
JUNCTION_MTFCC = (MTFCC_SECONDARY, MTFCC_LOCAL)
# A node needs this many incident street edges to be a real junction (1 = dead end,
# 2 = a street merely split by a non-road feature such as a boundary or stream).
MIN_JUNCTION_DEGREE = 3
# Every road/path class (S1100 interstate .. S1830 bridle path). A street end that meets any
# of these (e.g. a cul-de-sac continued by a walkway or alley) is not a dead end.
MTFCC_ROAD_PREFIX = "S1"

# Equal-area CRS (CONUS Albers) shared with transit's density/length math.
_EQUAL_AREA_CRS = "EPSG:5070"


_TIGER_CRS = "EPSG:4269"  # NAD83 lon/lat, stored unchanged in BigQuery GEOGRAPHY
# TIGER/Line lon/lat are exact 6-decimal values. Restoring them keeps road and junction
# vertices bit-identical to the BG polygon vertices they share (BG lines follow TIGER edges).
_TIGER_DECIMALS = 6


def _pull_layer(layer: str, state_fips: str, county_fips: str, year: int) -> gpd.GeoDataFrame:
    """One county from `roadway.tiger_{layer}_{year}_analysis`, in EPSG:4269."""
    int_cols = ("tlid", "tnidf", "tnidt") if layer == "edges" else ()
    return pull_county(f"roadway_tiger_{layer}", TIGER_ANALYSIS.format(layer=layer, year=year),
                       state_fips, county_fips, crs=_TIGER_CRS, int_cols=int_cols,
                       decimals=_TIGER_DECIMALS)


def load_county_roads(state_fips: str, county_fips: str, year: int = TIGER_YEAR,
                      refresh: bool = False) -> gpd.GeoDataFrame:
    """Ramp/interstate/secondary road features for one county, reprojected to EPSG:5070.

    Cached to data/interim/roadway/tiger/{state}{county}_{year}.parquet. Columns kept:
    `mtfcc`, `fullname`, `geometry` (county-wide layer, joined to BGs downstream).
    """
    cache = roadway_tiger_county_parquet(state_fips, county_fips, year)
    if cache.exists() and not refresh:
        return gpd.read_parquet(cache)

    raw = _pull_layer("roads", state_fips, county_fips, year)
    roads = raw[raw["mtfcc"].isin(_KEEP_MTFCC)][["mtfcc", "fullname", "geometry"]].copy()
    roads = roads.to_crs(_EQUAL_AREA_CRS).reset_index(drop=True)

    cache.parent.mkdir(parents=True, exist_ok=True)
    roads.to_parquet(cache)
    print(f"roadway[tiger]: {state_fips}{county_fips} -> {len(roads):,} road features "
          f"(ramp/interstate/secondary) -> {cache}")
    return roads


def load_roads_for_counties(counties: list[tuple[str, str]], year: int = TIGER_YEAR,
                            refresh: bool = False) -> gpd.GeoDataFrame:
    """Concat road features across every (state_fips, county_fips) pair a city touches."""
    frames = [load_county_roads(s, c, year, refresh=refresh) for s, c in counties]
    if not frames:
        return gpd.GeoDataFrame(columns=["mtfcc", "fullname", "geometry"], crs=_EQUAL_AREA_CRS)
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=_EQUAL_AREA_CRS)


def load_county_junctions(state_fips: str, county_fips: str, year: int = TIGER_YEAR,
                          refresh: bool = False) -> gpd.GeoDataFrame:
    """Street-junction points (degree >= MIN_JUNCTION_DEGREE) for one county, EPSG:5070.

    Degree counts incident S1200/S1400 edges per TIGER node id; the node's location is
    taken from the start/end vertex of any incident edge. Cached to
    data/interim/roadway/tiger_junctions/{state}{county}_{year}.parquet.
    """
    cache = roadway_tiger_junctions_parquet(state_fips, county_fips, year)
    if cache.exists() and not refresh:
        return gpd.read_parquet(cache)

    edges = _pull_layer("edges", state_fips, county_fips, year)
    edges = edges[edges["mtfcc"].isin(JUNCTION_MTFCC)]

    ends = pd.concat([
        pd.DataFrame({"node": edges["tnidf"].values,
                      "x": edges.geometry.map(lambda g: g.coords[0][0]).values,
                      "y": edges.geometry.map(lambda g: g.coords[0][1]).values}),
        pd.DataFrame({"node": edges["tnidt"].values,
                      "x": edges.geometry.map(lambda g: g.coords[-1][0]).values,
                      "y": edges.geometry.map(lambda g: g.coords[-1][1]).values}),
    ])
    nodes = ends.groupby("node").agg(degree=("node", "size"), x=("x", "first"), y=("y", "first"))
    nodes = nodes[nodes["degree"] >= MIN_JUNCTION_DEGREE].reset_index()

    out = gpd.GeoDataFrame(nodes[["node", "degree"]],
                           geometry=gpd.points_from_xy(nodes["x"], nodes["y"]),
                           crs=_TIGER_CRS).to_crs(_EQUAL_AREA_CRS)
    cache.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(cache)
    print(f"roadway[tiger]: {state_fips}{county_fips} -> {len(out):,} street junctions "
          f"(degree>={MIN_JUNCTION_DEGREE}) -> {cache}")
    return out


def load_junctions_for_counties(counties: list[tuple[str, str]], year: int = TIGER_YEAR,
                                refresh: bool = False) -> gpd.GeoDataFrame:
    """Concat junction points across every (state_fips, county_fips) pair a city touches."""
    frames = [load_county_junctions(s, c, year, refresh=refresh) for s, c in counties]
    if not frames:
        return gpd.GeoDataFrame(columns=["node", "degree", "geometry"], crs=_EQUAL_AREA_CRS)
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=_EQUAL_AREA_CRS)


def load_county_edge_ends(state_fips: str, county_fips: str, year: int = TIGER_YEAR,
                          refresh: bool = False) -> pd.DataFrame:
    """Both endpoints of every road/path edge (MTFCC S1xxx) in one county.

    Columns: `tlid`, `end` ("f"/"t"), `mtfcc`, `node` (TIGER TNID, national), `x`, `y`
    (EPSG:5070). Cached to data/interim/roadway/tiger_edge_ends/{state}{county}_{year}.parquet.
    Degree is NOT computed here: it is computed after stacking counties (street_nodes), so a
    node on a county line gets the edges from both sides.
    """
    cache = roadway_tiger_edge_ends_parquet(state_fips, county_fips, year)
    if cache.exists() and not refresh:
        return pd.read_parquet(cache)

    edges = _pull_layer("edges", state_fips, county_fips, year)
    edges = edges[edges["mtfcc"].str.startswith(MTFCC_ROAD_PREFIX)]
    geom = edges.to_crs(_EQUAL_AREA_CRS).geometry.values

    frames = []
    for end, node_col, idx in (("f", "tnidf", 0), ("t", "tnidt", -1)):
        pts = shapely.get_point(geom, idx)
        frames.append(pd.DataFrame({"tlid": edges["tlid"].values, "end": end,
                                    "mtfcc": edges["mtfcc"].values,
                                    "node": edges[node_col].values,
                                    "x": shapely.get_x(pts), "y": shapely.get_y(pts)}))
    out = pd.concat(frames, ignore_index=True)
    cache.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(cache)
    print(f"roadway[tiger]: {state_fips}{county_fips} -> {len(edges):,} road/path edges -> {cache}")
    return out


def street_nodes(counties: list[tuple[str, str]], year: int = TIGER_YEAR,
                 refresh: bool = False) -> gpd.GeoDataFrame:
    """Every node touching a public street (S1200/S1400), with its degree, EPSG:5070.

    deg_street = incident S1200/S1400 edges (at-grade streets, as for junctions);
    deg_all    = incident S1xxx edges of any class (incl. alleys, walkways, ramps).
    Edge ends are deduplicated on (tlid, end) after stacking counties, so an edge present in
    two county files counts once and a self-loop still counts twice.
    """
    frames = [load_county_edge_ends(s, c, year, refresh=refresh) for s, c in counties]
    if not frames:
        return gpd.GeoDataFrame(columns=["node", "deg_street", "deg_all", "geometry"],
                                crs=_EQUAL_AREA_CRS)
    ends = pd.concat(frames, ignore_index=True).drop_duplicates(["tlid", "end"])
    ends["street"] = ends["mtfcc"].isin(JUNCTION_MTFCC)
    nodes = ends.groupby("node").agg(deg_street=("street", "sum"), deg_all=("node", "size"),
                                     x=("x", "first"), y=("y", "first"))
    nodes = nodes[nodes["deg_street"] > 0].reset_index()
    return gpd.GeoDataFrame(nodes[["node", "deg_street", "deg_all"]],
                            geometry=gpd.points_from_xy(nodes["x"], nodes["y"]),
                            crs=_EQUAL_AREA_CRS)


def classify_nodes(nodes: pd.DataFrame) -> pd.DataFrame:
    """Boolean node kinds from degree: T junction, X (4+-way) junction, dead end.

    T = exactly 3 street edges; X = 4 or more; dead end = a single street edge and nothing
    else (no alley/walkway/ramp continues it). Degree-2 nodes are mid-street splits: none.
    """
    return pd.DataFrame({
        "is_t": nodes["deg_street"] == 3,
        "is_x": nodes["deg_street"] >= 4,
        "is_dead": (nodes["deg_street"] == 1) & (nodes["deg_all"] == 1),
    }, index=nodes.index)
