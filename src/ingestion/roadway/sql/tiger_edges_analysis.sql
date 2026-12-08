-- Road and path edges (MTFCC S1xxx) with their topology node ids (tnidf / tnidt), the input
-- to junction and street-node degree. Hydrography, rail and boundary edges are dropped.
-- An edge on a county line appears once per county file; readers dedupe on (tlid, end).
CREATE OR REPLACE TABLE `{project}.{dataset}.{analysis_table}`
OPTIONS (description = "TIGER/Line {year} EDGES, road/path edges (MTFCC S1xxx) only, from {raw_table}. One row per edge per county file.")
AS
SELECT state_fips, county_fips, tlid, mtfcc, tnidf, tnidt, geometry
FROM `{project}.{dataset}.{raw_table}`
WHERE STARTS_WITH(mtfcc, 'S1');
