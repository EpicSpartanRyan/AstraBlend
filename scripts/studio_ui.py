"""Estudio local de AstraBlend. Ejecutar con studio.ps1."""
import asyncio
from collections import deque
from functools import partial
import json
from math import ceil
import os
from pathlib import Path
import shutil
import tempfile
from time import monotonic

from nicegui import app, run, ui
import pyzipper

import prepare_assets_ui as assets
from activity import parse_line
from render_control import RenderControl
from render_options import DEFAULT_FPS, DEFAULT_RESOLUTION, FRAME_RATES, RESOLUTIONS
from prepare_assets_ui import DESIGN, box, button
from studio import (Attempt, BACKED_UP, OUTPUT, PARENT, PENDING, ROOT, STAGES, ZIP, ZipProgress,
                    backup_pending, extract_delivery, folders, install, movie, ready, render_counts, unpack)

INFO = {
    "iteration": ("animation", "Anima desde el guion, el storyboard y los modelos."),
    "final_work": ("view_in_ar", f"Refina la animación en {os.getenv('ASTRA_FINAL_ENGINE', 'baku').capitalize()} y renderiza en Cycles para PostFX."),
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


def friendly_error(exc):
    if isinstance(exc, RuntimeError) and "password" in str(exc).lower():
        return "No se pudo abrir el ZIP con esa contraseña. Comprueba la clave y vuelve a intentarlo."
    if isinstance(exc, (pyzipper.BadZipFile, EOFError)):
        return "No se pudo verificar el ZIP. Conserva el original y comprueba que la descarga esté completa."
    return str(exc) or "No se pudo completar la operación."


def render_meter(folder, control):
    """Muestra el avance de la secuencia, independiente del chat y la validación del MP4."""
    def cancel():
        try:
            if control.cancel():
                phase.set_text("Cancelando el render…")
                stop.disable()
            else:
                stop.set_visibility(False)
        except OSError as exc:
            ui.notify(f"No se pudo cancelar el render. {exc}", type="negative")

    with box("render-meter"):
        with box("render-stats"):
            phase = ui.label("Preparando el render").props("role=status")
            percent = ui.label()
        bar = ui.linear_progress(show_value=False, color=None, size="10px").props(
            'rounded indeterminate aria-label="Progreso de los fotogramas"')
        with box("render-stats subtext"):
            counter = ui.label("Esperando el primer fotograma")
            with box("render-time"):
                clock = ui.label()
                stop = button("Cancelar render", cancel, "secondary cancel-render", "stop_circle")

    started = monotonic()
    first = None
    count = 0

    def duration(seconds):
        minutes, seconds = divmod(int(seconds), 60)
        hours, minutes = divmod(minutes, 60)
        return (f"{hours}:" if hours else "") + f"{minutes:02}:{seconds:02}"

    async def update():
        nonlocal count, first
        result = await run.io_bound(render_counts, folder)
        if result is None or bar.is_deleted:
            return
        if control.cancelled:
            return
        if control.finished:
            stop.set_visibility(False)
        observed, total = result
        count = max(count, observed)
        now = monotonic()
        timing = f"Transcurrido {duration(now - started)}"
        if count and first is None:
            first = (now, count)
            phase.set_text("Renderizando en Cycles")
        if total:
            done = min(count, total)
            counter.set_text(f"{done:,} de {total:,} fotogramas")
            percent.set_text(f"{done * 100 // total} %")
            if done:
                bar.props(remove="indeterminate")
                bar.set_value(done / total)
            if done == total:
                phase.set_text("Fotogramas completos · Finalizando el vídeo")
            elif first and done - first[1] >= 3 and now - first[0] >= 5:
                remaining = (total - done) * (now - first[0]) / (done - first[1])
                timing += f" · Restante estimado {duration(ceil(remaining))}"
        elif count:
            counter.set_text(f"{count:,} fotogramas guardados")
        clock.set_text(timing)

    return ui.timer(1, update)


def page():
    ui.add_css((DESIGN / "prepare.css").read_text(encoding="utf-8"))
    ui.add_css((DESIGN / "studio.css").read_text(encoding="utf-8"))
    ui.dark_mode(True)
    player = tempfile.TemporaryDirectory(prefix="AstraPlayer-")
    ui.context.client.on_delete(player.cleanup)
    app.on_shutdown(player.cleanup)
    playback = Path(player.name) / "video.mp4"
    busy = False
    updates = []

    def error(exc):
        ui.notify(friendly_error(exc), type="negative", timeout=9000)

    with ui.dialog().props("persistent") as progress, ui.card().classes("modal running"):
        with box("busy-title"):
            ui.spinner(size="24px", color=None)
            status = ui.label()
        with box("zip-meter") as meter:
            with box("zip-stats"):
                file_counter = ui.label()
                percent = ui.label()
            bar = ui.linear_progress(value=0, show_value=False, color=None).props("rounded instant-feedback size=10px")
            volume = ui.label().classes("subtext")
        console = ui.log(max_lines=140).classes("console")
        close_log = button("Volver", progress.close, "secondary")

    async def perform(action, label, success, *, keep_log=False, metered=False):
        nonlocal busy
        if busy:
            return
        busy = True
        console.clear()
        console.set_visibility(not metered)
        meter.set_visibility(metered)
        bar.set_value(0)
        percent.set_text("0 %")
        file_counter.set_text("Preparando archivos…")
        volume.set_text("Mantén abierta la ventana hasta que termine.")
        close_log.set_visibility(False)
        progress.open()
        status.set_text(label)
        rows = deque(maxlen=200)

        def flush():
            latest = None
            while rows:
                row = rows.popleft()
                if isinstance(row, ZipProgress):
                    latest = row
                else:
                    console.push(row[:1500])
            if latest:
                status.set_text(latest.phase)
                file_counter.set_text(f"Archivo {latest.index:,} de {latest.count:,}")
                percent.set_text(f"{min(99, int(latest.fraction * 100))} %")
                bar.set_value(min(0.999, latest.fraction))
                volume.set_text(f"{assets.format_size(latest.processed)} de {assets.format_size(latest.total)} en esta fase")

        timer = ui.timer(0.2, flush)
        try:
            result = await run.io_bound(action, rows.append)
            flush()
            if metered:
                bar.set_value(1)
                percent.set_text("100 %")
                await asyncio.sleep(0.3)
            if keep_log:
                status.set_text("Instalación terminada · Revisa los avisos")
            else:
                progress.close()
            success(result)
        except Exception as exc:
            flush()
            status.set_text("Se requiere atención")
            console.set_visibility(True)
            console.push(friendly_error(exc), classes="problem")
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
                        button("Estudio", lambda: go(home) if not busy else None, "secondary", "arrow_back")
                    button("Entregas", lambda: go(history) if not busy else None, "secondary", "inventory_2")
            with box("wrap workspace"):
                view(*args)
            ui.run_javascript("window.scrollTo(0,0)")

    def title(name, hint):
        with box("intro"), box("intro-text"):
            ui.label(name).classes("title")
            ui.label(hint).classes("subtitle")

    def item(icon, name, hint, action, handler, extract=None):
        with box("resource selected"):
            with box("tile"):
                ui.icon(icon)
            with box("field-text"):
                ui.label(name).classes("field-title")
                ui.label(hint).classes("subtext")
            if extract:
                button("Extraer ZIP", extract, "secondary", "folder_zip")
            if action:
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
                         "Puedes revisarlo o iniciar otro intento. El anterior se guardará en backups/.", "Revisar", partial(recover, folder))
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

    def scroll_chat():
        ui.run_javascript("""requestAnimationFrame(() => {
            const el = document.querySelector('.conversation')
            if (el) el.scrollTop = el.scrollHeight
        })""")

    async def run_stage(action, conversation, controls):
        """El hilo de trabajo solo encola texto. NiceGUI lo muestra desde su bucle."""
        nonlocal busy
        if busy:
            return
        busy = True
        for control in controls:
            control.disable()
        conversation.classes(add="active-chat")
        with conversation:
            feed = box("activity-feed").props('role=log aria-live=polite')
            with box("busy-title live-status") as indicator:
                ui.spinner(size="18px", color=None)
                ui.label("En ejecución")
        queue = deque()
        scroll_chat()

        def flush():
            if not queue:
                return
            with feed:
                while queue:
                    line = queue.popleft()
                    if updates and updates[-1] == line:
                        continue
                    updates.append(line)
                    ui.label(line).classes("activity-line")
            scroll_chat()

        timer = ui.timer(0.15, flush)
        try:
            result = await run.io_bound(action, queue.append)
        except Exception as exc:
            error(exc)
            return
        finally:
            timer.cancel()
            flush()
            indicator.delete()
            conversation.classes(remove="active-chat")
            for control in controls:
                control.enable()
            busy = False
        completed(result)

    def summary():
        if updates:
            with ui.expansion("Actividad del agente", icon="timeline").classes("activity-summary"):
                for line in updates:
                    ui.label(line).classes("activity-line")

    def chat(stage):
        updates.clear()
        previous = PARENT[stage]
        title(STAGES[stage], INFO[stage][1])
        messages = []
        with box("studio-layout"):
            with box("panel surface"):
                heading = ui.label("Indicaciones").classes("section-name")
                with box("conversation") as conversation:
                    ui.label("¿Qué detalles quieres cuidar en este intento? Puedes enviar varias notas o empezar sin escribir.").classes("bubble")
                def add_note(value):
                    if not busy and (text := value.strip()):
                        messages.append(text)
                        with conversation:
                            ui.label(text).classes("bubble mine")
                        scroll_chat()

                prompt = ui.textarea(placeholder="Escribe un detalle opcional…").props("outlined rows=2").classes("wide")
                prompt.on("keydown", lambda e: add_note(e.args), js_handler="""e => {
                    if (e.key !== 'Enter' || e.shiftKey || e.isComposing || e.keyCode === 229) return
                    e.preventDefault()
                    if (e.repeat || !e.target.value.trim()) return
                    emit(e.target.value)
                    e.target.value = ''
                    e.target.dispatchEvent(new Event('input', {bubbles: true}))
                }""")
                hint = ui.label("Enter añade una nota · Mayús + Enter inserta un salto de línea").classes("subtext")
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

                if stage == "final_work":
                    formats = {name: f"{name} · {w} × {h}" for name, (w, h) in RESOLUTIONS.items()}
                    resolution = ui.select(formats, value=DEFAULT_RESOLUTION, label="Resolución").props("outlined dense")
                    fps = ui.select({n: f"{n} fps" for n in FRAME_RATES}, value=DEFAULT_FPS,
                                    label="Fotogramas por segundo").props("outlined dense")
                    ui.label("Color plano · AgX de muy bajo contraste. El grading y las LUT se aplican en PostFX.").classes("subtext")

                async def start():
                    if previous and (not base.value or not approval.value):
                        error("Selecciona y aprueba una entrega.")
                        return
                    if busy:
                        return
                    add_note(prompt.value)
                    prompt.set_value("")
                    details = "\n\n".join(messages)
                    model = profile.value
                    options = {"resolution": resolution.value, "fps": fps.value} if stage == "final_work" else {}
                    parent = base.value if previous else ""
                    password = unlock.value if previous else ""
                    if previous:
                        unlock.set_value("")
                    def launch(log):
                        log(f"Abriendo la entrega aprobada {parent}" if parent else "Preparando una copia limpia de los recursos")
                        job = Attempt.create(stage, model, details, parent, password, report=log, **options)
                        return process(job, log)
                    controls = [prompt, profile, start_button]
                    if previous:
                        controls.extend([base, unlock, approval])
                    if options:
                        controls.extend([resolution, fps])
                    heading.set_text("Actividad del agente")
                    for element in (prompt, hint, info):
                        element.set_visibility(False)
                    await run_stage(launch, conversation, controls)
                    if not heading.is_deleted:
                        heading.set_text("Indicaciones")
                        for element in (prompt, hint, info):
                            element.set_visibility(True)
                start_button = button("Empezar", start, "primary", "play_arrow")
                info = ui.label("Sin indicaciones se utilizará el plan de Nebula.").classes("subtext")

    def process(job, log, approved=False, **options):
        tail = deque(maxlen=8)

        def report(line):
            lines, detail = parse_line(line)
            for note in lines:
                log(note)
            if detail:
                tail.append(detail)

        try:
            job.start(report, approved, **options)
            return job, ""
        except Exception as exc:
            return job, str(exc) + "\n" + "\n".join(tail)[-1600:]

    def completed(result):
        job, message = result
        go(review if job.phase == "stills" else delivery, job, message)

    async def recover(folder):
        updates.clear()
        try:
            job = Attempt.recover(folder)
            if job.worker_active():
                raise ValueError("La etapa aún está en ejecución. Espera a que termine.")
            if (folder / ZIP).exists():
                go(cleanup, job)
                return
            if not job.workspace.is_dir():
                raise ValueError("No se encuentra la carpeta temporal.")
            if job.phase in {"ejecutando", "corrigiendo", "render"} and (job.workspace / ".completado").exists():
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
                await perform(lambda report: job.seal(key, report), "Verificando el ZIP…",
                              lambda _: go(home), metered=True)
            button("Verificar y terminar", retry, "primary", "lock")

    def review(job, message):
        title("Revisar imágenes", f"Final work · {job.number} · Comprueba poses, movimiento, luz y encuadres.")
        if message:
            ui.label(message).classes("error-box diagnostic")
        if job.render:
            ui.label(f"Salida de Cycles · {job.render['width']} × {job.render['height']} · "
                     f"{job.render['fps']} fps · Color plano para PostFX").classes("section-header")
        clip = job.run / "stills/movimiento.mp4"
        if clip.is_file():
            with box("panel surface"):
                ui.label("Prueba de movimiento").classes("section-name")
                video(clip)
        notes = job.run / "work/mejoras.md"
        if notes.is_file():
            with ui.expansion("Mejoras por plano", icon="animation").classes("activity-summary"):
                ui.label(notes.read_text("utf-8", errors="replace")).style("white-space:pre-wrap;overflow-wrap:anywhere")
        with box("stills"):
            for path in job.stills():
                with box("panel"):
                    ui.image(path).props("fit=contain").classes("still")
                    ui.label(path.name).classes("subtext")
        summary()
        with box("panel surface review-feedback"):
            correction = ui.textarea(
                label="Corrección para el agente",
                placeholder="Ej. Suaviza el giro de cámara del segundo 4 y conserva la iluminación.",
            ).props("outlined rows=2").classes("wide")
            with box("review-options"):
                ui.label("Recibirás nuevas imágenes para revisar antes del render.").classes("subtext")
                async def request_changes():
                    await proceed(False)
                send = button("Enviar corrección", request_changes, "secondary", "send")
        with box("panel surface render-activity") as activity:
            meter = box("wide")
            conversation = box("conversation")
        activity.set_visibility(False)

        async def proceed(approved):
            if busy:
                return
            text = (correction.value or "").strip()
            if not approved and not text:
                ui.notify("Escribe una corrección antes de enviarla.", type="warning")
                correction.run_method("focus")
                return
            activity.set_visibility(True)
            timer = None
            if approved:
                control = RenderControl()
                with meter:
                    timer = render_meter(job.run, control)
            ui.run_javascript("requestAnimationFrame(() => document.querySelector('.render-activity')?.scrollIntoView({block:'center'}))")
            def launch(log):
                if not approved:
                    log("Preparando la corrección solicitada")
                    return process(job, log, correction=text)
                log("Retomando la escena con las imágenes aprobadas")
                return process(job, log, True, control=control)
            try:
                await run_stage(launch, conversation, [reject, approve, send, correction])
                if approved and control.cancelled and job.phase == "stills":
                    with main:
                        ui.notify("Render cancelado. Puedes corregir o volver a renderizar.")
            finally:
                if timer:
                    timer.cancel()
                if not activity.is_deleted:
                    meter.clear()

        with box("dialog-actions"):
            reject = button("Rechazar y archivar", partial(go, delivery, job, "Imágenes rechazadas."), "secondary")
            approve = button("Aprobar y renderizar", partial(proceed, True), "primary", "check")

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
                    def archive(report):
                        if done and not playback.exists():
                            shutil.copyfile(movie(job.stage, job.run), playback)
                        return job.seal(key, report)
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
                            button("Extraer ZIP", partial(go, extract, path.parent), "secondary", "folder_zip")
                            button("Abrir carpeta", lambda: os.startfile(path.parent), "secondary", "folder_open")
                            button("Volver al estudio", lambda: go(home), "primary")
                    await perform(archive, "Preparando el ZIP…", saved, metered=True)
                button("Cifrar y guardar", seal, "primary", "lock")
        summary()

    async def restore_backup(folder):
        nonlocal busy
        if busy:
            return
        busy = True
        try:
            await run.io_bound(Attempt.restore, folder)
        except Exception as exc:
            error(exc)
            return
        finally:
            busy = False
        await recover(folder)

    def history():
        title("Entregas", "Para descomprimir un ZIP cifrado, pulsa Extraer ZIP e introduce tu contraseña aquí.")
        found = False
        for stage in STAGES:
            for folder in folders(stage):
                playable = ready(stage, folder)
                encrypted = (folder / ZIP).is_file()
                if not playable and not encrypted:
                    continue
                found = True
                hint = "ZIP cifrado" if encrypted else "Entrega anterior sin cifrar"
                if not playable:
                    hint += " · Intento incompleto o pendiente de cierre"
                with box("panel pending"):
                    item(INFO[stage][0], f"{STAGES[stage]} · {folder.name}", hint,
                         "Reproducir" if playable else None, partial(go, watch, folder),
                         partial(go, extract, folder) if encrypted else None)
        if not found:
            ui.label("Aquí aparecerán tus vídeos terminados.").classes("subtext")
        backups = [p for stage in STAGES for p in folders(stage) if (p / BACKED_UP).is_file()]
        if backups:
            with box("section-header refs"):
                ui.label("Respaldos sin cifrar").classes("section-name")
                button("Abrir backups", lambda: os.startfile(ROOT / "backups"), "secondary", "folder_open")
            for folder in backups:
                stage = folder.parent.name
                with box("panel pending"):
                    item("restore", f"{STAGES[stage]} · {folder.name}", f"backups/{stage}/{folder.name}",
                         "Restaurar", partial(restore_backup, folder))

    def extract(folder):
        title("Extraer ZIP", f"{STAGES[folder.parent.name]} · {folder.name} · {assets.format_size((folder / ZIP).stat().st_size)}")
        destination = Path.home() / "Downloads"
        if not destination.is_dir():
            destination = Path.home()

        async def choose_destination():
            nonlocal destination
            try:
                selected = await assets.pick_path("folder", destination)
                if selected:
                    destination = selected
                    location.set_text(str(selected))
            except Exception as exc:
                error(exc)

        def extracted(path):
            form.clear()
            with form:
                ui.icon("check_circle").classes("success-icon")
                ui.label("Extracción completada y verificada").classes("section-name")
                ui.label(str(path)).style("overflow-wrap:anywhere")
                button("Abrir archivos", lambda: os.startfile(path), "primary", "folder_open")
                button("Volver a entregas", partial(go, history), "secondary")

        async def open_zip(check_only=False):
            password = key.value
            if not password:
                error("Escribe la contraseña del ZIP.")
                return
            key.set_value("")
            result.set_text("")
            if check_only:
                await perform(lambda report: unpack(folder / ZIP, password, None, report=report),
                              "Verificando el ZIP…",
                              lambda count: result.set_text(f"Se verificaron {count:,} archivos. El ZIP se abrió correctamente."),
                              metered=True)
            else:
                await perform(lambda report: extract_delivery(folder, password, destination, report),
                              "Preparando la extracción…", extracted, metered=True)

        with box("panel surface zip-form") as form:
            ui.label("El ZIP original se conserva. La copia extraída quedará sin cifrar dentro de una carpeta nueva.").classes("subtext")
            key = secret("Contraseña del ZIP")
            key.on("keydown.enter.prevent", lambda: open_zip(False))
            ui.label("Guardar en").classes("section-name")
            location = ui.label(str(destination)).style("overflow-wrap:anywhere")
            button("Cambiar carpeta", choose_destination, "secondary", "folder_open")
            result = ui.label().props("role=status")
            with box("dialog-actions"):
                button("Verificar sin extraer", partial(open_zip, True), "secondary", "verified")
                button("Extraer archivos", partial(open_zip, False), "primary", "folder_zip")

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
    backup_pending(interrupted_only=True)
    app.native.window_args.update(min_size=(760, 600), background_color="#0e1118")
    ui.run(page, title="AstraBlend · Estudio", native=True, window_size=(1100, 790),
           host="127.0.0.1", language="es", dark=True, reload=False, tailwind=False)
