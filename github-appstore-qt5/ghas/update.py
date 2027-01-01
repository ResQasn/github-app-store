"""检查更新：读本程序在上游仓库的最新发行版，并给出「加速链接」。

设计要点：
- 只认正式版（draft / prerelease 由 GitHub 的 releases/latest 过滤掉了）；
- 版本号走「数字段比较」，1.2.10 > 1.2.9，也能吃掉 v 前缀和 -beta 后缀；
- 下载地址默认走加速节点（国内的 GitHub 直连基本没戏），直连留作最后兜底；
- 挑附件时按当前系统选：Windows 7 优先 Win7 专用包，其它 Windows 优先普通包。
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field

from .api import ApiError, GitHubAPI, Release
from .constants import APP_VERSION, DOWNLOAD_MIRRORS, UPSTREAM, UPSTREAM_RELEASES

_VERSION_RE = re.compile(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?")


def version_tuple(text: str) -> tuple[int, int, int]:
    """"v1.2.2" → (1, 2, 2)；认不出来的一律当 0。"""
    match = _VERSION_RE.search(text or "")
    if not match:
        return (0, 0, 0)
    parts = [int(g) if g else 0 for g in match.groups()]
    return (parts[0], parts[1], parts[2])


def is_newer(candidate: str, current: str = APP_VERSION) -> bool:
    return version_tuple(candidate) > version_tuple(current)


def accelerated_sources(url: str) -> list[tuple[str, str]]:
    """给一个 GitHub 下载地址，返回 [(线路名, 可用地址)]，加速节点排在直连前面。"""
    if not url:
        return []
    pairs: list[tuple[str, str]] = []
    for label, prefix in DOWNLOAD_MIRRORS:
        pairs.append((label, f"{prefix}{url}" if prefix else url))
    # 加速优先：直连在国内经常连不上，放最后兜底
    pairs.sort(key=lambda item: 0 if item[0] != "直连" else 1)
    return pairs


def _is_win7() -> bool:
    if not sys.platform.startswith("win"):
        return False
    try:
        return sys.getwindowsversion().major == 6  # 6.1 = Win7, 6.2/6.3 = Win8/8.1
    except Exception:  # noqa: BLE001
        return False


def _pick_asset(assets, flavor: str = "") -> object | None:
    """挑附件：优先跟「已装的运行时」同一族，拿不到族信息才退回按系统版本判断。

    为什么不能只看系统版本：Win10 上给程序设过兼容模式，GetVersionEx 会报 6.1；
    Win8.1 也报 6.x —— 都会误拿 for_Win7 包，装完两套运行时混在一起就打不开。
    """
    if not assets:
        return None
    if flavor == "qt5":
        picked = [a for a in assets if "win7" in (a.name or "").lower()]
        return max(picked, key=lambda a: int(a.size or 0)) if picked else None
    if flavor == "ps6":
        picked = [a for a in assets if "win7" not in (a.name or "").lower()]
        return max(picked, key=lambda a: int(a.size or 0)) if picked else None
    win7 = _is_win7()
    name_low = lambda a: (a.name or "").lower()  # noqa: E731

    def score(asset) -> tuple:
        low = name_low(asset)
        win7_bonus = 0
        if "win7" in low:
            win7_bonus = 2 if win7 else -1
        elif win7:
            win7_bonus = -2
        installer = 1 if low.endswith((".exe", ".msi", ".dmg", ".appimage", ".deb")) else 0
        return (installer, win7_bonus, asset.size)

    return sorted(assets, key=score)[-1]


@dataclass
class UpdateInfo:
    latest: str = ""
    current: str = APP_VERSION
    name: str = ""
    notes: str = ""
    asset_name: str = ""
    asset_size: int = 0
    url: str = ""
    page: str = UPSTREAM_RELEASES
    published_at: str = ""
    digest: str = ""
    sources: list[tuple[str, str]] = field(default_factory=list)
    # 全量附件（文件名、体积、下载地址）：更新器要按目标系统自己挑，不能在主程序里拍死
    all_assets: list[tuple[str, int, str]] = field(default_factory=list)

    def summary(self) -> str:
        """取更新说明的第一段有内容的文字，用于一行提示。"""
        for line in (self.notes or "").splitlines():
            text = line.strip().lstrip("#-*").strip()
            if text and not text.startswith("!"):
                return text[:80]
        return ""

    def source_list(self) -> list[tuple[str, str]]:
        return self.sources or accelerated_sources(self.url)


def check(api: GitHubAPI, full_name: str = UPSTREAM) -> UpdateInfo | None:
    """返回 None 表示已是最新；有更新则返回 UpdateInfo。"""
    release: Release | None = api.latest_release(full_name)
    if release is None:
        return None
    if not is_newer(release.tag):
        return None
    flavor = ""
    try:
        from .updater_launch import current_flavor

        flavor = current_flavor()
    except Exception:  # noqa: BLE001 - 拿不到就退回按系统判断
        flavor = ""
    asset = _pick_asset(release.assets, flavor)
    info = UpdateInfo(
        latest=release.tag,
        current=APP_VERSION,
        name=release.name or release.tag,
        notes=release.body or "",
        published_at=release.published_at,
        page=release.url or UPSTREAM_RELEASES,
    )
    if asset is not None:
        info.asset_name = asset.name
        info.asset_size = asset.size
        info.url = asset.url
        info.digest = getattr(asset, "digest", "") or ""
        info.sources = accelerated_sources(asset.url)
    info.all_assets = [
        (item.name or "", int(item.size or 0), getattr(item, "url", "") or "")
        for item in (release.assets or [])
        if (item.name or "").lower().endswith((".exe", ".msi"))
    ]
    return info


def download_dir_hint() -> str:
    from .config import Settings, home_dir  # 延迟导入，避免循环

    try:
        return str(Settings.load().download_dir)
    except Exception:  # noqa: BLE001
        return str(home_dir())


__all__ = [
    "UpdateInfo",
    "check",
    "is_newer",
    "version_tuple",
    "accelerated_sources",
    "ApiError",
]
