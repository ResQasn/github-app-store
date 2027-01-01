"""第三轮验证：内置神经翻译模型的端到端截图与耗时。

用法（需要先把模型放到 $GHAS_MODELS 下，或已经下载好）：

    GHAS_MODELS=/path/to/models GHAS_HOME=/tmp/ghas_v3 QT_QPA_PLATFORM=offscreen \
        python3 tools/shot_nmt.py [owner/repo]

输出：/tmp/ghas_shots/nmt_*.png
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("GHAS_HOME", "/tmp/ghas_v3")

SHOTS = Path("/tmp/ghas_shots")
SHOTS.mkdir(parents=True, exist_ok=True)

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ghas import nmt  # noqa: E402
from ghas.context import ctx  # noqa: E402
from ghas.ui.main_window import MainWindow  # noqa: E402


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def pump_until(predicate, timeout_ms: int = 240000, step: int = 200) -> bool:
    spent = 0
    while spent < timeout_ms:
        QApplication.processEvents()
        if predicate():
            return True
        wait(step)
        spent += step
    return False


def main() -> int:
    repo_name = sys.argv[1] if len(sys.argv) > 1 else "localsend/localsend"
    info = nmt.status()
    print(f"模型目录 {info['dir']} 就绪={info['ready']} 体积={info['installed_bytes'] / 1024 / 1024:.0f}MB")
    if not info["ready"]:
        print("还没有模型，先跑 `python3 -m ghas.nmt --download`", file=sys.stderr)
        return 2

    app = QApplication(sys.argv[:1])
    window = MainWindow()
    window.resize(1440, 920)
    window.show()
    QApplication.processEvents()

    # 设置页：翻译分组（滚到分组位置再截）
    window.navigate("settings")
    wait(600)
    page = window.settings_page
    page._refresh_model_state()
    QApplication.processEvents()
    page.scroll.verticalScrollBar().setValue(0)
    window.grab().save(str(SHOTS / "nmt_settings.png"))
    print("截图 settings →", SHOTS / "nmt_settings.png")

    # 翻译 + 模型分组
    bar = page.scroll.verticalScrollBar()
    canvas = page.scroll.widget()
    anchor = page.tr_provider
    pos = anchor.mapTo(canvas, anchor.rect().topLeft())
    bar.setValue(max(0, pos.y() - 120))
    QApplication.processEvents()
    wait(300)
    window.grab().save(str(SHOTS / "nmt_translate.png"))
    print("截图 翻译分组 →", SHOTS / "nmt_translate.png")

    # 线路探测：真点一次「检测线路」，看结果列表
    window.navigate("settings")
    wait(300)
    page._quota_checked = False
    page._check_quota()
    got = pump_until(lambda: page.route_list.isVisible() and page.route_list.text().count("<br>") >= 2,
                     timeout_ms=60000)
    print("线路探测出结果:", got)
    if got:
        pos = page.route_list.mapTo(canvas, page.route_list.rect().topLeft())
        bar.setValue(max(0, pos.y() - 160))
        QApplication.processEvents()
        wait(300)
        window.grab().save(str(SHOTS / "nmt_routes.png"))
        print("截图 线路 →", SHOTS / "nmt_routes.png")

    # 详情页：真实翻译一遍
    window.navigate("store")
    wait(300)
    repo = ctx().api.repo(repo_name)
    print("仓库", repo.full_name, "|", (repo.description or "")[:60])
    window.show_detail(repo)

    ok = pump_until(lambda: bool(window.detail_page._readme_text), timeout_ms=120000)
    print("README 加载", ok, len(window.detail_page._readme_text))
    wait(400)

    started = time.time()
    window.detail_page._toggle_translate()
    done = pump_until(lambda: window.detail_page._translated, timeout_ms=300000)
    cost = time.time() - started
    print(f"翻译完成={done} 耗时 {cost:.1f}s")
    print("简介译文：", window.detail_page.desc.text()[:120])
    print("README 译文前 300 字：", window.detail_page._zh_readme[:300].replace("\n", " / "))
    wait(900)
    window.grab().save(str(SHOTS / "nmt_detail.png"))
    print("截图 detail →", SHOTS / "nmt_detail.png")

    # 同样一页，浅色主题
    ctx().settings.theme = "light"
    ctx().settings.save()
    window.apply_theme()
    wait(900)
    window.grab().save(str(SHOTS / "nmt_detail_light.png"))
    print("截图 detail(light) →", SHOTS / "nmt_detail_light.png")
    ctx().settings.theme = "dark"
    ctx().settings.save()

    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
