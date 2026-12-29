# Initial setup: todo local en tools/, sin Docker ni devcontainers.
# Idempotente: lo ya instalado se salta. Fallos parciales se reportan, no abortan todo.
$ErrorActionPreference = "Continue"
$Root = Split-Path $PSScriptRoot -Parent
$Tools = Join-Path $Root "tools"
New-Item -ItemType Directory -Force $Tools | Out-Null
$script:Warnings = @()
function Warn($msg) { $script:Warnings += $msg; Write-Host "AVISO: $msg" -ForegroundColor Yellow }
function Ok($msg) { Write-Host "OK: $msg" -ForegroundColor Green }

# --- uv ---
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Instalando uv..."
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}
if (Get-Command uv -ErrorAction SilentlyContinue) {
    Set-Location $Root
    if (-not (Test-Path "pyproject.toml")) { uv init --name astrablend --no-readme }
    uv sync
    if ($LASTEXITCODE -eq 0) { Ok "uv + librerias Python" } else { Warn "uv sync fallo, revisa pyproject.toml" }
} else { Warn "uv no disponible; instala manual desde astral.sh/uv" }

# --- Blender portable ---
$BlenderDir = Join-Path $Tools "blender"
$BlenderExe = Get-ChildItem $BlenderDir -Recurse -Filter "blender.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $BlenderExe) {
    $ver = "5.1.0"; $series = "Blender5.1"
    $url = "https://download.blender.org/release/$series/blender-$ver-windows-x64.zip"
    $zip = Join-Path $Tools "blender.zip"
    Write-Host "Descargando Blender portable $ver..."
    try {
        Invoke-WebRequest $url -OutFile $zip
        Expand-Archive $zip -DestinationPath $BlenderDir -Force
        Remove-Item $zip
    } catch { Warn "Blender $ver no descargo ($url). Baja el zip portable manual a tools/blender/" }
    $BlenderExe = Get-ChildItem $BlenderDir -Recurse -Filter "blender.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
}
if ($BlenderExe) {
    Ok "Blender portable: $($BlenderExe.FullName)"
    # config portable junto al exe
    $cfg = Join-Path $BlenderExe.DirectoryName "config"
    New-Item -ItemType Directory -Force $cfg | Out-Null
} else { Warn "Sin Blender portable todavia" }

# --- Add-ons desde GitHub releases (best effort) ---
function Install-AddonFromGitHub($repo, $name) {
    try {
        $rel = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest" -Headers @{ "User-Agent" = "AstraBlend" }
        $asset = $rel.assets | Where-Object { $_.name -match "\.zip$" } | Select-Object -First 1
        if (-not $asset) { Warn "$name sin zip en latest release de $repo"; return }
        $zip = Join-Path $Tools "$name.zip"
        Invoke-WebRequest $asset.browser_download_url -OutFile $zip
        if ($BlenderExe) {
            & $BlenderExe.FullName -b --factory-startup --python-expr "import bpy; bpy.ops.preferences.addon_install(filepath=r'$zip', overwrite=True); bpy.ops.wm.save_userpref()"
            Ok "Addon $name instalado"
        } else { Warn "Addon $name descargado a tools/, instala manual en Blender" }
    } catch { Warn "Addon $name fallo: $($_.Exception.Message)" }
}
Install-AddonFromGitHub "abrasic/blendpresence" "blendpresence"
Install-AddonFromGitHub "Moo-Ack-Productions/MCprep" "mcprep"
Write-Host "MCP oficial: arrastra el enlace de blender.org/lab/mcp-server a Blender dos veces (repo + addon). Requiere Blender 5.1+."

# --- Mineways (export mundo Minecraft -> OBJ para MCprep) ---
if (-not (Get-ChildItem $Tools -Recurse -Filter "mineways*.exe" -ErrorAction SilentlyContinue)) {
    Warn "Mineways no instalado: bajalo de realtimerendering.com/erich/minecraft/public/mineways/ a tools/mineways/"
} else { Ok "Mineways presente" }

