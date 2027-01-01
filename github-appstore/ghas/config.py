"""本地配置与安装记录持久化（JSON，原子写入）。"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .constants import APP_ID, GITHUB_API, GITHUB_MIRROR


def home_dir() -> Path:
    """配置根目录：~/.github-appstore（Windows 下同样在用户目录）。"""
    path = Path(os.environ.get("GHAS_HOME") or (Path.home() / ".github-appstore"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=path.suffix)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def default_download_dir() -> str:
    downloads = Path.home() / "Downloads"
    if not downloads.is_dir():
        downloads = Path.home()
    return str(downloads / "GitHubAppStore")


@dataclass
class Settings:
    """用户设置。所有字段都带默认值，便于旧配置文件平滑升级。"""

    language: str = "zh"                   # 界面语言（16 种，见 ghas/i18n.py）
    theme: str = "dark"                    # dark / light
    accent: str = "green"                  # green / blue / purple / amber
    token: str = ""                        # GitHub Personal Access Token（可选）
    api_mode: str = "auto"                 # auto / direct / proxy / custom
    api_base: str = GITHUB_API             # mode=custom 时使用
    api_proxy_base: str = GITHUB_MIRROR    # mode=proxy / auto 的备用中转
    proxy: str = ""                        # 形如 http://127.0.0.1:7890
    download_dir: str = field(default_factory=default_download_dir)
    concurrency: int = 3
    window_anim: bool = True
    readme_images: bool = True
    confirm_download: bool = True
    auto_check_update: bool = True          # 启动后台静默检查新版本
    publish_token: str = ""                 # 上架到公共目录用的 GitHub 令牌（只用于写入）
    remote_sync: bool = True                # 启动后台静默拉取公共目录（其他客户端上架的应用）
    page_size: int = 24
    installed_repos: list[str] = field(default_factory=list)
    favorites: list[str] = field(default_factory=list)      # 「我的收藏」里的 owner/repo

    # 翻译
    translate_provider: str = "nmt"       # nmt 内置神经翻译模型（默认，本地推理）/ offline 词表 / github / openai / mymemory / off
    translate_base: str = "https://api.deepseek.com/v1"
    translate_key: str = ""
    translate_model: str = ""               # github 用 openai/gpt-4o-mini，openai 默认 deepseek-chat
    auto_translate: bool = True            # 卡片简介自动翻译成中文（走离线模型 + 磁盘缓存）
    model_tier: str = "auto"               # 翻译模型档位：auto / lite（79MB）/ standard（601MB）
    model_prompted: bool = False           # 已经问过「要不要下载翻译模型」

    # ---------------------------------------------------------------- 读写
    @classmethod
    def load(cls) -> "Settings":
        path = home_dir() / "config.json"
        data: dict = {}
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
        known = {f for f in cls.__dataclass_fields__}
        clean = {k: v for k, v in data.items() if k in known}
        try:
            obj = cls(**clean)
        except TypeError:
            obj = cls()
        obj.normalize()
        return obj

    def save(self) -> None:
        self.normalize()
        _atomic_write(home_dir() / "config.json", json.dumps(asdict(self), ensure_ascii=False, indent=2))

    def normalize(self) -> None:
        if self.theme not in ("dark", "light"):
            self.theme = "dark"
        if self.accent not in ("green", "blue", "purple", "amber"):
            self.accent = "green"
        if self.api_mode not in ("auto", "direct", "proxy", "custom"):
            self.api_mode = "auto"
        self.api_base = (self.api_base or GITHUB_API).strip().rstrip("/")
        if not self.api_base.startswith(("http://", "https://")):
            self.api_base = GITHUB_API
        self.api_proxy_base = (self.api_proxy_base or GITHUB_MIRROR).strip().rstrip("/")
        if not self.api_proxy_base.startswith(("http://", "https://")):
            self.api_proxy_base = GITHUB_MIRROR
        if self.translate_provider not in ("off", "openai", "mymemory", "github", "offline", "nmt"):
            self.translate_provider = "nmt"
        self.translate_base = (self.translate_base or "").strip().rstrip("/")
        self.translate_key = (self.translate_key or "").strip()
        self.translate_model = (self.translate_model or "").strip()
        if not self.translate_model and self.translate_provider == "openai":
            self.translate_model = "deepseek-chat"
        self.proxy = (self.proxy or "").strip()
        self.token = (self.token or "").strip()
        try:
            self.concurrency = max(1, min(8, int(self.concurrency)))
        except (TypeError, ValueError):
            self.concurrency = 3
        try:
            self.page_size = max(6, min(60, int(self.page_size)))
        except (TypeError, ValueError):
            self.page_size = 24
        if not self.download_dir:
            self.download_dir = default_download_dir()
        if not isinstance(self.installed_repos, list):
            self.installed_repos = []


# ---------------------------------------------------------------------------
# 安装记录：一个 repo 一条
# ---------------------------------------------------------------------------


@dataclass
class InstalledApp:
    repo: str                 # owner/name
    name: str = ""
    version: str = ""
    file: str = ""            # 本地绝对路径
    size: int = 0
    installed_at: str = ""    # ISO 时间
    avatar: str = ""
    description: str = ""

    @property
    def folder(self) -> Path:
        return Path(self.file).parent if self.file else Path()


class InstallStore:
    """已安装列表 + 下载任务历史。"""

    def __init__(self) -> None:
        self.path = home_dir() / "installed.json"
        self.apps: list[InstalledApp] = []
        self._listeners: list = []
        self.load()

    def add_listener(self, callback) -> None:
        if callback not in self._listeners:
            self._listeners.append(callback)

    def _notify(self) -> None:
        for callback in list(self._listeners):
            try:
                callback()
            except Exception:  # noqa: BLE001
                pass

    def load(self) -> None:
        self.apps = []
        if not self.path.is_file():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for item in raw if isinstance(raw, list) else []:
            if isinstance(item, dict) and item.get("repo"):
                known = {f for f in InstalledApp.__dataclass_fields__}
                self.apps.append(InstalledApp(**{k: v for k, v in item.items() if k in known}))

    def save(self) -> None:
        _atomic_write(self.path, json.dumps([asdict(a) for a in self.apps], ensure_ascii=False, indent=2))

    # ------------------------------------------------------------------ 操作
    def add(self, app: InstalledApp) -> None:
        self.apps = [a for a in self.apps if a.repo != app.repo]
        self.apps.insert(0, app)
        self.save()
        self._notify()

    def remove(self, repo: str) -> None:
        self.apps = [a for a in self.apps if a.repo != repo]
        self.save()
        self._notify()

    def get(self, repo: str) -> InstalledApp | None:
        for app in self.apps:
            if app.repo == repo:
                return app
        return None

    def contains(self, repo: str) -> bool:
        return self.get(repo) is not None


def cache_dir(*parts: str) -> Path:
    path = home_dir() / "cache"
    for part in parts:
        path = path / part
    path.mkdir(parents=True, exist_ok=True)
    return path


__all__ = ["Settings", "InstalledApp", "InstallStore", "home_dir", "cache_dir", "default_download_dir", "APP_ID"]
