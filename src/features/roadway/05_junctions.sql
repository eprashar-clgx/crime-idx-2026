-- Street junctions (3 or more incident S1200/S1400 edges) counted one county file at a time.
-- A node on a county line can appear in both counties or in neither (#67).
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_roadway_junctions`
CLUSTER BY geometry
OPTIONS (description = "TIGER/Line {tiger_year} street junctions (degree >= 3), degree counted within each county file. One row per node per county.")
AS
SELECT
  state_fips, county_fips, e.node, COUNT(*) AS degree,
  ST_GEOGPOINT(ROUND(MIN(ST_X(e.pt)), 6), ROUND(MIN(ST_Y(e.pt)), 6)) AS geometry
FROM `{bq_project}.{features_dataset}.stg_roadway_tiger_edges`,
  UNNEST([STRUCT(tnidf AS node, ST_STARTPOINT(geometry) AS pt),
          STRUCT(tnidt AS node, ST_ENDPOINT(geometry) AS pt)]) AS e
WHERE mtfcc IN ('S1200', 'S1400')
GROUP BY state_fips, county_fips, e.node
HAVING degree >= 3;
