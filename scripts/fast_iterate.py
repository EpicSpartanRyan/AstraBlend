"""Planifica la iteración, prepara referencias y entrega el brief a Astra."""
import argparse
import shutil

from agent_flow import ROOT, agent_options, invoke_agent, new_run, progress, write_plan
from references import IMG, VID, extract_frames, prepared_files


def contact_sheet(images, out, cols=4, thumb=320):
    from PIL import Image
    rows = (len(images) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * thumb, rows * thumb), (24, 24, 24))
    for i, path in enumerate(images):
        with Image.open(path) as source:
            im = source.convert("RGB")
            im.thumbnail((thumb, thumb))
            sheet.paste(im, ((i % cols) * thumb, (i // cols) * thumb))
    sheet.save(out)


def storyboard_preview(images, out):
    import imageio.v2 as imageio
    import numpy as np
    from PIL import Image
    with imageio.get_writer(str(out), fps=2, macro_block_size=2) as writer:
        for path in images:
            with Image.open(path) as source:
                im = source.convert("RGB")
                im.thumbnail((960, 540))
                canvas = Image.new("RGB", (960, 540))
                canvas.paste(im, ((960 - im.width) // 2, (540 - im.height) // 2))
                for _ in range(2):
                    writer.append_data(np.asarray(canvas))
    print(f"Preview provisional del storyboard: {out}")


def main():
    args = agent_options(argparse.ArgumentParser())
    progress("Revisando el guion y las viñetas del storyboard")
    storyboard = prepared_files("storyboard", "storyboard", IMG)
    videos = prepared_files("composition", "composition_reference", VID)
    if not args.dry_run and (not storyboard or not (ROOT / "script/script.txt").is_file()):
        raise SystemExit("Falta el guion o el storyboard. Ejecuta Prepare assets.")
    run = new_run(ROOT / "iteration", ("stills", "publish"))
    brief = f"""# Fast iterate {run.name}

- Historia en script/script.txt y storyboard/ ({len(storyboard)} viñetas).
  Consulta manifest.json y stills/storyboard_contact_sheet.jpg.
- Analiza los efectos animados de composition_reference/ ({len(videos)} vídeos)
  y stills/composition_frames/. Emula entradas, duración y movimiento sin copiar planos.
- Usa assets/ y, si aplica, assets/minecraft_world/. Solo aquí puedes crear
  modelos faltantes con Blockbench portable vía MCP y exportarlos a assets/ como GLB.
- Anima con Sculta y BoneDry, limpia con Hullyeah y renderiza con Jolteon.
  Entrega en publish/ el GLB animado, preview.mp4 y notes.md con las decisiones.
  El montaje provisional de work/ no aprueba composición ni timing.
"""
    write_plan(run, "iteracion", args, brief)
    if storyboard:
        progress(f"Preparando la hoja de contacto con {len(storyboard)} viñetas")
        contact_sheet(storyboard, run / "stills/storyboard_contact_sheet.jpg")
        if not shutil.which("jolteon"):
            progress("Montando el vídeo provisional del storyboard")
            storyboard_preview(storyboard, run / "work/storyboard_preview.mp4")
    if videos:
        progress("Extrayendo fotogramas de las referencias de composición")
    extract_frames(videos, run / "stills/composition_frames")
    invoke_agent(run, args)
    if not args.dry_run and __name__ == "__main__" and (run / "publish/preview.mp4").is_file():
        from notifications import chime
        chime()


if __name__ == "__main__":
    main()
