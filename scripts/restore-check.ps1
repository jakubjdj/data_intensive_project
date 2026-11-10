param(
    [Parameter(Mandatory=$true)][ValidateSet('fi','se','de')][string]$Country,
    [Parameter(Mandatory=$true)][string]$Backup
)
$ErrorActionPreference = 'Stop'
$backupPath = (Resolve-Path -LiteralPath $Backup).Path
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    # A new isolated database, never the running operational database.
    $restoreDatabase = 'restore_check_' + (Get-Date -Format 'yyyyMMddHHmmss')
    $service = "db-$Country"
    docker compose cp $backupPath "${service}:/tmp/restore-check.dump"
    if ($LASTEXITCODE -ne 0) { throw 'Backup copy failed' }
    docker compose exec -T $service createdb -U incident $restoreDatabase
    if ($LASTEXITCODE -ne 0) { throw 'Isolated database creation failed' }
    docker compose exec -T $service pg_restore -U incident -d $restoreDatabase --exit-on-error /tmp/restore-check.dump
    if ($LASTEXITCODE -ne 0) { throw 'Restore failed' }
    docker compose exec -T $service psql -U incident -d $restoreDatabase -c 'SELECT (SELECT count(*) FROM incidents) AS incidents, (SELECT count(*) FROM history) AS history;'
    if ($LASTEXITCODE -ne 0) { throw 'Restored data check failed' }
    Write-Output "Restore verified in $service / $restoreDatabase. Database retained for inspection."
} finally { Pop-Location }
