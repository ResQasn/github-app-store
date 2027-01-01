"""组装 Windows 便携版目录（给 NSIS 安装包用）。

    pip download --dest /tmp/winwheels --only-binary=:all: --platform win_amd64 \
        --python-version 312 --implementation cp \
        PySide6-Essentials shiboken6 ctranslate2 sentencepiece numpy
    pip download --dest /tmp/winwheels --only-binary=:all: --platform win_amd64 \
        --python-version 312 --implementation cp requests Markdown

    python3 tools/build_win_portable.py --pyzip /tmp/py.zip --wheels /tmp/winwheels --out /tmp/pkg/app

产物结构（NSIS 只需 File /r 整个 app 目录）：

    app/
      python/            python.exe / pythonw.exe + 标准库 + site-packages（PySide6、ctranslate2…）
      ghas/              程序源码与内置目录
      run.py
      README.md
      requirements.txt
"""

from __future__ import annotations

import argparse
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PTH_BODY = """python312.zip
.
Lib\\site-packages

# 让 site-packages 生效（embed 版默认关闭）
import site
"""


def unpack(archive: Path, dest: Path) -> int:
    count = 0
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if "__pycache__" in name or name.endswith(".pyc"):
                continue
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            count += 1
    return count


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pyzip", default="/tmp/py.zip", help="python-3.12.x-embed-amd64.zip")
    ap.add_argument("--wheels", default="/tmp/winwheels", help="win_amd64 wheel 目录")
    ap.add_argument("--out", default="/tmp/pkg/app", help="输出目录")
    args = ap.parse_args()

    out = Path(args.out)
    pyzip = Path(args.pyzip)
    wheels = Path(args.wheels)
    if not pyzip.is_file():
        print(f"没有 {pyzip}", file=sys.stderr)
        return 2

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    pydir = out / "python"
    pydir.mkdir()

    print(f"[1/4] 解压 Python 运行时 {pyzip.name}")
    n = unpack(pyzip, pydir)
    print(f"      {n} 个文件")

    print("[2/4] 打开 site-packages 支持")
    pth = pydir / "python312._pth"
    if pth.exists():
        pth.write_text(PTH_BODY, encoding="utf-8", newline="\r\n")
    else:
        print(f"      ⚠ 没找到 python312._pth，检查 Python 版本", file=sys.stderr)

    print("[3/4] 解压依赖 wheel")
    site = pydir / "Lib" / "site-packages"
    site.mkdir(parents=True, exist_ok=True)
    total = 0
    for whl in sorted(wheels.glob("*.whl")):
        count = unpack(whl, site)
        total += count
        print(f"      {whl.name}  ({count} 文件)")
    print(f"      合计 {total} 个文件")

    print("[4/4] 拷贝程序源码")
    for name in ("run.py", "README.md", "requirements.txt"):
        src = ROOT / name
        if src.is_file():
            shutil.copy2(src, out / name)
    check = ROOT / "packaging" / "win_selfcheck.py"
    if check.is_file():
        shutil.copy2(check, out / "_selfcheck.py")
        print("      已放入 _selfcheck.py（安装后自检用）")

    ghas_src = ROOT / "ghas"
    shutil.copytree(
        ghas_src,
        out / "ghas",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )

    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    files = sum(1 for f in out.rglob("*") if f.is_file())
    print(f"\n完成：{out}  {files} 个文件  {size / 1024 / 1024:.0f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
