"""把 PySide6 版打成 Windows 便携目录（供 NSIS 出安装包）。

    GHAS_WIN_CACHE=... GHAS_WIN_STAGE=... python tools/build_win_ps6.py

产物：$GHAS_WIN_STAGE/GitHubAppStore/ —— 双击 runtime\\pythonw.exe app\\run.py 即可运行。

组成：
    runtime\\   Python 3.12.8 embeddable + 解压好的 win_amd64 wheels
    app\\       run.py、ghas 包、assets、win_selfcheck.py

为什么 3.12 而不是 3.8：PySide6 6.12 要求 Python 3.10+，Qt6 也不支持 Windows 7，
所以 PySide6 版走 Win10/11 这条线；Win7 用 PyQt5 版（Python 3.8 + Qt5 5.15）。

Qt6 按白名单裁剪：只留 QtCore / QtGui / QtWidgets / QtSvg / QtNetwork，剔除 Qml、Quick、
WebEngine、Multimedia、3D、Designer 等，体积从 300+ MB 降到 ~90 MB。
"""

from __future__ import annotations

import os
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = Path(os.environ.get("GHAS_WIN_CACHE", "/tmp/ps6win"))
STAGE = Path(os.environ.get("GHAS_WIN_STAGE", "/tmp/ps6build"))
DEST = STAGE / "GitHubAppStore"
PYZIP = CACHE / "py312.zip"

# Qt6 白名单（PySide6 6.12 把 Qt6*.dll 直接放在 PySide6\ 下，没有 Qt6\ 子目录）
KEEP_DLL = {
    "qt6core.dll", "qt6gui.dll", "qt6widgets.dll", "qt6svg.dll", "qt6network.dll",
    "opengl32sw.dll", "d3dcompiler_47.dll",
    # PySide6 自己的 glue DLL，缺了 import PySide6 直接失败
    "pyside6.abi3.dll",
    # MSVC 运行库，随 wheel 自带，保留可避免用户机器缺 VC runtime
    "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_codecvt_ids.dll",
    "vcruntime140.dll", "vcruntime140_1.dll", "concrt140.dll", "vcomp140.dll",
    "vccorlib140.dll", "vcamp140.dll",
}
KEEP_PYD = {"qtcore.pyd", "qtgui.pyd", "qtwidgets.pyd", "qtsvg.pyd"}
KEEP_PLUGINS = {
    "platforms/qwindows.dll",
    "platforms/qminimal.dll",
    "platforms/qoffscreen.dll",
    "styles/qmodernwindowsstyle.dll",
    "imageformats/qico.dll",
    "imageformats/qjpeg.dll",
    "imageformats/qgif.dll",
    "imageformats/qsvg.dll",
    "iconengines/qsvgicon.dll",
    "tls/qschannelbackend.dll",
}
KEEP_TRANSLATIONS = {"qtbase_zh_cn.qm"}


def log(msg: str) -> None:
    print(f"[build] {msg}", flush=True)


def size_of(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def unzip_all(zf: Path, dest: Path) -> None:
    with zipfile.ZipFile(zf) as z:
        for info in z.infolist():
            name = info.filename
            if name.endswith("/"):
                continue
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)


def trim_qt6(site: Path) -> None:
    pyside = site / "PySide6"
    if not (pyside / "Qt6Core.dll").is_file():
        raise SystemExit("找不到 PySide6/Qt6Core.dll，wheel 没解开？")

    removed = 0

    for dll in list(pyside.glob("*.dll")):
        if dll.name.lower() not in KEEP_DLL:
            removed += dll.stat().st_size
            dll.unlink()

    for pyd in pyside.glob("*.pyd"):
        if pyd.name.lower() not in KEEP_PYD:
            removed += pyd.stat().st_size
            pyd.unlink()

    plugins = pyside / "plugins"
    keep_sub = {p.split("/")[0] for p in KEEP_PLUGINS}
    if plugins.is_dir():
        for sub in sorted(plugins.iterdir()):
            if sub.is_dir():
                for f in sorted(sub.iterdir()):
                    rel = f"{sub.name}/{f.name}".lower()
                    if rel not in KEEP_PLUGINS:
                        removed += f.stat().st_size
                        f.unlink()
                if sub.name not in keep_sub:
                    shutil.rmtree(sub, ignore_errors=True)

    # 大头：QML 运行时、自带资源、全部语言包（只留简体中文）
    tr = pyside / "translations"
    if tr.is_dir():
        for qm in tr.rglob("*.qm"):
            if qm.name.lower() not in KEEP_TRANSLATIONS:
                removed += qm.stat().st_size
                qm.unlink()

    for extra in ("qml", "metatypes", "resources", "lib", "include", "doc",
                  "scripts", "support", "typesystems", "glue"):
        d = pyside / extra
        if d.is_dir():
            removed += size_of(d)
            shutil.rmtree(d, ignore_errors=True)

    for exe in pyside.glob("*.exe"):
        removed += exe.stat().st_size
        exe.unlink()

    log(f"Qt6 裁剪掉 {removed / 1024 / 1024:.1f} MB，剩余 {size_of(pyside) / 1024 / 1024:.1f} MB")


