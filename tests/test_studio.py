"""Pruebas con proyectos descartables, sin credenciales ni ejecución de un agente."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import pyzipper
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import studio
from studio import Attempt


def fixture(root):
    for name in ("scripts", "templates"):
        shutil.copytree(ROOT / name, root / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("AGENTS.md", "pyproject.toml", "uv.lock", ".python-version"):
        shutil.copyfile(ROOT / name, root / name)
    for folder in ("script", "storyboard", "assets", "tools", "iteration/1/work"):
        (root / folder).mkdir(parents=True)
    (root / "script/script.txt").write_text("Guion", "utf-8")
    Image.new("RGB", (20, 10), "teal").save(root / "storyboard/a.png")
    (root / "assets/base.glb").write_bytes(b"source")
    (root / "assets/old.glb").write_bytes(b"not in manifest")
    (root / "iteration/1/work/secret.txt").write_text("anterior")
    entries = [{"kind": name.split("/")[0], "path": name}
               for name in ("script/script.txt", "storyboard/a.png", "assets/base.glb")]
    (root / "manifest.json").write_text(json.dumps({"files": entries}))


class StudioTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="Astra estudio ")))
        fixture(self.root)
        self.enterContext(patch.multiple(studio, ROOT=self.root, CACHE=self.root / "temp"))
        self.enterContext(patch.dict(os.environ, ASTRA_NO_CODEX="1"))

    def iteration(self):
        job = Attempt.create("iteration", "6.3 astra", "Fondo azul.")
        self.assertEqual(job.number, "2")
        self.assertFalse((job.workspace / "iteration/1").exists())
        self.assertFalse((job.workspace / "assets/old.glb").exists())
        self.assertTrue((job.workspace / "tools").is_junction())
        with self.assertRaisesRegex(ValueError, "Entrega incompleta"):
            job.start(lambda line: None)
        self.assertIn("Fondo azul.", (job.run / "work/plan.md").read_text("utf-8"))
        self.assertEqual(job.phase, "incompleto")
        for name in ("preview.mp4", "notes.md", "scene.glb"):
            (job.run / "publish" / name).write_bytes(b"test")
        (job.workspace / "assets/new.glb").write_bytes(b"new")
        job.save("listo")
        return Attempt.recover(job.folder)

    def test_archive_and_approved_inputs(self):
        job = self.iteration()
        with self.assertRaises(ValueError):
            job.seal(" ")
        self.assertTrue(job.run.exists())
        archive = job.seal("contraseña única")
        self.assertTrue((self.root / "tools").exists())
        self.assertTrue((self.root / "iteration/1/work/secret.txt").is_file())
        self.assertFalse(job.workspace.exists())
        with pyzipper.AESZipFile(archive) as z:
            self.assertTrue(all(i.wz_aes_strength == 3 for i in z.infolist()))
            self.assertIn("iteration/2/work/plan.md", z.namelist())
            with self.assertRaises(RuntimeError):
                z.read("iteration/2/publish/notes.md")
        with self.assertRaises(RuntimeError):
            Attempt.create("final_work", "6.3 astra", parent="2", password="incorrecta")
        with self.assertRaises(ValueError):
            Attempt.create("postfx", "6.3 astra", parent="2", password="contraseña única")
        final = Attempt.create("final_work", "6.3 astra", parent="2", password="contraseña única")
        self.assertTrue((final.workspace / "iteration/2/publish/scene.glb").is_file())
        self.assertTrue((final.workspace / "assets/new.glb").is_file())
        self.assertFalse((final.workspace / "iteration/2/work").exists())
        with self.assertRaisesRegex(ValueError, "imágenes"):
            final.start(lambda _: None)
        self.assertTrue((final.run / "work/build_scene.py").exists())
        (final.run / "render/final.mp4").write_bytes(b"render")
        final.save("listo")
        final.seal("segunda")
        post = Attempt.create("postfx", "6.3 astra", parent="2-1", password="segunda")
        self.assertTrue((post.workspace / "final_work/2-1/render/final.mp4").is_file())
        self.assertFalse((post.workspace / "iteration").exists())
        self.assertFalse((post.workspace / "assets").exists())
        with self.assertRaisesRegex(ValueError, "Entrega incompleta"):
            post.start(lambda _: None)
        post.seal("tercera")
        self.assertFalse(studio.ready("postfx", post.folder))
        second = Attempt.create("iteration", "6.3 astra")
        self.assertEqual(second.number, "3")
        self.assertFalse((second.workspace / "assets/new.glb").exists())
        self.assertFalse((second.workspace / "iteration").exists())

    def test_corrupt_zip_keeps_pending_work(self):
        job = self.iteration()
        with patch.object(pyzipper.AESZipFile, "infolist", return_value=[]):
            with self.assertRaises(ValueError):
                job.seal("abc")
        self.assertTrue((job.run / "publish/scene.glb").is_file())
        self.assertTrue((job.folder / studio.PENDING).exists())
        self.assertFalse((job.folder / studio.ZIP).exists())

    def test_retry_cleanup_without_losing_files(self):
        job = self.iteration()
        with patch.object(studio, "discard", side_effect=PermissionError("ocupado")):
            with self.assertRaises(PermissionError):
                job.seal("clave")
        retry = Attempt.recover(job.folder)
        self.assertTrue((retry.folder / studio.ZIP).exists())
        with self.assertRaises(RuntimeError):
            retry.seal("incorrecta")
        self.assertTrue(retry.run.exists())
        retry.seal("clave")
        self.assertTrue(studio.ready("iteration", retry.folder))
        self.assertFalse(retry.workspace.exists())

    def test_unsafe_paths(self):
        for name in ("../a", "//share", "C:/a", r"foo\..\a", "a:b", "x/../file", "NUL"):
            with self.assertRaises(ValueError):
                studio.safe_path(self.root, name)


if __name__ == "__main__":
    unittest.main()
