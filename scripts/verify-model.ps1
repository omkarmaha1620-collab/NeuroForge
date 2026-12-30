param([switch]$All, [string]$StartAt)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Run scripts\start.ps1 -Runner first to install NeuroForge.' }
$arguments = @('-u', 'benchmarks/live_model.py')
if ($All) { $arguments += '--all' }
if ($StartAt) { $arguments += @('--start-at', $StartAt) }
& $python @arguments
if ($LASTEXITCODE -ne 0) { throw 'Verification stopped. See the report.json path printed above.' }
