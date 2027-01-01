"""离屏冒烟测试：构建窗口、遍历各页面并截图。

    GHAS_OUT=/tmp/ghas_shots python3 tools/smoke.py
"""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HOME = Path(os.environ.get("GHAS_HOME", "/tmp/ghas_demo"))
HOME.mkdir(parents=True, exist_ok=True)
os.environ["GHAS_HOME"] = str(HOME)

(HOME / "config.json").write_text(
    json.dumps(
        {
            "api_mode": "auto",
            "theme": os.environ.get("GHAS_THEME", "dark"),
            "download_dir": str(HOME / "downloads"),
            "confirm_download": True,
        }
    ),
    encoding="utf-8",
)

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)

from ghas.ui.main_window import MainWindow  # noqa: E402

window = MainWindow()
window.resize(1280, 860)
window.show()

OUT = Path(os.environ.get("GHAS_OUT", "/tmp/ghas_shots"))
OUT.mkdir(parents=True, exist_ok=True)


def pump(seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def shot(name: str) -> None:
    window.grab().save(str(OUT / name))


pump(6.0)
store = window.store_page
print("catalog:", len(store.browser.pool), "featured:", len(store.featured_grid.cards()))
print("new arrivals:", len(store.new_grid.cards()), "shown:", store.browser.shown)
shot("01_store.png")

store.scroll.verticalScrollBar().setValue(430)
pump(1.0)
shot("02_store_scrolled.png")

if store.browser.pool:
    repo = store.browser.pool[0]
    print("first:", repo.full_name, repo.stars)
    window.show_detail(repo)
    pump(7.0)
    shot("03_detail.png")
    print("device card:", window.detail_page.device_title.text())
    window.detail_page.tab_releases.click()
    pump(6.0)
    shot("04_releases.png")
    window.navigate("store")
    pump(0.8)

window.navigate("search")
pump(0.4)
window.search_page.set_query("terminal")
pump(7.0)
shot("05_search.png")

window.navigate("publish")
pump(1.2)
shot("06_publish.png")

window.navigate("library")
pump(0.8)
shot("07_library.png")

window.navigate("settings")
pump(1.8)
shot("08_settings.png")

window.navigate("store")
window.toggle_theme()
pump(2.5)
shot("09_light.png")

window.toggle_theme()
pump(1.5)
print("done")
