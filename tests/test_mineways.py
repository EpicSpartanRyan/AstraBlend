"""Pruebas sin red del instalador independiente de Mineways en PowerShell."""
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
import zipfile

SETUP = Path(__file__).resolve().parents[1] / "scripts/initial_setup.ps1"
EXE = b"Mineways x64 de prueba"


class MinewaysTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Mineways & prueba ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.exe = self.root / "tools/mineways/Mineways.exe"
        (self.root / "scripts").mkdir()
        # Fijar el hash del archivo de prueba exclusivamente en la copia temporal.
        script = re.sub(r'\$sha256 = "[A-F0-9]{64}"', f'$sha256 = "{hashlib.sha256(EXE).hexdigest()}"',
                        SETUP.read_text(encoding="utf-8"))
        (self.root / "scripts/initial_setup.ps1").write_text(script, encoding="utf-8")

    def package(self, name, data):
        with zipfile.ZipFile(self.root / name, "w") as archive:
            archive.writestr("mineways/for_old_machines_Mineways32.exe", b"32")
            archive.writestr("mineways/Mineways.exe", data)

    def install(self, expect_error=False):
        command = r"""
            $ErrorActionPreference = "Stop"
            function Invoke-WebRequest([switch]$UseBasicParsing, [uri]$Uri, $OutFile, $TimeoutSec) {
                Copy-Item -LiteralPath ([IO.Path]::GetFileName($Uri.AbsolutePath)) -Destination $OutFile
            }
            function Invoke-UnexpectedSetup { throw "Se ejecuto el setup general" }
            Set-Alias -Name uv.exe -Value Invoke-UnexpectedSetup
            & .\scripts\initial_setup.ps1 -MinewaysOnly
        """
        result = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                 "-Command", command], cwd=self.root, capture_output=True, timeout=30)
        self.assertEqual(result.returncode != 0, expect_error, result.stdout + result.stderr)
        self.assertFalse((self.root / ".venv").exists())
        return result.stdout + result.stderr

    def test_install_and_reuse_offline(self):
        self.package("mineways_min.zip", EXE)
        self.install()
        self.assertEqual(self.exe.read_bytes(), EXE)
        (self.root / "mineways_min.zip").unlink()
        self.install()
        self.assertEqual(list(self.exe.parent.iterdir()), [self.exe])

    def test_pinned_fallback_and_integrity(self):
        self.package("mineways_min.zip", b"otra version")
        self.package("minewaysV1403.zip", b"corrupto")
        self.assertIn(b"SHA-256", self.install(expect_error=True))
        self.assertEqual(list(self.exe.parent.iterdir()), [])
        self.package("minewaysV1403.zip", EXE)
        self.install()
        self.assertEqual(self.exe.read_bytes(), EXE)

    def test_preserve_existing_executable(self):
        self.exe.parent.mkdir(parents=True)
        self.exe.write_bytes(b"instalacion manual")
        self.package("mineways_min.zip", EXE)
        self.assertIn(b"sin cambios", self.install(expect_error=True))
        self.assertEqual(self.exe.read_bytes(), b"instalacion manual")