# --- Stack Rust (wrong-nebula): clone + build si hay cargo ---
$RustDir = Join-Path $Tools "rust-stack"
New-Item -ItemType Directory -Force $RustDir | Out-Null
foreach ($repo in @("sculta", "hullyeah", "bonedry", "jolteon", "planner")) {
    $dest = Join-Path $RustDir $repo
    if (-not (Test-Path $dest)) {
        git clone --depth 1 "https://github.com/wrong-nebula/$repo.git" $dest
        if ($LASTEXITCODE -ne 0) { Warn "clone $repo fallo" }
    }
    if ((Test-Path (Join-Path $dest "Cargo.toml")) -and (Get-Command cargo -ErrorAction SilentlyContinue)) {
        Push-Location $dest; cargo build --release; Pop-Location
        if ($LASTEXITCODE -eq 0) { Ok "$repo compilado" } else { Warn "$repo no compilo, revisa su README" }
    }
}
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
    Warn "Sin cargo: instala Rust desde rustup.rs y re-corre Initial setup, o usa los WASM/npm de cada repo"
}

Write-Host ""
if ($script:Warnings.Count -eq 0) { Ok "Initial setup completo sin avisos" }
else { Write-Host "Initial setup con $($script:Warnings.Count) aviso(s):"; $script:Warnings | ForEach-Object { Write-Host " - $_" } }

# --- Blockbench portable + MCP ---
$BbDir = Join-Path $Tools "blockbench"
New-Item -ItemType Directory -Force $BbDir | Out-Null
if (-not (Get-ChildItem $BbDir -Filter "*.exe" -ErrorAction SilentlyContinue)) {
    try {
        $rel = Invoke-RestMethod "https://api.github.com/repos/JannisX11/blockbench/releases/latest" -Headers @{ "User-Agent" = "AstraBlend" }
        $asset = $rel.assets | Where-Object { $_.name -match "portable.*\.exe$" } | Select-Object -First 1
        if ($asset) {
            Invoke-WebRequest $asset.browser_download_url -OutFile (Join-Path $BbDir $asset.name)
            Ok "Blockbench portable: $($asset.name)"
        } else { Warn "Blockbench sin asset portable en latest release; baja manual a tools/blockbench/" }
    } catch { Warn "Blockbench fallo: $($_.Exception.Message)" }
} else { Ok "Blockbench portable presente" }
try {
    $rel = Invoke-RestMethod "https://api.github.com/repos/RenasDemirbas/BlockBenchMCP/releases/latest" -Headers @{ "User-Agent" = "AstraBlend" }
    foreach ($asset in $rel.assets) {
        if ($asset.name -match "\.(js|zip)$") {
            Invoke-WebRequest $asset.browser_download_url -OutFile (Join-Path $BbDir $asset.name)
        }
    }
    Ok "Blockbench MCP descargado a tools/blockbench/ (carga blockbench_mcp.js en File > Plugins)"
    Write-Host "Registra en Codex: codex mcp add blockbench -- node tools/blockbench/mcp-server.js"
} catch { Warn "Blockbench MCP fallo: $($_.Exception.Message)" }

# --- 7-Zip portable (para .rar de mundos) ---
$SevenDir = Join-Path $Tools "7zip"
if (-not (Get-ChildItem $SevenDir -Recurse -Filter "7z*.exe" -ErrorAction SilentlyContinue)) {
    try {
        New-Item -ItemType Directory -Force $SevenDir | Out-Null
        Invoke-WebRequest "https://www.7-zip.org/a/7zr.exe" -OutFile (Join-Path $SevenDir "7zr.exe")
        Ok "7zr portable para .rar"
    } catch { Warn "7zr fallo: $($_.Exception.Message)" }
}

# --- Skills de referencia (color) ---
if (Get-Command npx -ErrorAction SilentlyContinue) {
    npx -y skills add meodai/skill.color-expert -y
    npx -y skills add scenario-labs/skills --skill scenario-video-color-grade -y
    npx -y skills add jakubkrehel/skills --skill better-colors -y
    Ok "Skills de color instaladas"
} else { Warn "Sin npx: instala Node para las skills de color" }
