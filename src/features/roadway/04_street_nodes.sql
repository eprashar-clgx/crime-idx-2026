-- Every TIGER node touching a public street (S1200/S1400), with two degrees:
--   deg_street  incident S1200/S1400 edges
--   deg_all     incident S1xxx edges of any class (incl. alleys, walkways, ramps)
-- Counted over all loaded counties together, deduped on (tlid, end), so an edge in two county
-- files counts once and a self-loop still counts twice. Used by x_ratio and deadend_share.
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_roadway_street_nodes`
CLUSTER BY geometry
OPTIONS (description = "TIGER/Line {tiger_year} street nodes with their degree over all loaded counties. One row per node.")
AS
WITH ends AS (
  SELECT DISTINCT tlid, e.edge_end, mtfcc, e.node, ST_X(e.pt) AS lon, ST_Y(e.pt) AS lat
  FROM `{bq_project}.{features_dataset}.stg_roadway_tiger_edges`,
    UNNEST([STRUCT('f' AS edge_end, tnidf AS node, ST_STARTPOINT(geometry) AS pt),
            STRUCT('t' AS edge_end, tnidt AS node, ST_ENDPOINT(geometry) AS pt)]) AS e
)
SELECT
  node,
  COUNTIF(mtfcc IN ('S1200', 'S1400')) AS deg_street,
  COUNT(*) AS deg_all,
  ST_GEOGPOINT(ROUND(MIN(lon), 6), ROUND(MIN(lat), 6)) AS geometry
FROM (SELECT * FROM ends QUALIFY ROW_NUMBER() OVER (PARTITION BY tlid, edge_end ORDER BY lon, lat) = 1)
GROUP BY node
HAVING deg_street > 0;
