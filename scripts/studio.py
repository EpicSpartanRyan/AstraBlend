"""Corridas privadas del estudio. El agente nunca recibe la contraseña."""
import json
import msvcrt
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import stat
import tempfile
from uuid import uuid4

import pyzipper

from agent_flow import ROOT
from prepare_assets import DESTINATIONS, extract_world

STAGES = {"iteration": "Fast iterate", "final_work": "Final work", "postfx": "PostFX"}
PARENT = {"iteration": None, "final_work": "iteration", "postfx": "final_work"}
OUTPUT = {"iteration": "publish/preview.mp4", "final_work": "render/final.mp4",
          "postfx": "export/final.mp4"}
CACHE = Path(os.getenv("LOCALAPPDATA") or tempfile.gettempdir()) / "AstraBlend" / "sesiones"
ZIP = "entrega.zip"
PENDING = "pendiente.json"


def valid_id(stage, number):
    return bool(re.fullmatch("-".join([r"[1-9][0-9]*"] * (list(STAGES).index(stage) + 1)), number))


def folders(stage):
    return sorted((p for p in (ROOT / stage).glob("*") if valid_id(stage, p.name) and p.is_dir()),
                  key=lambda p: tuple(map(int, p.name.split("-"))), reverse=True)


def movie(stage, run):
    path = run / OUTPUT[stage]
    if path.is_file() or stage == "iteration":
        return path
    return next(path.parent.rglob("*.mp4"), path)


def ready(stage, path):
    if (path / PENDING).exists() or (path / "incompleto").exists():
        return False
    if (path / ZIP).is_file():
        return True
    if stage == "iteration":
        pub = path / "publish"
        return all((pub / name).is_file() for name in ("preview.mp4", "notes.md")) and any(pub.glob("*.glb"))
    return movie(stage, path).is_file()


def safe_path(root, name):
    # No aceptar rutas absolutas, flujos NTFS, enlaces ni uniones fuera de la copia.
    if "\\" in name or ":" in name or any(part in {"", ".", ".."} or part.endswith((" ", "."))
                                         or Path(part).is_reserved() for part in name.split("/")):
        raise ValueError(f"Ruta no válida: {name}")
    path = root / name
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Ruta fuera del espacio de trabajo: {name}")
    return path


def files(folder):
    for path in folder.rglob("*"):
        if path.is_symlink() or path.is_junction():
            raise ValueError(f"Enlace no permitido en la entrega: {path.name}")
        if path.is_file():
            yield path


