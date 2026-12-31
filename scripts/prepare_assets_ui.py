"""Ventana local del paso 2. El selector de Windows devuelve rutas, sin subir archivos."""
import asyncio
import atexit
import base64
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from io import BytesIO
from pathlib import Path

from nicegui import app, run, ui
from PIL import Image, ImageOps
from webview import FileDialog

from prepare_assets import REQUIRED, ROOT, Source, detect_sources, prepare, scan_source
from references import IMG
from notifications import chime

DESIGN = Path(__file__).with_name("ui")
# NiceGUI termina el proceso al cerrar la ventana. Espera a que acabe una copia en curso.
IMPORTS = ThreadPoolExecutor(max_workers=1)
atexit.register(IMPORTS.shutdown)
FIELDS = {
    "script": ("Guion", "TXT, PDF o DOCX", "description"),
    "storyboard": ("Storyboard", "Imágenes JPG, PNG o WebP", "view_carousel"),
    "assets": ("Modelos y mundo", "Modelos GLB o mundo de Minecraft", "view_in_ar"),
    "composition": ("Composición", "Videos de encuadres, ritmo y efectos", "movie_filter"),
    "quality": ("Calidad visual", "Videos de iluminación, color y materiales", "palette"),
}


def format_size(size):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:g} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024


def thumbnail(path):
    with Image.open(path) as image:
        image.thumbnail((850, 460))
        buffer = BytesIO()
        ImageOps.exif_transpose(image).convert("RGB").save(buffer, "JPEG", quality=88)
        return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def inspect_selection(kind, path):
    paths = detect_sources(path) if kind == "base" else {kind: path}
    if not paths:
        raise ValueError("No se detectaron entradas. Elige las carpetas por separado.")
    selected = {key: scan_source(key, src) for key, src in paths.items()}
    frames = []
    if "storyboard" in selected:
        frames = [p for p in selected["storyboard"].files if p.suffix.lower() in IMG]
        if not frames:
            raise ValueError("El storyboard necesita al menos una imagen JPG, PNG o WebP.")
    return selected, frames


async def pick_path(kind, directory):
    window = app.native.main_window
    if window is None:
        raise RuntimeError("Abre Prepare assets desde VS Code para usar el selector de Windows.")
    if kind == "script":
        result = await window.create_file_dialog(
            FileDialog.OPEN, directory=str(directory), file_types=("Guion (*.txt;*.pdf;*.docx)",))
    else:
        result = await window.create_file_dialog(FileDialog.FOLDER, directory=str(directory))
    if not result:
        return None
    return Path(result if isinstance(result, str) else result[0])


def box(classes):
    return ui.element("div").classes(classes)


def button(text, handler, css, icon=None):
    return ui.button(text, icon=icon, on_click=handler, color=None).props("flat no-caps").classes(css)


