-- Counties each city's block groups are in. Roads, HPMS sections and junctions are read from
-- these counties only, so a nearer ramp across the county line is not seen (#67).
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_roadway_city_counties`
OPTIONS (description = "Counties holding each city's in-city block groups: the counties whose roads, HPMS sections and junctions the city's roadway predictors read.")
AS
SELECT DISTINCT city, SUBSTR(geoid, 1, 2) AS state_fips, SUBSTR(geoid, 3, 3) AS county_fips
FROM `{bq_project}.{features_dataset}.stg_city_bgs`
WHERE within_city;
