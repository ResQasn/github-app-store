"""把 PyQt5 版打成 Windows 便携目录（供 NSIS 出安装包）。

    python tools/build_win_qt5.py

产物：$GHAS_WIN_STAGE/GitHubAppStore/ —— 双击 runtime\\pythonw.exe app\\run.py 即可运行。

组成：
    runtime\\   Python 3.8.10 embeddable（Win7 最后支持版本）+ 解压好的 win_amd64 wheels
    app\\       run.py、ghas 包、assets、win_selfcheck.py

为什么用 3.8：Python 3.8 是最后支持 Windows 7 的 CPython；PyQt5 5.15.11 带 cp38-abi3 轮子；
ctranslate2 3.24.0 / sentencepiece 0.2.0 / numpy 1.24.4 都有 cp38-win_amd64 轮子，
所以内置翻译模型在 Win7 上也能跑。

Qt5 按白名单裁剪：本项目只用 QtCore / QtGui / QtWidgets / QtSvg，把 WebEngine、Quick、Qml、
Multimedia、Charts 等全部剔掉，安装体积从 ~200 MB 降到 ~60 MB。
"""

from __future__ import annotations

import os
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = Path(os.environ.get("GHAS_WIN_CACHE", "/tmp/qt5win"))
STAGE = Path(os.environ.get("GHAS_WIN_STAGE", "/tmp/qt5build"))
DEST = STAGE / "GitHubAppStore"
PYZIP = CACHE / "py38.zip"

# Qt5 白名单（本项目实际用到的模块）
KEEP_DLL = {
    "qt5core.dll", "qt5gui.dll", "qt5widgets.dll", "qt5svg.dll", "qt5network.dll",
    "libegl.dll", "libglesv2.dll", "d3dcompiler_47.dll",
}
# 按「模块名」而不是文件名比对：sip 在 wheel 里叫 sip.cp38-win_amd64.pyd，
# 早先按 sip.pyd 精确匹配，把它整个删掉了 —— 结果 QtCore 都 import 不了，程序静默退出。
KEEP_PYD_MODULES = {"qt", "qtcore", "qtgui", "qtwidgets", "qtsvg", "sip"}
KEEP_PLUGINS = {
    "platforms/qwindows.dll",
    "platforms/qminimal.dll",
    "platforms/qoffscreen.dll",
    "styles/qwindowsvistastyle.dll",
    "imageformats/qico.dll",
    "imageformats/qjpeg.dll",
    "imageformats/qgif.dll",
    "imageformats/qsvg.dll",
    "iconengines/qsvgicon.dll",
}
KEEP_TRANSLATIONS = {"qtbase_zh_CN.qm"}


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


VCRT_DLLS = (
    "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_codecvt_ids.dll",
    "concrt140.dll", "vcomp140.dll", "vcruntime140.dll", "vcruntime140_1.dll",
)


def install_msvc_runtime(runtime: Path) -> None:
    """把 MSVC 运行库铺到 Qt5 的 dll 旁边，安装包就不再单独跑 vc_redist。

    为什么必须放两处（踩过的坑，v1.2.0 第一版 Win7 打不开就是这里）：
    Qt5Core.dll 在 Lib\site-packages\PyQt5\Qt5\bin\ 下，它是被 LoadLibraryEx
    带 ALTERED_SEARCH_PATH 加载的，**依赖解析只从它自己的目录开始找**，不会回头看
    exe 所在的 runtime\。以前靠 vc_redist 把 msvcp140 装进 System32 才碰巧能用；
    去掉 vc_redist 后只放 runtime\，QtCore 导入就报 "DLL load failed"。
    所以：Qt5\bin\ 放一份（给 Qt），runtime\ 放一份（给 python38.dll 和第三方扩展）。
    """
    wheel = os.environ.get("GHAS_WIN_VCRT_WHEEL", "")
    if not wheel:
        for cand in sorted((CACHE / "wheels").glob("*yside6*essentials*.whl")) + \
                    sorted(CACHE.parent.glob("*/*/wheels/*yside6*essentials*.whl")):
            wheel = str(cand)
            break
    if not wheel or not Path(wheel).exists():
        log("!! 没找到带 MSVC 运行库的 wheel，Qt5 可能起不来（设 GHAS_WIN_VCRT_WHEEL 指定）")
        return

    targets = [runtime, runtime / "Lib" / "site-packages" / "PyQt5" / "Qt5" / "bin"]
    targets = [d for d in targets if d.is_dir()]
    got = 0
    with zipfile.ZipFile(wheel) as z:
        names = {n.rsplit("/", 1)[-1].lower(): n for n in z.namelist()}
        for dll in VCRT_DLLS:
            src = names.get(dll)
            if not src:
                continue
            payload = z.read(src)
            for folder in targets:
                target = folder / dll
                if target.exists() and target.stat().st_size == len(payload):
                    continue
                target.write_bytes(payload)
                got += 1
    log(f"MSVC 运行库铺开 {got} 份副本（runtime\\ + PyQt5\\Qt5\\bin\\，不再需要 vc_redist）")


