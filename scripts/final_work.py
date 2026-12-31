"""Prepara Blender desde la iteración elegida y aprobada por el usuario."""
import argparse
import shutil

from agent_flow import ROOT, agent_options, invoke_agent, new_run, progress, write_plan
from references import VID, extract_frames, prepared_files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--iteration", type=int, required=True)
    args = agent_options(parser)
    it = ROOT / "iteration" / str(args.iteration)
    if args.iteration < 1 or not it.is_dir():
        parser.error(f"No existe {it}. Ejecuta Fast iterate primero.")
    progress(f"Revisando el GLB, el vídeo y las notas de la iteración {it.name}")
    publish = it / "publish"
    if not args.dry_run:
        required = [publish / "preview.mp4", publish / "notes.md"]
        if not all(p.is_file() for p in required) or not any(p.is_file() for p in publish.glob("*.glb")):
            parser.error(f"Faltan GLB, preview.mp4 o notes.md en {publish}. Vuelve a Fast iterate.")
    run = new_run(ROOT / "final_work", ("stills", "render"), f"{it.name}-")
    videos = prepared_files("quality", "quality_reference", VID)
    brief = f"""# Final work {run.name}

- Toma iteration/{it.name}/publish/ (GLB, preview y notas) como base.
  Conserva el timing aprobado. Si falta un modelo, vuelve a Fast iterate.
- Construye en work/build_scene.py con bpy headless y Blender de tools/blender/.
  Usa MCP solo para inspección y ajustes en vivo. Nodos primero y
  work/voxel_rim.osl con OptiX solo si aporta.
- Compara stills/ con quality_reference/ ({len(videos)} vídeos) y stills/quality_frames/.
  Documenta los tres indicios de CGI más visibles, corrige y repite.
- Espera aprobación de stills. Congela la escena antes del render Cycles
  a render/. Reserva color y sonido para PostFX.
"""
    write_plan(run, "final", args, brief, previous=it)
    progress("Preparando las plantillas de escena y shaders de Blender")
    for name in ("build_scene.py", "voxel_rim.osl"):
        shutil.copy2(ROOT / "templates" / name, run / "work" / name)
    if videos:
        progress("Extrayendo fotogramas de referencia para comparar la iluminación")
    extract_frames(videos, run / "stills/quality_frames")
    invoke_agent(run, args)


if __name__ == "__main__":
    main()
