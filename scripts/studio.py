"""Corridas privadas del estudio. El agente nunca recibe la contraseña."""
from dataclasses import dataclass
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
from notifications import chime
from render_options import DEFAULT_FPS, DEFAULT_RESOLUTION, check_final, render_options
from prepare_assets import DESTINATIONS, extract_world

STAGES = {"iteration": "Fast iterate", "final_work": "Final work", "postfx": "PostFX"}
PARENT = {"iteration": None, "final_work": "iteration", "postfx": "final_work"}
OUTPUT = {"iteration": "publish/preview.mp4", "final_work": "render/final.mp4",
          "postfx": "export/final.mp4"}
CACHE = Path(os.getenv("LOCALAPPDATA") or tempfile.gettempdir()) / "AstraBlend" / "sesiones"
ZIP = "entrega.zip"
PENDING = "pendiente.json"
BACKED_UP = "respaldo.json"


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


def render_counts(run):
    """Cuenta fotogramas únicos, incluso mientras Baku publica la secuencia."""
    try:
        settings = json.loads((run / "work/render_settings.json").read_text("utf-8"))
        total = settings.get("frames")
    except (OSError, ValueError, AttributeError):
        total = None
    if type(total) is not int or total <= 0:
        total = None

    # Baku escribe en .ba-render-*/frames antes de mover los PNG al destino.
    # Un índice puede verse en ambos directorios durante la misma consulta.
    frames = set()
    pending = [run / "render"]
    while pending:
        folder = pending.pop()
        try:
            if folder.is_symlink() or folder.is_junction():
                continue
            with os.scandir(folder) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        pending.append(Path(entry.path))
                    elif match := re.fullmatch(r"(?:frame_?)?(-?\d{1,10})\.(?:png|exr)", entry.name, re.I):
                        try:
                            if entry.is_file(follow_symlinks=False) and entry.stat().st_size:
                                frames.add(int(match[1]))
                        except OSError:
                            continue  # El archivo se movió durante la consulta.
        except OSError:
            continue
    return len(frames), total


def ready(stage, path):
    if any((path / marker).exists() for marker in (PENDING, BACKED_UP, "incompleto")):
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


@dataclass(frozen=True)
class ZipProgress:
    phase: str
    fraction: float
    index: int
    count: int
    processed: int
    total: int


def transfer(items, phase, report, start=0.0, end=1.0):
    """Cuenta bytes procesados por bloque, incluso dentro de un MP4 grande."""
    total = sum(item.file_size for item in items)
    processed = 0

    def advance(size):
        nonlocal processed
        processed += size
        if report:
            ratio = processed / total if total else (index - 1) / len(items)
            report(ZipProgress(phase, start + (end - start) * min(1, ratio),
                               index, len(items), processed, total))

    for index, item in enumerate(items, 1):
        advance(0)
        yield item, advance


def copy_stream(src, dst, advance, compare=None):
    while block := src.read(1024 * 1024):
        if compare is not None and block != compare.read(len(block)):
            raise ValueError("La copia no coincide. Se conserva el trabajo original.")
        if dst is not None:
            dst.write(block)
        advance(len(block))
    if compare is not None and compare.read(1):
        raise ValueError("El archivo original cambió durante la copia.")


def unpack(archive, password, target, prefixes=("",), report=None):
    if not password:
        raise ValueError("Introduce la contraseña del ZIP.")
    with pyzipper.AESZipFile(archive) as z:
        z.setpassword(password.encode())
        items = [i for i in z.infolist() if i.filename.startswith(prefixes) and not i.is_dir()]
        if not items or any(i.wz_aes_strength != 3 or not i.flag_bits & 1 for i in items):
            raise ValueError("No se encontró una entrega de AstraBlend cifrada con AES-256.")
        if target is not None and sum(i.file_size for i in items) > shutil.disk_usage(target).free:
            raise ValueError("No hay suficiente espacio libre. Elige otra carpeta de destino.")
        phase = "Verificando el ZIP" if target is None else "Extrayendo y verificando"
        for item, advance in transfer(items, phase, report):
            with z.open(item) as src:
                if target is None:
                    copy_stream(src, None, advance)
                    continue
                dest = safe_path(target, item.filename)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as dst:
                    copy_stream(src, dst, advance)
        return len(items)


def extract_delivery(folder, password, destination, report=None):
    """La entrega cifrada se abre solo para lectura. Publica una copia nueva al completar."""
    if not destination.is_dir():
        raise ValueError("Elige una carpeta de destino existente.")
    name = f"AstraBlend-{folder.parent.name}-{folder.name}"
    with tempfile.TemporaryDirectory(dir=destination, prefix=".astra-") as scratch:
        staging = Path(scratch) / "contenido"
        staging.mkdir()
        unpack(folder / ZIP, password, staging, report=report)
        result = destination / name
        suffix = 2
        while result.exists():
            result = destination / f"{name}-{suffix}"
            suffix += 1
        staging.rename(result)
    return result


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


