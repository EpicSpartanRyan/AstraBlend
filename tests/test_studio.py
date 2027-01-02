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
from render_control import RenderControl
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

    def review_job(self):
        folder = self.root / "final_work/1-1"
        folder.mkdir(parents=True)
        job = Attempt(folder, "a" * 32, "6.3 astra", "stills", render_options())
        job.save("stills")
        for name in ("stills", "work", "render"):
            (job.run / name).mkdir(parents=True)
        (job.run / "brief.md").write_text("Brief original", "utf-8")
        (job.run / "work/plan.md").write_text("Plan original", "utf-8")
        (job.run / "work/refinada.blend").write_bytes(b"original")
        settings = {**job.render, "engine": "baku"}
        (job.run / "work/render_settings.json").write_text(json.dumps(settings), "utf-8")
        (job.run / "stills/pose.png").write_bytes(b"pose")
        return job

    def test_correction_requires_new_stills_and_recovers_on_failure(self):
        job = self.review_job()
        with self.assertRaisesRegex(ValueError, "corrección"):
            job.start(print, correction="   ")
        # En seco el worker real prepara el plan, pero no produce imágenes.
        with self.assertRaisesRegex(ValueError, "imágenes"):
            job.start(print, correction="Ajusta la cámara")
        failed = job.run / "revisiones/1/fallido"
        self.assertIn("Ajusta la cámara", (failed / "work/plan.md").read_text("utf-8"))
        self.assertIn("Ajusta la cámara", (failed / "brief.md").read_text("utf-8"))
        self.assertEqual((job.run / "work/plan.md").read_text("utf-8"), "Plan original")
        self.assertEqual(job.stills()[0].read_bytes(), b"pose")
        self.assertEqual(Attempt.recover(job.folder).phase, "stills")

    def test_interrupted_render_backed_up_and_restorable(self):
        job = self.review_job()
        job.save("render")
        frame = Path("final_work/1-1/render/frame_0001.png")
        (job.workspace / frame).write_bytes(b"partial")
        studio.backup_pending(interrupted_only=True)
        backup = self.root / "backups/final_work/1-1"
        self.assertEqual((backup / frame).read_bytes(), b"partial")
        self.assertFalse((job.folder / studio.PENDING).exists())
        self.assertFalse(studio.ready(job.stage, job.folder))
        self.assertFalse(job.workspace.exists())
        restored = Attempt.restore(job.folder)
        self.assertEqual((restored.workspace / frame).read_bytes(), b"partial")
        self.assertEqual(Attempt.recover(job.folder).phase, "render")
        self.assertFalse(backup.exists())

    def test_new_attempt_moves_idle_session_not_tools(self):
        old = self.iteration()
        studio.backup_pending(interrupted_only=True)
        self.assertTrue(old.workspace.exists())
        new = Attempt.create("iteration", "6.3 astra")
        self.assertEqual(new.number, "3")
        self.assertFalse((new.workspace / "iteration/2").exists())
        backup = self.root / "backups/iteration/2"
        self.assertTrue((backup / "iteration/2/publish/preview.mp4").is_file())
        self.assertFalse((backup / "tools").exists())
        self.assertTrue((self.root / "tools").is_dir())
        restored = Attempt.restore(old.folder)
        self.assertTrue((restored.workspace / "tools").is_junction())
        self.assertEqual(restored.phase, "listo")
        self.assertTrue(restored.seal("clave").is_file())
        self.assertTrue(new.workspace.exists())

    def test_active_locked_or_encrypted_jobs_are_left_alone(self):
        job = self.review_job()
        job.save("render")
        with patch.object(Attempt, "worker_active", return_value=True):
            studio.backup_pending()
        self.assertTrue(job.workspace.exists())
        (job.workspace / ".completado").touch()
        studio.backup_pending(interrupted_only=True)
        self.assertTrue(job.workspace.exists())
        (job.folder / studio.ZIP).touch()
        studio.backup_pending()
        self.assertTrue(job.workspace.exists())

    def test_backup_never_overwrites_or_blocks_new_work(self):
        job = self.review_job()
        existing = self.root / "backups/final_work/1-1"
        existing.mkdir(parents=True)
        (existing / "original").write_bytes(b"previous")
        errors = []
        new = Attempt.create("iteration", "6.3 astra", report=errors.append)
        self.assertIn("No se pudo respaldar", errors[0])
        self.assertTrue(new.workspace.exists())
        self.assertEqual((existing / "original").read_bytes(), b"previous")
        self.assertTrue((job.folder / studio.PENDING).exists())
        self.assertTrue(job.workspace.exists())

    def test_correction_keeps_previous_scene_and_returns_to_review(self):
        job = self.review_job()
        def correct(command, workspace, log):
            self.assertIn("correct", command)
            self.assertEqual(job.stills(), [])
            self.assertIn("Más luz", (job.run / "work/correccion.md").read_text("utf-8"))
            (job.run / "work/refinada.blend").write_bytes(b"edited")
            (job.run / "stills/nueva.png").write_bytes(b"new")

        with patch.object(studio, "execute", side_effect=correct):
            job.start(print, correction="Más luz")
        self.assertEqual(Attempt.recover(job.folder).phase, "stills")
        self.assertEqual([p.name for p in job.stills()], ["nueva.png"])
        self.assertEqual((job.run / "revisiones/1/stills/pose.png").read_bytes(), b"pose")
        self.assertEqual((job.run / "revisiones/1/work/refinada.blend").read_bytes(), b"original")

    def test_cancel_render_returns_to_review_and_isolates_partial_output(self):
        job = self.review_job()
        control = RenderControl()
        (job.run / "work/freeze.blend").write_bytes(b"frozen")
        (job.run / "render/final.mp4").write_bytes(b"partial")
        # Sustituto local del agente y un hijo que hereda stdout.
        (self.root / "scripts/studio_worker.py").write_text(
            "import subprocess, sys, time\n"
            "assert sys.stdin.buffer.read(1) == b'1'\n"
            "subprocess.Popen([sys.executable, '-c', 'import time;time.sleep(3)'])\n"
            "print('ready', flush=True)\n"
            "time.sleep(3)\n", "utf-8")
        def report(line):
            if line == "ready":
                self.assertTrue(control.cancel())
        with patch.object(job, "assess") as assess:
            job.start(report, approved=True, control=control)
            assess.assert_not_called()
        self.assertTrue(control.cancelled and control.finished)
        self.assertFalse(control.cancel())
        self.assertEqual(Attempt.recover(job.folder).phase, "stills")
        self.assertEqual(list((job.run / "render").iterdir()), [])
        self.assertEqual((job.run / "cancelados/1/render/final.mp4").read_bytes(), b"partial")
        self.assertTrue((job.run / "cancelados/1/freeze.blend").is_file())
        self.assertTrue((job.run / "work/refinada.blend").is_file())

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
