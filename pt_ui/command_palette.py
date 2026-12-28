# -*- coding: utf-8 -*-
"""Global command palette dialog and safe button-location indexer."""

import os
import re

from qgis.PyQt.QtCore import QEvent, QTimer, Qt
from qgis.PyQt.QtGui import QKeySequence
from qgis.PyQt.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QShortcut,
    QToolButton, QVBoxLayout,
)
from qgis.core import Qgis

from i18n import tr
from safe_log import log_ignored

try:
    from ..pt_core.commands import rank_commands
except ImportError:
    from pt_core.commands import rank_commands


_SKIP_BUTTON_TEXTS = {
    "...", "浏览", "浏览...", "取消", "关闭", "重置", "确定", "应用",
    "帮助", "关于", "Browse", "Browse...", "Cancel", "Close", "Reset",
    "OK", "Apply", "Help", "About",
}


def _clean_button_text(text):
    text = str(text or "").replace("&", "").strip()
    return re.sub(r"^[^\w\u4e00-\u9fff]+", "", text).strip()


def collect_locate_commands(plugin):
    """Index UI buttons as locate-only commands.

    Entering one switches to its module tab and focuses the button. It never
    clicks the button automatically, so existing modules do not need every
    UI action to be safe for blind execution.
    """
    out = []
    tabs = getattr(plugin, "tabs", None)
    if tabs is None:
        return out
    for idx, rel_id in enumerate(getattr(plugin, "loaded_rel_ids", [])):
        tab_widget = tabs.widget(idx)
        addon = plugin.loaded_addons[idx] if idx < len(plugin.loaded_addons) else None
        if tab_widget is None or addon is None:
            continue
        mod_title = str(getattr(addon, "title", rel_id))
        buttons = []
        try:
            buttons.extend(tab_widget.findChildren(QPushButton))
            buttons.extend(tab_widget.findChildren(QToolButton))
        except RuntimeError:
            continue
        seen_ids = set()
        for btn_idx, btn in enumerate(buttons):
            try:
                if not btn.isEnabled():
                    continue
                clean = _clean_button_text(btn.text())
            except RuntimeError:
                continue
            if len(clean) < 2 or clean in _SKIP_BUTTON_TEXTS:
                continue
            obj_name = ""
            try:
                obj_name = btn.objectName().strip()
            except RuntimeError:
                pass
            if obj_name:
                suffix = re.sub(r"[^A-Za-z0-9_.-]+", "_", obj_name)
            else:
                suffix = f"idx{btn_idx}"
            cid = f"btn:{rel_id}:{suffix}"
            if cid in seen_ids:
                continue
            seen_ids.add(cid)

            def _locate(r=rel_id, b=btn, text=clean):
                plugin.activate_module_by_rel_id(r)
                try:
                    b.setFocus(Qt.OtherFocusReason)
                except RuntimeError:
                    log_ignored(f"command_palette:locate:{r}", RuntimeError("button deleted"))
                try:
                    plugin.iface.messageBar().pushMessage(
                        tr("已定位按钮", "Button Located"),
                        tr(
                            f"已定位到“{text}”，请确认后手动点击。",
                            f"Located “{text}” — review and click it manually.",
                        ),
                        level=Qgis.Info,
                        duration=3,
                    )
                except Exception as exc:
                    log_ignored("command_palette:locate:message", exc)

            out.append({
                "id": cid,
                "title": clean,
                "subtitle": tr(f"定位到按钮 · {mod_title}", f"Locate button · {mod_title}"),
                "keywords": [clean, mod_title, rel_id, os.path.basename(rel_id)],
                "icon": "🎯",
                "priority": 40,
                "kind": "locate",
                "callback": _locate,
            })
    return out


