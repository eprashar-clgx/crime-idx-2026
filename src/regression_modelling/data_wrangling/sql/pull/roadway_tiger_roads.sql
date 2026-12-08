-- TIGER road features (S1100/S1200/S1630) for one county. Geometry as WKB, NAD83 lon/lat.
SELECT linearid, mtfcc, fullname, ST_ASBINARY(geometry) AS geometry_wkb
FROM `{bq_project}.{table}`
WHERE state_fips = '{state_fips}' AND county_fips = '{county_fips}'
ORDER BY linearid
