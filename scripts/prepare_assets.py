"""Copia entradas de la corrida y registra los archivos recibidos."""
import argparse
import hashlib
import json
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESTINATIONS = {
    "script": "script",
    "storyboard": "storyboard",
    "assets": "assets",
    "composition": "composition_reference",
    "quality": "quality_reference",
}
REQUIRED = ("script", "storyboard", "assets")
SCRIPTS = {".txt", ".pdf", ".docx"}


@dataclass(frozen=True)
class Source:
    path: Path
    files: tuple[Path, ...]
    size: int


def scan_source(kind, path):
    """Congela la lista de archivos que se mostrará e importará."""
    src = Path(path).expanduser().resolve()
    dst = (ROOT / DESTINATIONS[kind]).resolve()
    if not src.exists():
        raise ValueError(f"No se encontró {src}")
    if kind == "script" and (not src.is_file() or src.suffix.lower() not in SCRIPTS):
        raise ValueError("Elige un guion en formato TXT, PDF o DOCX.")
    if src != dst and dst.is_relative_to(src):
        raise ValueError(f"El origen {src} contiene el destino {dst}")
    entries = [src] if src.is_file() else src.rglob("*")
    files = tuple(sorted(p for p in entries if p.name != ".gitkeep" and p.is_file()))
    return Source(src, files, sum(p.stat().st_size for p in files))


def detect_sources(base):
    """Detecta las carpetas del proyecto sin adivinar entre varios guiones."""
    base = Path(base)
    paths = {kind: base / folder for kind, folder in DESTINATIONS.items()
             if kind != "script" and (base / folder).is_dir()}
    script_dir = base / DESTINATIONS["script"]
    for directory in (script_dir, base):
        if not directory.is_dir():
            continue
        scripts = [p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in SCRIPTS
                   and not p.name.startswith("~$")]
        if scripts:
            if len(scripts) == 1:
                paths["script"] = scripts[0]
            break
    return paths


def copy_into(source, dst):
    dst.mkdir(parents=True, exist_ok=True)
    for path in source.files:
        target = dst / (path.name if path == source.path else path.relative_to(source.path))
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or not path.samefile(target):
            shutil.copy2(path, target)
        yield target


def extract_world(archive, root=None):
    root = root or ROOT
    out = root / "assets" / "minecraft_world"
    if archive.suffix.lower() == ".rar":
        import rarfile
        seven = root / "tools" / "7zip" / "7z.exe"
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


def prepare(sources, progress=None):
    """Importa la selección revisada en el mismo orden desde la ventana o la terminal."""
    for kind in REQUIRED:
        if kind not in sources:
            raise ValueError(f"Falta la entrada {kind}")
    manifest = []
    for kind, folder in DESTINATIONS.items():
        if kind not in sources:
            continue
        for target in copy_into(sources[kind], ROOT / folder):
            if kind == "script":
                extract_script_text(target)
            if kind == "assets" and target.suffix.lower() in {".zip", ".rar"}:
                extract_world(target)
            with target.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            manifest.append({"kind": kind, "path": target.relative_to(ROOT).as_posix(),
                             "bytes": target.stat().st_size, "sha256": digest})
            if progress:
                progress(len(manifest), target.name)
    (ROOT / "manifest.json").write_text(
        json.dumps({"files": manifest}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Listo: {len(manifest)} archivos en manifest.json")
    return len(manifest)


def main():
    parser = argparse.ArgumentParser()
    for kind in DESTINATIONS:
        parser.add_argument("--" + kind, required=kind in REQUIRED)
    args = parser.parse_args()
    sources = {}
    for kind, value in vars(args).items():
        if value is None:
            continue
        raw = value.strip().strip('"')
        if not raw:
            parser.error(f"Ruta vacía para --{kind}")
        try:
            sources[kind] = scan_source(kind, raw)
        except (OSError, ValueError) as exc:
            parser.error(f"--{kind} · {exc}")
    prepare(sources)
    from notifications import chime
    chime()


if __name__ == "__main__":
    main()
