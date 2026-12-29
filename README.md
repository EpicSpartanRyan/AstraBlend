# AstraBlend

Flujo de animación en dos pisos para Windows + VS Code + un solo agente (Astra).
Sin Docker, sin devcontainers, sin multiagentes.

1. **Initial setup** — descarga e instala todo en `tools/`: stack Rust
   (Sculta, Hullyeah, BoneDry, Jolteon, planner), Blender portable con
   MCP oficial + BlendPresence (Discord) + MCprep/Mineways, uv y librerías.
2. **Prepare assets** — pide rutas y copia a `script/`, `storyboard/`,
   `assets/`, `composition_reference/` (estilo, no copia), `quality_reference/`. Genera
   `manifest.json`.
3. **Fast iterate** — crea `iteration/<n>/`, arma el brief para Astra y
   deja el render de juicio (Jolteon si está; si no, preview del storyboard).
   Gate: si no se aprueba aquí, no pasa a final.
4. **Final work** — crea `final_work/<iter>-<n>/` desde la iteración aprobada.
   Un agente, scripts `bpy` headless + MCP en vivo, shaders nodos + OSL
   (OptiX), render final Cycles, sonido local opcional.

## Uso

Abre esta carpeta en VS Code → Terminal → Run Task → en orden:
`Initial setup`, `Prepare assets`, `Fast iterate`, `Final work`, `PostFX`.

5. **PostFX** — color grading completo (skill en `skills/color-grading/`,
   `scripts/color_grade.py`) y audio con IA local Stable Audio Open
   (`scripts/generate_audio.py`, extra `audio` de uv).

Lee `AGENTS.md` antes de darle trabajo a Astra: es su contrato.
