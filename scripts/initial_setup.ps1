param([switch]$PythonOnly, [switch]$MinewaysOnly, [switch]$WithAudio,
      [switch]$BakuOnly, [switch]$WithBlender)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
if (($PythonOnly -and $MinewaysOnly) -or ($BakuOnly -and ($PythonOnly -or $MinewaysOnly))) {
    throw "Usa -PythonOnly, -MinewaysOnly o -BakuOnly por separado."
}
$Root = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $Root
$Tools = Join-Path $Root "tools"
New-Item -ItemType Directory -Force $Tools | Out-Null
$script:Warnings = @()
function Warn($msg) { $script:Warnings += $msg; Write-Host "AVISO: $msg" -ForegroundColor Yellow }
function Ok($msg) { Write-Host "OK: $msg" -ForegroundColor Green }

# Evita conflictos de Get-FileHash cuando PowerShell 5.1 hereda modulos de PowerShell 7.
function Get-ToolHash([string]$path) {
    $hasher = [Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead($path)
    try {
        return [BitConverter]::ToString($hasher.ComputeHash($stream)).Replace("-", "")
    } finally {
        $stream.Dispose()
        $hasher.Dispose()
    }
}

function Install-Baku {
    $dir = Join-Path $Tools "baku"
    $exe = Join-Path $dir "bin\ba.exe"
    $exeHash = "DE5FE9BCA20EEBF8F520F6C5902E9C458A55C89DB3B8748040D67B7D6A5291DE"
    if (Test-Path -LiteralPath $dir) {
        if (!(Test-Path -LiteralPath $exe) -or (Get-ToolHash $exe) -ne $exeHash) {
            throw "Instalacion de Baku distinta o incompleta. Se conserva sin cambios: $dir"
        }
        Ok "Baku 0.7.5 ya instalado: $exe"
        return
    }
    $package = "baku-0.7.5-windows-x64.zip"
    $temp = Join-Path $Tools ([IO.Path]::GetRandomFileName())
    $zip = "$temp.zip"
    try {
        Write-Host "Descargando Baku 0.7.5 para Windows x64..."
        Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/anomalyco/baku/releases/download/v0.7.5/$package" -OutFile $zip
        if ((Get-ToolHash $zip) -ne "5BA52A8A5041D400F8104EE8016B9DFBB62CA7B00F9590CDB21AC80A3394B6B0") {
            throw "SHA-256 incorrecto para $package"
        }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory($zip, $temp)
        if ((Get-ToolHash (Join-Path $temp "bin\ba.exe")) -ne $exeHash) { throw "ba.exe incorrecto" }
        [IO.Directory]::Move($temp, $dir)
        Ok "Baku 0.7.5 instalado: $exe"
    } finally {
        Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue
        if ((Test-Path -LiteralPath $temp) -and ((Split-Path (Resolve-Path -LiteralPath $temp).Path -Parent) -eq $Tools)) {
            Remove-Item -LiteralPath $temp -Recurse -Force
        }
    }
}

function Install-Mineways {
    $dir = Join-Path $Tools "mineways"
    $exe = Join-Path $dir "Mineways.exe"
    # SHA-256 del ejecutable x64 de Mineways 14.03, igual en ambos ZIP oficiales.
    $sha256 = "B8ACA1F03EA35F6C4F43FB1F45DCA6F7F377C207879A14993E4A228E3B6DFE57"
    New-Item -ItemType Directory -Force $dir | Out-Null
    if (Test-Path -LiteralPath $exe) {
        if ((Get-ToolHash $exe) -ne $sha256) {
            throw "El archivo existente no coincide con Mineways 14.03. Se conserva sin cambios: $exe"
        }
        Ok "Mineways 14.03 ya instalado: $exe"
        return
    }

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $baseUrl = "https://erich.realtimerendering.com/minecraft/public/mineways"
    # El ZIP minimo cambia con cada release. El segundo enlace conserva la version fijada.
    foreach ($package in @("mineways_min.zip", "minewaysV1403.zip")) {
        $temp = Join-Path $dir ([IO.Path]::GetRandomFileName())
        $zip = "$temp.zip"
        try {
            Write-Host "Descargando Mineways ($package)..."
            Invoke-WebRequest -UseBasicParsing -Uri "$baseUrl/$package" -OutFile $zip -TimeoutSec 300
            $archive = [IO.Compression.ZipFile]::OpenRead($zip)
            try {
                $entries = @($archive.Entries | Where-Object { $_.Name -eq "Mineways.exe" })
                if ($entries.Count -ne 1) { throw "Se esperaba un unico Mineways.exe en $package" }
                [IO.Compression.ZipFileExtensions]::ExtractToFile($entries[0], $temp)
            } finally { $archive.Dispose() }
            if ((Get-ToolHash $temp) -ne $sha256) {
                if ($package -eq "mineways_min.zip") {
                    Write-Host "El ZIP minimo cambio. Probando el paquete de la version 14.03..."
                    continue
                }
                throw "SHA-256 incorrecto para Mineways.exe en $package"
            }
            [IO.File]::Move($temp, $exe)
            Ok "Mineways 14.03 instalado: $exe"
            return
        } finally {
            Remove-Item -LiteralPath $zip, $temp -Force -ErrorAction SilentlyContinue
        }
    }
}

if ($BakuOnly) {
    Install-Baku
    exit 0
}
if ($MinewaysOnly) {
    Install-Mineways
    exit 0
}

# --- uv ---
if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) {
    throw "Instala Git para Windows y vuelve a ejecutar Initial setup."
}
if (-not (Get-Command uv.exe -ErrorAction SilentlyContinue)) {
    Write-Host "Instalando uv..."
    $installer = Join-Path $Tools "install-uv.ps1"
    Invoke-WebRequest -UseBasicParsing "https://astral.sh/uv/install.ps1" -OutFile $installer
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File $installer
    if ($LASTEXITCODE -ne 0) { throw "No se pudo instalar uv" }
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}
if ($WithAudio) { uv.exe sync --locked --inexact --extra audio }
else { uv.exe sync --locked --inexact }
if ($LASTEXITCODE -ne 0) { throw "Fallo uv sync. Revisa Git, la red y uv.lock." }
& ".\.venv\Scripts\python.exe" "scripts\agent_flow.py"
if ($LASTEXITCODE -ne 0) { throw "Fallo el plan de prueba de Nebula." }
Ok "Entorno Python y Goal Planner de Nebula"
if ($PythonOnly) { exit 0 }

