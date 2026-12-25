"""Windows desktop interface for Attorney Adventure Translator."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from collections.abc import Callable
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
    QTableView, QToolButton, QToolTip, QVBoxLayout, QWidget,
)

import backend
import engine
import messages
from ui_language import ENGLISH, HELP, flag_icon, help_text, set_language, tr
from version import APP_VERSION


APP_NAME = "Attorney Adventure Translator"
SUBSCRIPTION = "ChatGPT Subscription"
USAGE_URL = "https://chatgpt.com/settings/usage"
WORK_JOBS = ("翻译文本", "复核译文")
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
    def __init__(self, parent: QWidget, *, secondary: bool = False):
        super().__init__(parent)
        self.owner = parent
        self.form = form()
        self.setLayout(self.form)
        self.provider = QComboBox()
        for name in engine.LLM_PROVIDERS if secondary else engine.PROVIDERS:
            self.provider.addItem(tr("使用 ChatGPT 订阅") if name == SUBSCRIPTION else name, name)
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
        self.key_decrypt_failed = False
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
        self.refresh()

    def provider_changed(self) -> None:
        self.key.clear()
        self.model.clear()
        self.region.clear()
        self.base_url.clear()
        self.remember.setChecked(False)
        self.llm_params = {}
        self.llm_extra = {}
        self.key_decrypt_failed = False
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.show_key.setText(tr("显示"))
        self.refresh()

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
        if not isinstance(values, dict):
            values = {}
        requested_provider = str(values.get("provider", ""))
        set_combo(self.provider, requested_provider)
        invalid_provider = self.provider.findData(requested_provider) < 0
        if invalid_provider:
            self.provider.setCurrentIndex(0)
        self.key.setText("" if invalid_provider else str(values.get("api_key") or ""))
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.show_key.setText(tr("显示"))
        self.key_decrypt_failed = False if invalid_provider else bool(values.get("key_decrypt_failed"))
        self.remember.setChecked(False if invalid_provider else bool(values.get("remember")))
        self.region.setText(str(values.get("region") or ""))
        self.base_url.setText(str(values.get("base_url") or ""))
        self.model.setText(str(values.get("model") or ""))
        provider = self.provider.currentData()
        stored_params, stored_extra = values.get("llm_params"), values.get("llm_extra")
        self.llm_params = dict(stored_params) if isinstance(stored_params, dict) else {}
        self.llm_extra = dict(stored_extra) if isinstance(stored_extra, dict) else {}
        if provider != SUBSCRIPTION and provider in engine.LLM_PROVIDERS and "llm_params" not in values and "temperature" in values:
            try:
                legacy_config = {"temperature": values["temperature"]}
                legacy = engine.model_request_options(provider, self.model.text(), legacy_config)
            except (engine.TranslationError, TypeError, ValueError):
                legacy = {}
            if "temperature" in legacy:
                self.llm_params["temperature"] = legacy["temperature"]
            if "thinking" in legacy:
                self.llm_params["thinking"] = "off"
        self.refresh()

    def values(self) -> dict:
        provider = self.provider.currentData()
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

    def edit_parameters(self) -> None:
        dialog = ModelParameters(self, self.provider.currentData(), self.model.text(),
                                 self.llm_params, self.llm_extra)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.llm_params, self.llm_extra = dialog.values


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
            self.thinking = self.choices(params, "thinking", (("开启", "on"), ("关闭", "off")))
            self.option_fields["thinking"] = self.thinking
            form_row(fields, "思考开关", self.thinking)

        levels = (
            ("关闭", "none"), ("最低", "minimal"), ("低", "low"), ("中", "medium"),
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
            layout.addWidget(label(tr("支持 Qwen4 模板参数的接口可选 Qwen4 模板。思考深度可使用关闭、低、高和很高。"), "Body", wrap=True))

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
        self.settings = loaded_settings if isinstance(loaded_settings, dict) else {}
        self.ui_language = "en" if self.settings.get("ui_language") == "en" else "zh-CN"
        set_language(QApplication.instance(), self.ui_language)
        stored_profiles = self.settings.get("profiles")
        if isinstance(stored_profiles, dict):
            self.profiles = {str(name): value if isinstance(value, dict) else {}
                             for name, value in stored_profiles.items()}
        else:
            self.profiles = {}
        if not self.profiles:
            self.profiles = {"默认": {}}
        active_profile = self.settings.get("active_profile")
        self.profile_name = active_profile if isinstance(active_profile, str) and active_profile in self.profiles else next(iter(self.profiles))
        self.project = None
        self.project_folder = ""
        self.project_target = ""
        self._worker: Job | None = None
        self._job_name = ""
        self._on_success: Callable | None = None
        self._close_after_job = False
        self._visible_entries = None
        self._save_error = ""
        self._progress_state = ("等待扫描游戏。", False, {})
        self._eta_counts = (0, 0)
        self._eta_started = 0.0
        self._eta_timer = QTimer(self)
        self._eta_timer.setInterval(1000)
        self._eta_timer.timeout.connect(self.refresh_eta)
        self._recommend_review = False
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
        self.set_profile_items()
        self.load_profile()
        self.set_target(str(self.settings.get("target") or "zh-CN"))
        self.folder.setText(str(self.settings.get("game_folder") or ""))
        self.refresh()

    def change_language(self, code: str) -> None:
        if code == self.ui_language or self._worker is not None:
            return
        page = self.stack.currentIndex()
        search, state = self.search.text(), self.filter.currentData()
        selected_ids = {entry["id"] for entry in self.selected_memory_entries()}
        folder, target = self.game_folder(), self.target_tag() or self.target.currentText()
        progress = self._progress_state
        bar = self.progress_bar.maximum(), self.progress_bar.value()
        self.profiles[self.profile_name] = self.collect_profile()
        self.ui_language = code
        set_language(QApplication.instance(), code)
        old = self.takeCentralWidget()
        self._visible_entries = None
        self.initialize_interface()
        self.folder.setText(folder)
        self.set_target(target)
        self.search.setText(search)
        set_combo(self.filter, state)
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
        self.save_settings()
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
        for index, title in enumerate((tr("翻译工作台"), tr("译文库"), tr("服务与设置"))):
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
        if index != 2 and self.stack.currentIndex() == 2:
            self.save_settings()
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
        layout.addLayout(row(title, 1, self.go_settings))
        layout.addWidget(self.profile_hint)
        self.usage_display = QWidget()
        usage_layout = row(label(tr("正在使用 ChatGPT 方案"), "Body"), button(tr("管理用量"), self.open_chatgpt_usage), 1)
        usage_layout.setContentsMargins(0, 0, 0, 0)
        self.usage_display.setLayout(usage_layout)
        layout.addWidget(self.usage_display)
        self.estimate = label("", "Body", wrap=True)
        layout.addWidget(self.estimate)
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
        layout.addWidget(self.progress_bar)
        layout.addLayout(row(self.progress_message, self.eta_display))
        self.translate_button = button(tr("开始翻译"), self.translate, primary=True)
        self.resume_button = button(tr("继续上次重译"), self.resume_translation)
        self.cancel_button = button(tr("暂停翻译"), self.cancel_translation)
        self.resume_control = with_help(self.resume_button, "继续上次重译")
        layout.addLayout(row(with_help(self.translate_button, "开始翻译"), self.resume_control, self.cancel_button, 1))
        self.review_button = button(tr("开始复核"), self.review)
        self.review_suggestions_button = button(tr("查看复核建议…"), self.show_review_suggestions)
        layout.addLayout(row(with_help(self.review_button, "开始复核"), with_help(self.review_suggestions_button, "查看复核建议…"), 1))
        self.review_hint = label(tr("机器翻译初稿已保存。可切换到语言模型，复核术语、人物称谓和线索的一致性。"), "Body", wrap=True)
        self.review_hint.hide()
        layout.addWidget(self.review_hint)
        page.addWidget(translation)

        patch, layout = card(tr("游戏补丁"), tr("安装前退出游戏。安装时会备份当前版本的原始文件，供恢复使用。"))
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

    def build_settings(self) -> None:
        page = self.page(tr("服务与设置"), tr("保存常用的翻译服务、模型和术语配置，按需切换。"))
        profiles, layout = card(tr("配置方案"))
        self.profile_picker = QComboBox()
        self.profile_picker.setAccessibleName(tr("当前配置方案"))
        self.profile_picker.currentIndexChanged.connect(lambda: self.switch_profile(self.profile_picker.currentData()))
        layout.addLayout(row(with_help(self.profile_picker, "当前配置方案"),
                             button(tr("新建…"), self.new_profile), button(tr("重命名…"), self.rename_profile), button(tr("删除…"), self.delete_profile)))
        page.addWidget(profiles)

        service, layout = card(tr("翻译路径"))
        workflow = form()
        self.mode = QComboBox()
        for title, value, _ in MODES:
            self.mode.addItem(tr(title), value)
        form_row(workflow, "工作模式", self.mode)
        self.mode_hint = label("", "Body", wrap=True)
        workflow.addRow("", self.mode_hint)
        self.context_depth = self.spin(0, 30, tr(" 条"))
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
        self.mode.currentIndexChanged.connect(self.refresh_mode)
        page.addWidget(service)

        self.secondary_card, layout = card(tr("润色服务"), tr("此语言模型会收到原文、上下文和机器初译。"))
        self.secondary_fields = ServiceFields(self, secondary=True)
        layout.addWidget(self.secondary_fields)
        page.addWidget(self.secondary_card)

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
        self.review_batch_size = self.spin(1, 200, tr(" 条"))
        self.review_batch_size.setValue(100)
        form_row(review_fields, "复核每批条数", self.review_batch_size)
        self.review_context_depth = self.spin(0, 30, tr(" 条"))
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
        layout.insertLayout(0, row(with_help(title, "术语表"), 1))
        self.glossary = QPlainTextEdit()
        self.glossary.setAccessibleName(tr("术语表"))
        self.glossary.setPlaceholderText(tr("原文术语 = 统一译法"))
        self.glossary.setFixedHeight(106)
        layout.addWidget(self.glossary)
        page.addWidget(glossary)

        advanced, layout = card(tr("请求设置"))
        tuning = form()
        self.timeout = self.spin(5, 600, tr(" 秒"))
        self.retries = self.spin(0, 8, tr(" 次"))
        self.batch_size = self.spin(1, 100, tr(" 条"))
        self.concurrency = self.spin(2, 8, tr(" 路"))
        self.parallel = QCheckBox(tr("同时翻译多个批次"))
        self.parallel.toggled.connect(self.concurrency.setEnabled)
        form_row(tuning, "单次请求超时", self.timeout)
        form_row(tuning, "失败重试次数", self.retries)
        form_row(tuning, "每批文本上限", self.batch_size)
        tuning.addRow("", row(with_help(self.parallel, "同时翻译多个批次"), 1))
        form_row(tuning, "并发请求上限", self.concurrency)
        layout.addLayout(tuning)
        page.addWidget(advanced)

        self.saved_hint = label(tr("未勾选记住密钥时，密钥只用于当前会话。"), "Body", wrap=True)
        self.saved_hint.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        page.addLayout(row(button(tr("保存设置"), self.save_clicked, primary=True),
                           with_help(button(tr("打开数据文件夹"), self.open_data_folder), "打开数据文件夹"), self.saved_hint))
        page.addStretch(1)

    def spin(self, low: int, high: int, suffix: str) -> QSpinBox:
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
        profile = self.profiles.get(self.profile_name)
        if not isinstance(profile, dict):
            profile = {}
        secondary = profile.get("secondary")
        if not isinstance(secondary, dict):
            secondary = {}
        self.primary_fields.load({"provider": engine.PROVIDERS[0], **profile})
        self.secondary_fields.load({"provider": engine.LLM_PROVIDERS[0], **secondary})
        self.update_key_decrypt_hint(loading=True)
        mode = profile.get("mode")
        if not isinstance(mode, str) or mode not in ("quick", "context", "hybrid", "review"):
            mode = "quick"
        if mode == "review":
            mode = "context" if self.primary_fields.provider.currentData() in engine.LLM_PROVIDERS else "quick"
        set_combo(self.mode, mode)
        stored_prompt = profile.get("prompt", engine.DEFAULT_PROMPT)
        if not isinstance(stored_prompt, str):
            stored_prompt = engine.DEFAULT_PROMPT
        for preset in PRESETS:
            if any(stored_prompt == self.preset_text(preset, language, legacy=legacy)
                   for language in ("zh-CN", "en") for legacy in (False, True)):
                stored_prompt = self.preset_text(preset, self.ui_language)
                set_combo(self.preset, preset)
                break
        self.prompt.setPlainText(stored_prompt)
        review_default = self.default_review_prompt()
        stored_review = profile.get("review_prompt", review_default)
        if not isinstance(stored_review, str):
            stored_review = review_default
        if stored_review in (engine.DEFAULT_REVIEW_PROMPT, messages.DEFAULT_REVIEW_PROMPT_EN):
            stored_review = review_default
        self.review_prompt.setPlainText(stored_review)
        scope = profile.get("review_scope")
        set_combo(self.review_scope, scope if isinstance(scope, str) and scope in ("single", "segment") else "single")
        self.review_batch_size.setValue(bounded_int(profile, "review_batch_size", 100, 1, 200))
        self.review_context_depth.setValue(bounded_int(profile, "review_context_depth", 12, 0, 30))
        self.refresh_review_scope()
        glossary = profile.get("glossary")
        self.glossary.setPlainText(glossary if isinstance(glossary, str) else "")
        self.timeout.setValue(bounded_int(profile, "timeout", 60, 5, 600))
        self.retries.setValue(bounded_int(profile, "retries", 2, 0, 8))
        self.batch_size.setValue(bounded_int(profile, "batch_size", 20, 1, 100))
        self.concurrency.setValue(bounded_int(profile, "concurrency", 2, 2, 8))
        self.parallel.setChecked(bool(profile.get("parallel", False)))
        self.concurrency.setEnabled(self.parallel.isChecked())
        self.context_depth.setValue(bounded_int(profile, "context_depth", 4, 0, 30))
        self.refresh_context_depth()
        self.refresh_mode()

    def update_key_decrypt_hint(self, *, loading: bool = False) -> bool:
        failed = any(fields.key_decrypt_failed and not fields.key.text().strip()
                     for fields in (self.primary_fields, self.secondary_fields))
        if failed:
            self.saved_hint.setText(messages.localize("Windows 无法处理已保存的凭证。请重新输入。", self.ui_language))
        elif loading:
            self.saved_hint.setText(tr("未勾选记住密钥时，密钥只用于当前会话。"))
        return failed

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
        segment = self.review_scope.currentData() == "segment"
        if hasattr(self, "review_batch_size"):
            self.review_batch_size.setEnabled(segment)
        if segment:
            text = "每次请求复核同一段落或界面中的多条译文，并附上指定范围内的前后原文。"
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
        primary = self.primary_fields.values()
        secondary = self.secondary_fields.values()
        if self.primary_fields.key_decrypt_failed and not primary["api_key"]:
            primary["key_decrypt_failed"] = True
        if self.secondary_fields.key_decrypt_failed and not secondary["api_key"]:
            secondary["key_decrypt_failed"] = True
        return {
            **primary, "mode": self.mode.currentData(),
            "prompt": self.prompt.toPlainText(), "glossary": self.glossary.toPlainText(),
            "timeout": self.timeout.value(), "retries": self.retries.value(),
            "batch_size": self.batch_size.value(), "concurrency": self.concurrency.value(),
            "parallel": self.parallel.isChecked(), "context_depth": self.context_depth.value(),
            "review_scope": self.review_scope.currentData(), "review_batch_size": self.review_batch_size.value(),
            "review_context_depth": self.review_context_depth.value(),
            "review_prompt": self.review_prompt.toPlainText(),
            "secondary": secondary,
        }

    def save_settings(self) -> bool:
        profile = self.collect_profile()
        previous = self.profiles.get(self.profile_name)
        if isinstance(previous, dict):
            for target, old in ((profile, previous), (profile.get("secondary"), previous.get("secondary"))):
                if not (isinstance(target, dict) and isinstance(old, dict)
                        and target.get("key_decrypt_failed") and target.get("remember")
                        and not target.get("api_key")):
                    continue
                protected = old.get("protected_key")
                if protected is not None and protected != "":
                    target["protected_key"] = protected
        self.profiles[self.profile_name] = profile
        self.settings.update({
            "profiles": self.profiles, "active_profile": self.profile_name,
            "game_folder": self.game_folder(), "target": self.target_tag() or self.settings.get("target", "zh-CN"),
            "ui_language": self.ui_language,
        })
        try:
            backend.save_settings(self.settings)
        except Exception as error:
            self._save_error = str(error)
            self.saved_hint.setText(tr("保存设置失败。{error}", error=messages.localize(str(error), self.ui_language)))
            return False
        self._save_error = ""
        for fields in (self.primary_fields, self.secondary_fields):
            if fields.key.text().strip() or not fields.remember.isChecked():
                fields.key_decrypt_failed = False
        if not self.update_key_decrypt_hint():
            self.saved_hint.setText(tr("已保存。未勾选记住密钥时，密钥只用于当前会话。"))
        return True

    def save_clicked(self) -> None:
        if not self.save_settings():
            offer_error(self, tr("保存设置失败"), self._save_error)
        self.refresh()

    def switch_profile(self, name: str) -> None:
        if not name or name == self.profile_name:
            return
        self.profiles[self.profile_name] = self.collect_profile()
        self.profile_name = name
        self.load_profile()
        self.save_settings()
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
            self.profiles[name] = {}
            self.set_profile_items()
            set_combo(self.profile_picker, name)

    def rename_profile(self) -> None:
        if name := self.profile_input(tr("重命名配置方案"), self.profile_name):
            old_name = self.profile_name
            old_profile = self.profiles.get(old_name)
            old_profile = old_profile if isinstance(old_profile, dict) else {}
            disk_profile = {}
            try:
                stored = json.loads((backend.DATA / "config.json").read_text(encoding="utf-8-sig"))
                profiles = stored.get("profiles") if isinstance(stored, dict) else None
                if isinstance(profiles, dict) and isinstance(profiles.get(old_name), dict):
                    disk_profile = profiles[old_name]
            except (OSError, ValueError):
                pass
            self.profiles.pop(old_name)
            self.profile_name = name
            profile = self.collect_profile()
            for target, old, disk in (
                (profile, old_profile, disk_profile),
                (profile.get("secondary"), old_profile.get("secondary"), disk_profile.get("secondary")),
            ):
                if not isinstance(target, dict):
                    continue
                old = old if isinstance(old, dict) else {}
                disk = disk if isinstance(disk, dict) else {}
                if not (target.get("key_decrypt_failed") and target.get("remember")
                        and not target.get("api_key")):
                    continue
                protected = old.get("protected_key") if old.get("provider") == target.get("provider") else None
                if (protected is None or protected == "") and disk.get("provider") == target.get("provider"):
                    protected = disk.get("protected_key")
                if protected is not None and protected != "":
                    target["protected_key"] = protected
            self.profiles[name] = profile
            self.set_profile_items()
            self.save_settings()
            self.refresh()

    def delete_profile(self) -> None:
        name = self.profile_picker.currentText()
        if not confirm(self, tr("删除配置方案"), tr("删除「{name}」及其中保存的设置？", name=name), tr("删除方案")):
            return
        self.profiles.pop(self.profile_name)
        if not self.profiles:
            self.profiles["默认"] = {}
        self.profile_name = next(iter(self.profiles))
        self.set_profile_items()
        self.load_profile()
        self.save_settings()
        self.refresh()

    def apply_preset(self) -> None:
        self.prompt.setPlainText(self.preset_text(self.preset.currentData(), self.ui_language))

    def preset_text(self, preset: str, code: str, *, legacy: bool = False) -> str:
        if code == "en":
            prompt = messages.LEGACY_DEFAULT_PROMPT_EN if legacy else messages.DEFAULT_PROMPT_EN
            return prompt + ENGLISH.get(PRESETS[preset], PRESETS[preset])
        prompt = engine.LEGACY_DEFAULT_PROMPT if legacy else engine.DEFAULT_PROMPT
        return prompt + PRESETS[preset]

    def reset_prompt(self) -> None:
        if confirm(self, tr("恢复默认提示词"), tr("使用默认内容替换当前提示词？"), tr("恢复默认")):
            self.prompt.setPlainText(self.preset_text("默认", self.ui_language))

    def default_review_prompt(self) -> str:
        return messages.DEFAULT_REVIEW_PROMPT_EN if self.ui_language == "en" else engine.DEFAULT_REVIEW_PROMPT

    def reset_review_prompt(self) -> None:
        if confirm(self, tr("恢复默认复核提示词"), tr("使用默认内容替换当前提示词？"), tr("恢复默认")):
            self.review_prompt.setPlainText(self.default_review_prompt())

    def check_service(self, fields: ServiceFields, *, models: bool) -> None:
        self.save_settings()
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
            self.save_settings()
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
            self.save_settings()

    def pick_model(self, fields: ServiceFields, names: list[str]) -> None:
        if not names:
            offer_error(self, tr("没有可选模型"), tr("服务返回的模型列表为空。可以在模型框中直接填写模型名。"))
            return
        current = names.index(fields.model.text()) if fields.model.text() in names else 0
        model, accepted = QInputDialog.getItem(self, tr("选择模型"), tr("选择此配置使用的模型"), names, current, False)
        if accepted:
            fields.model.setText(model)
            self.save_settings()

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
        self._recommend_review = False
        self.save_settings()
        self.show_progress("已载入 {count:,} 条文本。", count=len(project.entries))
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.refresh(reload_memory=True)

    def selection_changed(self) -> None:
        if not hasattr(self, "translate_button") or not hasattr(self, "profile_picker"):
            return
        if self.project is not None and not self.project_matches():
            self.show_progress("目录或目标语言已更改，请重新扫描。")
        self.refresh()

    def project_matches(self) -> bool:
        return self.project is not None and self.game_folder() == self.project_folder and self.target_tag() == self.project_target

    def translate(self) -> None:
        self.start_translation()

    def resume_translation(self) -> None:
        if self.project_matches():
            self.start_translation(only_ids=set(self.project.unfinished_ids), resume=True)

    def retranslate_selected(self) -> None:
        ids = {entry["id"] for entry in self.selected_memory_entries() if not entry.get("locked")}
        if not ids:
            return
        message = tr("重译所选的 {count:,} 条未锁定文本？已有译文可能被替换，并产生服务费用。", count=len(ids))
        if confirm(self, tr("重译选中条目"), message, tr("开始重译")):
            self.start_translation(only_ids=ids)

    def start_translation(self, *, only_ids: set[str] | None = None, resume: bool = False) -> None:
        if self._worker is not None or not self.project_matches() or (only_ids is not None and not only_ids):
            return
        config = self.collect_profile()
        mode = config["mode"]
        provider = config["provider"]
        llm = provider in engine.LLM_PROVIDERS
        if (mode == "context" and not llm) or (mode == "hybrid" and llm):
            message = tr("请为此模式选择语言模型服务。") if mode != "hybrid" else tr("请为初译选择机器翻译服务，然后配置润色模型。")
            self.change_page(2)
            offer_error(self, tr("请调整翻译路径"), message)
            return
        services = [config, config["secondary"]] if mode == "hybrid" else [config]
        if not self.validate_services(services):
            return
        if only_ids is not None:
            config["only_ids"] = only_ids
        if resume:
            config["resume_retranslation"] = True
        project = self.project
        self.change_page(0)
        self.save_settings()
        self.progress_bar.setRange(0, 0)
        self.show_progress("准备翻译…")
        machine_first_pass = only_ids is None and mode == "quick" and not llm
        self.start_job(
            "翻译文本", lambda job: project.translate(config, only_ids is not None, job.cancel, job.progress.emit),
            lambda summary: self.translation_complete(str(summary), machine_first_pass),
        )

    def translation_complete(self, summary: str, machine_first_pass: bool) -> None:
        self.show_progress(summary, backend_text=True)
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
        config = self.collect_profile()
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
        self.save_settings()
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
            text = "正在暂停。已保存的建议可随时查看，剩余条目可继续复核。" if self._job_name == "复核译文" else "正在暂停。已保存的译文可在下次翻译时继续使用。"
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
        self.start_job("导出翻译补丁", lambda job: project.build(path), lambda count: self.show_progress("已导出 {count:,} 条译文。文件位于 {path}", count=count, path=path))

    def install(self) -> None:
        project = self.project
        if not confirm(self, tr("安装翻译补丁"), tr("关闭游戏后再继续。将在以下目录安装 {target} 翻译，并保留当前版本的原始文件供恢复。\n\n{folder}", target=self.project_target, folder=self.project_folder), tr("安装补丁")):
            return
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
        if path and confirm(self, tr("导入译文库"), tr("导入会更新匹配的未锁定译文。锁定的译文会保留。"), tr("导入")):
            self.start_job("导入译文库", lambda job: project.import_memory(path), lambda count: self.memory_notice(tr("已导入 {count:,} 条译文。", count=count)))

    def export_memory(self) -> None:
        project = self.project
        path, _ = QFileDialog.getSaveFileName(self, tr("导出译文库"), tr("译文库-{target}.json", target=self.project_target), tr("译文库 (*.json)"), options=QFileDialog.Option.DontUseNativeDialog)
        if path:
            if Path(path).suffix.lower() != ".json":
                path += ".json"
            self.start_job("导出译文库", lambda job: project.export_memory(path), lambda _: self.memory_notice(tr("已导出至 {path}", path=path)))

    def show_progress(self, message: str, *, backend_text: bool = False, **values) -> None:
        self._progress_state = (message, backend_text, values)
        display = messages.localize(message, self.ui_language) if backend_text else tr(message, **values)
        self.progress_message.setText(display)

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
        if name in WORK_JOBS:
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
        if self._close_after_job:
            self.close()
            return
        if error is not None:
            if cancelled:
                if name == "登录 ChatGPT":
                    text = "已取消 ChatGPT 登录。"
                else:
                    text = "已暂停。点击继续复核可处理剩余译文。" if name == "复核译文" else "已暂停。再次开始翻译即可继续处理剩余文本。"
                self.show_progress(text)
            elif report_error:
                self.show_progress("{name}失败。", name=tr(name))
                offer_error(self, tr("{name}失败", name=tr(name)), error)
        elif done is not None:
            done(result)

    def refresh(self, *, reload_memory: bool = False) -> None:
        busy = self._worker is not None
        matches = self.project_matches()
        project = self.project if matches else None
        entries = project.entries if project is not None else []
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
        self.translate_button.setEnabled(not busy and matches and self._pending > 0)
        if not busy:
            remaining_force = len(project.unfinished_ids) if matches else 0
            self.resume_control.setVisible(remaining_force > 0)
            self.resume_button.setToolTip(tr("上次强制重译还有 {count:,} 条待处理。", count=remaining_force))
            review_remaining = project.review_remaining if matches else 0
            review_ready = sum(bool(entry.get("translation")) and not entry.get("locked") for entry in entries)
            self.review_button.setText(tr("继续复核" if review_remaining else "开始复核"))
            self.review_button.setToolTip(tr("可复核 {count:,} 条已有译文。复核建议需要确认后才会应用。", count=review_remaining or review_ready))
            self._can_review = bool(review_remaining or review_ready)
        self.resume_button.setEnabled(not busy)
        self.review_button.setEnabled(not busy and matches and self._can_review)
        self.review_suggestions_button.setEnabled(not busy and matches)
        self.review_hint.setVisible(not busy and matches and self._recommend_review)
        self.cancel_button.setText(tr("暂停复核" if self._job_name == "复核译文" else "暂停翻译"))
        self.cancel_button.setEnabled(busy and self._job_name in WORK_JOBS and not self._worker.cancel.is_set())
        self.build_button.setEnabled(not busy and matches and self._translated > 0)
        self.install_button.setEnabled(not busy and matches and self._translated > 0)
        self.restore_button.setEnabled(not busy and matches and project.installed)
        self.stack.widget(2).setEnabled(not busy)
        for control in self.language_buttons:
            control.setEnabled(not busy)
        if not busy and (reload_memory or self._visible_entries is not entries):
            self._visible_entries = entries if matches else None
            self.memory_model.replace(list(entries))
        self.refresh_memory_controls()

    def refresh_memory_controls(self) -> None:
        busy = self._worker is not None
        ready = self.project_matches() and not busy
        for item in (self.search, self.filter, self.memory_table, self.import_button, self.export_button):
            item.setEnabled(ready)
        selected = self.selected_memory_entries() if ready else []
        self.edit_button.setEnabled(ready and len(selected) == 1)
        self.retranslate_button.setEnabled(ready and any(not entry.get("locked") for entry in selected))
        if busy:
            self.memory_count.setText(tr("正在{name}…", name=tr(self._job_name)))
        elif ready:
            self.memory_count.setText(tr("显示 {visible:,} / {total:,} 条 · {target}", visible=self.memory_filter.rowCount(), total=self.memory_model.rowCount(), target=self.project_target))
        else:
            self.memory_count.setText(tr("请先在翻译工作台扫描游戏。"))

    def closeEvent(self, event) -> None:
        if self._worker is not None:
            event.ignore()
            if self._close_after_job:
                return
            if not confirm(self, tr("任务正在运行"), tr("当前任务结束后关闭窗口？"), tr("结束后关闭")):
                return
            if self._worker is not None:
                self._close_after_job = True
                self._worker.cancel.set()
                if self._job_name in WORK_JOBS:
                    self.cancel_translation()
                return
            # The job finished while the modal confirmation was open.
        if not self.save_settings() and not confirm(self, tr("保存设置失败"), tr("{error}\n\n关闭窗口会丢失未保存的设置。", error=messages.localize(self._save_error, self.ui_language)), tr("关闭窗口")):
            event.ignore()
            self._close_after_job = False
            return
        event.accept()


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
            assert window.review_batch_size.value() == 100
            assert not window.review_batch_size.isEnabled()
            assert window.review_context_depth.value() == 12
            assert window.review_context_depth.isVisible()
            set_combo(window.review_scope, "segment")
            assert window.review_batch_size.isEnabled()
            window.review_batch_size.setValue(37)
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
            assert window.review_batch_size.value() == 37 and window.review_batch_size.isEnabled()
            assert window.review_context_depth.value() == 7
            assert window.parallel.isChecked() and window.concurrency.value() == 4
            assert window.context_depth.value() == 9
            assert window.primary_fields.llm_params == {
                "reasoning_format": "qwen4", "reasoning_effort": "xhigh", "max_output_tokens": 8000,
            }
            assert window.primary_fields.llm_extra == {"top_k": 20}
            window.profiles[window.profile_name]["prompt"] = engine.LEGACY_DEFAULT_PROMPT
            window.load_profile()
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
            found = backend.detect_game()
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
            assert profile["review_batch_size"] == 37
            assert profile["review_prompt"] == "Preserve the edited review prompt."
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
