"""Windows desktop interface for Attorney Adventure Translator."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import tempfile
from collections.abc import Callable
from copy import deepcopy
from hashlib import sha256
from html import escape
from math import ceil
from pathlib import Path
from threading import Event
from time import monotonic
from unittest.mock import patch

from PySide6.QtCore import QAbstractTableModel, QItemSelectionModel, QModelIndex, QPoint, QSize, QSortFilterProxyModel, QThread, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout, QFrame, QHBoxLayout, QHeaderView,
    QInputDialog, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit,
    QProgressBar, QProgressDialog, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget,
    QTableView, QTableWidget, QTableWidgetItem, QToolButton, QToolTip, QVBoxLayout, QWidget,
)

import backend
import engine
import glossary_file
import messages
from ui_language import ENGLISH, HELP, flag_icon, help_text, set_language, tr
from version import APP_VERSION


APP_NAME = "Attorney Adventure Translator"
SUBSCRIPTION = "ChatGPT Subscription"
USAGE_URL = "https://chatgpt.com/settings/usage"
REVIEW_JOBS = ("复核译文", "Batch 复核")
BATCH_JOBS = ("Batch 翻译", "Batch 复核")
WORK_JOBS = ("翻译文本", "复核译文", *BATCH_JOBS)
_PENDING_UNSET = object()
LANGUAGES = (
    ("简体中文", "zh-CN"), ("繁体中文", "zh-TW"), ("日本语", "ja"), ("韩语", "ko"),
    ("英语", "en"), ("法语", "fr"), ("德语", "de"), ("西班牙语", "es"),
    ("巴西葡萄牙语", "pt-BR"), ("意大利语", "it"), ("俄语", "ru"),
    ("波兰语", "pl"), ("阿拉伯语", "ar"), ("越南语", "vi"), ("泰语", "th"),
)
LANGUAGE_TAG = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*")
MODES = (
    ("快速翻译", "quick", "使用一个服务翻译待处理文本。"),
    ("上下文翻译", "context", "结合文本位置和同一段落、场景或界面中可识别的前后原文翻译。"),
    ("机器初译 + 模型润色", "hybrid", "先用机器翻译，再由独立的语言模型结合上下文润色。"),
)
PRESETS = {
    "默认": "",
    "法庭对白": "\n庭审用语要准确，证词与反驳要清晰。保留人物之间的语气差异及对白节奏。",
    "界面与菜单": "\n界面文案尽量简短自然，按钮使用清晰的动词，同一功能的名称始终一致。",
}
SERVICE_OPTIONS = {
    "api_key": "", "remember": False, "region": "", "base_url": "", "model": "", "llm_params": {}, "llm_extra": {},
}
PROFILE_NUMBERS = {
    "timeout": (5, 600, 60), "retries": (0, 8, 2), "batch_size": (1, 100, 20),
    "concurrency": (2, 8, 2), "context_depth": (0, 30, 4), "review_context_depth": (0, 30, 12),
}


def preset_text(preset: str, code: str, *, legacy: bool = False) -> str:
    if code == "en":
        prompt = messages.LEGACY_DEFAULT_PROMPT_EN if legacy else messages.DEFAULT_PROMPT_EN
        return prompt + ENGLISH.get(PRESETS[preset], PRESETS[preset])
    prompt = engine.LEGACY_DEFAULT_PROMPT if legacy else engine.DEFAULT_PROMPT
    return prompt + PRESETS[preset]


BUILTIN_PRESETS = {preset_text(name, code, legacy=legacy): name
                   for name in PRESETS for code in ("zh-CN", "en") for legacy in (False, True)}


def profile_text(text: object, default: str = "") -> str:
    if not isinstance(text, str):
        return default
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\u2028", "\n").replace("\u2029", "\n").replace("\u00a0", " ")


def normalize_service(provider: str, source: dict) -> dict:
    options = {}
    for key in ("api_key", "region", "base_url", "model"):
        value = source.get(key)
        options[key] = value.strip() if isinstance(value, str) else ""
    options["remember"] = source.get("remember") is True
    stored_params, stored_extra = source.get("llm_params"), source.get("llm_extra")
    params = deepcopy(stored_params) if isinstance(stored_params, dict) else {}
    extra = deepcopy(stored_extra) if isinstance(stored_extra, dict) else {}
    if provider == SUBSCRIPTION:
        options.update(api_key="", remember=False, region="", base_url="")
        params = {key: params[key] for key in ("reasoning_effort", "thinking") if key in params}
        extra = {}
    else:
        protected = source.get("protected_key")
        if source.get("key_decrypt_failed") is True and protected is not None and protected != "":
            options.update(key_decrypt_failed=True, protected_key=deepcopy(protected))
        if provider in engine.LLM_PROVIDERS and "llm_params" not in source and "temperature" in source:
            try:
                legacy = engine.model_request_options(provider, options["model"], {"temperature": source["temperature"]})
            except (engine.TranslationError, TypeError, ValueError):
                legacy = {}
            if "temperature" in legacy:
                params["temperature"] = legacy["temperature"]
            if "thinking" in legacy:
                params["thinking"] = "off"
    return options | {"llm_params": params, "llm_extra": extra}


def normalize_service_slot(source: object, providers: list[str]) -> dict:
    if not isinstance(source, dict):
        source = {}
    provider = source.get("provider")
    if provider in providers:
        active_options = normalize_service(provider, source)
    else:
        provider, active_options = providers[0], deepcopy(SERVICE_OPTIONS)
    inactive = {}
    saved_options = source.get("provider_options")
    if isinstance(saved_options, dict):
        for name, options in saved_options.items():
            if name not in providers or not isinstance(options, dict):
                continue
            normalized = normalize_service(name, options)
            if name == provider and source.get("provider") not in providers:
                active_options = normalized
            elif name != provider and normalized != SERVICE_OPTIONS:
                inactive[name] = normalized
    return {"provider": provider, **active_options, "provider_options": inactive}


def normalize_profile(source: object) -> dict:
    if not isinstance(source, dict):
        source = {}
    normalized = dict(source)
    for key in ("temperature", "review_batch_size", "key_decrypt_failed", "protected_key"):
        normalized.pop(key, None)
    normalized.update(normalize_service_slot(source, engine.PROVIDERS))
    normalized["secondary"] = normalize_service_slot(source.get("secondary"), engine.LLM_PROVIDERS)
    mode = source.get("mode")
    if mode == "review":
        mode = "context" if normalized["provider"] in engine.LLM_PROVIDERS else "quick"
    normalized["mode"] = mode if mode in ("quick", "context", "hybrid") else "quick"
    normalized["parallel"] = source.get("parallel") is True
    normalized["batch_enabled"] = source.get("batch_enabled") is True
    normalized["batch_base_url"] = profile_text(source.get("batch_base_url")).strip()
    scope = source.get("review_scope")
    normalized["review_scope"] = scope if scope in ("single", "segment") else "single"
    for name, (low, high, default) in PROFILE_NUMBERS.items():
        normalized[name] = bounded_int(source, name, default, low, high)
    import prompt_profiles
    normalized.update(prompt_profiles.normalize(source))
    return normalized


def model_profile(source: object) -> dict:
    profile = normalize_profile(source)
    for name in ("prompt", "review_prompt", "glossary"):
        profile.pop(name, None)
    return profile


def commit_profile_credentials(profile: dict) -> dict:
    committed = deepcopy(profile)
    for slot in (committed, committed["secondary"]):
        for options in (slot, *slot["provider_options"].values()):
            if options["api_key"] or not options["remember"]:
                options.pop("protected_key", None)
                options.pop("key_decrypt_failed", None)
    return normalize_profile(committed)


STYLE = """
QMainWindow, QWidget#Content, QScrollArea, QWidget#Page { background: #f3f5f9; color: #172238; }
QWidget#Navigation { background: #162238; }
QLabel#BrandMark { background: #97eed6; color: #142d2e; border-radius: 12px; font-size: 22px; font-weight: 700; }
QLabel#BrandTitle { color: #f6f9ff; font-size: 19px; font-weight: 700; }
QLabel#BrandDetail, QLabel#NavigationHint { color: #b7c8e4; font-size: 12px; }
QPushButton[nav="true"] {
    color: #dce7fb; background: transparent; text-align: left; min-height: 28px;
    border: 1px solid transparent; padding: 8px 12px; font-weight: 600; border-radius: 8px;
}
QPushButton[nav="true"]:hover { background: #263652; }
QPushButton[nav="true"]:checked { background: #2b3e5e; color: #ffffff; }
QPushButton[nav="true"]:focus { border-color: #97eed6; }
QPushButton[language="true"] { color: #dce7fb; background: #162238; border-color: #465a78; font-size: 11px; padding: 3px 8px; }
QPushButton[language="true"]:hover { background: #263652; }
QPushButton[language="true"]:checked { background: #2b3e5e; border-color: #97eed6; color: #ffffff; }
QPushButton[language="true"]:focus { border-color: #97eed6; padding: 2px 7px; }
QPushButton[language="true"]:disabled { color: #b7c8e4; }
QFrame#Card { background: #ffffff; border: 1px solid #dce3ef; border-radius: 12px; }
QFrame#Line { border: 0; background: #e3e8f1; max-height: 1px; }
QFrame#Metric { background: #f1f4fa; border-radius: 8px; }
QLabel#PageTitle { font-size: 30px; font-weight: 700; color: #142039; }
QLabel#CardTitle { font-size: 17px; font-weight: 700; color: #182742; }
QLabel#Body { color: #53637c; }
QLabel#MetricValue { font-size: 19px; font-weight: 700; color: #243c73; }
QLabel#Status { background: #e5edf9; color: #234474; padding: 7px 11px; border-radius: 7px; font-weight: 600; }
QLabel#Status[level="ready"] { background: #def3ec; color: #165743; }
QLabel#Status[level="error"] { background: #fbe8e5; color: #91352d; }
QLabel#Status[level="busy"] { background: #e6edfe; color: #264595; }
QLabel#ProfileStatus { color: #186448; font-size: 12px; font-weight: 700; }
QLabel#ProfileStatus[state="dirty"] { color: #ad2c35; }
QLabel#CredentialStatus { color: #845310; }
QPushButton {
    color: #243655; background: #fff; border: 1px solid #bdc9dd;
    border-radius: 7px; padding: 7px 13px; min-height: 20px;
}
QPushButton:hover { background: #edf2fb; border-color: #8b9fc0; }
QPushButton:focus { border: 2px solid #2c50b5; padding: 6px 12px; }
QPushButton:pressed { background: #dce7fb; }
QPushButton:disabled { color: #677690; background: #f0f3f8; border-color: #dce3ed; }
QPushButton[primary="true"] { color: white; background: #2c50b5; border-color: #2c50b5; font-weight: 700; }
QPushButton[primary="true"]:hover { background: #234399; border-color: #234399; }
QPushButton[primary="true"]:focus { border-color: #182950; }
QPushButton[primary="true"]:pressed { background: #1d357e; }
QPushButton[primary="true"]:disabled { background: #e1e7f4; border-color: #d5deef; color: #667591; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit {
    background: #ffffff; color: #182640; border: 1px solid #bdc9dd; border-radius: 7px;
    padding: 6px 9px; min-height: 21px; selection-background-color: #2c50b5;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus { border-color: #2c50b5; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QPlainTextEdit:disabled { background: #eef1f7; color: #677690; }
QCheckBox { spacing: 8px; padding: 4px 0; }
QComboBox QAbstractItemView { background: #fff; color: #192946; selection-background-color: #2c50b5; selection-color: white; }
QProgressBar { background: #e5ebf7; border: 0; border-radius: 5px; }
QProgressBar::chunk { background: #3c62cb; border-radius: 5px; }
QTableView { background: #ffffff; alternate-background-color: #f5f7fb; border: 1px solid #dce3ef; border-radius: 7px; gridline-color: #e2e8f2; }
QTableView::item { color: #273754; padding: 3px 7px; }
QTableView::item:selected { background: #dce7fb; color: #142b64; }
QHeaderView::section { background: #edf2fa; color: #314569; padding: 7px; border: 0; border-bottom: 1px solid #dce3ef; font-weight: 700; }
QScrollArea { border: 0; }
QScrollBar:vertical { width: 12px; background: #e9edf5; margin: 0; }
QScrollBar::handle:vertical { background: #b9c7dd; border-radius: 4px; margin: 2px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #8da2c2; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QToolTip { background: #243655; color: #ffffff; border: 1px solid #344664; padding: 4px; }
QToolButton#Help { background: #edf2fb; color: #345783; border: 1px solid #9fb2ce; border-radius: 9px; font-size: 11px; font-weight: 700; padding: 0; }
QToolButton#Help:hover, QToolButton#Help:focus { border-color: #2c50b5; background: #dce7fb; }
"""


def label(text: str, role: str = "", wrap: bool = False) -> QLabel:
    item = QLabel(text)
    item.setTextFormat(Qt.TextFormat.PlainText)
    item.setWordWrap(wrap)
    if role:
        item.setObjectName(role)
    return item


def button(text: str, action: Callable, *, primary: bool = False) -> QPushButton:
    control = QPushButton(text)
    control.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        control.setProperty("primary", True)
    control.clicked.connect(action)
    return control


def row(*items, spacing: int = 8) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setSpacing(spacing)
    for item in items:
        if isinstance(item, int):
            layout.addStretch(item)
        elif isinstance(item, QWidget):
            layout.addWidget(item)
        else:
            layout.addLayout(item)
    return layout


def tooltip_html(value: object) -> str:
    """Render plain text literally inside a Qt rich-text tooltip."""
    text = str(value)
    if not text:
        return ""
    return f'<span style="white-space: pre-wrap;">{escape(text)}</span>'


def with_help(control: QWidget, topic: str) -> QWidget:
    """Keep contextual help next to its control and in the keyboard tab order."""
    description = help_text(topic)
    guide = QToolButton()
    guide.setObjectName("Help")
    guide.setFixedSize(18, 18)
    guide.setText("?")
    guide.setAccessibleName(tr("帮助：{control}", control=tr(topic)))
    guide.setAccessibleDescription(description)
    guide.setToolTip(f'<table width="320"><tr><td>{escape(description)}</td></tr></table>')
    guide.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    guide.setCursor(Qt.CursorShape.WhatsThisCursor)
    guide.clicked.connect(lambda: QToolTip.showText(guide.mapToGlobal(QPoint(0, guide.height() + 3)), guide.toolTip(), guide))
    wrapper = QWidget()
    layout = row(control, guide, spacing=5)
    layout.setContentsMargins(0, 0, 0, 0)
    wrapper.setLayout(layout)
    wrapper.setSizePolicy(control.sizePolicy())
    return wrapper


def card(title: str, detail: str = "") -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("Card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 13, 18, 15)
    layout.setSpacing(8)
    layout.addWidget(label(title, "CardTitle"))
    if detail:
        layout.addWidget(label(detail, "Body", wrap=True))
    return frame, layout


def form() -> QFormLayout:
    layout = QFormLayout()
    layout.setHorizontalSpacing(15)
    layout.setVerticalSpacing(9)
    layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    layout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    return layout


def form_row(layout: QFormLayout, title: str, control: QWidget | QHBoxLayout, buddy: QWidget | None = None) -> None:
    title_label = label(tr(title))
    focus = buddy if buddy is not None else control
    if isinstance(focus, QWidget):
        title_label.setBuddy(focus)
        focus.setAccessibleName(tr(title).replace("&", ""))
    caption = with_help(title_label, title) if title in HELP else title_label
    layout.addRow(caption, control)


def set_combo(combo: QComboBox, value: str) -> None:
    index = combo.findData(value)
    if index < 0:
        index = combo.findText(value)
    if index >= 0:
        combo.setCurrentIndex(index)


def bounded_int(source: dict, key: str, default: int, low: int, high: int) -> int:
    """Return a stored integer only when its type and range are safe."""
    value = source.get(key, default)
    if type(value) is not int or not low <= value <= high:
        return default
    return value


def offer_error(parent: QWidget, title: str, error: object) -> None:
    text = messages.localize(str(error), getattr(parent, "ui_language", "zh-CN"))
    dialog = QMessageBox(QMessageBox.Icon.Warning, title, text, QMessageBox.StandardButton.Ok, parent)
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    dialog.exec()


def confirm(parent: QWidget, title: str, message: str, action: str) -> bool:
    dialog = QMessageBox(QMessageBox.Icon.Question, title, message, QMessageBox.StandardButton.Cancel, parent)
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    apply_button = dialog.addButton(action, QMessageBox.ButtonRole.AcceptRole)
    dialog.setDefaultButton(dialog.button(QMessageBox.StandardButton.Cancel))
    dialog.exec()
    return dialog.clickedButton() == apply_button


class Job(QThread):
    progress = Signal(int, int, str)

    def __init__(self, action: Callable, parent: QWidget):
        super().__init__(parent)
        self.action = action
        self.cancel = Event()
        self.result = None
        self.error = None

    def run(self) -> None:
        try:
            self.result = self.action(self)
        except Exception as error:
            self.error = error


class MemoryTable(QAbstractTableModel):
    HEADERS = ("状态", "原文", "译文")

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.entries: list[dict] = []

    def replace(self, entries: list[dict]) -> None:
        self.beginResetModel()
        self.entries = entries
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.entries)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return tr(self.HEADERS[section])
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return None
        entry = self.entries[index.row()]
        status = tr("已锁定") if entry.get("locked") else tr("已翻译") if entry.get("translation") else tr("未翻译")
        text = str((status, entry.get("source", ""), entry.get("translation", ""))[index.column()] or "")
        return tooltip_html(text) if role == Qt.ItemDataRole.ToolTipRole else text


class MemoryFilter(QSortFilterProxyModel):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.query = ""
        self.state = "all"

    def filterAcceptsRow(self, source_row, source_parent) -> bool:
        entry = self.sourceModel().entries[source_row]
        if self.state == "locked" and not entry.get("locked"):
            return False
        if self.state == "translated" and not entry.get("translation"):
            return False
        if self.state == "missing" and entry.get("translation"):
            return False
        return not self.query or any(
            self.query in str(entry.get(key, "")).casefold()
            for key in ("source", "translation", "key", "context", "id")
        )


class SharedImportPreview(QDialog):
    """Review a shared package before choosing whether to update existing entries."""
    def __init__(self, parent, preview, current_version=None):
        super().__init__(parent)
        self.setWindowTitle(tr("共享译文包预览"))
        self.resize(900, 520)
        self.update_existing = False
        self.version_mismatch = bool(preview.get("version_mismatch"))
        layout = QVBoxLayout(self)
        unknown = tr("未知")
        layout.addWidget(QLabel(tr("译文包游戏版本：{package} · 发布日期：{date} · 修订：{revision} · 当前游戏版本：{current}",
                                  package=preview.get("game_version") or unknown, date=preview.get("release_date") or unknown,
                                  revision=preview.get("revision") or unknown, current=current_version or unknown)))
        if self.version_mismatch:
            warning = QLabel(tr("译文包与当前游戏版本不同，只能填补匹配的空白条目，不能更新已有译文。"))
            warning.setWordWrap(True)
            layout.addWidget(warning)
        layout.addWidget(QLabel(tr("补空 {fill} · 可更新 {update} · 冲突 {conflict} · 锁定 {locked}",
                                  fill=preview['fill_count'], update=preview['update_count'],
                                  conflict=preview['conflict_count'], locked=preview['locked_count'])))
        layout.addWidget(QLabel(tr("冲突和锁定条目不会更改。")))
        table = QTableWidget(0, 5, self)
        table.setHorizontalHeaderLabels([tr("类型"), tr("原文"), tr("原译文"), tr("新译文"), tr("来源")])
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        for entry in sorted(preview['examples'], key=lambda item: 0 if item.get('kind') == 'update' else 1):
            row = table.rowCount()
            table.insertRow(row)
            kind = {'fill': tr('补空'), 'update': tr('可更新'), 'conflict': tr('冲突'), 'locked': tr('锁定')}.get(entry['kind'], entry['kind'])
            values = (kind, entry.get('source', ''), entry.get('old', ''), entry.get('new', ''),
                      tr('与旧版译文相同（无导入记录）') if entry.get('inferred') else '')
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value or ''))
                cell.setToolTip(str(value or ''))
                table.setItem(row, column, cell)
        table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(table)
        buttons = QDialogButtonBox(self)
        cancel = buttons.addButton(tr('取消'), QDialogButtonBox.ButtonRole.RejectRole)
        fill = buttons.addButton(tr('仅填空'), QDialogButtonBox.ButtonRole.AcceptRole)
        update = buttons.addButton(tr('确认更新并填空'), QDialogButtonBox.ButtonRole.ActionRole)
        cancel.clicked.connect(self.reject)
        fill.clicked.connect(self.accept)
        update.clicked.connect(self._accept_update)
        fill.setDefault(True)
        update.setEnabled(preview['update_count'] > 0 and not self.version_mismatch)
        layout.addWidget(buttons)

    def _accept_update(self):
        if self.version_mismatch:
            return
        self.update_existing = True
        self.accept()


class EntryEditor(QDialog):
    def __init__(self, parent: QWidget, entry: dict):
        super().__init__(parent)
        self.setWindowTitle(tr("编辑译文"))
        self.resize(670, 460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(8)
        source = QPlainTextEdit(str(entry.get("source", "")))
        source.setReadOnly(True)
        source.setAccessibleName(tr("原文"))
        layout.addWidget(label(tr("原文"), "CardTitle"))
        layout.addWidget(source, 1)
        context = entry.get("context")
        if isinstance(context, (list, dict)):
            context = json.dumps(context, ensure_ascii=False)
        key = str(entry.get("key") or entry.get("id", ""))
        if context:
            key += f"  ·  {context}"
        layout.addWidget(label(key[:260], "Body", wrap=True))
        placeholders = entry.get("placeholders")
        if placeholders:
            placeholder_text = "，".join(map(str, placeholders)) if isinstance(placeholders, (list, tuple)) else str(placeholders)
            layout.addWidget(label(tr("请保留占位符 {markers}", markers=placeholder_text), "Body", wrap=True))
        self.translation = QPlainTextEdit(str(entry.get("translation") or ""))
        self.translation.setAccessibleName(tr("译文"))
        layout.addWidget(label(tr("译文"), "CardTitle"))
        layout.addWidget(self.translation, 1)
        self.locked = QCheckBox(tr("锁定这条译文，自动翻译时跳过"))
        self.locked.setChecked(bool(entry.get("locked")))
        layout.addWidget(with_help(self.locked, "锁定这条译文，自动翻译时跳过"), alignment=Qt.AlignmentFlag.AlignLeft)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(tr("保存"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("取消"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.translation.setFocus()


class ReviewTable(QAbstractTableModel):
    COLUMNS = (("状态", "stale"), ("原文", "source"), ("当前译文", "translation"),
               ("建议译文", "proposed"), ("建议理由", "reason"))

    def __init__(self, suggestions: list[dict], parent: QWidget):
        super().__init__(parent)
        self.suggestions = suggestions

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.suggestions)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return tr(self.COLUMNS[section][0])
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return None
        suggestion = self.suggestions[index.row()]
        key = self.COLUMNS[index.column()][1]
        if key == "stale":
            text = tr("已失效" if suggestion.get("stale") else "待确认")
        else:
            text = str(suggestion.get(key) or "")
        return tooltip_html(text) if role == Qt.ItemDataRole.ToolTipRole else text


class RunLogDialog(QDialog):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setWindowTitle(tr("运行日志"))
        self.resize(760, 480)
        layout = QVBoxLayout(self)
        layout.addWidget(label(tr("运行日志"), "CardTitle"))
        layout.addWidget(label(tr("仅显示程序记录的安全诊断信息。"), "Body", wrap=True))
        self.content = QPlainTextEdit()
        self.content.setReadOnly(True)
        self.content.setAccessibleName(tr("运行日志"))
        layout.addWidget(self.content)
        self.status = label("", "Body", wrap=True)
        layout.addWidget(self.status)
        self.copy_button = button(tr("复制日志"), self.copy_log)
        layout.addLayout(row(button(tr("刷新"), self.reload), button(tr("打开日志目录"), self.open_folder), self.copy_button, 1, button(tr("关闭"), self.accept)))
        self.reload()

    def reload(self) -> None:
        try:
            import run_log
            import run_log_format
            raw = run_log.recent()
            text = run_log_format.format_recent(raw, getattr(self.parent(), 'ui_language', 'zh-CN')) if isinstance(raw, str) else ''
        except Exception:
            text = ''
        self.content.setPlainText(text)
        self.status.setText(tr("暂无可用日志。" if not text else "显示最近的运行日志。"))
        self.copy_button.setEnabled(bool(text))

    def copy_log(self) -> None:
        text = self.content.toPlainText()
        if text:
            QApplication.clipboard().setText(text)
            self.status.setText(tr("日志已复制。"))

    def open_folder(self) -> None:
        try:
            import run_log
            path = run_log.directory()
            if not path.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                raise OSError
        except Exception:
            self.status.setText(tr("日志目录尚不可用。"))


class ReviewSuggestions(QDialog):
    def __init__(self, parent: QWidget, suggestions: list[dict]):
        super().__init__(parent)
        self.setWindowTitle(tr("复核建议"))
        available = self.screen().availableGeometry()
        self.resize(min(1020, available.width() - 40), min(720, available.height() - 52))
        self.suggestions = suggestions
        self.applicable = [item for item in suggestions if not item.get("stale")]
        self.action = ""
        self.ids = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(8)
        layout.addWidget(label(tr("复核建议"), "CardTitle"))
        caption = tr("共 {count:,} 条建议 · {stale:,} 条已失效", count=len(suggestions), stale=len(suggestions) - len(self.applicable))
        layout.addWidget(label(caption, "Body"))
        layout.addWidget(label(tr("检查建议理由后再应用。已失效的建议可以忽略。"), "Body", wrap=True))
        self.table = QTableView()
        self.model = ReviewTable(suggestions, self.table)
        self.table.setModel(self.model)
        self.table.setAccessibleName(tr("复核建议"))
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setWordWrap(False)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table, 2)
        self.request_detail = label("", "Body", wrap=True)
        layout.addWidget(self.request_detail)

        self.details = {}
        for columns in (ReviewTable.COLUMNS[1:3], ReviewTable.COLUMNS[3:5]):
            pair = QHBoxLayout()
            for title, key in columns:
                field = QPlainTextEdit()
                field.setReadOnly(True)
                field.setMaximumHeight(95)
                field.setAccessibleName(tr(title))
                field_layout = QVBoxLayout()
                field_layout.setSpacing(4)
                field_layout.addWidget(label(tr(title)))
                field_layout.addWidget(field)
                pair.addLayout(field_layout, 1)
                self.details[key] = field
            layout.addLayout(pair, 1)

        self.dismiss = button(tr("忽略选中建议"), lambda: self.choose("dismiss", self.selected()))
        self.select_group = button(tr("选中本组"), self.select_current_group)
        self.apply_selected = button(tr("应用选中建议"), lambda: self.choose("apply", self.selected()), primary=True)
        self.apply_all = button(tr("应用全部可用建议"), lambda: self.choose("apply", self.applicable))
        close = button(tr("关闭"), self.reject)
        layout.addLayout(row(with_help(self.select_group, "选中本组"), self.dismiss, 1, self.apply_selected,
                             with_help(self.apply_all, "应用全部可用建议"), close))
        self.apply_all.setEnabled(bool(self.applicable))
        self.table.selectionModel().selectionChanged.connect(self.refresh_controls)
        self.table.selectionModel().currentRowChanged.connect(self.refresh_controls)
        if suggestions:
            self.table.selectRow(0)
            self.table.setFocus()
        self.refresh_controls()

    def selected(self) -> list[dict]:
        return [self.suggestions[index.row()] for index in self.table.selectionModel().selectedRows()]

    def refresh_controls(self) -> None:
        selected = self.selected()
        current = self.table.currentIndex()
        detail = self.suggestions[current.row()] if current.isValid() else {}
        for key, field in self.details.items():
            field.setPlainText(str(detail.get(key) or ""))
        parts = []
        if detail.get("group") is not None:
            parts.append(tr("第 {number} 组", number=detail["group"]))
        if detail.get("context_count") is not None:
            parts.append(tr("请求包含 {count:,} 条补充上下文", count=detail["context_count"]))
        self.request_detail.setText("  ·  ".join(parts))
        self.request_detail.setVisible(bool(parts))
        self.select_group.setEnabled(detail.get("group") is not None)
        self.dismiss.setEnabled(bool(selected))
        self.apply_selected.setEnabled(bool(selected) and all(not item.get("stale") for item in selected))

    def select_current_group(self) -> None:
        current = self.table.currentIndex()
        if not current.isValid():
            return
        group = self.suggestions[current.row()].get("group")
        if group is None:
            return
        selection = self.table.selectionModel()
        selection.clearSelection()
        for index, suggestion in enumerate(self.suggestions):
            if suggestion.get("group") == group:
                selection.select(self.model.index(index, 0), QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)

    def choose(self, action: str, suggestions: list[dict]) -> None:
        if not suggestions:
            return
        if action == "apply":
            title = tr("应用复核建议")
            message = tr("将用 {count:,} 条建议替换当前译文。应用后可在译文库中编辑。", count=len(suggestions))
            verb = tr("应用建议")
        else:
            title = tr("忽略复核建议")
            message = tr("从建议列表移除 {count:,} 条建议？当前译文会保留。", count=len(suggestions))
            verb = tr("忽略建议")
        if confirm(self, title, message, verb):
            self.action = action
            self.ids = [item["id"] for item in suggestions]
            self.accept()


class ServiceFields(QWidget):
    edited = Signal()

    def __init__(self, parent: QWidget, *, secondary: bool = False):
        super().__init__(parent)
        self.owner = parent
        self.form = form()
        self.setLayout(self.form)
        self.provider = QComboBox()
        self.providers = engine.LLM_PROVIDERS if secondary else engine.PROVIDERS
        for name in self.providers:
            self.provider.addItem(tr("使用 ChatGPT 订阅") if name == SUBSCRIPTION else name, name)
        self._active_provider = self.provider.currentData()
        self._provider_options = {}
        self._loading = False
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText(tr("粘贴服务提供的密钥"))
        self.show_key = button(tr("显示"), self.toggle_key)
        self.show_key.setAccessibleName(tr("显示或隐藏 API 密钥"))
        self.remember = QCheckBox(tr("在这台 Windows 电脑上记住密钥"))
        self.region = QLineEdit()
        self.region.setPlaceholderText(tr("例如 eastasia"))
        self.base_url = QLineEdit()
        self.base_url.setPlaceholderText("https://…/v1")
        self.model = QLineEdit()
        self.model.setPlaceholderText(tr("键入模型名，或从列表选择"))
        self.models = button(tr("获取模型"), lambda: self.owner.check_service(self, models=True))
        self.test = button(tr("测试连接"), lambda: self.owner.check_service(self, models=False))
        self.llm_params = {}
        self.llm_extra = {}
        self._unreadable_key = None
        self.subscription_state = "signed_out"
        self.parameters = button(tr("模型参数…"), self.edit_parameters)
        form_row(self.form, "服务", self.provider)
        self.key_row = QWidget()
        keys = row(self.key, self.show_key)
        keys.setContentsMargins(0, 0, 0, 0)
        self.key_row.setLayout(keys)
        form_row(self.form, "API 密钥", self.key_row, self.key)
        self.remember_row = QWidget()
        remember_layout = row(with_help(self.remember, "在这台 Windows 电脑上记住密钥"), 1)
        remember_layout.setContentsMargins(0, 0, 0, 0)
        self.remember_row.setLayout(remember_layout)
        self.form.addRow("", self.remember_row)
        self.credential_status = label("", "CredentialStatus", wrap=True)
        self.form.addRow("", self.credential_status)
        form_row(self.form, "Azure 区域", self.region)
        form_row(self.form, "服务地址", self.base_url)
        self.subscription_row = QWidget()
        subscription = QVBoxLayout(self.subscription_row)
        subscription.setContentsMargins(0, 0, 0, 0)
        subscription.setSpacing(6)
        self.account_picker = QComboBox()
        self.account_picker.setAccessibleName(tr("选择已保存的 ChatGPT 账户"))
        self.account_picker.activated.connect(lambda: self.owner.select_subscription_account(self, self.account_picker.currentData()))
        self.account_status = label(tr("未登录"), "Body", wrap=True)
        self.sign_in = button(tr("使用 ChatGPT 继续"), lambda: self.owner.start_subscription_sign_in(self), primary=True)
        self.sign_out = button(tr("退出 ChatGPT 登录"), lambda: self.owner.start_subscription_sign_out(self))
        self.add_account = button(tr("添加 ChatGPT 账户"), lambda: self.owner.start_subscription_sign_in(self, new_account=True))
        self.manage_usage = button(tr("管理用量"), self.owner.open_chatgpt_usage)
        subscription.addWidget(self.account_status)
        subscription.addWidget(self.account_picker)
        subscription.addLayout(row(self.sign_in, self.sign_out, 1))
        subscription.addLayout(row(self.add_account, self.manage_usage, 1))
        form_row(self.form, "ChatGPT 账户", self.subscription_row, self.account_picker)
        self.model_row = QWidget()
        controls = row(self.model, with_help(self.models, "获取模型"), with_help(self.parameters, "模型参数…"))
        controls.setContentsMargins(0, 0, 0, 0)
        self.model_row.setLayout(controls)
        form_row(self.form, "模型", self.model_row, self.model)
        self.form.addRow("", row(with_help(self.test, "测试连接"), 1))
        self.provider.currentIndexChanged.connect(self.provider_changed)
        for field in (self.key, self.model, self.region, self.base_url):
            field.textChanged.connect(self.field_edited)
        self.remember.toggled.connect(self.field_edited)
        self.refresh()

    def provider_changed(self) -> None:
        previous = self.draft_options()
        previous_provider = previous.pop("provider")
        if previous != SERVICE_OPTIONS:
            self._provider_options[previous_provider] = previous
        self._active_provider = self.provider.currentData()
        self.display_options(self._provider_options.pop(self._active_provider, SERVICE_OPTIONS))
        self.refresh()
        self.edited.emit()

    def field_edited(self) -> None:
        if not self._loading:
            self.refresh_credential_status()
            self.edited.emit()

    @property
    def key_decrypt_failed(self) -> bool:
        return self._unreadable_key is not None and self.remember.isChecked() and not self.key.text().strip()

    def refresh_credential_status(self) -> None:
        warning = messages.localize("Windows 无法处理已保存的凭证。请重新输入。", self.owner.ui_language)
        self.credential_status.setText(warning if self.key_decrypt_failed else "")
        self.form.setRowVisible(self.credential_status, self.key_decrypt_failed)

    def toggle_key(self) -> None:
        show = self.key.echoMode() == QLineEdit.EchoMode.Password
        self.key.setEchoMode(QLineEdit.EchoMode.Normal if show else QLineEdit.EchoMode.Password)
        self.show_key.setText(tr("隐藏") if show else tr("显示"))

    def refresh(self) -> None:
        provider = self.provider.currentData()
        llm = provider in engine.LLM_PROVIDERS
        subscription = provider == SUBSCRIPTION
        self.form.setRowVisible(self.key_row, not subscription)
        self.form.setRowVisible(self.remember_row, not subscription)
        self.form.setRowVisible(self.region, provider == "Microsoft")
        self.form.setRowVisible(self.base_url, provider in ("Ollama", "Custom"))
        self.form.setRowVisible(self.subscription_row, subscription)
        self.form.setRowVisible(self.model_row, llm)
        self.model.setReadOnly(subscription)
        self.model.setPlaceholderText(tr("请获取模型并选择一个可用模型。") if subscription else tr("键入模型名，或从列表选择"))
        self.key.setPlaceholderText(tr("可留空") if provider in ("Ollama", "Custom") else tr("粘贴服务提供的密钥"))
        self.base_url.setPlaceholderText(tr("默认 http://127.0.0.1:11434/v1") if provider == "Ollama" else tr("例如 https://…/v1"))
        self.refresh_credential_status()
        if subscription:
            self.refresh_subscription()
        else:
            self.subscription_state = "signed_out"
            for control in (self.models, self.parameters, self.test):
                control.setEnabled(True)

    def refresh_subscription(self) -> None:
        if self.provider.currentData() != SUBSCRIPTION:
            return
        config = self.values()
        try:
            accounts = engine.subscription_accounts(config)
        except engine.TranslationError as error:
            accounts = []
            problem = messages.localize(str(error), self.owner.ui_language)
        else:
            problem = ""
        active = next((account for account in accounts if account.get("active")), {})
        self.subscription_client_id = active.get("client_id", "")
        self.subscription_state = active.get("state", "signed_out")
        connected = self.subscription_state == "connected"
        status_keys = {
            "connected": "正在使用 ChatGPT 方案",
            "needs_consent": "等待授权翻译访问",
            "expired": "登录已过期，请重新登录。",
            "signed_out": "未登录",
        }
        status = problem or tr(status_keys.get(self.subscription_state, "未登录"))
        if active.get("name") and self.subscription_state != "signed_out":
            status = f"{active['name']}  ·  {status}"
        self.account_status.setText(status)
        self.account_picker.clear()
        for account in accounts:
            name = account.get("name") or tr("ChatGPT 账户")
            if sum(item.get("name") == account.get("name") for item in accounts) > 1:
                name = f"{name} · {account['client_id'][-8:]}"
            self.account_picker.addItem(name, account["client_id"])
        set_combo(self.account_picker, active.get("client_id", ""))
        self.account_picker.setVisible(len(accounts) > 1)
        self.sign_in.setVisible(not connected)
        self.sign_out.setVisible(self.subscription_state in ("connected", "needs_consent", "expired"))
        self.add_account.setVisible(bool(accounts))
        self.manage_usage.setVisible(connected)
        for control in (self.models, self.parameters, self.test):
            control.setEnabled(connected)

    def load(self, values: dict) -> None:
        normalized = normalize_service_slot(values, self.providers)
        self._provider_options = normalized.pop("provider_options")
        self._active_provider = normalized.pop("provider")
        blocked = self.provider.blockSignals(True)
        set_combo(self.provider, self._active_provider)
        self.provider.blockSignals(blocked)
        self.display_options(normalized)
        self.refresh()

    def display_options(self, options: dict) -> None:
        self._loading = True
        self._unreadable_key = deepcopy(options.get("protected_key"))
        self.key.setText(options["api_key"])
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.show_key.setText(tr("显示"))
        self.remember.setChecked(options["remember"])
        self.region.setText(options["region"])
        self.base_url.setText(options["base_url"])
        self.model.setText(options["model"])
        self.llm_params = deepcopy(options["llm_params"])
        self.llm_extra = deepcopy(options["llm_extra"])
        self._loading = False

    def values(self) -> dict:
        provider = self._active_provider
        values = {
            "provider": provider, "api_key": self.key.text().strip(),
            "remember": self.remember.isChecked(), "region": self.region.text().strip(),
            "base_url": self.base_url.text().strip(), "model": self.model.text().strip(),
            "llm_params": dict(self.llm_params), "llm_extra": dict(self.llm_extra),
        }
        if provider == SUBSCRIPTION:
            values.update(api_key="", remember=False, region="", base_url="", llm_extra={},
                          llm_params={key: self.llm_params[key] for key in ("reasoning_effort", "thinking") if key in self.llm_params})
        return values

    def draft_options(self) -> dict:
        values = self.values()
        if self._unreadable_key is not None:
            values.update(key_decrypt_failed=True, protected_key=deepcopy(self._unreadable_key))
        return values

    def profile_values(self) -> dict:
        return {**self.draft_options(), "provider_options": deepcopy(self._provider_options)}

    def mark_saved(self, values: dict) -> None:
        self._unreadable_key = deepcopy(values.get("protected_key"))
        self._provider_options = deepcopy(values["provider_options"])
        self.refresh_credential_status()

    def edit_parameters(self) -> None:
        dialog = ModelParameters(self, self.provider.currentData(), self.model.text(),
                                 self.llm_params, self.llm_extra)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.llm_params, self.llm_extra = dialog.values
            self.edited.emit()


class ModelParameters(QDialog):
    def __init__(self, parent, provider, model, params, extra):
        super().__init__(parent)
        self.provider, self.model = provider, model
        self.setWindowTitle(tr("模型调用参数"))
        self.setMinimumWidth(470)
        layout = QVBoxLayout(self)
        subscription = provider == SUBSCRIPTION
        intro = "ChatGPT 订阅仅显示支持的思考设置。留空使用服务默认值。" if subscription else "留空或选择「服务默认」会使用服务默认设置。支持的参数因模型而异。"
        layout.addWidget(label(tr(intro), "Body", wrap=True))
        fields = form()
        layout.addLayout(fields)
        self.numeric = {}
        self.option_fields = {}
        if not subscription:
            for name, title, hint in (("temperature", "温度", "0–2"), ("top_p", "Top P", "0–1"),
                                      ("max_output_tokens", "最大输出 Token 数", "如 4096")):
                value = QLineEdit(str(params.get(name, "")))
                value.setPlaceholderText(tr(hint))
                self.numeric[name] = value
                form_row(fields, title, value)
            self.thinking = self.choices(params, "thinking", (("开启", "on"), ("禁用", "off")))
            self.option_fields["thinking"] = self.thinking
            form_row(fields, "思考开关", self.thinking)

        levels = (
            ("不启用", "none"), ("最低", "minimal"), ("低", "low"), ("中", "medium"),
            ("高", "high"), ("很高", "xhigh"), ("最高", "max"),
        )
        self.effort = self.choices(params, "reasoning_effort", levels[:-1] if subscription else levels)
        self.option_fields["reasoning_effort"] = self.effort
        form_row(fields, "思考深度", self.effort)
        if provider == "Custom":
            self.reasoning_format = self.choices(params, "reasoning_format", (
                ("Qwen4 模板", "qwen4"),
            ), default=("通用兼容格式", "standard"))
            self.option_fields["reasoning_format"] = self.reasoning_format
            form_row(fields, "思考参数格式", self.reasoning_format)
            layout.addWidget(label(tr("支持 Qwen4 模板参数的接口可选 Qwen4 模板。思考深度可使用不启用、低、高和很高。"), "Body", wrap=True))

        self.extra = None
        if not subscription:
            self.extra = QPlainTextEdit(json.dumps(extra, ensure_ascii=False, indent=2) if extra else "")
            self.extra.setPlaceholderText('{"seed": 42}')
            self.extra.setFixedHeight(105)
            form_row(fields, "额外请求参数（JSON）", self.extra)
            layout.addWidget(label(tr("JSON 可添加服务专用字段。同名参数以 JSON 中的值为准。"), "Body", wrap=True))
        self.error = label("", "Body", wrap=True)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("确定"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("取消"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def choices(params, key, choices, *, default=("服务默认", "")):
        combo = QComboBox()
        for title, value in (default, *choices):
            combo.addItem(tr(title), value)
        set_combo(combo, params.get(key, default[1]))
        return combo

    def accept(self) -> None:
        params = {key: control.currentData() for key, control in self.option_fields.items() if control.currentData() not in ("", "standard")}
        try:
            for key, field in self.numeric.items():
                value = field.text().strip()
                if value:
                    params[key] = int(value) if key == "max_output_tokens" else float(value.replace(",", "."))
        except ValueError:
            self.error.setText(tr("温度和 Top P 需为数字，最大输出 Token 数需为整数。"))
            return
        try:
            extra = engine.parse_request_fields(self.extra.toPlainText()) if self.extra is not None else {}
            engine.model_request_options(self.provider, self.model, {"llm_params": params, "llm_extra": extra})
        except engine.TranslationError as error:
            self.error.setText(messages.localize(str(error), self.parent().owner.ui_language))
            return
        self.values = params, extra
        super().accept()


class Window(QMainWindow):
    def __init__(self, *, auto_start: bool = True):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME}  ·  v{APP_VERSION}")
        self.setMinimumSize(790, 510)
        available = self.screen().availableGeometry()
        self.resize(min(1160, available.width() - 24), min(810, available.height() - 44))
        loaded_settings = backend.load_settings()
        import prompt_profiles
        self.settings = prompt_profiles.migrate(loaded_settings if isinstance(loaded_settings, dict) else {})
        self.ui_language = "en" if self.settings.get("ui_language") == "en" else "zh-CN"
        set_language(QApplication.instance(), self.ui_language)
        loaded_profiles = self.settings.get("profiles")
        if not isinstance(loaded_profiles, dict) or not loaded_profiles:
            loaded_profiles = {"默认": {}}
        self.profiles = {name: model_profile(profile) for name, profile in loaded_profiles.items()}
        self.prompt_profiles = deepcopy(self.settings["prompt_profiles"])
        self._saved_prompt_profiles = deepcopy(self.prompt_profiles)
        self.prompt_profile_name = self.settings["active_prompt_profile"]
        self._saved_prompt_profile_name = self.prompt_profile_name
        self._loading_prompt_profile = False
        self._saved_profiles = deepcopy(self.profiles)
        self._loading_profile = False
        active_profile = self.settings.get("active_profile")
        self.profile_name = active_profile if isinstance(active_profile, str) and active_profile in self.profiles else next(iter(self.profiles))
        self.project = None
        self.project_folder = ""
        self.project_target = ""
        self._worker: Job | None = None
        self._job_name = ""
        self._on_success: Callable | None = None
        self._close_after_job = False
        self._confirming_close = False
        self._deferred_job_result: Callable | None = None
        self._visible_entries = None
        self._save_error = ""
        self._progress_state = ("等待扫描游戏。", False, {})
        self._eta_counts = (0, 0)
        self._eta_started = 0.0
        self._eta_timer = QTimer(self)
        self._eta_timer.setInterval(1000)
        self._eta_timer.timeout.connect(self.refresh_eta)
        self._recommend_review = False
        self._runtime_rows = []
        self._database_error = ""
        self._runtime_near_limit = False
        self._runtime_collect = bool(self.settings.get("collect_runtime", False))
        self._subscription_wait = None
        self.initialize_interface()
        if auto_start:
            QTimer.singleShot(0, self.startup)

    def initialize_interface(self) -> None:
        central = QWidget()
        central.setObjectName("Content")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.stack = QStackedWidget()
        root.addWidget(self.navigation())
        root.addWidget(self.stack, 1)
        self.build_workspace()
        self.build_memory()
        self.build_settings()
        self.build_runtime()
        self.set_profile_items()
        self.load_profile()
        self.set_prompt_profile_items()
        self.load_prompt_profile()
        self.set_target(str(self.settings.get("target") or "zh-CN"))
        self.folder.setText(str(self.settings.get("game_folder") or ""))
        self.refresh_runtime_save_status()
        self.refresh()

    def change_language(self, code: str) -> None:
        if code == self.ui_language or self._worker is not None:
            return
        self._runtime_collect = self.runtime_collect.isChecked()
        page = self.stack.currentIndex()
        search, state = self.search.text(), self.filter.currentData()
        selected_ids = {entry["id"] for entry in self.selected_memory_entries()}
        runtime_search, runtime_filter = self.runtime_search.text(), self.runtime_filter.currentData()
        runtime_selected_ids = {entry.get("id") for entry in self.selected_runtime()}
        runtime_rows = list(self._runtime_rows)
        folder, target = self.game_folder(), self.target_tag() or self.target.currentText()
        progress = self._progress_state
        bar = self.progress_bar.maximum(), self.progress_bar.value()
        self.profiles[self.profile_name] = self.draft_profile()
        self.prompt_profiles[self.prompt_profile_name] = self.draft_prompt_profile()
        self.ui_language = code
        try:
            backend.save_ui_language(code)
        except (OSError, ValueError, sqlite3.Error):
            pass
        else:
            self.settings["ui_language"] = code
        set_language(QApplication.instance(), code)
        old = self.takeCentralWidget()
        self._visible_entries = None
        self.initialize_interface()
        self.folder.setText(folder)
        self.set_target(target)
        self.search.setText(search)
        set_combo(self.filter, state)
        self._runtime_rows = runtime_rows if self.project_matches() else []
        blocked = self.runtime_search.blockSignals(True)
        self.runtime_search.setText(runtime_search)
        self.runtime_search.blockSignals(blocked)
        blocked = self.runtime_filter.blockSignals(True)
        set_combo(self.runtime_filter, runtime_filter)
        self.runtime_filter.blockSignals(blocked)
        self.render_runtime()
        if runtime_selected_ids:
            runtime_selection = self.runtime_table.selectionModel()
            for row_index in range(self.runtime_table.rowCount()):
                item = self.runtime_table.item(row_index, 0)
                if item is not None and item.data(Qt.ItemDataRole.UserRole).get("id") in runtime_selected_ids:
                    index = self.runtime_table.model().index(row_index, 0)
                    runtime_selection.select(index, QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
        self.progress_bar.setRange(0, bar[0])
        self.progress_bar.setValue(bar[1])
        self.change_page(page)
        if selected_ids:
            selection_model = self.memory_table.selectionModel()
            for index, entry in enumerate(self.memory_model.entries):
                if entry["id"] in selected_ids:
                    selection = self.memory_filter.mapFromSource(self.memory_model.index(index, 0))
                    if selection.isValid():
                        selection_model.select(selection, QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
        self.show_progress(progress[0], backend_text=progress[1], **progress[2])
        old.deleteLater()
        active = self.language_buttons[0 if code == "zh-CN" else 1]
        active.setFocus()

    def navigation(self) -> QWidget:
        nav = QWidget()
        nav.setObjectName("Navigation")
        nav.setFixedWidth(200)
        layout = QVBoxLayout(nav)
        layout.setContentsMargins(17, 24, 17, 19)
        layout.setSpacing(9)
        mark = label(tr("译"), "BrandMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(44, 44)
        layout.addWidget(mark, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addSpacing(6)
        layout.addWidget(label(tr("庭审翻译台"), "BrandTitle"))
        layout.addWidget(label("Attorney Adventure", "BrandDetail"))
        layout.addSpacing(22)
        self.nav_buttons = []
        for index, title in enumerate((tr("翻译工作台"), tr("译文库"), tr("服务与设置"), tr("漏译收集"))):
            action = lambda checked=False, page=index: self.change_page(page)
            item = button(title, action)
            item.setCheckable(True)
            item.setAutoExclusive(True)
            item.setProperty("nav", True)
            item.setShortcut(QKeySequence(f"Ctrl+{index + 1}"))
            item.setToolTip(f"{title} (Ctrl+{index + 1})")
            self.nav_buttons.append(item)
            layout.addWidget(item)
        self.nav_buttons[0].setChecked(True)
        layout.addStretch(1)
        self.nav_status = label(tr("等待扫描游戏"), "NavigationHint", wrap=True)
        layout.addWidget(self.nav_status)
        layout.addSpacing(4)
        self.language_buttons = []
        languages = QButtonGroup(nav)
        for code, abbreviation, name in (("zh-CN", "简中", "简体中文"), ("en", "EN", "English")):
            control = button(abbreviation, lambda checked=False, locale=code: self.change_language(locale))
            control.setProperty("language", True)
            control.setCheckable(True)
            languages.addButton(control)
            control.setChecked(self.ui_language == code)
            control.setIcon(flag_icon(code == "zh-CN"))
            control.setIconSize(QSize(19, 13))
            control.setToolTip(name)
            control.setAccessibleName(name)
            self.language_buttons.append(control)
        layout.addLayout(row(*self.language_buttons, 1))
        return nav

    def change_page(self, index: int) -> None:
        self.nav_buttons[index].setChecked(True)
        self.stack.setCurrentIndex(index)
        self.refresh()

    def page(self, title: str, detail: str) -> QVBoxLayout:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget()
        page.setObjectName("Page")
        area.setWidget(page)
        self.stack.addWidget(area)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 19, 24, 20)
        layout.setSpacing(12)
        heading = QVBoxLayout()
        heading.setSpacing(4)
        heading.addWidget(label(title, "PageTitle"))
        heading.addWidget(label(detail, "Body", wrap=True))
        layout.addLayout(heading)
        return layout

    def build_workspace(self) -> None:
        page = self.page(tr("翻译工作台"), tr("扫描游戏、处理对白与界面文本，再安装或导出翻译补丁。"))
        game, layout = card(tr("游戏与语言"))
        inputs = form()
        self.folder = QLineEdit()
        self.folder.setPlaceholderText(tr("选择 Steam 中的游戏安装文件夹"))
        self.folder.textChanged.connect(self.selection_changed)
        self.folder.returnPressed.connect(self.scan)
        self.browse_button = button(tr("浏览…"), self.browse)
        self.detect_button = button(tr("自动查找"), self.detect)
        form_row(inputs, "游戏目录", row(self.folder, self.browse_button, with_help(self.detect_button, "自动查找")), self.folder)
        self.target = QComboBox()
        self.target.setEditable(True)
        self.target.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.target.setMinimumWidth(176)
        for name, tag in LANGUAGES:
            self.target.addItem(f"{tr(name)} · {tag}", tag)
        self.target.currentTextChanged.connect(self.selection_changed)
        self.target.setToolTip(tr("选择常用语言，或输入自定义 BCP 47 语言代码，例如 zh-HK。"))
        self.scan_button = button(tr("扫描游戏"), self.scan)
        form_row(inputs, "译入语言", row(self.target, self.scan_button, 1), self.target)
        layout.addLayout(inputs)
        metrics = QHBoxLayout()
        metrics.setSpacing(9)
        self.version = self.add_metric(metrics, tr("游戏版本"))
        self.source_count = self.add_metric(metrics, tr("文本条目"))
        self.translated_count = self.add_metric(metrics, tr("已有译文"))
        layout.addLayout(metrics)
        page.addWidget(game)

        translation, layout = card(tr("自动翻译"))
        self.profile_hint = label("", "Body", wrap=True)
        self.go_settings = button(tr("服务设置"), lambda: self.change_page(2))
        title = layout.takeAt(0).widget()
        self.run_log_button = button(tr("运行日志…"), self.show_run_log)
        layout.addLayout(row(title, 1, with_help(self.run_log_button, "运行日志…"), self.go_settings))
        layout.addWidget(self.profile_hint)
        self.usage_display = QWidget()
        usage_layout = row(label(tr("正在使用 ChatGPT 方案"), "Body"), button(tr("管理用量"), self.open_chatgpt_usage), 1)
        usage_layout.setContentsMargins(0, 0, 0, 0)
        self.usage_display.setLayout(usage_layout)
        layout.addWidget(self.usage_display)
        self.estimate = label("", "Body", wrap=True)
        layout.addWidget(self.estimate)
        self.runtime_summary = label("", "Body", wrap=True)
        layout.addWidget(self.runtime_summary)
        self.translation_status = QVBoxLayout()
        layout.addLayout(self.translation_status)
        self.progress_panel = QWidget()
        progress = QVBoxLayout(self.progress_panel)
        progress.setContentsMargins(0, 0, 0, 0)
        self.translation_status.addWidget(self.progress_panel)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setAccessibleName(tr("翻译进度"))
        self.progress_message = label(tr("等待扫描游戏。"), "Body", wrap=True)
        self.progress_message.setMinimumHeight(24)
        self.progress_message.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.eta_label = label("", "Body")
        self.eta_label.setAccessibleName(tr("预计剩余时间"))
        self.eta_display = with_help(self.eta_label, "预计剩余时间")
        self.eta_display.hide()
        progress.addWidget(self.progress_bar)
        progress.addLayout(row(self.progress_message, self.eta_display))
        self.batch_button = button(tr("查收 Batch 翻译"), self.check_batch)
        self.batch_forget_button = button(tr("忘记本地任务…"), self.forget_batch)
        self.batch_controls = QWidget()
        actions = row(with_help(self.batch_button, "Batch 异步调用"), self.batch_forget_button, 1)
        actions.setContentsMargins(0, 0, 0, 0)
        self.batch_controls.setLayout(actions)
        self.batch_controls.hide()
        progress.addWidget(self.batch_controls)
        self.translate_button = button(tr("开始翻译"), self.translate, primary=True)
        self.retranslate_all_button = button(tr("重译全部未锁定条目…"), self.retranslate_all)
        self.resume_button = button(tr("继续上次翻译"), self.resume_translation)
        self.cancel_button = button(tr("暂停翻译"), self.cancel_translation)
        self.resume_control = with_help(self.resume_button, "继续上次翻译")
        layout.addLayout(row(with_help(self.translate_button, "开始翻译"), self.resume_control, self.cancel_button,
                             1, with_help(self.retranslate_all_button, "重译全部未锁定条目…")))
        page.addWidget(translation)

        review, layout = card(tr("译文复核"))
        self.review_summary = label("", "Body", wrap=True)
        layout.addWidget(self.review_summary)
        self.review_status = QVBoxLayout()
        layout.addLayout(self.review_status)
        self.review_button = button(tr("开始复核"), self.review, primary=True)
        self.review_cancel_button = button(tr("暂停复核"), self.cancel_translation)
        self.review_suggestions_button = button(tr("查看复核建议…"), self.show_review_suggestions)
        layout.addLayout(row(with_help(self.review_button, "开始复核"), self.review_cancel_button,
                             with_help(self.review_suggestions_button, "查看复核建议…"), 1))
        self.review_hint = label(tr("机器翻译初稿已保存。可切换到语言模型，复核术语、人物称谓和线索的一致性。"), "Body", wrap=True)
        self.review_hint.hide()
        layout.addWidget(self.review_hint)
        page.addWidget(review)

        patch, layout = card(tr("游戏补丁"), tr("安装前退出游戏。原版备份保存在游戏文件旁；请保留旧版备份。"))
        self.patch_status = label(tr("等待扫描"), "Status")
        self.build_button = button(tr("导出 app.asar…"), self.build_patch)
        self.install_button = button(tr("安装到游戏…"), self.install)
        self.restore_button = button(tr("恢复原版…"), self.restore)
        layout.addLayout(row(self.patch_status, 1))
        layout.addLayout(row(with_help(self.build_button, "导出 app.asar…"), with_help(self.install_button, "安装到游戏…"),
                             with_help(self.restore_button, "恢复原版…"), 1))
        page.addWidget(patch)
        page.addStretch(1)

    def add_metric(self, layout: QHBoxLayout, caption: str) -> QLabel:
        frame = QFrame()
        frame.setObjectName("Metric")
        panel = QVBoxLayout(frame)
        panel.setContentsMargins(12, 6, 12, 7)
        panel.setSpacing(2)
        panel.addWidget(label(caption, "Body"))
        value = label("—", "MetricValue")
        value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        panel.addWidget(value)
        layout.addWidget(frame, 1)
        return value

    def build_memory(self) -> None:
        page = self.page(tr("译文库"), tr("搜索、编辑或重译当前目标语言的条目。按住 Ctrl 或 Shift 可选择多行。"))
        panel, layout = card(tr("条目浏览"))
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("搜索原文、译文或场景"))
        self.search.setAccessibleName(tr("搜索译文库"))
        self.filter = QComboBox()
        self.filter.setAccessibleName(tr("翻译状态筛选"))
        for title, value in ((tr("全部状态"), "all"), (tr("未翻译"), "missing"), (tr("已翻译"), "translated"), (tr("已锁定"), "locked")):
            self.filter.addItem(title, value)
        layout.addLayout(row(self.search, self.filter))
        self.memory_table = QTableView()
        self.memory_model = MemoryTable(self.memory_table)
        self.memory_filter = MemoryFilter(self.memory_table)
        self.memory_filter.setSourceModel(self.memory_model)
        self.memory_table.setAccessibleName(tr("译文条目"))
        self.memory_table.setModel(self.memory_filter)
        self.memory_table.setAlternatingRowColors(True)
        self.memory_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.memory_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.memory_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.memory_table.setWordWrap(False)
        self.memory_table.setShowGrid(False)
        self.memory_table.setMinimumHeight(224)
        self.memory_table.verticalHeader().setVisible(False)
        self.memory_table.verticalHeader().setDefaultSectionSize(33)
        header = self.memory_table.horizontalHeader()
        header.setTextElideMode(Qt.TextElideMode.ElideRight)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.memory_table.doubleClicked.connect(self.edit_entry)
        enter = QShortcut(QKeySequence(Qt.Key.Key_Return), self.memory_table)
        enter.setContext(Qt.ShortcutContext.WidgetShortcut)
        enter.activated.connect(self.edit_entry)
        layout.addWidget(self.memory_table, 1)
        self.memory_count = label("", "Body", wrap=True)
        layout.addWidget(self.memory_count)
        self.edit_button = button(tr("编辑所选…"), self.edit_entry, primary=True)
        self.retranslate_button = button(tr("重译选中条目…"), self.retranslate_selected)
        self.import_button = button(tr("导入译文库…"), self.import_memory)
        self.export_button = button(tr("导出译文库…"), self.export_memory)
        title = layout.takeAt(0).widget()
        layout.insertLayout(0, row(title, 1, with_help(self.import_button, "导入译文库…"), with_help(self.export_button, "导出译文库…")))
        layout.addLayout(row(self.edit_button, with_help(self.retranslate_button, "重译选中条目…"), 1))
        self.memory_table.selectionModel().selectionChanged.connect(self.refresh_memory_controls)
        self.search.textChanged.connect(self.filter_memory)
        self.filter.currentIndexChanged.connect(self.filter_memory)
        page.addWidget(panel, 1)

    def build_runtime(self) -> None:
        page = self.page(tr("漏译收集"), tr("查看游戏运行时收集的未匹配文本；检查后可加入翻译。"))
        panel, layout = card(tr("漏译记录"))
        self.runtime_collect = QCheckBox(tr("在游戏中收集漏译（默认关闭）"))
        self.runtime_collect.setChecked(self._runtime_collect)
        self.runtime_collect.toggled.connect(self.runtime_collect_changed)
        self.runtime_save_status = label("", "ProfileStatus")
        self.runtime_save_button = button(tr("保存设置和模型方案"), self.save_clicked)
        layout.addLayout(row(with_help(self.runtime_collect, "在游戏中收集漏译（默认关闭）"), self.runtime_save_status, self.runtime_save_button, 1))
        self.runtime_limit_notice = label(tr("日志接近 8 MiB 上限，达到上限后会停止写入。关闭游戏、读取并确认记录后，可自行移出日志归档，再继续收集。"), "Body", wrap=True)
        self.runtime_limit_notice.setVisible(self._runtime_near_limit)
        layout.addWidget(self.runtime_limit_notice)
        self.runtime_read = button(tr("读取并分析记录"), self.read_runtime)
        layout.addLayout(row(with_help(self.runtime_read, "读取并分析记录"), 1))
        self.runtime_search = QLineEdit()
        self.runtime_search.setPlaceholderText(tr("搜索原文、样本或上下文"))
        self.runtime_search.setAccessibleName(tr("搜索原文、样本或上下文"))
        self.runtime_filter = QComboBox()
        self.runtime_filter.setAccessibleName(tr("分类"))
        for title, value in (("全部分类", "all"), ("文本", "text"), ("模板", "template"), ("跨控件模板", "slot"), ("变量", "variable"), ("匹配失败", "failed"), ("疑似模板", "suspect"), ("已忽略", "ignored")):
            self.runtime_filter.addItem(tr(title), value)
        self.runtime_search.textChanged.connect(self.render_runtime)
        self.runtime_filter.currentIndexChanged.connect(self.render_runtime)
        layout.addLayout(row(self.runtime_search, self.runtime_filter))
        self.runtime_table = QTableWidget(0, 4)
        self.runtime_table.setAccessibleName(tr("漏译记录"))
        self.runtime_table.setHorizontalHeaderLabels([tr("分类"), tr("次数"), tr("状态"), tr("原文")])
        self.runtime_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.runtime_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.runtime_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.runtime_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.runtime_table.setMinimumHeight(230)
        self.runtime_table.itemSelectionChanged.connect(self.runtime_selection_changed)
        layout.addWidget(self.runtime_table)
        self.runtime_detail = QPlainTextEdit()
        self.runtime_detail.setReadOnly(True)
        self.runtime_detail.setAccessibleName(tr("记录详情"))
        self.runtime_detail.setPlaceholderText(tr("选择记录以查看样本与匹配失败诊断。"))
        self.runtime_detail.setMaximumHeight(150)
        layout.addWidget(self.runtime_detail)
        self.runtime_ignore_button = button(tr("忽略选中"), lambda: self.ignore_runtime(True))
        self.runtime_restore_button = button(tr("恢复选中"), lambda: self.ignore_runtime(False))
        self.runtime_add_button = button(tr("加入翻译…"), self.add_runtime)
        self.runtime_clear_button = button(tr("清空记录…"), self.clear_runtime)
        layout.addLayout(row(self.runtime_ignore_button, self.runtime_restore_button, with_help(self.runtime_add_button, "加入翻译…"),
                             with_help(self.runtime_clear_button, "清空记录…"), 1))
        page.addWidget(panel)
        page.addStretch(1)

    def runtime_collect_changed(self, checked: bool) -> None:
        self._runtime_collect = checked
        self.refresh_runtime_save_status()

    def refresh_runtime_save_status(self) -> None:
        dirty = self._runtime_collect != bool(self.settings.get("collect_runtime", False))
        self.runtime_save_status.setText(tr("·未保存" if dirty else "·已保存"))
        self.runtime_save_status.setProperty("state", "dirty" if dirty else "saved")
        self.runtime_save_status.style().unpolish(self.runtime_save_status)
        self.runtime_save_status.style().polish(self.runtime_save_status)

    def _record_database_error(self, error: object, *, append: bool = False) -> None:
        raw = str(error)
        self._database_error = raw
        if not hasattr(self, "progress_message"):
            return
        if append and self.progress_message.text():
            notice = tr("读取本地数据失败：{error}",
                        error=messages.localize(raw, self.ui_language))
            self.progress_message.setText(f"{self.progress_message.text()}  ·  {notice}")
        else:
            self.show_progress("读取本地数据失败：{error}", error=raw)

    def read_runtime(self) -> None:
        if self._worker is not None or not self.project_matches():
            return
        project = self.project
        self.start_job("读取漏译记录", lambda job: (project.runtime_items(refresh=True), project.runtime_log_near_limit()), self.runtime_read_complete)

    def runtime_read_complete(self, result) -> None:
        rows, near_limit = result
        self._runtime_near_limit = bool(near_limit)
        self.runtime_limit_notice.setVisible(self._runtime_near_limit)
        self.runtime_loaded(rows)

    def runtime_loaded(self, rows) -> None:
        self._runtime_rows = list(rows)
        self.render_runtime()
        self.refresh()

    def render_runtime(self, *args) -> None:
        if not hasattr(self, "runtime_table"):
            return
        query = self.runtime_search.text().strip().casefold()
        category = self.runtime_filter.currentData()
        rows = [item for item in self._runtime_rows if (category == "all" or
                (category == "ignored" and item.get("status") == "ignored") or
                (category == item.get("kind") and item.get("status") != "ignored")) and
                (not query or query in " ".join([str(item.get("source", "")), str(item.get("context", "")),
                                                  *map(str, item.get("samples", []))]).casefold())]
        rows.sort(key=lambda item: (-int(item.get("count", 0)), str(item.get("source", ""))))
        self.runtime_table.clearSelection()
        self.runtime_table.setRowCount(0)
        self.runtime_table.setRowCount(len(rows))
        for index, item in enumerate(rows):
            for column, value in enumerate((tr({"text":"文本", "template":"模板", "slot":"跨控件模板", "variable":"变量", "failed":"匹配失败", "suspect":"疑似模板"}.get(item.get("kind"), "文本")), str(item.get("count", 0)), tr({"new":"新记录", "ignored":"已忽略", "pending":"待翻译", "translated":"已翻译"}.get(item.get("status"), "新记录")), str(item.get("source", "")))):
                cell = QTableWidgetItem(value)
                cell.setData(Qt.ItemDataRole.UserRole, item)
                self.runtime_table.setItem(index, column, cell)
        self.runtime_selection_changed()

    def selected_runtime(self) -> list[dict]:
        return [self.runtime_table.item(index.row(), 0).data(Qt.ItemDataRole.UserRole)
                for index in self.runtime_table.selectionModel().selectedRows()]

    def runtime_selection_changed(self) -> None:
        selected = self.selected_runtime()
        if selected:
            item = selected[0]
            details = [tr("上下文") + ": " + str(item.get("context", "")), tr("样本") + ":"] + list(map(str, item.get("samples", [])))
            if item.get("kind") == "failed":
                details.append(tr("匹配失败：请核对原文、样本和模板占位符。"))
                entry = self.project.by_id.get(item.get("entry_id"), {}) if self.project_matches() else {}
                details.append(tr("现有译文") + ": " + str(entry.get("translation", "")))
            if item.get("kind") == "slot":
                details.append(tr("跨控件模板：占位符代表界面中的元素，译文须保留所有占位符。"))
            if item.get("kind") == "suspect":
                details.append(tr("疑似模板：加入前请人工检查变量和占位符。"))
            self.runtime_detail.setPlainText("\n".join(details))
        else:
            self.runtime_detail.clear()
        ready = bool(selected) and self.project_matches() and self._worker is None
        self.runtime_ignore_button.setEnabled(ready and any(x.get("status") == "new" for x in selected))
        self.runtime_restore_button.setEnabled(ready and any(x.get("status") == "ignored" for x in selected))
        self.runtime_add_button.setEnabled(ready and any(x.get("kind") != "failed" and x.get("status") in ("new", "pending") for x in selected))

    def ignore_runtime(self, ignored: bool) -> None:
        if self._worker is not None or not self.project_matches():
            return
        ids = {x["id"] for x in self.selected_runtime() if x.get("status") == ("new" if ignored else "ignored")}
        if not ids:
            return
        try:
            self.project.runtime_ignore(ids, ignored=ignored)
            rows = self.project.runtime_items()
        except (OSError, ValueError, sqlite3.Error) as error:
            offer_error(self, tr("无法更新漏译记录"), error)
            return
        self.runtime_loaded(rows)

    def add_runtime(self) -> None:
        if self._worker is not None or not self.project_matches():
            return
        selected = [x for x in self.selected_runtime() if x.get("status") in ("new", "pending") and x.get("kind") != "failed"]
        if not selected:
            return
        if any(x.get("kind") == "suspect" and x.get("status") == "new" for x in selected) and not confirm(self, tr("确认疑似模板"), tr("所选内容包含疑似模板。请先检查样本、变量和占位符；确认已检查并继续？"), tr("确认并加入")):
            return
        new_ids = {x["id"] for x in selected if x.get("status") == "new"}
        try:
            ids = self.project.runtime_add(new_ids) if new_ids else set()
            rows = self.project.runtime_items()
        except (OSError, ValueError, sqlite3.Error) as error:
            offer_error(self, tr("无法加入漏译记录"), error)
            return
        ids.update(x.get("entry_id") for x in selected if x.get("status") == "pending" and x.get("entry_id"))
        self.runtime_loaded(rows)
        self.refresh(reload_memory=True)
        eligible = {x["id"] for x in self.project.entries if x["id"] in ids and not x.get("locked") and not x.get("translation")}
        if not eligible:
            return
        try:
            pending = self.project.batch_pending()
        except (OSError, ValueError, sqlite3.Error) as error:
            offer_error(self, tr("无法读取本地 Batch 任务"), error)
            return
        if pending:
            offer_error(self, tr("存在 Batch 任务"), tr("请先查收或忘记本地 Batch 任务，以免重复收费。"))
            return
        if self.collect_profile().get("batch_enabled") or confirm(self, tr("翻译新加入的条目"), tr("将所选的 {count:,} 条未锁定且未翻译文本交给当前所选服务处理？服务商可能收费。", count=len(eligible)), tr("开始翻译")):
            self.start_translation(only_ids=eligible, runtime_incremental=True)

    def clear_runtime(self) -> None:
        if self._worker is not None or not self.project_matches() or not self._runtime_rows:
            return
        try:
            pending = self.project.batch_pending()
        except (OSError, ValueError, sqlite3.Error) as error:
            offer_error(self, tr("无法读取本地 Batch 任务"), error)
            return
        if pending:
            offer_error(self, tr("存在 Batch 任务"), tr("请先查收或忘记本地 Batch 任务，以免重复收费。"))
            return
        if not confirm(self, tr("清空漏译记录"), tr("将清空当前游戏版本在译文库中已分析的漏译收集记录，不影响已保存的译文。继续？"), tr("清空记录")):
            return
        try:
            self.project.runtime_clear()
            rows = self.project.runtime_items()
        except (OSError, ValueError, sqlite3.Error) as error:
            offer_error(self, tr("无法清空漏译记录"), error)
            return
        self._runtime_rows = list(rows)
        self.render_runtime()
        self.refresh(reload_memory=True)

    def build_settings(self) -> None:
        page = self.page(tr("服务与设置"), tr("保存常用的翻译服务、模型和术语配置，按需切换。"))
        profiles, layout = card(tr("模型方案"))
        self.profile_picker = QComboBox()
        self.profile_picker.setAccessibleName(tr("当前配置方案"))
        self.profile_picker.currentIndexChanged.connect(lambda: self.switch_profile(self.profile_picker.currentData()))
        self.profile_save_button = button(tr("保存"), self.save_clicked, primary=True)
        self.profile_save_button.setToolTip(tr("保存模型方案和设置；提示词方案需单独保存。"))
        self.profile_status = label(tr("·已保存"), "ProfileStatus")
        self.profile_status.setAccessibleName(tr("配置方案状态"))
        self.other_profile_status = label(tr("其他配置方案有未保存的修改"), "Body", wrap=True)
        self.other_profile_status.hide()
        picker_line = row(with_help(self.profile_picker, "当前配置方案"),
                          self.profile_save_button, button(tr("新建…"), self.new_profile),
                          button(tr("重命名…"), self.rename_profile), button(tr("删除…"), self.delete_profile))
        picker_line.setStretch(0, 1)
        layout.addLayout(picker_line)
        layout.addLayout(row(self.profile_status, self.other_profile_status, 1))
        page.addWidget(profiles)

        service, layout = card(tr("翻译路径"))
        workflow = form()
        self.mode = QComboBox()
        for title, value, _ in MODES:
            self.mode.addItem(tr(title), value)
        form_row(workflow, "工作模式", self.mode)
        self.mode_hint = label("", "Body", wrap=True)
        workflow.addRow("", self.mode_hint)
        self.context_depth = self.spin("context_depth", tr(" 条"))
        self.context_depth.setAccessibleName(tr("前后文各取条数"))
        self.context_note = label("", "Body", wrap=True)
        self.context_note.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.context_row = QWidget()
        controls = row(self.context_depth, self.context_note)
        controls.setContentsMargins(0, 0, 0, 0)
        self.context_row.setLayout(controls)
        form_row(workflow, "前后文各取条数", self.context_row, self.context_depth)
        self.workflow_form = workflow
        self.context_depth.valueChanged.connect(self.refresh_context_depth)
        layout.addLayout(workflow)
        self.primary_fields = ServiceFields(self)
        layout.addWidget(self.primary_fields)
        self.batch_settings_form = self.primary_fields.form
        self.batch_enabled = QCheckBox(tr("Batch 异步调用"))
        self.batch_settings_form.addRow("", row(with_help(self.batch_enabled, "Batch 异步调用"), 1))
        self.batch_base_url = QLineEdit()
        self.batch_base_url.setPlaceholderText(tr("留空使用普通服务地址"))
        self.batch_address_row = self.batch_base_url
        form_row(self.batch_settings_form, "Batch 专用 API 根地址", self.batch_address_row)
        self.batch_settings_note = label("", "Body", wrap=True)
        self.batch_settings_form.addRow("", self.batch_settings_note)
        self.mode.currentIndexChanged.connect(self.refresh_mode)
        page.addWidget(service)

        self.secondary_card, layout = card(tr("润色服务"), tr("此语言模型会收到原文、上下文和机器初译。"))
        self.secondary_fields = ServiceFields(self, secondary=True)
        layout.addWidget(self.secondary_fields)
        page.addWidget(self.secondary_card)

        prompt_profiles_card, prompt_layout = card(tr("提示词方案"))
        self.prompt_profile_picker = QComboBox()
        self.prompt_profile_picker.setAccessibleName(tr("当前提示词方案"))
        self.prompt_profile_picker.currentIndexChanged.connect(lambda: self.switch_prompt_profile(self.prompt_profile_picker.currentData()))
        self.prompt_profile_status = label(tr("·已保存"), "ProfileStatus")
        self.prompt_profile_status.setAccessibleName(tr("提示词方案状态"))
        prompt_line = row(with_help(self.prompt_profile_picker, "当前提示词方案"),
                          button(tr("保存"), self.save_prompt_clicked, primary=True),
                          button(tr("新建…"), self.new_prompt_profile),
                          button(tr("重命名…"), self.rename_prompt_profile),
                          button(tr("删除…"), self.delete_prompt_profile))
        prompt_line.setStretch(0, 1)
        prompt_layout.addLayout(prompt_line)
        prompt_layout.addWidget(self.prompt_profile_status)
        page.addWidget(prompt_profiles_card)

        self.prompt_card, layout = card(tr("模型提示词"), tr("提示词用于语言模型。预设会覆盖编辑框中的文字。"))
        title = layout.takeAt(0).widget()
        layout.insertLayout(0, row(with_help(title, "模型提示词"), 1))
        self.preset = QComboBox()
        self.preset.setAccessibleName(tr("提示词预设"))
        for name in PRESETS:
            self.preset.addItem(tr(name), name)
        layout.addLayout(row(with_help(self.preset, "提示词预设"), button(tr("使用预设"), self.apply_preset), button(tr("恢复默认…"), self.reset_prompt), 1))
        self.prompt = QPlainTextEdit()
        self.prompt.setAccessibleName(tr("模型提示词"))
        self.prompt.setPlaceholderText(tr("输入模型需要遵循的翻译要求"))
        self.prompt.setFixedHeight(125)
        layout.addWidget(self.prompt)
        layout.addWidget(label(tr("可用变量  {source_language}、{target_language}、{scene}、{context}、{glossary}、{text}"), "Body", wrap=True))
        page.addWidget(self.prompt_card)

        review, layout = card(tr("复核设置"), tr("复核会生成建议供确认。混合模式使用润色模型，其他模式使用当前的语言模型。"))
        review_fields = form()
        self.review_scope = QComboBox()
        self.review_scope.addItem(tr("逐条复核"), "single")
        self.review_scope.addItem(tr("按段复核"), "segment")
        form_row(review_fields, "复核范围", self.review_scope)
        self.review_scope_help = label("", "Body", wrap=True)
        review_fields.addRow("", self.review_scope_help)
        self.review_scope.currentIndexChanged.connect(self.refresh_review_scope)
        self.review_context_depth = self.spin("review_context_depth", tr(" 条"))
        self.review_context_depth.setToolTip(tr("同一原文序列前后的条数。0 表示只提供待复核条目及其位置。"))
        form_row(review_fields, "前后文各取条数", self.review_context_depth)
        layout.addLayout(review_fields)
        self.review_prompt = QPlainTextEdit()
        self.review_prompt.setAccessibleName(tr("复核提示词"))
        self.review_prompt.setFixedHeight(125)
        layout.addLayout(row(with_help(label(tr("复核提示词")), "复核提示词"), 1, button(tr("恢复默认…"), self.reset_review_prompt)))
        layout.addWidget(self.review_prompt)
        layout.addWidget(label(tr("可用变量  {source_language}、{target_language}、{scene}、{context}、{glossary}、{text}"), "Body", wrap=True))
        page.addWidget(review)

        glossary, layout = card(tr("术语表"), tr("每行填写一组原词和译法，例如 Phoenix Wright = 成步堂龙一。"))
        title = layout.takeAt(0).widget()
        self.import_glossary_button = button(tr("导入术语表"), self.import_glossary)
        layout.insertLayout(0, row(with_help(title, "术语表"), 1, with_help(self.import_glossary_button, "导入术语表")))
        self.glossary = QPlainTextEdit()
        self.glossary.setAccessibleName(tr("术语表"))
        self.glossary.setPlaceholderText(tr("原文术语 = 统一译法"))
        self.glossary.setFixedHeight(106)
        layout.addWidget(self.glossary)
        page.addWidget(glossary)

        advanced, layout = card(tr("请求设置"))
        tuning = form()
        self.timeout = self.spin("timeout", tr(" 秒"))
        self.retries = self.spin("retries", tr(" 次"))
        self.batch_size = self.spin("batch_size", tr(" 条"))
        self.concurrency = self.spin("concurrency", tr(" 路"))
        self.parallel = QCheckBox(tr("同时翻译多个批次"))
        self.parallel.toggled.connect(self.concurrency.setEnabled)
        form_row(tuning, "单次请求超时", self.timeout)
        form_row(tuning, "失败重试次数", self.retries)
        form_row(tuning, "每批文本上限", self.batch_size)
        tuning.addRow("", row(with_help(self.parallel, "同时翻译多个批次"), 1))
        form_row(tuning, "并发请求上限", self.concurrency)
        layout.addLayout(tuning)
        page.addWidget(advanced)

        page.addLayout(row(with_help(button(tr("打开数据文件夹"), self.open_data_folder), "打开数据文件夹"), 1))
        page.addStretch(1)
        for fields in (self.primary_fields, self.secondary_fields):
            fields.edited.connect(self.refresh_profile_status)
        for control in (self.prompt, self.review_prompt, self.glossary):
            control.textChanged.connect(self.refresh_prompt_profile_status)
        for control in (self.mode, self.review_scope):
            control.currentIndexChanged.connect(self.refresh_profile_status)
        for name in PROFILE_NUMBERS:
            getattr(self, name).valueChanged.connect(self.refresh_profile_status)
        self.parallel.toggled.connect(self.refresh_profile_status)
        self.parallel.toggled.connect(self.refresh_batch_settings)
        self.batch_enabled.toggled.connect(self.refresh_batch_settings)
        self.batch_enabled.toggled.connect(self.refresh_profile_status)
        self.batch_base_url.textChanged.connect(self.refresh_profile_status)
        self.primary_fields.provider.currentIndexChanged.connect(self.refresh_batch_settings)
        self.mode.currentIndexChanged.connect(self.refresh_batch_settings)

    def spin(self, setting: str, suffix: str) -> QSpinBox:
        low, high, _ = PROFILE_NUMBERS[setting]
        control = QSpinBox()
        control.setRange(low, high)
        control.setSuffix(suffix)
        control.setFixedWidth(114)
        return control

    def set_profile_items(self) -> None:
        blocked = self.profile_picker.blockSignals(True)
        self.profile_picker.clear()
        for name in self.profiles:
            self.profile_picker.addItem(tr(name) if name == "默认" else name, name)
        set_combo(self.profile_picker, self.profile_name)
        self.profile_picker.blockSignals(blocked)

    def load_profile(self) -> None:
        profile = normalize_profile(self.profiles[self.profile_name])
        self._loading_profile = True
        self.primary_fields.load(profile)
        self.secondary_fields.load(profile["secondary"])
        set_combo(self.mode, profile["mode"])
        set_combo(self.review_scope, profile["review_scope"])
        for name in PROFILE_NUMBERS:
            getattr(self, name).setValue(profile[name])
        self.parallel.setChecked(profile["parallel"])
        self.batch_enabled.setChecked(profile["batch_enabled"])
        self.batch_base_url.setText(profile["batch_base_url"])
        self.refresh_batch_settings()
        self._loading_profile = False
        self.refresh_review_scope()
        self.refresh_context_depth()
        self.refresh_mode()
        self.refresh_profile_status()

    def refresh_batch_settings(self) -> None:
        provider = self.primary_fields.provider.currentData()
        eligible = provider in ("OpenAI", "Custom") and self.mode.currentData() in ("quick", "context")
        self.batch_enabled.setEnabled(eligible)
        realtime = not (eligible and self.batch_enabled.isChecked())
        self.parallel.setEnabled(realtime)
        self.concurrency.setEnabled(realtime and self.parallel.isChecked())
        self.batch_base_url.setEnabled(eligible and provider == "Custom")
        self.batch_settings_form.setRowVisible(self.batch_address_row, provider == "Custom")
        note = ("Batch 仅支持 OpenAI 或 Custom 的快速或上下文模式。" if not eligible else
                "OpenAI Batch 使用官方地址。" if provider == "OpenAI" else
                "自定义地址将接收同一个 API 密钥。")
        self.batch_settings_note.setText(tr(note))

    def refresh_mode(self) -> None:
        if not hasattr(self, "secondary_card") or not hasattr(self, "prompt_card"):
            return
        index = self.mode.currentIndex()
        self.mode_hint.setText(tr(MODES[index][2]))
        self.secondary_card.setVisible(self.mode.currentData() == "hybrid")
        self.workflow_form.setRowVisible(self.context_row, self.mode.currentData() == "context")

    def refresh_context_depth(self) -> None:
        value = self.context_depth.value()
        note = ("每条最多附上 {count} 条相邻原文。" if value
                else "只提供当前批次文本和条目位置。")
        self.context_note.setText(tr(note, count=value * 2))

    def refresh_review_scope(self) -> None:
        if self.review_scope.currentData() == "segment":
            text = "每次请求复核一个完整段落中的可复核译文，并附上指定范围内的前后原文。"
        else:
            text = "每次请求复核一条译文，并附上指定范围内的前后原文。"
        self.review_scope_help.setText(tr(text))

    def open_data_folder(self) -> None:
        try:
            backend.DATA.mkdir(exist_ok=True, parents=True)
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(backend.DATA))):
                raise OSError(str(backend.DATA))
        except OSError as error:
            offer_error(self, tr("无法打开数据文件夹"), error)

    def collect_profile(self) -> dict:
        return {
            **self.primary_fields.values(), "mode": self.mode.currentData(),
            "prompt": self.prompt.toPlainText(), "glossary": self.glossary.toPlainText(),
            "timeout": self.timeout.value(), "retries": self.retries.value(),
            "batch_size": self.batch_size.value(), "concurrency": self.concurrency.value(),
            "parallel": self.parallel.isChecked(), "context_depth": self.context_depth.value(),
            "batch_enabled": self.batch_enabled.isChecked() and self.primary_fields.provider.currentData() in ("OpenAI", "Custom") and self.mode.currentData() in ("quick", "context"),
            "batch_base_url": self.batch_base_url.text().strip(),
            "review_scope": self.review_scope.currentData(), "review_context_depth": self.review_context_depth.value(),
            "review_prompt": self.review_prompt.toPlainText(),
            "secondary": self.secondary_fields.values(),
        }

    def draft_profile(self) -> dict:
        base = dict(self.profiles[self.profile_name])
        base.pop("protected_key", None)
        base.pop("key_decrypt_failed", None)
        return model_profile({
            **base, **self.collect_profile(), **self.primary_fields.profile_values(),
            "secondary": self.secondary_fields.profile_values(),
        })

    def refresh_profile_status(self) -> None:
        if self._loading_profile:
            return
        current = self.draft_profile()
        structure_changed = self.profiles.keys() != self._saved_profiles.keys()
        dirty = current != self._saved_profiles.get(self.profile_name) or structure_changed
        state = "dirty" if dirty else "saved"
        self.profile_status.setText(tr("·未保存" if dirty else "·已保存"))
        if self.profile_status.property("state") != state:
            self.profile_status.setProperty("state", state)
            self.profile_status.style().unpolish(self.profile_status)
            self.profile_status.style().polish(self.profile_status)
        self.other_profile_status.setVisible(any(
            name != self.profile_name and draft != self._saved_profiles.get(name) for name, draft in self.profiles.items()
        ))

    def has_unsaved_profiles(self) -> bool:
        return (self.profiles | {self.profile_name: self.draft_profile()}) != self._saved_profiles

    def set_prompt_profile_items(self) -> None:
        blocked = self.prompt_profile_picker.blockSignals(True)
        self.prompt_profile_picker.clear()
        for name in self.prompt_profiles:
            self.prompt_profile_picker.addItem(tr(name) if name == "默认" else name, name)
        set_combo(self.prompt_profile_picker, self.prompt_profile_name)
        self.prompt_profile_picker.blockSignals(blocked)

    def load_prompt_profile(self) -> None:
        import prompt_profiles
        profile = prompt_profiles.normalize(self.prompt_profiles[self.prompt_profile_name])
        self._loading_prompt_profile = True
        stored_prompt = profile["prompt"]
        builtin = BUILTIN_PRESETS.get(stored_prompt)
        set_combo(self.preset, builtin or "默认")
        self.prompt.setPlainText(preset_text(builtin, self.ui_language) if builtin else stored_prompt)
        stored_review = profile["review_prompt"]
        self.review_prompt.setPlainText(self.default_review_prompt() if stored_review == engine.DEFAULT_REVIEW_PROMPT else stored_review)
        self.glossary.setPlainText(profile["glossary"])
        self._prompt_loaded_values = deepcopy(self.prompt_profiles[self.prompt_profile_name])
        self._prompt_loaded_display = {"prompt": self.prompt.toPlainText(),
                                       "review_prompt": self.review_prompt.toPlainText(),
                                       "glossary": self.glossary.toPlainText()}
        self._loading_prompt_profile = False
        self.refresh_prompt_profile_status()

    def draft_prompt_profile(self) -> dict:
        import prompt_profiles
        values = {"prompt": self.prompt.toPlainText(), "review_prompt": self.review_prompt.toPlainText(),
                  "glossary": self.glossary.toPlainText()}
        normalized = prompt_profiles.normalize(values)
        return {key: self._prompt_loaded_values[key] if values[key] == self._prompt_loaded_display[key]
                else normalized[key] for key in values}

    def has_unsaved_prompt_profiles(self) -> bool:
        return (self.prompt_profile_name != self._saved_prompt_profile_name or
                (self.prompt_profiles | {self.prompt_profile_name: self.draft_prompt_profile()}) != self._saved_prompt_profiles)

    def refresh_prompt_profile_status(self) -> None:
        if self._loading_prompt_profile:
            return
        dirty = self.has_unsaved_prompt_profiles()
        self.prompt_profile_status.setText(tr("·未保存" if dirty else "·已保存"))
        self.prompt_profile_status.setProperty("state", "dirty" if dirty else "saved")
        self.prompt_profile_status.style().unpolish(self.prompt_profile_status)
        self.prompt_profile_status.style().polish(self.prompt_profile_status)

    def save_prompt_settings(self) -> bool:
        self.prompt_profiles[self.prompt_profile_name] = self.draft_prompt_profile()
        updated = self.settings | {"prompt_profiles": deepcopy(self.prompt_profiles),
                                   "active_prompt_profile": self.prompt_profile_name}
        try:
            backend.save_settings(updated)
        except Exception as error:
            self._save_error = str(error)
            return False
        self.settings = updated
        self._saved_prompt_profiles = deepcopy(self.prompt_profiles)
        self._saved_prompt_profile_name = self.prompt_profile_name
        self._save_error = ""
        self.refresh_prompt_profile_status()
        return True

    def save_prompt_clicked(self) -> None:
        if not self.save_prompt_settings():
            offer_error(self, tr("保存设置失败"), self._save_error)

    def switch_prompt_profile(self, name: str) -> None:
        if not name or name == self.prompt_profile_name:
            return
        self.prompt_profiles[self.prompt_profile_name] = self.draft_prompt_profile()
        self.prompt_profile_name = name
        self.load_prompt_profile()

    def prompt_profile_input(self, heading: str, initial: str = "") -> str:
        name, accepted = QInputDialog.getText(self, heading, tr("给提示词方案起个名字"), text=initial)
        name = name.strip()
        if not accepted or not name or name == initial:
            return ""
        if name in self.prompt_profiles:
            offer_error(self, tr("名称已存在"), tr("请输入一个尚未使用的方案名称。"))
            return ""
        if len(name) > 36:
            offer_error(self, tr("名称过长"), tr("配置方案名称最多可填写 36 个字符。"))
            return ""
        return name

    def new_prompt_profile(self) -> None:
        if name := self.prompt_profile_input(tr("新建提示词方案")):
            self.prompt_profiles[self.prompt_profile_name] = self.draft_prompt_profile()
            self.prompt_profiles[name] = {"prompt": engine.DEFAULT_PROMPT,
                                          "review_prompt": engine.DEFAULT_REVIEW_PROMPT, "glossary": ""}
            self.prompt_profile_name = name
            self.set_prompt_profile_items()
            self.load_prompt_profile()

    def rename_prompt_profile(self) -> None:
        if name := self.prompt_profile_input(tr("重命名提示词方案"), self.prompt_profile_name):
            draft = self.draft_prompt_profile()
            self.prompt_profiles.pop(self.prompt_profile_name)
            self.prompt_profile_name = name
            self.prompt_profiles[name] = draft
            self.set_prompt_profile_items()
            self.refresh_prompt_profile_status()

    def delete_prompt_profile(self) -> None:
        name = self.prompt_profile_picker.currentText()
        if not confirm(self, tr("删除提示词方案"), tr("移除「{name}」？保存后才会删除文件中的方案。", name=name), tr("删除方案")):
            return
        self.prompt_profiles.pop(self.prompt_profile_name)
        if not self.prompt_profiles:
            self.prompt_profiles["默认"] = {"prompt": engine.DEFAULT_PROMPT,
                                            "review_prompt": engine.DEFAULT_REVIEW_PROMPT, "glossary": ""}
        self.prompt_profile_name = next(iter(self.prompt_profiles))
        self.set_prompt_profile_items()
        self.load_prompt_profile()

    def save_settings(self) -> bool:
        self.profiles[self.profile_name] = self.draft_profile()
        committed = {name: model_profile(commit_profile_credentials(draft)) for name, draft in self.profiles.items()}
        updated = self.settings | {
            "profiles": committed, "active_profile": self.profile_name,
            "game_folder": self.game_folder(), "target": self.target_tag() or self.settings.get("target", "zh-CN"),
            "ui_language": self.ui_language, "collect_runtime": self.runtime_collect.isChecked(),
        }
        try:
            backend.save_settings(updated)
        except Exception as error:
            self._save_error = str(error)
            return False
        self.settings = updated
        self.refresh_runtime_save_status()
        self.profiles = committed
        self._saved_profiles = deepcopy(committed)
        profile = committed[self.profile_name]
        self.primary_fields.mark_saved(profile)
        self.secondary_fields.mark_saved(profile["secondary"])
        self._save_error = ""
        self.refresh_profile_status()
        return True

    def save_clicked(self) -> None:
        if not self.save_settings():
            offer_error(self, tr("保存设置失败"), self._save_error)
        self.refresh()

    def switch_profile(self, name: str) -> None:
        if not name or name == self.profile_name:
            return
        self.profiles[self.profile_name] = self.draft_profile()
        self.profile_name = name
        self.load_profile()
        self.refresh()

    def profile_input(self, heading: str, initial: str = "") -> str:
        name, accepted = QInputDialog.getText(self, heading, tr("给配置方案起个名字"), text=initial)
        name = name.strip()
        if not accepted or not name or name == initial:
            return ""
        if name in self.profiles:
            offer_error(self, tr("名称已存在"), tr("请输入一个尚未使用的方案名称。"))
            return ""
        if len(name) > 36:
            offer_error(self, tr("名称过长"), tr("配置方案名称最多可填写 36 个字符。"))
            return ""
        return name

    def new_profile(self) -> None:
        if name := self.profile_input(tr("新建配置方案")):
            self.profiles[name] = model_profile({})
            self.set_profile_items()
            set_combo(self.profile_picker, name)

    def rename_profile(self) -> None:
        if name := self.profile_input(tr("重命名配置方案"), self.profile_name):
            draft = self.draft_profile()
            self.profiles.pop(self.profile_name)
            self.profile_name = name
            self.profiles[name] = draft
            self.set_profile_items()
            self.refresh_profile_status()
            self.refresh()

    def delete_profile(self) -> None:
        name = self.profile_picker.currentText()
        if not confirm(self, tr("删除配置方案"), tr("移除「{name}」？保存后才会删除文件中的方案。", name=name), tr("删除方案")):
            return
        self.profiles.pop(self.profile_name)
        if not self.profiles:
            self.profiles["默认"] = model_profile({})
        self.profile_name = next(iter(self.profiles))
        self.set_profile_items()
        self.load_profile()
        self.refresh()

    def apply_preset(self) -> None:
        self.prompt.setPlainText(preset_text(self.preset.currentData(), self.ui_language))

    def reset_prompt(self) -> None:
        if confirm(self, tr("恢复默认提示词"), tr("使用默认内容替换当前提示词？"), tr("恢复默认")):
            self.prompt.setPlainText(preset_text("默认", self.ui_language))

    def default_review_prompt(self) -> str:
        return messages.DEFAULT_REVIEW_PROMPT_EN if self.ui_language == "en" else engine.DEFAULT_REVIEW_PROMPT

    def reset_review_prompt(self) -> None:
        if confirm(self, tr("恢复默认复核提示词"), tr("使用默认内容替换当前提示词？"), tr("恢复默认")):
            self.review_prompt.setPlainText(self.default_review_prompt())

    def check_service(self, fields: ServiceFields, *, models: bool) -> None:
        target = self.target_tag() or "zh-CN"
        config = {
            **fields.values(), "timeout": self.timeout.value(), "retries": self.retries.value(),
            "source_language": "en", "target_language": target,
        }
        if models:
            if config["provider"] == SUBSCRIPTION:
                self.start_job("获取模型", lambda job: engine.subscription_models(config, job.cancel),
                               lambda entries: self.pick_subscription_model(fields, entries))
            else:
                self.start_job("获取模型", lambda job: engine.list_models(config, job.cancel), lambda names: self.pick_model(fields, names))
        else:
            self.start_job("测试连接", lambda job: engine.test_connection(config, job.cancel), self.connection_ok)

    def open_chatgpt_usage(self) -> None:
        if not QDesktopServices.openUrl(QUrl(USAGE_URL)):
            offer_error(self, tr("无法打开 ChatGPT 用量设置"), USAGE_URL)

    def start_subscription_sign_in(self, fields: ServiceFields, *, new_account: bool = False) -> None:
        if self._worker is not None:
            return
        config = fields.values()
        if new_account:
            config["new_account"] = True
        elif fields.subscription_state == "needs_consent":
            config["reauthorize"] = True
        self.start_job("登录 ChatGPT", lambda job: engine.sign_in(config, job.cancel),
                       lambda _: self.subscription_signed_in(fields))
        dialog = QProgressDialog(tr("在浏览器中完成 ChatGPT 登录与授权。完成后本应用会继续。"), tr("取消"), 0, 0, self)
        dialog.setWindowTitle(tr("登录 ChatGPT"))
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        dialog.canceled.connect(self.cancel_subscription_sign_in)
        self._subscription_wait = dialog
        dialog.show()

    def cancel_subscription_sign_in(self) -> None:
        if self._worker is not None and self._job_name == "登录 ChatGPT":
            self._worker.cancel.set()

    def refresh_subscription_controls(self) -> None:
        for service_fields in (self.primary_fields, self.secondary_fields):
            service_fields.refresh_subscription()
        self.refresh()

    def subscription_signed_in(self, fields: ServiceFields) -> None:
        self.refresh_subscription_controls()
        if fields.subscription_state != "connected":
            return
        identity = sha256(fields.subscription_client_id.encode()).hexdigest()
        welcomed = list(self.settings.get("chatgpt_plan_welcomed") or ())
        if identity not in welcomed:
            self.settings["chatgpt_plan_welcomed"] = [*welcomed, identity]
            dialog = QMessageBox(self)
            dialog.setWindowTitle(tr("正在使用 ChatGPT 方案"))
            dialog.setIcon(QMessageBox.Icon.Information)
            dialog.setText(tr("此应用中符合条件的翻译请求会使用你的 ChatGPT 方案或额度。可在 ChatGPT 设置中查看和管理用量。"))
            dialog.addButton(tr("知道了"), QMessageBox.ButtonRole.AcceptRole)
            dialog.exec()

    def start_subscription_sign_out(self, fields: ServiceFields) -> None:
        if self._worker is not None or not confirm(self, tr("退出 ChatGPT 登录？"), tr("退出后，本机使用 ChatGPT 订阅的方案需要重新登录。"), tr("退出 ChatGPT 登录")):
            return
        config = fields.values()
        self.start_job("退出 ChatGPT 登录", lambda job: engine.sign_out(config), self.subscription_signed_out)

    def subscription_signed_out(self, result: str) -> None:
        self.refresh_subscription_controls()
        QMessageBox.information(self, tr("退出 ChatGPT 登录"), messages.localize(str(result), self.ui_language))

    def select_subscription_account(self, fields: ServiceFields, client_id: str) -> None:
        if self._worker is not None or not client_id or client_id == fields.subscription_client_id:
            return
        config = fields.values()
        self.start_job("切换 ChatGPT 账户", lambda job: engine.subscription_select_account(config, client_id, job.cancel),
                       lambda _: self.refresh_subscription_controls())

    def pick_subscription_model(self, fields: ServiceFields, entries: list[dict]) -> None:
        if not entries:
            offer_error(self, tr("没有可选模型"), tr("当前 ChatGPT 账户未返回可用模型。"))
            return
        names = {f"{entry['display_name']} · {entry['slug']}" if entry.get("display_name") and entry["display_name"] != entry["slug"]
                 else entry["slug"]: entry["slug"] for entry in entries}
        current = next((index for index, slug in enumerate(names.values()) if slug == fields.model.text()), 0)
        model, accepted = QInputDialog.getItem(self, tr("选择模型"), tr("选择此配置使用的模型"), list(names), current, False)
        if accepted:
            fields.model.setText(names[model])

    def pick_model(self, fields: ServiceFields, names: list[str]) -> None:
        if not names:
            offer_error(self, tr("没有可选模型"), tr("服务返回的模型列表为空。可以在模型框中直接填写模型名。"))
            return
        current = names.index(fields.model.text()) if fields.model.text() in names else 0
        model, accepted = QInputDialog.getItem(self, tr("选择模型"), tr("选择此配置使用的模型"), names, current, False)
        if accepted:
            fields.model.setText(model)

    def connection_ok(self, sample: str) -> None:
        dialog = QMessageBox(QMessageBox.Icon.Information, tr("连接成功"), messages.localize(str(sample), self.ui_language), QMessageBox.StandardButton.Ok, self)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.exec()

    def startup(self) -> None:
        if self.game_folder():
            self.scan()
        else:
            self.detect(quiet=True)

    def game_folder(self) -> str:
        return self.folder.text().strip().strip('"')

    def set_target(self, tag: str) -> None:
        index = self.target.findData(tag)
        if index >= 0:
            self.target.setCurrentIndex(index)
        else:
            self.target.setEditText(tag)

    def target_tag(self) -> str:
        text = self.target.currentText().strip()
        index = self.target.currentIndex()
        if index >= 0 and text == self.target.itemText(index):
            return str(self.target.itemData(index))
        if not LANGUAGE_TAG.fullmatch(text):
            return ""
        parts = text.split("-")
        if len(parts) > 1 and len(parts[1]) == 4 and parts[1].isalpha():
            parts[1] = parts[1].title()
        region_index = 2 if len(parts) > 1 and len(parts[1]) == 4 else 1
        if len(parts) > region_index and len(parts[region_index]) == 2 and parts[region_index].isalpha():
            parts[region_index] = parts[region_index].upper()
        return "-".join([parts[0].lower(), *parts[1:]])

    def browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("选择游戏安装目录"), self.game_folder(), QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontUseNativeDialog)
        if folder:
            self.folder.setText(folder)
            self.scan()

    def detect(self, *, quiet: bool = False) -> None:
        def detected(folder: str) -> None:
            if folder:
                self.folder.setText(folder)
                self.scan()
            elif not quiet:
                offer_error(self, tr("未找到游戏"), tr("请点击浏览，选择 Steam 的游戏安装目录。"))
            else:
                self.show_progress("请选择游戏安装目录后扫描。")

        self.start_job("查找游戏", lambda job: backend.detect_game(), detected, report_error=not quiet)

    def scan(self) -> None:
        folder = self.game_folder()
        target = self.target_tag()
        if not folder:
            offer_error(self, tr("请选择游戏目录"), tr("在 Steam 的游戏管理菜单中可打开本地文件所在目录。"))
            self.folder.setFocus()
            return
        if not target:
            offer_error(self, tr("请填写目标语言"), tr("从列表选择一种语言，或输入语言代码，例如 zh-CN、ja、pt-BR。"))
            self.target.setFocus()
            return
        self.show_progress("正在扫描游戏文本…")
        self.start_job("扫描游戏", lambda job: backend.Project(folder, target), lambda project: self.scanned(project, folder, target))

    def scanned(self, project, folder: str, target: str) -> None:
        self.project = project
        self.project_folder = folder
        self.project_target = target
        self._runtime_near_limit = False
        self.runtime_limit_notice.hide()
        runtime_error = None
        try:
            self._runtime_rows = project.runtime_items() if hasattr(project, "runtime_items") else []
        except (OSError, ValueError, sqlite3.Error) as error:
            self._runtime_rows = []
            runtime_error = error
        self.render_runtime()
        self._recommend_review = False
        self.show_progress("已载入 {count:,} 条文本。", count=len(project.entries))
        if runtime_error is not None:
            self._record_database_error(runtime_error, append=True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.refresh(reload_memory=True)

    def selection_changed(self) -> None:
        if not hasattr(self, "translate_button") or not hasattr(self, "profile_picker"):
            return
        if self.project is not None and not self.project_matches():
            self.show_progress("目录或目标语言已更改，请重新扫描。")
        if not self.project_matches():
            self._runtime_rows = []
            self.render_runtime()
        self.refresh()

    def project_matches(self) -> bool:
        return self.project is not None and self.game_folder() == self.project_folder and self.target_tag() == self.project_target

    def translate(self) -> None:
        self.start_translation()

    def resume_translation(self) -> None:
        if self.project_matches():
            self.start_translation(only_ids=set(self.project.unfinished_ids), resume=True)

    def check_batch(self) -> None:
        if self._worker is None and self.project_matches():
            self.batch_translation(check=True)

    def batch_translation(self, *, force: bool = False, review: bool = False,
                          config: dict | None = None, check: bool = False) -> None:
        if self._worker is not None or not self.project_matches():
            return
        project = self.project
        try:
            pending = project.batch_pending()
            if pending:
                review = getattr(project, "batch_operation", lambda: "translate")() == "review"
        except (OSError, ValueError, sqlite3.Error) as error:
            offer_error(self, tr("无法读取本地 Batch 任务"), error)
            return
        if check and not pending:
            return
        if pending:
            if force or (config is not None and not check):
                return
        config = dict(self.collect_profile() if config is None else config)
        if config["provider"] != "Custom":
            config.pop("batch_base_url", None)
        if config["provider"] not in ("OpenAI", "Custom") or config["mode"] not in ("quick", "context"):
            self.change_page(2)
            offer_error(self, tr("请调整翻译路径"), tr("请切换到提交任务时使用的服务与地址。"))
            return
        if not self.validate_services([config]):
            return
        config["ui_language"] = getattr(self, "ui_language", "zh-CN")
        config["batch_action"] = "check" if pending else "submit"
        if not pending:
            only = config.get("only_ids")
            if review:
                count = (project.review_ready_count() if hasattr(project, "review_ready_count") else
                         project.review_remaining or sum(bool(e.get("translation")) and not e.get("locked") for e in project.entries))
                message = tr("提交 {count:,} 条已有译文进行 Batch 复核？结果仅保存为建议，确认后才会应用。服务商可能收费，暂停不会取消云端任务。", count=count)
            else:
                count = sum(not e.get("locked") and (force or not e.get("translation"))
                            and (only is None or e["id"] in only) for e in project.entries)
                if force and only is not None:
                    message = tr("提交所选 {count:,} 条未锁定文本进行 Batch 重译？已有译文可能被替换。服务商可能收费，暂停不会取消云端任务。", count=count)
                elif force:
                    message = tr("提交全部 {count:,} 条未锁定文本进行 Batch 重译？已有译文可能被替换。费用取决于服务商，处理可能需要 24 小时。暂停不会取消服务端任务；重新打开应用后可继续查收。", count=count)
                else:
                    message = tr("提交 {count:,} 条未翻译且未锁定的文本进行 Batch 异步翻译？费用取决于服务商，处理可能需要 24 小时。暂停不会取消服务端任务；重新打开应用后可继续查收。", count=count)
            if config.get("batch_base_url"):
                from batch_api import batch_base_url
                try:
                    address = batch_base_url(config)
                except engine.TranslationError as error:
                    offer_error(self, tr("请补全服务设置"), error)
                    return
                message += "\n\n" + tr("Batch 服务地址为 {address}。请求会使用当前方案的 API 密钥。", address=address)
            if not count:
                self.show_progress("等待可复核的译文。" if review else "没有需要翻译的条目。")
                return
            if not confirm(self, tr("提交 Batch 复核" if review else "提交 Batch 翻译"), message, tr("提交")):
                return
        self.progress_bar.setRange(0, 0)
        self.show_progress("正在处理 Batch 任务…")
        if review:
            self._recommend_review = False
            self.start_job("Batch 复核", lambda job: project.batch_review(config, job.cancel, job.progress.emit),
                           lambda summary: self.show_progress(str(summary), backend_text=True))
        else:
            self.start_job("Batch 翻译", lambda job: project.batch_translate(config, force, job.cancel, job.progress.emit),
                           lambda summary: self.translation_complete(str(summary), False))

    def forget_batch(self) -> None:
        if self._worker is not None or not self.project_matches():
            return
        try:
            pending = self.project.batch_pending()
        except (OSError, ValueError, sqlite3.Error) as error:
            offer_error(self, tr("无法读取本地 Batch 任务"), error)
            return
        if not pending:
            return
        message = tr("忘记本地 Batch 任务？这不会取消云端任务，并会丢失查收关联。再次提交可能重复付费。")
        if confirm(self, tr("忘记本地任务"), message, tr("忘记任务")):
            try:
                self.project.batch_forget()
            except (OSError, ValueError, sqlite3.Error) as error:
                offer_error(self, tr("无法忘记本地任务"), error)
                return
            self.refresh()

    def retranslate_all(self) -> None:
        if not self.project_matches():
            return
        ids = {entry["id"] for entry in self.project.entries if not entry.get("locked")}
        if not ids:
            return
        message = tr("重译全部 {count:,} 条未锁定文本？已有译文可能被替换，并产生服务费用。", count=len(ids))
        if getattr(self, "collect_profile", dict)().get("batch_enabled") or confirm(self, tr("强制重译"), message, tr("开始重译")):
            self.start_translation(only_ids=ids)

    def retranslate_selected(self) -> None:
        ids = {entry["id"] for entry in self.selected_memory_entries() if not entry.get("locked")}
        if not ids:
            return
        message = tr("重译所选的 {count:,} 条未锁定文本？已有译文可能被替换，并产生服务费用。", count=len(ids))
        if self.collect_profile().get("batch_enabled") or confirm(self, tr("重译选中条目"), message, tr("开始重译")):
            self.start_translation(only_ids=ids)

    def start_translation(self, *, only_ids: set[str] | None = None, resume: bool = False, runtime_incremental: bool = False) -> None:
        if self._worker is not None or not self.project_matches() or (only_ids is not None and not only_ids):
            return
        try:
            batch_pending = getattr(self.project, "batch_pending", lambda: False)()
        except (OSError, ValueError, sqlite3.Error) as error:
            offer_error(self, tr("无法读取本地 Batch 任务"), error)
            return
        if batch_pending:
            offer_error(self, tr("存在 Batch 任务"), tr("请先查收或忘记本地 Batch 任务，以免重复收费。"))
            return
        config = self.collect_profile()
        config["ui_language"] = getattr(self, "ui_language", "zh-CN")
        mode = config["mode"]
        provider = config["provider"]
        llm = provider in engine.LLM_PROVIDERS
        if (mode == "context" and not llm) or (mode == "hybrid" and llm):
            message = tr("请为此模式选择语言模型服务。") if mode != "hybrid" else tr("请为初译选择机器翻译服务，然后配置润色模型。")
            self.change_page(2)
            offer_error(self, tr("请调整翻译路径"), message)
            return
        if only_ids is not None:
            config["only_ids"] = only_ids
        if resume:
            config["resume_retranslation"] = True
        if config.get("batch_enabled"):
            self.change_page(0)
            self.batch_translation(config=config, force=only_ids is not None and not runtime_incremental)
            return
        services = [config, config["secondary"]] if mode == "hybrid" else [config]
        if not self.validate_services(services):
            return
        project = self.project
        self.change_page(0)
        self.progress_bar.setRange(0, 0)
        self.show_progress("准备翻译…")
        machine_first_pass = only_ids is None and mode == "quick" and not llm
        self.start_job(
            "翻译文本", lambda job: project.translate(config, only_ids is not None and not runtime_incremental, job.cancel, job.progress.emit),
            lambda summary: self.translation_complete(str(summary), machine_first_pass),
        )

    def translation_complete(self, summary: str, machine_first_pass: bool) -> None:
        runtime_error = None
        if self.project_matches() and hasattr(self.project, "runtime_items"):
            try:
                self._runtime_rows = self.project.runtime_items()
            except (OSError, ValueError, sqlite3.Error) as error:
                runtime_error = error
            self.render_runtime()
            self.refresh(reload_memory=True)
        self.show_progress(summary, backend_text=True)
        if runtime_error is not None:
            self._record_database_error(runtime_error, append=True)
        if machine_first_pass and summary.startswith("翻译完成，") and not self.project.review_remaining:
            self._recommend_review = True
            self.refresh()

    def validate_services(self, services: list[dict]) -> bool:
        for service in services:
            name = service["provider"]
            missing = []
            if name == SUBSCRIPTION:
                try:
                    connected = engine.subscription_account(service).get("state") == "connected"
                except engine.TranslationError as error:
                    self.change_page(2)
                    offer_error(self, tr("请补全服务设置"), error)
                    return False
                if not connected:
                    self.change_page(2)
                    offer_error(self, tr("登录 ChatGPT"), tr("请先使用 ChatGPT 继续并授权翻译访问。"))
                    return False
            if name not in ("Ollama", "Custom", SUBSCRIPTION) and not service["api_key"]:
                missing.append(tr("API 密钥"))
            if name in engine.LLM_PROVIDERS and not service["model"]:
                missing.append(tr("模型"))
            if name == "Custom" and not service["base_url"]:
                missing.append(tr("服务地址"))
            if missing:
                self.change_page(2)
                provider_name = tr("使用 ChatGPT 订阅") if name == SUBSCRIPTION else name
                offer_error(self, tr("请补全服务设置"), tr("{name} 需要填写{fields}。", name=provider_name, fields=tr("、").join(missing)))
                return False
        return True

    def review(self) -> None:
        if self._worker is not None or not self.project_matches():
            return
        try:
            pending = getattr(self.project, "batch_pending", lambda: False)()
        except (OSError, ValueError, sqlite3.Error) as error:
            offer_error(self, tr("无法读取本地 Batch 任务"), error)
            return
        if pending:
            offer_error(self, tr("存在 Batch 任务"), tr("请先查收或忘记本地 Batch 任务，以免重复收费。"))
            return
        config = self.collect_profile()
        if config.get("batch_enabled"):
            self.batch_translation(config=config, review=True)
            return
        service = config["secondary"] if config["mode"] == "hybrid" else config
        if service["provider"] not in engine.LLM_PROVIDERS:
            self.change_page(2)
            offer_error(self, tr("请配置复核服务"), tr("复核需要语言模型。请在服务与设置中配置模型。"))
            return
        if not self.validate_services([service]):
            return
        project = self.project
        config["ui_language"] = self.ui_language
        self._recommend_review = False
        self.progress_bar.setRange(0, 0)
        self.show_progress("准备复核…")
        self.start_job(
            "复核译文", lambda job: project.review(config, job.cancel, job.progress.emit),
            lambda summary: self.show_progress(str(summary), backend_text=True),
        )

    def cancel_translation(self) -> None:
        if self._worker is not None and self._job_name in WORK_JOBS:
            self._worker.cancel.set()
            self._eta_timer.stop()
            self.eta_display.hide()
            self.cancel_button.setEnabled(False)
            self.review_cancel_button.setEnabled(False)
            text = ("正在暂停。服务端 Batch 任务不会取消，可稍后继续查收。" if self._job_name in BATCH_JOBS else "正在暂停。已保存的建议可随时查看，剩余条目可继续复核。" if self._job_name == "复核译文" else "正在暂停。已保存的译文可在下次翻译时继续使用。")
            self.show_progress(text)

    def show_review_suggestions(self) -> None:
        if self._worker is not None or not self.project_matches():
            return
        project = self.project
        self.start_job("读取复核建议", lambda job: project.review_suggestions(), self.review_suggestions_ready)

    def review_suggestions_ready(self, suggestions: list[dict]) -> None:
        if not suggestions:
            QMessageBox.information(self, tr("复核建议"), tr("当前没有待确认的复核建议。"))
            return
        dialog = ReviewSuggestions(self, suggestions)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        project = self.project
        if dialog.action == "apply":
            self.start_job("应用复核建议", lambda job: project.apply_reviews(dialog.ids),
                           lambda count: self.show_progress("已应用 {count:,} 条复核建议。", count=count))
        else:
            self.start_job("忽略复核建议", lambda job: project.dismiss_reviews(dialog.ids),
                           lambda count: self.show_progress("已忽略 {count:,} 条复核建议。", count=count))

    def build_patch(self) -> None:
        project = self.project
        target = self.project_target
        path, _ = QFileDialog.getSaveFileName(self, tr("导出翻译补丁"), str(Path.home() / "Documents" / f"app-{target}.asar"), tr("ASAR 文件 (*.asar)"), options=QFileDialog.Option.DontUseNativeDialog)
        if not path:
            return
        if Path(path).suffix.lower() != ".asar":
            path += ".asar"
        project.collect_runtime = self.runtime_collect.isChecked()
        self.start_job("导出翻译补丁", lambda job: project.build(path), lambda count: self.show_progress("已导出 {count:,} 条译文。文件位于 {path}", count=count, path=path))

    def install(self) -> None:
        project = self.project
        if not confirm(self, tr("安装翻译补丁"), tr("关闭游戏后再继续。将在以下目录安装 {target} 翻译，原版备份保存在游戏文件旁。请保留旧版备份。\n\n{folder}", target=self.project_target, folder=self.project_folder), tr("安装补丁")):
            return
        project.collect_runtime = self.runtime_collect.isChecked()
        self.start_job("安装翻译补丁", lambda job: project.install(), lambda count: self.show_progress("已安装 {count:,} 条译文。可以启动游戏查看。", count=count))

    def restore(self) -> None:
        project = self.project
        if not confirm(self, tr("恢复游戏原版"), tr("关闭游戏后再继续。将从备份恢复以下目录的原始游戏文件。译文库会保留。\n\n{folder}", folder=self.project_folder), tr("恢复原版")):
            return
        self.start_job("恢复游戏原版", lambda job: project.restore(), lambda _: self.show_progress("已恢复原版游戏文件。"))

    def filter_memory(self) -> None:
        self.memory_filter.beginFilterChange()
        self.memory_filter.query = self.search.text().strip().casefold()
        self.memory_filter.state = self.filter.currentData()
        self.memory_filter.endFilterChange()
        self.refresh_memory_controls()

    def selected_memory_entries(self) -> list[dict]:
        return [self.memory_model.entries[self.memory_filter.mapToSource(index).row()]
                for index in self.memory_table.selectionModel().selectedRows()]

    def edit_entry(self, index=None) -> None:
        if self._worker is not None or not self.project_matches():
            return
        if isinstance(index, QModelIndex) and index.isValid():
            entry = self.memory_model.entries[self.memory_filter.mapToSource(index).row()]
        else:
            selected = self.selected_memory_entries()
            if len(selected) != 1:
                return
            entry = selected[0]
        project = self.project
        dialog = EntryEditor(self, entry)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            translation = dialog.translation.toPlainText()
            locked = dialog.locked.isChecked()
            self.start_job("保存手工译文", lambda job: project.edit(entry["id"], translation, locked), lambda _: self.memory_notice(tr("已保存修改。")))

    def memory_notice(self, message: str) -> None:
        self.refresh(reload_memory=True)
        self.memory_count.setText(f"{self.memory_count.text()}  ·  {message}")

    def import_memory(self) -> None:
        project = self.project
        path, _ = QFileDialog.getOpenFileName(self, tr("导入译文库"), "", tr("译文库 (*.json)"), options=QFileDialog.Option.DontUseNativeDialog)
        if not path:
            return
        def previewed(preview):
            if preview is None:
                if confirm(self, tr("导入译文库"), tr("共享译文包只补空白，个人备份会更新匹配的未锁定译文。锁定条目始终保留。"), tr("导入")):
                    self.start_job("导入译文库", lambda job: project.import_memory(path), lambda count: self.memory_notice(tr("已导入 {count:,} 条译文。", count=count)))
                return
            dialog = SharedImportPreview(self, preview, project.version)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                package_hash = preview['package_sha256']
                self.start_job("导入译文库", lambda job: project.import_memory(path, expected_package_sha256=package_hash, allow_updates=dialog.update_existing, expected_preview_sha256=preview['preview_sha256'] if dialog.update_existing else None), lambda count: self.memory_notice(tr("已导入 {count:,} 条译文。", count=count)))
        self.start_job("导入译文库", lambda job: project.preview_shared_update(path), previewed)

    def export_memory(self) -> None:
        project = self.project
        path, _ = QFileDialog.getSaveFileName(self, tr("导出译文库"), project.memory_filename(), tr("译文库 (*.json)"), options=QFileDialog.Option.DontUseNativeDialog)
        if path:
            if Path(path).suffix.lower() != ".json":
                path += ".json"
            self.start_job("导出译文库", lambda job: project.export_memory(path), lambda _: self.memory_notice(tr("已导出至 {path}", path=path)))

    def show_run_log(self) -> None:
        RunLogDialog(self).exec()

    def show_progress(self, message: str, *, backend_text: bool = False, **values) -> None:
        self._progress_state = (message, backend_text, values)
        display_values = dict(values)
        if isinstance(display_values.get("error"), str):
            display_values["error"] = messages.localize(display_values["error"], self.ui_language)
        display = messages.localize(message, self.ui_language) if backend_text else tr(message, **display_values)
        self.progress_message.setText(display)

    def import_glossary(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("导入术语表"), "", tr("术语文件 (*.csv *.tsv *.txt)"), options=QFileDialog.Option.DontUseNativeDialog)
        if not path:
            return
        try:
            result = glossary_file.merge(self.glossary.toPlainText(), glossary_file.read(path))
        except (OSError, glossary_file.GlossaryError) as error:
            english = self.ui_language == 'en'
            if isinstance(error, glossary_file.GlossaryError):
                labels = {
                    'invalid_row': ('格式错误：需要两列或一行一组原文 = 译文。', 'Invalid row: expected two columns or source = translation.'),
                    'conflict': ('文件中同一原文有不同译文。', 'The file assigns different translations to the same source.'),
                    'existing_conflict': ('与现有术语冲突，请先检查并手动处理。', 'Conflicts with an existing term; resolve it manually first.'),
                    'encoding': ('请使用 UTF-8 编码。', 'Use UTF-8 encoding.'),
                    'format': ('请选择 CSV、TSV 或 TXT 文件。', 'Choose a CSV, TSV or TXT file.'),
                    'file_too_large': ('文件超过 1 MiB。', 'The file exceeds 1 MiB.'),
                    'too_many_rows': ('文件超过 5000 条。', 'The file exceeds 5,000 entries.'),
                    'text_too_large': ('合并后超过 20000 字符。', 'The merged glossary exceeds 20,000 characters.'),
                    'empty': ('文件没有可导入的术语。', 'The file contains no terms.'),
                }
                message = labels[error.code][int(english)]
                if error.line:
                    message += (f' Line {error.line}.' if english else f' 第 {error.line} 行。')
            else:
                message = 'Could not read the file.' if english else '无法读取文件。'
            offer_error(self, tr("导入术语表"), message)
            return
        if result == self.glossary.toPlainText():
            QMessageBox.information(self, tr("导入术语表"), tr("文件中的词条均已存在于现有术语表，未新增内容。"))
            return
        self.glossary.setPlainText(result)

    def place_progress(self, review: bool) -> None:
        host = self.review_status if review else self.translation_status
        if host.indexOf(self.progress_panel) < 0:
            host.addWidget(self.progress_panel)
            self.progress_panel.show()
        self.progress_bar.setAccessibleName(tr("复核进度" if review else "翻译进度"))

    def start_job(self, name: str, action: Callable, done: Callable, *, report_error: bool = True) -> None:
        if self._worker is not None:
            return
        self._close_after_job = False
        self._job_name = name
        self._on_success = done
        self._report_error = report_error
        self._worker = Job(action, self)
        self._worker.progress.connect(self.on_progress)
        self._worker.finished.connect(self.job_finished)
        if name in WORK_JOBS or name == "扫描游戏":
            self.place_progress(name in REVIEW_JOBS)
        if name in WORK_JOBS and name not in BATCH_JOBS:
            self._eta_counts = (0, 0)
            self._eta_started = monotonic()
            self.eta_display.show()
            self.refresh_eta()
            self._eta_timer.start()
        self.refresh()
        self._worker.start()

    def on_progress(self, done: int, total: int, message: str) -> None:
        if self._worker is None or self._worker.cancel.is_set():
            return
        self.progress_bar.setRange(0, max(total, 1))
        self.progress_bar.setValue(min(done, max(total, 1)))
        self._eta_counts = (done, total)
        self.refresh_eta()
        text = messages.localize(message, self.ui_language)
        self.progress_message.setText(f"{done:,} / {total:,}  ·  {text}" if total else text)

    def refresh_eta(self) -> None:
        done, total = self._eta_counts
        if not done or not total:
            self.eta_label.setText(tr("正在估算剩余时间…"))
            return
        if done >= total:
            self.eta_display.hide()
            return
        seconds = max(1, ceil((monotonic() - self._eta_started) * (total - done) / done))
        if seconds < 60:
            duration = tr("{seconds} 秒", seconds=seconds)
        elif seconds < 3600:
            duration = tr("{minutes} 分钟", minutes=ceil(seconds / 60))
        elif seconds < 86400:
            hours, minutes = divmod(seconds // 60, 60)
            duration = tr("{hours} 小时 {minutes} 分钟", hours=hours, minutes=minutes)
        else:
            days, hours = divmod(seconds // 3600, 24)
            duration = tr("{days} 天 {hours} 小时", days=days, hours=hours)
        self.eta_label.setText(tr("预计剩余 {duration}", duration=duration))

    def job_finished(self) -> None:
        worker = self._worker
        if worker is None:
            return
        name, done, report_error = self._job_name, self._on_success, self._report_error
        self._eta_timer.stop()
        self.eta_display.hide()
        self._worker = None
        self._job_name = ""
        self._on_success = None
        result, error, cancelled = worker.result, worker.error, worker.cancel.is_set()
        if name == "登录 ChatGPT" and self._subscription_wait is not None:
            self._subscription_wait.close()
            self._subscription_wait.deleteLater()
            self._subscription_wait = None
        if name in ("登录 ChatGPT", "退出 ChatGPT 登录", "切换 ChatGPT 账户", *WORK_JOBS):
            self.refresh_subscription_controls()
        worker.deleteLater()
        if self.progress_bar.maximum() == 0:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
        self.refresh(reload_memory=True)
        if self._close_after_job or self._confirming_close:
            self._deferred_job_result = lambda: self.report_job_result(name, done, report_error, result, error, cancelled)
            if self._close_after_job:
                self.close()
        else:
            self.report_job_result(name, done, report_error, result, error, cancelled)

    def report_job_result(self, name, done, report_error, result, error, cancelled) -> None:
        if error is not None:
            if cancelled:
                if name == "登录 ChatGPT":
                    text = "已取消 ChatGPT 登录。"
                elif name == "复核译文":
                    text = "已暂停。点击继续复核可处理剩余译文。"
                elif name == "翻译文本":
                    text = "已暂停。再次开始翻译即可继续处理剩余文本。"
                else:
                    self.show_progress("{name}已取消。", name=tr(name))
                    return
                self.show_progress(text)
            elif report_error:
                self.show_progress("{name}失败。", name=tr(name))
                offer_error(self, tr("{name}失败", name=tr(name)), error)
        elif done is not None:
            done(result)

    def _batch_pending_state(self, project) -> bool | None:
        if project is None:
            return False
        try:
            return bool(getattr(project, "batch_pending", lambda: False)())
        except (OSError, ValueError, sqlite3.Error) as error:
            self._record_database_error(error)
            return None

    def refresh(self, *, reload_memory: bool = False) -> None:
        busy = self._worker is not None
        matches = self.project_matches()
        project = self.project if matches else None
        entries = project.entries if project is not None else []
        if not matches:
            self._runtime_rows = []
            self._runtime_near_limit = False
            self.runtime_limit_notice.hide()
            self.render_runtime()
        if not busy:
            translated = sum(bool(entry.get("translation")) for entry in entries)
            remaining = [entry for entry in entries if not entry.get("locked") and not entry.get("translation")]
            chars = sum(len(str(entry.get("source") or "")) for entry in remaining)
            version = str(project.version) if project is not None else "—"
            self.version.setText(version)
            self.version.setToolTip(tooltip_html(version))
            self.source_count.setText(f"{len(entries):,}" if project is not None else "—")
            self.translated_count.setText(f"{translated:,}" if project is not None else "—")
            self._translated = translated
            self._pending = len(remaining)
            self.estimate.setText(tr("预计处理 {count:,} 条 · {chars:,} 个原文字符。费用以所选服务为准。", count=len(remaining), chars=chars) if project is not None else tr("扫描完成后会显示待翻译条数和原文字符数。"))
        self.runtime_summary.setText(tr("漏译记录：{count:,} 条。可在漏译收集页面读取和检查。", count=len(self._runtime_rows)))
        self.runtime_read.setEnabled(not busy and matches)
        self.runtime_collect.setEnabled(not busy)
        self.runtime_save_button.setEnabled(not busy)
        self.runtime_selection_changed()
        self.profile_hint.setText(tr("当前方案  {profile}  ·  {provider}  ·  {mode}", profile=self.profile_picker.currentText(), provider=self.primary_fields.provider.currentText(), mode=self.mode.currentText()))
        profiles = (self.primary_fields, self.secondary_fields) if self.mode.currentData() == "hybrid" else (self.primary_fields,)
        self.usage_display.setVisible(any(fields.provider.currentData() == SUBSCRIPTION and fields.subscription_state == "connected" for fields in profiles))
        self.nav_status.setText(tr("正在{name}…", name=tr(self._job_name)) if busy else tr("已载入 · {target}", target=self.project_target) if matches else tr("等待扫描游戏"))
        status = tr("检测补丁状态") if busy and self._job_name == "扫描游戏" else tr("等待扫描")
        level = "busy" if busy else "neutral"
        if matches:
            status = tr("已安装翻译补丁") if project.installed else tr("原版游戏文件")
            level = "ready" if project.installed else "neutral"
        self.patch_status.setText(status)
        self.patch_status.setProperty("level", level)
        self.patch_status.style().unpolish(self.patch_status)
        self.patch_status.style().polish(self.patch_status)
        for control in (self.folder, self.target, self.browse_button, self.detect_button):
            control.setEnabled(not busy)
        self.scan_button.setEnabled(not busy and bool(self.game_folder()) and bool(self.target_tag()))
        batch_pending = self._batch_pending_state(project) if matches and not busy else False
        batch_unknown = batch_pending is None
        batch_active = batch_pending is True
        self.runtime_clear_button.setEnabled(not busy and matches and bool(self._runtime_rows) and not batch_unknown and not batch_active)
        self.translate_button.setEnabled(not busy and matches and not batch_unknown and not batch_active and self._pending > 0)
        self.retranslate_all_button.setEnabled(not busy and matches and not batch_unknown and not batch_active and any(not entry.get("locked") for entry in entries))
        self.batch_controls.setVisible(batch_active)
        self.batch_button.setEnabled(batch_active)
        self.batch_forget_button.setEnabled(batch_active)
        if batch_active:
            try:
                review_batch = getattr(project, "batch_operation", lambda: "translate")() == "review"
            except (OSError, ValueError, sqlite3.Error) as error:
                self._record_database_error(error)
                batch_pending = None
                batch_unknown, batch_active = True, False
                self.batch_controls.hide()
            else:
                self.batch_button.setText(tr("查收 Batch 复核" if review_batch else "查收 Batch 翻译"))
                self.place_progress(review_batch)
        if not busy:
            unfinished = len(project.unfinished_ids) if matches else 0
            self.resume_control.setVisible(unfinished > 0 and not batch_unknown and not batch_active)
            self.resume_button.setToolTip(tr("上次翻译还有 {count:,} 条待处理。", count=unfinished))
            review_remaining = project.review_remaining if matches else 0
            review_ready = sum(bool(entry.get("translation")) and not entry.get("locked") for entry in entries)
            self.review_button.setText(tr("继续复核" if review_remaining else "开始复核"))
            self.review_button.setToolTip(tr("可复核 {count:,} 条已有译文。复核建议需要确认后才会应用。", count=review_remaining or review_ready))
            self._can_review = bool(review_remaining or review_ready)
            self.review_summary.setText(self.review_button.toolTip() if self._can_review else tr("等待可复核的译文。"))
        self.resume_button.setEnabled(not busy and not batch_unknown and not batch_active)
        self.review_button.setEnabled(not busy and matches and not batch_unknown and not batch_active and self._can_review)
        self.review_suggestions_button.setEnabled(not busy and matches)
        self.review_hint.setVisible(not busy and matches and self._recommend_review)
        active = busy and self._job_name in WORK_JOBS
        if active:
            self.resume_control.hide()
        self.cancel_button.setVisible(active and self._job_name not in REVIEW_JOBS)
        self.review_cancel_button.setVisible(active and self._job_name in REVIEW_JOBS)
        for control in (self.cancel_button, self.review_cancel_button):
            control.setEnabled(active and not self._worker.cancel.is_set())
        self.build_button.setEnabled(not busy and matches and self._translated > 0)
        self.install_button.setEnabled(not busy and matches and self._translated > 0)
        self.restore_button.setEnabled(not busy and matches and project.installed)
        self.stack.widget(2).setEnabled(not busy)
        for control in self.language_buttons:
            control.setEnabled(not busy)
        if not busy and (reload_memory or self._visible_entries is not entries):
            self._visible_entries = entries if matches else None
            self.memory_model.replace(list(entries))
        self.refresh_memory_controls(batch_pending=batch_pending)

    def refresh_memory_controls(self, *signal_args, batch_pending=_PENDING_UNSET) -> None:
        busy = self._worker is not None
        ready = self.project_matches() and not busy
        for item in (self.search, self.filter, self.memory_table, self.import_button, self.export_button):
            item.setEnabled(ready)
        selected = self.selected_memory_entries() if ready else []
        self.edit_button.setEnabled(ready and len(selected) == 1)
        if batch_pending is _PENDING_UNSET:
            batch_pending = self._batch_pending_state(self.project) if ready else False
        batch_unknown = batch_pending is None
        batch_active = batch_pending is True
        self.retranslate_button.setEnabled(ready and not batch_unknown and not batch_active and any(not entry.get("locked") for entry in selected))
        self.retranslate_button.setToolTip(tr("存在 Batch 任务时，请先查收或忘记本地任务，以免重复收费。") if batch_active else "")
        if busy:
            self.memory_count.setText(tr("正在{name}…", name=tr(self._job_name)))
        elif ready:
            self.memory_count.setText(tr("显示 {visible:,} / {total:,} 条 · {target}", visible=self.memory_filter.rowCount(), total=self.memory_model.rowCount(), target=self.project_target))
        else:
            self.memory_count.setText(tr("请先在翻译工作台扫描游戏。"))

    def closeEvent(self, event) -> None:
        if self._worker is not None:
            if self._close_after_job or self._confirming_close:
                event.ignore()
                return
            self._confirming_close = True
            try:
                close_when_done = confirm(self, tr("任务正在运行"), tr("当前任务结束后关闭窗口？"), tr("结束后关闭"))
            finally:
                self._confirming_close = False
            if not close_when_done:
                event.ignore()
                self.report_deferred_job_result()
                return
            if self._worker is not None:
                event.ignore()
                self._close_after_job = True
                if self._job_name in WORK_JOBS:
                    self.cancel_translation()
                elif self._job_name in ("登录 ChatGPT", "获取模型", "测试连接"):
                    self._worker.cancel.set()
                return
        if (self.has_unsaved_profiles() or self.has_unsaved_prompt_profiles() or self._runtime_collect != bool(self.settings.get("collect_runtime", False))) and not confirm(self, tr("设置有未保存的修改"), tr("继续关闭会丢弃未保存的设置、模型方案和提示词方案修改。"), tr("不保存并关闭")):
            event.ignore()
            self._close_after_job = False
            self.report_deferred_job_result()
            return
        self._deferred_job_result = None
        event.accept()

    def report_deferred_job_result(self) -> None:
        report = self._deferred_job_result
        self._deferred_job_result = None
        if report is not None:
            report()


def self_test(app: QApplication) -> int:
    original_data = backend.DATA
    try:
        from jwt.algorithms import get_default_algorithms

        assert "RS256" in get_default_algorithms(), "ChatGPT sign-in signature support unavailable."
        with tempfile.TemporaryDirectory(prefix="attorney-translator-test-") as folder:
            backend.DATA = Path(folder)
            window = Window(auto_start=False)
            window.show()
            app.processEvents()
            assert window.target_tag() == "zh-CN"
            assert not window.translate_button.isEnabled()
            assert not window.install_button.isEnabled()
            assert not window.review_button.isEnabled()
            window._eta_started = 100
            window._eta_counts = (10, 50)
            with patch(f"{__name__}.monotonic", return_value=112):
                window.refresh_eta()
            assert "48" in window.eta_label.text()
            assert window.windowTitle().endswith(f"v{APP_VERSION}")
            window.change_page(2)
            assert window.prompt.toPlainText() == engine.DEFAULT_PROMPT
            assert window.review_prompt.toPlainText() == engine.DEFAULT_REVIEW_PROMPT
            assert window.review_scope.currentData() == "single"
            assert window.review_context_depth.value() == 12
            assert window.review_context_depth.isVisible()
            set_combo(window.review_scope, "segment")
            window.review_context_depth.setValue(7)
            assert not window.context_row.isVisible()
            assert not window.concurrency.isEnabled()
            set_combo(window.mode, "context")
            window.context_depth.setValue(9)
            assert window.context_row.isVisible()
            assert "18" in window.context_note.text()
            window.parallel.setChecked(True)
            window.concurrency.setValue(4)
            assert window.concurrency.isEnabled()
            set_combo(window.primary_fields.provider, "Custom")
            window.primary_fields.model.setText("qwen4")
            parameters = ModelParameters(window.primary_fields, "Custom", "qwen4", {}, {})
            set_combo(parameters.reasoning_format, "qwen4")
            set_combo(parameters.effort, "xhigh")
            parameters.numeric["max_output_tokens"].setText("8000")
            parameters.extra.setPlainText('{"top_k": 20}')
            parameters.accept()
            assert parameters.result() == QDialog.DialogCode.Accepted, parameters.error.text()
            window.primary_fields.llm_params, window.primary_fields.llm_extra = parameters.values
            window.change_language("en")
            app.processEvents()
            assert window.nav_buttons[0].text() == "Workspace"
            assert window.prompt.toPlainText() == messages.DEFAULT_PROMPT_EN
            assert window.review_prompt.toPlainText() == messages.DEFAULT_REVIEW_PROMPT_EN
            assert window.review_scope.currentData() == "segment"
            assert window.review_context_depth.value() == 7
            assert window.parallel.isChecked() and window.concurrency.value() == 4
            assert window.context_depth.value() == 9
            assert window.primary_fields.llm_params == {
                "reasoning_format": "qwen4", "reasoning_effort": "xhigh", "max_output_tokens": 8000,
            }
            assert window.primary_fields.llm_extra == {"top_k": 20}
            window.prompt_profiles[window.prompt_profile_name]["prompt"] = engine.LEGACY_DEFAULT_PROMPT
            window.load_prompt_profile()
            assert window.prompt.toPlainText() == messages.DEFAULT_PROMPT_EN
            window.prompt.setPlainText("Preserve the edited prompt.")
            window.review_prompt.setPlainText("Preserve the edited review prompt.")
            window.primary_fields.key.setText("temporary-test-key")
            window.change_language("zh-CN")
            app.processEvents()
            assert window.nav_buttons[0].text() == "翻译工作台"
            assert window.prompt.toPlainText() == "Preserve the edited prompt."
            assert window.review_prompt.toPlainText() == "Preserve the edited review prompt."
            assert window.primary_fields.key.text() == "temporary-test-key"
            set_combo(window.mode, "hybrid")
            app.processEvents()
            assert window.secondary_card.isVisible()
            assert window.mode.findData("review") == -1
            window.profiles[window.profile_name]["mode"] = "review"
            window.load_profile()
            assert window.mode.currentData() == "context"
            window.change_page(1)
            assert window.memory_model.rowCount() == 0
            suggestions = ReviewSuggestions(window, [
                {"id": "first", "source": "Objection!", "translation": "反对", "proposed": "反对！", "reason": "Punctuation", "group": 1, "context_count": 4},
                {"id": "second", "source": "Overruled.", "translation": "驳回", "proposed": "反对无效。", "reason": "Court usage", "group": 1, "stale": True},
            ])
            suggestions.table.setCurrentIndex(suggestions.model.index(0, 0))
            suggestions.select_current_group()
            assert len(suggestions.selected()) == 2
            assert not suggestions.apply_selected.isEnabled() and suggestions.apply_all.isEnabled()
            assert "4" in suggestions.request_detail.text()
            suggestions.close()
            accounts = [{"client_id": "test-public-client", "name": "Test account", "state": "connected", "active": True}]
            with patch.object(engine, "subscription_accounts", return_value=accounts):
                original_service = window.primary_fields.values()
                set_combo(window.primary_fields.provider, SUBSCRIPTION)
                fields = window.primary_fields
                assert fields.provider.currentData() == SUBSCRIPTION and fields.model.isReadOnly()
                assert fields.key_row.isHidden() and fields.remember_row.isHidden() and fields.base_url.isHidden()
                assert fields.sign_in.isHidden() and fields.models.isEnabled()
                parameters = ModelParameters(fields, SUBSCRIPTION, "test-model", {}, {})
                assert set(parameters.option_fields) == {"reasoning_effort"} and not parameters.numeric and parameters.extra is None
                parameters.close()
                fields.load(original_service)
            found = os.environ.get("AAT_SELF_TEST_GAME") or backend.detect_game()
            if found:
                window.change_page(0)
                window.folder.setText(found)
                window.start_job(
                    "扫描游戏", lambda job: backend.Project(found, "zh-CN"),
                    lambda project: window.scanned(project, found, "zh-CN"), report_error=False,
                )
                worker = window._worker
                assert worker.wait(90_000), "扫描游戏超时。"
                app.processEvents()
                assert window.project_matches(), str(worker.error or tr("扫描后项目状态无效。"))
                assert window.memory_model.rowCount() == len(window.project.entries) > 0
                assert window.translate_button.isEnabled()
                assert not window.review_button.isEnabled()
                entry = window.project.entries[0]
                window.project.edit(entry["id"], entry["source"], False)
                window.refresh(reload_memory=True)
                assert window.review_button.isEnabled()
                window.change_page(1)
                selection = window.memory_table.selectionModel()
                for row_index in (0, 1):
                    selection.select(window.memory_filter.index(row_index, 0), QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
                assert not window.edit_button.isEnabled() and window.retranslate_button.isEnabled()
                window.change_language("en")
                assert len(window.selected_memory_entries()) == 2
                assert window.memory_model.headerData(1, Qt.Orientation.Horizontal) == "Source"
                assert window.progress_message.text().startswith("Loaded ")
                window.search.setText("_unmatched_self_test_query_")
                assert window.memory_filter.rowCount() == 0
                window.search.clear()
                assert window.memory_filter.rowCount() == window.memory_model.rowCount()
                window.set_target("ja")
                assert not window.edit_button.isEnabled()
            assert window.save_settings()
            assert backend.load_settings()["active_profile"] == window.profile_name
            assert backend.load_settings()["ui_language"] == window.ui_language
            profile = backend.load_settings()["profiles"][window.profile_name]
            assert profile["parallel"] and profile["concurrency"] == 4
            assert profile["context_depth"] == 9 and profile["llm_extra"]["top_k"] == 20
            assert profile["review_scope"] == "segment" and profile["review_context_depth"] == 7
            assert window.save_prompt_settings()
            prompt_profile = backend.load_settings()["prompt_profiles"][window.prompt_profile_name]
            assert prompt_profile["review_prompt"] == "Preserve the edited review prompt."
            window.close()
        return 0
    except Exception as error:
        if sys.stderr is not None:
            print(f"界面自检失败。{error}", file=sys.stderr)
        return 1
    finally:
        backend.DATA = original_data


def run() -> int:
    testing = "--self-test" in sys.argv
    if testing:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication([argument for argument in sys.argv if argument != "--self-test"])
    app.setApplicationName(APP_NAME)
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    if testing:
        return self_test(app)
    try:
        window = Window()
    except Exception as error:
        offer_error(None, tr("无法启动翻译工具"), error)
        return 1
    window.show()
    return app.exec()
