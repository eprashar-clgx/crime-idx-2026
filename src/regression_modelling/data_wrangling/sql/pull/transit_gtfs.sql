-- One GTFS file of one feed, as published, in file order (#27).
-- Rendered by transit.feeds.read_feed_bq with the file's own {columns} (transit.gtfs_files).
SELECT {columns}
FROM `{bq_project}.{table}`
WHERE city = '{city}' AND feed_id = '{feed_id}'
ORDER BY file_row
