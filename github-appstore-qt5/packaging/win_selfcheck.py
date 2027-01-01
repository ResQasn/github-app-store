"""安装后自检：在没有控制台的 Windows 上也留一份可排查的证据。

    runtime\\python.exe app\\win_selfcheck.py        # 打印到控制台
    runtime\\pythonw.exe app\\win_selfcheck.py       # 写 selfcheck.log

检查内容：Python 版本、Qt 版本、翻译推理库、内置目录、图标、数据目录可写。
"""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent


def collect() -> list[str]:
    lines: list[str] = []
    lines.append(f"python      {sys.version.split()[0]} ({sys.executable})")
    lines.append(f"frozen      {getattr(sys, 'frozen', False)}")

    try:
        from PyQt5.QtCore import QT_VERSION_STR, PYQT_VERSION_STR

        lines.append(f"PyQt5       {PYQT_VERSION_STR} / Qt {QT_VERSION_STR}")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"PyQt5       FAILED: {exc}")

    for mod in ("ctranslate2", "sentencepiece", "numpy", "requests", "markdown"):
        try:
            m = __import__(mod)
            lines.append(f"{mod:<11} {getattr(m, '__version__', '?')}")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"{mod:<11} MISSING: {exc}")

    catalog = APP_ROOT / "ghas" / "data" / "catalog.json"
    lines.append(f"catalog     {'ok' if catalog.exists() else 'MISSING'} {catalog}")

    ico = APP_ROOT / "assets" / "ghas.ico"
    lines.append(f"icon        {'ok' if ico.exists() else 'MISSING'} {ico}")

    home = Path(os.environ.get("GHAS_HOME") or Path.home() / ".github-appstore")
    try:
        home.mkdir(parents=True, exist_ok=True)
        probe = home / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        lines.append(f"data dir    ok   {home}")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"data dir    FAILED: {exc}")

    models = Path(os.environ.get("GHAS_MODELS") or home / "models")
    found = (models / "nllb-200-distilled-600M-ct2-int8" / "model.bin").exists()
    lines.append(f"model       {'ok' if found else 'not downloaded'} {models}")

    try:
        from ghas import nmt  # noqa: F401
        from ghas.catalog import Catalog
        from ghas.constants import API_ROUTES

        cat = Catalog()
        lines.append(f"ghas import ok, catalog entries {cat.count}, featured {len(cat.featured())}")
        lines.append(f"routes      {len(API_ROUTES)} 条")
        ok, why = nmt.available()
        lines.append(f"translator  {'模型可用' if ok else '未就绪'}：{why}")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"ghas import FAILED: {exc}")
        lines.append(traceback.format_exc())

    return lines


def main() -> int:
    text = "\n".join(collect())
    has_console = sys.stdout is not None and getattr(sys.stdout, "isatty", lambda: False)()
    if has_console or sys.stdout is not None:
        try:
            print(text)
        except Exception:  # noqa: BLE001
            pass
    log = APP_ROOT / "selfcheck.log"
    try:
        log.write_text(text + "\n", encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
