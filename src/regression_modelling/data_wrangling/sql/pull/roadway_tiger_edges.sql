-- TIGER road/path edges (MTFCC S1xxx) with topology node ids for one county. Geometry as
-- WKB, NAD83 lon/lat.
SELECT tlid, mtfcc, tnidf, tnidt, ST_ASBINARY(geometry) AS geometry_wkb
FROM `{bq_project}.{table}`
WHERE state_fips = '{state_fips}' AND county_fips = '{county_fips}'
ORDER BY tlid
