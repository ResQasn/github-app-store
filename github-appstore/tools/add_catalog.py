"""给内置目录补 500 个新应用（在现有 catalog.json 上增量追加，不重建）。

    python tools/add_catalog.py [--target 500] [--api https://api.github.com]

做法：拿一批新的 topic / 关键词去 GitHub Search 抓，
用 build_catalog 里同一套 is_noise + classify 过滤，去掉目录里已经有的，
按 Star 从高到低补够 --target 条，写回 ghas/data/catalog.json。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_catalog import classify, is_noise  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ghas" / "data" / "catalog.json"

# 这一批挑的是上一轮没覆盖到的方向：办公、影像、音频、系统工具、终端/网络、教育阅读、复古游戏等
EXTRA_TOPICS = [
    "gui-application", "desktop-environment", "windows-app", "macos-app", "linux-app",
    "electron", "tauri", "electron-app", "tauri-app", "flutter-desktop", "wpf", "winforms",
    "qt-gui", "gtk-application", "app", "portable", "portable-app", "usb", "offline",
    "standalone", "native-app", "desktop-tool", "utility-app", "tools", "utilities",
    "self-hosted", "homelab", "gui", "cross-platform", "image-editor", "photo-editor",
    "video-editor", "video-converter", "audio-editor", "audio-recorder", "screen-recorder",
    "screen-capture", "file-transfer", "file-sharing", "sync", "cloud-storage",
    "ssh-client", "ftp-client", "sftp", "hex-editor", "diff", "git-client",
    "sql-client", "database", "ssh", "emulator", "retro-gaming", "game-launcher",
    "system-monitor", "benchmark", "disk-usage", "uninstaller", "virtual-machine",
    "container", "pdf-reader", "ebook", "ebook-reader", "comics", "subtitle",
    "transcription", "text-to-speech", "ocr", "translation", "accessibility",
    "productivity", "todo", "calendar", "mindmap", "whiteboard", "kanban",
    "email-client", "rss", "feed-reader", "chat", "messenger", "browser",
    "password", "encryption", "vpn-client", "proxy-client", "network-analysis",
    "packet-capture", "speedtest", "dns", "firewall", "antivirus", "file-recovery",
    "disk-imaging", "batch-rename", "screenshot-tool", "color-picker", "font-manager",
    "icon", "theme", "wallpaper-engine", "widget", "dock", "window-manager",
    "markdown", "latex", "note", "wiki", "outliner", "spreadsheet", "slide",
    "diagram", "flowchart", "3d", "cad", "vector-graphics", "pixel-art",
]
EXTRA_KEYWORDS = [
    "desktop app", "desktop client", "portable app", "cross platform app",
    "media player", "code editor", "audio player", "image viewer", "file manager",
]

PAGE_SIZE = 100
SLEEP = 2.4


def fetch(session: requests.Session, api: str, query: str, page: int) -> list[dict]:
    try:
        resp = session.get(
            f"{api}/search/repositories",
            params={"q": query, "sort": "stars", "order": "desc",
                    "per_page": PAGE_SIZE, "page": page},
            timeout=30,
        )
        if resp.status_code != 200:
            print(f"    HTTP {resp.status_code} {query} p{page}", file=sys.stderr)
            if resp.status_code in (403, 429):
                time.sleep(20)
            return []
        return resp.json().get("items") or []
    except Exception as exc:  # noqa: BLE001
        print(f"    {exc}", file=sys.stderr)
        return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=500)
    ap.add_argument("--api", default="https://api.github.com")
    ap.add_argument("--token", default="")
    args = ap.parse_args()

    payload = json.loads(OUT.read_text(encoding="utf-8"))
    apps: list[dict] = payload.get("apps") or []
    known = {a.get("full_name", "").lower() for a in apps}
    print(f"现有目录 {len(apps)} 条")

    session = requests.Session()
    headers = {"User-Agent": "ghas-catalog", "Accept": "application/vnd.github+json"}
    if args.token:
        headers["Authorization"] = f"Bearer {args.token}"
    session.headers.update(headers)

    pool: dict[str, dict] = {}
    plan = [(f"topic:{t} stars:>300", 4) for t in EXTRA_TOPICS]
    plan += [(f"{k} in:name,description stars:>800", 1) for k in EXTRA_KEYWORDS]
    for query, pages in plan:
        if len(pool) >= args.target * 3:
            break
        for page in range(1, pages + 1):
            items = fetch(session, args.api, query, page)
            for item in items:
                full = item.get("full_name") or ""
                key = full.lower()
                if not full or key in known or key in pool:
                    continue
                if is_noise(item):
                    continue
                desc = (item.get("description") or "").strip()
                if not desc:
                    continue
                topics = item.get("topics") or []
                pool[key] = {
                    "full_name": full,
                    "name": item.get("name") or full,
                    "owner": (item.get("owner") or {}).get("login") or full.split("/")[0],
                    "desc": desc[:180],
                    "stars": item.get("stargazers_count") or 0,
                    "forks": item.get("forks_count") or 0,
                    "lang": item.get("language") or "",
                    "topics": topics[:8],
                    "license": ((item.get("license") or {}).get("spdx_id") or ""),
                    "avatar": (item.get("owner") or {}).get("avatar_url") or "",
                    "pushed": (item.get("pushed_at") or "")[:10],
                    "cats": classify(topics, desc),
                }
            time.sleep(SLEEP)
        print(f"  {query}: pool {len(pool)}", flush=True)

    fresh = sorted(pool.values(), key=lambda a: -a["stars"])[: args.target]
    for app in fresh:
        if not app["cats"]:
            app["cats"] = ["dev"]
    if not fresh:
        print("没抓到新应用")
        return 1

    merged = apps + fresh
    merged.sort(key=lambda a: -int(a.get("stars") or 0))
    payload["apps"] = merged
    payload["count"] = len(merged)
    payload["generated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    payload["version"] = int(payload.get("version") or 1) + 1
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"\n增量 {len(fresh)} 条 → 目录共 {len(merged)} 条，写入 {OUT}")
    print("星数区间:", fresh[-1]["stars"], "~", fresh[0]["stars"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
