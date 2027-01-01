"""设置页：外观、网络、下载、关于。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QWidget,
)

from .. import nmt
from ..api import clear_image_cache
from ..config import home_dir
from ..constants import (
    API_MODE_LABELS,
    API_MODES,
    APP_NAME,
    APP_VERSION,
    GITHUB_API,
    GITHUB_MIRROR,
)
from .. import i18n
from ..context import ctx
from ..theme import ACCENTS, ACCENT_LABELS, make_palette
from .base import ToggleSwitch, hbox, label, vbox
from .parts import DropdownButton, ScrollPage


class SettingRow(QWidget):
    def __init__(self, title: str, desc: str, control: QWidget, parent=None):
        super().__init__(parent)
        row = hbox(self, (0, 13, 0, 13), 16)
        info = vbox(spacing=2)
        title_label = label(title, "")
        title_label.setStyleSheet("font-size: 13px; font-weight: 600;")
        info.addWidget(title_label)
        self.desc_label = label(desc, "hint")
        self.desc_label.setWordWrap(True)
        self.desc_label.setMaximumWidth(560)
        info.addWidget(self.desc_label)
        row.addLayout(info, 1)
        row.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_desc(self, text: str) -> None:
        self.desc_label.setText(text)


class SettingsPage(ScrollPage):
    appearance_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(margins=(28, 18, 24, 30), spacing=0, parent=parent)
        self.settings = ctx().settings
        self._seg_buttons: dict[str, QPushButton] = {}
        self._accent_buttons: dict[str, QPushButton] = {}
        self._quota_checked = False

        self._build_appearance()
        self.content.addSpacing(18)
        self._build_network()
        self.content.addSpacing(18)
        self._build_downloads()
        self.content.addSpacing(18)
        self._build_publish()
        self._build_translate()
        self.content.addSpacing(18)
        self._build_about()
        self.content.addStretch(1)

    # ------------------------------------------------------------------ 构建
    def _group(self, title: str, desc: str) -> tuple[QFrame, QHBoxLayout | object]:
        frame = QFrame()
        frame.setObjectName("groupCard")
        body = vbox(frame, (20, 16, 20, 18), 0)
        head = vbox(spacing=2)
        head.addWidget(label(title, "groupTitle"))
        if desc:
            hint = label(desc, "groupDesc")
            hint.setWordWrap(True)
            head.addWidget(hint)
        body.addLayout(head)
        body.addSpacing(6)
        return frame, body

    def _divider(self, layout) -> None:
        line = QFrame()
        line.setObjectName("rowDivider")
        line.setFixedHeight(1)
        layout.addWidget(line)

    def _build_appearance(self) -> None:
        frame, body = self._group("外观", "界面风格跟随你的习惯，切换即刻生效。")
        self.content.addWidget(frame)

        seg = QWidget()
        seg_row = hbox(seg, (0, 0, 0, 0), 8)
        for key, text in (("dark", "深色"), ("light", "浅色")):
            button = QPushButton(text)
            button.setObjectName("chip")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFixedSize(104, 32)
            button.clicked.connect(lambda _c=False, k=key: self._set_theme(k))
            self._seg_buttons[key] = button
            seg_row.addWidget(button)
        body.addWidget(SettingRow("主题", "深色适合夜间，浅色更接近 GitHub 网页版。", seg))

        self._divider(body)

        accent_host = QWidget()
        accent_row = hbox(accent_host, (0, 0, 0, 0), 10)
        for key in ACCENTS:
            button = QPushButton()
            button.setFixedSize(26, 26)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(ACCENT_LABELS.get(key, key))
            button.clicked.connect(lambda _c=False, k=key: self._set_accent(k))
            self._accent_buttons[key] = button
            accent_row.addWidget(button)
        body.addWidget(SettingRow("强调色", "按钮、选中态使用的品牌色。", accent_host))
        self._divider(body)

        self.lang_button = DropdownButton(
            [(code, native) for code, _en, native in i18n.LANGS],
            getattr(self.settings, "language", i18n.DEFAULT_LANG),
        )
        self.lang_button.changed.connect(self._set_language)
        body.addWidget(
            SettingRow(i18n.t("lang.name"), i18n.t("lang.hint"), self.lang_button)
        )

        self._refresh_segments()

    def _build_network(self) -> None:
        frame, body = self._group(
            "账号与网络",
            "Token 是可选的：不填也能用（匿名 60 次/小时，额度不足时自动走国内中转）；"
            "填了 5000 次/小时，翻页和打开详情更快。",
        )
        self.content.addWidget(frame)

        self.token_edit = QLineEdit()
        self.token_edit.setObjectName("field")
        self.token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.token_edit.setPlaceholderText("ghp_… 或 github_pat_…（只保存在本地）")
        self.token_edit.setFixedWidth(320)
        self.token_edit.editingFinished.connect(self._save_token)
        body.addWidget(SettingRow(
                "GitHub Token（可选）",
                "在 GitHub → Settings → Developer settings 生成，勾选 public_repo 只读权限即可。",
                self.token_edit,
            ))
        self._divider(body)

        self.proxy_edit = QLineEdit()
        self.proxy_edit.setObjectName("field")
        self.proxy_edit.setPlaceholderText("http://127.0.0.1:7890")
        self.proxy_edit.setFixedWidth(320)
        self.proxy_edit.editingFinished.connect(self._save_network)
        body.addWidget(SettingRow("网络代理", "下载 API 与头像时走这个代理，留空则不使用。", self.proxy_edit))
        self._divider(body)

        self.mode_button = DropdownButton(
            [(k, API_MODE_LABELS[k]) for k in API_MODES], self.settings.api_mode
        )
        self.mode_button.changed.connect(self._save_mode)
        body.addWidget(
            SettingRow(
                "接口线路",
                "自动：先直连 api.github.com，连不上或额度用完就切国内中转。",
                self.mode_button,
            )
        )
        self._divider(body)

        self.mirror_edit = QLineEdit()
        self.mirror_edit.setObjectName("field")
        self.mirror_edit.setPlaceholderText(GITHUB_MIRROR)
        self.mirror_edit.setFixedWidth(320)
        self.mirror_edit.editingFinished.connect(self._save_network)
        body.addWidget(
            SettingRow("中转地址", "国内中转的 API 前缀，默认 gh-proxy（社区服务，第三方）。", self.mirror_edit)
        )
        self._divider(body)

        self.base_edit = QLineEdit()
        self.base_edit.setObjectName("field")
        self.base_edit.setPlaceholderText("https://api.github.com")
        self.base_edit.setFixedWidth(320)
        self.base_edit.editingFinished.connect(self._save_network)
        body.addWidget(
            SettingRow("自定义地址", "仅「接口线路 = 自定义」时生效，填自己的反代。", self.base_edit)
        )
        self._divider(body)

        quota_host = QWidget()
        quota_row = hbox(quota_host, (0, 0, 0, 0), 10)
        self.quota_label = label("未检测", "hint")
        self.quota_label.setMinimumWidth(300)
        quota_row.addWidget(self.quota_label, 1)
        check = QPushButton("检测线路")
        check.setObjectName("ghostBtn")
        check.setFixedSize(96, 30)
        check.setCursor(Qt.CursorShape.PointingHandCursor)
        check.setToolTip("逐条探测所有免 Token 线路，显示各自剩余额度")
        check.clicked.connect(self._check_quota)
        quota_row.addWidget(check)
        body.addWidget(SettingRow(
                "接口线路检测",
                "自动模式会把下面几条挨个试一遍，选剩余额度最多、延迟最低的一条；某条挂了会自动换。",
                quota_host,
            ))

        self.route_list = label("", "hint")
        self.route_list.setWordWrap(True)
        self.route_list.setTextFormat(Qt.TextFormat.RichText)
        self.route_list.hide()
        body.addWidget(self.route_list)

        self.token_edit.setText(self.settings.token)
        self.proxy_edit.setText(self.settings.proxy)
        self.mirror_edit.setText(self.settings.api_proxy_base)
        self.base_edit.setText(self.settings.api_base)

    def _build_downloads(self) -> None:
        frame, body = self._group("下载", "所有文件都保存到你指定的目录，程序不会自动运行下载到的文件。")
        self.content.addWidget(frame)

        folder_host = QWidget()
        folder_row = hbox(folder_host, (0, 0, 0, 0), 10)
        self.folder_label = label(self.settings.download_dir, "hint")
        self.folder_label.setMaximumWidth(360)
        folder_row.addWidget(self.folder_label)
        pick = QPushButton("更改")
        pick.setObjectName("ghostBtn")
        pick.setFixedSize(78, 30)
        pick.setCursor(Qt.CursorShape.PointingHandCursor)
        pick.clicked.connect(self._pick_folder)
        folder_row.addWidget(pick)
        body.addWidget(SettingRow("下载目录", "每个应用会建一个「名称-版本」子目录。", folder_host))
        self._divider(body)

        self.concurrency = DropdownButton(
            [(str(n), f"{n} 个") for n in range(1, 6)],
            str(self.settings.concurrency),
        )
        self.concurrency.changed.connect(self._save_concurrency)
        body.addWidget(SettingRow("同时下载", "带宽有限时建议 1–2 个，避免互相抢速度。", self.concurrency))
        self._divider(body)

        self.confirm_switch = ToggleSwitch(self.settings.confirm_download)
        self.confirm_switch.toggled.connect(self._save_confirm)
        body.addWidget(SettingRow("下载前确认来源", "每次下载前提示 Release 来源，避免误点。", self.confirm_switch))
        self._divider(body)

        self.images_switch = ToggleSwitch(self.settings.readme_images)
        self.images_switch.toggled.connect(self._save_images)
        body.addWidget(SettingRow("加载 README 图片", "关闭后说明页只显示文字，更省流量。", self.images_switch))
        self._divider(body)

        self.update_switch = ToggleSwitch(getattr(self.settings, "auto_check_update", True))
        self.update_switch.toggled.connect(self._save_autocheck)
        body.addWidget(SettingRow("启动时检查更新", "后台静默查一次新版本，有更新才提示（走加速线路下载）。", self.update_switch))
        self._divider(body)

        self.sync_switch = ToggleSwitch(getattr(self.settings, "remote_sync", True))
        self.sync_switch.toggled.connect(self._save_remote_sync)
        body.addWidget(
            SettingRow(
                "启动时同步公共目录",
                "内置目录在安装包里；别人手动上架的应用放在公共仓库里，启动后悄悄拉一次合并进来。",
                self.sync_switch,
            )
        )

    def _build_publish(self) -> None:
        frame, body = self._group(
            "发布",
            "把应用上传到公共目录，所有客户端下次启动会自动同步到。"
            "读取公开免 Token；写入需要你自己的 GitHub 个人访问令牌（勾 repo 权限即可）。",
        )
        self.content.addWidget(frame)

        self.publish_token = QLineEdit(self.settings.publish_token)
        self.publish_token.setObjectName("field")
        self.publish_token.setEchoMode(QLineEdit.EchoMode.Password)
        self.publish_token.setPlaceholderText("ghp_… / github_pat_…（不填就只能加在本机）")
        self.publish_token.setFixedWidth(320)
        self.publish_token.editingFinished.connect(self._save_publish_token)
        body.addWidget(
            SettingRow(
                "GitHub 发布令牌",
                "只用于把上架记录提交到 ghas-catalog 仓库，保存在本地 config.json，不会发给任何第三方。",
                self.publish_token,
            )
        )
        self._divider(body)

        sync_btn = QPushButton("立即同步目录")
        sync_btn.setObjectName("ghostBtn")
        sync_btn.setFixedHeight(30)
        sync_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        sync_btn.clicked.connect(self._sync_now)
        self.remote_count = label("", "hint")
        row_host = QWidget()
        row = hbox(row_host, (0, 0, 0, 0), 10)
        row.addWidget(sync_btn)
        row.addWidget(self.remote_count, 1)
        body.addWidget(SettingRow("公共目录", "也可以手动拉一次，看看有没有新上架的应用。", row_host))

    def _sync_now(self) -> None:
        from .. import remote

        self.remote_count.setText("同步中…")

        def work():
            return remote.fetch(force=True)

        def ok(state):
            added = 0
            try:
                added = ctx().catalog.apply_remote(state)
            except Exception:  # noqa: BLE001
                pass
            self.remote_count.setText(f"{len(state.apps)} 个公共条目，本次新增 {added}")
            self._toast(f"目录已同步，新增 {added} 个应用", "ok")

        def fail(exc):
            self.remote_count.setText(f"同步失败：{exc}")
            self._toast(f"同步失败：{exc}", "error")

        ctx().bg.submit(work, ok, fail)

    def _build_translate(self) -> None:
        frame, body = self._group(
            "翻译",
            "把英文简介和 README 翻成中文。默认用内置神经翻译模型：本地推理、不联网、"
            "不需要任何 Key、不占 GitHub 额度，首次使用前下载一次模型即可。",
        )
        self.content.addWidget(frame)

        self.tr_provider = DropdownButton(
            [
                ("nmt", "内置翻译模型（本地神经网络）"),
                ("offline", "词表翻译（降级，术语级）"),
                ("github", "GitHub Models（用 GitHub Token）"),
                ("openai", "OpenAI 兼容接口（DeepSeek/Ollama）"),
                ("mymemory", "免费公共接口（有额度）"),
                ("off", "不启用"),
            ],
            self.settings.translate_provider,
        )
        self.tr_provider.changed.connect(self._on_provider_changed)
        body.addWidget(
            SettingRow(
                "翻译服务",
                "内置模型会按中文语序重写句子；词表模式只替换术语，句子结构保持英文，适合应急。",
                self.tr_provider,
            )
        )
        self._divider(body)

        self._build_model_frame(body)
        self._divider(body)

        self.card_tr_switch = ToggleSwitch(getattr(self.settings, "auto_translate", True))
        self.card_tr_switch.toggled.connect(self._save_card_translate)
        body.addWidget(
            SettingRow(
                "卡片简介译成中文",
                "商店列表里的英文简介自动翻成中文（先显示原文，译好后就地替换；译过的会缓存，不会重复算）。",
                self.card_tr_switch,
            )
        )
        self._divider(body)

        self.tr_base = QLineEdit()
        self.tr_base.setObjectName("field")
        self.tr_base.setPlaceholderText("https://api.deepseek.com/v1")
        self.tr_base.setFixedWidth(320)
        self.tr_base.editingFinished.connect(self._save_translate)
        self.tr_base_row = SettingRow(
            "接口地址",
            "仅 OpenAI 兼容接口用；GitHub Models 固定走 models.github.ai。",
            self.tr_base,
        )
        body.addWidget(self.tr_base_row)
        self._divider(body)

        self.tr_key = QLineEdit()
        self.tr_key.setObjectName("field")
        self.tr_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.tr_key.setPlaceholderText("sk-…（内置模型 / GitHub Models 留空）")
        self.tr_key.setFixedWidth(320)
        self.tr_key.editingFinished.connect(self._save_translate)
        self.tr_key_row = SettingRow(
            "API Key", "只有 OpenAI 兼容接口需要；GitHub Models 用上面那个 Token。", self.tr_key
        )
        body.addWidget(self.tr_key_row)
        self._divider(body)

        self.tr_model = QLineEdit()
        self.tr_model.setObjectName("field")
        self.tr_model.setPlaceholderText("deepseek-chat / glm-4-flash / qwen-plus")
        self.tr_model.setFixedWidth(320)
        self.tr_model.editingFinished.connect(self._save_translate)
        self.tr_model_row = SettingRow(
            "模型名",
            "GitHub Models 填 publisher/model（如 openai/gpt-4o-mini），留空用默认。",
            self.tr_model,
        )
        body.addWidget(self.tr_model_row)
        self._divider(body)

        tr_test_host = QWidget()
        tr_test_row = hbox(tr_test_host, (0, 0, 0, 0), 10)
        self.tr_state = label("未测试", "hint")
        self.tr_state.setMaximumWidth(360)
        tr_test_row.addWidget(self.tr_state)
        test_btn = QPushButton("试翻一句")
        test_btn.setObjectName("ghostBtn")
        test_btn.setFixedSize(104, 30)
        test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        test_btn.clicked.connect(self._test_translate)
        tr_test_row.addWidget(test_btn)
        body.addWidget(SettingRow("连通性", "用一句英文试翻，看看译文是否正常。", tr_test_host))

        self.tr_base.setText(self.settings.translate_base)
        self.tr_key.setText(self.settings.translate_key)
        self.tr_model.setText(self.settings.translate_model)
        self._sync_translate_fields()

    def _build_model_frame(self, body) -> None:
        """内置翻译模型：档位、状态、下载、导入、删除。"""
        tier_host = QWidget()
        tier_row = hbox(tier_host, (0, 0, 0, 0), 10)
        self.tier_box = QComboBox()
        self.tier_box.setObjectName("field")
        self.tier_box.setFixedWidth(300)
        for key in ("lite", "standard"):
            spec = nmt.TIERS[key]
            size = sum(spec["files"].values()) / 1048576
            self.tier_box.addItem(f"{spec['title']} · {size:.0f} MB", key)
        current = self.tier_box.findData(nmt.MODEL_TIER)
        self.tier_box.setCurrentIndex(current if current >= 0 else 0)
        self.tier_box.currentIndexChanged.connect(self._switch_model_tier)
        tier_row.addWidget(self.tier_box)
        body.addWidget(
            SettingRow(
                "模型档位",
                "轻量 79 MB：下得快，日常看 README 够用；标准 601 MB：长文更准、但慢。"
                "切换后会按新档位重新下载（原档模型可在「删除」后腾空间）。",
                tier_host,
            )
        )
        self._divider(body)

        host = QWidget()
        row = hbox(host, (0, 0, 0, 0), 10)
        self.model_state = label("检测中…", "hint")
        self.model_state.setMinimumWidth(280)
        self.model_state.setWordWrap(True)
        row.addWidget(self.model_state, 1)

        self.model_btn = QPushButton("下载模型")
        self.model_btn.setObjectName("primaryBtn")
        self.model_btn.setFixedHeight(32)
        self.model_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model_btn.clicked.connect(self._start_model_download)
        row.addWidget(self.model_btn)

        self.model_cancel = QPushButton("取消")
        self.model_cancel.setObjectName("ghostBtn")
        self.model_cancel.setFixedSize(64, 32)
        self.model_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model_cancel.clicked.connect(self._cancel_model_download)
        self.model_cancel.hide()
        row.addWidget(self.model_cancel)

        self.model_import = QPushButton("本地导入")
        self.model_import.setObjectName("ghostBtn")
        self.model_import.setFixedSize(88, 32)
        self.model_import.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model_import.setToolTip("已经有模型文件夹（含 model.bin、sentencepiece.bpe.model 等）时，直接导进来")
        self.model_import.clicked.connect(self._import_model)
        row.addWidget(self.model_import)

        self.model_remove = QPushButton("删除")
        self.model_remove.setObjectName("ghostBtn")
        self.model_remove.setFixedSize(64, 32)
        self.model_remove.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model_remove.clicked.connect(self._remove_model)
        self.model_remove.hide()
        row.addWidget(self.model_remove)

        self.model_row = SettingRow(
            "翻译模型",
            self._tier_desc(),
            host,
        )
        body.addWidget(self.model_row)

        self.model_bar = QProgressBar()
        self.model_bar.setObjectName("modelBar")
        self.model_bar.setFixedHeight(6)
        self.model_bar.setRange(0, 1000)
        self.model_bar.setTextVisible(False)
        self.model_bar.hide()
        body.addWidget(self.model_bar)

        self.model_hint = label("", "hint")
        self.model_hint.setWordWrap(True)
        self.model_hint.hide()
        body.addWidget(self.model_hint)

        self.model_timer = QTimer(self)
        self.model_timer.setInterval(400)
        self.model_timer.timeout.connect(self._tick_model_download)
        self._dl = {"done": 0, "total": nmt.MODEL_BYTES, "text": "", "running": False,
                    "done_flag": False, "error": "", "cancel": False}

    def _build_about(self) -> None:
        frame, body = self._group("关于", f"{APP_NAME} v{APP_VERSION}")
        self.content.addWidget(frame)

        info = vbox(spacing=4)
        info.addWidget(label("数据全部来自 GitHub 公开 API，本程序不收集任何个人信息。", "hint"))
        info.addWidget(label(f"配置文件目录：{home_dir()}", "hint"))
        catalog = ctx().catalog
        info.addWidget(
            label(
                f"内置应用目录：{catalog.count:,} 个应用（快照 {catalog.generated_at[:10] or '内置'}）",
                "hint",
            )
        )
        self.route_label = label("接口线路：未检测", "hint")
        info.addWidget(self.route_label)
        body.addLayout(info)
        body.addSpacing(12)

        buttons = hbox(spacing=10)
        open_cfg = QPushButton("打开配置目录")
        open_cfg.setObjectName("ghostBtn")
        open_cfg.setCursor(Qt.CursorShape.PointingHandCursor)
        open_cfg.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(home_dir()))))
        buttons.addWidget(open_cfg)

        check_update = QPushButton("检查更新")
        check_update.setObjectName("ghostBtn")
        check_update.setCursor(Qt.CursorShape.PointingHandCursor)
        check_update.clicked.connect(self._check_update_now)
        buttons.addWidget(check_update)

        clear = QPushButton("清理图片缓存")
        clear.setObjectName("ghostBtn")
        clear.setCursor(Qt.CursorShape.PointingHandCursor)
        clear.clicked.connect(self._clear_cache)
        buttons.addWidget(clear)

        buttons.addStretch(1)
        body.addLayout(buttons)

    # ------------------------------------------------------------------ 行为
    def _set_theme(self, mode: str) -> None:
        if self.settings.theme == mode:
            return
        self.settings.theme = mode
        ctx().apply_settings(self.settings)
        self._refresh_segments()
        self.appearance_changed.emit()

    def _set_language(self, code: str) -> None:
        self.settings.language = code
        ctx().apply_settings(self.settings)
        window = ctx().window
        if window is not None and hasattr(window, "retranslate"):
            window.retranslate()
        self._toast(f"界面语言：{i18n.language_label(code)}", "ok")

    def _set_accent(self, key: str) -> None:
        if self.settings.accent == key:
            return
        self.settings.accent = key
        ctx().apply_settings(self.settings)
        self._refresh_segments()
        self.appearance_changed.emit()

    def _refresh_segments(self) -> None:
        for key, button in self._seg_buttons.items():
            button.setProperty("active", "true" if key == self.settings.theme else "false")
            button.style().unpolish(button)
            button.style().polish(button)
        palette = make_palette(self.settings.theme, self.settings.accent)
        for key, button in self._accent_buttons.items():
            color = ACCENTS[key][self.settings.theme][0]
            selected = key == self.settings.accent
            border = palette["text"] if selected else "transparent"
            button.setStyleSheet(
                f"background-color: {color}; border-radius: 13px; border: 2px solid {border};"
            )

    def _save_token(self) -> None:
        value = self.token_edit.text().strip()
        if value == self.settings.token:
            return
        self.settings.token = value
        ctx().apply_settings(self.settings)
        self._check_quota()

    def _save_network(self) -> None:
        proxy = self.proxy_edit.text().strip()
        mirror = self.mirror_edit.text().strip() or GITHUB_MIRROR
        base = self.base_edit.text().strip() or GITHUB_API
        if (
            proxy == self.settings.proxy
            and mirror == self.settings.api_proxy_base
            and base == self.settings.api_base
        ):
            return
        self.settings.proxy = proxy
        self.settings.api_proxy_base = mirror
        self.settings.api_base = base
        ctx().apply_settings(self.settings)
        self._toast("网络设置已保存", "ok")
        self._check_quota()

    def _save_mode(self, mode: str) -> None:
        self.settings.api_mode = mode
        ctx().apply_settings(self.settings)
        self._toast(f"接口线路：{API_MODE_LABELS.get(mode, mode)}", "ok")
        self._check_quota()

    # ------------------------------------------------------------------ 翻译
    def _sync_translate_fields(self) -> None:
        """内置模型 / 免费接口不需要地址和 Key，把那些行收起来。"""
        provider = self.tr_provider.current()
        remote = provider in ("github", "openai")
        self.tr_base_row.setVisible(remote)
        self.tr_model_row.setVisible(remote)
        self.tr_key_row.setVisible(provider == "openai")
        if hasattr(self, "model_state"):
            local = provider == "nmt"
            for widget in (self.model_btn, self.model_cancel, self.model_import, self.model_remove,
                           self.model_bar, self.model_hint):
                widget.setVisible(False)
            if local:
                self._refresh_model_state()
                self.model_bar.setVisible(self._dl["running"])

    def _tier_desc(self) -> str:
        return (
            f"{nmt.MODEL_TITLE}（{nmt.MODEL_QUANT}），约 {nmt.MODEL_MB:.0f} MB，只需下载一次；"
            "支持断点续传，装好后完全离线。"
        )

    def _switch_model_tier(self) -> None:
        """切档：写设置、重载模型、刷新状态。"""
        key = self.tier_box.currentData()
        if not key or key == nmt.MODEL_TIER:
            return
        if self._dl["running"]:
            self.model_hint.setText("正在下载，等这一轮结束或取消后再切档。")
            self.model_hint.show()
            index = self.tier_box.findData(nmt.MODEL_TIER)
            self.tier_box.setCurrentIndex(index if index >= 0 else 0)
            return
        self.settings.model_tier = key
        self.settings.save()
        nmt.activate_tier(key)
        nmt.reset_engine()
        self._dl.update(done=0, total=nmt.MODEL_BYTES)
        self.model_row.set_desc(self._tier_desc())
        self._refresh_model_state()
        window = ctx().window
        if window is not None:
            window.toast.show_message(f"已切到 {nmt.MODEL_TITLE}（{nmt.MODEL_MB:.0f} MB）", "info")

    def _refresh_model_state(self) -> None:
        info = nmt.status()
        self._model_info = info
        if info["ready"]:
            used = info["installed_bytes"] / 1024 / 1024
            self.model_state.setText(f"已就绪 · {info['title']} · {used:.0f} MB")
            self.model_btn.hide()
            self.model_remove.show()
            self.model_import.show()
            self.model_bar.hide()
            return
        if not info["deps_ok"]:
            self.model_state.setText("缺推理库：pip install ctranslate2 sentencepiece")
        else:
            self.model_state.setText(f"未下载 · 需要约 {info['mb']} MB")
        self.model_btn.show()
        self.model_remove.hide()
        self.model_import.show()

    def _start_model_download(self) -> None:
        if self._dl["running"]:
            return
        info = nmt.status()
        if not info["deps_ok"]:
            self.model_hint.setText(f"{nmt.INSTALL_HINT}；装好后再点下载。")
            self.model_hint.show()
            return
        self._dl.update(done=nmt.installed_bytes(), total=nmt.MODEL_BYTES, text="准备中…",
                        running=True, done_flag=False, error="", cancel=False)
        self.model_btn.hide()
        self.model_cancel.show()
        self.model_bar.setVisible(True)
        self.model_bar.setValue(0)
        self.model_hint.setText("正在选源…（HuggingFace / hf-mirror / gh-proxy 自动挑最快的）")
        self.model_hint.show()
        self.model_timer.start()

        state = self._dl
        proxy = self.settings.proxy

        def work():
            return nmt.download(
                progress=lambda done, total, label: state.update(done=done, total=total, text=label),
                cancelled=lambda: state["cancel"],
                proxy=proxy,
            )

        def ok(result):
            state.update(running=False, done_flag=True)
            label_name, folder = result
            self.model_timer.stop()
            self.model_bar.setValue(1000)
            self.model_bar.hide()
            self._refresh_model_state()
            self.model_hint.setText(f"模型已就绪（来源 {label_name}）：{folder}")
            nmt.reset_engine()
            self._toast("内置翻译模型下载完成，现在可以直接「译成中文」了", "ok")

        def fail(exc):
            state.update(running=False, error=str(exc))
            self.model_timer.stop()
            self.model_bar.hide()
            self.model_btn.show()
            self.model_cancel.hide()
            self.model_hint.setText(f"下载失败：{exc}")
            self.model_hint.show()
            self._refresh_model_state()
            self._toast(str(exc) or "下载失败", "error")

        ctx().bg.submit(work, ok, fail)

    def _tick_model_download(self) -> None:
        state = self._dl
        done, total = state["done"], max(1, state["total"])
        self.model_bar.setValue(int(done * 1000 / total))
        percent = done * 100 / total
        self.model_hint.setText(f"下载中 {percent:.1f}% · {done / 1024 / 1024:.0f} / {total / 1024 / 1024:.0f} MB · {state['text']}")

    def _cancel_model_download(self) -> None:
        self._dl["cancel"] = True
        self.model_hint.setText("正在停止…")

    def _import_model(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择模型文件夹", str(Path.home()))
        if not folder:
            return
        try:
            nmt.import_folder(folder)
        except nmt.NmtError as exc:
            self._toast(str(exc), "error", 5000)
            return
        nmt.reset_engine()
        self._refresh_model_state()
        self.model_hint.setText("模型已导入")
        self.model_hint.show()
        self._toast("模型已导入，可以直接翻译了", "ok")

    def _remove_model(self) -> None:
        freed = nmt.remove_model()
        nmt.reset_engine()
        self._refresh_model_state()
        self.model_hint.setText(f"已删除模型，释放 {freed} MB")
        self.model_hint.show()
        self._toast(f"已删除翻译模型（{freed} MB）", "ok")

    def _on_provider_changed(self, *_args) -> None:
        """切换后端时，把地址/模型预填成该后端默认值，省得自己记。"""
        provider = self.tr_provider.current()
        self._sync_translate_fields()
        if provider == "github":
            self.tr_base.setText("https://models.github.ai/inference")
            self.tr_model.setText("openai/gpt-4o-mini")
            if not self.tr_key.text().strip():
                self.tr_key.setPlaceholderText("GitHub Models 不需要 Key")
        elif provider == "openai":
            base = self.tr_base.text().strip()
            if not base or "models.github.ai" in base:
                self.tr_base.setText("https://api.deepseek.com/v1")
            if not self.tr_model.text().strip():
                self.tr_model.setText("deepseek-chat")
        self._save_translate()

    def _save_translate(self, *_args) -> None:
        provider = self.tr_provider.current()
        self.settings.translate_provider = provider
        self.settings.translate_base = self.tr_base.text().strip()
        self.settings.translate_key = self.tr_key.text().strip()
        self.settings.translate_model = self.tr_model.text().strip()
        if provider == "openai" and not self.settings.translate_base:
            self.settings.translate_base = "https://api.deepseek.com/v1"
        ctx().apply_settings(self.settings)

    def _test_translate(self) -> None:
        self._save_translate()
        tr = ctx().translator
        if not tr.configured():
            self.tr_state.setText(tr.why_not())
            if tr.provider == "nmt":
                self._refresh_model_state()
            return
        self.tr_state.setText("试翻中…（首次要加载模型，约几秒）")

        def work():
            return tr.translate("An open-source alternative to AirDrop for local file transfer.")

        def ok(text):
            snippet = text.replace("\n", " ")[:48]
            self.tr_state.setText(f"可用：{snippet}")

        def fail(exc):
            self.tr_state.setText(f"失败：{exc}")

        ctx().bg.submit(work, ok, fail)

    def _check_quota(self) -> None:
        self.quota_label.setText("检测中…（逐条探测线路）")

        def work():
            items = ctx().api.probe_routes()
            best = ctx().api.resolve_route(force=True)
            return items, best

        def ok(result):
            items, best = result
            usable = [item for item in items if item["ok"]]
            if not usable:
                self.quota_label.setText("所有线路都不通，检查网络 / 代理")
            else:
                top = min(usable, key=lambda it: (-(it["remaining"] or 0), it["latency"]))
                self.quota_label.setText(
                    f"当前：{ctx().api.route_label} · 剩余 {top['remaining'] if top['remaining'] is not None else '未知'} 次"
                )
            rows = []
            for item in items:
                if item["ok"]:
                    remaining = item["remaining"]
                    text = f"剩余 {remaining}" if remaining is not None else "可用"
                    hint = f"{item['latency']:.1f}s"
                    mark = "●" if item["base"] == best else "○"
                    rows.append(f"{mark} {item['label']}：{text} · {hint}")
                else:
                    rows.append(f"× {item['label']}：{item['error'] or '不可用'}")
            self.route_list.setText("<br>".join(rows))
            self.route_list.show()
            self.route_label.setText(f"接口线路：{ctx().api.route_label}（{len(usable)}/{len(items)} 条可用）")

        def fail(exc):
            self.quota_label.setText(f"检测失败：{exc}")

        ctx().bg.submit(work, ok, fail)

    def _save_concurrency(self, value: str) -> None:
        try:
            self.settings.concurrency = int(value)
        except ValueError:
            return
        ctx().apply_settings(self.settings)

    def _save_confirm(self, checked: bool) -> None:
        self.settings.confirm_download = checked
        ctx().apply_settings(self.settings)

    def _save_images(self, checked: bool) -> None:
        self.settings.readme_images = checked
        ctx().apply_settings(self.settings)

    def _save_autocheck(self, checked: bool) -> None:
        self.settings.auto_check_update = checked
        ctx().apply_settings(self.settings)

    def _save_remote_sync(self, checked: bool) -> None:
        self.settings.remote_sync = checked
        ctx().apply_settings(self.settings)

    def _save_card_translate(self, checked: bool) -> None:
        self.settings.auto_translate = checked
        ctx().apply_settings(self.settings)
        self._toast("已开启卡片翻译" if checked else "已关闭卡片翻译", "ok")

    def _save_publish_token(self) -> None:
        self.settings.publish_token = self.publish_token.text().strip()
        ctx().apply_settings(self.settings)
        self._toast("发布令牌已保存" if self.settings.publish_token else "已清空发布令牌", "ok")

    def _check_update_now(self) -> None:
        """手动检查更新：后台查，有更新就弹窗，没有就一句提示。"""
        from .update_dialog import check_and_ask

        self._toast("正在检查更新…", "info")
        check_and_ask(self, ctx().api, silent=False)

    def _pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择下载目录", self.settings.download_dir)
        if folder:
            self.settings.download_dir = folder
            ctx().apply_settings(self.settings)
            self.folder_label.setText(folder)

    def _clear_cache(self) -> None:
        count = clear_image_cache()
        self._toast(f"已清理 {count} 个缓存文件", "ok")

    def _toast(self, text: str, kind: str = "info") -> None:
        window = ctx().window
        if window is not None and hasattr(window, "toast"):
            window.toast.show_message(text, kind)

    def on_shown(self) -> None:
        self.token_edit.setText(self.settings.token)
        self.proxy_edit.setText(self.settings.proxy)
        self.mirror_edit.setText(self.settings.api_proxy_base)
        self.base_edit.setText(self.settings.api_base)
        self.folder_label.setText(self.settings.download_dir)
        self._sync_translate_fields()
        # 多线路探测要发好几条请求，只在第一次进设置页时自动跑一次，之后点「检测线路」再跑
        if not self._quota_checked:
            self._quota_checked = True
            self._check_quota()
        else:
            remaining = getattr(ctx().api, "route_remaining", None)
            route = getattr(ctx().api, "route_label", "未检测")
            self.quota_label.setText(f"{route} · 剩余 {remaining if remaining is not None else '未知'} 次")

    def apply_theme(self, palette: dict) -> None:
        self._refresh_segments()
