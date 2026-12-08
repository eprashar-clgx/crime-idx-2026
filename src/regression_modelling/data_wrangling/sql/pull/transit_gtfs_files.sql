-- The GTFS files loaded for one feed: columns in file order and row counts (#27).
-- Rendered by transit.feeds.read_feed_bq; {table} comes from INGEST_SOURCES["transit"].
SELECT file, columns, n_rows, feed_snapshot
FROM `{bq_project}.{table}`
WHERE city = '{city}' AND feed_id = '{feed_id}'
