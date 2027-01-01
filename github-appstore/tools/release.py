#!/usr/bin/env python3
"""一键发布：源码 zip → git 提交/打 tag → GitHub Release 上传三件套。

用法（在项目根或任意目录）：
    python3 github-appstore/tools/release.py --zip          # 只生成源码包
    python3 github-appstore/tools/release.py --git          # 提交 + tag（需要 git remote 带 token）
    python3 github-appstore/tools/release.py --upload       # 建 Release 并上传资产
    python3 github-appstore/tools/release.py --all          # 全流程

约定（与 v1.2.1 一致）：Release 挂三个资产
    GitHubAppStore_v<VER>_Setup.exe             PySide6 版（Win10/11）
    GitHubAppStore_v<VER>_Setup_for_Win7.exe    PyQt5 版（Win7+）
    GitHubAppStore_v<VER>_source.zip            两版源码

token 从 /tmp/token.json 的 access_token 读取（GitHub CLI device-flow 授权）。
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent        # 项目根
PS6 = ROOT / "github-appstore"
QT5 = ROOT / "github-appstore-qt5"
REPO = "ResQasn/github-app-store"

SKIP_DIRS = {"__pycache__", ".git", "install", "dist", "build", "models",
             ".tmp-tool-results", ".idea", ".vscode", ".pytest_cache"}
SKIP_SUFFIX = {".exe", ".zip", ".pyc", ".pyo", ".part", ".log", ".tmp"}
SKIP_NAMES = {".DS_Store", "Thumbs.db"}


def version() -> str:
    sys.path.insert(0, str(PS6))
    from ghas.constants import APP_VERSION  # noqa: E402
    return APP_VERSION


def token() -> str:
    data = json.loads(Path("/tmp/token.json").read_text())
    return data.get("access_token") or data.get("token") or ""


def _walk(base: Path):
    for p in sorted(base.rglob("*")):
        rel = p.relative_to(base)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if p.is_dir() or p.suffix.lower() in SKIP_SUFFIX or p.name in SKIP_NAMES:
            continue
        yield p, rel


def make_zip() -> Path:
    ver = version()
    out = ROOT / f"GitHubAppStore_v{ver}_source.zip"
    if out.exists():
        out.unlink()
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in ("README.md", "LICENSE", ".gitignore"):
            p = ROOT / name
            if p.exists():
                z.write(p, name)
                n += 1
        for base in (PS6, QT5):
            for p, rel in _walk(base):
                z.write(p, f"{base.name}/{rel.as_posix()}")
                n += 1
    print(f"[zip] {n} 个文件 → {out.name}  {out.stat().st_size/1048576:.1f} MB")
    return out


def git_release(ver: str) -> None:
    def run(*args):
        print("[git]", " ".join(args))
        subprocess.run(args, cwd=ROOT, check=False)

    branch = subprocess.run(["git", "symbolic-ref", "--short", "HEAD"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip() or "main"
    run("git", "add", "-A")
    run("git", "commit", "-m", f"release: v{ver}")
    run("git", "tag", "-f", f"v{ver}")
    # 本地分支可能叫 master，远端默认分支是 main：显式 <本地>:<远端>
    run("git", "push", "origin", f"{branch}:main" if branch != "main" else "main")
    run("git", "push", "-f", "origin", f"v{ver}")


def upload(ver: str, assets: list[Path]) -> None:
    import urllib.request
    tk = token()
    api = f"https://api.github.com/repos/{REPO}/releases"

    def call(url: str, payload: dict | None = None, method: str = "GET"):
        req = urllib.request.Request(url, method=method,
                                     data=json.dumps(payload).encode() if payload else None,
                                     headers={"Authorization": f"Bearer {tk}",
                                              "Accept": "application/vnd.github+json",
                                              "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode() or "{}")

    rel = None
    for item in call(api):
        if item.get("tag_name") == f"v{ver}":
            rel = item
            break
    if rel is None:
        rel = call(api, {"tag_name": f"v{ver}", "name": f"v{ver}",
                         "body": release_notes(ver), "draft": False,
                         "prerelease": False}, "POST")
        print("[rel] 新建 Release", rel["id"])
    else:
        print("[rel] 复用 Release", rel["id"])

    for path in assets:
        url = f"https://uploads.github.com/repos/{REPO}/releases/{rel['id']}/assets?name={path.name}"
        data = path.read_bytes()
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Authorization": f"Bearer {tk}",
                                              "Content-Type": "application/octet-stream",
                                              "Content-Length": str(len(data))})
        print(f"[up] {path.name} {len(data)/1048576:.1f} MB …", flush=True)
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=1800) as r:
            res = json.loads(r.read().decode())
        print(f"[up] ok {res.get('size')} bytes  {time.time()-t0:.1f}s")


def release_notes(ver: str) -> str:
    notes = PS6 / "packaging" / f"RELEASE_v{ver}.md"
    if notes.exists():
        return notes.read_text(encoding="utf-8")
    return f"GitHub App Store v{ver}"


def main() -> None:
    args = set(sys.argv[1:]) or {"--all"}
    ver = version()
    print(f"[ver] {ver}")
    if "--zip" in args or "--all" in args:
        make_zip()
    if "--git" in args or "--all" in args:
        git_release(ver)
    if "--upload" in args or "--all" in args:
        assets = [PS6 / "packaging" / f"GitHubAppStore_v{ver}_Setup.exe",
                  QT5 / "packaging" / f"GitHubAppStore_v{ver}_Setup_for_Win7.exe",
                  ROOT / f"GitHubAppStore_v{ver}_source.zip"]
        missing = [p.name for p in assets if not p.exists()]
        if missing:
            print("[err] 缺文件:", ", ".join(missing))
            return
        upload(ver, assets)


if __name__ == "__main__":
    main()
