$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $project
$python = Join-Path $project '.venv\Scripts\python.exe'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fffffff'
$backupDirectory = Join-Path $project "archive\index_backups_$stamp"
New-Item -ItemType Directory -Force -Path $backupDirectory | Out-Null
$paths = @(
    'ARCHITECTURE.md',
    'development\management\metadata\dependencies.json',
    'development\management\metadata\external_dependencies.json',
    'docs\ARCHITECTURE.md',
    'docs\dependencies.json'
)
foreach ($path in $paths) {
    if (Test-Path -LiteralPath $path) {
        $name = $path.Replace('\', '__').Replace('/', '__')
        Copy-Item -LiteralPath $path -Destination (Join-Path $backupDirectory $name)
    }
}
& $python -m development.management.architecture_manager
if ($LASTEXITCODE -ne 0) {
    throw '架構掃描失敗，請檢查備份及掃描輸出。'
}
Copy-Item -LiteralPath 'ARCHITECTURE.md' -Destination 'docs\ARCHITECTURE.md' -Force
Copy-Item -LiteralPath 'development\management\metadata\dependencies.json' -Destination 'docs\dependencies.json' -Force
Write-Output '架構與依賴索引已更新。'
