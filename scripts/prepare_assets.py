"""Copia entradas de la corrida y registra los archivos recibidos."""
import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESTINATIONS = {
    "script": "script",
    "storyboard": "storyboard",
    "assets": "assets",
    "composition": "composition_reference",
    "quality": "quality_reference",
}


def copy_into(src, dst):
    dst.mkdir(parents=True, exist_ok=True)
    files = [src] if src.is_file() else sorted(src.rglob("*"))
    for path in files:
        if not path.is_file() or path.name == ".gitkeep":
            continue
        target = dst / (path.name if src.is_file() else path.relative_to(src))
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or not path.samefile(target):
            shutil.copy2(path, target)
        yield target


def extract_world(archive):
    out = ROOT / "assets" / "minecraft_world"
    if archive.suffix.lower() == ".rar":
        import rarfile
        seven = ROOT / "tools" / "7zip" / "7z.exe"
        if seven.is_file():
            rarfile.SEVENZIP_TOOL = str(seven)
        opener = rarfile.RarFile
    else:
        opener = zipfile.ZipFile
    with opener(archive) as world:
        for member in world.infolist():
            if not (out / member.filename).resolve().is_relative_to(out.resolve()):
                raise ValueError(f"Ruta no permitida en {archive}: {member.filename}")
            if member.is_dir():
                continue
            target = out / member.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            with world.open(member) as source, target.open("wb") as dest:
                shutil.copyfileobj(source, dest)
    print(f"Mundo extraído: {archive.name} -> {out}")


def extract_script_text(path):
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        import pymupdf
        with pymupdf.open(path) as pdf:
            text = "\n".join(page.get_text() for page in pdf)
    elif suffix == ".docx":
        import docx
        text = "\n".join(par.text for par in docx.Document(path).paragraphs)
    else:
        if path.name.lower() == "script.txt":
            return
        text = path.read_text(encoding="utf-8-sig")
    (ROOT / "script" / "script.txt").write_text(text, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    for kind in DESTINATIONS:
        parser.add_argument("--" + kind, required=True)
    args = parser.parse_args()
    sources = {}
    for kind, folder in DESTINATIONS.items():
        raw = getattr(args, kind).strip().strip('"')
        src = Path(raw).expanduser().resolve()
        dst = (ROOT / folder).resolve()
        if not raw or not src.exists():
            parser.error(f"Ruta inválida para --{kind}: {raw!r}")
        if kind == "script" and (not src.is_file() or src.suffix.lower() not in {".txt", ".pdf", ".docx"}):
            parser.error("--script requiere un archivo .txt, .pdf o .docx")
        if src != dst and dst.is_relative_to(src):
            parser.error(f"El origen {src} contiene el destino {dst}")
        sources[kind] = src

    manifest = []
    for kind, src in sources.items():
        for target in copy_into(src, ROOT / DESTINATIONS[kind]):
            if kind == "script":
                extract_script_text(target)
            if kind == "assets" and target.suffix.lower() in {".zip", ".rar"}:
                extract_world(target)
            with target.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            manifest.append({"kind": kind, "path": target.relative_to(ROOT).as_posix(),
                             "bytes": target.stat().st_size, "sha256": digest})
    (ROOT / "manifest.json").write_text(
        json.dumps({"files": manifest}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Listo: {len(manifest)} archivos en manifest.json")


if __name__ == "__main__":
    main()
