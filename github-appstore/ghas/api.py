"""GitHub REST API 客户端：仓库搜索、详情、Release、README，含限速处理与内存缓存。"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import requests

import threading

from .constants import API_ROUTES, GITHUB_API, USER_AGENT, detect_platform
from . import config as cfg
from . import memory as _mem

# ---------------------------------------------------------------------------
# 错误类型
# ---------------------------------------------------------------------------


class ApiError(Exception):
    """网络、HTTP、解析失败。kind: network / http / parse / auth"""

    def __init__(self, message: str, kind: str = "http", code: int = 0):
        super().__init__(message)
        self.message = message
        self.kind = kind
        self.code = code


class RateLimited(ApiError):
    """GitHub 限速耗尽（未登录 60 次/小时）。"""

    def __init__(self, reset_at: float, message: str = ""):
        super().__init__(message or "GitHub API 请求次数已用尽", kind="rate", code=403)
        self.reset_at = reset_at


# ---------------------------------------------------------------------------
# 数据模型
# ---------------------------------------------------------------------------


def humanize_time(iso: str | None) -> str:
    """ISO 时间 → "3 天前"。"""
    if not iso:
        return "—"
    try:
        stamp = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return "—"
    if stamp.tzinfo is None:  # 内置目录里只存了日期，按 UTC 处理
        stamp = stamp.replace(tzinfo=timezone.utc)
    delta = datetime.now(timezone.utc) - stamp
    seconds = delta.total_seconds()
    if seconds < 0:
        return stamp.strftime("%Y-%m-%d")
    if seconds < 3600:
        return f"{max(1, int(seconds // 60))} 分钟前"
    if seconds < 86400:
        return f"{int(seconds // 3600)} 小时前"
    if seconds < 86400 * 30:
        return f"{int(seconds // 86400)} 天前"
    if seconds < 86400 * 365:
        return f"{int(seconds // 86400 / 30)} 个月前"
    return f"{seconds / 86400 / 365:.1f} 年前"


@dataclass
class Repo:
    full_name: str
    name: str
    owner: str
    avatar: str = ""
    description: str = ""
    stars: int = 0
    forks: int = 0
    language: str = ""
    topics: list[str] = field(default_factory=list)
    license: str = ""
    pushed_at: str = ""
    created_at: str = ""
    updated_at: str = ""
    html_url: str = ""
    homepage: str = ""
    archived: bool = False
    issues: int = 0
    default_branch: str = "main"

    @property
    def web_url(self) -> str:
        return self.html_url or f"https://github.com/{self.full_name}"

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Repo":
        owner = data.get("owner") or {}
        lic = data.get("license") or {}
        topics = data.get("topics") or []
        return cls(
            full_name=data.get("full_name") or "",
            name=data.get("name") or "",
            owner=owner.get("login") or (data.get("full_name") or "/").split("/")[0],
            avatar=owner.get("avatar_url") or "",
            description=(data.get("description") or "").strip(),
            stars=int(data.get("stargazers_count") or 0),
            forks=int(data.get("forks_count") or 0),
            language=data.get("language") or "",
            topics=[t for t in topics if isinstance(t, str)][:8],
            license=(lic.get("spdx_id") or "").replace("NOASSERTION", ""),
            pushed_at=data.get("pushed_at") or "",
            created_at=data.get("created_at") or "",
            updated_at=data.get("updated_at") or "",
            html_url=data.get("html_url") or "",
            homepage=data.get("homepage") or "",
            archived=bool(data.get("archived")),
            issues=int(data.get("open_issues_count") or 0),
            default_branch=data.get("default_branch") or "main",
        )


@dataclass
class Asset:
    name: str
    size: int = 0
    downloads: int = 0
    url: str = ""
    platform: str = "any"
    digest: str = ""   # GitHub 自 2025 年起给每个附件算 "sha256:<hex>"，可直接拿来校验

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Asset | None":
        name = data.get("name") or ""
        platform = detect_platform(name)
        if not name or platform is None:
            return None
        return cls(
            name=name,
            size=int(data.get("size") or 0),
            downloads=int(data.get("download_count") or 0),
            url=data.get("browser_download_url") or "",
            platform=platform,
            digest=str(data.get("digest") or ""),
        )


@dataclass
class Release:
    tag: str
    name: str = ""
    body: str = ""
    published_at: str = ""
    prerelease: bool = False
    draft: bool = False
    assets: list[Asset] = field(default_factory=list)
    url: str = ""

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Release":
        assets = [Asset.from_json(a) for a in (data.get("assets") or [])]
        return cls(
            tag=data.get("tag_name") or "",
            name=data.get("name") or data.get("tag_name") or "",
            body=data.get("body") or "",
            published_at=data.get("published_at") or data.get("created_at") or "",
            prerelease=bool(data.get("prerelease")),
            draft=bool(data.get("draft")),
            assets=[a for a in assets if a],
            url=data.get("html_url") or "",
        )


# ---------------------------------------------------------------------------
# 客户端
# ---------------------------------------------------------------------------


class GitHubAPI:
    """线程安全的轻量客户端（每个线程共用 Session，requests.Session 非严格线程安全，
    这里并发度很低且仅读，可接受；关键路径之外不做复用假设）。"""

    def __init__(self, settings: cfg.Settings):
        self.session = requests.Session()
        self._cache: dict[str, tuple[float, Any]] = {}
        self.rate = {"remaining": None, "limit": None, "reset": None}
        self._route_lock = threading.Lock()
        self._route_checked = True
        self.route_label = "直连"
        self.route_remaining = None
        self.probe: dict[str, str] = {}
        self.probe_all: list[dict] = []
        self.configure(settings)

    # ------------------------------------------------------------------ 配置
    def configure(self, settings: cfg.Settings) -> None:
        self.settings = settings
        mode = settings.api_mode or "auto"
        if mode == "proxy":
            self.api_base = (settings.api_proxy_base or GITHUB_API).rstrip("/")
            self.route_label = "国内中转"
            self._route_checked = True
        elif mode == "custom":
            self.api_base = (settings.api_base or GITHUB_API).rstrip("/")
            self.route_label = "自定义"
            self._route_checked = True
        else:  # auto / direct：先直连，auto 首次请求前探测
            self.api_base = GITHUB_API
            self.route_label = "直连"
            self._route_checked = mode == "direct"
        self.session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "X-GitHub-Api-Version": "2022-11-28",
            }
        )
        if settings.token:
            self.session.headers["Authorization"] = f"Bearer {settings.token}"
        else:
            self.session.headers.pop("Authorization", None)
        proxies = {}
        if settings.proxy:
            proxies = {"http": settings.proxy, "https": settings.proxy}
        self.session.proxies = proxies

    def clear_cache(self) -> None:
        self._cache.clear()

    # ------------------------------------------------------------------ 线路
    def candidates(self) -> list[tuple[str, str]]:
        """auto 模式下要探测的线路：内置候选 + 用户自己填的中转。"""
        out: list[tuple[str, str]] = []
        seen: set[str] = set()
        custom_mirror = (self.settings.api_proxy_base or "").rstrip("/")
        if custom_mirror and custom_mirror not in {base for _, base in API_ROUTES}:
            out.append(("自定义中转", custom_mirror))
        for label, base in API_ROUTES:
            if base not in seen:
                seen.add(base)
                out.append((label, base))
        return out

    def probe_routes(self, timeout: tuple[float, float] = (2.5, 5.0)) -> list[dict]:
        """逐条探测线路，返回每条的可用性、剩余额度和耗时（设置页「检测」用）。"""
        results: list[dict] = []
        for label, base in self.candidates():
            started = time.time()
            item = {"label": label, "base": base, "ok": False, "remaining": None,
                    "limit": None, "latency": 0.0, "error": ""}
            try:
                resp = self.session.get(f"{base}/rate_limit", timeout=timeout)
                item["latency"] = round(time.time() - started, 2)
                core = {}
                if resp.status_code == 200:
                    core = ((resp.json().get("resources") or {}).get("core") or {})
                item["remaining"] = core.get("remaining")
                item["limit"] = core.get("limit")
                item["ok"] = resp.status_code == 200 and (item["remaining"] is None or item["remaining"] > 0)
                if not item["ok"] and not item["error"]:
                    item["error"] = f"HTTP {resp.status_code}"
            except (requests.RequestException, ValueError) as exc:
                item["error"] = exc.__class__.__name__
            results.append(item)
        self.probe_all = results
        return results

    def _score(self, item: dict) -> tuple:
        """额度优先、延迟次之；官方直连额度很小，自然会被排到后面。"""
        remaining = item["remaining"] if item["remaining"] is not None else 0
        return (-remaining, item["latency"])

    def resolve_route(self, force: bool = False) -> str:
        """auto 模式下挑一条能用的线路：多线路探测，按剩余额度和延迟选最优。"""
        if self.settings.api_mode not in ("auto",) and not force:
            return self.api_base
        with self._route_lock:
            if self._route_checked and not force:
                return self.api_base
            routes = self.candidates()
            best: dict | None = None
            for label, base in routes:
                started = time.time()
                try:
                    resp = self.session.get(f"{base}/rate_limit", timeout=(2.5, 5.0))
                    core = {}
                    if resp.status_code == 200:
                        core = ((resp.json().get("resources") or {}).get("core") or {})
                    remaining = core.get("remaining")
                    self.probe[label] = f"HTTP {resp.status_code} · 剩余 {remaining}"
                    item = {
                        "label": label, "base": base, "latency": time.time() - started,
                        "remaining": remaining, "limit": core.get("limit"),
                        "ok": resp.status_code == 200 and (remaining is None or remaining > 0),
                    }
                    if item["ok"] and (best is None or self._score(item) < self._score(best)):
                        best = item
                except (requests.RequestException, ValueError) as exc:
                    self.probe[label] = exc.__class__.__name__
            if best is not None:
                self.api_base = best["base"]
                self.route_label = best["label"]
                self.route_remaining = best["remaining"]
            else:
                self.api_base = routes[0][1]
                self.route_label = routes[0][0]
                self.route_remaining = None
            self._route_checked = True
            return self.api_base

    def switch_route(self) -> bool:
        """当前线路不可用时换下一条能用；成功返回 True。"""
        with self._route_lock:
            current = self.api_base
            for label, base in self.candidates():
                if base == current:
                    continue
                try:
                    resp = self.session.get(f"{base}/rate_limit", timeout=(2.5, 5.0))
                    if resp.status_code != 200:
                        continue
                    core = ((resp.json().get("resources") or {}).get("core") or {})
                    remaining = core.get("remaining")
                    if remaining is not None and remaining <= 0:
                        continue
                    self.api_base, self.route_label = base, label
                    self.route_remaining = remaining
                    self._route_checked = True
                    return True
                except (requests.RequestException, ValueError):
                    continue
            return False

    def mirrored(self, url: str) -> str:
        """二进制资源（头像 / raw）的中转地址。"""
        mirror = _mirror_prefix(self.settings)
        if not mirror or not url.startswith("https://"):
            return url
        if any(h in url for h in ("avatars.githubusercontent.com", "raw.githubusercontent.com",
                                  "user-images.githubusercontent.com", "objects.githubusercontent.com")):
            return f"{mirror}{url}"
        return url

    # ------------------------------------------------------------------ 底层
    def _url(self, path: str) -> str:
        if path.startswith("http"):
            return path
        return f"{self.api_base}{path}"

    def _cache_get(self, key: str, ttl: float = 300.0) -> Any:
        item = self._cache.get(key)
        if item and time.time() - item[0] < ttl:
            return item[1]
        return None

    def _cache_put(self, key: str, value: Any) -> None:
        # 上限从 160 降到 80：一个 release 列表就有几十 KB，160 条能吃掉 10 MB+。
        # 超过 256 KB 的大响应（长更新说明、上百个版本）干脆不进内存，直接读网络/磁盘。
        try:
            if len(value) > 256 * 1024 if isinstance(value, str) else False:
                return
        except Exception:  # noqa: BLE001
            pass
        if len(self._cache) > 80:
            oldest = sorted(self._cache.items(), key=lambda kv: kv[1][0])[:30]
            for k, _ in oldest:
                self._cache.pop(k, None)
        self._cache[key] = (time.time(), value)

    def _request(self, path: str, params: dict | None = None, accept: str | None = None,
                 ttl: float = 300.0, _switched: bool = False):
        if not path.startswith("http") and not self._route_checked:
            self.resolve_route()
        url = self._url(path)
        key = f"{url}|{json.dumps(params or {}, sort_keys=True, ensure_ascii=False)}|{accept or ''}"
        cached = self._cache_get(key, ttl)
        if cached is not None:
            return cached

        headers = {"Accept": accept} if accept else {}
        try:
            resp = self.session.get(url, params=params, headers=headers, timeout=(8, 25))
        except (requests.Timeout, requests.RequestException) as exc:
            # 自动模式：换一条线路重试一次（南北网络差异很大，多线路比单线路可靠）
            if self.settings.api_mode == "auto" and not _switched and self.switch_route():
                return self._request(path, params, accept, ttl, _switched=True)
            kind = "timeout" if isinstance(exc, requests.Timeout) else "network"
            raise ApiError(
                "请求超时，请检查网络或代理设置" if kind == "timeout"
                else f"网络连接失败：{exc.__class__.__name__}（已试过的线路都不通）",
                kind="network",
            ) from exc

        self._read_rate(resp)

        if resp.status_code in (403, 429):
            if resp.headers.get("X-RateLimit-Remaining") == "0" or resp.status_code == 429:
                if self.settings.api_mode == "auto" and not _switched and self.switch_route():
                    return self._request(path, params, accept, ttl, _switched=True)
                reset = float(resp.headers.get("X-RateLimit-Reset") or time.time() + 60)
                raise RateLimited(reset, "这条线路的匿名额度用完了，稍后重试，或在设置里填入 Token")
            raise ApiError("GitHub 拒绝了请求（403），可能是 Token 无效或权限不足", kind="auth", code=403)
        if resp.status_code == 404:
            raise ApiError("没有找到对应资源（404）", code=404)
        if resp.status_code == 401:
            raise ApiError("Token 无效或已过期（401）", kind="auth", code=401)
        if resp.status_code >= 400:
            raise ApiError(f"GitHub 返回错误 {resp.status_code}", code=resp.status_code)

        if accept and "raw" in accept:
            return resp.text
        try:
            data = resp.json()
        except ValueError:
            raise ApiError("返回内容无法解析", kind="parse") from None
        self._cache_put(key, data)
        return data

    def _read_rate(self, resp: requests.Response) -> None:
        try:
            self.rate = {
                "remaining": int(resp.headers.get("X-RateLimit-Remaining", -1)),
                "limit": int(resp.headers.get("X-RateLimit-Limit", -1)),
                "reset": float(resp.headers.get("X-RateLimit-Reset", 0) or 0),
            }
        except (TypeError, ValueError):
            pass

    # ------------------------------------------------------------------ 接口
    def search(self, query: str, sort: str = "stars", per_page: int = 24, page: int = 1) -> tuple[list[Repo], int]:
        params = {
            "q": query,
            "sort": sort,
            "order": "desc",
            "per_page": str(per_page),
            "page": str(page),
        }
        data = self._request("/search/repositories", params, ttl=420)
        items = data.get("items") or []
        return [Repo.from_json(i) for i in items], int(data.get("total_count") or 0)

    def repo(self, full_name: str) -> Repo:
        return Repo.from_json(self._request(f"/repos/{full_name}", ttl=300))

    def latest_release(self, full_name: str) -> Release | None:
        """最新正式发行版（不含草稿与预发布）。"""
        try:
            data = self._request(f"/repos/{full_name}/releases/latest", ttl=180)
        except ApiError as exc:
            if exc.code == 404:
                return None
            raise
        return Release.from_json(data)

    def releases(self, full_name: str, per_page: int = 30) -> list[Release]:
        data = self._request(f"/repos/{full_name}/releases", {"per_page": str(per_page)}, ttl=600)
        if not isinstance(data, list):
            return []
        out = []
        for item in data:
            rel = Release.from_json(item)
            if not rel.draft:
                out.append(rel)
        return out

    def readme(self, full_name: str) -> str:
        text = self._request(f"/repos/{full_name}/readme", accept="application/vnd.github.raw", ttl=900)
        if not isinstance(text, str):
            return ""
        # 部分中转会忽略 Accept: raw，回的是 contents 的 JSON，这里自己解 base64
        stripped = text.lstrip()
        if stripped.startswith("{"):
            try:
                data = json.loads(stripped)
            except ValueError:
                return text
            blob = data.get("content")
            if isinstance(blob, str):
                try:
                    return base64.b64decode(blob).decode("utf-8", "replace")
                except (ValueError, TypeError):
                    return ""
        return text

    def rate_limit(self) -> dict:
        try:
            data = self._request("/rate_limit", ttl=30)
            core = (data.get("resources") or {}).get("core") or {}
            reset = float(core.get("reset") or 0)
            self.rate = {"remaining": core.get("remaining"), "limit": core.get("limit"), "reset": reset}
        except ApiError:
            pass
        return self.rate


# ---------------------------------------------------------------------------
# 通用 HTTP：头像等二进制资源（带磁盘缓存）
# ---------------------------------------------------------------------------

# 图片原始字节：按总字节封顶（16 MB），超了淘汰最旧的。
# 以前是个无上限 dict，敲几十次搜索就能攒出几十 MB 且永不释放。
_AVATAR_CACHE = _mem.BytesLRU(16 * 1024 * 1024)


_IMAGE_FALLBACK_HOSTS = (
    "avatars.githubusercontent.com",
    "raw.githubusercontent.com",
    "user-images.githubusercontent.com",
    "objects.githubusercontent.com",
    "camo.githubusercontent.com",
    "private-user-images.githubusercontent.com",
)


def _mirror_prefix(settings: cfg.Settings | None) -> str:
    """把「API 中转前缀」洗成纯加速前缀。

    api_proxy_base 可能是 `https://gh-proxy.com/https://api.github.com`，
    而图片要的是 `https://gh-proxy.com/<原始地址>`，所以只保留主机那一段。
    整站镜像（如 api.kkgithub.com）没法当文件加速用，直接返回空。
    """
    base = ((settings.api_proxy_base if settings else "") or "").rstrip("/")
    match = re.match(r"(https?://[^/]+)/https?://", base)
    return f"{match.group(1)}/" if match else ""


def image_sources(url: str, settings: cfg.Settings | None = None) -> list[str]:
    """给一张图排一串候选地址：直连 → 中转 → 头像专用入口。

    国内的 avatars / camo 基本连不上，所以中转排在后面兜底；
    avatars 还有一条更稳的路：github.com/u/<id>.png，让中转去跟 302。
    """
    if not url:
        return []
    out = [url]
    mirror = _mirror_prefix(settings)
    if mirror and any(host in url for host in _IMAGE_FALLBACK_HOSTS):
        out.append(f"{mirror}{url}")
    match = re.search(r"avatars\.githubusercontent\.com/u/(\d+)", url)
    if match:
        out.append(f"https://github.com/u/{match.group(1)}.png?size=96")
        if mirror:
            out.append(f"{mirror}https://github.com/u/{match.group(1)}.png")
    seen: set[str] = set()
    uniq: list[str] = []
    for item in out:
        if item not in seen:
            seen.add(item)
            uniq.append(item)
    return uniq


def fetch_bytes(url: str, timeout: float = 12.0, settings: cfg.Settings | None = None) -> bytes:
    """抓一张图（头像 / README 配图）：多候选地址 + 内存 & 磁盘缓存。"""
    if not url:
        return b""
    grabbed = _AVATAR_CACHE.get(url)
    if grabbed is not None:
        return grabbed

    digest = hashlib.md5(url.encode("utf-8")).hexdigest()
    cached = cfg.cache_dir("images") / f"{digest}.bin"
    if cached.is_file() and cached.stat().st_size > 0:
        data = cached.read_bytes()
        _AVATAR_CACHE.put(url, data)
        return data

    proxies = {}
    if settings and settings.proxy:
        proxies = {"http": settings.proxy, "https": settings.proxy}

    last_exc: Exception | None = None
    for candidate in image_sources(url, settings):
        try:
            resp = requests.get(
                candidate,
                timeout=(4.0, timeout),
                proxies=proxies,
                headers={"User-Agent": USER_AGENT, "Accept": "image/*,*/*"},
                allow_redirects=True,
            )
            if resp.status_code >= 400 or not resp.content:
                last_exc = ApiError(f"HTTP {resp.status_code}")
                continue
        except requests.RequestException as exc:
            last_exc = exc
            continue
        data = resp.content
        try:
            cached.write_bytes(data)
        except OSError:
            pass
        _AVATAR_CACHE.put(url, data)
        return data

    if isinstance(last_exc, requests.RequestException):
        raise last_exc
    if last_exc is not None:
        raise last_exc
    return b""


def clear_image_cache() -> int:
    _AVATAR_CACHE.clear()
    folder = cfg.cache_dir("images")
    count = 0
    for item in folder.glob("*.bin"):
        try:
            item.unlink()
            count += 1
        except OSError:
            pass
    return count


def md_image_rewrite(html: str, full_name: str, branch: str = "main") -> str:
    """把 README 里的相对图片地址改写成 raw.githubusercontent.com 绝对地址。"""
    pattern = re.compile(r'(<img[^>]+src=")([^"]+)(")', re.IGNORECASE)

    def repl(match: re.Match) -> str:
        src = match.group(2)
        if src.startswith(("http://", "https://", "data:")):
            return match.group(0)
        cleaned = src.lstrip("./")
        return f'{match.group(1)}https://raw.githubusercontent.com/{full_name}/{branch}/{cleaned}{match.group(3)}'

    return pattern.sub(repl, html)


def markdown_to_html(text: str, full_name: str, branch: str, palette: dict[str, str], allow_images: bool = True) -> str:
    """README Markdown → 适合 QTextBrowser 的 HTML。"""
    if not text.strip():
        return ""
    text = text[:40000]
    from .rst import looks_like_rst, to_html as rst_to_html

    if looks_like_rst(text):
        # README.rst（OBS Studio 这类老项目）：走 RST 转换，别再按 Markdown 直接吐源码
        body = rst_to_html(text)
    else:
        try:
            import markdown as md_lib

            body = md_lib.markdown(
                text,
                extensions=["fenced_code", "tables", "sane_lists"],
                output_format="html5",
            )
        except Exception:  # noqa: BLE001 - 没有 markdown 库时退化为纯文本
            body = "<pre>" + text.replace("&", "&amp;").replace("<", "&lt;") + "</pre>"

    sizes = {1: 21, 2: 18, 3: 16, 4: 14, 5: 13, 6: 13}
    body = re.sub(
        r"<h([1-6])(\s[^>]*)?>",
        lambda m: f'<h{m.group(1)} style="font-size:{sizes[int(m.group(1))]}px"'
        + (m.group(2) or "")
        + ">",
        body,
    )
    if allow_images:
        body = md_image_rewrite(body, full_name, branch)
    else:
        # 图片关闭时留一个不抢眼的灰字占位，并去掉包裹它的空链接样式
        ph = f'<span style="color:{palette["muted"]}">[图片]</span>'
        body = re.sub(r"<img[^>]*>", ph, body, flags=re.IGNORECASE)
        body = re.sub(r'<a\b[^>]*>\s*(' + re.escape(ph) + r')\s*</a>', r"\1", body, flags=re.IGNORECASE)

    return (
        '<html><head><meta charset="utf-8"></head><body style="margin:0">'
        + body
        + "</body></html>"
    )
