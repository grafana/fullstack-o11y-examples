-- Verify the db-o11y collector privileges created by setup.sql.
-- Source: Database Observability docs, "Verify user privileges" (Amazon RDS for SQL Server).
--
-- Connect as the db-o11y login, NOT the RDS master login, so the results show the
-- privileges that are effective for the collector. For example:
--   sqlcmd -S <rds-endpoint>,1433 -U db-o11y -P '<DBO11Y_LOGIN_PASSWORD>' -C -i verify.sql

USE [master];
GO

-- Server DMV access is required in addition to the database-level grants.
DECLARE @server_permission sysname = CASE
  WHEN CONVERT(int, SERVERPROPERTY('ProductMajorVersion')) >= 16
    THEN N'VIEW SERVER PERFORMANCE STATE'
  ELSE N'VIEW SERVER STATE'
END;
SELECT @server_permission AS required_server_permission,
  HAS_PERMS_BY_NAME(NULL, NULL, @server_permission) AS can_collect_server_metrics;
IF COALESCE(HAS_PERMS_BY_NAME(NULL, NULL, @server_permission), 0) <> 1
BEGIN
  DECLARE @message nvarchar(2048) = N'Missing ' + @server_permission
    + N'. Connect as the RDS master login and grant it to [db-o11y] in [master].';
  THROW 51000, @message, 1;
END;
GO

-- Databases schema details can reach. Should list bookstore and shipping.
SELECT name FROM sys.databases WHERE HAS_DBACCESS(name) = 1;
GO

-- ─── bookstore ──────────────────────────────────────────────────────────────
USE [bookstore];
GO

-- Query Store is readable on the connected database. Expect one row with actual_state_desc = READ_WRITE.
SELECT DB_NAME() AS database_name, actual_state_desc FROM sys.database_query_store_options;
GO

-- Effective permission to read schema metadata on the current database. Expect 1.
SELECT HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'VIEW DEFINITION') AS can_view_definition;
GO

-- Query Store access. Expect at least one value to be 1; unsupported permissions return NULL.
SELECT
  HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'VIEW DATABASE STATE') AS can_view_database_state,
  HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'VIEW DATABASE PERFORMANCE STATE') AS can_view_database_performance_state;
GO

-- ─── shipping ───────────────────────────────────────────────────────────────
USE [shipping];
GO

-- Expect one row with actual_state_desc = READ_WRITE.
SELECT DB_NAME() AS database_name, actual_state_desc FROM sys.database_query_store_options;
GO

-- Expect 1.
SELECT HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'VIEW DEFINITION') AS can_view_definition;
GO

-- Query Store access. Expect at least one value to be 1.
SELECT
  HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'VIEW DATABASE STATE') AS can_view_database_state,
  HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'VIEW DATABASE PERFORMANCE STATE') AS can_view_database_performance_state;
GO

-- If a Query Store query returns no rows or an error, or can_view_definition returns 0,
-- the grants are not effective on that database. Re-run the database-level grants from
-- setup.sql (VIEW DATABASE [PERFORMANCE] STATE and VIEW DEFINITION) in that database.
