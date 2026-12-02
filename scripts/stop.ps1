$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
& ./.venv/Scripts/python.exe -m app.operations stop
exit $LASTEXITCODE
