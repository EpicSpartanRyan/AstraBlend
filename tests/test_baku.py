"""Pruebas locales de la preparación de escenas, sin agentes ni renders finales."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.baku_scene import prepare_scene, session_env

ROOT = Path(__file__).resolve().parents[1]
BA = ROOT / "tools/baku/bin/ba.exe"


class BakuTest(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="Escena & vídeo ")))
        shutil.copy2(ROOT / "templates/build_scene.js", self.work)
        settings = dict(width=160, height=90, fps=30, frames=45,
                        view_transform="AgX", look="AgX - Very Low Contrast")
        (self.work / "render_settings.json").write_text(json.dumps(settings), "utf-8")
        self.glb = self.work / "base.glb"

    def test_import_failure_closes_session(self):
        self.glb.touch()
        with patch.object(Path, "is_file", return_value=True), \
                patch.object(subprocess, "run", side_effect=[None, subprocess.CalledProcessError(1, "ba"), None]) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                prepare_scene(self.work, self.glb)
        calls = run.call_args_list
        self.assertEqual([c.args[0][1] for c in calls], ["session.reset", "asset.import", "session.shutdown"])
        self.assertEqual(calls[0].args[0][-2:], ["--fps", "30"])
        self.assertEqual(len({c.kwargs["env"]["BAKU_SESSION"] for c in calls}), 1)

    @unittest.skipUnless(BA.is_file(), "Requiere la release portable de Baku")
    def test_reopen_scene(self):
        import trimesh
        trimesh.creation.box().export(self.glb)
        prepare_scene(self.work, self.glb)
        env = {**os.environ, **session_env()}

        def ba(*args):
            return json.loads(subprocess.check_output([BA, *args], env=env, timeout=60))

        try:
            ba("session.open", "--path", self.work / "base.blend")
            result = ba("script.run", "--code",
                        "const s=C.scene, r=s.render; return [D.meshes.length, r.engine, r.fps, "
                        "s.frame_end-s.frame_start+1, r.image_settings.color_depth, s.view_settings.look]")
            self.assertEqual(result["result"], [1, "CYCLES", 30, 45, "16", "AgX - Very Low Contrast"])
        finally:
            ba("session.shutdown")
        with self.assertRaises(FileExistsError):
            prepare_scene(self.work, self.glb)
