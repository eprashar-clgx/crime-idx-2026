-- One representative service date per feed: the full-service weekday nearest the target date.
-- Full service = at least 80% of the feed's busiest weekday, by active trips. This skips
-- special dates that are in the calendar but run almost nothing.
-- Some feeds pad ids and dates with spaces, so every GTFS value is trimmed when read.
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_transit_service_date`
CLUSTER BY city, feed_id AS
WITH calendar AS (
  SELECT
    city, feed_id, TRIM(service_id) AS service_id,
    PARSE_DATE('%Y%m%d', TRIM(start_date)) AS start_date,
    PARSE_DATE('%Y%m%d', TRIM(end_date)) AS end_date,
    -- Position = EXTRACT(DAYOFWEEK), where Sunday is 1.
    [IFNULL(TRIM(sunday), '0'), IFNULL(TRIM(monday), '0'), IFNULL(TRIM(tuesday), '0'),
     IFNULL(TRIM(wednesday), '0'), IFNULL(TRIM(thursday), '0'), IFNULL(TRIM(friday), '0'),
     IFNULL(TRIM(saturday), '0')] AS runs_on
  FROM `{bq_project}.{transit_dataset}.gtfs_calendar`
),
exceptions AS (
  SELECT
    city, feed_id, TRIM(service_id) AS service_id,
    PARSE_DATE('%Y%m%d', TRIM(date)) AS service_date,
    TRIM(exception_type) AS exception_type
  FROM `{bq_project}.{transit_dataset}.gtfs_calendar_dates`
),
feed_range AS (
  SELECT city, feed_id, MIN(first_date) AS first_date, MAX(last_date) AS last_date
  FROM (
    SELECT city, feed_id, start_date AS first_date, end_date AS last_date FROM calendar
    UNION ALL
    SELECT city, feed_id, service_date, service_date FROM exceptions
  )
  GROUP BY city, feed_id
),
all_dates AS (
  SELECT city, feed_id, service_date,
         EXTRACT(DAYOFWEEK FROM service_date) BETWEEN 2 AND 6 AS is_weekday
  FROM feed_range, UNNEST(GENERATE_DATE_ARRAY(first_date, last_date)) AS service_date
),
-- Weekdays only, unless the feed has none.
candidates AS (
  SELECT city, feed_id, service_date
  FROM all_dates
  QUALIFY is_weekday OR NOT LOGICAL_OR(is_weekday) OVER (PARTITION BY city, feed_id)
),
active_services AS (
  (
    SELECT d.city, d.feed_id, d.service_date, c.service_id
    FROM candidates AS d
    JOIN calendar AS c
      ON c.city = d.city AND c.feed_id = d.feed_id
     AND d.service_date BETWEEN c.start_date AND c.end_date
     AND c.runs_on[ORDINAL(EXTRACT(DAYOFWEEK FROM d.service_date))] = '1'
    UNION DISTINCT
    SELECT city, feed_id, service_date, service_id FROM exceptions WHERE exception_type = '1'
  )
  EXCEPT DISTINCT
  SELECT city, feed_id, service_date, service_id FROM exceptions WHERE exception_type = '2'
),
service_trips AS (
  SELECT city, feed_id, TRIM(service_id) AS service_id, COUNT(*) AS n_trips
  FROM `{bq_project}.{transit_dataset}.gtfs_trips`
  GROUP BY 1, 2, 3
),
date_trips AS (
  SELECT d.city, d.feed_id, d.service_date, IFNULL(SUM(t.n_trips), 0) AS n_active_trips
  FROM candidates AS d
  LEFT JOIN active_services AS a
    ON a.city = d.city AND a.feed_id = d.feed_id AND a.service_date = d.service_date
  LEFT JOIN service_trips AS t
    ON t.city = a.city AND t.feed_id = a.feed_id AND t.service_id = a.service_id
  GROUP BY d.city, d.feed_id, d.service_date
),
full_service AS (
  SELECT *
  FROM date_trips
  QUALIFY n_active_trips >= 0.8 * MAX(n_active_trips) OVER (PARTITION BY city, feed_id)
)
SELECT city, feed_id, service_date, n_active_trips
FROM full_service
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY city, feed_id
  ORDER BY ABS(DATE_DIFF(service_date, DATE '{transit_target_date}', DAY)), service_date
) = 1
