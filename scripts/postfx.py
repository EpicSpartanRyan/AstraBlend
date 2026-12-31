"""Planifica color y sonido sobre un render aprobado."""
import argparse
import re

from agent_flow import ROOT, agent_options, invoke_agent, new_run, progress, write_plan


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--final", required=True, help="Identificador de final_work, p. ej. 1-1")
    args = agent_options(parser)
    if not re.fullmatch(r"[1-9][0-9]*-[1-9][0-9]*", args.final):
        parser.error("--final debe tener la forma 1-1")
    progress(f"Revisando el render aprobado de Final work {args.final}")
    fw = ROOT / "final_work" / args.final
    if not fw.is_dir():
        parser.error(f"No existe {fw}")
    if not args.dry_run and not any(p.is_file() for p in (fw / "render").rglob("*")):
        parser.error(f"Falta el render en {fw / 'render'}")
    run = new_run(ROOT / "postfx", ("frames", "audio", "export"), f"{fw.name}-")
    brief = f"""# PostFX {run.name}

- Lee skills/color-grading/SKILL.md. Usa final_work/{fw.name}/render/
  como fuente de solo lectura. Conserva duración, resolución y fps. No crees modelos.
  En entregas nuevas, la base es plana AgX Very Low Contrast. Si existe la secuencia
  de alta precisión úsala para evitar otra compresión. Evita aplicar AgX dos veces.
- Aplica scripts/color_grade.py para balance, exposición, contraste,
  saturación y grano. Usa una LUT .cube solo si aporta y es compatible con la fuente.
  Completa otros ajustes por script en work/.
  Compara antes y después en una hoja de contacto en frames/ antes de exportar.
- Genera sonido en audio/ con scripts/generate_audio.py (Stable Audio Open 1.0,
  uv sync --extra audio si falta). Mezcla por script con el vídeo corregido.
- Entrega en export/ el MP4 con audio y comprueba duración y sincronía.
"""
    write_plan(run, "postfx", args, brief, previous=fw)
    invoke_agent(run, args)
    if not args.dry_run and __name__ == "__main__" and any((run / "export").glob("*.mp4")):
        from notifications import chime
        chime()


if __name__ == "__main__":
    main()
