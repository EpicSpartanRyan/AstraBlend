"""Prepare assets: copia guion/storyboard/assets/referencias y genera manifest.json."""
import argparse, hashlib, json, shutil, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def copy_into(src: Path, dst: Path, manifest: list, kind: str):
    dst.mkdir(parents=True, exist_ok=True)
    if src.is_file():
        target = dst / src.name
        shutil.copy2(src, target)
        manifest.append({"kind": kind, "path": str(target.relative_to(ROOT)),
                         "bytes": target.stat().st_size, "sha256": sha256(target)})
    elif src.is_dir():
        for p in sorted(src.rglob("*")):
            if p.is_file():
                target = dst / p.relative_to(src)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, target)
                manifest.append({"kind": kind, "path": str(target.relative_to(ROOT)),
                                 "bytes": target.stat().st_size, "sha256": sha256(target)})
    else:
        print(f"AVISO: no existe {src}, se salta {kind}")

def extract_world(assets_dir: Path):
    """Si hay zip/rar de mundo Minecraft, extrae zip; rar se deja para 7-Zip manual."""
    for z in assets_dir.rglob("*.zip"):
        out = assets_dir / "minecraft_world"
        try:
            with zipfile.ZipFile(z) as zf:
                zf.extractall(out)
            print(f"Mundo extraido: {z.name} -> {out}")
        except zipfile.BadZipFile:
            print(f"AVISO: {z.name} no es zip valido")
    for r in assets_dir.rglob("*.rar"):
        out = assets_dir / "minecraft_world"; out.mkdir(exist_ok=True)
        done = False
        try:
            import rarfile
            with rarfile.RarFile(r) as rf:
                rf.extractall(out); done = True
        except Exception as e:
            print(f"rarfile no pudo con {r.name}: {e}")
        if not done:
            seven = next((ROOT / "tools").rglob("7z*.exe"), None)
            if seven:
                import subprocess
                subprocess.run([str(seven), "x", str(r), f"-o{out}", "-y"])
                done = True
        print(f"Mundo rar {'extraido' if done else 'SIN extraer'}: {r.name}")

def extract_script_text(script_dir: Path):
    """Guion a texto plano para que el agente lo lea sin parsear binarios."""
    out = []
    for p in sorted(script_dir.iterdir()):
        if p.suffix.lower() == ".txt":
            out.append(p.read_text(encoding="utf-8", errors="ignore"))
        elif p.suffix.lower() == ".pdf":
            try:
                import fitz
                out.append("\n".join(page.get_text() for page in fitz.open(p)))
            except ImportError:
                print("AVISO: falta PyMuPDF, guion PDF sin extraer")
        elif p.suffix.lower() == ".docx":
            try:
                import docx
                out.append("\n".join(par.text for par in docx.Document(p).paragraphs))
            except ImportError:
                print("AVISO: falta python-docx, guion docx sin extraer")
    if out:
        (script_dir / "script.txt").write_text("\n\n".join(out), encoding="utf-8")
        print("Guion extraido a script/script.txt")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--storyboard", required=True)
    ap.add_argument("--assets", required=True)
    ap.add_argument("--composition", required=True)
    ap.add_argument("--quality", required=True)
    a = ap.parse_args()
    manifest = []
    copy_into(Path(a.script), ROOT / "script", manifest, "script")
    copy_into(Path(a.storyboard), ROOT / "storyboard", manifest, "storyboard")
    copy_into(Path(a.assets), ROOT / "assets", manifest, "assets")
    copy_into(Path(a.composition), ROOT / "composition_reference", manifest, "composition")
    copy_into(Path(a.quality), ROOT / "quality_reference", manifest, "quality")
    extract_world(ROOT / "assets")
    extract_script_text(ROOT / "script")
    (ROOT / "manifest.json").write_text(
        json.dumps({"files": manifest}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Listo: {len(manifest)} archivos en manifest.json")

if __name__ == "__main__":
    sys.exit(main())
