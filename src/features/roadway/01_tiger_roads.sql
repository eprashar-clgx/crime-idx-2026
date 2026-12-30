-- Road features the roadway predictors read: S1100 interstate / limited-access, S1200
-- secondary, S1630 ramp. One row per road per county file, as in the raw table.
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_roadway_tiger_roads`
OPTIONS (description = "TIGER/Line {tiger_year} ROADS, MTFCC S1100/S1200/S1630 only. One row per road per county file.")
AS
SELECT state_fips, county_fips, linearid, mtfcc, fullname, geometry
FROM `{bq_project}.{roadway_dataset}.tiger_roads_{tiger_year}`
WHERE mtfcc IN ('S1100', 'S1200', 'S1630');
