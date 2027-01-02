"""全局常量：应用元信息、商店分类、排序方式、平台识别规则。"""

from __future__ import annotations

import sys

APP_NAME = "GitHub App Store"
APP_ID = "GitHubAppStore"
APP_VERSION = "1.2.33"
APP_TAGLINE = "把 GitHub 变成你的应用商店"
APP_REPO = "https://github.com"

# 本程序自己的上游仓库（检查更新、读取最新发行版都看它）
UPSTREAM = "ResQasn/github-app-store"
UPSTREAM_RELEASES = f"https://github.com/{UPSTREAM}/releases"

# 下载加速前缀：直接拼在 https://github.com/... 前面即可（社区服务，第三方）。
# 顺序即优先级：先直连，直连失败再按顺序换加速节点。
DOWNLOAD_MIRRORS: list[tuple[str, str]] = [
    ("直连", ""),
    ("gh-proxy", "https://gh-proxy.com/"),
    ("ghproxy.net", "https://ghproxy.net/"),
    ("ghfast", "https://ghfast.top/"),
    ("moeyy", "https://github.moeyy.xyz/"),
    ("ghproxy.cc", "https://ghproxy.cc/"),
    ("gitproxy.click", "https://gitproxy.click/"),
    ("ghps.cc", "https://ghps.cc/"),
    ("99988866", "https://gh.api.99988866.xyz/"),
    ("gitmirror", "https://hub.gitmirror.com/"),
]

USER_AGENT = f"{APP_ID}/{APP_VERSION}"

GITHUB_API = "https://api.github.com"
# 国内可用的 GitHub API 中转（社区服务，非官方）。auto 模式下直连不通时自动启用。
GITHUB_MIRROR = "https://gh-proxy.com/https://api.github.com"

# 免 Token 的候选线路。每项都是一个「API 根地址」，后面直接接 /repos/... 就能用，
# 所以既能放官方直连，也能放前缀式中转（gh-proxy 系列）和整站镜像（kkgithub）。
# auto 模式会逐个探测 /rate_limit，按「剩余额度最高 + 延迟最低」选一条，失败自动换下一条。
# 顺序只影响同分时的优先级：实测 gh-proxy 系中转对匿名请求给 5000/小时（按出口 IP 算），
# 比官方直连的 60/小时宽得多，所以排在前面。
API_ROUTES: list[tuple[str, str]] = [
    ("gh-proxy 中转", "https://gh-proxy.com/https://api.github.com"),
    ("gh-proxy 备用", "https://ghproxy.net/https://api.github.com"),
    ("ghfast 中转", "https://ghfast.top/https://api.github.com"),
    ("llkk 中转", "https://gh.llkk.cc/https://api.github.com"),
    ("kkgithub 镜像", "https://api.kkgithub.com"),
    # 2026-12 新增的 5 条国内中转（前缀式，走 Cloudflare 或国内节点）。
    # 这些是社区公益服务，时好时坏：auto 模式的探测会把当下不通的直接跳过，
    # 所以多放几条只是提高「总有一条活着」的概率，不影响正常速度。
    ("ghproxy.cc", "https://ghproxy.cc/https://api.github.com"),
    ("gitproxy.click", "https://gitproxy.click/https://api.github.com"),
    ("ghps.cc", "https://ghps.cc/https://api.github.com"),
    ("99988866 中转", "https://gh.api.99988866.xyz/https://api.github.com"),
    ("gitmirror 镜像", "https://hub.gitmirror.com/https://api.github.com"),
    ("直连 api.github.com", "https://api.github.com"),
]

API_MODES = ("auto", "direct", "proxy", "custom")
API_MODE_LABELS = {
    "auto": "自动（多线路探测）",
    "direct": "直连 api.github.com",
    "proxy": "国内中转",
    "custom": "自定义地址",
}
GITHUB_WEB = "https://github.com"
RAW_HOST = "https://raw.githubusercontent.com"

