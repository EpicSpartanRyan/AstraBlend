"""Estudio local de AstraBlend. Ejecutar con studio.ps1."""
from collections import deque
from functools import partial
import json
import os
from pathlib import Path
import shutil
import tempfile

from nicegui import app, run, ui
import pyzipper

import prepare_assets_ui as assets
from prepare_assets_ui import DESIGN, box, button
from studio import Attempt, OUTPUT, PARENT, PENDING, ROOT, STAGES, ZIP, folders, install, movie, ready

INFO = {
    "iteration": ("animation", "Anima desde el guion, el storyboard y los modelos."),
    "final_work": ("view_in_ar", "Revisa los encuadres y renderiza la iteración elegida en Cycles."),
    "postfx": ("tune", "Aplica color, sonido y mezcla al render aprobado."),
}


def read_video(folder, password, dest):
    stage = folder.parent.name
    archive = folder / ZIP
    if not archive.exists():
        return movie(stage, folder)
    prefix = f"{stage}/{folder.name}/{OUTPUT[stage].split('/')[0]}/"
    with pyzipper.AESZipFile(archive) as z:
        z.setpassword(password.encode())
        exact = f"{stage}/{folder.name}/{OUTPUT[stage]}"
        name = exact if exact in z.namelist() else next(
            n for n in z.namelist() if n.startswith(prefix) and n.lower().endswith(".mp4"))
        with z.open(name) as src, dest.open("wb") as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
    return dest


