"""Eventos del estudio sin credenciales ni llamadas reales a un modelo."""
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from activity import parse_line
import agent_flow


class ActivityTest(unittest.TestCase):
    def test_codex_messages_and_tool_output(self):
        def parse(item):
            return parse_line(json.dumps({"type": "item.completed", "item": item}))

        self.assertEqual(parse({"type": "agent_message", "text": "ASTRA: Modelando el portal\nOtro texto"}),
                         (["Modelando el portal"], ""))
        self.assertEqual(parse({"type": "file_change", "changes": [{"path": "work/portal.osl"}]}),
                         (["Escribiendo el shader portal.osl"], ""))
        for kind in ("command_execution", "reasoning", "mcp_tool_call"):
            self.assertEqual(parse({"type": kind, "text": "ASTRA: texto no público",
                                    "aggregated_output": "ASTRA: salida de comando"}), ([], ""))

    def test_claude_text_tools_and_private_blocks(self):
        blocks = [
            {"type": "thinking", "thinking": "ASTRA: ignorar"},
            {"type": "text", "text": "ASTRA: Ajustando el rig del personaje"},
            {"type": "tool_use", "name": "Bash", "input": {"command": "python scripts/color_grade.py data"}},
        ]
        raw = json.dumps({"type": "assistant", "message": {"content": blocks}})
        self.assertEqual(parse_line(raw), (["Ajustando el rig del personaje", "Procesando el color del vídeo"], ""))
        self.assertEqual(parse_line(json.dumps({"type": "user", "message": {"content": blocks}})), ([], ""))

    def test_error_and_progress_channels(self):
        self.assertEqual(parse_line("ASTRA: Comprobando la escena"), (["Comprobando la escena"], ""))
        self.assertEqual(parse_line('{"type":"turn.failed","error":{"message":"Fallo del CLI"}}'),
                         ([], "Fallo del CLI"))
        self.assertEqual(parse_line('{"type":"result","is_error":true,"result":"Fallo"}'), ([], "Fallo"))
        for invalid in ('{"type":', '{"type":"item.started","item":42}', '{"type":"assistant"}'):
            self.assertEqual(parse_line(invalid), ([], ""))

    def test_studio_streaming_profiles(self):
        with patch.dict(os.environ, ASTRA_STUDIO="2"), \
                patch.object(agent_flow, "resolve_cli", return_value=("fake.exe", None)), \
                patch.object(agent_flow.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as cli:
            for model, flag in (("6.3 astra", "--json"), ("opus 5.5", "stream-json")):
                agent_flow.invoke_agent(agent_flow.ROOT / "iteration/2", SimpleNamespace(model=model, dry_run=False))
                self.assertIn(flag, cli.call_args.args[0])
                self.assertIn("ASTRA: ", cli.call_args.kwargs["input"])


if __name__ == "__main__":
    unittest.main()
