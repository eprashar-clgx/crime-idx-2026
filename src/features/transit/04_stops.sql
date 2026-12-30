-- Physical stops, one row per city x stop, after merging stops listed by more than one feed.
-- Two stops from different feeds are the same stop when, within 120 m, either
--   (a) both are rail or neither is, and they are at most 10 m apart or share a stop_id; or
--   (b) both are rail and each is the other feed's nearest rail stop.
-- Matches chain into clusters. A cluster sits at its busiest member and sums its service.
-- Distances use a flat projection at the city's mean stop latitude (R = 6,371,000 m).
CREATE TEMP TABLE pts AS
SELECT
  *,
  FORMAT('%s|%s|%s', city, feed_id, stop_id) AS id,
  EXISTS (SELECT 1 FROM UNNEST(route_types) AS t WHERE t IN (0, 1, 2, 5, 6, 7, 12)) AS is_rail,
  ST_GEOGPOINT(stop_lon, stop_lat) AS geom,
  stop_lon * ACOS(-1) / 180 * 6371000
    * COS(AVG(stop_lat) OVER (PARTITION BY city) * ACOS(-1) / 180) AS x,
  stop_lat * ACOS(-1) / 180 * 6371000 AS y
FROM `{bq_project}.{features_dataset}.stg_transit_feed_stops`;

-- Joined on geography and feed alone: adding city turns off BigQuery's spatial join.
-- The 150 m is wider than 120 m so the flat distance below decides, not this prefilter.
CREATE TEMP TABLE near_any_city AS
SELECT
  a.city AS city_a, b.city AS city_b,
  a.id AS id_a, b.id AS id_b, b.feed_id AS feed_b,
  a.is_rail AS rail_a, b.is_rail AS rail_b, a.stop_id = b.stop_id AS same_stop_id,
  SQRT(POW(a.x - b.x, 2) + POW(a.y - b.y, 2)) AS dist_m
FROM pts AS a
JOIN pts AS b ON ST_DWITHIN(a.geom, b.geom, 150) AND a.feed_id != b.feed_id;

-- Every match, in both directions.
CREATE TEMP TABLE matches AS
WITH near AS (
  SELECT * FROM near_any_city WHERE city_a = city_b
),
nearest_rail AS (
  SELECT id_a, id_b
  FROM near
  WHERE rail_a AND rail_b AND dist_m < 120
  QUALIFY ROW_NUMBER() OVER (PARTITION BY id_a, feed_b ORDER BY dist_m, id_b) = 1
)
SELECT id_a, id_b
FROM near
WHERE rail_a = rail_b AND dist_m <= 120 AND (dist_m <= 10 OR same_stop_id)
UNION DISTINCT
SELECT n.id_a, n.id_b
FROM nearest_rail AS n
JOIN nearest_rail AS m ON m.id_a = n.id_b AND m.id_b = n.id_a;

-- Clusters: pass the smallest id along matches until nothing changes.
CREATE TEMP TABLE clusters AS
SELECT DISTINCT id_a AS id, id_a AS cluster_id FROM matches;

LOOP
  UPDATE clusters AS c
  SET cluster_id = m.cluster_id
  FROM (
    SELECT e.id_a AS id, MIN(k.cluster_id) AS cluster_id
    FROM matches AS e
    JOIN clusters AS k ON k.id = e.id_b
    GROUP BY e.id_a
  ) AS m
  WHERE m.id = c.id AND m.cluster_id < c.cluster_id;
  IF @@row_count = 0 THEN
    LEAVE;
  END IF;
END LOOP;

CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_transit_stops`
CLUSTER BY city AS
WITH members AS (
  SELECT p.*, IFNULL(c.cluster_id, p.id) AS cluster_id
  FROM pts AS p
  LEFT JOIN clusters AS c ON c.id = p.id
),
merged AS (
  SELECT
    city, cluster_id,
    -- Ties go to the lowest feed_id, then stop_id.
    ARRAY_AGG(STRUCT(feed_id, stop_id, stop_lat, stop_lon)
              ORDER BY n_trips_day DESC, feed_id, stop_id LIMIT 1)[OFFSET(0)] AS busiest,
    COUNT(*) AS n_feed_stops,
    SUM(n_trips_day) AS n_trips_day,
    SUM(n_routes) AS n_routes,
    MIN(first_dep_s) AS first_dep_s,
    MAX(last_dep_s) AS last_dep_s,
    LOGICAL_OR(is_overnight) AS is_overnight,
    ARRAY_CONCAT_AGG(route_types) AS all_types
  FROM members
  GROUP BY city, cluster_id
)
SELECT
  city, busiest.feed_id, busiest.stop_id, busiest.stop_lat, busiest.stop_lon,
  n_feed_stops, n_trips_day, n_routes, first_dep_s, last_dep_s, is_overnight,
  ARRAY(SELECT DISTINCT t FROM UNNEST(all_types) AS t ORDER BY t) AS route_types
FROM merged;