def page(on_back=None):
    ui.add_css((DESIGN / "prepare.css").read_text(encoding="utf-8"))
    theme = ui.dark_mode(value=True)
    sources: dict[str, Source] = {}
    frames: list[Path] = []
    index = 0
    preview = None
    directory = ROOT.parent
    busy = False

    def toggle_theme():
        theme.toggle()
        switch.set_icon("light_mode" if theme.value else "dark_mode")

    def show_error(message):
        error_text.set_text(message)
        error_box.set_visibility(True)

    with box("topbar"):
        with box("wrap navline"):
            with box("brand"):
                ui.html((DESIGN / "mark.svg").read_text(encoding="utf-8"), sanitize=False)
                ui.label("AstraBlend")
            with box("steps"):
                if on_back:
                    button("Estudio", lambda: on_back() if not busy else None, "secondary", "arrow_back")
                ui.label("Paso 2 de 5")
                with box("segments"):
                    for i in range(5):
                        box("current" if i < 2 else "")
                switch = button("", toggle_theme, "icon-btn", "light_mode").props('aria-label="Cambiar tema"')

    with ui.dialog().props("persistent") as working, ui.card().classes("modal"):
        with box("busy-title"):
            ui.spinner(size="24px", color=None)
            activity = ui.label()
        progress_bar = ui.linear_progress(value=0, show_value=False, color=None)
        detail = ui.label().classes("subtext")

    with ui.dialog() as finished, ui.card().classes("modal"):
        ui.icon("check_circle").classes("success-icon")
        ui.label("Recursos preparados").classes("section-name")
        result = ui.label().classes("subtext")
        ui.label("Ya puedes elegir una etapa en el estudio." if on_back else "Ya puedes ejecutar Fast iterate desde VS Code.")
        with box("dialog-actions"):
            button("Volver", finished.close, "secondary")
            button("Elegir etapa" if on_back else "Cerrar", on_back or app.shutdown, "primary")

    async def show_frame(position):
        nonlocal index, preview
        index = position % len(frames)
        try:
            preview = await run.io_bound(thumbnail, frames[index])
        except (OSError, ValueError, Image.DecompressionBombError):
            preview = None
            show_error(f"No se pudo previsualizar {frames[index].name}")

    async def step(delta):
        nonlocal busy
        if busy or not frames:
            return
        busy = True
        try:
            await show_frame(index + delta)
            picture.refresh()
        finally:
            busy = False

    async def choose(kind):
        nonlocal busy, directory, frames
        if busy:
            return
        busy = True
        try:
            path = await pick_path(kind, sources[kind].path.parent if kind in sources else directory)
            if not path:
                return
            error_box.set_visibility(False)
            activity.set_text("Revisando archivos…")
            detail.set_text(path.name)
            progress_bar.set_visibility(False)
            working.open()
            found, images = await run.io_bound(inspect_selection, kind, path)
            if kind == "base":
                sources.clear()
            sources.update(found)
            directory = path if kind == "base" else path.parent
            if kind in ("base", "storyboard"):
                frames = images
                if frames:
                    await show_frame(0)
            content.refresh()
        except Exception as exc:
            show_error(str(exc))
        finally:
            working.close()
            busy = False

    def remove(kind):
        if not busy:
            error_box.set_visibility(False)
            sources.pop(kind, None)
            if kind == "storyboard":
                frames.clear()
            content.refresh()

    async def submit():
        nonlocal busy
        if busy or not all(k in sources for k in REQUIRED):
            return
        busy = True
        error_box.set_visibility(False)
        total = sum(len(src.files) for src in sources.values())
        status = (0, "Preparando la copia…")

        def report(count, name):
            nonlocal status
            status = (count, name)

        def update():
            count, name = status
            progress_bar.set_value(count / total)
            detail.set_text(f"{count} de {total}  ·  {name}")

        activity.set_text("Importando recursos…")
        progress_bar.set_visibility(True)
        update()
        working.open()
        timer = ui.timer(0.15, update)
        try:
            loop = asyncio.get_running_loop()
            count = await loop.run_in_executor(IMPORTS, prepare, sources.copy(), report)
            result.set_text(f"{count} archivos registrados en manifest.json.")
            finished.open()
            chime()
        except Exception as exc:
            show_error(f"No se completó la importación. {exc}")
        finally:
            timer.cancel()
            working.close()
            busy = False

    def field(kind):
        label, hint, icon = FIELDS[kind]
        src = sources.get(kind)
        with box("resource selected" if src else "resource"):
            with box("tile"):
                ui.icon(icon)
            with box("field-text"):
                with box("field-title"):
                    ui.label(label)
                    if src:
                        ui.icon("check_circle")
                if src:
                    name = src.path.name or str(src.path)
                    count = len(src.files)
                    hint = name if kind == "script" else f"{name} · {count} archivo{'s' if count != 1 else ''}"
                    ui.label(hint).classes("subtext location").tooltip(str(src.path))
                else:
                    ui.label(hint).classes("subtext")
            if src:
                button("", partial(remove, kind), "icon-btn", "close").props(f'aria-label="Quitar {label}"')
            action = "Cambiar" if src else "Elegir archivo" if kind == "script" else "Elegir carpeta"
            button(action, partial(choose, kind), "secondary pick").props(f'aria-label="{action} · {label}"')

    @ui.refreshable
    def picture():
        with box("preview"):
            if not frames:
                ui.html((DESIGN / "landscape.svg").read_text(encoding="utf-8"), sanitize=False)
            elif preview:
                ui.image(preview).props("fit=contain no-transition").classes("frame")
            else:
                ui.icon("broken_image")
            if frames:
                with box("pager"):
                    if len(frames) > 1:
                        button("", partial(step, -1), "icon-btn", "chevron_left").props('aria-label="Anterior"')
                    ui.label(f"{index + 1} / {len(frames)}").tooltip(frames[index].name)
                    if len(frames) > 1:
                        button("", partial(step, 1), "icon-btn", "chevron_right").props('aria-label="Siguiente"')

    @ui.refreshable
    def content():
        count = sum(k in sources for k in REQUIRED)
        with box("layout"):
            with box("inputs"):
                with box("section-header"):
                    ui.label("Material del proyecto").classes("section-name")
                    ui.label(f"{count} de {len(REQUIRED)}").classes("badge")
                with box("panel"):
                    for kind in REQUIRED:
                        field(kind)
                with box("section-header refs"):
                    ui.label("Referencias").classes("section-name")
                    ui.label("Opcionales").classes("badge")
                with box("panel"):
                    field("composition")
                    field("quality")

            with box("panel summary"):
                picture()
                with box("summary-body"):
                    ui.label("Resumen de importación").classes("section-name")
                    for icon, title, value in (
                        ("insert_drive_file", "Archivos", str(sum(len(s.files) for s in sources.values()))),
                        ("storage", "Tamaño total", format_size(sum(s.size for s in sources.values()))),
                        ("folder_open", "Destino", ROOT.name),
                    ):
                        with box("stat"):
                            ui.icon(icon)
                            ui.label(title)
                            ui.label(value).classes("value").tooltip(str(ROOT) if title == "Destino" else value)
                    with box("note"):
                        ui.icon("info_outline")
                        ui.label("La copia reemplaza los archivos del proyecto que tengan el mismo nombre.")
                    action = button("Importar recursos", submit, "primary").props('icon-right="arrow_forward"')
                    action.set_enabled(count == len(REQUIRED))

    with box("wrap workspace"):
        with box("intro"):
            with box("intro-text"):
                ui.label("Preparar recursos").classes("title")
                ui.label("Elige los archivos y carpetas para tu animación.").classes("subtitle")
            button("Cargar carpeta base", partial(choose, "base"), "secondary auto", "create_new_folder").tooltip(
                "Detecta script, storyboard, assets, composition_reference y quality_reference. "
                "Reemplaza la selección actual.")
        with box("error-box").props("role=alert") as error_box:
            ui.icon("error_outline")
            error_text = ui.label()
            button("", lambda: error_box.set_visibility(False), "icon-btn", "close").props('aria-label="Ocultar aviso"')
        error_box.set_visibility(False)
        content()


def main():
    from ctypes import windll

    screen = windll.user32.GetSystemMetrics
    size = (max(720, min(1100, screen(0) - 48)), max(560, min(800, screen(1) - 72)))
    app.native.window_args.update(min_size=(720, 560), background_color="#0e1118")
    ui.run(page, title="AstraBlend · Preparar recursos", native=True, window_size=size,
           host="127.0.0.1", language="es", dark=True, reload=False, tailwind=False)


if __name__ == "__main__":
    main()
