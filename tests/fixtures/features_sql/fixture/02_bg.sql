-- Reads step 01's table, so it only works when steps run in NN_ order.
-- Literal braces are doubled ({{ }}) because the runner fills placeholders with str.format;
-- that applies to comments too.
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.bg_fixture` AS
SELECT geoid, LENGTH(geoid) AS geoid_len,
       JSON_VALUE(JSON '{{"source": "fixture"}}', '$.source') AS source
FROM `{bq_project}.{features_dataset}.stg_fixture_stage`;
