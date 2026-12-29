"""Entradas de Prepare assets y muestras para los dos pisos."""
import json

from agent_flow import ROOT

VID = {".mp4", ".mov", ".mkv", ".webm"}
IMG = {".jpg", ".jpeg", ".png", ".webp"}


def prepared_files(kind, folder, extensions):
    manifest = ROOT / "manifest.json"
    if manifest.is_file():
        files = json.loads(manifest.read_text(encoding="utf-8"))["files"]
        paths = (ROOT / f["path"] for f in files if f["kind"] == kind)
    else:
        paths = (ROOT / folder).rglob("*")
    return sorted(p for p in paths if p.is_file() and p.suffix.lower() in extensions)


def extract_frames(videos, out_dir, per_video=8):
    import cv2
    out_dir.mkdir(parents=True, exist_ok=True)
    for index, video in enumerate(videos):
        cap = cv2.VideoCapture(str(video))
        try:
            total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
            for i in range(min(total, per_video)):
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * i / min(total, per_video)))
                ok, frame = cap.read()
                if ok:
                    dest = out_dir / f"{index:02d}_{video.stem}_{i:02d}.jpg"
                    dest.write_bytes(cv2.imencode(".jpg", frame)[1].tobytes())
                else:
                    print(f"AVISO: no se pudo leer el cuadro {i} de {video}")
        finally:
            cap.release()