Install-Baku

# --- Blender portable opcional para Python y complementos ---
if ($WithBlender) {
    $BlenderDir = Join-Path $Tools "blender"
    $BlenderExe = Get-ChildItem $BlenderDir -Recurse -Filter "blender.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $BlenderExe) {
        $ver = "5.1.0"; $series = "Blender5.1"
        $url = "https://download.blender.org/release/$series/blender-$ver-windows-x64.zip"
        $zip = Join-Path $Tools "blender.zip"
        Write-Host "Descargando Blender portable $ver..."
        try {
            Invoke-WebRequest -UseBasicParsing $url -OutFile $zip
            Expand-Archive -LiteralPath $zip -DestinationPath $BlenderDir -Force
            Remove-Item -LiteralPath $zip
        } catch { Warn "Blender $ver no descargo ($url). Baja el zip portable manual a tools/blender/" }
        $BlenderExe = Get-ChildItem $BlenderDir -Recurse -Filter "blender.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    }
    if ($BlenderExe) {
        Ok "Blender portable: $($BlenderExe.FullName)"
        # config portable junto al exe
        $cfg = Join-Path $BlenderExe.DirectoryName "portable"
        New-Item -ItemType Directory -Force $cfg | Out-Null
    } else { Warn "Sin Blender portable todavia" }

    # --- Add-ons desde GitHub releases (best effort) ---
    function Install-AddonFromGitHub($repo, $name) {
        try {
            $rel = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest" -Headers @{ "User-Agent" = "AstraBlend" }
            $asset = $rel.assets | Where-Object { $_.name -match "\.zip$" } | Select-Object -First 1
            if (-not $asset) { Warn "$name sin zip en latest release de $repo"; return }
            $zip = Join-Path $Tools "$name.zip"
            Invoke-WebRequest -UseBasicParsing $asset.browser_download_url -OutFile $zip
            if ($BlenderExe) {
                & $BlenderExe.FullName -b --python-exit-code 1 --python-expr "import bpy, sys; result = bpy.ops.preferences.addon_install(filepath=sys.argv[-1], overwrite=True); assert 'FINISHED' in result, result" -- $zip
                if ($LASTEXITCODE -ne 0) { throw "Blender devolvio $LASTEXITCODE" }
                Ok "Addon $name instalado"
            } else { Warn "Addon $name descargado a tools/, instala manual en Blender" }
        } catch { Warn "Addon $name fallo: $($_.Exception.Message)" }
    }
    Install-AddonFromGitHub "abrasic/blendpresence" "blendpresence"
    Install-AddonFromGitHub "Moo-Ack-Productions/MCprep" "mcprep"
    Write-Host "MCP oficial: arrastra el enlace de blender.org/lab/mcp-server a Blender dos veces (repo + addon). Requiere Blender 5.1+."
}

