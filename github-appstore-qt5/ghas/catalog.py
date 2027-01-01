"""内置应用目录（1000 个应用）+ 每 15 小时上新。

目录随程序分发（ghas/data/catalog.json），浏览、分类、排序、本地搜索全部在内存里完成，
不发任何网络请求；只有进入详情页才去请求 GitHub。
"""

from __future__ import annotations

import json
import random
import time
from datetime import datetime
from pathlib import Path

from .api import Repo
from .config import _atomic_write, home_dir
from .constants import FEATURED_REPOS

DATA_FILE = Path(__file__).resolve().parent / "data" / "catalog.json"

INTERVAL_HOURS = 15

def _android_only(repo) -> bool:
    """纯安卓应用对桌面用户没意义，剔掉。"""
    text = f"{repo.name} {repo.description}".lower()
    if "android" not in text:
        return False
    return not any(k in text for k in ("windows", "macos", "mac os", "linux", "desktop"))


_APPY = __import__("re").compile(
    r"\b(desktop|editor|player|manager|viewer|explorer|studio|client|browser|terminal|"
    r"notepad|notes|reader|writer|tracker|converter|downloader|screenshot|clipboard|"
    r"launcher|wallpaper|gui|app|application|renamer|backup|cleaner|monitor)\b",
    __import__("re").I,
)

_NOISY = __import__("re").compile(
    r"\b(script|scripts|dotfiles|configs?|cheatsheet|tutorial|course|template|boilerplate|"
    r"awesome|collection|component|components|hooks?|library|lib|sdk|ui kit|"
    r"react|vue|angular|svelte|next\.js|nuxt|flutter|wasm)\b",
    __import__("re").I,
)
PER_TICK = 2
MAX_CATCHUP = 10  # 一次最多补 10 个，避免长期未启动后刷屏


