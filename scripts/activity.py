"""Mensajes públicos de actividad de los dos perfiles del estudio."""
import json
import re
from pathlib import PureWindowsPath

PREFIX = "ASTRA: "
INSTRUCTIONS = (
    "\nEl estudio muestra tu actividad en directo. Al iniciar cada acción importante, "
    "antes de usar herramientas, envía un mensaje público independiente de una línea "
    "con el prefijo exacto 'ASTRA: ' seguido de verbo en gerundio y objeto concreto en español. "
    "Usa 3 a 12 palabras. Por ejemplo, 'ASTRA: Modelando el portal de piedra' o "
    "'ASTRA: Ajustando el rig de las alas'. Describe solo lo que vas a ejecutar ahora. "
    "Incluye las correcciones relevantes. No anticipes el plan, no repitas avisos por cada comando "
    "y no incluyas rutas, código ni datos privados. Reserva el resumen para el final."
)


def announce(text):
    print(PREFIX + text, flush=True)


def notes(text):
    if isinstance(text, str):
        for line in text.splitlines():
            if line.strip().startswith(PREFIX):
                note = line.strip().removeprefix(PREFIX).strip()
                if note:
                    yield note if len(note) <= 120 else note[:117] + "…"


def tool_note(name, params):
    """Solo acciones identificables, sin imprimir comandos ni argumentos del agente."""
    if not isinstance(params, dict) or not isinstance(name, str):
        return
    if name in {"Write", "Edit", "MultiEdit", "file_change"}:
        filename = PureWindowsPath(str(params.get("file_path") or "")).name
        if filename.lower().endswith((".osl", ".glsl", ".frag", ".vert", ".wgsl")):
            yield f"Escribiendo el shader {filename[:60]}"
        elif filename.lower().endswith(".py"):
            yield f"Actualizando el script {filename[:60]}"
    elif name in {"Bash", "PowerShell", "command_execution"}:
        command = str(params.get("command") or "")
        script = re.match(r'''^\s*(?:&\s+)?["']?(?:[^"']*[\\/])?python(?:3|\.exe)?["']?\s+["']?(?:scripts[\\/])?(color_grade|generate_audio)\.py\b''', command, re.I)
        if script:
            yield {"color_grade": "Procesando el color del vídeo",
                   "generate_audio": "Generando audio local"}[script[1].lower()]


def event_notes(event):
    kind = event.get("type")
    if kind == "assistant" and isinstance(event.get("message"), dict):  # Claude Code
        for block in event["message"].get("content") or ():
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                yield from notes(block.get("text"))
            elif block.get("type") == "tool_use":
                yield from tool_note(block.get("name"), block.get("input") or {})
    elif kind in {"item.started", "item.completed"}:  # Codex
        item = event.get("item")
        if not isinstance(item, dict):
            return
        tool = item.get("type")
        if tool == "agent_message" and kind == "item.completed":
            yield from notes(item.get("text"))
        elif tool == "file_change" and kind == "item.completed" and item.get("status") != "failed":
            for change in item.get("changes") or ():
                if isinstance(change, dict) and change.get("kind") != "delete":
                    yield from tool_note(tool, {"file_path": change.get("path")})
        elif kind == "item.started":
            yield from tool_note(tool, item)


def parse_line(line):
    """Separa los avisos visibles del diagnóstico de error sin reenviar el JSON del CLI."""
    if line.startswith(PREFIX):
        return list(notes(line)), ""
    if not line.startswith("{"):
        return [], "" if line.startswith(("Perfil ", "Plan Nebula:")) else line[-350:]
    try:
        event = json.loads(line)
        kind = event.get("type")
        if kind in {"turn.failed", "error"}:
            error = event.get("error")
            message = error.get("message") if isinstance(error, dict) else error
            return [], str(message or event.get("message") or "")[:350]
        if kind == "result" and event.get("is_error"):
            return [], str(event.get("result") or "El agente devolvió un error.")[:350]
        return list(event_notes(event)), ""
    except (ValueError, AttributeError, TypeError):
        # Un evento incompleto o de otro formato no debe detener la producción.
        return [], ""
