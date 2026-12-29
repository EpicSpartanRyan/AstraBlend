# Sin param(): PowerShell debe reenviar intactas las opciones -- de Python.
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $Root
$env:PYTHONUTF8 = "1"
$env:STACK_REPOS = Join-Path $Root "tools\rust-stack"
foreach ($repo in @("sculta", "hullyeah", "bonedry", "jolteon")) {
    $bin = Join-Path $env:STACK_REPOS "$repo\target\release"
    if (Test-Path -LiteralPath $bin) { $env:Path = "$bin;$env:Path" }
}

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (Test-Path -LiteralPath $Python) {
    & $Python @args
} elseif (Get-Command uv.exe -ErrorAction SilentlyContinue) {
    uv.exe run --locked python @args
} else {
    throw "Falta el entorno Python. Ejecuta Initial setup."
}
exit $LASTEXITCODE
