# AstraBlend

Flujo de animación en dos pisos para Windows x64 y VS Code. Las tareas 1 y 2 son
scripts deterministas. Las tareas 3 a 5 planifican con Nebula y lanzan un único
agente. El intercambio entre el piso rápido y Baku se hace en GLB.
Consulta [AGENTS.md](AGENTS.md) para las reglas de producción y aprobación.

## Estudio de NiceGUI

En VS Code abre **Terminal → Run Task → AstraBlend · Estudio**. También puedes
ejecutar `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\studio.ps1`.
El arranque prepara Python y comprueba Nebula. La ventana funciona en el equipo local.

1. **Instalar todo** ejecuta el instalador del proyecto con el extra de audio.
   Revisa los avisos del registro. Los requisitos de sistema indicados abajo,
   el inicio de sesión del CLI y el acceso de Hugging Face a Stable Audio Open
   se gestionan por separado.
2. **Preparar recursos** abre el selector integrado. Si ya importaste los recursos
   puedes usar directamente el material de `manifest.json`.
3. **Fast iterate**, **Final work** o **PostFX** abren un chat de indicaciones.
   **Enter** añade una nota y **Mayús + Enter** inserta un salto de línea.
   Solo **Empezar** inicia el trabajo, con las notas y el borrador actual o sin
   indicaciones. El chat muestra acciones breves según las reporta el agente y
   los pasos que ejecuta el estudio. Al terminar, despliega **Actividad del agente**
   para ver el historial de la sesión.
4. Para Final work, selecciona y aprueba una iteración. Para PostFX aprueba un
   Final work. Si está cifrado, introduce su clave. En **Final work** selecciona
   720p, 1080p, 2K (2560 × 1440) o 4K (3840 × 2160) a 24, 30 o 60 fps. Los valores
   iniciales son 1080p y 24 fps. La tarea independiente ofrece los mismos controles.
   Astra usa Baku para conservar el montaje y refinar las poses, las curvas, la cámara y los efectos.
   Revisa los stills, la prueba de movimiento y las notas de mejora cuando estén
   disponibles. Para pedir cambios escribe en **Corrección para el agente** y pulsa
   **Enviar corrección**. El estudio conserva la versión anterior en `revisiones/`
   y presenta nuevas imágenes para revisar. Puedes repetir este paso.
   **Aprobar y renderizar** continúa ese intento con la selección guardada.
   La barra de render muestra los fotogramas guardados, el porcentaje y el tiempo
   transcurrido. Cuando hay suficientes fotogramas, también estima el tiempo restante
   de la secuencia. Si se desconoce el total, la barra se mantiene animada. Al llegar
   al 100 % aún queda finalizar y verificar el MP4.
   **Cancelar render**, junto al tiempo restante, detiene los procesos de ese
   render y devuelve el intento a revisión. La salida parcial queda en
   `cancelados/`. Al volver a aprobar se inicia un render nuevo.
   Cycles usa AgX Very Low Contrast y PNG de 16 bits como base plana. El grading,
   las LUT opcionales y el sonido de la pieza corresponden a PostFX.
5. Al terminar, revisa el MP4 con los controles del reproductor y escribe dos veces
   la contraseña. **Cifrar y guardar** crea `entrega.zip` en la carpeta numerada de la
   etapa y verifica su contenido antes de retirar los temporales. Guarda la clave
   en un gestor de contraseñas. Si la pierdes, podrías perder el trabajo para siempre.
   La barra muestra el avance por bytes. La primera mitad corresponde a la
   compresión y al cifrado, y la segunda a la comparación con los originales.
6. En **Entregas → Extraer ZIP** escribe la contraseña que elegiste al guardar.
   **Verificar sin extraer** comprueba todo el contenido sin guardar una copia.
   **Extraer archivos** escribe una carpeta nueva sin cifrar en Descargas o en
   la ubicación que elijas. Si el nombre ya existe, se añade un número. El ZIP
   original se conserva. También puedes usar 7-Zip para abrir estos ZIP AES-256.

Al terminar correctamente cada una de las cinco tareas, AstraBlend reproduce el
aviso de Windows. Su volumen depende de los sonidos del sistema. Para silenciar
los avisos inicia el estudio con `$env:ASTRA_SILENT = "1"`. Los ensayos en seco
y las pausas de aprobación no producen el aviso de entrega.