# ---------------------------------------------------------------------------
# 商店分类：(key, 中文名, GitHub 搜索语句, 图标)
# 每个分类对应一条 GitHub Search 查询，空语句表示「全站热门」。
# ---------------------------------------------------------------------------
CATEGORIES: list[tuple[str, str, str, str]] = [
    ("all", "全部", "", "grid"),
    ("dev", "开发工具", "topic:developer-tools stars:>1000", "code"),
    ("ai", "AI 与模型", "topic:llm stars:>500", "sparkle"),
    ("media", "影音媒体", "topic:video-player stars:>150", "play"),
    ("office", "效率办公", "topic:productivity stars:>500", "briefcase"),
    ("system", "系统工具", "topic:utilities stars:>300", "cpu"),
    ("network", "网络代理", "topic:proxy stars:>300", "globe"),
    ("security", "安全隐私", "topic:security-tools stars:>150", "shield"),
    ("design", "设计创意", "topic:design-tools stars:>150", "brush"),
    ("game", "游戏娱乐", "topic:game stars:>800", "game"),
    ("edu", "学习资源", "topic:education stars:>600", "book"),
]

CATEGORY_MAP = {key: (label, query, icon) for key, label, query, icon in CATEGORIES}

SORTS: list[tuple[str, str]] = [
    ("stars", "Star 最多"),
    ("updated", "最近更新"),
    ("forks", "Fork 最多"),
]

# 首页默认查询（精选拉不到时的兜底）
POPULAR_QUERY = "topic:desktop-app stars:>400"

# 编辑精选：直接按仓库名拉取，保证首页都是「有图形界面 + 有 Release」的真应用
FEATURED_REPOS: list[str] = [
    "localsend/localsend",
    "obsproject/obs-studio",
    "rustdesk/rustdesk",
    "clash-verge-rev/clash-verge-rev",
    "mpv-player/mpv",
    "iina/iina",
    "qbittorrent/qBittorrent",
    "files-community/Files",
    "AppFlowy-IO/AppFlowy",
    "laurent22/joplin",
    "jgraph/drawio-desktop",
    "flameshot-org/flameshot",
    "microsoft/PowerToys",
    "marktext/marktext",
    "hluk/CopyQ",
    "ankitects/anki",
]


def featured_query() -> str:
    return " ".join(f"repo:{name}" for name in FEATURED_REPOS)

# 平台标识 → 展示名
PLATFORM_LABEL = {
    "win": "Windows",
    "mac": "macOS",
    "linux": "Linux",
    "android": "Android",
    "ios": "iOS",
    "any": "跨平台",
    "src": "源码",
}

# 文件名后缀 → 平台
_PLATFORM_RULES: list[tuple[tuple[str, ...], str]] = [
    ((".exe", ".msi", ".msix", ".appx"), "win"),
    ((".dmg", ".pkg", ".app"), "mac"),
    ((".apk", ".aab"), "android"),
    ((".appimage", ".deb", ".rpm", ".flatpak", ".snap"), "linux"),
    ((".ipa",), "ios"),
]

# 这些附件不是安装包（签名、校验、元数据），不展示
_SKIP_SUFFIX = (
    ".asc",
    ".sig",
    ".minisig",
    ".sha256",
    ".sha512",
    ".sha256sum",
    ".md5",
    ".blockmap",
    ".pem",
    ".sbom",
    ".att",
    ".sigstore",
    ".json",
    ".yml",
    ".yaml",
    ".txt",
    ".sbom.json",
)


def current_platform() -> str:
    """当前运行平台：win / mac / linux。"""
    if sys.platform.startswith("win"):
        return "win"
    if sys.platform == "darwin":
        return "mac"
    return "linux"


def detect_platform(filename: str) -> str | None:
    """根据附件文件名推断目标平台；返回 None 表示不是安装包。"""
    name = filename.lower()
    if name.endswith(_SKIP_SUFFIX):
        return None
    for suffixes, platform in _PLATFORM_RULES:
        if name.endswith(suffixes):
            return platform
    if any(k in name for k in ("windows", "win64", "win32", "-win-", "_win_")):
        return "win"
    if any(k in name for k in ("darwin", "macos", "osx", "-mac-", "_mac_")):
        return "mac"
    if any(k in name for k in ("linux", "-linux-", "_linux_")):
        return "linux"
    if name.endswith((".zip", ".7z", ".tar.gz", ".tgz", ".tar.xz", ".rar")):
        return "any"
    if name.endswith((".py", ".whl", ".jar")):
        return "src"
    return None


def fmt_count(value: int | float | None) -> str:
    """12234 → 12.2k；1234567 → 1.2M。"""
    if value is None:
        return "0"
    value = float(value)
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M".replace(".0M", "M")
    if value >= 1000:
        return f"{value / 1000:.1f}k".replace(".0k", "k")
    return str(int(value))


def fmt_size(num: int | float | None) -> str:
    """183920211 → 175 MB。"""
    if not num:
        return "—"
    size = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit in ("B", "KB") else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"
