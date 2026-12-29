"""PostFX: crea postfx/<final>-<n>/ con brief de color grading + audio IA local,
e invoca Codex."""
import argparse, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def invoke_codex(brief_path: Path, model: str = '6.3 astra'):
    if os.environ.get("ASTRA_NO_CODEX"):
        print("ASTRA_NO_CODEX activo"); return
    codex = shutil.which("codex")
    if not codex:
        print("AVISO: codex no esta en PATH; dale el brief manualmente"); return
    prompt = ("Lee AGENTS.md y skills/color-grading/SKILL.md, y ejecuta este "
              "brief completo, sin subagentes:\n\n" + brief_path.read_text(encoding="utf-8"))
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
    ap.add_argument("--final", required=True, help="carpeta final_work, ej. 1-1")
    ap.add_argument("--model", default="6.3 astra")
    a = ap.parse_args()
    fw = ROOT / "final_work" / a.final
    if not fw.exists():
        print(f"ERROR: no existe {fw}"); return 1
    base = ROOT / "postfx"; base.mkdir(exist_ok=True)
    nums = [int(p.name.rsplit("-", 1)[1]) for p in base.iterdir()
            if p.is_dir() and p.name.startswith(a.final + "-") and p.name.rsplit("-", 1)[1].isdigit()]
    out = base / f"{a.final}-{max(nums, default=0) + 1}"
    for sub in ("frames", "audio", "export"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    brief = f"""# PostFX {out.name} — brief para Astra

Lee AGENTS.md y skills/color-grading/SKILL.md. Un solo agente.

- Entrada: final_work/{a.final}/render/ (render Cycles aprobado)
- Color grading completo con scripts/color_grade.py: balance, exposicion,
  contraste, saturacion, split toning, LUT .cube si aplica, grano/vineta.
  Contact sheet antes/despues en frames/ para juzgar antes de exportar.
- Audio con IA local: scripts/generate_audio.py (Stable Audio Open 1.0,
  uv sync --extra audio si falta). Genera en audio/, mezcla por script
  sobre el video gradeado.
- Export final a export/ (mp4 con audio). Nada de modelos nuevos aqui.
"""
    (out / "brief.md").write_text(brief, encoding="utf-8")
    print(f"PostFX listo en {out}")
    invoke_codex(out / "brief.md", args.model)
    return 0

if __name__ == "__main__":
    sys.exit(main())
