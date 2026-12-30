-- Service at each GTFS stop_id on the feed's representative date.
-- One row per city x feed x stop_id with at least one trip that day.
-- Times count from service midnight and can pass 24:00:00 (25:30:00 is 01:30 the next day),
-- so a stop is overnight if its first departure is before 05:00 or its last is at or after
-- 24:00.
-- A trip listed in frequencies.txt would count once, not once per headway. No current feed
-- has any (gtfs_frequencies is empty).
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_transit_stop_service`
CLUSTER BY city, feed_id AS
WITH scheduled AS (
  SELECT d.city, d.feed_id, TRIM(c.service_id) AS service_id
  FROM `{bq_project}.{features_dataset}.stg_transit_service_date` AS d
  JOIN `{bq_project}.{transit_dataset}.gtfs_calendar` AS c
    ON c.city = d.city AND c.feed_id = d.feed_id
   AND d.service_date BETWEEN PARSE_DATE('%Y%m%d', TRIM(c.start_date))
                          AND PARSE_DATE('%Y%m%d', TRIM(c.end_date))
  WHERE TRIM(CASE EXTRACT(DAYOFWEEK FROM d.service_date)
               WHEN 1 THEN c.sunday WHEN 2 THEN c.monday WHEN 3 THEN c.tuesday
               WHEN 4 THEN c.wednesday WHEN 5 THEN c.thursday WHEN 6 THEN c.friday
               ELSE c.saturday END) = '1'
),
exceptions AS (
  SELECT d.city, d.feed_id, TRIM(x.service_id) AS service_id,
         TRIM(x.exception_type) AS exception_type
  FROM `{bq_project}.{features_dataset}.stg_transit_service_date` AS d
  JOIN `{bq_project}.{transit_dataset}.gtfs_calendar_dates` AS x
    ON x.city = d.city AND x.feed_id = d.feed_id
   AND PARSE_DATE('%Y%m%d', TRIM(x.date)) = d.service_date
),
active_services AS (
  (
    SELECT city, feed_id, service_id FROM scheduled
    UNION DISTINCT
    SELECT city, feed_id, service_id FROM exceptions WHERE exception_type = '1'
  )
  EXCEPT DISTINCT
  SELECT city, feed_id, service_id FROM exceptions WHERE exception_type = '2'
),
trips AS (
  SELECT
    t.city, t.feed_id, TRIM(t.trip_id) AS trip_id, TRIM(t.route_id) AS route_id,
    CAST(TRIM(r.route_type) AS INT64) AS route_type,
    a.service_id IS NOT NULL AS is_active
  FROM `{bq_project}.{transit_dataset}.gtfs_trips` AS t
  JOIN `{bq_project}.{transit_dataset}.gtfs_routes` AS r
    ON r.city = t.city AND r.feed_id = t.feed_id AND TRIM(r.route_id) = TRIM(t.route_id)
  LEFT JOIN active_services AS a
    ON a.city = t.city AND a.feed_id = t.feed_id AND a.service_id = TRIM(t.service_id)
),
stop_times AS (
  SELECT
    city, feed_id, TRIM(trip_id) AS trip_id, TRIM(stop_id) AS stop_id,
    SPLIT(TRIM(departure_time), ':') AS hms
  FROM `{bq_project}.{transit_dataset}.gtfs_stop_times`
),
departures AS (
  SELECT
    s.city, s.feed_id, s.stop_id, t.route_id, t.route_type, t.is_active,
    CAST(s.hms[SAFE_OFFSET(0)] AS INT64) * 3600
      + CAST(s.hms[SAFE_OFFSET(1)] AS INT64) * 60
      + CAST(s.hms[SAFE_OFFSET(2)] AS INT64) AS dep_s
  FROM stop_times AS s
  JOIN trips AS t
    ON t.city = s.city AND t.feed_id = s.feed_id AND t.trip_id = s.trip_id
),
by_stop AS (
  SELECT
    city, feed_id, stop_id,
    COUNTIF(is_active) AS n_trips_day,
    COUNT(DISTINCT IF(is_active, route_id, NULL)) AS n_routes,
    MIN(IF(is_active, dep_s, NULL)) AS first_dep_s,
    MAX(IF(is_active, dep_s, NULL)) AS last_dep_s,
    -- Every route type that ever serves the stop, not only on the representative date.
    ARRAY_AGG(DISTINCT route_type ORDER BY route_type) AS route_types
  FROM departures
  GROUP BY city, feed_id, stop_id
)
SELECT
  city, feed_id, stop_id, n_trips_day, n_routes, first_dep_s, last_dep_s,
  IFNULL(first_dep_s < 5 * 3600 OR last_dep_s >= 24 * 3600, FALSE) AS is_overnight,
  route_types
FROM by_stop
WHERE n_trips_day > 0