def unpack(archive, password, target, prefixes):
    if not password:
        raise ValueError("Introduce la contraseña de la entrega aprobada.")
    with pyzipper.AESZipFile(archive) as z:
        z.setpassword(password.encode())
        for item in z.infolist():
            if not item.filename.startswith(prefixes) or item.is_dir():
                continue
            dest = safe_path(target, item.filename)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(item) as src, dest.open("xb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)


def import_parent(stage, number, password, target):
    if not valid_id(stage, number):
        raise ValueError("Selecciona una entrega válida.")
    source = ROOT / stage / number
    if not ready(stage, source):
        raise ValueError("La entrega seleccionada está incompleta.")
    relative = f"{stage}/{number}/" + ("publish" if stage == "iteration" else "render")
    if (source / ZIP).exists():
        prefixes = (relative + "/", "assets/") if stage == "iteration" else (relative + "/",)
        unpack(source / ZIP, password, target, prefixes)
    else:
        shutil.copytree(ROOT / relative, target / relative)
    for path in files(target / relative):
        path.chmod(stat.S_IREAD)
    if not ready(stage, target / stage / number):
        raise ValueError("Faltan archivos en la base elegida.")


def prepare_inputs(target, stage):
    for name in ("AGENTS.md", "pyproject.toml", "uv.lock", ".python-version"):
        shutil.copy2(ROOT / name, target / name)
    for name in ("scripts", "templates", "skills", ".agents/skills"):
        if (ROOT / name).is_dir():
            shutil.copytree(ROOT / name, target / name, ignore=shutil.ignore_patterns("__pycache__"))
    if (ROOT / "tools").is_dir():
        import _winapi
        _winapi.CreateJunction(str(ROOT / "tools"), str(target / "tools"))
    kinds = {"iteration": {"script", "storyboard", "assets", "composition"},
             "final_work": {"quality", "assets"}, "postfx": set()}[stage]
    if (target / "assets").exists():
        kinds.discard("assets")
    manifest = ROOT / "manifest.json"
    entries = json.loads(manifest.read_text("utf-8"))["files"] if manifest.exists() else []
    selected = []
    for item in entries:
        kind, name = item["kind"], item["path"]
        if kind not in kinds:
            continue
        if not name.startswith(DESTINATIONS[kind] + "/"):
            raise ValueError(f"Entrada fuera de su carpeta: {name}")
        src, dest = safe_path(ROOT, name), safe_path(target, name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        if kind == "assets" and dest.suffix.lower() in {".zip", ".rar"}:
            extract_world(dest, root=target)
        selected.append(item)
    if stage == "iteration":
        if not (ROOT / "script/script.txt").is_file() or not any(i["kind"] == "storyboard" for i in selected):
            raise ValueError("Prepara el guion y el storyboard en Recursos.")
        shutil.copy2(ROOT / "script/script.txt", target / "script/script.txt")
    (target / "manifest.json").write_text(json.dumps({"files": selected}, ensure_ascii=False), "utf-8")


def execute(command, cwd, log):
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    bins = [Path(sys.executable).parent]
    bins.extend(ROOT / "tools/rust-stack" / repo / "target/release"
                for repo in ("sculta", "bonedry", "hullyeah", "jolteon"))
    env["PATH"] = os.pathsep.join([*(str(p) for p in bins), env.get("PATH", "")])
    with subprocess.Popen(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          stdin=subprocess.DEVNULL, text=True, errors="replace", encoding="utf-8",
                          env=env, creationflags=subprocess.CREATE_NO_WINDOW) as process:
        for line in process.stdout:
            log(line.rstrip())
        if process.wait():
            raise RuntimeError(f"El proceso terminó con código {process.returncode}. Revisa el registro.")


def install(log):
    execute(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(ROOT / "scripts/initial_setup.ps1"), "-WithAudio"], ROOT, log)


def discard(workspace):
    if workspace.parent.resolve() != CACHE.resolve() or not re.fullmatch("[a-f0-9]{32}", workspace.name):
        raise ValueError("Carpeta temporal no válida.")
    if workspace.resolve() != CACHE.resolve() / workspace.name:
        raise ValueError("No se puede eliminar un enlace.")
    tools = workspace / "tools"
    if tools.is_junction():
        tools.rmdir()  # Solo la unión. Nunca borrar el directorio de herramientas.
    def retry_readonly(func, path, exc):
        if not isinstance(exc, PermissionError) or not Path(path).resolve().is_relative_to(workspace.resolve()):
            raise exc
        os.chmod(path, stat.S_IWRITE)
        func(path)
    shutil.rmtree(workspace, onexc=retry_readonly)


class Attempt:
    def __init__(self, folder, token, model, phase):
        self.folder = folder
        self.stage = folder.parent.name
        self.number = folder.name
        self.model = model
        self.workspace = CACHE / token
        self.run = self.workspace / self.stage / self.number
        self.phase = phase

    @classmethod
    def recover(cls, folder):
        data = json.loads((folder / PENDING).read_text("utf-8"))
        if not re.fullmatch("[a-f0-9]{32}", data["token"]):
            raise ValueError("Sesión no válida.")
        return cls(folder, **data)

    def save(self, phase):
        self.phase = phase
        data = {"token": self.workspace.name, "model": self.model, "phase": phase}
        tmp = self.folder / (PENDING + ".tmp")
        tmp.write_text(json.dumps(data), "utf-8")
        tmp.replace(self.folder / PENDING)

    @classmethod
    def create(cls, stage, model, details="", parent="", password=""):
        previous = PARENT[stage]
        if previous and not valid_id(previous, parent):
            raise ValueError("Elige y aprueba una base para continuar.")
        prefix = parent + "-" if previous else ""
        space = CACHE / uuid4().hex
        space.mkdir(parents=True)
        try:
            if previous:
                import_parent(previous, parent, password, space)
            prepare_inputs(space, stage)
            (space / "instrucciones.txt").write_text(details, "utf-8")
            base = ROOT / stage
            base.mkdir(exist_ok=True)
            last = max((int(p.name.split("-")[-1]) for p in folders(stage)
                        if p.name.startswith(prefix)), default=0)
            folder = base / f"{prefix}{last + 1}"
            folder.mkdir()
            job = cls(folder, space.name, model, "nuevo")
            job.save("nuevo")
            return job
        except BaseException:
            discard(space)
            raise

    def stills(self):
        return sorted(p for p in (self.run / "stills").glob("*")
                      if p.suffix.lower() in {".jpg", ".jpeg", ".png"} and p.is_file())

    def start(self, log, approved=False):
        if approved and (self.phase != "stills" or not self.stills()):
            raise ValueError("No hay imágenes pendientes de aprobación.")
        if not approved and self.phase != "nuevo":
            raise ValueError("Crea otro intento para volver a ejecutar la etapa.")
        mode = "approved" if approved else self.stage
        command = [sys.executable, "scripts/studio_worker.py", mode, self.number, "--model", self.model]
        if not approved and PARENT[self.stage]:
            command.extend(["--iteration" if self.stage == "final_work" else "--final",
                            self.number.rsplit("-", 1)[0]])
        self.save("render" if approved else "ejecutando")
        try:
            execute(command, self.workspace, log)
        except BaseException:
            self.save("incompleto")
            raise
        self.assess(log)

    def assess(self, log):
        try:
            if self.stage == "final_work" and self.phase != "render":
                if not self.stills() or movie(self.stage, self.run).exists():
                    raise ValueError("Se requieren imágenes de juicio en stills/ antes del render.")
                self.save("stills")
                return
            if not ready(self.stage, self.run):
                raise ValueError(f"Entrega incompleta. Se esperaba {OUTPUT[self.stage]} y los archivos de la etapa.")
            import imageio_ffmpeg
            check = [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-xerror", "-i",
                     str(movie(self.stage, self.run)), "-map", "0:v:0"]
            if self.stage == "postfx":
                check.extend(["-map", "0:a:0"])
            execute([*check, "-t", "1", "-f", "null", "-"], self.workspace, log)
            self.save("listo")
        except BaseException:
            self.save("incompleto")
            raise

    def worker_active(self):
        guard = self.workspace / ".active"
        if not guard.exists():
            return False
        with guard.open("r+b") as f:
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                return True
            return False  # Al cerrar el archivo se libera el bloqueo.

    def contents(self):
        # Incluye las fuentes, modelos y archivos de producción. Nunca las herramientas
        # enlazadas, otros intentos ni entornos virtuales.
        if previous := PARENT[self.stage]:
            yield from files(self.workspace / previous / self.number.rsplit("-", 1)[0])
        for name in (self.stage, "script", "storyboard", "assets", "composition_reference",
                     "quality_reference", "manifest.json", "instrucciones.txt"):
            path = self.run if name == self.stage else self.workspace / name
            if path.is_junction() or path.is_symlink():
                raise ValueError(f"Enlace no permitido: {name}")
            if path.is_dir():
                yield from files(path)
            elif path.is_file():
                yield path

    def seal(self, password):
        if self.worker_active():
            raise ValueError("La etapa sigue trabajando. Espera a que termine antes de archivar.")
        if not password.strip():
            raise ValueError("La contraseña no puede estar vacía.")
        dest = self.folder / ZIP
        temp = self.folder / f"{uuid4().hex}.part"
        if dest.exists():
            self.verify(dest, password, recovering=True)
            self.finish_cleanup()
            return dest
        try:
            with pyzipper.AESZipFile(temp, "x", compression=pyzipper.ZIP_DEFLATED,
                                     encryption=pyzipper.WZ_AES, strict_timestamps=False) as z:
                z.setpassword(password.encode())
                z.setencryption(pyzipper.WZ_AES, nbits=256)
                for path in self.contents():
                    z.write(path, path.relative_to(self.workspace).as_posix())
            self.verify(temp, password)
            if self.phase != "listo":
                (self.folder / "incompleto").touch()
            temp.rename(dest)
        finally:
            temp.unlink(missing_ok=True)
        self.finish_cleanup()
        return dest

    def verify(self, archive, password, recovering=False):
        with pyzipper.AESZipFile(archive) as z:
            z.setpassword(password.encode())
            if not z.infolist() or any(i.wz_aes_strength != 3 for i in z.infolist()):
                raise ValueError("No se pudo verificar el cifrado de la entrega.")
            originals = {p.relative_to(self.workspace).as_posix(): p for p in self.contents()}
            for item in z.infolist():
                path = originals.pop(item.filename, None)
                with z.open(item) as src:
                    if recovering and path is None:
                        # Una limpieza interrumpida puede haber retirado parte de la copia.
                        while src.read(1024 * 1024):
                            pass
                        continue
                    if path is None:
                        raise ValueError("El archivo original cambió durante la copia.")
                    with path.open("rb") as original:
                        while block := src.read(1024 * 1024):
                            if block != original.read(len(block)):
                                raise ValueError("La copia no coincide. Se conserva el trabajo original.")
                        if original.read(1):
                            raise ValueError("El archivo original cambió durante la copia.")
            if originals:
                raise ValueError("El ZIP está incompleto. Se conserva el trabajo original.")

    def finish_cleanup(self):
        if not (self.folder / ZIP).is_file():
            raise ValueError("Falta el ZIP verificado.")
        if self.workspace.exists():
            discard(self.workspace)
        (self.folder / PENDING).unlink(missing_ok=True)
