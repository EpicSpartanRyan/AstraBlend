"""Entrada para una única etapa del estudio, desde su copia de trabajo."""
import argparse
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
        note = ("\n\n## Aprobación humana recibida en el estudio\n"
                "Los stills han sido aprobados. Continúa esta misma corrida. "
                "Congela la escena y renderiza en Cycles. Entrega render/final.mp4 en H.264.\n")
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
