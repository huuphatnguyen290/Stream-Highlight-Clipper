from threading import Event, Thread
from types import TracebackType
from typing import Any


class ChildMemory:
    """Sample combined native child-process RSS while a group of encodes runs."""

    def __init__(self) -> None:
        self.stop = Event()
        self.worker: Thread | None = None
        self.peak_bytes: int | None = None

    def sample(self, root: Any, ignored: tuple[type[BaseException], ...]) -> None:
        while not self.stop.is_set():
            resident = 0
            for process in root.children(recursive=True):
                try:
                    resident += process.memory_info().rss
                except ignored:
                    continue
            self.peak_bytes = max(self.peak_bytes or 0, resident)
            self.stop.wait(.01)

    def __enter__(self) -> "ChildMemory":
        try:
            import psutil
        except ImportError:
            return self
        self.worker = Thread(target=self.sample, args=(psutil.Process(), (psutil.NoSuchProcess, psutil.AccessDenied)),
                             daemon=True)
        self.worker.start()
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None,
                 trace: TracebackType | None) -> None:
        self.stop.set()
        if self.worker:
            self.worker.join()
