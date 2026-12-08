-- Road features the roadway build reads: S1100 interstate / limited-access, S1200 secondary,
-- S1630 ramp. Codes mirror regression_modelling.data_wrangling.roadway.tiger._KEEP_MTFCC.
CREATE OR REPLACE TABLE `{project}.{dataset}.{analysis_table}`
OPTIONS (description = "TIGER/Line {year} ROADS, MTFCC S1100/S1200/S1630 only, from {raw_table}. One row per road per county file.")
AS
SELECT state_fips, county_fips, linearid, mtfcc, fullname, geometry
FROM `{project}.{dataset}.{raw_table}`
WHERE mtfcc IN ('S1100', 'S1200', 'S1630');
