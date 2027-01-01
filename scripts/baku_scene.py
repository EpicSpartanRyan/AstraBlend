"""Importa el GLB aprobado en una sesión temporal de Baku sin renderizar."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid


def session_env():
    # Las rutas de los sockets de Windows tienen un límite de 108 bytes.
    # La copia del estudio o una ruta larga de OneDrive pueden excederlo.
    return {"BAKU_RUNTIME_DIR": str(Path(tempfile.gettempdir()) / "AstraBlend/ba"),
            "BAKU_SESSION": "ab-" + uuid.uuid4().hex[:12]}


def prepare_scene(work, glb):
    work = work.resolve()
    root = Path(__file__).resolve().parents[1]
    cli = root / "tools/baku/bin/ba.exe"
    if not cli.is_file():
        raise SystemExit("Falta Baku. Ejecuta scripts/initial_setup.ps1 -BakuOnly.")
    settings = json.loads((work / "render_settings.json").read_text("utf-8"))
    scene = work / "base.blend"
    if scene.exists():
        raise FileExistsError(scene)
    env = {**os.environ, **session_env()}

    def ba(*args, check=True):
        return subprocess.run([cli, *args], cwd=root, env=env, check=check)

    try:
        ba("session.reset", "--width", str(settings["width"]), "--height", str(settings["height"]),
           "--fps", str(settings["fps"]))
        ba("asset.import", "--path", glb.resolve(strict=True))
        ba("script", work / "build_scene.js", "--root", work)
        ba("session.save", "--path", scene)
    finally:
        ba("session.shutdown", check=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("glb", type=Path)
    args = parser.parse_args()
    prepare_scene(args.work, args.glb)
