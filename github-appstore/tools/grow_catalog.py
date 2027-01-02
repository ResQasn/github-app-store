"""把内置应用目录再扩 1000 个（1543 → 2500+）。

    GHAS_TOKEN=xxx python tools/grow_catalog.py [--target 2550]

做法：以现有 ghas/data/catalog.json 为底，按一批更宽的应用类 topic 继续抓 GitHub
（带 token，搜索接口 30 次/分钟），逐级降低 star 门槛直到凑够 target，去重、过滤
教程/清单/服务端/纯库，最后按 star 排序整体重写目录文件。

运行时零请求：抓完就是一份随程序分发的静态 JSON。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ghas" / "data" / "catalog.json"

sys.path.insert(0, str(ROOT))
from tools.build_catalog import CATEGORY_RULES, classify, is_noise  # noqa: E402

# 面更广的桌面应用 topic（按「确实是给人用的程序」筛）
TOPICS = [
    # 框架/平台类，命中率高
    "desktop-app", "desktop-application", "electron", "electron-app", "tauri", "tauri-app",
    "qt", "qt5", "qt6", "pyqt", "pyside", "gtk", "gtk3", "gtk4", "wxwidgets", "fltk",
    "avalonia", "wpf", "winforms", "winui", "uwp", "windows-app", "macos-app", "linux-app",
    "cross-platform", "cross-platform-app", "flutter-app", "android-app", "ios-app",
    # 内容/创作
    "markdown-editor", "text-editor", "code-editor", "ide", "editor", "note-taking", "notes",
    "wiki", "knowledge-base", "todo", "task-manager", "calendar", "kanban", "mindmap",
    "diagram", "drawing", "paint", "image-editor", "photo-editor", "vector-graphics",
    "3d", "3d-modeling", "cad", "animation", "video-editor", "audio-editor",
    "music", "music-player", "video-player", "media-player", "podcast", "radio",
    "streaming", "screen-recorder", "screenshot", "gif", "subtitle", "ocr", "pdf",
    "e-book", "ebook-reader", "comic", "reader",
    # 系统与工具
    "file-manager", "terminal", "terminal-emulator", "shell", "ssh", "sftp", "ftp",
    "remote-desktop", "vnc", "rdp", "virtualization", "emulator", "docker", "container",
    "system-monitor", "process-manager", "task-manager-app", "cleaner", "uninstaller",
    "backup", "sync", "cloud-storage", "file-sharing", "download-manager", "torrent",
    "proxy", "vpn", "firewall", "password-manager", "encryption", "clipboard",
    "clipboard-manager", "launcher", "wallpaper", "theme", "appimage", "portable",
    # 开发辅助
    "git", "git-gui", "github-client", "database", "sql", "sqlite", "redis", "mongodb",
    "api-client", "http-client", "rest-client", "postman", "json", "diff", "merge",
    "hex-editor", "regex", "debugger", "profiler", "log", "monitoring",
    # 网络与通讯
    "browser", "web-browser", "mail", "email-client", "chat", "messenger", "matrix",
    "discord", "telegram", "rss", "rss-reader", "feed-reader", "network",
    # 其他常用
    "productivity", "utility", "utilities", "tools", "tool", "desktop", "gui",
    "game", "game-launcher", "retro", "minecraft", "emulation",
]

BAD_WORDS = re.compile(
    r"\b(awesome|curated|cheat ?sheet|roadmap|interview|tutorial|course|"
    r"boilerplate|starter|template|dotfiles|books?|papers?|blog|portfolio|"
    r"examples?|samples?|handbook|guide|snippets?|playground)\b",
    re.I,
)
BAD_TOPICS = {"awesome", "awesome-list", "cheat-sheet", "tutorial", "learning", "books",
              "framework", "library", "sdk", "boilerplate", "template", "course"}
LIB_WORDS = re.compile(
    r"\b(library|sdk|bindings?|wrapper|api client library|plugin|extension for|"
    r"framework for|toolkit|middleware|header-only)\b",
    re.I,
)
SERVER_WORDS = re.compile(
    r"\b(server|backend|daemon for|api service|self-hosted service|web app|saas|"
    r"kubernetes operator|helm chart|terraform)\b",
    re.I,
)
PAGE_SIZE = 100


def api_get(session: requests.Session, api: str, query: str, page: int, tries: int = 3):
    for attempt in range(tries):
        try:
            r = session.get(
                f"{api}/search/repositories",
                params={"q": query, "sort": "stars", "order": "desc",
                        "per_page": PAGE_SIZE, "page": page},
                timeout=30,
            )
            if r.status_code == 200:
                return r.json().get("items") or []
            if r.status_code in (403, 429):
                wait = 30 if "rate" in r.text.lower() else 10
                print(f"    限流 {r.status_code}，等 {wait}s", flush=True)
                time.sleep(wait)
                continue
            if r.status_code == 422:
                return []
            print(f"    HTTP {r.status_code}", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"    {exc}", flush=True)
            time.sleep(3)
    return []


def to_app(item: dict) -> dict | None:
    full = item.get("full_name")
    if not full:
        return None
    owner = (item.get("owner") or {}).get("login") or full.split("/")[0]
    topics = item.get("topics") or []
    return {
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=2550)
    ap.add_argument("--api", default="https://api.github.com")
    ap.add_argument("--pages", type=int, default=3)
    args = ap.parse_args()

    data = json.loads(OUT.read_text(encoding="utf-8"))
    old = data.get("apps") or []
    pool: dict[str, dict] = {a["full_name"]: a for a in old}
    base = len(pool)
    print(f"现有 {base} 个，目标 {args.target}（要补 {args.target - base}）")

    tk = os.environ.get("GHAS_TOKEN", "")
    s = requests.Session()
    s.headers.update({"User-Agent": "ghas-catalog", "Accept": "application/vnd.github+json"})
    if tk:
        s.headers["Authorization"] = f"Bearer {tk}"

    # 门槛从高到低：先补高质量的，不够再降
    for min_stars in (">300", ">150", ">60", ">20"):
        if len(pool) >= args.target:
            break
        print(f"\n== stars {min_stars}")
        for topic in TOPICS:
            if len(pool) >= args.target:
                break
            for page in range(1, args.pages + 1):
                items = api_get(s, args.api, f"topic:{topic} stars:{min_stars}", page)
                if not items:
                    break
                added = 0
                for it in items:
                    app = to_app(it)
                    if not app:
                        continue
                    if app["full_name"] in pool:
                        continue
                    if not app["desc"] or len(app["desc"]) < 12:
                        continue
                    topics_l = [t.lower() for t in app["topics"]]
                    if BAD_TOPICS & set(topics_l):
                        continue
                    if BAD_WORDS.search(app["name"].replace("-", " ")) or BAD_WORDS.search(app["desc"][:90]):
                        continue
                    if LIB_WORDS.search(app["desc"][:120]):
                        continue
                    if SERVER_WORDS.search(app["desc"][:140]):
                        continue
                    if not app["cats"]:
                        app["cats"] = ["dev"]
                    pool[app["full_name"]] = app
                    added += 1
                print(f"  {topic} p{page}: +{added} (总 {len(pool)})", flush=True)
                time.sleep(2.2 if tk else 7.0)

    apps = sorted(pool.values(), key=lambda a: -a["stars"])
    cats = {a["full_name"]: a["cats"] for a in apps}
    per_cat: dict[str, int] = {}
    for arr in cats.values():
        for c in arr:
            per_cat[c] = per_cat.get(c, 0) + 1

    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "count": len(apps),
        "apps": apps,
        "version": (data.get("version") or 6) + 1,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"\n目录 {base} → {len(apps)} 个 → {OUT}")
    print("star 区间:", apps[-1]["stars"], "~", apps[0]["stars"])
    print("分类:", dict(sorted(per_cat.items(), key=lambda kv: -kv[1])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