El estudio usa una copia de trabajo por intento en `%LOCALAPPDATA%\AstraBlend\sesiones`.
Copia los recursos preparados y únicamente la publicación o el render aprobado.
Los modelos nuevos de Fast iterate se conservan dentro de su ZIP. El ZIP protege
el contenido con AES-256. Los nombres de los archivos son visibles. El aislamiento
reduce la reutilización accidental, pero no restringe los permisos de lectura
del usuario de Windows. Las cinco tareas independientes y sus resultados anteriores
se conservan sin cambios en su flujo de trabajo.

Si el estudio se interrumpe, al volver a abrirlo mueve las sesiones interrumpidas
e inactivas a `backups/<etapa>/<número>/`. Al pulsar **Empezar** para un intento
nuevo, también respalda el trabajo pendiente de revisión o cifrado. Los procesos
en ejecución y las entregas ZIP se conservan en su lugar. El número original
queda reservado mediante `respaldo.json`.

En **Entregas → Respaldos sin cifrar** puedes abrir la carpeta o restaurar un
intento. Los respaldos se excluyen de Git y no se usan como base aprobada.
Permanecen sin cifrar y pueden sincronizarse si la carpeta del proyecto está
en OneDrive. Para proteger una entrega usa **Cifrar y guardar**.

## Instalación

