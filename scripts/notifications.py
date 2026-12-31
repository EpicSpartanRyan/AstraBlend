"""Aviso nativo de Windows. Un fallo de audio no afecta a la entrega."""
import os
import winsound


def chime():
    if os.getenv("ASTRA_NO_CODEX") or os.getenv("ASTRA_SILENT"):
        return
    try:
        winsound.MessageBeep(winsound.MB_ICONASTERISK)
    except (OSError, RuntimeError):
        pass


if __name__ == "__main__":
    chime()
