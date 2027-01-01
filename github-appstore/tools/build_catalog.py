"""构建内置应用目录（1000 个桌面应用）。

    python tools/build_catalog.py [--api https://gh-proxy.com/https://api.github.com]

按多个 topic 抓取 GitHub 仓库，去重、过滤掉教程/清单类仓库，按 Star 排序取前 1000，
并预计算分类，输出到 ghas/data/catalog.json（随程序分发，运行时零请求）。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ghas" / "data" / "catalog.json"

# 应用型 topic：仓库本身就是桌面程序
APP_TOPICS = {
    "desktop-app": 8,
    "desktop-application": 5,
    "electron-app": 5,
    "tauri-app": 5,
    "qt5": 3,
    "gtk3": 3,
}
# 功能型 topic：按用途分，几乎都是应用而不是库
FEATURE_TOPICS = {
    "markdown-editor": 3,
    "note-taking": 3,
    "video-player": 3,
    "music-player": 3,
    "image-viewer": 2,
    "file-manager": 3,
    "terminal-emulator": 3,
    "clipboard-manager": 2,
    "screenshot": 2,
    "download-manager": 2,
    "torrent": 2,
    "proxy": 3,
    "vpn": 2,
    "pdf": 2,
    "rss-reader": 2,
    "code-editor": 3,
    "database-gui": 2,
    "api-client": 2,
    "password-manager": 2,
    "media-player": 2,
    "wallpaper": 2,
    "launcher": 2,
    "text-editor": 3,
    "backup": 2,
}
PAGE_SIZE = 100
TARGET = 1000

# 明显不是「应用」的仓库
BAD_WORDS = re.compile(
    r"\b(awesome|curated|cheat ?sheet|roadmap|interview|tutorial|course|"
    r"boilerplate|starter|template|dotfiles|books?|papers?|blog|portfolio|"
    r"examples?|samples?|docs? site|handbook|guide)\b",
    re.I,
)
BAD_TOPICS = {"awesome", "awesome-list", "cheat-sheet", "tutorial", "learning", "books",
              "framework", "library", "sdk", "boilerplate", "template"}
# 明显是「库 / 框架 / 脚手架」而不是应用
LIB_WORDS = re.compile(
    r"\b(framework|library|\bsdk\b|toolkit|boilerplate|\bruntime\b|bundler|"
    r"binding|bindings|plugin for|wrapper for|component library|ui components|"
    r"for building|build .{0,20}apps|headless|middleware|\bcli tool for)\b",
    re.I,
)

CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("dev", ("ide", "editor", "code", "developer-tools", "programming", "compiler",
             "debugger", "terminal", "git", "vim", "neovim", "emacs", "api-client",
             "database", "sql", "devtools")),
    ("ai", ("ai", "llm", "machine-learning", "deep-learning", "gpt", "chatgpt",
            "stable-diffusion", "ollama", "agent", "openai", "neural-network",
            "text-to-image", "transformer", "inference")),
    ("media", ("video", "audio", "music", "player", "image", "photo", "ffmpeg",
               "streaming", "podcast", "subtitle", "media", "screen-recorder",
               "video-editor", "mp3", "youtube")),
    ("office", ("note", "notes", "note-taking", "markdown", "productivity", "todo",
                "task", "calendar", "office", "pdf", "wiki", "spreadsheet",
                "knowledge-base", "journal", "writing", "docs")),
    ("system", ("system", "monitor", "filesystem", "file-manager", "backup",
                "clipboard", "screenshot", "wallpaper", "launcher",
                "window-manager", "performance", "system-monitor", "disk",
                "desktop", "taskbar", "file-explorer")),
    ("network", ("vpn", "proxy", "network", "ssh", "torrent", "download", "http",
                 "dns", "p2p", "browser", "ftp", "websocket", "remote-desktop")),
    ("security", ("security", "encryption", "password", "privacy",
                  "penetration-testing", "reverse-engineering", "pentest",
                  "vulnerability", "cryptography", "2fa", "authenticator")),
    ("design", ("design", "graphics", "3d", "drawing", "figma", "vector",
                "image-editor", "cad", "photo-editing", "paint", "illustration")),
    ("game", ("game", "gaming", "emulator", "minecraft", "game-engine",
              "launcher-for-games", "steam", "retro")),
    ("edu", ("education", "learning", "flashcards", "anki", "language-learning",
             "dictionary", "math", "science")),
]

# 服务端 / 网页项目，不是可下载安装的桌面应用
SERVER_WORDS = re.compile(
    r"\b(web app(lication)?|self-?hosted|docker|kubernetes|helm chart|"
    r"backend|api server|web server|website|browser extension|chrome extension|"
    r"saas|dashboard for|nas)\b",
    re.I,
)

PLATFORM_HINTS = {
    "win": ("windows", "win32", "win64", "wpf", "winui", "uwp"),
    "mac": ("macos", "osx", "mac", "swift", "appkit"),
    "linux": ("linux", "gnome", "kde", "gtk", "wayland"),
}


def classify(topics: list[str], text: str) -> list[str]:
    blob = " ".join(topics).lower() + " " + (text or "").lower()
    cats = []
    for key, words in CATEGORY_RULES:
        if any(w in blob for w in words):
            cats.append(key)
    return cats[:3]


def is_noise(item: dict) -> bool:
    if item.get("archived") or item.get("fork") or item.get("disabled"):
        return True
    name = item.get("name") or ""
    desc = item.get("description") or ""
    if not desc:
        return True
    topics = [t.lower() for t in item.get("topics") or []]
    if BAD_TOPICS & set(topics):
        return True
    if BAD_WORDS.search(name.replace("-", " ")) or BAD_WORDS.search(desc[:90]):
        return True
    if LIB_WORDS.search(desc[:120]):
        return True
    if SERVER_WORDS.search(desc[:140]) or SERVER_WORDS.search(name.replace("-", " ")):
        return True
    if len(desc) < 12:
        return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="https://gh-proxy.com/https://api.github.com")
    args = ap.parse_args()

    session = requests.Session()
    session.headers.update(
        {"User-Agent": "ghas-catalog", "Accept": "application/vnd.github+json"}
    )

    pool: dict[str, dict] = {}
    plan = [(t, n, ">60") for t, n in APP_TOPICS.items()]
    plan += [(t, n, ">100") for t, n in FEATURE_TOPICS.items()]
    for topic, pages, min_stars in plan:
        for page in range(1, pages + 1):
            query = f"topic:{topic} stars:{min_stars}"
            try:
                resp = session.get(
                    f"{args.api}/search/repositories",
                    params={"q": query, "sort": "stars", "order": "desc",
                            "per_page": PAGE_SIZE, "page": page},
                    timeout=30,
                )
                if resp.status_code != 200:
                    print(f"  {topic} p{page}: HTTP {resp.status_code}", file=sys.stderr)
                    if resp.status_code == 403:
                        time.sleep(5)
                    continue
                items = resp.json().get("items") or []
            except Exception as exc:  # noqa: BLE001
                print(f"  {topic} p{page}: {exc}", file=sys.stderr)
                continue
            for item in items:
                full = item.get("full_name")
                if not full or full in pool:
                    continue
                if is_noise(item):
                    continue
                owner = (item.get("owner") or {}).get("login") or full.split("/")[0]
                topics = item.get("topics") or []
                pool[full] = {
                    "full_name": full,
                    "name": item.get("name") or full,
                    "owner": owner,
                    "desc": (item.get("description") or "").strip()[:180],
                    "stars": item.get("stargazers_count") or 0,
                    "forks": item.get("forks_count") or 0,
                    "lang": item.get("language") or "",
                    "topics": topics[:8],
                    "license": ((item.get("license") or {}).get("spdx_id") or ""),
                    "avatar": (item.get("owner") or {}).get("avatar_url") or "",
                    "pushed": (item.get("pushed_at") or "")[:10],
                    "cats": classify(topics, item.get("description")),
                }
            print(f"  {topic} p{page}: +{len(items)} (pool {len(pool)})", flush=True)
            time.sleep(0.35)

    apps = sorted(pool.values(), key=lambda a: -a["stars"])[:TARGET]
    for app in apps:
        if not app["cats"]:
            app["cats"] = ["dev"]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "count": len(apps),
        "apps": apps,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    per_cat: dict[str, int] = {}
    for app in apps:
        for cat in app["cats"]:
            per_cat[cat] = per_cat.get(cat, 0) + 1
    print(f"\ncatalog: {len(apps)} apps -> {OUT}")
    print("stars range:", apps[-1]["stars"], "~", apps[0]["stars"])
    print("per category:", per_cat)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
