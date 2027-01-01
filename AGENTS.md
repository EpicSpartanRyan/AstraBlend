# AGENTS.md — contrato para Astra

Eres UN solo agente. No crees subagentes ni equipos.

## Reglas duras
- Host Windows. Sin Docker, sin devcontainers. PowerShell, sin `&&`.
- Puente entre pisos: `.glb`. FBX solo si el destino lo exige. OBJ solo props estáticos.
- Texturas pixel-art: interpolación **Closest**, Alpha Clip, roughness 1.0.
- Escala Blockbench: 16 unidades = 1 m en Blender.
- Nunca borres `iteration/` ni `final_work/` anteriores. Cada intento es carpeta nueva.
- Renders de juicio pequeños primero (stills). Render grande solo tras aprobar stills.
- Freeze de escena antes del render final. Post (sonido, captions) por script, después.

## Planificación
- Initial setup y Prepare assets son scripts deterministas.
- Fast iterate, Final work y PostFX usan el planner de Nebula antes de ejecutar.
  Lee el `work/plan.md` y el `brief.md` de la corrida. Sigue los pasos activos
  de historia → storyboard → iteración → final → PostFX hasta la meta actual.
  Mantén los antecedentes en solo lectura y respeta las aprobaciones humanas.
- Cada intento de PostFX también usa una carpeta nueva en `postfx/<iter>-<final>-<n>/`.

## Piso rápido (fast iterate)
- Lee `script/`, `storyboard/`, `assets/` y el
  `brief.md` de la iteración.
- Modela/riggea/anima con Sculta + BoneDry, limpia con Hullyeah,
  renderiza preview con Jolteon. Salida en `iteration/<n>/publish/`:
  GLB animado + `preview.mp4` + `notes.md` (qué se aprobó y qué no).
- `composition_reference/` es ESTILO de composición, no la composición
  exacta: encuadres, ritmo de cámara y sobre todo los EFECTOS ANIMADOS de esa
  composición: qué efectos hay, cómo entran, cuánto duran y cómo se mueven.
  Emular ese lenguaje de efectos, sin copiar planos ni replicar la escena.
- El preview ES el gate de composición y timing.
- Si falta un modelo: se crea UNICAMENTE en esta task (fast iterate),
  en Blockbench portable (`tools/blockbench/`) vía su MCP, exportado
  como **.glb** a `assets/` antes de animar. En final work no se crean
  modelos nuevos: si falta algo, se vuelve a fast iterate.

## Piso final (final work)
- Base: la iteración aprobada. No re-animes desde cero si la iteración ya aprobó timing.
- Aquí NO se crean modelos faltantes: eso es solo de fast iterate.
- Usa Baku (`tools/baku/bin/ba.exe`) con Psychoscript y la API bpy en
  `final_work/<iter>-<n>/work/`. Respeta el motor en `work/render_settings.json`.
  En modo `blender` usa bpy en Python con Blender portable. Reserva el MCP de
  Blender para inspección y ajustes en vivo.
- En Baku abre la base importada una vez, guarda la versión refinada antes de
  la pausa y reanúdala tras la aprobación. Cierra la sesión al terminar cada fase.
  Usa `render.sequence` para el máster PNG de 16 bits.
- Shaders: nodos primero; OSL donde aporte (OptiX, sin `trace()`,
  sin ruidos Cell/Simplex/Gabor, rutas de textura constantes).
- Loop de crítico: stills vs frames de `quality_reference/`, anota las
  3 cosas que más delatan el CGI, corrige, repite.
- Render final Cycles. El sonido y el color grading van en la task PostFX.

## PostFX (5ta task)
- Color grading completo con `skills/color-grading/SKILL.md` y
  `scripts/color_grade.py`. Antes/despues en contact sheet, luego export.
- Audio con IA local: Stable Audio Open 1.0 via `scripts/generate_audio.py`
  (`uv sync --extra audio`). Mezcla por script. Sin modelos nuevos aqui.
