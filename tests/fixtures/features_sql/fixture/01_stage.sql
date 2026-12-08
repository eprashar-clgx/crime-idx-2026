-- Fixture feature family for the runner tests and the one live end-to-end check (#46).
CREATE OR REPLACE TABLE `{bq_project}.{features_dataset}.stg_fixture_stage` AS
SELECT geoid FROM UNNEST(['010010201001', '010010201002']) AS geoid;
