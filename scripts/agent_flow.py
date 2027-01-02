"""Planificación local de las tareas 3–5 y lanzamiento de un único agente."""
import os
import shutil
import subprocess
from contextlib import closing
from pathlib import Path

if __package__:
    from .baku_scene import session_env
else:
    from baku_scene import session_env

ROOT = Path(__file__).resolve().parents[1]
STAGES = {
    "historia": ("Astra", (), "Extraer del guion los beats, personajes y duración."),
    "storyboard": ("Astra", ("historia",), "Cruzar viñetas y beats. Fijar encuadres, timing y efectos."),
    "modelos": ("Blockbench", ("storyboard",), "Inventariar assets y crear solo los GLB faltantes."),
    "iteracion": ("Rust", ("modelos",), "Animar, limpiar y publicar GLB, preview y notas. Esperar aprobación."),
    "stills": ("Baku", ("iteracion",), "Refinar animación, cámara y efectos del GLB. Revisar el movimiento y corregir stills pequeños."),
    "final": ("Baku", ("stills",), "Tras aprobar stills, congelar la escena refinada y renderizar en Cycles con color plano y el formato elegido."),
    "color": ("Python", ("final",), "Evaluar la hoja antes/después y aplicar el grade al render aprobado."),
    "audio": ("Python", ("final",), "Generar y sincronizar audio local con la imagen aprobada."),
    "postfx": ("Python", ("color", "audio"), "Mezclar y verificar vídeo y audio del MP4 exportado."),
}


class StageRegistry:
    """Nebula resuelve pasos de Astra. Los binarios se usan solo en la ejecución."""
    def resolve(self, engine):
        if engine not in {"Astra", "Blockbench", "Rust", "Baku", "Blender", "Python"}:
            raise ValueError(f"Herramienta desconocida: {engine}")
        return engine


def resolve_plan(goal, work, final_engine="Baku"):
    try:
        from planner import Operations
    except ImportError as exc:
        raise SystemExit(f"Falta wrong-planner. Ejecuta Initial setup. {exc}") from exc

    # El esquema de nuevos productores MCP solo admite motores 3D nativos.
    # Registramos el flujo lógico como estado de sesión y pedimos solo el orden.
    with closing(Operations(work, max_workers=1, max_idle_per_engine=0)) as planner:
        planner.registry = StageRegistry()
        definitions, _, _ = planner.product_state
        for name, (engine, needs, _) in STAGES.items():
            if name in {"stills", "final"}:
                engine = final_engine
            definitions[name] = {"engine": engine, "script": " ".join("${" + dep + "}" for dep in needs)}
        result = planner.execute_request("achieve", {"goals": [goal], "plan_only": True})
        return result["plan"]


def agent_options(parser):
    parser.add_argument("--model", default="6.3 astra", choices=["6.3 astra", "opus 5.5"])
    parser.add_argument("--dry-run", action="store_true", default=bool(os.getenv("ASTRA_NO_CODEX")))
    return parser.parse_args()


def new_run(base, folders, prefix=""):
    base.mkdir(parents=True, exist_ok=True)
    numbers = [int(p.name[len(prefix):]) for p in base.iterdir()
               if p.name.startswith(prefix) and p.name[len(prefix):].isdigit()]
    run = base / f"{prefix}{max(numbers, default=0) + 1}"
    if number := os.getenv("ASTRA_STUDIO"):
        if not number.startswith(prefix) or not number[len(prefix):].isdigit():
            raise ValueError("Identificador de estudio inválido")
        run = base / number
    run.mkdir()  # No reutilizar la carpeta si otra corrida se adelantó.
    for name in ("work", *folders):
        (run / name).mkdir()
    return run


def progress(message):
    if os.getenv("ASTRA_STUDIO"):
        from activity import announce
        announce(message)


