"""发布页：把自己的 GitHub 项目上架到这家商店，或者导入别人分享的清单。

商店没有服务端，发布 = 往本地清单 published.json 里写一条记录，
可以导出成 JSON 分享给别人，对方导入后就能在他的商店里看到。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QLineEdit,
    QPushButton,
    QWidget,
)

from .. import icons
from ..api import ApiError, Repo
from ..config import _atomic_write, home_dir
from ..constants import CATEGORIES
from ..context import ctx
from .base import Avatar, Pill, hbox, label, vbox
from .cards import ElidedLabel
from .dialog import ConfirmDialog
from .parts import DropdownButton, EmptyState, ScrollPage, SectionHeader

STORE_FILE = home_dir() / "published.json"


def toast(parent, text: str, kind: str = "info", timeout: int = 2400) -> None:
    """走主窗口的浮层提示。"""
    window = ctx().window
    if window is not None and hasattr(window, "toast"):
        window.toast.show_message(text, kind, timeout)


@dataclass
class PublishedApp:
    full_name: str
    name: str = ""
    owner: str = ""
    desc: str = ""
    stars: int = 0
    avatar: str = ""
    category: str = "dev"
    note: str = ""
    added_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    @property
    def repo(self) -> Repo:
        return Repo(
            full_name=self.full_name,
            name=self.name or self.full_name.split("/")[-1],
            owner=self.owner or self.full_name.split("/")[0],
            avatar=self.avatar,
            description=self.desc,
            stars=self.stars,
            html_url=f"https://github.com/{self.full_name}",
        )


def load_published() -> list[PublishedApp]:
    try:
        data = json.loads(STORE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out: list[PublishedApp] = []
    for item in data.get("apps") or []:
        if not isinstance(item, dict) or not item.get("full_name"):
            continue
        known = {f for f in PublishedApp.__dataclass_fields__}
        out.append(PublishedApp(**{k: v for k, v in item.items() if k in known}))
    return out


def save_published(apps: list[PublishedApp]) -> None:
    _atomic_write(
        STORE_FILE,
        json.dumps({"apps": [asdict(a) for a in apps]}, ensure_ascii=False, indent=2),
    )


def _parse_full_name(text: str) -> str:
    raw = (text or "").strip()
    if not raw:
        return ""
    for prefix in ("https://github.com/", "http://github.com/", "github.com/"):
        if raw.lower().startswith(prefix):
            raw = raw[len(prefix) :]
    raw = raw.split("?")[0].strip("/")
    if raw.endswith(".git"):
        raw = raw[: -4]
    parts = [p for p in raw.split("/") if p]
    if len(parts) < 2:
        return ""
    return f"{parts[0]}/{parts[1]}"


class PublishRow(QFrame):
    open_repo = Signal(object)
    removed = Signal(str)

    def __init__(self, app: PublishedApp, parent=None):
        super().__init__(parent)
        self.app = app
        self.setObjectName("assetRow")
        root = vbox(self, (14, 12, 14, 12), 8)

        top = hbox(spacing=12)
        top.addWidget(Avatar(app.avatar, 40, 11, seed=app.name or app.full_name))
        info = vbox(spacing=3)
        title_row = hbox(spacing=8)
        title = ElidedLabel(app.name or app.full_name)
        title.setStyleSheet("font-size: 13px; font-weight: 600;")
        title_row.addWidget(title)
        cat_label = next((t for k, t, _q, _i in CATEGORIES if k == app.category), app.category)
        title_row.addWidget(Pill(cat_label, "info"))
        title_row.addStretch(1)
        info.addLayout(title_row)
        sub = label(f"{app.full_name} · ★ {app.stars:,} · {app.added_at[:10]}", "cardMeta")
        info.addWidget(sub)
        if app.note:
            note = label(f"「{app.note}」", "hint")
            note.setWordWrap(True)
            info.addWidget(note)
        top.addLayout(info, 1)

        open_btn = QPushButton("查看")
        open_btn.setObjectName("ghostBtn")
        open_btn.setFixedSize(60, 30)
        open_btn.setStyleSheet("padding: 0; font-size: 12px;")
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.clicked.connect(lambda: self.open_repo.emit(self.app.repo))
        top.addWidget(open_btn)

        web_btn = QPushButton("GitHub")
        web_btn.setObjectName("ghostBtn")
        web_btn.setFixedSize(72, 30)
        web_btn.setStyleSheet("padding: 0; font-size: 12px;")
        web_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        web_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(f"https://github.com/{self.app.full_name}"))
        )
        top.addWidget(web_btn)

        del_btn = QPushButton("下架")
        del_btn.setObjectName("dangerGhost")
        del_btn.setFixedSize(56, 30)
        del_btn.setStyleSheet("padding: 0; font-size: 12px;")
        del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_btn.clicked.connect(lambda: self.removed.emit(self.app.full_name))
        top.addWidget(del_btn)

        root.addLayout(top)


class PublishPage(ScrollPage):
    open_repo = Signal(object)

    def __init__(self, parent=None):
        super().__init__(margins=(28, 16, 24, 30), spacing=0, parent=parent)
        self.apps: list[PublishedApp] = load_published()
        self._preview: Repo | None = None
        self._offline_full = ""
        self._build()
        self._rebuild()

    # ------------------------------------------------------------------ UI
    def _build(self) -> None:
        self.content.addWidget(self._intro())
        self.content.addSpacing(18)

        # --- 上架表单
        form_card = QFrame()
        form_card.setObjectName("groupCard")
        card = vbox(form_card, (18, 16, 18, 16), 10)
        card.addWidget(label("手动上传一个应用", "groupTitle"))
        card.addWidget(
            label(
                "填 GitHub 仓库地址，回车 = 校验 → 写进本机清单 → 提交到公共目录。"
                "提交成功后，所有客户端下次启动都会静默同步到它；商店里已经有的会直接告诉你。",
                "hint",
            )
        )
        card.addSpacing(6)

        row1 = hbox(spacing=10)
        self.repo_input = QLineEdit()
        self.repo_input.setObjectName("field")
        self.repo_input.setPlaceholderText("owner/repo 或 https://github.com/owner/repo")
        self.repo_input.setFixedHeight(36)
        self.repo_input.returnPressed.connect(self._check_repo)
        row1.addWidget(self.repo_input, 1)

        self.cat_button = DropdownButton(
            [(k, t) for k, t, _q, _i in CATEGORIES if k != "all"], "dev"
        )
        cat_tag = label("分类", "hint")
        row1.addWidget(cat_tag)
        row1.addWidget(self.cat_button)

        self.check_btn = QPushButton("校验并上传")
        self.check_btn.setObjectName("primaryBtn")
        self.check_btn.setFixedHeight(36)
        self.check_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check_btn.clicked.connect(self._check_repo)
        row1.addWidget(self.check_btn)
        card.addLayout(row1)

        self.note_input = QLineEdit()
        self.note_input.setObjectName("field")
        self.note_input.setPlaceholderText("一句话推荐（可选），比如：局域网传文件最顺手的那个")
        self.note_input.setFixedHeight(36)
        self.note_input.returnPressed.connect(self._check_repo)
        card.addWidget(self.note_input)

        self.status = label("", "hint")
        self.status.setWordWrap(True)
        card.addWidget(self.status)

        self.preview_row = hbox(spacing=10)
        self.preview_box = QFrame()
        self.preview_box.setObjectName("softCard")
        pv = hbox(self.preview_box, (12, 10, 12, 10), 10)
        self.preview_avatar = Avatar("", 34, 9, seed="?")
        pv.addWidget(self.preview_avatar)
        pv_info = vbox(spacing=2)
        self.preview_name = label("", "")
        self.preview_name.setStyleSheet("font-size: 13px; font-weight: 600;")
        pv_info.addWidget(self.preview_name)
        self.preview_meta = label("", "cardMeta")
        pv_info.addWidget(self.preview_meta)
        pv.addLayout(pv_info, 1)
        self.preview_row.addWidget(self.preview_box, 1)
        # 这里以前多写了一句 self.preview_row.setParent(form_card)：
        # layout 已经归属 form_card，再 addLayout 到 card 上 Qt 就报
        # "layout QHBoxLayout already has a parent"，预览行会在两处来回搬。
        card.addLayout(self.preview_row)
        self.preview_box.hide()
        self.content.addWidget(form_card)
        self.content.addSpacing(22)

        # --- 我上架的
        self.list_header = SectionHeader("我上架的", "")
        self.export_btn = QPushButton("导出清单")
        self.export_btn.setObjectName("ghostBtn")
        self.export_btn.setFixedHeight(32)
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_btn.clicked.connect(self._export)
        self.import_btn = QPushButton("导入清单")
        self.import_btn.setObjectName("ghostBtn")
        self.import_btn.setFixedHeight(32)
        self.import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_btn.clicked.connect(self._import)
        self.list_header.add_right(self.export_btn)
        self.list_header.add_right(self.import_btn)
        self.content.addWidget(self.list_header)
        self.content.addSpacing(12)

        self.list_host = QWidget()
        self.list_layout = vbox(self.list_host, (0, 0, 0, 0), 8)
        self.content.addWidget(self.list_host)

        self.empty = EmptyState(
            "package",
            "还没有上架任何项目",
            "把你自己写的软件填进去，导出的清单发给别人，对方导入后也能在自己的商店里看到。",
        )
        self.content.addWidget(self.empty, 1)
        self.content.addSpacing(18)

        # --- 说明
        note_card = QFrame()
        note_card.setObjectName("groupCard")
        note = vbox(note_card, (18, 14, 18, 14), 6)
        note.addWidget(label("说明", "groupTitle"))
        for line in (
            "· 本机清单写在 ~/published.json；「上传到公共目录」会把这条记录提交到 ghas-catalog 仓库。",
            "· 上传需要发布令牌（设置 → 发布）：GitHub 个人访问令牌，勾 repo 权限即可，程序不内置任何密钥。",
            "· 公共目录是公开只读的，任何人、任何客户端都能拉到；想真正发安装包，请在自己的仓库建 Release。",
            "· 导入的清单来自他人，里面的仓库地址没有经过任何审核，下载前请自行判断。",
        ):
            item = label(line, "hint")
            item.setWordWrap(True)
            note.addWidget(item)
        self.content.addWidget(note_card)
        self.content.addStretch(1)

    def _intro(self) -> QFrame:
        hero = QFrame()
        hero.setObjectName("hero")
        hero.setFixedHeight(120)
        row = hbox(hero, (28, 20, 26, 20), 20)
        left = vbox(spacing=6)
        badge = Pill("本地清单 · 可以分享")
        badge.setParent(hero)
        holder = hbox(spacing=8)
        holder.addWidget(badge)
        holder.addStretch(1)
        left.addLayout(holder)
        left.addWidget(label("把你的项目放进这家商店", "heroTitle"))
        sub = label("填仓库地址、挑个分类，就能像别的应用一样出现在商店里。", "heroSub")
        sub.setWordWrap(True)
        left.addWidget(sub)
        left.addStretch(1)
        row.addLayout(left, 1)
        icon_label = QWidget()
        ii = hbox(icon_label, (0, 0, 0, 0), 0)
        ii.addStretch(1)
        pic = QWidget()
        pic.setFixedSize(44, 44)
        pic.setStyleSheet(
            "background-color: rgba(46, 160, 67, 0.16); border-radius: 22px;"
        )
        pic_layout = QGridLayout(pic)
        pic_layout.setContentsMargins(0, 0, 0, 0)
        glyph = label("", "")
        glyph.setPixmap(icons.pixmap("plus", "#3FB950", 22))
        glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pic_layout.addWidget(glyph, 0, 0)
        ii.addWidget(pic)
        row.addWidget(icon_label, 0)
        return hero

    # ------------------------------------------------------------------ 上架
    def _check_repo(self) -> None:
        full = _parse_full_name(self.repo_input.text())
        if not full:
            self._set_status("填一个 owner/repo 形式的地址，比如 localsend/localsend", error=True)
            return
        if self._offline_full == full and self.check_btn.text() == "离线直接上架":
            # 上一次校验失败（多半是网络），用户再点一次就走离线路径，不卡在这里
            self._offline_full = ""
            owner, _, name = full.partition("/")
            self.check_btn.setText("校验并上传")
            self._commit(Repo(full_name=full, name=name or full, owner=owner,
                              html_url=f"https://github.com/{full}"))
            return
        if any(a.full_name.lower() == full.lower() for a in self.apps):
            self._set_status(f"{full} 已经在你上架的清单里了", error=True)
            return
        known = None
        try:
            known = ctx().catalog.get(full)
        except Exception:  # noqa: BLE001
            known = None
        if known is not None:
            self._set_status(f"商店里已经有了：{known.full_name}（{known.name}），不用再上传", error=True)
            return

        self.check_btn.setEnabled(False)
        self.check_btn.setText("校验中…")
        self._set_status(f"正在校验 {full} …")

        def work():
            repo = ctx().api.repo(full)
            try:
                releases = ctx().api.releases(full, 3)
            except ApiError:
                releases = []
            return repo, releases

        def ok(result):
            repo, releases = result
            self.check_btn.setEnabled(True)
            self.check_btn.setText("校验并上传")
            self._preview = repo
            self.preview_avatar.set_url(repo.avatar)
            self.preview_name.setText(repo.name)
            meta = f"{repo.full_name} · ★ {repo.stars:,} · {repo.language or '未知语言'}"
            meta += f" · {len(releases)} 个 Release" if releases else " · 暂无 Release"
            self.preview_meta.setText(meta)
            self.preview_box.show()
            if not releases:
                self._set_status(
                    "这个仓库还没有 Release，上架后别人点进去只能看源码。要发布安装包请先在 GitHub 建 Release。",
                    error=True,
                )
                self._commit(repo)
                return
            self._commit(repo)
            self.preview_box.hide()
            self._set_status(f"已加到本机清单：{repo.name}")
            self._upload_remote(repo)

        def fail(exc):
            self.check_btn.setEnabled(True)
            self.preview_box.hide()
            self._offline_full = full
            self.check_btn.setText("离线直接上架")
            self._set_status(
                f"校验失败：{exc}。再点一次按钮可以先离线加进清单，等网络恢复后重新校验。",
                error=True,
            )

        ctx().bg.submit(work, ok, fail)

    def _commit(self, repo: Repo) -> None:
        app = PublishedApp(
            full_name=repo.full_name,
            name=repo.name,
            owner=repo.owner,
            desc=repo.description,
            stars=repo.stars,
            avatar=repo.avatar,
            category=self.cat_button.current(),
            note=self.note_input.text().strip()[:60],
        )
        self.apps.insert(0, app)
        save_published(self.apps)
        try:  # 立刻并进本地目录：搜一下就能看到刚上架的
            ctx().catalog.refresh_local()
        except Exception:  # noqa: BLE001
            pass
        self.repo_input.clear()
        self.note_input.clear()
        self._rebuild()
        toast(self, f"已上架 {repo.name}", "ok")

    def _upload_remote(self, repo: Repo) -> None:
        """把这条应用提交到公共目录（ghas-catalog），让所有客户端都能同步到。"""
        from .. import remote

        token = (ctx().settings.publish_token or "").strip()
        if not token:
            self._set_status(
                "已经加在本机了。要让别的客户端也看到，去「设置 → 发布」填一个 GitHub 发布令牌，再点一次上传。",
                error=True,
            )
            return
        app = {
            "full_name": repo.full_name,
            "name": repo.name,
            "description": repo.description,
            "stars": repo.stars,
            "forks": repo.forks,
            "language": repo.language,
            "avatar": repo.avatar,
            "topics": list(repo.topics)[:8],
            "category": self.cat_button.current(),
            "note": self.note_input.text().strip()[:60],
            "added_at": datetime.now().isoformat(timespec="seconds"),
        }
        self._set_status(f"正在把 {repo.name} 提交到公共目录 …")

        def work():
            return remote.upload_app(token, app)

        def ok(result):
            good, message = result
            self._set_status(message, error=not good)
            toast(self, message, "ok" if good else "warn")

        def fail(exc):
            self._set_status(f"上传失败：{exc}", error=True)
            toast(self, f"上传失败：{exc}", "error")

        ctx().bg.submit(work, ok, fail)

    def _remove(self, full_name: str) -> None:
        dialog = ConfirmDialog(
            self,
            "确认下架",
            f"把 {full_name} 从你上架的清单里移除？\n\n只会删掉本地这条记录，不会影响 GitHub 上的仓库。",
            ok_text="下架",
        )
        dialog.center_on(self)
        if not dialog.exec():
            return
        self.apps = [a for a in self.apps if a.full_name != full_name]
        save_published(self.apps)
        self._rebuild()
        toast(self, "已下架", "info")

    def _set_status(self, text: str, error: bool = False) -> None:
        palette = ctx().window.palette_tokens if ctx().window else {}
        color = palette.get("danger", "#F85149") if error else palette.get("muted", "#8B949E")
        self.status.setText(text)
        self.status.setStyleSheet(f"font-size: 12px; color: {color};")

    # ------------------------------------------------------------------ 列表
    def _rebuild(self) -> None:
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        for app in self.apps:
            row = PublishRow(app)
            row.open_repo.connect(self.open_repo.emit)
            row.removed.connect(self._remove)
            self.list_layout.addWidget(row)
        self.list_header.set_sub(f"{len(self.apps)} 个项目" if self.apps else "还没有项目")
        self.empty.setVisible(not self.apps)
        self.export_btn.setEnabled(bool(self.apps))

    # ------------------------------------------------------------------ 导入导出
    def _export(self) -> None:
        if not self.apps:
            toast(self, "清单是空的，先上架一个项目", "warn")
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出清单", "github-appstore-published.json", "JSON (*.json)")
        if not path:
            return
        payload = {
            "format": "ghas-published-v1",
            "exported_at": datetime.now().isoformat(timespec="seconds"),
            "apps": [asdict(a) for a in self.apps],
        }
        try:
            _atomic_write(
                Path(path),
                json.dumps(payload, ensure_ascii=False, indent=2),
            )
            toast(self, f"已导出 {len(self.apps)} 个项目", "ok")
        except OSError as exc:
            toast(self, f"导出失败：{exc}", "error")

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "导入清单", "", "JSON (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            toast(self, f"文件读不了：{exc}", "error")
            return
        entries = data.get("apps") if isinstance(data, dict) else data
        if not isinstance(entries, list):
            toast(self, "这个文件不像商店清单", "error")
            return
        known = {f for f in PublishedApp.__dataclass_fields__}
        existing = {a.full_name.lower() for a in self.apps}
        added = 0
        for item in entries:
            if not isinstance(item, dict):
                continue
            full = _parse_full_name(str(item.get("full_name") or ""))
            if not full or full.lower() in existing:
                continue
            clean = {k: v for k, v in item.items() if k in known}
            clean["full_name"] = full
            try:
                self.apps.append(PublishedApp(**clean))
            except TypeError:
                continue
            existing.add(full.lower())
            added += 1
        if added:
            save_published(self.apps)
            self._rebuild()
            toast(self, f"导入了 {added} 个项目", "ok")
        else:
            toast(self, "没有可导入的新项目", "info")

    def apply_theme(self, palette: dict) -> None:
        self.empty.apply_theme(palette)
