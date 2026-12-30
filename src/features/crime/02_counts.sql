-- Incident counts per city x block group (#49): every block group in the city, including
-- those with no incidents, plus block groups outside it with at least one.
-- total_count includes offences that map to no category. Composites exclude vandalism and
-- arson (docs/weightage_methodology.md).
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.bg_crime_counts`
CLUSTER BY city AS
WITH counts AS (
  SELECT
    city, geoid,
    COUNT(*) AS total_count,
    COUNTIF(crime_category = 'assault') AS assault_count,
    COUNTIF(crime_category = 'murder') AS murder_count,
    COUNTIF(crime_category = 'rape') AS rape_count,
    COUNTIF(crime_category = 'robbery') AS robbery_count,
    COUNTIF(crime_category = 'burglary') AS burglary_count,
    COUNTIF(crime_category = 'larceny') AS larceny_count,
    COUNTIF(crime_category = 'mvt') AS mvt_count,
    COUNTIF(crime_category = 'vandal') AS vandal_count,
    COUNTIF(crime_category = 'fire') AS fire_count,
    COUNTIF(crime_category IN ('assault', 'murder', 'rape', 'robbery')) AS violent_count,
    COUNTIF(crime_category IN ('burglary', 'larceny', 'mvt')) AS property_count
  FROM `{bq_project}.{features_dataset}.stg_crime_incidents`
  WHERE geoid IS NOT NULL
  GROUP BY city, geoid
)
SELECT
  b.city, b.geoid, SUBSTR(b.geoid, 1, 5) AS county_fips, b.within_city,
  IFNULL(c.total_count, 0) AS total_count,
  IFNULL(c.assault_count, 0) AS assault_count,
  IFNULL(c.murder_count, 0) AS murder_count,
  IFNULL(c.rape_count, 0) AS rape_count,
  IFNULL(c.robbery_count, 0) AS robbery_count,
  IFNULL(c.burglary_count, 0) AS burglary_count,
  IFNULL(c.larceny_count, 0) AS larceny_count,
  IFNULL(c.mvt_count, 0) AS mvt_count,
  IFNULL(c.vandal_count, 0) AS vandal_count,
  IFNULL(c.fire_count, 0) AS fire_count,
  IFNULL(c.violent_count, 0) AS violent_count,
  IFNULL(c.property_count, 0) AS property_count,
  IFNULL(c.violent_count + c.property_count, 0) AS cl_total_count
FROM `{bq_project}.{features_dataset}.stg_city_bgs` AS b
LEFT JOIN counts AS c USING (city, geoid)
WHERE b.within_city OR c.total_count > 0
