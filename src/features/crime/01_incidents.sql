-- City incidents, cleaned: one row per offence kept, with its block group and category (#49).
-- Key: city x source_row x split_ord. Same rules as the frozen load_crime_data ->
-- sjoin_crimes_to_bgs -> map_crime_categories. Also writes stg_crime_step_counts, the rows
-- left per city after each cleaning step.
DECLARE stack_sql STRING;

-- Placeholder points are compared with the WGS84 geom, so they must be in WGS84 too.
ASSERT NOT EXISTS (
  SELECT 1
  FROM `{bq_project}.{city_crime_dataset}.city_drop_points`
  JOIN `{bq_project}.{city_crime_dataset}.city_config` USING (city)
  WHERE source_crs != 'EPSG:4326'
) AS 'city_drop_points has a city whose source_crs is not EPSG:4326';

-- 1. Rename and stack. Every raw table has its own column names, so the query is built from
--    city_config: one SELECT per city onto shared names. This is the only dynamic SQL.
SET stack_sql = (
  SELECT STRING_AGG(FORMAT(
    """SELECT %T AS city, source_row, `%s` AS date_text,
         SAFE.PARSE_DATETIME(%T, `%s`) AS occurred_at,
         `%s` AS offense_text, %s AS refine_text, %s AS dedup_key, geom
       FROM `%s`""",
    city, date_col, date_format, date_col, offense_col,
    IF(refine_col IS NULL, 'CAST(NULL AS STRING)', FORMAT('`%s`', refine_col)),
    IF(ARRAY_LENGTH(dedup_keys) = 0, 'CAST(NULL AS STRING)',
       FORMAT('TO_JSON_STRING([`%s`])', ARRAY_TO_STRING(dedup_keys, '`, `'))),
    raw_table), '\nUNION ALL\n')
  FROM `{bq_project}.{city_crime_dataset}.city_config`
);
EXECUTE IMMEDIATE 'CREATE TEMP TABLE stacked AS ' || stack_sql;

ASSERT NOT EXISTS (
  SELECT 1 FROM stacked WHERE date_text IS NOT NULL AND occurred_at IS NULL
) AS 'a published date does not match its city_config.date_format';

-- 2. Keep the city's year window.
CREATE TEMP TABLE in_year AS
SELECT s.*, c.explode_delim
FROM stacked AS s
JOIN `{bq_project}.{city_crime_dataset}.city_config` AS c USING (city)
WHERE (c.year_start IS NULL OR s.occurred_at >= DATETIME(c.year_start))
  AND (c.year_end IS NULL OR s.occurred_at < DATETIME(c.year_end));

-- 3. One row per offence where a cell packs several ("13A;13C").
CREATE TEMP TABLE split_offences AS
SELECT y.* EXCEPT (offense_text, explode_delim), split_ord,
  IF(y.explode_delim IS NULL, code, TRIM(code)) AS raw_code
FROM in_year AS y,
  UNNEST(IF(explode_delim IS NULL OR offense_text IS NULL,
            [offense_text], SPLIT(offense_text, explode_delim))) AS code WITH OFFSET AS split_ord;

-- 4. Discard geocoder placeholder points.
CREATE TEMP TABLE real_points AS
SELECT s.*
FROM split_offences AS s
WHERE NOT EXISTS (
  SELECT 1
  FROM `{bq_project}.{city_crime_dataset}.city_drop_points` AS d
  WHERE d.city = s.city
    AND ROUND(ST_Y(s.geom), 5) = ROUND(d.latitude, 5)
    AND ROUND(ST_X(s.geom), 5) = ROUND(d.longitude, 5)
);

-- 5. One row per offence where the source has one per person involved: prefer a row with a
--    point, then file order.
CREATE TEMP TABLE deduplicated AS
SELECT *
FROM real_points
WHERE TRUE
QUALIFY dedup_key IS NULL
  OR ROW_NUMBER() OVER (PARTITION BY city, dedup_key
                        ORDER BY geom IS NOT NULL DESC, source_row) = 1;

-- 6. Block group the point is strictly within, among the city's state's block groups. The
--    spatial join has no other condition: adding city to it turns off BigQuery's spatial
--    index and compares every point with every block group.
CREATE TEMP TABLE bg_matches AS
SELECT m.*
FROM (
  SELECT i.city, i.source_row, i.split_ord, bg.geoid
  FROM deduplicated AS i
  JOIN `{bq_project}.{boundaries_dataset}.{bg_boundary_table}` AS bg
    ON ST_WITHIN(i.geom, bg.geometry)
) AS m
JOIN `{bq_project}.{features_dataset}.stg_city_bgs` AS cb USING (city, geoid);

-- 7. Drop rows without a point and map the category. A point in no block group keeps a NULL
--    geoid; one in several (overlapping polygons) takes the lowest geoid.
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_crime_incidents`
CLUSTER BY city, geoid AS
SELECT
  i.city, i.source_row, i.split_ord, i.occurred_at, i.raw_code,
  -- Oakland: some codes are too coarse, so the category also needs a match in refine_col.
  IF(r.pattern IS NOT NULL
       AND NOT REGEXP_CONTAINS(IFNULL(i.refine_text, ''), CONCAT('(?i)', r.pattern)),
     NULL, m.category) AS crime_category,
  g.geoid, i.geom
FROM deduplicated AS i
LEFT JOIN `{bq_project}.{city_crime_dataset}.city_code_map` AS m
  ON m.city = i.city AND m.raw_code = i.raw_code
LEFT JOIN `{bq_project}.{city_crime_dataset}.city_refine_patterns` AS r
  ON r.city = i.city AND r.raw_code = i.raw_code
LEFT JOIN (
  SELECT city, source_row, split_ord, MIN(geoid) AS geoid
  FROM bg_matches
  GROUP BY city, source_row, split_ord
) AS g
  ON g.city = i.city AND g.source_row = i.source_row AND g.split_ord = i.split_ord
WHERE i.geom IS NOT NULL;

CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_crime_step_counts` AS
SELECT *
FROM (SELECT city, COUNT(*) AS raw FROM stacked GROUP BY city)
LEFT JOIN (SELECT city, COUNT(*) AS in_year FROM in_year GROUP BY city) USING (city)
LEFT JOIN (SELECT city, COUNT(*) AS split FROM split_offences GROUP BY city) USING (city)
LEFT JOIN (SELECT city, COUNT(*) AS real_point FROM real_points GROUP BY city) USING (city)
LEFT JOIN (SELECT city, COUNT(*) AS deduplicated FROM deduplicated GROUP BY city) USING (city)
LEFT JOIN (
  SELECT city, COUNT(*) AS with_point, COUNT(geoid) AS matched_to_bg,
    COUNT(crime_category) AS mapped
  FROM `{bq_project}.{features_dataset}.stg_crime_incidents` GROUP BY city) USING (city)
LEFT JOIN (
  SELECT city, COUNT(*) AS bg_match_pairs FROM bg_matches GROUP BY city) USING (city);