class CommandPaletteDialog(QDialog):
    """Global searchable command palette (default shortcut: Ctrl+K)."""

    def __init__(self, plugin, parent=None):
        anchor = parent or plugin.dock_widget or plugin.iface.mainWindow()
        super().__init__(anchor)
        self.plugin = plugin
        self._items = []
        self._executing = False
        self._app_filter_installed = False
        self.setWindowTitle(tr("命令面板", "Command Palette"))
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setModal(False)
        self.resize(640, 460)
        self._build_ui()
        self._items = plugin.collect_all_commands()
        self._refresh("")

    def _build_ui(self):
        self.setStyleSheet(
            "QDialog { background:#FFFFFF; border:1px solid #94A3B8; border-radius:6px; }"
            "QFrame#paletteHeader { border-bottom:1px solid #E2E8F0; }"
            "QLineEdit { font-size:14px; padding:9px 12px; border:none; background:transparent; }"
            "QToolButton#paletteClose { border:none; padding:6px 10px; font-size:14px;"
            " color:#64748B; }"
            "QToolButton#paletteClose:hover { background:#FEE2E2; color:#B91C1C; }"
            "QListWidget { border:none; font-size:13px; padding:4px; }"
            "QListWidget::item { padding:7px 9px; border-radius:4px; }"
            "QListWidget::item:hover { background:#EFF6FF; }"
            "QListWidget::item:selected { background:#DBEAFE; color:#1E3A8A; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 6)
        layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("paletteHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(0)

        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText(tr(
            "🔍 搜索模块、动作、设置或拼音首字母（如 qhb、zj、存档路径）...",
            "🔍 Search modules, actions, settings or pinyin initials (e.g. qhb, zj)...",
        ))
        self.input_box.textChanged.connect(self._refresh)
        self.input_box.installEventFilter(self)
        header_layout.addWidget(self.input_box, 1)

        self.close_btn = QToolButton()
        self.close_btn.setObjectName("paletteClose")
        self.close_btn.setText("✕")
        self.close_btn.setToolTip(tr("关闭命令面板 (Esc)", "Close Command Palette (Esc)"))
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.clicked.connect(self.reject)
        header_layout.addWidget(self.close_btn, 0)
        layout.addWidget(header)

        self.list_widget = QListWidget()
        self.list_widget.itemClicked.connect(self._execute_current)
        self.list_widget.itemActivated.connect(self._execute_current)
        layout.addWidget(self.list_widget, 1)

        self.footer_label = QLabel(tr(
            "  ↑/↓ 选择  •  Enter 打开  •  鼠标单击结果执行  •  Ctrl+P 固定/取消固定  •  点击外部或 Esc 关闭",
            "  ↑/↓ Navigate  •  Enter Run  •  Click item to run  •  Ctrl+P Pin/Unpin  •  Click outside or Esc to close",
        ))
        self.footer_label.setStyleSheet("color:#64748B; font-size:11px; padding:4px 10px;")
        self.footer_label.setWordWrap(True)
        layout.addWidget(self.footer_label)

        QShortcut(QKeySequence("Ctrl+P"), self, activated=self._toggle_pin_current)
        QShortcut(QKeySequence("Esc"), self, activated=self.reject)

    def showEvent(self, event):
        super().showEvent(event)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
            self._app_filter_installed = True
        QTimer.singleShot(0, self.input_box.setFocus)

    def hideEvent(self, event):
        self._remove_app_filter()
        super().hideEvent(event)

    def closeEvent(self, event):
        self._remove_app_filter()
        super().closeEvent(event)

    def _remove_app_filter(self):
        if not self._app_filter_installed:
            return
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        self._app_filter_installed = False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)

    def eventFilter(self, obj, event):
        if self.isVisible() and event.type() == QEvent.MouseButtonPress:
            try:
                global_pos = event.globalPos()
            except Exception:
                global_pos = None
            if global_pos is not None and not self.frameGeometry().contains(global_pos):
                self.close()
                return False
        if obj is self and event.type() == QEvent.WindowDeactivate and self.isVisible():
            QTimer.singleShot(0, self._close_if_inactive)
        if obj is self.input_box and event.type() == QEvent.KeyPress:
            key = event.key()
            if key in (Qt.Key_Down, Qt.Key_Up) and self.list_widget.count() > 0:
                row = self.list_widget.currentRow()
                delta = 1 if key == Qt.Key_Down else -1
                self.list_widget.setCurrentRow((row + delta) % self.list_widget.count())
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                self._execute_current()
                return True
        return super().eventFilter(obj, event)

    def _close_if_inactive(self):
        if self.isVisible() and not self.isActiveWindow():
            self.close()

    def _refresh(self, text=""):
        meta = self.plugin.config.get("command_palette")
        if not isinstance(meta, dict):
            meta = {}
        pinned = meta.get("pinned") if isinstance(meta.get("pinned"), list) else []
        recent = meta.get("recent") if isinstance(meta.get("recent"), list) else []
        counts = meta.get("counts") if isinstance(meta.get("counts"), dict) else {}

        ranked = rank_commands(self._items, text, pinned=pinned, recent=recent, counts=counts, limit=60)
        self.list_widget.clear()
        if not ranked:
            placeholder = QListWidgetItem(tr("（没有匹配项）", "(No matches)"))
            placeholder.setFlags(Qt.NoItemFlags)
            self.list_widget.addItem(placeholder)
            return
        pinned_set = set(pinned)
        for item in ranked:
            cid = item["id"]
            prefix = "📌 " if cid in pinned_set else (item.get("icon", "▸") + " ")
            subtitle = item.get("subtitle") or ""
            display = f"{prefix}{item['title']}" + (f"   —   {subtitle}" if subtitle else "")
            list_item = QListWidgetItem(display)
            list_item.setData(Qt.UserRole, item)
            self.list_widget.addItem(list_item)
        self.list_widget.setCurrentRow(0)

    def _toggle_pin_current(self):
        current = self.list_widget.currentItem()
        item = current.data(Qt.UserRole) if current is not None else None
        if not isinstance(item, dict) or not item.get("id"):
            return
        toggle_pin = getattr(self.plugin, "toggle_command_pin", None)
        if callable(toggle_pin):
            toggle_pin(item["id"])
        self._refresh(self.input_box.text())

    def _execute_current(self, *_args):
        if self._executing:
            return
        current = self.list_widget.currentItem()
        item = current.data(Qt.UserRole) if current is not None else None
        if not isinstance(item, dict):
            return
        self._executing = True
        record = getattr(self.plugin, "record_command_usage", None)
        if callable(record):
            record(item["id"])
        self.accept()
        callback = item.get("callback")
        if not callable(callback):
            return
        try:
            callback()
        except RuntimeError as exc:
            log_ignored("command_palette:callback:deleted", exc)
        except Exception as exc:
            log_ignored("command_palette:callback", exc)
            QMessageBox.warning(
                self.plugin.dock_widget or self.plugin.iface.mainWindow(),
                tr("执行失败", "Action Failed"),
                str(exc),
            )
