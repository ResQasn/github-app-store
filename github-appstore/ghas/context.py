"""全局运行时上下文：一个进程一份 api / 目录 / 翻译 / 下载队列 / 配置 / 线程池。"""

from __future__ import annotations

from typing import Any


class Context:
    def __init__(self, settings: Any):
        from .api import GitHubAPI
        from .catalog import Arrivals, Catalog
        from .config import InstallStore
        from .downloader import DownloadManager
        from .tasks import Background

        self.settings = settings
        self.api = GitHubAPI(settings)
        self.store = InstallStore()
        self.bg = Background()
        self.downloads = DownloadManager(settings, self.store)
        self.catalog = Catalog()
        self.arrivals = Arrivals(self.catalog)
        self._translator = None  # translate 模块 import 就要 350 ms，用到才建
        self.window: Any = None  # 主窗口，供 toast / 主题切换回调

    # ------------------------------------------------------------------
    @property
    def translator(self):
        if self._translator is None:
            from .translate import Translator

            self._translator = Translator(self.settings)
        return self._translator

    # ------------------------------------------------------------------
    def apply_settings(self, settings: Any) -> None:
        self.settings = settings
        settings.save()
        self.api.configure(settings)
        self.api.clear_cache()
        self.downloads.apply_settings(settings)
        if self._translator is not None:
            self._translator.settings = settings

    # ------------------------------------------------------------------
    def translated(self, text: str) -> str:
        """同步读缓存里的译文（没有则返回原文）。"""
        key_text = (text or "").strip()
        if not key_text:
            return ""
        from .translate import _digest

        try:
            hit = self.translator._cache.get(_digest(key_text, self.translator.salt()))
        except Exception:  # noqa: BLE001
            hit = None
        return hit or text


_context: Context | None = None


def ctx() -> Context:
    global _context
    if _context is None:
        from .config import Settings

        _context = Context(Settings.load())
    return _context
