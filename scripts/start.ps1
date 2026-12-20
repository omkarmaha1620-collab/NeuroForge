param([switch]$Runner)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
function Invoke-CheckedCommand {
  param([string]$Exe, [string[]]$Arguments)
  & $Exe @Arguments
  if ($LASTEXITCODE -ne 0) { throw "$Exe failed with exit code $LASTEXITCODE" }
}
Invoke-CheckedCommand py @('-3.12', '-m', 'venv', '.venv')
$python = (Resolve-Path .venv\Scripts\python.exe).Path
Invoke-CheckedCommand $python @('-m','pip','install','-r','backend/requirements.txt')
if ($Runner) {
  Invoke-CheckedCommand docker @('build','-t','neuroforge-runner:local','runner')
  $env:RUNNER_ENABLED = 'true'
}
Set-Location frontend
Invoke-CheckedCommand npm.cmd @('ci')
Invoke-CheckedCommand npm.cmd @('run','build')
Set-Location ../backend
Invoke-CheckedCommand $python @('-m','alembic','upgrade','head')
Invoke-CheckedCommand $python @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port','3000','--no-access-log')
