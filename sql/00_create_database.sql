/*
Service Operations & SLA Performance Analytics
SQL Server 2022 database bootstrap

Run with sqlcmd mode enabled. The script is idempotent at database level.
*/

USE master;
GO

IF DB_ID(N'ServiceOperationsAnalytics') IS NULL
BEGIN
    CREATE DATABASE ServiceOperationsAnalytics;
END;
GO

ALTER DATABASE ServiceOperationsAnalytics SET RECOVERY SIMPLE;
GO

USE ServiceOperationsAnalytics;
GO

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'raw')
    EXEC(N'CREATE SCHEMA raw AUTHORIZATION dbo;');
IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'ops')
    EXEC(N'CREATE SCHEMA ops AUTHORIZATION dbo;');
IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'dw')
    EXEC(N'CREATE SCHEMA dw AUTHORIZATION dbo;');
IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'reporting')
    EXEC(N'CREATE SCHEMA reporting AUTHORIZATION dbo;');
IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'audit')
    EXEC(N'CREATE SCHEMA audit AUTHORIZATION dbo;');
GO
