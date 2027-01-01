"""自检 Windows 便携目录是否齐全（安装包打之前跑一遍）。

    python3 tools/check_win_bundle.py --root /tmp/pkg/app

检查项：
  · python.exe / pythonw.exe / python312.dll / python312._pth 与 site-packages 生效
  · PySide6（QtWidgets 扩展 + Qt6Core/Qt6Widgets dll + VC 运行库）
  · ctranslate2 / sentencepiece / numpy 的原生扩展
  · 程序源码（run.py、ghas/、内置目录 catalog.json）
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

FAILS: list[str] = []


def need(root: Path, *rel: str) -> None:
    path = root.joinpath(*rel)
    ok = path.exists()
    print(("  ok   " if ok else "  MISS ") + "/".join(rel))
    if not ok:
        FAILS.append("/".join(rel))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/tmp/pkg/app")
    args = ap.parse_args()
    root = Path(args.root)
    if not root.is_dir():
        print(f"没有 {root}", file=sys.stderr)
        return 2
    site = ("python", "Lib", "site-packages")

    print("== Python 运行时")
    need(root, "python", "python.exe")
    need(root, "python", "pythonw.exe")
    need(root, "python", "python312.dll")
    need(root, "python", "python312.zip")
    need(root, "python", "python312._pth")
    pth = root / "python" / "python312._pth"
    if pth.is_file():
        body = pth.read_text(encoding="utf-8", errors="replace")
        has_site = "import site" in body and "site-packages" in body
        print(("  ok   " if has_site else "  WARN ") + "_pth 已开启 site-packages")
        if not has_site:
            FAILS.append("_pth 未开启 site-packages")

    print("== Qt / PySide6")
    need(root, *site, "PySide6", "__init__.py")
    need(root, *site, "PySide6", "QtWidgets.pyd")
    need(root, *site, "PySide6", "QtCore.pyd")
    need(root, *site, "PySide6", "Qt6Core.dll")
    need(root, *site, "PySide6", "Qt6Widgets.dll")
    need(root, *site, "PySide6", "Qt6Gui.dll")
    need(root, *site, "PySide6", "msvcp140.dll")
    need(root, *site, "PySide6", "vcruntime140.dll")
    need(root, *site, "shiboken6", "Shiboken.pyd")

    print("== 翻译运行库")
    need(root, *site, "ctranslate2", "__init__.py")
    has_ct2 = any(p.name.lower() in ("_ext.pyd", "ctranslate2.dll", "libctranslate2.dll")
                  for p in (root.joinpath(*site, "ctranslate2")).rglob("*")) if root.joinpath(*site, "ctranslate2").is_dir() else False
    print(("  ok   " if has_ct2 else "  MISS ") + "ctranslate2 原生扩展")
    if not has_ct2:
        FAILS.append("ctranslate2 原生扩展")
    need(root, *site, "sentencepiece", "__init__.py")
    sp_pyd = list(root.joinpath(*site, "sentencepiece").glob("*.pyd")) if root.joinpath(*site, "sentencepiece").is_dir() else []
    print(("  ok   " if sp_pyd else "  MISS ") + "sentencepiece 原生扩展")
    if not sp_pyd:
        FAILS.append("sentencepiece 原生扩展")
    need(root, *site, "numpy", "__init__.py")
    np_pyd = list(root.joinpath(*site, "numpy").rglob("*.pyd")) if root.joinpath(*site, "numpy").is_dir() else []
    print(("  ok   " if np_pyd else "  MISS ") + f"numpy 原生扩展（{len(np_pyd)} 个）")
    if not np_pyd:
        FAILS.append("numpy 原生扩展")

    print("== 程序本体")
    need(root, "run.py")
    need(root, "ghas", "__init__.py")
    need(root, "ghas", "nmt.py")
    need(root, "ghas", "api.py")
    need(root, "ghas", "data", "catalog.json")
    need(root, "ghas", "ui", "main_window.py")
    need(root, "ghas.ico")

    print("== 纯 Python 依赖")
    for pkg in ("requests", "markdown", "urllib3", "certifi", "idna", "charset_normalizer"):
        need(root, *site, pkg, "__init__.py")

    size = sum(f.stat().st_size for f in root.rglob("*") if f.is_file())
    files = sum(1 for f in root.rglob("*") if f.is_file())
    print(f"\n{files} 个文件，{size / 1024 / 1024:.0f} MB")
    if FAILS:
        print("缺项：" + "，".join(FAILS))
        return 1
    print("自检全部通过 ✓")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
