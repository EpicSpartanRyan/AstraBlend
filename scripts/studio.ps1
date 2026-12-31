$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
$env:PYTHONUTF8 = "1"
# Bootstrap only the GUI. Native tools and audio are installed from the window.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$PSScriptRoot\initial_setup.ps1" -PythonOnly
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
& "$PSScriptRoot\run_python.ps1" "scripts/studio_ui.py"
exit $LASTEXITCODE
