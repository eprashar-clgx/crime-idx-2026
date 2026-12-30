-- Boardable stops with service, one row per city x feed x stop.
-- Only location_type 0 or blank is boardable; stations, entrances and nodes are dropped.
-- Platforms that share a parent_station become one stop: mean position, summed trips.
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_transit_feed_stops`
CLUSTER BY city, feed_id AS
WITH boardable AS (
  SELECT
    city, feed_id, TRIM(stop_id) AS stop_id,
    NULLIF(TRIM(parent_station), '') AS parent_station,
    SAFE_CAST(TRIM(stop_lat) AS FLOAT64) AS stop_lat,
    SAFE_CAST(TRIM(stop_lon) AS FLOAT64) AS stop_lon
  FROM `{bq_project}.{transit_dataset}.gtfs_stops`
  WHERE IFNULL(SAFE_CAST(TRIM(location_type) AS FLOAT64), 0) = 0
),
served AS (
  SELECT
    b.*, s.n_trips_day, s.n_routes, s.first_dep_s, s.last_dep_s, s.is_overnight, s.route_types
  FROM boardable AS b
  JOIN `{bq_project}.{features_dataset}.stg_transit_stop_service` AS s
    ON s.city = b.city AND s.feed_id = b.feed_id AND s.stop_id = b.stop_id
),
stations AS (
  SELECT
    city, feed_id, parent_station AS stop_id,
    AVG(stop_lat) AS stop_lat, AVG(stop_lon) AS stop_lon,
    SUM(n_trips_day) AS n_trips_day,
    MIN(first_dep_s) AS first_dep_s, MAX(last_dep_s) AS last_dep_s,
    LOGICAL_OR(is_overnight) AS is_overnight,
    ARRAY_CONCAT_AGG(route_types) AS all_types
  FROM served
  WHERE parent_station IS NOT NULL
  GROUP BY city, feed_id, parent_station
),
all_stops AS (
  SELECT city, feed_id, stop_id, stop_lat, stop_lon, n_trips_day, n_routes,
         first_dep_s, last_dep_s, is_overnight, route_types
  FROM served
  WHERE parent_station IS NULL
  UNION ALL
  SELECT
    city, feed_id, stop_id, stop_lat, stop_lon, n_trips_day,
    -- Kept from the Python version: a station's n_routes counts route types, not routes.
    (SELECT COUNT(DISTINCT t) FROM UNNEST(all_types) AS t) AS n_routes,
    first_dep_s, last_dep_s, is_overnight,
    ARRAY(SELECT DISTINCT t FROM UNNEST(all_types) AS t ORDER BY t) AS route_types
  FROM stations
)
SELECT *
FROM all_stops
WHERE stop_lat IS NOT NULL AND stop_lon IS NOT NULL
