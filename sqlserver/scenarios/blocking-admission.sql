-- Check that the blocking.sh UPDATE is ready to be sampled, before the run you
-- want to observe.
--
-- Run in the bookstore database as a login with VIEW DATABASE STATE (db-o11y or
-- the RDS master login), for example:
--   sqlcmd -S <rds-endpoint>,1433 -U <login> -d bookstore -C -i sqlserver/scenarios/blocking-admission.sql
--
-- query_samples only samples queries that (1) Query Store admitted and (2)
-- Alloy's query_metrics collector tracks. With QUERY_CAPTURE_MODE = AUTO, Query
-- Store skips queries whose execution count, compile time, or runtime are below
-- thresholds Microsoft does not publish, so a few cheap executions may never be
-- admitted. query_metrics then tracks only the top statements_limit queries (50
-- by default) by total recent duration within statements_lookback (1h by
-- default). The held-lock UPDATEs run for as long as the lock is held, so they
-- rank high once admitted.
--
-- The ranking below mirrors the query Alloy v1.22.0 runs. An empty result means
-- the UPDATE is not admitted yet: run blocking.sh again (with a hold of 30s or
-- more), run `EXEC sp_query_store_flush_db;` as the master login or wait for the
-- Query Store flush interval (15 minutes by default), and re-check. When
-- rank_in_alloy_window is within the limit, the UPDATE is eligible for tracking;
-- confirm Alloy tracks it by looking for its query_hash in a query_association
-- log line.

SET NOCOUNT ON;

DECLARE @lookback_seconds int = 3600;  -- Alloy statements_lookback
DECLARE @limit int = 50;               -- Alloy statements_limit

WITH eligible AS (
  SELECT DISTINCT q.query_hash
  FROM sys.query_store_query q
  WHERE q.is_internal_query = 0
    AND q.query_hash IS NOT NULL
    AND q.last_execution_time >= DATEADD(SECOND, -@lookback_seconds, SYSUTCDATETIME())
),
ranked AS (
  SELECT q.query_hash,
         SUM(CONVERT(float, rs.avg_duration) * CONVERT(float, rs.count_executions)) AS total_duration_us,
         SUM(CONVERT(bigint, rs.count_executions)) AS executions,
         ROW_NUMBER() OVER (
           ORDER BY SUM(CONVERT(float, rs.avg_duration) * CONVERT(float, rs.count_executions)) DESC,
                    q.query_hash ASC) AS rank_in_alloy_window
  FROM sys.query_store_query q
  JOIN eligible e ON e.query_hash = q.query_hash
  JOIN sys.query_store_plan p ON p.query_id = q.query_id
  JOIN sys.query_store_runtime_stats rs ON rs.plan_id = p.plan_id
  JOIN sys.query_store_runtime_stats_interval i
    ON i.runtime_stats_interval_id = rs.runtime_stats_interval_id
  WHERE q.is_internal_query = 0
    AND i.end_time >= DATEADD(SECOND, -@lookback_seconds, SYSUTCDATETIME())
  GROUP BY q.query_hash
)
SELECT r.rank_in_alloy_window,
       CASE WHEN r.rank_in_alloy_window <= @limit THEN 'yes' ELSE 'no' END AS within_limit,
       CONVERT(varchar(18), r.query_hash, 1) AS query_hash,
       r.executions,
       CONVERT(decimal(18, 1), r.total_duration_us / 1000000.0) AS total_duration_s,
       LEFT(REPLACE(REPLACE(t.query_sql_text, CHAR(13), ' '), CHAR(10), ' '), 80) AS query_text
FROM ranked r
CROSS APPLY (
  SELECT TOP (1) qt.query_sql_text
  FROM sys.query_store_query q2
  JOIN sys.query_store_query_text qt ON qt.query_text_id = q2.query_text_id
  WHERE q2.query_hash = r.query_hash
) t
WHERE t.query_sql_text LIKE N'%UPDATE%books[_]inventory%stock[_]quantity%'
ORDER BY r.rank_in_alloy_window;
