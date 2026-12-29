"""Fast iterate: crea iteration/<n>/ con brief, contact sheet, frames de
referencia y render de juicio (Jolteon si esta; si no, preview storyboard)."""
import json, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMG = {".jpg", ".jpeg", ".png", ".webp"}
VID = {".mp4", ".mov", ".mkv", ".webm"}

def next_num(base: Path) -> int:
    base.mkdir(parents=True, exist_ok=True)
    nums = [int(p.name) for p in base.iterdir() if p.is_dir() and p.name.isdigit()]
    return max(nums, default=0) + 1

def contact_sheet(images, out: Path, cols=4, thumb=320):
    try:
        from PIL import Image
    except ImportError:
        print("AVISO: falta Pillow, sin contact sheet"); return
    if not images: return
    rows = (len(images) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * thumb, rows * thumb), (24, 24, 24))
    for i, p in enumerate(images):
        try:
            im = Image.open(p).convert("RGB"); im.thumbnail((thumb, thumb))
            sheet.paste(im, ((i % cols) * thumb, (i // cols) * thumb))
        except Exception as e:
            print(f"AVISO: {p.name}: {e}")
    sheet.save(out); print(f"Contact sheet: {out}")

def extract_frames(videos, out_dir: Path, per_video=8):
    try:
        import cv2
    except ImportError:
        print("AVISO: falta opencv, sin frames de referencia"); return
    out_dir.mkdir(parents=True, exist_ok=True)
    for v in videos:
        cap = cv2.VideoCapture(str(v))
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
        for i in range(per_video):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * i / per_video))
            ok, frame = cap.read()
            if ok:
                cv2.imwrite(str(out_dir / f"{v.stem}_{i:02d}.jpg"), frame)
        cap.release()
    print(f"Frames de referencia en {out_dir}")

def storyboard_preview(images, out: Path, fps=2):
    try:
        import imageio.v2 as imageio
        from PIL import Image
        import numpy as np
    except ImportError:
        print("AVISO: faltan imageio/Pillow, sin preview"); return
    if not images: return
    frames = []
    for p in images:
        im = Image.open(p).convert("RGB"); im.thumbnail((960, 540))
        canvas = Image.new("RGB", (960, 540), (0, 0, 0))
        canvas.paste(im, ((960 - im.width) // 2, (540 - im.height) // 2))
        frames += [np.asarray(canvas)] * fps
    imageio.mimsave(out, frames, fps=fps)
    print(f"Preview storyboard (gate provisional): {out}")


def invoke_codex(brief_path: Path, model: str = '6.3 astra'):
    """Invoca Codex (Astra) con el brief, si el CLI esta instalado."""
    if os.environ.get("ASTRA_NO_CODEX"):
        print("ASTRA_NO_CODEX activo: no se invoca Codex"); return
    codex = shutil.which("codex")
    if not codex:
        print("AVISO: codex no esta en PATH; dale el brief manualmente"); return
    prompt = ("Lee AGENTS.md y ejecuta este brief completo, sin subagentes:\n\n"
              + brief_path.read_text(encoding="utf-8"))
    print("Invocando Codex...")
    print(f"Modelo elegido: {model}")
    if "opus" in model.lower():
        claude = shutil.which("claude")
        if claude:
            subprocess.run([claude, "-p", prompt], cwd=ROOT); return
        print("AVISO: claude no esta en PATH; usando codex")
    subprocess.run([codex, "exec", "--sandbox", "workspace-write", prompt], cwd=ROOT)

def main():
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('--model', default='6.3 astra'); args = ap.parse_args()
    n = next_num(ROOT / "iteration")
    it = ROOT / "iteration" / str(n)
    for sub in ("work", "stills", "publish"):
        (it / sub).mkdir(parents=True, exist_ok=True)
    storyboard = sorted(p for p in (ROOT / "storyboard").rglob("*") if p.suffix.lower() in IMG)
    comp_videos = sorted(p for p in (ROOT / "composition_reference").rglob("*") if p.suffix.lower() in VID)
    contact_sheet(storyboard, it / "stills" / "storyboard_contact_sheet.jpg")
    extract_frames(comp_videos, it / "stills" / "composition_frames")
    jolteon = shutil.which("jolteon") or next((ROOT / "tools").rglob("jolteon*.exe"), None)
    if jolteon:
        print(f"Jolteon disponible: {jolteon} (Astra renderiza el preview real)")
    else:
        storyboard_preview(storyboard, it / "publish" / "preview.mp4")
    script_txt = ROOT / "script" / "script.txt"
    brief = f"""# Iteracion {n} — brief para Astra

Lee AGENTS.md. Un solo agente.

- Guion: {'script/script.txt' if script_txt.exists() else 'script/ (sin extraer)'}
- Storyboard: storyboard/ + stills/storyboard_contact_sheet.jpg
- Estilo de composicion: emular los EFECTOS ANIMADOS (que efectos,
  como entran, duracion, movimiento), NO copiar planos ni la escena:
  composition_reference/ + stills/composition_frames/
- Assets: assets/ (GLB + minecraft_world/ si aplica)

Trabajo: animacion completa en el stack Rust (Sculta/BoneDry/Hullyeah),
render de juicio con Jolteon a publish/preview.mp4, GLB animado a
publish/, y publish/notes.md con que se aprobo y que no.
Gate: composicion y timing se juzgan en este preview, antes de Blender.
"""
    (it / "brief.md").write_text(brief, encoding="utf-8")
    print(f"Iteracion {n} lista en {it}")
    invoke_codex(it / "brief.md", args.model)

if __name__ == "__main__":
    sys.exit(main())
