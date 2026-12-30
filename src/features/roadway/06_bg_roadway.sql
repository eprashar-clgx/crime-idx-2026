-- The seven roadway predictors, one row per in-city block group.
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.bg_roadway`
OPTIONS (description = "Roadway predictors per in-city block group (TIGER/Line {tiger_year}, HPMS {hpms_year}).")
AS
WITH bg AS (
  SELECT c.city, c.geoid, b.geometry, ST_CENTROID(b.geometry) AS centroid,
         ST_AREA(b.geometry) / 1e6 AS area_km2
  FROM `{bq_project}.{features_dataset}.stg_city_bgs` AS c
  JOIN `{bq_project}.{boundaries_dataset}.{bg_boundary_table}` AS b USING (geoid)
  WHERE c.within_city
),
city_roads AS (
  SELECT cc.city, r.mtfcc, r.geometry
  FROM `{bq_project}.{features_dataset}.stg_roadway_city_counties` AS cc
  JOIN `{bq_project}.{features_dataset}.stg_roadway_tiger_roads` AS r USING (state_fips, county_fips)
  WHERE r.mtfcc IN ('S1630', 'S1100')
),
nearest AS (
  SELECT bg.city, bg.geoid,
    MIN(IF(r.mtfcc = 'S1630', ST_DISTANCE(bg.centroid, r.geometry), NULL)) AS ramp_m,
    MIN(IF(r.mtfcc = 'S1100', ST_DISTANCE(bg.centroid, r.geometry), NULL)) AS interstate_m
  FROM bg JOIN city_roads AS r USING (city)
  GROUP BY bg.city, bg.geoid
),
-- The spatial joins below match on geometry alone and keep only the city's counties afterwards:
-- adding city to the join condition stops BigQuery using its spatial index (minutes, not seconds).
ramp_hits AS (
  SELECT bg.city, bg.geoid, r.state_fips, r.county_fips
  FROM bg JOIN `{bq_project}.{features_dataset}.stg_roadway_tiger_roads` AS r
    ON ST_INTERSECTS(bg.geometry, r.geometry)
  WHERE r.mtfcc = 'S1630'
),
ramps AS (
  SELECT city, geoid, COUNT(*) AS n
  FROM ramp_hits
  JOIN `{bq_project}.{features_dataset}.stg_roadway_city_counties` USING (city, state_fips, county_fips)
  GROUP BY city, geoid
),
-- HPMS other principal and minor arterials, mainline only. Freeways (f_system 1-2) are left to
-- nearest_interstate_m. A section in two county pulls counts once (objectid is unique in a state).
arterial_hits AS (
  SELECT bg.city, bg.geoid, h.state_fips, h.county_fips, h.objectid,
    ST_LENGTH(ST_INTERSECTION(h.geometry, bg.geometry)) / 1000 AS km
  FROM bg JOIN `{bq_project}.{roadway_dataset}.hpms_{hpms_year}` AS h
    ON ST_INTERSECTS(bg.geometry, h.geometry)
  WHERE h.f_system IN (3, 4) AND h.facility_type IN (1, 2)
),
arterials AS (
  SELECT city, geoid, SUM(km) AS km
  FROM (
    SELECT city, geoid, objectid, ANY_VALUE(km) AS km
    FROM arterial_hits
    JOIN `{bq_project}.{features_dataset}.stg_roadway_city_counties` USING (city, state_fips, county_fips)
    GROUP BY city, geoid, objectid
  )
  GROUP BY city, geoid
),
-- A junction on a block-group line counts in every block group it touches.
junction_hits AS (
  SELECT bg.city, bg.geoid, j.state_fips, j.county_fips
  FROM bg JOIN `{bq_project}.{features_dataset}.stg_roadway_junctions` AS j
    ON ST_INTERSECTS(bg.geometry, j.geometry)
),
junctions AS (
  SELECT city, geoid, COUNT(*) AS n
  FROM junction_hits
  JOIN `{bq_project}.{features_dataset}.stg_roadway_city_counties` USING (city, state_fips, county_fips)
  GROUP BY city, geoid
),
-- A node on a block-group line counts in none of them.
nodes AS (
  SELECT bg.city, bg.geoid,
    COUNTIF(n.deg_street = 3) AS n_t,
    COUNTIF(n.deg_street >= 4) AS n_x,
    COUNTIF(n.deg_street = 1 AND n.deg_all = 1) AS n_dead
  FROM bg JOIN `{bq_project}.{features_dataset}.stg_roadway_street_nodes` AS n
    ON ST_WITHIN(n.geometry, bg.geometry)
  GROUP BY bg.city, bg.geoid
)
SELECT
  bg.geoid,
  bg.city,
  nearest.ramp_m AS roadway_nearest_ramp_m,
  nearest.interstate_m AS roadway_nearest_interstate_m,
  IFNULL(ramps.n, 0) AS roadway_ramp_count,
  IFNULL(arterials.km, 0) / bg.area_km2 AS roadway_arterial_density,
  IFNULL(junctions.n, 0) / bg.area_km2 AS roadway_intersection_density,
  SAFE_DIVIDE(nodes.n_x, nodes.n_t + nodes.n_x) AS roadway_x_ratio,
  SAFE_DIVIDE(nodes.n_dead, nodes.n_dead + nodes.n_t + nodes.n_x) AS roadway_deadend_share
FROM bg
LEFT JOIN nearest USING (city, geoid)
LEFT JOIN ramps USING (city, geoid)
LEFT JOIN arterials USING (city, geoid)
LEFT JOIN junctions USING (city, geoid)
LEFT JOIN nodes USING (city, geoid);