def build() -> int:
    if not PYZIP.exists():
        raise SystemExit(f"缺 {PYZIP}：先下载 python-3.12.8-embed-amd64.zip")
    wheels = sorted((CACHE / "wheels").glob("*.whl"))
    if not wheels:
        raise SystemExit(f"缺 wheels：{CACHE / 'wheels'}")

    if STAGE.exists():
        shutil.rmtree(STAGE)
    runtime = DEST / "runtime"
    app = DEST / "app"
    runtime.mkdir(parents=True)
    app.mkdir(parents=True)

    log(f"解压 Python 3.12 embeddable → {runtime}")
    unzip_all(PYZIP, runtime)

    site = runtime / "Lib" / "site-packages"
    site.mkdir(parents=True)
    for whl in wheels:
        log(f"  wheel {whl.name}")
        unzip_all(whl, site)

    (runtime / "python312._pth").write_text(
        "\n".join([
            "python312.zip",
            ".",
            "Lib\\site-packages",
            "..\\app",
            "import site",
            "",
        ]),
        encoding="utf-8",
    )

    trim_qt6(site)

    for tests in list(site.glob("*/tests")) + list(site.glob("*/*/tests")) + list(site.glob("*/*/*/tests")):
        shutil.rmtree(tests, ignore_errors=True)

    for item in ("run.py",):
        shutil.copy2(ROOT / item, app / item)
    shutil.copytree(ROOT / "ghas", app / "ghas", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (app / "assets").mkdir()
    # 轮播 banner 不进包就会在发现页看到一块空白
    banner_src = ROOT / "assets" / "banners"
    if banner_src.is_dir():
        shutil.copytree(banner_src, app / "assets" / "banners", dirs_exist_ok=True)
    for ico in ("ghas.ico", "app-1024.png"):
        src = ROOT / "assets" / ico
        if src.exists():
            shutil.copy2(src, app / "assets" / ico)
    shutil.copy2(ROOT / "packaging" / "win_selfcheck.py", app / "win_selfcheck.py")
    shutil.copy2(ROOT / "packaging" / "使用说明.txt", app / "使用说明.txt")
    shutil.copy2(ROOT / "packaging" / "诊断.bat", app / "诊断.bat")

    # 预编译 .pyc：Windows 上首次启动要现编 25 个模块（约 300-500 ms，杀软还会逐个扫），
    # 用 unchecked-hash 模式在这里编好，装完第一次打开就是热的。
    try:
        import compileall
        import py_compile

        ok = compileall.compile_dir(
            str(app / "ghas"), quiet=1, force=True,
            invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH,
        )
        compileall.compile_file(
            str(app / "run.py"), quiet=1, force=True,
            invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH,
        )
        log(f"预编译字节码 {'成功' if ok else '部分失败'}")
    except Exception as exc:  # noqa: BLE001 - 编译失败不影响可用性
        log(f"预编译跳过：{exc}")

    # 更新器：updater/main.pyw（PySide6 写的更新窗口）+ update.exe（NSIS 壳）
    updater_dst = DEST / "updater"
    if (ROOT / "updater" / "main.pyw").is_file():
        updater_dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "updater" / "main.pyw", updater_dst / "main.pyw")
        shutil.copy2(ROOT / "packaging" / "update.exe", DEST / "update.exe")
        launcher = ROOT / "packaging" / "GitHubAppStore.exe"
        if launcher.is_file():
            shutil.copy2(launcher, DEST / "GitHubAppStore.exe")  # 快捷方式指向它

        log("已放入 updater\\main.pyw 与 update.exe")
    else:
        log("!! 缺少 updater/main.pyw，自更新会不可用")

    log(f"runtime {size_of(runtime) / 1024 / 1024:.1f} MB, app {size_of(app) / 1024 / 1024:.1f} MB")
    log(f"总 {size_of(DEST) / 1024 / 1024:.1f} MB → {DEST}")
    return 0


if __name__ == "__main__":
    sys.exit(build())
