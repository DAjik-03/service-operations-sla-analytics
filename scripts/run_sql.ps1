[CmdletBinding()]
param
(
    [string]$ServerInstance = '.\SQLEXPRESS',
    [string]$ProjectRoot = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = 'Stop'

function Invoke-SqlBatches
{
    param
    (
        [Parameter(Mandatory)]
        [string]$ConnectionString,

        [Parameter(Mandatory)]
        [string]$SqlFile,

        [hashtable]$Variables = @{}
    )

    $sqlText = Get-Content -LiteralPath $SqlFile -Raw

    foreach ($key in $Variables.Keys)
    {
        $sqlText = $sqlText.Replace('$(' + $key + ')', $Variables[$key])
    }

    $sqlText = [regex]::Replace(
        $sqlText,
        '(?im)^\s*:(setvar|on error|r)\b.*$\r?\n?',
        ''
    )

    $batches = [regex]::Split(
        $sqlText,
        '(?im)^\s*GO\s*(?:--.*)?$'
    )

    $connection = [System.Data.SqlClient.SqlConnection]::new($ConnectionString)
    $connection.Open()

    try
    {
        foreach ($batch in $batches)
        {
            if ([string]::IsNullOrWhiteSpace($batch))
            {
                continue
            }

            $command = $connection.CreateCommand()
            $command.CommandTimeout = 0
            $command.CommandText = $batch
            [void]$command.ExecuteNonQuery()
        }
    }
    finally
    {
        $connection.Close()
        $connection.Dispose()
    }
}

$resolvedProjectRoot = (Resolve-Path -LiteralPath $ProjectRoot).Path
$rawPath = Join-Path $resolvedProjectRoot 'data\raw'
$referencePath = Join-Path $resolvedProjectRoot 'data\reference'
$sqlPath = Join-Path $resolvedProjectRoot 'sql'

$masterConnection =
    "Server=$ServerInstance;Database=master;Integrated Security=True;" +
    'TrustServerCertificate=True;Application Name=ServiceOpsPortfolioBuild'

$databaseConnection =
    "Server=$ServerInstance;Database=ServiceOperationsAnalytics;" +
    'Integrated Security=True;TrustServerCertificate=True;' +
    'Application Name=ServiceOpsPortfolioBuild'

$variables = @{
    RawPath = $rawPath
    ReferencePath = $referencePath
}

Write-Host "Building on SQL Server instance $ServerInstance"
Invoke-SqlBatches `
    -ConnectionString $masterConnection `
    -SqlFile (Join-Path $sqlPath '00_create_database.sql')

$orderedScripts = @(
    '01_source_schema.sql',
    '02_load_source_data.sql',
    '03_build_star_schema.sql',
    '04_reporting_views.sql',
    '06_validation_tests.sql'
)

foreach ($scriptName in $orderedScripts)
{
    Write-Host "Running $scriptName"
    Invoke-SqlBatches `
        -ConnectionString $databaseConnection `
        -SqlFile (Join-Path $sqlPath $scriptName) `
        -Variables $variables
}

Write-Host 'Build and validation completed successfully.'
