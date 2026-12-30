-- Road and path edges (MTFCC S1xxx) with their topology node ids (tnidf / tnidt), the input
-- to junction and street-node degree. Hydrography, rail and boundary edges are dropped.
-- An edge on a county line appears once per county file; later steps dedupe on (tlid, end).
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_roadway_tiger_edges`
OPTIONS (description = "TIGER/Line {tiger_year} EDGES, road/path edges (MTFCC S1xxx) only. One row per edge per county file.")
AS
SELECT state_fips, county_fips, tlid, mtfcc, tnidf, tnidt, geometry
FROM `{bq_project}.{roadway_dataset}.tiger_edges_{tiger_year}`
WHERE STARTS_WITH(mtfcc, 'S1');
