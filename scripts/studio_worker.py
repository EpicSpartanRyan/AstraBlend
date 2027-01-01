"""Entrada para una única etapa del estudio, desde su copia de trabajo."""
import argparse
import json
import msvcrt
import os
import sys

from agent_flow import ROOT, agent_options, invoke_agent


def main():
    stage, number, *options = sys.argv[1:]
    (ROOT / ".completado").unlink(missing_ok=True)
    sys.argv[1:] = options
    os.environ["ASTRA_STUDIO"] = number
    if stage == "approved":
        args = agent_options(argparse.ArgumentParser())
        run = ROOT / "final_work" / number
        settings = json.loads((run / "work/render_settings.json").read_text("utf-8"))
        args.engine = settings.get("engine", "blender")
        note = ("\n\n## Aprobación humana recibida en el estudio\n"
                "Los stills han sido aprobados. Continúa esta misma corrida. "
                "Conserva el refinamiento de animación aprobado y revisa work/mejoras.md. "
                f"Congela la escena al 100 % a {settings['width']} × {settings['height']}, "
                f"{settings['fps']} fps y color plano AgX Very Low Contrast. "
                "Renderiza en Cycles sin grading ni LUT. Para que el estudio mida el progreso, "
                "guarda la secuencia definitiva en render/frames/ como frame_0001.png, etc., "
                "con la numeración real de la escena. Guarda las pruebas fuera de render/. "
                "Entrega render/final.mp4 en H.264.\n")
        for name in ("brief.md", "work/plan.md"):
            with (run / name).open("a", encoding="utf-8") as f:
                f.write(note)
        invoke_agent(run, args)
        return
    import fast_iterate
    import final_work
    import postfx
    {"iteration": fast_iterate, "final_work": final_work, "postfx": postfx}[stage].main()


if __name__ == "__main__":
    with (ROOT / ".active").open("a+b") as guard:
        msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
        main()
        (ROOT / ".completado").write_text(sys.argv[0], encoding="utf-8")
