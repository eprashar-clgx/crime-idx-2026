-- Every block group in each model city's state, flagged in or out of the city (ADR 0022).
-- This table is the city family's output, one row per city x geoid; there is no bg_city.
-- within_city: the BG centroid (spherical) is within the union of the city's place polygons.
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_city_bgs`
CLUSTER BY city AS
WITH city_place AS (
  SELECT c.city, c.state_fips, ST_UNION_AGG(p.geometry) AS geometry
  FROM `{bq_project}.{city_crime_dataset}.city_config` AS c
  JOIN `{bq_project}.{boundaries_dataset}.{place_boundary_table}` AS p
    ON p.statefp = c.state_fips AND p.placefp = c.place_fips
  GROUP BY c.city, c.state_fips
)
SELECT
  cp.city,
  bg.geoid,
  ST_WITHIN(ST_CENTROID(bg.geometry), cp.geometry) AS within_city
FROM city_place AS cp
JOIN `{bq_project}.{boundaries_dataset}.{bg_boundary_table}` AS bg
  ON bg.statefp = cp.state_fips
