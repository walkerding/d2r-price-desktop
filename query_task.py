"""One cooperative Qt task for all desktop market queries."""
from __future__ import annotations

from collections.abc import Callable
from threading import Event
from time import monotonic
import traceback

from PySide6.QtCore import QObject, QThread, Signal


class QueryTask(QThread):
    progress = Signal(str)
    notice = Signal(object)
    partial = Signal(object)
    completed = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, runner: Callable, settings, *, slug: str = "", batched: bool = False):
        super().__init__()
        self.runner = runner
        self.settings = settings
        self.slug = slug
        self.batched = batched
        self.elapsed_seconds = 0.0
        # Qt clears its interruption flag on exit and ignores it before start.
        self._cancel = Event()

    def cancel(self) -> None:
        self._cancel.set()
        self.requestInterruption()

    def cancellation_requested(self) -> bool:
        return self._cancel.is_set() or self.isInterruptionRequested()

    def run(self) -> None:
        start = monotonic()
        try:
            if self.cancellation_requested():
                self.cancelled.emit()
                return
            args = (self.slug, self.settings) if self.slug else (self.settings,)
            callbacks = {}
            if self.batched:
                callbacks.update(partial_callback=self.partial.emit, notice_callback=self.notice.emit)
            result = self.runner(*args, progress=self.progress.emit,
                                 cancelled=self.cancellation_requested, **callbacks)
            if not isinstance(result, dict):
                raise TypeError("查询没有返回结果字典")
            if self.cancellation_requested():
                result = dict(result, cancelled=True, verification_required=False)
            self.completed.emit(result)
        except Exception:
            if self.cancellation_requested():
                self.cancelled.emit()
            else:
                self.failed.emit(traceback.format_exc())
        finally:
            self.elapsed_seconds = monotonic() - start


class QueryController(QObject):
    """GUI-thread owner of the single active query, including queued callbacks."""

    progress = Signal(str)
    notice = Signal(object)
    partial = Signal(object)
    completed = Signal(object)
    failed = Signal(str)
    cancelled = Signal()
    stopped = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.active: QueryTask | None = None
        self.discarded = False
        self._terminal = False

    @property
    def busy(self):
        return self.active is not None

    def start(self, task: QueryTask):
        if self.busy:
            raise RuntimeError("上一项查询尚未结束")
        self.active = task
        self.discarded = self._terminal = False
        task.progress.connect(self._progress)
        task.partial.connect(self._partial)
        task.notice.connect(self._notice)
        task.completed.connect(self._completed)
        task.failed.connect(self._failed)
        task.cancelled.connect(self._cancelled)
        task.finished.connect(self._finished)
        try:
            task.start()
        except Exception:
            self._terminal = True
            self.failed.emit(traceback.format_exc())
            self.active = None
            self.stopped.emit()

    def cancel(self, *, discard=False):
        if not self.busy:
            return False
        self.discarded |= discard
        if self._terminal or self.active.cancellation_requested():
            return False
        self.active.cancel()
        return True

    def _accept(self):
        return (self.busy and self.sender() is self.active and not self.discarded
                and not self._terminal and not self.active.cancellation_requested())

    def _progress(self, text):
        if self._accept():
            self.progress.emit(text)

    def _partial(self, result):
        if self._accept():
            self.partial.emit(result)

    def _notice(self, info):
        if self._accept():
            self.notice.emit(info)

    def _completed(self, result):
        if self.sender() is not self.active or self.discarded:
            return
        self._terminal = True
        if self.active.cancellation_requested() and not result.get("cancelled"):
            self.cancelled.emit()
        else:
            self.completed.emit(result)

    def _failed(self, details):
        if self._accept():
            self._terminal = True
            self.failed.emit(details)

    def _cancelled(self):
        if self.sender() is self.active and not self.discarded:
            self._terminal = True
            self.cancelled.emit()

    def _finished(self):
        if self.sender() is not self.active:
            return
        if not self.discarded and not self._terminal:
            self.cancelled.emit()
        self.active = None
        self.stopped.emit()
