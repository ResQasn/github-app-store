"""后台任务：把阻塞调用（网络、磁盘）丢到线程池，结果回到主线程。"""

from __future__ import annotations

import traceback
from typing import Any, Callable

from PyQt5.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal


class _Task(QRunnable):
    def __init__(self, fn: Callable[[], Any], token: int, host: "Background"):
        super().__init__()
        self.setAutoDelete(True)
        self._fn = fn
        self._token = token
        self._host = host

    def run(self) -> None:  # pragma: no cover - 在工作线程中执行
        try:
            result = self._fn()
        except BaseException as exc:  # noqa: BLE001 - 任何异常都要回主线程
            traceback.print_exc()
            try:
                self._host.sig_done.emit(self._token, exc, False)
            except RuntimeError:  # 窗口已销毁
                return
        else:
            try:
                self._host.sig_done.emit(self._token, result, True)
            except RuntimeError:  # 窗口已销毁
                return


class Background(QObject):
    """主线程调度器。

    用法::

        bg.submit(lambda: api.search("stars:>1000"), on_ok=self.fill, on_err=self.toast)
    """

    sig_done = pyqtSignal(int, object, bool)

    def __init__(self, parent: QObject | None = None, threads: int = 8):
        super().__init__(parent)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(max(2, threads))
        self._callbacks: dict[int, tuple[Callable | None, Callable | None]] = {}
        self._counter = 0
        self.sig_done.connect(self._dispatch)

    def submit(
        self,
        fn: Callable[[], Any],
        on_ok: Callable[[Any], None] | None = None,
        on_err: Callable[[BaseException], None] | None = None,
    ) -> int:
        self._counter += 1
        token = self._counter
        self._callbacks[token] = (on_ok, on_err)
        self.pool.start(_Task(fn, token, self))
        return token

    def _dispatch(self, token: int, payload: object, ok: bool) -> None:
        callbacks = self._callbacks.pop(token, (None, None))
        handler = callbacks[0] if ok else callbacks[1]
        if handler is None:
            return
        try:
            handler(payload)
        except Exception:  # noqa: BLE001
            traceback.print_exc()

    def join(self, timeout_ms: int = 3000) -> None:
        self.pool.waitForDone(timeout_ms)


_shared: Background | None = None


def shared() -> Background:
    """全局共享实例（主线程创建）。"""
    global _shared
    if _shared is None:
        _shared = Background()
    return _shared
