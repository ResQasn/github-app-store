"""v1.1 四项新功能的离屏验收（PySide6 / PyQt5 两版通用）。

    QT_QPA_PLATFORM=offscreen GHAS_HOME=/tmp/v11 python3 tools/test_v11.py

覆盖：Ctrl+K 命令面板 + owner/repo 直达 / 收藏落盘与库页分区 / SHA-256 校验链 / 更新日志弹窗。
"""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 目录名带 qt5 就走 PyQt5，否则 PySide6（本机两套绑定都装着，不能靠 try/except 猜）
if "qt5" in ROOT.name.lower():
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication
else:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication


def main() -> int:
    app = QApplication([])
    from ghas.api import Asset, Repo
    from ghas.constants import APP_VERSION
    from ghas.context import ctx
    from ghas.downloader import _sha256_file
    from ghas.ui.notes_dialog import NotesDialog
    from ghas.ui.main_window import MainWindow

    win = MainWindow()
    win.resize(1280, 860)
    win.show()
    app.processEvents()
    print(f"版本 {APP_VERSION}")

    # 1) Ctrl+K：普通搜索
    win.open_palette()
    palette = win._palette
    palette.input.setText("player")
    app.processEvents()
    hits = palette.list.count()
    assert hits > 0, "命令面板搜 player 没结果"
    kind0, value0 = palette._rows[0]
    print(f"① Ctrl+K 搜 player：{hits} 条，首条 [{kind0}] {getattr(value0, 'full_name', value0)}")

    # 2) Ctrl+K：owner/repo 直达
    palette.input.setText("localsend/localsend")
    app.processEvents()
    assert palette._rows and palette._rows[0][0] == "ref", f"直达项没生效：{palette._rows[:1]!r}"
    print(f"② 输入 owner/repo：首行是直达项 → {palette._rows[0][1]}")
    palette.close()

    # 3) 收藏：落盘 + 库页分区
    target = "localsend/localsend"
    settings = ctx().settings
    settings.favorites = [target]
    settings.save()
    win.library_page.rebuild_favorites()
    app.processEvents()
    count = win.library_page.fav_layout.count()
    assert count == 1, f"收藏区应有 1 行，实际 {count}"
    print(f"③ 收藏 {target}：库页收藏区 {count} 行，落盘 " + str(settings.favorites))
    win.library_page._unfavorite(target)
    app.processEvents()
    assert win.library_page.fav_layout.count() == 0 and not ctx().settings.favorites
    print("   取消收藏后恢复 0 行，settings 已清空")

    # 4) SHA-256：解析 + 计算
    asset = Asset.from_json(
        {
            "name": "demo.tar.gz",
            "browser_download_url": "https://example.com/demo.tar.gz",
            "size": 12,
            "digest": "sha256:2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae",
        }
    )
    assert asset is not None and asset.digest.startswith("sha256:")
    sample = Path(tempfile.mkdtemp()) / "x.bin"
    sample.write_bytes(b"foo")
    got = _sha256_file(sample)
    assert got == "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae"
    print(f"④ SHA-256：解析 digest 成功，算 foo → {got[:16]}… 与官方值一致")

    # 5) 更新日志弹窗（离线构造，不发网络）
    markdown = "### 更新内容\n\n- 支持多设备同步\n- 修复中文路径乱码\n"
    dialog = NotesDialog(win, f"{target} v1.19.0", markdown, target, "main", "2026-12-28")
    print(f"⑤ 更新说明弹窗：{type(dialog).__name__} 构造成功，正文 {len(dialog.view.toPlainText())} 字符")
    dialog.close()

    win.close()
    print("v1.1 四项功能验收通过 ✓")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
