"""下载引擎：线程池 + 断点续传 + 并发控制。

设计原则：只负责把文件下载到用户目录，**绝不**自动运行下载到的可执行文件。
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from concurrent.futures import ThreadPoolExecutor

import requests
from PyQt5.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal

from .api import Asset, Release, Repo
from .config import InstalledApp, InstallStore, Settings
from .constants import APP_NAME, UPSTREAM, USER_AGENT, current_platform
from .update import accelerated_sources

_CHUNK = 128 * 1024
_SEG_MIN = 3 * 1024 * 1024      # 小于 3 MB 不值得开多连接
_MAX_SEGS = 6                   # 单文件最多 6 条连接


class _Cancelled(Exception):
    """用户暂停/取消：不算失败，也不换线路。"""


@dataclass
class DownloadJob:
    key: str
    repo: str
    display_name: str
    tag: str
    filename: str
    url: str
    dest: str
    total: int = 0
    received: int = 0
    state: str = "pending"      # pending / running / paused / done / error
    error: str = ""
    speed: float = 0.0
    avatar: str = ""
    description: str = ""
    digest: str = ""          # "sha256:<hex>"，GitHub 附件自带的校验值
    sources: list[tuple[str, str]] = field(default_factory=list)  # (线路名, 地址) 依次尝试
    source: str = ""          # 当前正在用的线路，界面上可以显示
    verify: str = ""          # "" 未校验 / ok 通过 / bad 不符
    created_at: float = field(default_factory=time.time)
    cancel: threading.Event = field(default_factory=threading.Event)
    samples: list[tuple[float, int]] = field(default_factory=list)

    @property
    def progress(self) -> int:
        if self.total <= 0:
            return 0
        return max(0, min(100, int(self.received * 100 / self.total)))

    @property
    def active(self) -> bool:
        return self.state in ("pending", "running", "paused", "checking")


class _DownloadTask(QRunnable):
    def __init__(self, job: DownloadJob, manager: "DownloadManager"):
        super().__init__()
        self.setAutoDelete(True)
        self.job = job
        self.manager = manager

    def run(self) -> None:  # pragma: no cover - 工作线程
        job = self.job
        manager = self.manager
        part = Path(job.dest + ".part")
        failures: list[str] = []
        try:
            part.parent.mkdir(parents=True, exist_ok=True)
            manager.sig_state.emit(job.key, "running", "")
            attempts = job.sources or [("直连", job.url)]
            for label, url in attempts:
                if job.cancel.is_set():
                    manager.sig_state.emit(job.key, "paused", "")
                    return
                job.source = label
                try:
                    written = self._stream_fast(job, manager, part, url)
                    break
                except _Cancelled:
                    manager.sig_state.emit(job.key, "paused", "")
                    return
                except Exception as exc:  # noqa: BLE001 - 换下一条线路继续
                    failures.append(f"{label}: {str(exc) or exc.__class__.__name__}")
                    continue
            else:
                hint = "；".join(failures[-3:]) or "没有可用线路"
                raise RuntimeError(f"下载失败，所有线路都不通（{hint}）")

            final = Path(job.dest)
            final.parent.mkdir(parents=True, exist_ok=True)
            os.replace(part, final)
            if final.suffix.lower() in (".appimage", ".run", ".sh"):
                try:
                    final.chmod(final.stat().st_mode | 0o111)
                except OSError:
                    pass
            if job.digest.lower().startswith("sha256:"):
                manager.sig_progress.emit(job.key, written, written or job.total, time.time())
                manager.sig_state.emit(job.key, "checking", "")
                expected = job.digest.split(":", 1)[1].strip().lower()
                actual = _sha256_file(final)
                job.verify = "ok" if actual == expected else "bad"
                manager.sig_verify.emit(job.key, job.verify)
            manager.sig_progress.emit(job.key, written, written or job.total, time.time())
            manager.sig_state.emit(job.key, "done", "")
        except Exception as exc:  # noqa: BLE001
            manager.sig_state.emit(job.key, "error", str(exc) or exc.__class__.__name__)

    # ---------------------------------------------------------------- 多连接加速
    def _probe(self, job, manager, url: str) -> tuple[int, bool]:
        """探一下文件多大、支不支持分段。"""
        headers = {"User-Agent": USER_AGENT, "Accept": "*/*", "Range": "bytes=0-0"}
        with requests.get(url, stream=True, headers=headers, timeout=(8, 25),
                          proxies=manager.proxies(), allow_redirects=True) as resp:
            if resp.status_code == 206:
                cr = resp.headers.get("Content-Range", "")
                total = int(cr.split("/")[-1]) if "/" in cr else 0
                return total, total > 0
            total = int(resp.headers.get("Content-Length") or 0)
            return total, False

    def _stream_fast(self, job, manager, part: Path, url: str) -> int:
        """先试多连接分段下载；不行就退回单连接（逻辑完全沿用 _stream）。"""
        try:
            total, ranged = self._probe(job, manager, url)
        except Exception:
            return self._stream(job, manager, part, url)
        if not ranged or total < _SEG_MIN:
            return self._stream(job, manager, part, url)

        segs = min(_MAX_SEGS, max(2, total // _SEG_MIN))
        step = total // segs
        bounds = []
        for i in range(segs):
            start = i * step
            end = total - 1 if i == segs - 1 else start + step - 1
            bounds.append((start, end))

        pieces = [Path(str(part) + f".p{i}") for i in range(segs)]
        lock = threading.Lock()
        counts = []
        for pc in pieces:
            counts.append(pc.stat().st_size if pc.exists() else 0)
        if any(c > bound[1] - bound[0] + 1 for c, bound in zip(counts, bounds)):
            # 分片大小对不上（文件变了），全部重来
            for pc in pieces:
                pc.unlink(missing_ok=True)
            counts = [0] * segs
        job.total = total
        manager.sig_progress.emit(job.key, sum(counts), total, time.time())
        last_emit = [0.0]

        def worker(i: int) -> None:
            start, end = bounds[i]
            got = counts[i]
            pc = pieces[i]
            if got > end - start + 1:
                got = 0
                pc.unlink(missing_ok=True)
            if got >= end - start + 1:
                return
            headers = {"User-Agent": USER_AGENT, "Accept": "*/*",
                       "Range": f"bytes={start + got}-{end}"}
            with requests.get(url, stream=True, headers=headers, timeout=(8, 30),
                              proxies=manager.proxies(), allow_redirects=True) as resp:
                if resp.status_code not in (200, 206):
                    raise RuntimeError(f"HTTP {resp.status_code}")
                if resp.status_code == 200:
                    raise RuntimeError("服务器不肯分段")
                with open(pc, "ab") as fh:
                    for chunk in resp.iter_content(_CHUNK):
                        if job.cancel.is_set():
                            raise _Cancelled()
                        if not chunk:
                            continue
                        fh.write(chunk)
                        with lock:
                            counts[i] += len(chunk)
                            done = sum(counts)
                        now = time.time()
                        if now - last_emit[0] >= 0.12:
                            last_emit[0] = now
                            manager.sig_progress.emit(job.key, done, total, now)

        try:
            with ThreadPoolExecutor(max_workers=segs) as pool:
                futures = [pool.submit(worker, i) for i in range(segs)]
                for f in futures:
                    f.result()
        except _Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - 分段失败就删干净重来
            for pc in pieces:
                pc.unlink(missing_ok=True)
            raise exc
        # 合并分片
        with open(part, "wb") as out:
            for pc in pieces:
                with open(pc, "rb") as fh:
                    while True:
                        blk = fh.read(1024 * 1024)
                        if not blk:
                            break
                        out.write(blk)
        for pc in pieces:
            pc.unlink(missing_ok=True)
        size = part.stat().st_size
        if size != total:
            part.unlink(missing_ok=True)
            raise RuntimeError(f"分段结果不对（{size}/{total}）")
        manager.sig_progress.emit(job.key, total, total, time.time())
        return size

    def _stream(self, job: "DownloadJob", manager: "DownloadManager", part: Path, url: str) -> int:
        """从一条线路里把字节拉到 .part；失败抛异常（已写入的字节保留，换线路还能续）。"""
        start = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
        if start:
            headers["Range"] = f"bytes={start}-"
        written = start
        last_emit = 0.0
        with requests.get(
            url,
            stream=True,
            headers=headers,
            timeout=(8, 25),
            proxies=manager.proxies(),
            allow_redirects=True,
        ) as resp:
            if resp.status_code == 416:
                part.unlink(missing_ok=True)
                raise RuntimeError("服务器不接受断点续传")
            if resp.status_code >= 400:
                raise RuntimeError(f"HTTP {resp.status_code}")
            if resp.status_code == 200 and start:
                written = 0  # 服务器忽略了 Range，从头写
            length = int(resp.headers.get("Content-Length") or 0)
            total = length + (written if resp.status_code == 206 else 0)
            if total:
                job.total = total
            mode = "ab" if written else "wb"
            with open(part, mode) as fh:
                for chunk in resp.iter_content(_CHUNK):
                    if job.cancel.is_set():
                        raise _Cancelled()
                    if not chunk:
                        continue
                    fh.write(chunk)
                    written += len(chunk)
                    now = time.time()
                    if now - last_emit >= 0.15:
                        manager.sig_progress.emit(job.key, written, total, now)
                        last_emit = now
        if written <= 0:
            raise RuntimeError("服务器返回了空内容")
        if job.total and written < job.total:
            raise RuntimeError(f"下载不完整（{written}/{job.total} 字节）")
        return written


def _sha256_file(path: Path) -> str:
    """分块算 SHA-256（600 MB 的安装包也不会把内存吃掉）。"""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe(text: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", text or "").strip(" .")
    return cleaned[:80] or "untitled"


class DownloadManager(QObject):
    """全局下载队列。UI 只监听信号，不直接碰线程。"""

    sig_progress = pyqtSignal(str, int, int, float)
    sig_state = pyqtSignal(str, str, str)
    sig_verify = pyqtSignal(str, str)
    changed = pyqtSignal()

    def __init__(self, settings: Settings, store: InstallStore, parent: QObject | None = None):
        super().__init__(parent)
        self.settings = settings
        self.store = store
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(max(1, settings.concurrency))
        self.jobs: dict[str, DownloadJob] = {}
        self.order: list[str] = []
        self._tasks: dict[str, _DownloadTask] = {}
        self.sig_progress.connect(self._on_progress)
        self.sig_state.connect(self._on_state)
        self.sig_verify.connect(self._on_verify)

    # ------------------------------------------------------------------ 配置
    def proxies(self) -> dict:
        if self.settings.proxy:
            return {"http": self.settings.proxy, "https": self.settings.proxy}
        return {}

    def apply_settings(self, settings: Settings) -> None:
        self.settings = settings
        self.pool.setMaxThreadCount(max(1, settings.concurrency))
        self._pump()

    # ------------------------------------------------------------------ 队列
    def enqueue(
        self,
        repo: Repo,
        release: Release,
        asset: Asset,
        sources: list[tuple[str, str]] | None = None,
    ) -> DownloadJob:
        key = f"{repo.full_name}@{release.tag}::{asset.name}"
        existing = self.jobs.get(key)
        if existing and existing.state in ("pending", "running", "paused"):
            return existing
        folder = Path(self.settings.download_dir) / f"{_safe(repo.name)}-{_safe(release.tag)}"
        dest = str(folder / _safe(asset.name))
        job = DownloadJob(
            key=key,
            repo=repo.full_name,
            display_name=repo.name,
            tag=release.tag,
            filename=asset.name,
            url=asset.url,
            dest=dest,
            total=asset.size,
            avatar=repo.avatar,
            description=repo.description,
            digest=asset.digest or "",
            sources=list(sources) if sources else accelerated_sources(asset.url),
        )
        self.jobs[key] = job
        if key not in self.order:
            self.order.append(key)
        self.sig_state.emit(key, "pending", "")
        self.changed.emit()
        self._pump()
        return job

    def enqueue_update(self, info) -> DownloadJob:
        """「检查更新」下载：把新版本安装包塞进同一个下载队列（带加速线路与校验）。"""
        repo = Repo(full_name=UPSTREAM, name=APP_NAME, description="GitHub App Store 的新版本")
        release = Release(tag=info.latest, name=info.name or info.latest)
        asset = Asset(
            name=info.asset_name or f"GitHubAppStore_{info.latest}_Setup.exe",
            size=info.asset_size,
            url=info.url,
            platform=current_platform(),
            digest=info.digest or "",
        )
        return self.enqueue(repo, release, asset, sources=info.source_list())

    def _running_count(self) -> int:
        return sum(1 for j in self.jobs.values() if j.state == "running")

    def _pump(self) -> None:
        limit = max(1, self.settings.concurrency)
        for key in self.order:
            if self._running_count() >= limit:
                break
            job = self.jobs.get(key)
            if job and job.state == "pending":
                job.cancel.clear()
                job.state = "running"  # 主线程立即占位，避免被重复派发
                task = _DownloadTask(job, self)
                self._tasks[job.key] = task
                self.pool.start(task)

    def pause(self, key: str) -> None:
        job = self.jobs.get(key)
        if job and job.state in ("running", "pending"):
            job.cancel.set()

    def resume(self, key: str) -> None:
        job = self.jobs.get(key)
        if job and job.state in ("paused", "error"):
            job.cancel.clear()
            job.state = "pending"
            job.error = ""
            self.sig_state.emit(key, "pending", "")
            self._pump()

    def retry(self, key: str) -> None:
        self.resume(key)

    def cancel(self, key: str) -> None:
        job = self.jobs.get(key)
        if not job:
            return
        job.cancel.set()
        job.state = "cancelled"
        part = Path(job.dest + ".part")
        for _ in range(20):
            try:
                if part.exists():
                    part.unlink()
                break
            except OSError:
                time.sleep(0.1)
        self.sig_state.emit(key, "cancelled", "")
        self.changed.emit()

    def remove(self, key: str) -> None:
        job = self.jobs.pop(key, None)
        if job and job.state in ("running", "pending"):
            job.cancel.set()
        if key in self.order:
            self.order.remove(key)
        self.changed.emit()
        self._pump()

    # ------------------------------------------------------------------ 回调
    def _on_progress(self, key: str, received: int, total: int, stamp: float) -> None:
        job = self.jobs.get(key)
        if not job:
            return
        job.received = received
        if total:
            job.total = total
        job.samples.append((stamp, received))
        job.samples = [(t, r) for (t, r) in job.samples if stamp - t <= 3.0]
        if len(job.samples) >= 2:
            first_t, first_r = job.samples[0]
            span = stamp - first_t
            if span > 0.3:
                job.speed = max(0.0, (received - first_r) / span)
        self.changed.emit()

    def _on_verify(self, key: str, result: str) -> None:
        job = self.jobs.get(key)
        if not job:
            return
        job.verify = result
        if result == "bad":
            job.error = "SHA-256 与 GitHub 公布值不符：文件可能被中转节点改写，建议换线路重下"
        self.changed.emit()

    def _on_state(self, key: str, state: str, error: str) -> None:
        job = self.jobs.get(key)
        if not job:
            return
        if job.state == "cancelled" and state in ("running", "paused"):
            return  # 用户已取消，迟到的工作线程信号忽略
        job.state = state
        job.error = error
        if state in ("done", "error", "paused", "cancelled"):
            self._tasks.pop(key, None)
        if state == "checking":
            job.samples.clear()
        if state == "running":
            job.samples.clear()
        if state == "done":
            job.received = job.total or job.received
            job.speed = 0.0
            self.store.add(
                InstalledApp(
                    repo=job.repo,
                    name=job.display_name,
                    version=job.tag,
                    file=job.dest,
                    size=job.total,
                    installed_at=datetime.now().isoformat(timespec="seconds"),
                    avatar=job.avatar,
                    description=job.description,
                )
            )
        if state == "error":
            job.speed = 0.0
        self.changed.emit()
        self._pump()

    # ------------------------------------------------------------------ 查询
    def active_jobs(self) -> list[DownloadJob]:
        return [self.jobs[k] for k in self.order if k in self.jobs and self.jobs[k].active]

    def finished_jobs(self) -> list[DownloadJob]:
        return [self.jobs[k] for k in self.order if k in self.jobs and not self.jobs[k].active]

    def job_for(self, repo_full_name: str) -> DownloadJob | None:
        for key in reversed(self.order):
            job = self.jobs.get(key)
            if job and job.repo == repo_full_name and job.active:
                return job
        return None

    def clear_finished(self) -> int:
        removed = 0
        for key in list(self.order):
            job = self.jobs.get(key)
            if job and not job.active:
                self.jobs.pop(key, None)
                self.order.remove(key)
                removed += 1
        if removed:
            self.changed.emit()
        return removed
