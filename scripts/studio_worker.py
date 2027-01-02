"""Entrada para una única etapa del estudio, desde su copia de trabajo."""
import argparse
import json
import msvcrt
import os
from pathlib import Path
import sys

from agent_flow import agent_options, invoke_agent, resolve_plan

# Las continuaciones usan el lanzador actualizado sobre la copia privada del intento.
ROOT = Path.cwd()


def main():
    stage, number, *options = sys.argv[1:]
    (ROOT / ".completado").unlink(missing_ok=True)
    sys.argv[1:] = options
    os.environ["ASTRA_STUDIO"] = number
    if stage in {"approved", "correct"}:
        args = agent_options(argparse.ArgumentParser())
        run = ROOT / "final_work" / number
        settings = json.loads((run / "work/render_settings.json").read_text("utf-8"))
        args.engine = settings.get("engine", "blender")
        if stage == "correct":
            plan = resolve_plan("stills", run / "work", args.engine.capitalize())
            if not plan or plan[-1]["goal"] != "stills":
                raise RuntimeError("Nebula no pudo preparar la revisión de imágenes.")
            request = (run / "work/correccion.md").read_text("utf-8")
            for name in ("brief.md", "work/plan.md"):
                with (run / name).open("a", encoding="utf-8") as f:
                    f.write("\n\n" + request + "\n")
            invoke_agent(run, args, phase_note=(
                " Ejecuta solo la corrección de work/correccion.md en el paso stills. "
                "Parte de la escena refinada actual, sin reimportar la base. En Baku abre "
                "work/refinada.blend. Conserva los demás cambios y el montaje. "
                "Guarda la escena refinada, actualiza work/mejoras.md y genera nuevos stills "
                "y la prueba de movimiento en stills/. Detente para una nueva aprobación. "
                "No hay autorización para el render final."))
            return
        note = ("\n\n## Aprobación humana recibida en el estudio\n"
                "Los stills han sido aprobados. Continúa esta misma corrida. "
                "Conserva el refinamiento de animación aprobado y revisa work/mejoras.md. "
                f"Congela la escena al 100 % a {settings['width']} × {settings['height']}, "
                f"{settings['fps']} fps y color plano AgX Very Low Contrast. "
                "Renderiza en Cycles sin grading ni LUT. Para que el estudio mida el progreso, "
                "guarda la secuencia definitiva en render/frames/ como frame_0001.png, etc., "
                "con la numeración real de la escena. Guarda las pruebas fuera de render/. "
                "Entrega render/final.mp4 en H.264.\n")
        # La aprobación solo vale para esta ejecución, incluso si se cancela.
        invoke_agent(run, args, phase_note=note)
        return
    import fast_iterate
    import final_work
    import postfx
    {"iteration": fast_iterate, "final_work": final_work, "postfx": postfx}[stage].main()


if __name__ == "__main__":
    if os.environ.pop("ASTRA_RENDER_GATE", None) and sys.stdin.buffer.read(1) != b"1":
        raise SystemExit(1)
    with (ROOT / ".active").open("a+b") as guard:
        msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
        main()
        (ROOT / ".completado").write_text(sys.argv[0], encoding="utf-8")