def page():
    ui.add_css((DESIGN / "prepare.css").read_text(encoding="utf-8"))
    ui.add_css((DESIGN / "studio.css").read_text(encoding="utf-8"))
    ui.dark_mode(True)
    player = tempfile.TemporaryDirectory(prefix="AstraPlayer-")
    ui.context.client.on_delete(player.cleanup)
    app.on_shutdown(player.cleanup)
    playback = Path(player.name) / "video.mp4"
    busy = False

    def error(exc):
        ui.notify(str(exc) or "No se pudo completar la operación.", type="negative", timeout=9000)

    with ui.dialog().props("persistent") as progress, ui.card().classes("modal running"):
        with box("busy-title"):
            ui.spinner(size="24px", color=None)
            status = ui.label()
        console = ui.log(max_lines=140).classes("console")
        close_log = button("Volver", progress.close, "secondary")

    async def perform(action, label, success, *, keep_log=False):
        nonlocal busy
        if busy:
            return
        busy = True
        console.clear()
        close_log.set_visibility(False)
        progress.open()
        status.set_text(label)
        rows = deque(maxlen=200)

        def flush():
            while rows:
                console.push(rows.popleft()[:1500])

        timer = ui.timer(0.2, flush)
        try:
            result = await run.io_bound(action, rows.append)
            flush()
            if keep_log:
                status.set_text("Instalación terminada · Revisa los avisos")
            else:
                progress.close()
            success(result)
        except Exception as exc:
            flush()
            status.set_text("Se requiere atención")
            console.push(str(exc), classes="problem")
        finally:
            timer.cancel()
            close_log.set_visibility(True)
            busy = False

    def go(view, *args):
        main.clear()
        playback.unlink(missing_ok=True)
        with main:
            if view == assets.page:
                assets.page(lambda: go(home))
                return
            with box("topbar"), box("wrap navline"):
                with box("brand"):
                    ui.html((DESIGN / "mark.svg").read_text(encoding="utf-8"), sanitize=False)
                    ui.label("AstraBlend")
                with box("steps"):
                    if view != home:
                        button("Estudio", lambda: go(home), "secondary", "arrow_back")
                    button("Entregas", lambda: go(history), "secondary", "inventory_2")
            with box("wrap workspace"):
                view(*args)
            ui.run_javascript("window.scrollTo(0,0)")

    def title(name, hint):
        with box("intro"), box("intro-text"):
            ui.label(name).classes("title")
            ui.label(hint).classes("subtitle")

    def item(icon, name, hint, action, handler):
        with box("resource selected"):
            with box("tile"):
                ui.icon(icon)
            with box("field-text"):
                ui.label(name).classes("field-title")
                ui.label(hint).classes("subtext")
            return button(action, handler, "secondary pick")

    def home():
        title("Estudio de animación", "Prepara tu proyecto o continúa desde una entrega aprobada.")
        count = 0
        try:
            count = len(json.loads((ROOT / "manifest.json").read_text("utf-8"))["files"])
        except (OSError, ValueError, KeyError):
            pass
        pending = [p for stage in STAGES for p in folders(stage) if (p / PENDING).exists()]
        if pending:
            with box("panel pending"):
                for folder in pending:
                    item("lock_open", f"{STAGES[folder.parent.name]} · {folder.name}",
                         "Hay trabajo temporal pendiente de revisión o cifrado.", "Revisar", partial(recover, folder))
        with box("panel"):
            item("download", "01   Instalación", "Entorno, herramientas 3D y dependencias de audio local.",
                 "Instalar todo", setup)
            item("folder_open", "02   Recursos", f"{count} archivos registrados" if count else "Importa tu material.",
                 "Preparar recursos", lambda: go(assets.page))
        with box("section-header refs"):
            ui.label("Elige una etapa").classes("section-name")
        with box("stage-grid"):
            for i, (stage, label) in enumerate(STAGES.items(), 3):
                icon, hint = INFO[stage]
                with box("panel stage"):
                    with box("stage-top"):
                        ui.icon(icon)
                        ui.label(f"0{i}")
                    ui.label(label).classes("stage-name")
                    ui.label(hint).classes("subtext")
                    button("Configurar", partial(go, chat, stage), "secondary").props('icon-right="arrow_forward"')
        ui.label("Cada intento comienza en una carpeta nueva. Al terminar, elige una contraseña para el ZIP.").classes("subtext foot")

    async def setup():
        await perform(install, "Instalando herramientas y audio…", lambda _: None, keep_log=True)

    def secret(label):
        return ui.input(label, password=True, password_toggle_button=True).props(
            "outlined dense autocomplete=new-password").classes("wide")

    def chat(stage):
        if any((p / PENDING).exists() for name in STAGES for p in folders(name)):
            ui.notify("Antes de iniciar otro intento, revisa y cifra el trabajo pendiente.", type="warning")
            home()
            return
        previous = PARENT[stage]
        title(STAGES[stage], INFO[stage][1])
        messages = []
        with box("studio-layout"):
            with box("panel surface"):
                ui.label("Indicaciones").classes("section-name")
                with box("conversation") as conversation:
                    ui.label("¿Qué detalles quieres cuidar en este intento? Puedes enviar varias notas o empezar sin escribir.").classes("bubble")
                def send():
                    if text := prompt.value.strip():
                        messages.append(text)
                        with conversation:
                            ui.label(text).classes("bubble mine")
                        prompt.set_value("")
                        ui.run_javascript("const el=document.querySelector('.conversation');el.scrollTop=el.scrollHeight")
                with box("compose"):
                    prompt = ui.textarea(placeholder="Escribe un detalle opcional…").props("outlined rows=2").classes("wide")
                    button("", send, "primary", "send").props('aria-label="Añadir mensaje"')
                ui.label("Las notas y el texto sin enviar se incluirán en el plan al empezar.").classes("subtext")
            with box("panel surface settings"):
                ui.label("Nuevo intento").classes("section-name")
                profile = ui.select(["6.3 astra", "opus 5.5"], value="6.3 astra", label="Perfil").props("outlined dense")
                if previous:
                    choices = {p.name: f"{STAGES[previous]} · {p.name}" for p in folders(previous) if ready(previous, p)}
                    if not choices:
                        ui.label("Primero completa una entrega de " + STAGES[previous] + ".").classes("subtext")
                        button("Ir a " + STAGES[previous], partial(go, chat, previous), "secondary")
                        return
                    base = ui.select(choices, label="Entrega de origen").props("outlined dense")
                    unlock = secret("Contraseña de la base")
                    unlock.set_visibility(False)
                    approval = ui.checkbox("Apruebo esta entrega como única base")
                    def select_base():
                        approval.set_value(False)
                        unlock.set_value("")
                        unlock.set_visibility(bool(base.value and (ROOT / previous / base.value / ZIP).is_file()))
                    base.on_value_change(select_base)
                else:
                    ui.label("Se usarán únicamente los recursos preparados.").classes("subtext")

                async def start():
                    if previous and (not base.value or not approval.value):
                        error("Selecciona y aprueba una entrega.")
                        return
                    details = "\n\n".join([*messages, prompt.value.strip()]).strip()
                    password = unlock.value if previous else ""
                    if previous:
                        unlock.set_value("")
                    def launch(log):
                        log("Preparando una copia limpia de los recursos…")
                        job = Attempt.create(stage, profile.value, details, base.value if previous else "", password)
                        return process(job, log)
                    await perform(launch, "Ejecutando " + STAGES[stage], completed)
                button("Empezar", start, "primary", "play_arrow")
                ui.label("Sin indicaciones se utilizará el plan de Nebula.").classes("subtext")

    def process(job, log, approved=False):
        tail = deque(maxlen=8)

        def report(line):
            tail.append(line[-400:])
            log(line)

        try:
            job.start(report, approved)
            return job, ""
        except Exception as exc:
            return job, str(exc) + "\n" + "\n".join(tail)[-1600:]

    def completed(result):
        job, message = result
        go(review if job.phase == "stills" else delivery, job, message)

    async def recover(folder):
        try:
            job = Attempt.recover(folder)
            if job.worker_active():
                raise ValueError("La etapa aún está en ejecución. Espera a que termine.")
            if (folder / ZIP).exists():
                go(cleanup, job)
                return
            if not job.workspace.is_dir():
                raise ValueError("No se encuentra la carpeta temporal.")
            if job.phase in {"ejecutando", "render"} and (job.workspace / ".completado").exists():
                await perform(job.assess, "Verificando entrega…", lambda _: completed((job, "")))
            else:
                completed((job, ""))
        except Exception as exc:
            error(exc)

    def cleanup(job):
        title("Completar el guardado", "El ZIP ya existe. Compruébalo antes de retirar los archivos temporales restantes.")
        with box("panel surface"):
            password = secret("Contraseña de la entrega")
            async def retry():
                key = password.value
                password.set_value("")
                await perform(lambda _: job.seal(key), "Verificando el ZIP…", lambda _: go(home))
            button("Verificar y terminar", retry, "primary", "lock")

    def review(job, _):
        title("Revisar imágenes", f"Final work · {job.number} · Comprueba iluminación, materiales y encuadres.")
        with box("stills"):
            for path in job.stills():
                with box("panel"):
                    ui.image(path).props("fit=contain").classes("still")
                    ui.label(path.name).classes("subtext")
        async def render():
            await perform(lambda log: process(job, log, True), "Congelando escena y renderizando…", completed)
        with box("dialog-actions"):
            button("Rechazar y archivar", partial(go, delivery, job, "Imágenes rechazadas."), "secondary")
            button("Aprobar y renderizar", render, "primary", "check")

    def video(path):
        ui.video(path, controls=True).classes("player").props("playsinline preload=metadata")

    def delivery(job, message):
        done = job.phase == "listo"
        title(f"{STAGES[job.stage]} · {job.number}", "Revisa el vídeo y protege tu trabajo." if done else
              "Intento incompleto. Puedes conservar sus archivos cifrados sin aprobarlo como base.")
        if message:
            ui.label(message).classes("error-box diagnostic")
        with box("studio-layout"):
            with box("panel surface") as left:
                if done:
                    video(movie(job.stage, job.run))
                else:
                    ui.label("No hay una entrega válida para reproducir.").classes("section-name")
                    ui.label("Si cierras sin cifrar, el intento seguirá pendiente en el estudio.").classes("subtext")
                ui.label("La IA a veces hace trampa y recicla trabajos anteriores. Cada intento empieza por separado y solo se importa la base que tú apruebes.").classes("subtext")
            with box("panel surface settings") as right:
                ui.label("Proteger con ZIP · AES-256").classes("section-name")
                ui.label("Guarda bien la contraseña. Si la pierdes, podrías perder tu trabajo para siempre. AstraBlend no guarda una copia de la clave.").classes("warning")
                password = secret("Elige una contraseña")
                confirm = secret("Repite la contraseña")
                async def seal():
                    key = password.value
                    if not key.strip() or key != confirm.value:
                        error("Escribe la misma contraseña en ambos campos.")
                        return
                    password.set_value("")
                    confirm.set_value("")
                    def archive(log):
                        log("Verificando el contenido antes de retirar la copia de trabajo…")
                        if done and not playback.exists():
                            shutil.copyfile(movie(job.stage, job.run), playback)
                        return job.seal(key)
                    def saved(path):
                        if done:
                            left.clear()
                            with left:
                                video(playback)
                        right.clear()
                        with right:
                            ui.icon("lock").classes("success-icon")
                            ui.label("ZIP cifrado y verificado").classes("section-name")
                            ui.label(str(path.relative_to(ROOT))).classes("subtext")
                            button("Abrir carpeta", lambda: os.startfile(path.parent), "secondary", "folder_open")
                            button("Volver al estudio", lambda: go(home), "primary")
                    await perform(archive, "Comprimiendo y comprobando el ZIP…", saved)
                button("Cifrar y guardar", seal, "primary", "lock")

    def history():
        title("Entregas", "Reproduce un vídeo antes de elegirlo como base de la siguiente etapa.")
        found = False
        for stage in STAGES:
            for folder in folders(stage):
                if not ready(stage, folder):
                    continue
                found = True
                with box("panel pending"):
                    item(INFO[stage][0], f"{STAGES[stage]} · {folder.name}",
                         "ZIP cifrado" if (folder / ZIP).exists() else "Entrega anterior sin cifrar",
                         "Reproducir", partial(go, watch, folder))
        if not found:
            ui.label("Aquí aparecerán tus vídeos terminados.").classes("subtext")

    def watch(folder):
        title(STAGES[folder.parent.name] + " · " + folder.name, "Vista previa de la entrega")
        with box("panel surface") as viewer:
            if not (folder / ZIP).exists():
                video(movie(folder.parent.name, folder))
                return
            key = secret("Contraseña del ZIP")
            async def open_video():
                password = key.value
                key.set_value("")
                def display(path):
                    viewer.clear()
                    with viewer:
                        video(path)
                await perform(lambda _: read_video(folder, password, playback), "Abriendo vídeo…", display)
            button("Abrir vídeo", open_video, "primary")

    main = box("studio")
    go(home)


if __name__ == "__main__":
    app.native.window_args.update(min_size=(760, 600), background_color="#0e1118")
    ui.run(page, title="AstraBlend · Estudio", native=True, window_size=(1100, 790),
           host="127.0.0.1", language="es", dark=True, reload=False, tailwind=False)
