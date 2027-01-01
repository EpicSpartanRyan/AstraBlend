"""Prepara la escena en Baku desde la iteración elegida y aprobada."""
import argparse
import json
import os
import shutil

from agent_flow import ROOT, agent_options, invoke_agent, new_run, progress, write_plan
from baku_scene import prepare_scene
from references import VID, extract_frames, prepared_files
from render_options import (DEFAULT_FPS, DEFAULT_RESOLUTION, FRAME_RATES, RESOLUTIONS,
                            check_final, render_options, target_frames)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--iteration", type=int, required=True)
    parser.add_argument("--engine", choices=("baku", "blender"),
                        default=os.getenv("ASTRA_FINAL_ENGINE", "baku").lower())
    parser.add_argument("--resolution", choices=RESOLUTIONS, default=DEFAULT_RESOLUTION)
    parser.add_argument("--fps", type=int, choices=FRAME_RATES, default=DEFAULT_FPS)
    args = agent_options(parser)
    if args.engine not in ("baku", "blender"):
        parser.error("ASTRA_FINAL_ENGINE debe ser baku o blender.")
    engine = args.engine.capitalize()
    settings = render_options(args.resolution, args.fps)
    settings["engine"] = args.engine
    it = ROOT / "iteration" / str(args.iteration)
    if args.iteration < 1 or not it.is_dir():
        parser.error(f"No existe {it}. Ejecuta Fast iterate primero.")
    progress(f"Revisando el GLB, el vídeo y las notas de la iteración {it.name}")
    publish = it / "publish"
    glbs = sorted(p for p in publish.glob("*.glb") if p.is_file())
    if not args.dry_run:
        required = [publish / "preview.mp4", publish / "notes.md"]
        if not all(p.is_file() for p in required) or not glbs:
            parser.error(f"Faltan GLB, preview.mp4 o notes.md en {publish}. Vuelve a Fast iterate.")
        settings["frames"] = target_frames(publish / "preview.mp4", args.fps)
    run = new_run(ROOT / "final_work", ("stills", "render"), f"{it.name}-")
    videos = prepared_files("quality", "quality_reference", VID)
    if args.engine == "baku":
        source = ("El GLB ya se importó en work/base.blend." if len(glbs) == 1 and not args.dry_run else
                  "Identifica el GLB principal según las notas y prepara work/base.blend con "
                  f"python scripts/baku_scene.py final_work/{run.name}/work <ruta-del-glb>.")
        workflow = f"""- {source} Usa ba (tools/baku/bin/ba.exe) con la sesión asignada a la fase.
  Abre la base una vez con session.open y rutas absolutas. Conserva los cambios en
  scripts Psychoscript .js dentro de work/. Consulta ba guide. Revisa el rig, los
  tiempos y las texturas tras la importación. Usa render.frame para stills.
- Guarda work/refinada.blend con session.save antes de pedir aprobación. Al continuar
  abre esa versión, sin reimportar. Tras aprobación guarda work/freeze.blend al 100 %
  y usa render.sequence en Cycles. Usa --device GPU si está disponible, o CPU si
  falla la GPU. Verifica que los PNG tengan 16 bits. Cierra la
  sesión con session.shutdown al terminar cada fase."""
    else:
        workflow = """- Usa tools/blender/ y work/build_scene.py con bpy headless. Reserva el
  MCP de Blender para inspección y ajustes en vivo."""
    brief = f"""# Final work {run.name}

## Animación final en {engine}

- Lee el GLB, el preview y las notas de iteration/{it.name}/publish/. Fija los cortes,
  los encuadres esenciales y los momentos de la acción en segundos. Conserva su duración.
  Usa el GLB aprobado como punto de partida. Está prohibido usar el vídeo previo como
  imagen de fondo, reescalarlo o limitarse a renderizar la importación sin refinarla.
{workflow}
- Si falta un modelo, vuelve a Fast iterate.
- Refina el movimiento plano por plano en {engine}. Corrige curvas de animación,
  interpolación, arcos y cambios de velocidad entre las poses clave. Revisa anticipación,
  peso, apoyos, deslizamientos y penetraciones. Ajusta el rig, la mirada y el movimiento
  secundario cuando corresponda. Respeta las pausas y la intención del storyboard.
- Suaviza las trayectorias de cámara y el enfoque sin mover los cortes. Mejora los
  efectos animados, la profundidad, la iluminación y las sombras de contacto. Mantén la
  estética pixel-art. Usa nodos y solo añade work/voxel_rim.osl con OptiX si aporta.
- Revisa el movimiento a velocidad real con pruebas pequeñas. Compara instantes
  equivalentes del preview y {engine}. Incluye en stills/ una tira de poses consecutivas
  del movimiento principal. Tras los stills pequeños, prepara un clip corto a baja
  resolución en stills/movimiento.mp4 (H.264) para juzgar el movimiento refinado
  antes del render grande. Anota en work/mejoras.md los cambios por plano y tiempo.
  Compara con quality_reference/ ({len(videos)} vídeos) y stills/quality_frames/. Documenta
  los tres indicios de CGI más visibles, corrige y repite antes de pedir aprobación.

## Salida y color

- Lee work/render_settings.json. Configura {args.fps} fps ANTES de importar el GLB.
  Trabaja en segundos y evalúa el movimiento en cada fotograma. No dupliques imágenes
  para aumentar los fps. Si hay un valor frames en el JSON, usa esa cantidad total
  de fotogramas. Comprueba que se conservan el ritmo y la duración del preview.
- Usa en las pruebas y en el máster una base plana, suave y ligeramente lavada. AgX
  con Very Low Contrast, luz neutra y relleno difuso, sombras abiertas y altas luces
  con detalle. Evita saturación intensa, negros empastados y blancos recortados.
  Sin grading creativo, LUTs, viñeta, grano ni audio. Reserva todo ello para PostFX.
- Tras aprobar las imágenes restaura la escala al 100 %, congela la escena refinada
  y renderiza en Cycles a {settings['width']} × {settings['height']} ({args.resolution}),
  {args.fps} fps constantes. Guarda la secuencia de alta precisión en render/ y entrega
  render/final.mp4 en H.264 para revisión. Verifica dimensiones, fps y duración.
"""
    write_plan(run, "final", args, brief, previous=it)
    (run / "work/render_settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    progress(f"Configurando {engine} a {args.resolution} y {args.fps} fps con color plano")
    for name in ("build_scene.js", "build_scene.py", "voxel_rim.osl"):
        shutil.copy2(ROOT / "templates" / name, run / "work" / name)
    if args.engine == "baku" and not args.dry_run and len(glbs) == 1:
        progress("Importando el GLB aprobado en Baku")
        prepare_scene(run / "work", glbs[0])
    if videos:
        progress("Extrayendo fotogramas de referencia para comparar la iluminación")
    extract_frames(videos, run / "stills/quality_frames")
    invoke_agent(run, args)
    if not args.dry_run and __name__ == "__main__" and (run / "render/final.mp4").is_file():
        from notifications import chime
        check_final(run / "render/final.mp4", publish / "preview.mp4", settings)
        chime()


if __name__ == "__main__":
    main()