class Catalog:
    """全部应用（内存索引）。"""

    def __init__(self, path: Path | None = None):
        self.path = path or DATA_FILE
        self.entries: list[Repo] = []
        self.base: list[Repo] = []
        self.cats: dict[str, list[str]] = {}
        self.generated_at = ""
        self.version = 0
        self._by_name: dict[str, Repo] = {}
        self._hay: dict[str, str] = {}
        self._query_cache: dict[tuple, list[Repo]] = {}
        self.load()

    # ------------------------------------------------------------------ 载入
    def load(self) -> None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            payload = {}
        apps = payload.get("apps") or []
        entries: list[Repo] = []
        cats: dict[str, list[str]] = {}
        for item in apps:
            full = item.get("full_name") or ""
            if not full:
                continue
            repo = Repo(
                full_name=full,
                name=item.get("name") or full.split("/")[-1],
                owner=item.get("owner") or full.split("/")[0],
                avatar=item.get("avatar") or "",
                description=item.get("desc") or "",
                stars=int(item.get("stars") or 0),
                forks=int(item.get("forks") or 0),
                language=item.get("lang") or "",
                topics=list(item.get("topics") or []),
                license=item.get("license") or "",
                pushed_at=item.get("pushed") or "",
                html_url=f"https://github.com/{full}",
            )
            entries.append(repo)
            cats[full.lower()] = list(item.get("cats") or [])
        self.base = entries
        self.cats = cats
        self.generated_at = payload.get("generated_at") or ""
        self.version = int(payload.get("version") or 1)
        self.refresh_local()

    def refresh_local(self) -> None:
        """把用户自己上架的 app 合进目录：上架完立刻能在搜索 / 分类里看到。

        清单放在 ~/published.json（发布页写的那个文件），这里直接读，避免模块互相 import。
        """
        local: list[Repo] = []
        try:
            payload = json.loads((home_dir() / "published.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            payload = {}
        for item in payload.get("apps") or []:
            if not isinstance(item, dict):
                continue
            full = (item.get("full_name") or "").strip()
            if not full:
                continue
            owner, _, name = full.partition("/")
            local.append(
                Repo(
                    full_name=full,
                    name=item.get("name") or (name or full),
                    owner=item.get("owner") or owner,
                    avatar=item.get("avatar") or "",
                    description=item.get("desc") or "",
                    stars=int(item.get("stars") or 0),
                    html_url=f"https://github.com/{full}",
                )
            )
            self.cats[full.lower()] = [item.get("category") or "dev"]

        merged: list[Repo] = []
        seen: set[str] = set()
        for repo in list(local) + list(self.base):
            key = repo.full_name.lower()
            if key in seen:
                continue
            seen.add(key)
            merged.append(repo)

        # 远端目录（公共数据仓库里用户上架的条目）也一起并进来：
        # 读的是已缓存的 remote_catalog.json，不在这里发网络请求，启动路径保持零等待。
        try:
            from . import remote as _remote

            for app in _remote.load_cache().apps:
                full = (app.get("full_name") or "").strip()
                key = full.lower()
                if not full or key in seen:
                    continue
                seen.add(key)
                merged.append(_remote.to_repo(app))
                self.cats[key] = [app.get("category") or "dev"]
        except Exception:  # noqa: BLE001 - 远端目录坏掉也不能挡住本地目录
            pass

        self.entries = merged
        self._by_name = {r.full_name.lower(): r for r in merged}
        self._hay.clear()
        self._query_cache.clear()

    @property
    def count(self) -> int:
        return len(self.entries)

    def apply_remote(self, state) -> int:
        """后台同步完远端目录后调用：把新条目补进来，返回新增数量。"""
        from . import remote as _remote

        before = len(self.entries)
        for app in state.apps:
            full = (app.get("full_name") or "").strip()
            key = full.lower()
            if not full or key in self._by_name:
                continue
            repo = _remote.to_repo(app)
            self.entries.append(repo)
            self._by_name[key] = repo
            self.cats[key] = [app.get("category") or "dev"]
        added = len(self.entries) - before
        if added:
            self._hay.clear()
            self._query_cache.clear()
        return added

    def get(self, full_name: str) -> Repo | None:
        return self._by_name.get((full_name or "").lower())

    # ------------------------------------------------------------------ 查询
    def categories_of(self, repo: Repo) -> list[str]:
        cats = self.cats.get(repo.full_name.lower())
        if cats:
            return cats
        return _guess_cats(repo)

    def featured(self) -> list[Repo]:
        """编辑精选：目录里命中的 + 缺失时实时补的占位（由页面另行请求）。"""
        out: list[Repo] = []
        for name in FEATURED_REPOS:
            repo = self.get(name)
            if repo is not None:
                out.append(repo)
        return out

    def featured_missing(self) -> list[str]:
        return [n for n in FEATURED_REPOS if self.get(n) is None]

    def query(
        self,
        category: str = "all",
        sort: str = "stars",
        text: str = "",
        limit: int | None = None,
    ) -> list[Repo]:
        items = self.entries
        if category and category != "all":
            items = [r for r in items if category in self.categories_of(r)]
        needle = (text or "").strip().lower()
        cache_key = (category or "all", sort, needle, limit)
        cached = self._query_cache.get(cache_key)
        if cached is not None:
            return list(cached)
        if needle:
            # 一次性拼好的 haystack：比每次三个 `in` 快得多，敲字时能明显感到顺
            items = [r for r in items if needle in self._haystack(r)]
        if sort == "updated":
            items = sorted(items, key=lambda r: (r.pushed_at or "", r.stars), reverse=True)
        else:
            items = sorted(items, key=lambda r: r.stars, reverse=True)
        result = items[:limit] if limit else items
        if len(self._query_cache) > 24:
            self._query_cache.clear()
        self._query_cache[cache_key] = result
        return list(result)

    def _haystack(self, repo: Repo) -> str:
        blob = self._hay.get(repo.full_name)
        if blob is None:
            blob = " ".join(
                [repo.full_name, repo.name or "", repo.description or "", " ".join(repo.topics)]
            ).lower()
            self._hay[repo.full_name] = blob
        return blob

    def category_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for repo in self.entries:
            for cat in self.categories_of(repo):
                counts[cat] = counts.get(cat, 0) + 1
        return counts


_CAT_WORDS = {
    "dev": ("editor", "ide", "code", "git", "terminal", "developer", "sql", "database"),
    "ai": ("ai", "llm", "gpt", "chat", "model", "machine-learning", "diffusion"),
    "media": ("video", "audio", "music", "player", "image", "photo", "media", "stream"),
    "office": ("note", "markdown", "pdf", "office", "productivity", "todo", "wiki", "task"),
    "system": ("system", "file", "clipboard", "screenshot", "monitor", "window", "desktop", "disk"),
    "network": ("proxy", "vpn", "network", "download", "torrent", "ssh", "browser", "remote"),
    "security": ("security", "password", "encrypt", "privacy", "vault", "auth"),
    "design": ("design", "draw", "graphic", "paint", "vector", "3d", "cad", "font"),
    "game": ("game", "emulator", "steam", "retro", "minecraft"),
    "edu": ("learn", "anki", "flashcard", "dictionary", "education", "math"),
}


def _guess_cats(repo: Repo) -> list[str]:
    blob = f"{repo.name} {repo.description} {' '.join(repo.topics)}".lower()
    out = [key for key, words in _CAT_WORDS.items() if any(w in blob for w in words)]
    return out[:2]


# ---------------------------------------------------------------------------
# 上新：每 15 小时 2 个
# ---------------------------------------------------------------------------


class Arrivals:
    """记录已上新过的应用，按 15 小时节拍补充。"""

    def __init__(self, catalog: Catalog):
        self.catalog = catalog
        self.path = home_dir() / "arrivals.json"
        self.last_at: float = 0.0
        self.seen: list[str] = []
        self.items: list[dict] = []
        self.load()

    # ------------------------------------------------------------------
    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        self.last_at = float(data.get("last_at") or 0)
        self.seen = [s for s in (data.get("seen") or []) if isinstance(s, str)]
        self.items = [i for i in (data.get("items") or []) if isinstance(i, dict)]

    def save(self) -> None:
        _atomic_write(
            self.path,
            json.dumps(
                {"last_at": self.last_at, "seen": self.seen[-4000:], "items": self.items[-60:]},
                ensure_ascii=False,
            ),
        )

    # ------------------------------------------------------------------
    def pending(self) -> int:
        """距离下一次上新还剩多少秒（0 表示该上新了）。"""
        if not self.last_at:
            return 0
        return max(0.0, self.last_at + INTERVAL_HOURS * 3600 - time.time())

    def tick(self) -> int:
        """按节拍补上新，返回本次新增数量。"""
        now = time.time()
        if not self.last_at:
            self.last_at = now - INTERVAL_HOURS * 3600  # 首次启动立刻上新 2 个
        elapsed = now - self.last_at
        if elapsed < INTERVAL_HOURS * 3600:
            return 0
        steps = int(elapsed // (INTERVAL_HOURS * 3600))
        steps = max(1, min(steps, MAX_CATCHUP // PER_TICK))
        added = self._pick(steps * PER_TICK, now)
        self.last_at += steps * INTERVAL_HOURS * 3600
        self.save()
        return added

    def _pick(self, count: int, now: float) -> int:
        seen = set(self.seen)
        pool = [r for r in self.catalog.entries if r.full_name.lower() not in seen]
        if len(pool) < count:  # 全部上新过，从头轮一轮
            self.seen = []
            pool = list(self.catalog.entries)
        rng = random.Random(int(now // 3600) ^ len(self.seen))
        # 优先 5k~80k star：有知名度但又不是人人都刷到的头部项目
        mid = [
            r
            for r in pool
            if 5000 <= r.stars <= 80000 and not _NOISY.search(f"{r.name} {r.description}")
        ]
        # 再收一层：优先「看起来就是桌面应用」的（描述里有 app/editor/player 等线索词）
        appy = [
            r
            for r in mid
            if _APPY.search(f"{r.name} {r.description}") and not _android_only(r)
        ]
        bucket = appy if len(appy) >= count else (mid or pool)
        picks = rng.sample(bucket, min(count, len(bucket)))
        for repo in picks:
            self.seen.append(repo.full_name.lower())
            self.items.append(
                {
                    "repo": repo.full_name,
                    "at": datetime.now().isoformat(timespec="seconds"),
                }
            )
        return len(picks)

    def recent(self, limit: int = 4) -> list[tuple[Repo, str]]:
        out: list[tuple[Repo, str]] = []
        seen: set[str] = set()
        for item in reversed(self.items):
            full = (item.get("repo") or "").lower()
            if not full or full in seen:
                continue
            repo = self.catalog.get(full)
            if repo is None:
                continue
            seen.add(full)
            out.append((repo, item.get("at") or ""))
            if len(out) >= limit:
                break
        return out

    def is_new(self, full_name: str) -> bool:
        key = (full_name or "").lower()
        return any((i.get("repo") or "").lower() == key for i in self.items[-30:])
