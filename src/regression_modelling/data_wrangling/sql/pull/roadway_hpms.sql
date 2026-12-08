-- HPMS sections (f_system 1-4 mainline + ramps) pulled for one county. Geometry as WKB, WGS84.
SELECT objectid, route_id, f_system, facility_type, aadt, aadt_single_unit, aadt_combination,
       through_lanes, access_control, speed_limit, nhs, county_id,
       ST_ASBINARY(geometry) AS geometry_wkb
FROM `{bq_project}.{table}`
WHERE state_fips = '{state_fips}' AND county_fips = '{county_fips}'
ORDER BY objectid