Abre la raíz del repositorio en VS Code. Necesitas Git para Windows, PowerShell
5.1 y acceso a Internet para la instalación inicial. Para compilar los motores
instala [Rust con Cargo](https://rustup.rs/) y las herramientas de compilación
de Visual Studio para C++ con Windows SDK. Para Blockbench MCP y las skills de
color necesitas Node.js 18 o posterior con npm.

Ejecuta **Terminal → Run Task → Initial setup**. También puedes hacerlo desde
PowerShell en la raíz del proyecto.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\initial_setup.ps1
```

El setup instala uv si falta, prepara Python 3.12 en `.venv/`, sincroniza
`uv.lock` y ejecuta un plan de prueba. Si falla el entorno o el planner,
la tarea termina con error. Después intenta preparar las herramientas en
`tools/` y muestra al final los avisos que requieren atención.

- Compila Sculta, Hullyeah, BoneDry y Jolteon en `tools/rust-stack/`.
  El lanzador de tareas añade los directorios `target/release` al PATH del proceso.
- Instala [Baku 0.7.5](https://github.com/anomalyco/baku/releases/tag/v0.7.5)
  desde el ZIP de Windows x64, verifica SHA-256 y deja la CLI en
  `tools/baku/bin/ba.exe`. Para instalar únicamente Baku ejecuta
  `.\scripts\initial_setup.ps1 -BakuOnly`. No requiere compilar ni clonar Baku.
- Para añadir Blender portable, BlendPresence y MCprep al setup general, usa
  `-WithBlender`. Las instalaciones anteriores se conservan.
- Instala [Mineways](https://www.realtimerendering.com/erich/minecraft/public/mineways/)
  14.03 para Windows x64 en `tools/mineways/Mineways.exe`. Comprueba el SHA-256
  del ejecutable antes de instalarlo y conserva las instalaciones existentes.
- Prepara 7-Zip para RAR, descarga Blockbench portable y los dos archivos de
  [Blockbench MCP](https://github.com/RenasDemirbas/BlockBenchMCP).
  Carga `tools/blockbench/blockbench_mcp.js` desde **File → Plugins** y registra
  el servidor en tu cliente. Para Codex usa el comando que imprime el setup.
- Intenta instalar las tres skills de referencia de
  [color grading](skills/color-grading/SKILL.md) con `npx.cmd`.

Para instalar o verificar solo Mineways, ejecuta este comando desde la raíz
del proyecto. Si el ejecutable ya coincide, la comprobación funciona sin conexión.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\initial_setup.ps1 -MinewaysOnly
```

## Planner de Nebula

[Goal Planner de Nebula](https://github.com/wrong-nebula/planner) se instala como
dependencia Python `wrong-planner` desde la revisión fijada en `pyproject.toml`.
Para preparar o verificar únicamente el entorno y el planner usa lo siguiente.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\initial_setup.ps1 -PythonOnly
.\.venv\Scripts\python.exe scripts/agent_flow.py
```

Las tareas 3, 4 y 5 llaman a `achieve` con `plan_only=True` antes de preparar
material de trabajo o abrir el CLI. [El adaptador](scripts/agent_flow.py)
registra los pasos del proyecto y sus dependencias en la sesión local de Nebula.
Nebula calcula el orden hasta la meta solicitada. Astra interpreta el guion y
las imágenes y ejecuta los pasos activos. No hace falta iniciar un servidor MCP
del planner ni configurar una clave para planificar.

Cada intento crea una carpeta nueva con `brief.md` y `work/plan.md`. El plan
identifica las entradas, las entregas, las aprobaciones y el plan anterior
cuando existe. Los pasos de pisos previos quedan como antecedentes de solo
lectura. Si falla la planificación, el agente no arranca.

| Tarea | Alcance del plan | Archivo |
| --- | --- | --- |
| 3 · Fast iterate | Historia → storyboard → modelos → iteración | `iteration/<i>/work/plan.md` |
| 4 · Final work | Iteración aprobada → stills → final | `final_work/<i>-<f>/work/plan.md` |
| 5 · PostFX | Final aprobado → color y audio → exportación | `postfx/<i>-<f>-<p>/work/plan.md` |

Para ejecutar con agente, instala y autentica el CLI del perfil que vas a usar.
El selector conserva `6.3 astra` para Codex y `opus 5.5` para Claude Code.
Son etiquetas de perfil. Por defecto cada CLI usa su modelo configurado.
Las tareas se ejecutan con `-NoProfile`. Para `6.3 astra`, AstraBlend busca
primero un ejecutable `codex2`. Si solo tienes la función de PowerShell,
busca `codex` en el PATH y después en `%LOCALAPPDATA%\Programs\OpenAI\Codex\bin`.
En ese caso usa `%USERPROFILE%\.codex2` como `CODEX_HOME` solo para el proceso
de Codex. Puedes fijar el modelo con `ASTRA_CODEX2_MODEL` o, si no está definida,
`ASTRA_CODEX_MODEL`. Para Claude usa `ASTRA_CLAUDE_MODEL`. Si falta el CLI
seleccionado o devuelve un error, la tarea falla y conserva el plan.

## Preparar recursos en la ventana de NiceGUI

En VS Code abre **Terminal → Run Task → Prepare assets**. La ventana usa el
selector de Windows y procesa los archivos en tu equipo. Si ya tenías el proyecto
instalado y falta NiceGUI, basta con `uv sync --locked --inexact`.

![Ventana de Prepare assets](docs/prepare-assets.png)

- Elige el **guion** (TXT UTF-8, PDF o DOCX), la carpeta de **storyboard**
  con imágenes JPG, PNG o WebP y la carpeta de **modelos y mundo**.
  Puedes omitir ambas referencias sin preparar carpetas vacías.
- Si ya organizaste los materiales, **Cargar carpeta base** detecta
  `storyboard/`, `assets/`, `composition_reference/` y `quality_reference/`.
  Busca un guion en `script/` o en la carpeta base. Si hay varios candidatos,
  elígelo manualmente. Cargar otra carpeta base reemplaza la selección.
- Revisa las viñetas, la cantidad de archivos y el tamaño. Pasa el puntero por
  un nombre para ver su ruta completa. **Importar recursos** inicia la copia.
  Si un archivo ya existe en la misma ruta de destino, se reemplaza.

Puedes abrir la misma ventana desde PowerShell con
`.\.venv\Scripts\python.exe scripts/prepare_assets_ui.py`. Para automatizar la
importación sin interfaz usa `scripts/prepare_assets.py` con `--script`,
`--storyboard` y `--assets`. Los argumentos `--composition` y `--quality` son opcionales.

## Baku y compatibilidad con Blender

[Baku](https://github.com/anomalyco/baku) incluye Blender 5.3 sin interfaz.
Usa la API bpy desde Psychoscript (JavaScript). Para la interfaz gráfica,
scripts Python como `build_scene.py` o complementos Python, conserva Blender
portable en `tools/blender/`. Puedes elegirlo para una corrida desde PowerShell.

```powershell
.\scripts\run_python.ps1 scripts/final_work.py --iteration 1 --engine blender
```

Sustituye `1` por una iteración aprobada. Para cambiar el valor predeterminado
del estudio, define `$env:ASTRA_FINAL_ENGINE = "blender"` antes de iniciarlo.
Usa `"baku"` para volver. El motor queda guardado en `work/render_settings.json`
para la segunda fase. Los intentos anteriores sin ese campo usan Blender.

Cada fase de Baku recibe una sesión independiente, con los sockets en
`%TEMP%\AstraBlend\ba` para evitar rutas largas en Windows. Los scripts y las
escenas se guardan en `work/`. La CLI está en el PATH del agente durante
Final work. Para comprobar la instalación usa `.\tools\baku\bin\ba.exe --version`.

## Producción

Ejecuta las tareas desde **Terminal → Run Task** en este orden.

1. **Initial setup** prepara el entorno como se explica arriba.
2. **Prepare assets** abre la ventana de selección. Copia a `script/`, `storyboard/`,
   `assets/`, `composition_reference/` y `quality_reference/`, extrae
   `script/script.txt` y descomprime mundos ZIP/RAR en `assets/minecraft_world/`.
   `manifest.json` registra las entradas de esta importación con tamaño y SHA-256.
3. **Fast iterate** crea la hoja de storyboard y muestras de composición.
   Si falta Jolteon genera un montaje provisional en `work/storyboard_preview.mp4`.
   Astra crea los modelos faltantes solo en esta tarea y entrega GLB animado,
   `preview.mp4` y `notes.md` en `publish/`. Revisa composición y timing
   en el preview real antes de elegir la iteración para la tarea 4.
4. **Final work** pide el número aprobado, por ejemplo `1`, y comprueba las
   tres entregas. Baku importa el GLB a los fps elegidos y aplica `work/build_scene.js`
   para preparar `work/base.blend`. Si hay varios GLB, Astra identifica el principal
   a partir de las notas. Astra compara stills pequeños con las referencias y
   guarda `work/refinada.blend`. Tras la aprobación congela `work/freeze.blend`
   y usa `render.sequence` en Cycles para los PNG de 16 bits en `render/`.
5. **PostFX** pide el identificador del final aprobado, por ejemplo `1-1`.
   Comprueba que haya render. Astra compara color antes/después en `frames/`,
   genera audio en `audio/` y mezcla por script para entregar el MP4 en `export/`.
   Para Stable Audio Open 1.0 acepta el acceso al [modelo](https://huggingface.co/stabilityai/stable-audio-open-1.0)
   y ejecuta una vez `uv sync --locked --extra audio` y `.\.venv\Scripts\hf.exe auth login`.
   El primer uso descarga los pesos.

## Verificación en seco

La prueba de Windows crea un proyecto temporal, comprueba `.vscode/tasks.json`,
ejecuta el setup con `-PythonOnly` y recorre las tareas 2 a 5 con datos de
prueba. El paso 2 usa el importador de terminal y los selectores se prueban
con respuestas simuladas. Comprueba también que repetir una corrida preserve
la anterior. Desde la raíz, con el entorno preparado, ejecuta lo siguiente.

```powershell
Get-Content -Raw .vscode/tasks.json | ConvertFrom-Json | Out-Null
.\.venv\Scripts\python.exe -m compileall -q scripts templates tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Para ensayar sobre tus datos, ejecuta **Prepare assets** y usa estos comandos.
Sustituye los identificadores de ejemplo por los recién creados.

```powershell
.\.venv\Scripts\python.exe scripts/fast_iterate.py --dry-run
.\.venv\Scripts\python.exe scripts/final_work.py --iteration 1 --dry-run
.\.venv\Scripts\python.exe scripts/postfx.py --final 1-1 --dry-run
```

`--dry-run` o `ASTRA_NO_CODEX=1` conserva la planificación, las muestras y las
plantillas. Omite los CLI y las comprobaciones de entregas de producción.
El ensayo no concede aprobaciones.