# --- Mineways ---
try { Install-Mineways }
catch { Warn "Mineways fallo: $($_.Exception.Message) Reintenta con -MinewaysOnly." }

# --- Stack Rust (wrong-nebula): clone + build si hay cargo ---
$RustDir = Join-Path $Tools "rust-stack"
New-Item -ItemType Directory -Force $RustDir | Out-Null
foreach ($repo in @("sculta", "hullyeah", "bonedry", "jolteon")) {
    $dest = Join-Path $RustDir $repo
    if (-not (Test-Path -LiteralPath $dest)) {
        git clone --depth 1 "https://github.com/wrong-nebula/$repo.git" $dest
        if ($LASTEXITCODE -ne 0) { Warn "clone $repo fallo"; continue }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $dest "Cargo.toml"))) {
        Warn "No hay Cargo.toml en $dest"
    } elseif (Get-Command cargo -ErrorAction SilentlyContinue) {
        cargo build --release --manifest-path (Join-Path $dest "Cargo.toml")
        if ($LASTEXITCODE -eq 0) { Ok "$repo compilado" } else { Warn "$repo no compilo, revisa su README" }
    }
}
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
    Warn "Sin cargo: instala Rust desde rustup.rs y re-corre Initial setup, o usa los WASM/npm de cada repo"
}

