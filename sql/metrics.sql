-- One row represents one recorded player. Retain both zero-round and extreme players.
-- COUNT(*) is the denominator for both retention metrics.
SELECT
    version,
    COUNT(*) AS users,
    SUM(CAST(retention_1 AS INTEGER)) AS retained_day_1,
    SUM(CAST(retention_7 AS INTEGER)) AS retained_day_7,
    AVG(CAST(retention_1 AS DOUBLE)) AS retention_day_1,
    AVG(CAST(retention_7 AS DOUBLE)) AS retention_day_7,
    SUM(sum_gamerounds) AS total_rounds,
    AVG(sum_gamerounds) AS mean_rounds,
    MEDIAN(sum_gamerounds) AS median_rounds,
    QUANTILE_CONT(sum_gamerounds, 0.95) AS p95_rounds,
    QUANTILE_CONT(sum_gamerounds, 0.99) AS p99_rounds,
    MAX(sum_gamerounds) AS max_rounds,
    COUNT(*) FILTER (WHERE sum_gamerounds = 0) AS zero_round_users
FROM players
GROUP BY version
ORDER BY version;
