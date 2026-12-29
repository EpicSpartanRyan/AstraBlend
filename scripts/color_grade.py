"""Color grading de video sin audio: balance, exposicion,
contraste, saturacion, LUT .cube y grano.
Uso: color_grade.py entrada.mp4 salida.mp4 [--lut archivo.cube] [--exposure 0.2]
     [--contrast 1.1] [--saturation 1.15] [--temperature 0.05]
"""
import argparse, sys
from pathlib import Path
import numpy as np

def apply_lut(img, lut):
    size = lut.shape[0]
    idx = np.clip((img * (size - 1)).astype(np.int32), 0, size - 1)
    return lut[idx[..., 2], idx[..., 1], idx[..., 0]]

def load_cube(path):
    size, data = None, []
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = line.partition("#")[0].strip()
        if line.startswith("LUT_3D_SIZE"):
            size = int(line.split()[-1])
        elif line and line[0] in "-+.0123456789":
            data.append([float(x) for x in line.split()])
    if not size or len(data) != size ** 3:
        raise ValueError(f"LUT 3D incompleta: {path}")
    return np.array(data, dtype=np.float32).reshape(size, size, size, 3)

def grade(frame, a, lut=None):
    img = frame.astype(np.float32) / 255.0
    img *= np.array([1 + a.temperature, 1.0, 1 - a.temperature], dtype=np.float32)
    img *= 2.0 ** a.exposure
    img = np.clip(img, 0, 1)
    img = np.clip((img - 0.5) * a.contrast + 0.5, 0, 1)  # contraste
    gray = img.mean(axis=2, keepdims=True)
    img = np.clip(gray + (img - gray) * a.saturation, 0, 1)
    if lut is not None:
        img = apply_lut(img, lut)
    if a.grain > 0:
        img = np.clip(img + np.random.normal(0, a.grain, img.shape[:2])[..., None], 0, 1)
    return (np.clip(img, 0, 1) * 255).astype(np.uint8)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input"); ap.add_argument("output")
    ap.add_argument("--lut"); ap.add_argument("--exposure", type=float, default=0.0)
    ap.add_argument("--contrast", type=float, default=1.05)
    ap.add_argument("--saturation", type=float, default=1.1)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--grain", type=float, default=0.0)
    a = ap.parse_args()
    import cv2
    if Path(a.input).resolve() == Path(a.output).resolve():
        ap.error("La salida debe ser distinta del video original")
    lut = load_cube(a.lut) if a.lut else None
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(a.input)
    if not cap.isOpened():
        ap.error(f"No se pudo leer {a.input}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    w, h = int(cap.get(3)), int(cap.get(4))
    out = cv2.VideoWriter(a.output, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    n = 0
    try:
        if not out.isOpened():
            ap.error(f"No se pudo abrir {a.output} para escritura")
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            out.write(cv2.cvtColor(grade(rgb, a, lut), cv2.COLOR_RGB2BGR))
            n += 1
    finally:
        cap.release()
        out.release()
    if not n:
        ap.error("El video no contiene cuadros legibles")
    print(f"{n} frames gradeados -> {a.output}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
