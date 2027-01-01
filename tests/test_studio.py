"""Pruebas con proyectos descartables, sin credenciales ni ejecución de un agente."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import pyzipper
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import studio
import notifications
from render_options import check_final, render_options, target_frames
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
        os.environ.pop("ASTRA_FINAL_ENGINE", None)

    def test_render_progress_during_baku_publication(self):
        run = self.root / "final_work/1-1"
        (run / "work").mkdir(parents=True)
        settings = run / "work/render_settings.json"
        settings.write_text('{"frames": 4}', "utf-8")
        self.assertEqual(studio.render_counts(run), (0, 4))
        output = run / "render/frames"
        staging = output / ".ba-render-test/frames"
        staging.mkdir(parents=True)
        for name in ("frame_0000.png", "frame_0002.png", "preview.png", "frame_0003.png.tmp"):
            (staging / name).write_bytes(b"data")
        (output / "frame_0000.png").write_bytes(b"data")
        (output / "frame_0001.png").touch()
        (run / "render/final.mp4").write_bytes(b"video")
        self.assertEqual(studio.render_counts(run), (2, 4))
        (staging / "frame_0002.png").rename(output / "frame_0002.png")
        (output / "frame_0001.png").write_bytes(b"data")
        (output / "frame_0003.png").write_bytes(b"data")
        self.assertEqual(studio.render_counts(run), (4, 4))

    def test_render_without_known_frame_count(self):
        (self.root / "render").mkdir()
        (self.root / "render/0001.png").write_bytes(b"data")
        self.assertEqual(studio.render_counts(self.root), (1, None))
        (self.root / "work").mkdir()
        for value in ("{", "{}", '{"frames": null}', '{"frames": 0}'):
            (self.root / "work/render_settings.json").write_text(value, "utf-8")
            self.assertEqual(studio.render_counts(self.root), (1, None))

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
        final = Attempt.create("final_work", "6.3 astra", parent="2", password="contraseña única",
                               resolution="2K", fps=60)
        final = Attempt.recover(final.folder)
        self.assertEqual(final.render, render_options("2K", 60))
        self.assertTrue((final.workspace / "iteration/2/publish/scene.glb").is_file())
        self.assertTrue((final.workspace / "assets/new.glb").is_file())
        self.assertFalse((final.workspace / "iteration/2/work").exists())
        with self.assertRaisesRegex(ValueError, "imágenes"):
            final.start(lambda _: None)
        self.assertTrue((final.run / "work/build_scene.py").exists())
        self.assertTrue((final.run / "work/build_scene.js").exists())
        profile = json.loads((final.run / "work/render_settings.json").read_text("utf-8"))
        self.assertEqual(profile, {**final.render, "engine": "baku"})
        self.assertEqual((profile["width"], profile["height"], profile["fps"]), (2560, 1440, 60))
        self.assertIn("2560 × 1440", (final.run / "work/plan.md").read_text("utf-8"))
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

    def test_progress_and_7zip_interoperability(self):
        job = self.iteration()
        payload = os.urandom(3 * 1024 * 1024 + 15)
        (job.run / "escena.blend").write_bytes(payload)
        (job.run / "vacío.txt").touch()
        events = []
        path = job.seal("prueba", events.append)
        fractions = [e.fraction for e in events]
        self.assertEqual(fractions, sorted(fractions))
        self.assertEqual((fractions[0], fractions[-1]), (0, 1))
        self.assertTrue(any(0 < f < 0.5 for f in fractions))
        self.assertTrue(any(0.5 < f < 1 for f in fractions))
        verified = studio.unpack(path, "prueba", None)
        self.assertEqual(verified, events[-1].count)
        events.clear()
        copy = studio.extract_delivery(job.folder, "prueba", self.root, events.append)
        self.assertEqual((copy / "iteration/2/escena.blend").read_bytes(), payload)
        self.assertEqual(events[-1].fraction, 1)
        seven = ROOT / "tools/7zip/7z.exe"
        if seven.exists():
            result = subprocess.run([seven, "t", path], input=b"prueba\n", capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_previous_format_wrong_password_and_no_overwrite(self):
        folder = self.root / "iteration/1"
        archive = folder / studio.ZIP
        with pyzipper.AESZipFile(archive, "x", compression=pyzipper.ZIP_DEFLATED,
                                 encryption=pyzipper.WZ_AES) as z:
            z.setpassword("contraseña de prueba".encode())
            z.setencryption(pyzipper.WZ_AES, nbits=256)
            z.write(folder / "work/secret.txt", "iteration/1/work/secret.txt")
        original = archive.read_bytes()
        with self.assertRaises(RuntimeError):
            studio.extract_delivery(folder, "incorrecta", self.root)
        self.assertFalse(list(self.root.glob(".astra-*")))
        self.assertFalse(list(self.root.glob("AstraBlend-*")))
        first = studio.extract_delivery(folder, "contraseña de prueba", self.root)
        path = first / "iteration/1/work/secret.txt"
        path.write_text("local")
        second = studio.extract_delivery(folder, "contraseña de prueba", self.root)
        self.assertNotEqual(second, first)
        self.assertEqual(path.read_text(), "local")
        self.assertEqual((second / "iteration/1/work/secret.txt").read_text(), "anterior")
        self.assertEqual(archive.read_bytes(), original)
        broken = bytearray(original)
        broken[broken.index(b"PK\x01\x02") - 1] ^= 1
        archive.write_bytes(broken)
        with self.assertRaises(pyzipper.BadZipFile):
            studio.extract_delivery(folder, "contraseña de prueba", self.root)
        self.assertFalse(list(self.root.glob(".astra-*")))
        self.assertEqual(archive.read_bytes(), broken)

    def test_chime_and_silent_mode(self):
        with patch.dict(os.environ, ASTRA_NO_CODEX="", ASTRA_SILENT=""), \
                patch.object(notifications.winsound, "MessageBeep") as bell:
            notifications.chime()
            bell.assert_called_once_with(notifications.winsound.MB_ICONASTERISK)
            with patch.dict(os.environ, ASTRA_SILENT="1"):
                notifications.chime()
            self.assertEqual(bell.call_count, 1)
            bell.side_effect = RuntimeError("Audio no disponible")
            notifications.chime()

    def test_video_format_and_duplicate(self):
        import imageio_ffmpeg
        output = self.root / "final.mp4"
        preview = self.root / "preview.mp4"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-f", "lavfi",
                        "-i", "color=c=gray:s=1280x720:r=30:d=0.4", "-threads", "1",
                        "-c:v", "libx264", str(output)], check=True)
        self.assertEqual(target_frames(output, 60), 24)
        check_final(output, preview, render_options("720p", 30))
        for size, fps in (("1080p", 30), ("720p", 24)):
            with self.assertRaisesRegex(ValueError, "Se eligió"):
                check_final(output, preview, render_options(size, fps))
        shutil.copyfile(output, preview)
        with self.assertRaisesRegex(ValueError, "idéntico"):
            check_final(output, preview, render_options("720p", 30))

    def test_unsafe_paths(self):
        for name in ("../a", "//share", "C:/a", r"foo\..\a", "a:b", "x/../file", "NUL"):
            with self.assertRaises(ValueError):
                studio.safe_path(self.root, name)


if __name__ == "__main__":
    unittest.main()
