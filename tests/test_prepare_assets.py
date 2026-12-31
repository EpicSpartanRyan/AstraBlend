"""Prueba el selector y la importación del paso 2 sin abrir ventanas."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    import prepare_assets as importer
    import prepare_assets_ui as gui


class PrepareAssetsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Astra selección ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name) / "Arte & guion"
        self.project = Path(temp.name) / "proyecto"
        self.project.mkdir()
        self.enterContext(patch.object(importer, "ROOT", self.project))
        for folder in ("script", "storyboard", "assets"):
            (self.base / folder).mkdir(parents=True)
        self.story = self.base / "script" / "El árbol.txt"
        self.story.write_text("Plano inicial", encoding="utf-8")

    def test_review_and_import_without_references(self):
        for name in ("02.jpg", "01.PNG"):
            Image.new("RGB", (40, 40), "orange").save(self.base / "storyboard" / name)
        (self.base / "assets/.gitkeep").touch()
        sources, frames = gui.inspect_selection("base", self.base)
        self.assertEqual([p.name for p in frames], ["01.PNG", "02.jpg"])
        self.assertTrue(gui.thumbnail(frames[0]).startswith("data:image/jpeg;base64,"))
        self.assertEqual(set(sources), set(importer.REQUIRED))
        self.assertEqual(list(self.project.iterdir()), [])
        (self.base / "assets/later.glb").touch()
        progress = []
        count = importer.prepare(sources, lambda n, name: progress.append(n))
        files = json.loads((self.project / "manifest.json").read_text(encoding="utf-8"))["files"]
        self.assertEqual(count, 3)
        self.assertEqual(progress, [1, 2, 3])
        self.assertEqual(sum(s.size for s in sources.values()), sum(f["bytes"] for f in files))
        self.assertEqual([f["kind"] for f in files], ["script", "storyboard", "storyboard"])
        self.assertFalse((self.project / "assets/later.glb").exists())

    def test_ambiguous_script_and_invalid_inputs(self):
        (self.base / "script/otro.pdf").touch()
        self.assertNotIn("script", importer.detect_sources(self.base))
        with self.assertRaisesRegex(ValueError, "storyboard"):
            gui.inspect_selection("storyboard", self.base / "storyboard")
        with self.assertRaisesRegex(ValueError, "guion"):
            gui.inspect_selection("script", self.base)
        with self.assertRaisesRegex(ValueError, "contiene el destino"):
            gui.inspect_selection("assets", self.project.parent)


class PickerTest(unittest.IsolatedAsyncioTestCase):
    async def test_windows_dialog_types_and_cancel(self):
        picker = AsyncMock(side_effect=[("Mi guion.txt",), ("Carpeta",), None])
        with patch.object(gui.app.native, "main_window") as window:
            window.create_file_dialog = picker
            self.assertEqual(await gui.pick_path("script", SCRIPTS), Path("Mi guion.txt"))
            self.assertEqual(await gui.pick_path("assets", SCRIPTS), Path("Carpeta"))
            self.assertIsNone(await gui.pick_path("base", SCRIPTS))
        self.assertEqual([call.args[0] for call in picker.await_args_list],
                         [gui.FileDialog.OPEN, gui.FileDialog.FOLDER, gui.FileDialog.FOLDER])
