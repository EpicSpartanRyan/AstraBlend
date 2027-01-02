"""Cancelación de un render y sus procesos descendientes en Windows."""
import ctypes
from ctypes import wintypes
from threading import Lock


kernel = ctypes.WinDLL("kernel32", use_last_error=True)
kernel.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
kernel.CreateJobObjectW.restype = wintypes.HANDLE
kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
kernel.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
kernel.CloseHandle.argtypes = (wintypes.HANDLE,)


class RenderControl:
    """Un Job Object anónimo por aprobación. Nunca busca procesos por nombre."""

    def __init__(self):
        self._lock = Lock()
        self._handle = None
        self.finished = False
        self.cancelled = False

    def attach(self, process):
        # El worker espera nuestra señal en stdin antes de abrir el agente.
        with self._lock:
            try:
                if self.cancelled:
                    return
                self._handle = kernel.CreateJobObjectW(None, None)
                if not self._handle or not kernel.AssignProcessToJobObject(self._handle, int(process._handle)):
                    raise ctypes.WinError(ctypes.get_last_error())
                process.stdin.write("1")
            finally:
                process.stdin.close()

    def cancel(self):
        with self._lock:
            if self.finished or self.cancelled:
                return False
            if self._handle and not kernel.TerminateJobObject(self._handle, 1):
                raise ctypes.WinError(ctypes.get_last_error())
            self.cancelled = True
            return True

    def finish(self):
        with self._lock:
            self.finished = True
            if self._handle:
                kernel.CloseHandle(self._handle)
                self._handle = None
