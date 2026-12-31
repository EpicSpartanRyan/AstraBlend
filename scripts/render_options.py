"""Formato de Final work compartido por el estudio, la CLI y el control de entrega."""
import filecmp
import math

RESOLUTIONS = {
    "720p": (1280, 720),
    "1080p": (1920, 1080),
    "2K": (2560, 1440),
    "4K": (3840, 2160),
}
FRAME_RATES = (24, 30, 60)
DEFAULT_RESOLUTION = "1080p"
DEFAULT_FPS = 24


def render_options(resolution=DEFAULT_RESOLUTION, fps=DEFAULT_FPS):
    if resolution not in RESOLUTIONS or fps not in FRAME_RATES:
        raise ValueError("Formato de render no admitido.")
    width, height = RESOLUTIONS[resolution]
    return {"resolution": resolution, "width": width, "height": height, "fps": fps,
            "view_transform": "AgX", "look": "AgX - Very Low Contrast"}


def target_frames(preview, fps):
    """El último fotograma de Blender se incluye en el render."""
    import cv2
    cap = cv2.VideoCapture(str(preview))
    try:
        rate = cap.get(cv2.CAP_PROP_FPS)
        count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if rate > 0 and count > 0 and math.isfinite(count / rate):
            return max(1, round(count * fps / rate))
    finally:
        cap.release()
    return None


def check_final(video, preview, options):
    """Detecta una copia literal y errores de formato sin volver a renderizar."""
    import cv2
    if preview.is_file() and filecmp.cmp(video, preview, shallow=False):
        raise ValueError("El vídeo es idéntico al preview de Fast iterate. Falta el render de Blender.")
    cap = cv2.VideoCapture(str(video))
    try:
        if not cap.isOpened():
            raise ValueError("No se pudo abrir el render para comprobar el formato.")
        size = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        fps = cap.get(cv2.CAP_PROP_FPS)
    finally:
        cap.release()
    expected = (options["width"], options["height"])
    if size != expected or not math.isclose(fps, options["fps"], abs_tol=0.005):
        raise ValueError(f"Render de {size[0]} × {size[1]} a {fps:g} fps. Se eligió "
                         f"{expected[0]} × {expected[1]} a {options['fps']} fps. Se conservan los archivos.")
