"""Background threads: dataset scan and pipeline run."""
from __future__ import annotations

import threading
import traceback

from PySide6.QtCore import QThread, Signal

from ..core.config import PipelineConfig
from ..core.dataset import detect_folder_structure, peek_recording


class ScanWorker(QThread):
    done = Signal(object)       # {'structure': ..., 'peek': dict | None}
    failed = Signal(str)

    def __init__(self, path: str, parent=None):
        super().__init__(parent)
        self._path = path

    def run(self) -> None:
        try:
            structure = detect_folder_structure(self._path)
            peek = None
            if structure["subjects"]:
                first = structure["file_map"][structure["subjects"][0]][0]["file_path"]
                try:
                    peek = peek_recording(first)
                except Exception:  # noqa: BLE001 - MNE may be missing; the summary is optional
                    peek = None
            self.done.emit({"structure": structure, "peek": peek})
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))


class AuditWorker(QThread):
    """Channel check (common healthy channels) on the selected recordings, off the GUI thread."""
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(int, int)

    def __init__(self, units, check_signal: bool, parent=None):
        super().__init__(parent)
        self._units, self._check_signal = units, check_signal
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        try:
            from ..core.channels import audit_channels
            self.done.emit(audit_channels(self._units, self._check_signal, self.progress.emit, self._cancel))
        except Exception as e:  # noqa: BLE001
            self.failed.emit(f"{type(e).__name__}: {e}")


class RunWorker(QThread):
    event = Signal(object)      # forwarded runner events (dicts)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, cfg: PipelineConfig, parent=None):
        super().__init__(parent)
        self._cfg = cfg
        self._runner = None
        self._cancel_early = False

    def cancel(self) -> None:
        self._cancel_early = True
        if self._runner is not None:
            self._runner.cancel()

    def run(self) -> None:
        try:
            # Heavy imports (numpy / pandas / scipy / networkx) happen here, in the worker thread,
            # so clicking Start never freezes the window.
            from ..core.runner import PipelineRunner
            self._runner = PipelineRunner(self._cfg, self.event.emit)
            if self._cancel_early:
                self._runner.cancel()
            self.finished_ok.emit(self._runner.run())
        except Exception as e:  # noqa: BLE001
            self.failed.emit(f"{e}\n\n{traceback.format_exc()}")
