"""远端应用目录：商店数据分两半 —— 内置目录在包里，用户上架的放 GitHub 仓库。

工作方式：
    包内 ghas/data/catalog.json  →  1500+ 个精选应用（离线可用，永远先出结果）
    GitHub 仓库 apps.json        →  用户手动上架的增量条目（启动后台静默拉取，合并进内存目录）

为什么要拆：
    内置目录跟着安装包走，改不了；用户上架的应用必须能「发一次、所有客户端都看到」，
    所以放在一个公共数据仓库里，客户端只读（免 Token），上传才需要令牌。

上传走 GitHub Contents API：GET 拿 sha → 追加一条 → PUT 提交。
仓库是公开的，任何人都能读；写必须带自己的 PAT（发布令牌），客户端不内置任何密钥。
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .api import Repo
from .config import _atomic_write, home_dir

CATALOG_REPO = "ResQasn/ghas-catalog"
CATALOG_FILE = "apps.json"
CATALOG_BRANCH = "main"
RAW_PREFIXES = (
    "https://raw.githubusercontent.com",
    "https://gh-proxy.com/https://raw.githubusercontent.com",
    "https://ghproxy.net/https://raw.githubusercontent.com",
)
API_ROOT = "https://api.github.com"
SYNC_TTL = 6 * 3600          # 6 小时内不重复拉，除非强制


def cache_path() -> Path:
    return home_dir() / "remote_catalog.json"


@dataclass
class RemoteState:
    apps: list[dict] = field(default_factory=list)
    fetched_at: float = 0.0
    etag: str = ""
    error: str = ""


# ---------------------------------------------------------------------- 读
def load_cache() -> RemoteState:
    path = cache_path()
    if not path.is_file():
        return RemoteState()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return RemoteState()
    if not isinstance(data, dict):
        return RemoteState()
    apps = data.get("apps") or []
    return RemoteState(
        apps=[a for a in apps if isinstance(a, dict) and a.get("full_name")],
        fetched_at=float(data.get("fetched_at") or 0),
        etag=data.get("etag") or "",
    )


def save_cache(state: RemoteState) -> None:
    _atomic_write(
        cache_path(),
        json.dumps(
            {"apps": state.apps, "fetched_at": state.fetched_at, "etag": state.etag},
            ensure_ascii=False,
        ),
    )


def _raw_url(prefix: str) -> str:
    return f"{prefix}/{CATALOG_REPO}/{CATALOG_BRANCH}/{CATALOG_FILE}"


def fetch(force: bool = False, timeout: int = 12) -> RemoteState:
    """拉远端 apps.json（多线路 + ETag）。失败返回本地缓存，不抛。"""
    state = load_cache()
    if not force and time.time() - state.fetched_at < SYNC_TTL and state.apps:
        return state
    headers = {"User-Agent": "GitHubAppStore", "Accept": "application/json"}
    if state.etag:
        headers["If-None-Match"] = state.etag
    last_error = ""
    for prefix in RAW_PREFIXES:
        req = urllib.request.Request(_raw_url(prefix), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", "replace")
                etag = resp.headers.get("ETag") or ""
            data = json.loads(body)
            apps = data.get("apps") if isinstance(data, dict) else data
            if not isinstance(apps, list):
                raise ValueError("apps.json 结构不对")
            state = RemoteState(
                apps=[a for a in apps if isinstance(a, dict) and a.get("full_name")],
                fetched_at=time.time(),
                etag=etag,
            )
            save_cache(state)
            return state
        except urllib.error.HTTPError as exc:
            if exc.code == 304:  # 没变
                state.fetched_at = time.time()
                save_cache(state)
                return state
            last_error = f"{exc.code} {exc.reason}"
        except Exception as exc:  # noqa: BLE001
            last_error = type(exc).__name__
    state.error = last_error or "网络不可用"
    return state


# ---------------------------------------------------------------------- 转模型
def to_repo(app: dict) -> Repo:
    full_name = str(app.get("full_name") or "")
    owner = full_name.split("/")[0] if "/" in full_name else ""
    topics = app.get("topics") or []
    return Repo(
        full_name=full_name,
        name=str(app.get("name") or full_name.split("/")[-1]),
        owner=owner,
        avatar=str(app.get("avatar") or ""),
        description=str(app.get("description") or ""),
        stars=int(app.get("stars") or 0),
        forks=int(app.get("forks") or 0),
        language=str(app.get("language") or ""),
        topics=[t for t in topics if isinstance(t, str)][:8],
        html_url=f"https://github.com/{full_name}",
    )


def merge_into(repos: list[Repo], existing: set[str]) -> list[Repo]:
    """把远端条目并进来，返回新增的那些（已存在的不动）。"""
    added: list[Repo] = []
    for app in load_cache().apps:
        full_name = str(app.get("full_name") or "")
        key = full_name.lower()
        if not full_name or key in existing:
            continue
        existing.add(key)
        added.append(to_repo(app))
    return added


# ---------------------------------------------------------------------- 写
class UploadError(Exception):
    pass


def _api(path: str, token: str, payload: dict | None = None, method: str = "GET") -> dict:
    url = path if path.startswith("http") else API_ROOT + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "GitHubAppStore",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = resp.read().decode("utf-8", "replace")
        return json.loads(body) if body.strip() else {}
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = json.loads(exc.read().decode("utf-8", "replace")).get("message", "")
        except Exception:  # noqa: BLE001
            pass
        raise UploadError(f"{exc.code} {detail or exc.reason}") from exc
    except Exception as exc:  # noqa: BLE001
        raise UploadError(f"网络错误：{type(exc).__name__}") from exc


def upload_app(token: str, app: dict) -> tuple[bool, str]:
    """把一条应用写进公共目录。返回 (是否成功, 提示语)。

    先拉一次远端（拿最新内容与 sha，避免覆盖别人刚提交的），查重后再 PUT。
    """
    token = (token or "").strip()
    if not token:
        return False, "上传需要发布令牌：设置 → 发布 → GitHub 发布令牌"
    full_name = str(app.get("full_name") or "")
    if "/" not in full_name:
        return False, "仓库地址要写成 owner/repo"
    import base64

    path = f"/repos/{CATALOG_REPO}/contents/{CATALOG_FILE}"
    current: list[dict] = []
    sha = ""
    try:
        meta = _api(path, token)
        sha = meta.get("sha") or ""
        content = meta.get("content") or ""
        if content:
            raw = base64.b64decode(content.replace("\n", "")).decode("utf-8")
            data = json.loads(raw) if raw.strip() else {}
            current = data.get("apps") if isinstance(data, dict) else (data or [])
            if not isinstance(current, list):
                current = []
    except UploadError as exc:
        if "404" not in str(exc):
            return False, f"读远端目录失败：{exc}"
    if any(str(a.get("full_name", "")).lower() == full_name.lower() for a in current):
        return False, "商店里已经有这个应用了，不用再传"
    current.append(app)
    payload = {
        "message": f"add: {full_name}",
        "content": base64.b64encode(
            json.dumps({"apps": current, "count": len(current), "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ")},
                       ensure_ascii=False, indent=1).encode()
        ).decode(),
        "branch": CATALOG_BRANCH,
    }
    if sha:
        payload["sha"] = sha
    try:
        _api(path, token, payload, "PUT")
    except UploadError as exc:
        return False, f"上传失败：{exc}"
    # 本地立刻生效，不必等下一次同步
    state = load_cache()
    state.apps.append(app)
    state.fetched_at = time.time()
    save_cache(state)
    return True, "上传成功，其他客户端下次启动会自动同步"


__all__ = [
    "CATALOG_REPO",
    "RemoteState",
    "UploadError",
    "fetch",
    "load_cache",
    "merge_into",
    "save_cache",
    "to_repo",
    "upload_app",
]