def write_plan(run, goal, args, brief, previous=None):
    if os.getenv("ASTRA_STUDIO"):
        details = (ROOT / "instrucciones.txt").read_text(encoding="utf-8")
        if details:
            brief += "\n## Detalles del usuario\n" + details + "\n"
        brief += ("\nUsa solo las entradas de esta copia. No busques ni recicles otros intentos. "
                  "Mantén los antecedentes en solo lectura. Guarda todo el trabajo en la carpeta "
                  "de esta corrida, salvo modelos nuevos de Fast iterate en assets/.\n")
        brief += {
            "iteracion": "Publica preview.mp4 en H.264.\n",
            "final": ("En esta primera fase guarda los stills de juicio en la raíz de stills/ "
                      "como PNG o JPG. DETENTE y termina el proceso para que el usuario los "
                      "revise en la GUI. No renderices hasta recibir la aprobación explícita.\n"),
            "postfx": "Entrega export/final.mp4 en H.264 con audio AAC.\n",
        }[goal]
    progress("Organizando los pasos de la etapa con Nebula")
    plan = resolve_plan(goal, run / "work", getattr(args, "engine", "baku").capitalize())
    path = run / "work" / "plan.md"
    relative = run.relative_to(ROOT).as_posix()
    lines = [f"# Nebula · {relative}", "", f"Objetivo de esta corrida **{goal}**",
             f"Perfil **{args.model}**", ""]
    if args.dry_run:
        lines.extend(["Ensayo en seco. No acredita entregas ni aprobaciones.", ""])
    if previous:
        parent_plan = previous / "work" / "plan.md"
        source = parent_plan if parent_plan.is_file() else previous
        lines.extend([f"Antecedente en `{source.relative_to(ROOT).as_posix()}`", ""])
    active = {
        "iteracion": {"historia", "storyboard", "modelos", "iteracion"},
        "final": {"stills", "final"},
        "postfx": {"color", "audio", "postfx"},
    }[goal]
    for step in plan:
        name = step["goal"]
        if name in active:
            lines.append(f"- **{name}** ({step['engine']}) · {STAGES[name][2]}")
        else:
            lines.append(f"- **{name}** (antecedente, solo lectura)")
    lines.extend(["", "## Entradas, entregas y restricciones de esta corrida", "", brief.strip(), ""])
    path.write_text("\n".join(lines), encoding="utf-8")
    (run / "brief.md").write_text(
        f"Lee AGENTS.md y sigue el plan `{relative}/work/plan.md`. "
        f"Las salidas se escriben dentro de `{relative}/`.\n\n{brief}", encoding="utf-8")
    progress("Plan de Nebula preparado")
    print(f"Plan Nebula: {path}", flush=True)


def resolve_cli(cli):
    """Resuelve el ejecutable y el entorno privado del proceso que lo ejecutará."""
    exe = shutil.which(cli)
    if exe:
        return exe, None
    if cli != "codex2":
        raise SystemExit(f"No se encontró {cli} en PATH. Revisa el perfil de la tarea.")

    # Con -NoProfile, la función de PowerShell codex2 no está disponible.
    # Reproduce su selección de cuenta sin modificar el entorno de VS Code.
    exe = shutil.which("codex")
    if not exe and (local := os.getenv("LOCALAPPDATA")):
        installed = Path(local) / "Programs" / "OpenAI" / "Codex" / "bin" / "codex.exe"
        if installed.is_file():
            exe = str(installed)
    if not exe:
        raise SystemExit("No se encontró codex2 ni codex.exe. Instala Codex o añade su directorio al PATH de VS Code.")
    return exe, {**os.environ, "CODEX_HOME": str(Path.home() / ".codex2")}


def invoke_agent(run, args, *, phase_note=""):
    if args.dry_run:
        print("Ensayo en seco. Sin agente.")
        return
    claude = args.model == "opus 5.5"
    cli = "claude" if claude else "codex2"
    exe, env = resolve_cli(cli)
    command = [exe, "-p"] if claude else [exe, "exec", "--sandbox", "workspace-write"]
    model = os.getenv(f"ASTRA_{cli.upper()}_MODEL")
    if not claude and not model:
        model = os.getenv("ASTRA_CODEX_MODEL")
    if model:
        command.extend(["--model", model])
    studio = bool(os.getenv("ASTRA_STUDIO"))
    if studio:
        command.extend(["--output-format", "stream-json", "--verbose"] if claude
                       else ["--skip-git-repo-check", "--json"])
    if not claude:
        command.append("-")
    root = run.parents[1]
    relative = run.relative_to(root).as_posix()
    prompt = (f"Lee AGENTS.md, {relative}/work/plan.md y {relative}/brief.md. "
              "Ejecuta solo los pasos activos de esta corrida en el orden del plan. "
              "Respeta las aprobaciones. Un solo agente, sin subagentes.")
    if run.parent.name == "final_work":
        if args.engine == "baku":
            env = {**(env or os.environ), **session_env()}
            env["PATH"] = str(root / "tools/baku/bin") + os.pathsep + env.get("PATH", "")
            prompt += f" Usa ba --session {env['BAKU_SESSION']} con el BAKU_RUNTIME_DIR heredado."
        prompt += (f" Usa {args.engine.capitalize()} y respeta work/render_settings.json. "
                   "Reserva el grading para PostFX.")
        prompt += phase_note or " Refina la animación conservando el montaje aprobado."
    if studio:
        from activity import INSTRUCTIONS
        prompt += INSTRUCTIONS
        progress(f"Iniciando el agente con el perfil {args.model}")
    launcher = f"{exe} · CODEX_HOME={env['CODEX_HOME']}" if env and not claude and env.get("CODEX_HOME") else exe
    print(f"Perfil {args.model} con {launcher} ({model or 'modelo configurado en el CLI'})", flush=True)
    result = subprocess.run(command, input=prompt, encoding="utf-8", cwd=root, env=env)
    if result.returncode:
        raise SystemExit(result.returncode)


if __name__ == "__main__":
    print("Nebula:", " -> ".join(s["goal"] for s in resolve_plan("postfx", ROOT)))
