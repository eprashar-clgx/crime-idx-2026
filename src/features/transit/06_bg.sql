-- Transit predictors per block group: one row per city x in-city block group.
-- Block groups without a stop get zeros, but still a real distance to the nearest stop.
CREATE TEMP TABLE bgs AS
SELECT c.city, c.geoid, b.geometry, ST_CENTROID(b.geometry) AS centroid
FROM `{bq_project}.{features_dataset}.stg_city_bgs` AS c
JOIN `{bq_project}.{boundaries_dataset}.{bg_boundary_table}` AS b ON b.geoid = c.geoid
WHERE c.within_city;

CREATE TEMP TABLE stops AS
SELECT s.*, r.is_risky, r.is_risky_allnight,
       ST_GEOGPOINT(s.stop_lon, s.stop_lat) AS geom
FROM `{bq_project}.{features_dataset}.stg_transit_stops` AS s
JOIN `{bq_project}.{features_dataset}.stg_transit_risky` AS r
  ON r.city = s.city AND r.feed_id = s.feed_id AND r.stop_id = s.stop_id;

-- Joined on geography alone: adding city to the join turns off BigQuery's spatial join and
-- takes minutes instead of seconds. The city filter comes next, because San Francisco and
-- Oakland both list BART's stops.
CREATE TEMP TABLE bg_stops_any_city AS
SELECT b.city AS bg_city, b.geoid, s.*
FROM bgs AS b
JOIN stops AS s ON ST_WITHIN(s.geom, b.geometry);

CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.bg_transit`
CLUSTER BY city, geoid AS
WITH bg_stops AS (
  SELECT * FROM bg_stops_any_city WHERE city = bg_city
),
counts AS (
  SELECT
    city, geoid,
    COUNT(*) AS n_stops,
    SUM(n_trips_day) AS n_trips,
    COUNTIF(is_overnight) AS n_overnight,
    COUNTIF(is_risky) AS n_risky,
    COUNTIF(is_risky_allnight) AS n_risky_allnight
  FROM bg_stops
  GROUP BY city, geoid
),
-- Shannon equitability of route types: a stop counts once for every type that serves it.
type_counts AS (
  SELECT city, geoid, route_type, COUNT(*) AS n
  FROM bg_stops, UNNEST(route_types) AS route_type
  GROUP BY city, geoid, route_type
),
type_shares AS (
  SELECT city, geoid, n / SUM(n) OVER (PARTITION BY city, geoid) AS p
  FROM type_counts
),
diversity AS (
  SELECT city, geoid,
         IFNULL(SAFE_DIVIDE(-SUM(p * LN(p)), LN(COUNT(*))), 0.0) AS route_mode_diversity
  FROM type_shares
  GROUP BY city, geoid
),
-- All of the city's stops count here, including those outside the city limits. Flat
-- projection at the mean latitude of the city's block-group centroids.
centroids AS (
  SELECT city, geoid, ST_Y(centroid) AS lat, ST_X(centroid) AS lon,
         COS(AVG(ST_Y(centroid)) OVER (PARTITION BY city) * ACOS(-1) / 180) AS cos_lat0
  FROM bgs
),
nearest AS (
  SELECT c.city, c.geoid,
         SQRT(MIN(POW((s.stop_lon - c.lon) * c.cos_lat0, 2) + POW(s.stop_lat - c.lat, 2)))
           * ACOS(-1) / 180 * 6371000 AS nearest_stop_m
  FROM centroids AS c
  JOIN stops AS s ON s.city = c.city
  GROUP BY c.city, c.geoid
)
SELECT
  b.geoid,
  b.city,
  IFNULL(c.n_stops, 0) AS transit_stop_count,
  IFNULL(SAFE_DIVIDE(c.n_stops, ST_AREA(b.geometry) / 1e6), 0.0) AS transit_stop_density,
  n.nearest_stop_m AS transit_nearest_stop_m,
  IFNULL(c.n_trips, 0) AS transit_service_intensity,
  IFNULL(c.n_overnight, 0) AS transit_overnight_stop_count,
  IFNULL(c.n_overnight / c.n_stops, 0.0) AS transit_overnight_stop_share,
  IFNULL(c.n_risky, 0) AS transit_risky_stop_count,
  IFNULL(c.n_risky / c.n_stops, 0.0) AS transit_risky_stop_share,
  IFNULL(c.n_risky_allnight, 0) AS transit_risky_allnight_count,
  IFNULL(d.route_mode_diversity, 0.0) AS transit_route_mode_diversity
FROM bgs AS b
LEFT JOIN counts AS c ON c.city = b.city AND c.geoid = b.geoid
LEFT JOIN diversity AS d ON d.city = b.city AND d.geoid = b.geoid
LEFT JOIN nearest AS n ON n.city = b.city AND n.geoid = b.geoid;
