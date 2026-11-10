param([string]$Destination = (Join-Path $PSScriptRoot '..\backups'))
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
Push-Location $projectRoot
try {
    New-Item -ItemType Directory -Path $Destination -Force | Out-Null
    $backupRoot = (Resolve-Path -LiteralPath $Destination).Path
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    foreach ($country in @('fi','se','de')) {
        $service = "db-$country"
        docker compose exec -T $service pg_dump -U incident -d incidents -Fc -f /tmp/incident-backup.dump
        if ($LASTEXITCODE -ne 0) { throw "Backup failed for $country" }
        $target = Join-Path $backupRoot "$country-$stamp.dump"
        docker compose cp "${service}:/tmp/incident-backup.dump" $target
        if ($LASTEXITCODE -ne 0) { throw "Copy failed for $country" }
        Write-Output "Saved $target"
    }
} finally { Pop-Location }
