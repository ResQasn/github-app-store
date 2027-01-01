"""功能测试：真实下载、安装记录、页面切换、截图。"""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HOME = Path("/tmp/ghas_func")
HOME.mkdir(parents=True, exist_ok=True)
os.environ["GHAS_HOME"] = str(HOME)
(HOME / "config.json").write_text(
    json.dumps(
        {
            "api_base": "https://gh-proxy.com/https://api.github.com",
            "theme": "dark",
            "download_dir": str(HOME / "downloads"),
            "confirm_download": False,
        }
    ),
    encoding="utf-8",
)

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)

from ghas.api import Asset, Release, Repo  # noqa: E402
from ghas.context import ctx  # noqa: E402
from ghas.ui.main_window import MainWindow  # noqa: E402

OUT = Path("/tmp/ghas_shots")
OUT.mkdir(parents=True, exist_ok=True)

window = MainWindow()
window.resize(1280, 820)
window.show()


def pump(seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


pump(8.0)

# ---------------------------------------------------------------- 下载测试
repo = Repo(full_name="localsend/localsend", name="localsend", owner="localsend",
            description="An open-source cross-platform alternative to AirDrop",
            stars=107631, forks=6300, language="Dart", license="Apache-2.0")
release = Release(tag="v1.19.1", name="v1.19.1", published_at="2026-12-12T00:00:00Z")
asset = Asset(
    name="LocalSend-1.19.1-windows-x64.exe",
    size=0,
    url="https://raw.githubusercontent.com/localsend/localsend/main/README.md",
    platform="win",
)
job = ctx().downloads.enqueue(repo, release, asset)
print("job state:", job.state)
window.navigate("library")
pump(0.4)
window.grab().save(str(OUT / "10_downloading.png"))

for _ in range(120):
    pump(0.25)
    if job.state in ("done", "error"):
        break
print("final state:", job.state, "err:", job.error)
print("file exists:", Path(job.dest).exists(), "size:", Path(job.dest).stat().st_size if Path(job.dest).exists() else -1)
print("installed:", [a.repo for a in ctx().store.apps])

pump(0.6)
window.grab().save(str(OUT / "11_installed.png"))

# ---------------------------------------------------------------- 详情 + 版本页
if window.store_page.browser.pool:
    window.show_detail(window.store_page.browser.pool[1])
    pump(7.0)
    window.detail_page._switch_tab("releases")
    pump(1.2)
    window.detail_page.page.scroll.verticalScrollBar().setValue(700)
    pump(0.4)
    window.grab().save(str(OUT / "12_releases.png"))

# ---------------------------------------------------------------- 搜索页
window.navigate("search")
window.search_page.set_query("video player")
pump(6.0)
window.grab().save(str(OUT / "13_search.png"))

# ---------------------------------------------------------------- 设置页（下半部分）
window.navigate("settings")
pump(1.0)
window.settings_page.scroll.verticalScrollBar().setValue(700)
pump(0.5)
window.grab().save(str(OUT / "14_settings_bottom.png"))

print("done")
