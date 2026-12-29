# Corre un script Python con uv si esta; si no, con python del sistema.
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (Get-Command uv -ErrorAction SilentlyContinue) {
    uv run python @Rest
} else {
    python @Rest
}
exit $LASTEXITCODE
