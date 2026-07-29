:setvar RawPath ".\data\raw"
:setvar ReferencePath ".\data\reference"

:ON ERROR EXIT

:r 00_create_database.sql
:r 01_source_schema.sql
:r 02_load_source_data.sql
:r 03_build_star_schema.sql
:r 04_reporting_views.sql
:r 06_validation_tests.sql

PRINT 'Service Operations & SLA Performance Analytics build completed.';
GO
