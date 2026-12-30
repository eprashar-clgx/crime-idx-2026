-- Stops near a risky facility: a convenience or liquor store within 150 m.
-- One row per city x stop, as in stg_transit_stops.
-- is_risky_allnight is set per stop, before the block-group step. Combining block-group
-- averages would flag a block group whose risky stop and overnight stop are different stops.
-- Distances use the same flat projection as 04_stops.
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_transit_risky`
CLUSTER BY city AS
WITH facilities AS (
  SELECT lat, lon, ST_GEOGPOINT(lon, lat) AS geom
  FROM `{bq_project}.{poi_dataset}.convenience_stores_points`
  UNION ALL
  SELECT lat, lon, ST_GEOGPOINT(lon, lat) AS geom
  FROM `{bq_project}.{poi_dataset}.liquor_stores_points`
),
stops AS (
  SELECT
    city, feed_id, stop_id, stop_lat, stop_lon, is_overnight,
    ST_GEOGPOINT(stop_lon, stop_lat) AS geom,
    COS(AVG(stop_lat) OVER (PARTITION BY city) * ACOS(-1) / 180) AS cos_lat0
  FROM `{bq_project}.{features_dataset}.stg_transit_stops`
),
risky AS (
  SELECT DISTINCT s.city, s.feed_id, s.stop_id
  FROM stops AS s
  JOIN facilities AS f
    -- Wider than 150 m so the flat distance decides, not this prefilter.
    ON ST_DWITHIN(s.geom, f.geom, 200)
  WHERE SQRT(POW((s.stop_lon - f.lon) * s.cos_lat0, 2) + POW(s.stop_lat - f.lat, 2))
        * ACOS(-1) / 180 * 6371000 <= 150
)
SELECT
  s.city, s.feed_id, s.stop_id,
  r.stop_id IS NOT NULL AS is_risky,
  r.stop_id IS NOT NULL AND s.is_overnight AS is_risky_allnight
FROM stops AS s
LEFT JOIN risky AS r
  ON r.city = s.city AND r.feed_id = s.feed_id AND r.stop_id = s.stop_id
