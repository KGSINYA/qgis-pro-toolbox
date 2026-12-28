# -*- coding: utf-8 -*-
"""Compact current-layer context suggestion bar."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMenu, QSizePolicy, QToolButton,
)

from i18n import tr


class ContextBar(QFrame):
    """Shows the active layer and a compact menu of suggested actions."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._full_label = tr("💡 未选中图层", "💡 No active layer")
        self._compact = False
        self.setObjectName("proToolboxContextBar")
        self.setStyleSheet(
            "QFrame#proToolboxContextBar { background:#F8FAFC; border:1px solid #CBD5E1; border-radius:4px; }"
            "QLabel { border:none; color:#334155; font-size:12px; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 3, 8, 3)
        layout.setSpacing(6)

        self.lbl = QLabel(tr("💡 未选中图层", "💡 No active layer"))
        self.lbl.setTextFormat(Qt.PlainText)
        self.lbl.setMinimumWidth(0)
        self.lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl.setToolTip(self._full_label)
        layout.addWidget(self.lbl, 1)

        self.btn = QToolButton()
        self.btn.setText(tr("现在可以做什么", "What can I do?"))
        self.btn.setPopupMode(QToolButton.InstantPopup)
        self.btn.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.btn.setStyleSheet(
            "QToolButton { border:1px solid #93C5FD; border-radius:3px; padding:2px 8px;"
            " color:#1D4ED8; background:#FFFFFF; font-size:11px; }"
            "QToolButton:hover { background:#DBEAFE; }"
            "QToolButton:disabled { color:#94A3B8; border-color:#CBD5E1; background:#F1F5F9; }"
        )
        self.menu = QMenu(self)
        self.btn.setMenu(self.menu)
        layout.addWidget(self.btn, 0)

    def update_suggestions(self, label_text, suggestions):
        self._full_label = str(label_text or "")
        self._refresh_elided_label()
        self.menu.clear()
        valid = [item for item in (suggestions or []) if isinstance(item, dict) and item.get("title")]
        if not valid:
            placeholder = self.menu.addAction(
                tr("暂无针对当前图层的快捷动作", "No layer-specific actions yet")
            )
            placeholder.setEnabled(False)
        else:
            for item in valid:
                action = self.menu.addAction(str(item.get("title")))
                callback = item.get("callback")
                if callable(callback):
                    action.triggered.connect(lambda _checked=False, fn=callback: fn())
                else:
                    action.setEnabled(False)
        self.btn.setEnabled(bool(valid))

    def set_compact(self, compact):
        self._compact = bool(compact)
        self.btn.setText(tr("可以做什么", "Actions") if self._compact else tr("现在可以做什么", "What can I do?"))
        self._refresh_elided_label()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh_elided_label()

    def _refresh_elided_label(self):
        if not hasattr(self, "lbl"):
            return
        try:
            metrics = self.lbl.fontMetrics()
            button_width = self.btn.sizeHint().width() if self.btn is not None else 0
            available = max(40, self.width() - button_width - 30)
            self.lbl.setText(metrics.elidedText(self._full_label, Qt.ElideMiddle, available))
        except Exception:
            self.lbl.setText(self._full_label)
        self.lbl.setToolTip(self._full_label)