# --- Blockbench portable + MCP ---
$BbDir = Join-Path $Tools "blockbench"
New-Item -ItemType Directory -Force $BbDir | Out-Null
if (-not (Get-ChildItem $BbDir -Filter "*.exe" -ErrorAction SilentlyContinue)) {
    try {
        $rel = Invoke-RestMethod "https://api.github.com/repos/JannisX11/blockbench/releases/latest" -Headers @{ "User-Agent" = "AstraBlend" }
        $asset = $rel.assets | Where-Object { $_.name -match "portable.*\.exe$" } | Select-Object -First 1
        if ($asset) {
            Invoke-WebRequest -UseBasicParsing $asset.browser_download_url -OutFile (Join-Path $BbDir $asset.name)
            Ok "Blockbench portable: $($asset.name)"
        } else { Warn "Blockbench sin asset portable en latest release; baja manual a tools/blockbench/" }
    } catch { Warn "Blockbench fallo: $($_.Exception.Message)" }
} else { Ok "Blockbench portable presente" }
try {
    $rel = Invoke-RestMethod "https://api.github.com/repos/RenasDemirbas/BlockBenchMCP/releases/latest" -Headers @{ "User-Agent" = "AstraBlend" }
    foreach ($file in @("blockbench_mcp.js", "mcp-server.js")) {
        $asset = $rel.assets | Where-Object { $_.name -eq $file }
        if (-not $asset) { throw "Falta $file en la release" }
        Invoke-WebRequest -UseBasicParsing $asset.browser_download_url -OutFile (Join-Path $BbDir $file)
    }
    Ok "Blockbench MCP descargado a tools/blockbench/ (carga blockbench_mcp.js en File > Plugins)"
    Write-Host "Registra en Codex: codex2 mcp add blockbench -- node `"$BbDir\mcp-server.js`""
} catch { Warn "Blockbench MCP fallo: $($_.Exception.Message)" }

# --- 7-Zip portable (para .rar de mundos) ---
$SevenDir = Join-Path $Tools "7zip"
if (-not (Test-Path -LiteralPath (Join-Path $SevenDir "7z.exe")) -or
    -not (Test-Path -LiteralPath (Join-Path $SevenDir "7z.dll"))) {
    try {
        New-Item -ItemType Directory -Force $SevenDir | Out-Null
        $installed = Join-Path $env:ProgramFiles "7-Zip"
        if (Test-Path -LiteralPath (Join-Path $installed "7z.exe")) {
            foreach ($file in @("7z.exe", "7z.dll", "License.txt")) {
                Copy-Item -LiteralPath (Join-Path $installed $file) -Destination $SevenDir -Force
            }
        } else {
            $rel = Invoke-RestMethod "https://api.github.com/repos/ip7z/7zip/releases/latest" -Headers @{ "User-Agent" = "AstraBlend" }
            $asset = $rel.assets | Where-Object { $_.name -match '^7z\d+-x64\.exe$' }
            $bootstrap = Join-Path $SevenDir "7zr.exe"
            $package = Join-Path $SevenDir $asset.name
            Invoke-WebRequest -UseBasicParsing "https://www.7-zip.org/a/7zr.exe" -OutFile $bootstrap
            Invoke-WebRequest -UseBasicParsing $asset.browser_download_url -OutFile $package
            & $bootstrap x $package "-o$SevenDir" "7z.exe" "7z.dll" "License.txt" -y
            if ($LASTEXITCODE -ne 0) { throw "No se pudo extraer 7-Zip" }
        }
        $formats = & (Join-Path $SevenDir "7z.exe") i
        if ($LASTEXITCODE -ne 0 -or -not ($formats -match "Rar")) { throw "Falta soporte RAR" }
        Ok "7-Zip portable para .rar"
    } catch { Warn "7-Zip fallo: $($_.Exception.Message)" }
}

# --- Skills de referencia (color) ---
if (Get-Command npx.cmd -ErrorAction SilentlyContinue) {
    npx.cmd -y skills add meodai/skill.color-expert -y
    if ($LASTEXITCODE -ne 0) { Warn "Fallo color-expert" }
    npx.cmd -y skills add scenario-labs/skills --skill scenario-video-color-grade -y
    if ($LASTEXITCODE -ne 0) { Warn "Fallo scenario-video-color-grade" }
    npx.cmd -y skills add jakubkrehel/skills --skill better-colors -y
    if ($LASTEXITCODE -ne 0) { Warn "Fallo better-colors" }
} else { Warn "Sin npx: instala Node para las skills de color" }

if ($script:Warnings.Count -eq 0) { Ok "Initial setup completo sin avisos" }
else { Write-Host "Initial setup con $($script:Warnings.Count) aviso(s):"; $script:Warnings | ForEach-Object { Write-Host " - $_" } }
& ".\.venv\Scripts\python.exe" "scripts\notifications.py"
exit 0