def execute(command, cwd, log, control=None):
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    bins = [Path(sys.executable).parent]
    bins.extend(ROOT / "tools/rust-stack" / repo / "target/release"
                for repo in ("sculta", "bonedry", "hullyeah", "jolteon"))
    env["PATH"] = os.pathsep.join([*(str(p) for p in bins), env.get("PATH", "")])
    if control:
        env["ASTRA_RENDER_GATE"] = "1"
    with subprocess.Popen(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          stdin=subprocess.PIPE if control else subprocess.DEVNULL,
                          text=True, errors="replace", encoding="utf-8",
                          env=env, creationflags=subprocess.CREATE_NO_WINDOW) as process:
        if control:
            control.attach(process)
        for line in process.stdout:
            log(line.rstrip())
        if process.wait() and not (control and control.cancelled):
            raise RuntimeError(f"El proceso terminó con código {process.returncode}. Revisa el registro.")


def install(log):
    execute(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(ROOT / "scripts/initial_setup.ps1"), "-WithAudio"], ROOT, log)


def backup_pending(*, interrupted_only=False, report=print):
    """Aparta copias inactivas sin condicionar la creación de un intento nuevo."""
    for stage in STAGES:
        for folder in folders(stage):
            if not (folder / PENDING).is_file() or (folder / ZIP).exists():
                continue
            try:
                job = Attempt.recover(folder)
                if interrupted_only and (job.phase not in {"ejecutando", "corrigiendo", "render"}
                                         or (job.workspace / ".completado").exists()):
                    continue
                if job.backup():
                    report(f"Respaldo guardado en backups/{stage}/{folder.name}")
            except (OSError, ValueError, TypeError, KeyError) as exc:
                report(f"No se pudo respaldar {stage}/{folder.name}. Se conserva el intento. {exc}")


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
    def __init__(self, folder, token, model, phase, render=None):
        self.folder = folder
        self.stage = folder.parent.name
        self.number = folder.name
        self.model = model
        self.render = render
        self.workspace = CACHE / token
        self.run = self.workspace / self.stage / self.number
        self.phase = phase

    @classmethod
    def recover(cls, folder, *, backed_up=False):
        marker = BACKED_UP if backed_up else PENDING
        data = json.loads((folder / marker).read_text("utf-8"))
        if not re.fullmatch("[a-f0-9]{32}", data["token"]):
            raise ValueError("Sesión no válida.")
        return cls(folder, **data)

    def _backup_path(self):
        root = ROOT.resolve()
        dest = root / "backups" / self.stage / self.number
        if (self.stage not in STAGES or not valid_id(self.stage, self.number)
                or self.folder.resolve() != root / self.stage / self.number
                or dest.resolve() != dest
                or self.workspace.resolve() != CACHE.resolve() / self.workspace.name):
            raise ValueError("Ruta de respaldo no válida.")
        return dest

    def backup(self):
        dest = self._backup_path()
        if (self.folder / ZIP).exists() or self.worker_active():
            return False
        if dest.exists() or (self.folder / BACKED_UP).exists():
            raise FileExistsError("Ya hay un respaldo con ese número.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        tools = self.workspace / "tools"
        linked = tools.is_junction()
        if linked:
            if tools.resolve() != (ROOT / "tools").resolve():
                raise ValueError("La unión de herramientas no pertenece al estudio.")
            tools.rmdir()  # No llevar la unión ni los binarios a backups.
        try:
            self.workspace.rename(dest)
            try:
                # El marcador reserva el número original para evitar su reutilización.
                (self.folder / PENDING).rename(self.folder / BACKED_UP)
            except OSError:
                dest.rename(self.workspace)
                raise
        except OSError:
            if linked and self.workspace.is_dir():
                import _winapi
                _winapi.CreateJunction(str(ROOT / "tools"), str(tools))
            raise
        return True

    @classmethod
    def restore(cls, folder):
        job = cls.recover(folder, backed_up=True)
        source = job._backup_path()
        if job.workspace.exists() or (folder / PENDING).exists() or (folder / ZIP).exists():
            raise FileExistsError("El intento ya tiene una sesión o entrega.")
        CACHE.mkdir(parents=True, exist_ok=True)
        source.rename(job.workspace)
        tools = job.workspace / "tools"
        linked = False
        try:
            if (ROOT / "tools").is_dir():
                import _winapi
                _winapi.CreateJunction(str(ROOT / "tools"), str(tools))
                linked = True
            (folder / BACKED_UP).rename(folder / PENDING)
        except OSError:
            if linked:
                tools.rmdir()
            job.workspace.rename(source)
            raise
        return job

    def save(self, phase):
        self.phase = phase
        data = {"token": self.workspace.name, "model": self.model, "phase": phase}
        if self.render:
            data["render"] = self.render
        tmp = self.folder / (PENDING + ".tmp")
        tmp.write_text(json.dumps(data), "utf-8")
        tmp.replace(self.folder / PENDING)

    @classmethod
    def create(cls, stage, model, details="", parent="", password="", *,
               resolution=DEFAULT_RESOLUTION, fps=DEFAULT_FPS, report=print):
        previous = PARENT[stage]
        render = render_options(resolution, fps) if stage == "final_work" else None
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
            backup_pending(report=report)
            base = ROOT / stage
            base.mkdir(exist_ok=True)
            last = max((int(p.name.split("-")[-1]) for p in folders(stage)
                        if p.name.startswith(prefix)), default=0)
            folder = base / f"{prefix}{last + 1}"
            folder.mkdir()
            job = cls(folder, space.name, model, "nuevo", render)
            job.save("nuevo")
            return job
        except BaseException:
            discard(space)
            raise

    def stills(self):
        return sorted(p for p in (self.run / "stills").glob("*")
                      if p.suffix.lower() in {".jpg", ".jpeg", ".png"} and p.is_file())

    def _history(self, category):
        parent = self.run / category
        parent.mkdir(exist_ok=True)
        number = 1 + max((int(p.name) for p in parent.iterdir() if p.name.isdecimal()), default=0)
        path = parent / str(number)
        path.mkdir()
        return path

    def _correct(self, log, command, text):
        from activity import PREFIX
        if not text.strip():
            raise ValueError("Escribe una corrección antes de enviarla.")
        log(PREFIX + "Conservando la versión anterior")
        previous = self._history("revisiones")
        work = self.run / "work"
        stills = self.run / "stills"
        shutil.copytree(work, previous / "work")
        shutil.copy2(self.run / "brief.md", previous)
        stills.rename(previous / "stills")
        try:
            stills.mkdir()
            refs = previous / "stills/quality_frames"
            if refs.is_dir():
                shutil.copytree(refs, stills / "quality_frames")
            request = (f"## Corrección {previous.name} solicitada en el estudio\n\n{text.strip()}\n\n"
                       f"Versión anterior de solo lectura en revisiones/{previous.name}/. "
                       "Vuelve a presentar los stills para aprobación antes del render.")
            (work / "correccion.md").write_text(request, "utf-8")
            self.save("corrigiendo")
            execute(command, self.workspace, log)
            self.assess(log)
        except Exception:
            # No presentar stills parciales ni perder la versión que se estaba revisando.
            failed = previous / "fallido"
            failed.mkdir()
            for name in ("work", "brief.md", "stills", "render"):
                current = self.run / name
                if current.exists():
                    current.rename(failed / name)
                if (previous / name).exists():
                    (previous / name).rename(current)
            (self.run / "render").mkdir(exist_ok=True)
            self.save("stills")
            raise

    def _cancelled(self, log):
        from activity import PREFIX
        previous = self._history("cancelados")
        for name in ("render", "work/freeze.blend"):
            source = self.run / name
            if source.exists():
                source.rename(previous / source.name)
        (self.run / "render").mkdir()
        self.save("stills")
        log(PREFIX + "Render cancelado. Se conservaron las imágenes de revisión.")

    def start(self, log, approved=False, *, correction=None, control=None):
        if approved and correction is not None:
            raise ValueError("Corrige o aprueba las imágenes por separado.")
        review = approved or correction is not None
        if review and (self.stage != "final_work" or self.phase != "stills" or not self.stills()):
            raise ValueError("No hay imágenes pendientes de aprobación.")
        if not review and self.phase != "nuevo":
            raise ValueError("Crea otro intento para volver a ejecutar la etapa.")
        mode = "approved" if approved else "correct" if review else self.stage
        worker = ROOT / "scripts/studio_worker.py" if review else "scripts/studio_worker.py"
        command = [sys.executable, str(worker), mode, self.number, "--model", self.model]
        if review and (self.worker_active() or Attempt.recover(self.folder).phase != "stills"):
            raise ValueError("Esta revisión ya no está disponible. Vuelve a abrir el intento.")
        if correction is not None:
            return self._correct(log, command, correction)
        if not approved and PARENT[self.stage]:
            command.extend(["--iteration" if self.stage == "final_work" else "--final",
                            self.number.rsplit("-", 1)[0]])
        if self.render and not approved:
            command.extend(["--resolution", self.render["resolution"], "--fps", str(self.render["fps"])])
        self.save("render" if approved else "ejecutando")
        try:
            if control is None:
                execute(command, self.workspace, log)
            else:
                try:
                    execute(command, self.workspace, log, control)
                finally:
                    control.finish()
                if control.cancelled:
                    self._cancelled(log)
                    return
        except BaseException:
            self.save("incompleto")
            raise
        self.assess(log)

    def assess(self, log):
        from activity import PREFIX
        try:
            if self.stage == "final_work" and self.phase != "render":
                log(PREFIX + "Comprobando las imágenes para tu revisión")
                if not self.stills() or movie(self.stage, self.run).exists():
                    raise ValueError("Se requieren imágenes de juicio en stills/ antes del render.")
                self.save("stills")
                return
            log(PREFIX + "Comprobando los archivos de la entrega")
            if not ready(self.stage, self.run):
                raise ValueError(f"Entrega incompleta. Se esperaba {OUTPUT[self.stage]} y los archivos de la etapa.")
            log(PREFIX + ("Verificando las pistas de vídeo y audio" if self.stage == "postfx"
                          else "Verificando que el vídeo se pueda reproducir"))
            import imageio_ffmpeg
            check = [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-xerror", "-i",
                     str(movie(self.stage, self.run)), "-map", "0:v:0"]
            if self.stage == "postfx":
                check.extend(["-map", "0:a:0"])
            execute([*check, "-t", "1", "-f", "null", "-"], self.workspace, log)
            if self.render:
                preview = self.workspace / "iteration" / self.number.split("-")[0] / "publish/preview.mp4"
                check_final(movie(self.stage, self.run), preview, self.render)
            self.save("listo")
            chime()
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

    def seal(self, password, report=None):
        if self.worker_active():
            raise ValueError("La etapa sigue trabajando. Espera a que termine antes de archivar.")
        if not password.strip():
            raise ValueError("La contraseña no puede estar vacía.")
        dest = self.folder / ZIP
        temp = self.folder / f"{uuid4().hex}.part"
        if dest.exists():
            self.verify(dest, password, recovering=True, report=report)
            self.finish_cleanup()
            return dest
        try:
            with pyzipper.AESZipFile(temp, "x", compression=pyzipper.ZIP_DEFLATED,
                                     encryption=pyzipper.WZ_AES, strict_timestamps=False) as z:
                z.setpassword(password.encode())
                z.setencryption(pyzipper.WZ_AES, nbits=256)
                entries = []
                for path in self.contents():
                    name = path.relative_to(self.workspace).as_posix()
                    safe_path(self.workspace, name)
                    item = z.zipinfo_cls.from_file(path, name, strict_timestamps=False)
                    item.compress_type = pyzipper.ZIP_DEFLATED
                    entries.append(item)
                for item, advance in transfer(entries, "Comprimiendo y cifrando", report, end=0.5):
                    with (self.workspace / item.filename).open("rb") as src, z.open(item, "w") as dst:
                        copy_stream(src, dst, advance)
            with temp.open("r+b") as written:
                os.fsync(written.fileno())
            self.verify(temp, password, report=report)
            if self.phase != "listo":
                (self.folder / "incompleto").touch()
            temp.rename(dest)
        finally:
            temp.unlink(missing_ok=True)
        self.finish_cleanup()
        return dest

    def verify(self, archive, password, recovering=False, report=None):
        with pyzipper.AESZipFile(archive) as z:
            z.setpassword(password.encode())
            if not z.infolist() or any(i.wz_aes_strength != 3 for i in z.infolist()):
                raise ValueError("No se pudo verificar el cifrado de la entrega.")
            originals = {p.relative_to(self.workspace).as_posix(): p for p in self.contents()}
            for item, advance in transfer(z.infolist(), "Verificando el ZIP", report,
                                          start=0.0 if recovering else 0.5):
                path = originals.pop(item.filename, None)
                with z.open(item) as src:
                    if recovering and path is None:
                        # Una limpieza interrumpida puede haber retirado parte de la copia.
                        copy_stream(src, None, advance)
                        continue
                    if path is None:
                        raise ValueError("El archivo original cambió durante la copia.")
                    with path.open("rb") as original:
                        copy_stream(src, None, advance, compare=original)
            if originals:
                raise ValueError("El ZIP está incompleto. Se conserva el trabajo original.")

    def finish_cleanup(self):
        if not (self.folder / ZIP).is_file():
            raise ValueError("Falta el ZIP verificado.")
        if self.workspace.exists():
            discard(self.workspace)
        (self.folder / PENDING).unlink(missing_ok=True)
