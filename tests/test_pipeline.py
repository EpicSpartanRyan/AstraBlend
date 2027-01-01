"""Prueba las cinco tareas de Windows en un proyecto temporal sin agentes."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import zipfile

from PIL import Image
from scripts import agent_flow

ROOT = Path(__file__).resolve().parents[1]


class PipelineTest(unittest.TestCase):
    def test_baku_sessions_are_private_to_each_phase(self):
        args = SimpleNamespace(dry_run=False, model="6.3 astra", engine="baku")
        with patch.object(agent_flow, "resolve_cli", return_value=("codex.exe", {"CODEX_HOME": "perfil"})), \
                patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0)) as execute:
            for _ in range(2):
                agent_flow.invoke_agent(ROOT / "final_work/1-1", args)
        first, second = [call.kwargs["env"] for call in execute.call_args_list]
        self.assertNotEqual(first["BAKU_SESSION"], second["BAKU_SESSION"])
        self.assertEqual(first["CODEX_HOME"], "perfil")
        self.assertEqual(first["PATH"].split(os.pathsep)[0], str(ROOT / "tools/baku/bin"))
        self.assertIn(second["BAKU_SESSION"], execute.call_args.kwargs["input"])

    def test_nebula_rejects_cycle(self):
        with patch.dict(agent_flow.STAGES, {"historia": ("Astra", ("storyboard",), "")}):
            with self.assertRaisesRegex(ValueError, "dependency cycle"):
                agent_flow.resolve_plan("iteracion", ROOT)

    def test_cli_profile_and_exit_code(self):
        run = ROOT / "postfx/1-1-1"
        args = SimpleNamespace(dry_run=False, model="opus 5.5")
        with patch.dict(os.environ, ASTRA_CLAUDE_MODEL="modelo-de-prueba"), \
                patch.object(shutil, "which", return_value="claude.exe") as which, \
                patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=7)) as execute:
            with self.assertRaises(SystemExit) as error:
                agent_flow.invoke_agent(run, args)
        self.assertEqual(error.exception.code, 7)
        which.assert_called_once_with("claude")
        self.assertIn("modelo-de-prueba", execute.call_args.args[0])
        self.assertIn("postfx/1-1-1/work/plan.md", execute.call_args.kwargs["input"])

    def test_codex_profile_uses_codex2(self):
        run = ROOT / "postfx/1-1-1"
        args = SimpleNamespace(dry_run=False, model="6.3 astra")
        with patch.dict(os.environ, {}, clear=False), \
                patch.object(shutil, "which", return_value="codex2.exe") as which, \
                patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0)) as execute:
            agent_flow.invoke_agent(run, args)
        which.assert_called_once_with("codex2")
        self.assertEqual(execute.call_args.args[0][0], "codex2.exe")
        self.assertEqual(execute.call_args.args[0][1:4], ["exec", "--sandbox", "workspace-write"])
        self.assertIsNone(execute.call_args.kwargs["env"])

    def test_codex2_powershell_function_without_profile(self):
        args = SimpleNamespace(dry_run=False, model="6.3 astra")
        with patch.dict(os.environ, CODEX_HOME="perfil-anterior", ASTRA_CODEX2_MODEL="",
                        ASTRA_CODEX_MODEL="modelo-de-prueba"), \
                patch.object(shutil, "which", side_effect={"codex": "codex.exe"}.get), \
                patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0)) as execute:
            agent_flow.invoke_agent(ROOT / "iteration/1", args)
            self.assertEqual(os.environ["CODEX_HOME"], "perfil-anterior")
        self.assertEqual(execute.call_args.args[0],
                         ["codex.exe", "exec", "--sandbox", "workspace-write", "--model", "modelo-de-prueba", "-"])
        self.assertEqual(execute.call_args.kwargs["env"]["CODEX_HOME"], str(Path.home() / ".codex2"))
        self.assertIn("iteration/1/work/plan.md", execute.call_args.kwargs["input"])

    def test_codex_installed_outside_path(self):
        with tempfile.TemporaryDirectory(prefix="Codex prueba ") as local, \
                patch.dict(os.environ, LOCALAPPDATA=local), patch.object(shutil, "which", return_value=None):
            with self.assertRaisesRegex(SystemExit, "codex2 ni codex.exe"):
                agent_flow.resolve_cli("codex2")
            installed = Path(local) / "Programs/OpenAI/Codex/bin/codex.exe"
            installed.parent.mkdir(parents=True)
            installed.touch()
            exe, env = agent_flow.resolve_cli("codex2")
            self.assertEqual(exe, str(installed))
            self.assertEqual(env["CODEX_HOME"], str(Path.home() / ".codex2"))
            with self.assertRaisesRegex(SystemExit, "claude"):
                agent_flow.resolve_cli("claude")

    def test_tasks(self):
        config = json.loads((ROOT / ".vscode/tasks.json").read_text(encoding="utf-8"))
        studio, *tasks = config["tasks"]
        self.assertEqual(studio["args"][-1], "${workspaceFolder}/scripts/studio.ps1")
        self.assertEqual([t["label"] for t in tasks],
                         ["Initial setup", "Prepare assets", "Fast iterate", "Final work", "PostFX"])
        self.assertEqual(tasks[1]["args"][-1], "scripts/prepare_assets_ui.py")
        self.assertFalse(any("${input:" in arg for arg in tasks[1]["args"]))
        with tempfile.TemporaryDirectory(prefix="Astra prueba ") as temp:
            project = Path(temp) / "Vídeo & arte"
            for folder in ("scripts", "templates"):
                shutil.copytree(ROOT / folder, project / folder, ignore=shutil.ignore_patterns("__pycache__"))
            for name in ("pyproject.toml", "uv.lock", ".python-version", "AGENTS.md"):
                shutil.copy2(ROOT / name, project)
            inputs = {item["id"]: item.get("default") for item in config["inputs"]}
            sources = []
            for kind in ("assets", "storyboard", "composition", "quality"):
                folder = Path(temp) / ("Origen " + kind)
                folder.mkdir()
                sources.extend(["--" + kind, str(folder)])
                if kind == "storyboard":
                    Image.new("RGB", (50, 40), "orange").save(folder / "01.png")
                if kind == "assets":
                    with zipfile.ZipFile(folder / "world.zip", "w") as archive:
                        archive.writestr("mundo/level.dat", b"data")
            story = Path(temp) / "Mi guión.txt"
            story.write_text("Escena única.", encoding="utf-8")
            sources.extend(["--script", str(story)])

            def run(index, *extra, expect_error=False):
                task = tasks[index - 1]
                self.assertEqual(task["type"], "process")
                args = [task["command"]]
                arguments = task["args"]
                if index == 2:
                    # Ensayar el mismo importador sin abrir diálogos en el proyecto temporal.
                    arguments = [*arguments[:-1], "scripts/prepare_assets.py", *sources]
                for arg in arguments:
                    if arg.startswith("${input:"):
                        arg = inputs[arg[8:-1]]
                    args.append(arg.replace("${workspaceFolder}", str(project)))
                env = {**os.environ, "ASTRA_NO_CODEX": "1"}
                env.pop("ASTRA_FINAL_ENGINE", None)
                result = subprocess.run([*args, *extra], cwd=temp, env=env, capture_output=True)
                output = (result.stdout + result.stderr).decode("utf-8", errors="replace")
                self.assertEqual(result.returncode != 0, expect_error, output)
                return output

            run(1, "-PythonOnly")
            run(2)
            run(2)
            self.assertEqual((project / "script/script.txt").read_text(encoding="utf-8"), "Escena única.")
            self.assertTrue((project / "assets/minecraft_world/mundo/level.dat").is_file())
            self.assertEqual(len(json.loads((project / "manifest.json").read_text("utf-8"))["files"]), 3)
            run(3, "--dry-run")
            run(4)
            inputs["modelChoice"] = "opus 5.5"
            run(5)
            for folder, goal in (("iteration/1", "iteracion"), ("final_work/1-1", "final"),
                                 ("postfx/1-1-1", "postfx")):
                plan = (project / folder / "work/plan.md").read_text("utf-8")
                self.assertLess(plan.index("**historia**"), plan.index("**storyboard**"))
                self.assertIn(f"- **{goal}** (", plan)
                self.assertIn("Ensayo en seco", plan)
                self.assertIn(folder + "/work/plan.md", (project / folder / "brief.md").read_text("utf-8"))
            self.assertTrue((project / "iteration/1/stills/storyboard_contact_sheet.jpg").is_file())
            self.assertTrue((project / "final_work/1-1/work/build_scene.py").is_file())
            self.assertTrue((project / "final_work/1-1/work/build_scene.js").is_file())
            plan = (project / "final_work/1-1/work/plan.md").read_text("utf-8")
            self.assertIn("**stills** (Baku)", plan)
            self.assertIn("**final** (Baku)", plan)
            self.assertFalse((project / "final_work/1-1/work/base.blend").exists())
            default = json.loads((project / "final_work/1-1/work/render_settings.json").read_text("utf-8"))
            self.assertEqual((default["width"], default["height"], default["fps"]), (1920, 1080, 24))
            inputs.update(finalResolution="4K", finalFPS="30")
            run(4, "--engine", "blender")
            custom = json.loads((project / "final_work/1-2/work/render_settings.json").read_text("utf-8"))
            self.assertEqual(custom["engine"], "blender")
            self.assertIn("**final** (Blender)", (project / "final_work/1-2/work/plan.md").read_text("utf-8"))
            self.assertEqual((custom["width"], custom["height"], custom["fps"]), (3840, 2160, 30))
            self.assertEqual(custom["look"], "AgX - Very Low Contrast")
            self.assertTrue((project / "final_work/1-2/work/plan.md").is_file())
            inputs["finalFolder"] = "../iteration/1"
            self.assertIn("--final debe tener la forma", run(5, expect_error=True))


if __name__ == "__main__":
    unittest.main()