def trim_qt5(site: Path) -> None:
    qt5 = site / "PyQt5" / "Qt5"
    pyqt = site / "PyQt5"
    if not qt5.is_dir():
        raise SystemExit("找不到 PyQt5/Qt5，wheel 没解开？")

    removed = 0
    for dll in (qt5 / "bin").glob("*.dll"):
        if dll.name.lower() not in KEEP_DLL:
            removed += dll.stat().st_size
            dll.unlink()

    for pyd in pyqt.glob("*.pyd"):
        module = pyd.name.lower().split(".")[0]
        if module not in KEEP_PYD_MODULES:
            removed += pyd.stat().st_size
            pyd.unlink()

    plugins = qt5 / "plugins"
    for sub in sorted(plugins.iterdir()):
        if sub.is_dir():
            for f in sorted(sub.iterdir()):
                rel = f"{sub.name}/{f.name}"
                if rel not in KEEP_PLUGINS:
                    removed += f.stat().st_size
                    f.unlink()
            if sub.name not in {p.split("/")[0] for p in KEEP_PLUGINS}:
                shutil.rmtree(sub, ignore_errors=True)

    for extra in ("qml", "translations", "resources"):
        d = qt5 / extra
        if d.is_dir():
            if extra == "translations":
                for qm in d.glob("*.qm"):
                    if qm.name not in KEEP_TRANSLATIONS:
                        removed += qm.stat().st_size
                        qm.unlink()
            else:
                removed += size_of(d)
                shutil.rmtree(d, ignore_errors=True)

    for junk in ("uic", "Qt5/Qt5/bin/opengl32sw.dll"):
        d = pyqt / junk
        if d.is_file():
            removed += d.stat().st_size
            d.unlink()
        elif d.is_dir():
            removed += size_of(d)
            shutil.rmtree(d, ignore_errors=True)

    log(f"Qt5 裁剪掉 {removed / 1024 / 1024:.1f} MB，剩余 {size_of(qt5) / 1024 / 1024:.1f} MB")


def build() -> int:
    if not PYZIP.exists():
        raise SystemExit(f"缺 {PYZIP}：先下载 python-3.8.10-embed-amd64.zip")
    wheels = sorted((CACHE / "wheels").glob("*.whl"))
    if not wheels:
        raise SystemExit(f"缺 wheels：{CACHE / 'wheels'}")

    if STAGE.exists():
        shutil.rmtree(STAGE)
    runtime = DEST / "runtime"
    app = DEST / "app"
    runtime.mkdir(parents=True)
    app.mkdir(parents=True)

    log(f"解压 Python 3.8 embeddable → {runtime}")
    unzip_all(PYZIP, runtime)

    site = runtime / "Lib" / "site-packages"
    site.mkdir(parents=True)
    for whl in wheels:
        log(f"  wheel {whl.name}")
        unzip_all(whl, site)

    # ._pth 决定 sys.path，必须把 site-packages 与 app 目录挂上
    (runtime / "python38._pth").write_text(
        "\n".join([
            "python38.zip",
            ".",
            "Lib\\site-packages",
            "..\\app",
            "import site",
            "",
        ]),
        encoding="utf-8",
    )

    trim_qt5(site)
    install_msvc_runtime(runtime)

    # 三方包里的测试套件（numpy 自带 8 MB 测试数据）运行时用不着
    for tests in list(site.glob("*/tests")) + list(site.glob("*/*/tests")) + list(site.glob("*/*/*/tests")):
        shutil.rmtree(tests, ignore_errors=True)

    # 源码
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
    diag = ROOT / "packaging" / "诊断.bat"
    if diag.exists():
        shutil.copy2(diag, app / "诊断.bat")

    # 更新器：updater/main.pyw（PyQt5 写的更新窗口）+ update.exe（NSIS 壳，两版共用）
    updater_dst = DEST / "updater"
    if (ROOT / "updater" / "main.pyw").is_file():
        updater_dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "updater" / "main.pyw", updater_dst / "main.pyw")
        shutil.copy2(ROOT / "packaging" / "update.exe", DEST / "update.exe")
        launcher = ROOT / "packaging" / "GitHubAppStore.exe"
        if launcher.is_file():
            shutil.copy2(launcher, DEST / "GitHubAppStore.exe")  # 快捷方式指向它
        log("已放入 updater/main.pyw、update.exe 与启动器 GitHubAppStore.exe")
    else:
        log("!! 缺少 updater/main.pyw，自更新会不可用")

    log(f"runtime {size_of(runtime) / 1024 / 1024:.1f} MB, app {size_of(app) / 1024 / 1024:.1f} MB")
    log(f"总 {size_of(DEST) / 1024 / 1024:.1f} MB → {DEST}")
    return 0


if __name__ == "__main__":
    sys.exit(build())
