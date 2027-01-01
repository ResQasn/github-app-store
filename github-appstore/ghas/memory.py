"""进程内缓存的内存上限。

为什么要有这个模块：
    v1.2.3 之前几处缓存是「只增不减」的 —— 头像字节、QPixmap、API JSON 各自一个
    普通 dict，敲几次搜索、开几个详情页，RSS 就从 210 MB 爬到 350 MB 且不回落。
    这里给三类热数据统一封顶，超了按 LRU 淘汰最旧的，而不是整表清空（清空会让
    下一次搜索重新拉一遍图，界面又开始闪空白）。

三类数据各管各的上限：
    BytesLRU    按总字节封顶（图片二进制，16 MB）
    PixmapLRU   按条数封顶（已解码的圆角头像，120 张 ≈ 4 MB 显存/内存）
    DictLRU     按条数封顶（API 响应 JSON，80 条）
"""

from __future__ import annotations

import gc
from collections import OrderedDict
from typing import Any, Callable


class BytesLRU:
    """按字节总量封顶的 LRU，值必须是 bytes。"""

    def __init__(self, limit: int = 16 * 1024 * 1024):
        self.limit = limit
        self._data: OrderedDict[str, bytes] = OrderedDict()
        self._bytes = 0

    def get(self, key: str) -> bytes | None:
        value = self._data.get(key)
        if value is None:
            return None
        self._data.move_to_end(key)
        return value

    def put(self, key: str, value: bytes) -> None:
        old = self._data.pop(key, None)
        if old is not None:
            self._bytes -= len(old)
        self._data[key] = value
        self._bytes += len(value)
        while self._bytes > self.limit and len(self._data) > 1:
            _, dropped = self._data.popitem(last=False)
            self._bytes -= len(dropped)

    def clear(self) -> None:
        self._data.clear()
        self._bytes = 0

    def shrink(self, keep: int) -> None:
        """只保留最近 keep 条（空闲整理时用）。"""
        while len(self._data) > keep:
            _, dropped = self._data.popitem(last=False)
            self._bytes -= len(dropped)

    def __len__(self) -> int:
        return len(self._data)

    def __contains__(self, key: str) -> bool:
        return key in self._data


class PixmapLRU:
    """按条数封顶的 LRU，值通常是 QPixmap（按 keep 条数估算内存）。"""

    def __init__(self, limit: int = 120, on_drop: Callable[[Any], None] | None = None):
        self.limit = limit
        self._data: OrderedDict[str, Any] = OrderedDict()
        self._on_drop = on_drop

    def get(self, key: str) -> Any | None:
        value = self._data.get(key)
        if value is None:
            return None
        self._data.move_to_end(key)
        return value

    def put(self, key: str, value: Any) -> None:
        self._data[key] = value
        self._data.move_to_end(key)
        while len(self._data) > self.limit:
            self._data.popitem(last=False)

    def clear(self) -> None:
        self._data.clear()

    def shrink(self, keep: int) -> None:
        while len(self._data) > keep:
            self._data.popitem(last=False)

    def __len__(self) -> int:
        return len(self._data)

    def __contains__(self, key: str) -> bool:
        return key in self._data


class DictLRU:
    """按条数封顶的 LRU（API JSON 之类）。"""

    def __init__(self, limit: int = 80):
        self.limit = limit
        self._data: OrderedDict[str, Any] = OrderedDict()

    def get(self, key):
        value = self._data.get(key)
        if value is not None:
            self._data.move_to_end(key)
        return value

    def put(self, key, value) -> None:
        self._data[key] = value
        self._data.move_to_end(key)
        while len(self._data) > self.limit:
            self._data.popitem(last=False)

    def pop(self, key, default=None):
        return self._data.pop(key, default)

    def items(self):
        return self._data.items()

    def clear(self) -> None:
        self._data.clear()

    def __len__(self) -> int:
        return len(self._data)

    def __contains__(self, key) -> bool:
        return key in self._data


def release_memory() -> int:
    """空闲时回收：跑一次 gc，返回回收前后 RSS 差值（MB，拿不到就返回 0）。"""
    before = current_rss_mb()
    gc.collect()
    after = current_rss_mb()
    return max(0, before - after) if before and after else 0


def current_rss_mb() -> int:
    """当前进程常驻内存（Linux 读 /proc，Windows 用 ctypes 读工作集）。"""
    try:
        if hasattr(__import__("os"), "getpid"):
            pass
        import os
        import sys

        if sys.platform.startswith("win"):
            import ctypes
            from ctypes import wintypes

            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            counters = PROCESS_MEMORY_COUNTERS()
            counters.cb = ctypes.sizeof(counters)
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ok = ctypes.windll.psapi.GetProcessMemoryInfo(
                handle, ctypes.byref(counters), counters.cb
            )
            if ok:
                return int(counters.WorkingSetSize // (1024 * 1024))
            return 0
        with open(f"/proc/{os.getpid()}/status", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS"):
                    return int(line.split()[1]) // 1024
    except Exception:  # noqa: BLE001
        return 0
    return 0


__all__ = ["BytesLRU", "PixmapLRU", "DictLRU", "current_rss_mb", "release_memory"]
