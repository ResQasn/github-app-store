"""把 PySide6 版的新代码同步到本目录（PyQt5 版）：复制 → 机械转换。

    cd github-appstore-qt5 && python3 tools/sync_from_pyside6.py

反向（本目录 → PySide6 版）用 tools/port_to_pyside6.py。两边这样就能一直对齐：
新功能只写一边，跑一条命令，另一边自动跟上。
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # github-appstore-qt5
SRC = ROOT.parent / "github-appstore"                  # PySide6 版


def collect() -> list[str]:
    files = ["run.py"]
    files += [str(p.relative_to(SRC)) for p in sorted((SRC / "ghas").rglob("*.py")) if "__pycache__" not in str(p)]
    return files


def main() -> int:
    if not SRC.is_dir():
        print(f"找不到 PySide6 版目录：{SRC}")
        return 2

    files = collect()
    copied = 0
    for rel in files:
        src = SRC / rel
        dst = ROOT / rel
        if not src.is_file():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1
    print(f"复制 {copied} 个文件：{SRC} → {ROOT}")

    script = ROOT / "tools" / "port_to_pyqt5.py"
    result = subprocess.run([sys.executable, str(script)], cwd=str(ROOT), capture_output=True, text=True)
    print(result.stdout.strip())
    if result.returncode != 0:
        print(result.stderr.strip(), file=sys.stderr)
        return result.returncode
    print("已转换成 PyQt5 写法 ✓")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
