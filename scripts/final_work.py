"""Final work: crea final_work/<iter>-<n>/ desde la iteracion aprobada,
con plantilla bpy, OSL de arranque y brief para Astra."""
import argparse, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VID = {".mp4", ".mov", ".mkv", ".webm"}

def next_final(base: Path, iteration: int) -> int:
    base.mkdir(parents=True, exist_ok=True)
    nums = []
    for p in base.iterdir():
        if p.is_dir() and p.name.startswith(f"{iteration}-"):
            try: nums.append(int(p.name.split("-")[1]))
            except ValueError: pass
    return max(nums, default=0) + 1

def extract_frames(videos, out_dir: Path, per_video=8):
    try:
        import cv2
    except ImportError:
        print("AVISO: falta opencv, sin frames de calidad"); return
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--iteration", type=int, required=True)
    ap.add_argument("--model", default="6.3 astra")
    a = ap.parse_args()
    it = ROOT / "iteration" / str(a.iteration)
    if not it.exists():
        print(f"ERROR: no existe {it}. Corre Fast iterate primero."); return 1
    m = next_final(ROOT / "final_work", a.iteration)
    fw = ROOT / "final_work" / f"{a.iteration}-{m}"
    for sub in ("work", "stills", "render", "post"):
        (fw / sub).mkdir(parents=True, exist_ok=True)
    for tpl in ("build_scene.py", "voxel_rim.osl"):
        src = ROOT / "templates" / tpl
        if src.exists():
            shutil.copy2(src, fw / "work" / tpl)
    quality = sorted(p for p in (ROOT / "quality_reference").rglob("*") if p.suffix.lower() in VID)
    extract_frames(quality, fw / "stills" / "quality_frames")
    brief = f"""# Final work {a.iteration}-{m} — brief para Astra

Lee AGENTS.md. Un solo agente, sin multiagentes.

- Base aprobada: iteration/{a.iteration}/publish/ (GLB + preview + notes)
- Calidad objetivo: quality_reference/ + stills/quality_frames/
- Construye en work/build_scene.py (bpy headless con el Blender portable
  de tools/). MCP de Blender solo para inspeccion en vivo.
- Shaders: nodos primero, OSL (work/voxel_rim.osl) donde aporte, OptiX.
- Loop de critico: stills en stills/ vs quality_frames, 3 cosas que
  delatan el CGI, corrige, repite. Freeze antes del render final.
- Render final Cycles a render/. Sonido en post/ (Stable Audio Open
  local o samples acreditados), mezcla por script.
"""
    (fw / "brief.md").write_text(brief, encoding="utf-8")
    print(f"Final work listo en {fw}")
    invoke_codex(fw / "brief.md", args.model)
    return 0

if __name__ == "__main__":
    sys.exit(main())
