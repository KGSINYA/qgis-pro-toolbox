# -*- coding: utf-8 -*-
"""Shortcut discovery, conflict detection and the settings dialog."""
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QKeySequence
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QAction, QDialog, QHBoxLayout, QHeaderView, QLabel,
    QKeySequenceEdit, QMessageBox, QPushButton, QShortcut, QTableWidget,
    QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)
from qgis.core import Qgis, QgsSettings
from i18n import tr
from safe_log import log_ignored

try:
    from ..pt_core.constants import (
        DEFAULT_PALETTE_SHORTCUT, DEFAULT_PLUGIN_SHORTCUT,
        PLUGIN_PALETTE_ID, PLUGIN_SHORTCUT_ID,
    )
except ImportError:
    from pt_core.constants import (
        DEFAULT_PALETTE_SHORTCUT, DEFAULT_PLUGIN_SHORTCUT,
        PLUGIN_PALETTE_ID, PLUGIN_SHORTCUT_ID,
    )

def _portable_key(text):
    """Normalise a key sequence string so two spellings compare equal."""
    sequence = QKeySequence.fromString(str(text or ""), QKeySequence.PortableText)
    return sequence.toString(QKeySequence.PortableText)


def collect_qgis_shortcuts(main_window, exclude_actions=None):
    """Return ``{portable_key: label}`` for QGIS actions and configured shortcuts.

    ``exclude_actions`` lets the caller skip the plugin's own actions (and any
    actions owned by addon widgets) so they are not reported as QGIS conflicts.
    """
    excluded = {id(action) for action in (exclude_actions or ()) if action is not None}
    mapping = {}
    try:
        for action in main_window.findChildren(QAction):
            if id(action) in excluded:
                continue
            sequences = action.shortcuts() or [action.shortcut()]
            for sequence in sequences:
                if sequence.isEmpty():
                    continue
                key = sequence.toString(QKeySequence.PortableText)
                if not key or key in mapping:
                    continue
                label = action.text().replace("&&", "&").replace("&", "").strip()
                mapping[key] = label or action.objectName() or "QGIS"
    except Exception as exc:
        log_ignored("pt_ui/shortcut_settings.py:collect_qgis_shortcuts", exc)
    try:
        settings = QgsSettings()
        for key in settings.allKeys():
            if not key.startswith("shortcuts/"):
                continue
            raw = settings.value(key, "")
            if not raw:
                continue
            portable = _portable_key(raw)
            if portable and portable not in mapping:
                mapping[portable] = key.split("/", 1)[-1].replace("_", " ")
    except Exception as exc:
        log_ignored("pt_ui/shortcut_settings.py:qgis_shortcut_settings", exc)
    return mapping


def _shortcut_context_label(context):
    if context == Qt.ApplicationShortcut:
        return tr("全局", "Global")
    if context == Qt.WindowShortcut:
        return tr("窗口", "Window")
    if context == Qt.WidgetShortcut:
        return tr("控件", "Widget")
    return tr("子控件", "Widget+Children")


class ShortcutSettingsDialog(QDialog):
    """List, rebind and conflict-check every shortcut registered by modules."""

    def __init__(self, plugin):
        super().__init__(plugin.dock_widget)
        self.plugin = plugin
        self.setWindowTitle(tr("⌨️ 快捷键设置", "⌨️ Shortcut Settings"))
        self.resize(900, 620)
        self._rows = []
        self._qgis_shortcuts = {}
        self._reset_all = False
        self._build_ui()
        self._reload_rows()

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        tip = QLabel(
            tr(
                "<b>快捷键设置</b><br>"
                "• 下表列出当前已加载模块注册的快捷键；点击“快捷键”列后直接按新的组合键即可修改。<br>"
                "• <b style='color:#C62828'>红色</b>表示与 QGIS 自带功能冲突，<b style='color:#F57C00'>橙色</b>表示与其它快捷键重复。<br>"
                "• 点击快捷键右侧的 <b>✕</b> 可清空并禁用该快捷键；点击“保存并重载”立即生效，配置写入 workspace_config.json。",
                "<b>Shortcut Settings</b><br>"
                "• Lists shortcuts registered by currently loaded modules. Click the Shortcut cell and press a new combination.<br>"
                "• <b style='color:#C62828'>Red</b> = conflicts with a QGIS action, <b style='color:#F57C00'>orange</b> = duplicate shortcut.<br>"
                "• Click the <b>✕</b> button beside a shortcut to clear and disable it. “Save & Reload” applies changes and stores them in workspace_config.json.",
            )
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("background:#F3E5F5; color:#4A148C; padding:8px; border:1px solid #CE93D8; border-radius:4px;")
        layout.addWidget(tip)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            [
                tr("模块", "Module"),
                tr("功能", "Action"),
                tr("快捷键", "Shortcut"),
                tr("作用域", "Scope"),
                tr("状态", "Status"),
            ]
        )
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.table, 1)

        bar = QHBoxLayout()
        btn_refresh = QPushButton(tr("🔄 重新扫描", "🔄 Refresh"))
        btn_refresh.clicked.connect(self._reload_rows)
        btn_defaults = QPushButton(tr("↺ 恢复默认", "↺ Restore Defaults"))
        btn_defaults.setToolTip(tr(
            "清除所有已保存的自定义快捷键（包括当前未加载的模块）",
            "Clear all saved shortcut overrides, including modules that are not currently loaded",
        ))
        btn_defaults.clicked.connect(self._confirm_restore_defaults)
        bar.addWidget(btn_refresh)
        bar.addWidget(btn_defaults)
        bar.addStretch()
        btn_save = QPushButton(tr("💾 保存并重载", "💾 Save & Reload"))
        btn_save.setStyleSheet(
            "QPushButton { background-color:#6A1B9A; color:white; font-weight:bold; padding:6px 16px; border-radius:4px; }"
        )
        btn_save.clicked.connect(self._save_and_apply)
        btn_cancel = QPushButton(tr("取消", "Cancel"))
        btn_cancel.clicked.connect(self.reject)
        bar.addWidget(btn_save)
        bar.addWidget(btn_cancel)
        layout.addLayout(bar)

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _reload_rows(self):
        self._reset_all = False
        raw_rows, owned_actions = self._collect_unregistered_shortcuts()
        self._qgis_shortcuts = collect_qgis_shortcuts(
            self.plugin.iface.mainWindow(), exclude_actions=owned_actions
        )
        self._rows = []

        for addon, rel_id in zip(self.plugin.loaded_addons, self.plugin.loaded_rel_ids):
            title = getattr(addon, "title", rel_id)
            specs = addon.get_shortcut_specs() if hasattr(addon, "get_shortcut_specs") else []
            for spec in specs:
                self._rows.append(
                    {
                        "kind": "module",
                        "title": title,
                        "rel_id": rel_id,
                        "action_id": spec["action_id"],
                        "label": spec["label"],
                        "key": spec["key"],
                        "default": spec["default"],
                        "context": spec["context"],
                        "readonly": False,
                    }
                )
            for info in getattr(addon, "shortcut_info", []) or []:
                self._rows.append(
                    {
                        "kind": "info",
                        "title": title,
                        "rel_id": rel_id,
                        "action_id": info.get("id", ""),
                        "label": info.get("label", ""),
                        "key": info.get("key", ""),
                        "default": info.get("key", ""),
                        "context": Qt.ApplicationShortcut,
                        "readonly": True,
                    }
                )

        self._rows.append(
            {
                "kind": "plugin",
                "title": "Pro Toolbox",
                "rel_id": PLUGIN_SHORTCUT_ID,
                "action_id": "toggle",
                "label": tr("打开 / 隐藏工具箱", "Toggle the toolbox"),
                "key": self.plugin.plugin_shortcut_text(),
                "default": DEFAULT_PLUGIN_SHORTCUT,
                "context": Qt.ApplicationShortcut,
                "readonly": False,
            }
        )
        palette_shortcut_text = getattr(self.plugin, "palette_shortcut_text", None)
        if callable(palette_shortcut_text):
            self._rows.append(
                {
                    "kind": "palette",
                    "title": "Pro Toolbox",
                    "rel_id": PLUGIN_PALETTE_ID,
                    "action_id": "open",
                    "label": tr("命令面板", "Command Palette"),
                    "key": palette_shortcut_text(),
                    "default": DEFAULT_PALETTE_SHORTCUT,
                    "context": Qt.ApplicationShortcut,
                    "readonly": False,
                }
            )

        self._rows.extend(raw_rows)
        self._populate_table()
        self._validate()

    def _collect_unregistered_shortcuts(self):
        """Surface raw QShortcut/QAction objects that modules created directly.

        Registered shortcuts are skipped.  The returned action list is also
        passed to :func:`collect_qgis_shortcuts` so module-owned actions are not
        mistaken for QGIS shortcuts.
        """
        registered = set()
        for addon in self.plugin.loaded_addons:
            for entry in getattr(addon, "_shortcuts", {}).values():
                shortcut = entry.get("shortcut")
                if shortcut is not None:
                    registered.add(id(shortcut))

        found = []
        owned_actions = []
        seen_shortcuts = set()
        seen_actions = set()

        def scan_widget(widget, title):
            if widget is None:
                return
            try:
                shortcuts = widget.findChildren(QShortcut)
            except Exception:
                shortcuts = []
            for shortcut in shortcuts:
                if id(shortcut) in seen_shortcuts:
                    continue
                seen_shortcuts.add(id(shortcut))
                if id(shortcut) in registered:
                    continue
                try:
                    key = shortcut.key().toString(QKeySequence.PortableText)
                    context = int(shortcut.context())
                except RuntimeError:
                    continue
                if not key:
                    continue
                found.append(
                    {
                        "kind": "raw_shortcut",
                        "title": title,
                        "rel_id": "",
                        "action_id": "",
                        "label": tr("未注册快捷键（模块直接创建）", "Unregistered shortcut (created directly)"),
                        "key": key,
                        "default": key,
                        "context": context,
                        "readonly": True,
                        "shortcut": shortcut,
                    }
                )

            try:
                actions = widget.findChildren(QAction)
            except Exception:
                actions = []
            for action in actions:
                if id(action) in seen_actions:
                    continue
                seen_actions.add(id(action))
                owned_actions.append(action)
                try:
                    context = int(action.shortcutContext())
                    sequences = action.shortcuts() or [action.shortcut()]
                except RuntimeError:
                    continue
                for sequence in sequences:
                    if sequence.isEmpty():
                        continue
                    key = sequence.toString(QKeySequence.PortableText)
                    if not key:
                        continue
                    found.append(
                        {
                            "kind": "raw_action",
                            "title": title,
                            "rel_id": "",
                            "action_id": "",
                            "label": tr("未注册快捷键（模块直接创建）", "Unregistered shortcut (created directly)"),
                            "key": key,
                            "default": key,
                            "context": context,
                            "readonly": True,
                            "action": action,
                        }
                    )

        tabs = getattr(self.plugin, "tabs", None)
        if tabs is not None:
            for index in range(tabs.count()):
                scan_widget(tabs.widget(index), tabs.tabText(index))

        # Window-context shortcuts are often parented to the dock instead of a
        # tab widget.  Scan the dock after the tabs so the tab title wins.
        scan_widget(
            getattr(self.plugin, "dock_widget", None),
            tr("工具箱（未注册）", "Toolbox (unregistered)"),
        )

        own_action = getattr(self.plugin, "action", None)
        if own_action is not None and id(own_action) not in seen_actions:
            owned_actions.append(own_action)
        palette_action = getattr(self.plugin, "palette_action", None)
        if palette_action is not None:
            owned_ids = {id(action) for action in owned_actions}
            if id(palette_action) not in owned_ids:
                owned_actions.append(palette_action)
        return found, owned_actions

    def _populate_table(self):
        self.table.setRowCount(0)
        for row in self._rows:
            index = self.table.rowCount()
            self.table.insertRow(index)
            self.table.setItem(index, 0, QTableWidgetItem(row["title"]))
            self.table.setItem(index, 1, QTableWidgetItem(row["label"]))
            cell = QWidget()
            cell_layout = QHBoxLayout(cell)
            cell_layout.setContentsMargins(2, 0, 2, 0)
            cell_layout.setSpacing(2)
            editor = QKeySequenceEdit()
            editor.setKeySequence(QKeySequence.fromString(row["key"], QKeySequence.PortableText))
            clear_btn = QToolButton()
            clear_btn.setText("✕")
            clear_btn.setAutoRaise(True)
            clear_btn.setFixedSize(22, 22)
            clear_btn.setToolTip(tr("清空（禁用）此快捷键", "Clear (disable) this shortcut"))
            clear_btn.clicked.connect(lambda _=False, ed=editor: ed.clear())
            if row["readonly"]:
                editor.setEnabled(False)
                clear_btn.setEnabled(False)
                clear_btn.setVisible(False)
            default_key = row.get("default") or ""
            if default_key:
                editor.setToolTip(tr(f"默认：{default_key}", f"Default: {default_key}"))
            editor.keySequenceChanged.connect(lambda *_: self._validate())
            cell_layout.addWidget(editor, 1)
            cell_layout.addWidget(clear_btn)
            self.table.setCellWidget(index, 2, cell)
            self.table.setItem(index, 3, QTableWidgetItem(_shortcut_context_label(row["context"])))
            status = QLabel()
            self.table.setCellWidget(index, 4, status)
            row["editor"] = editor
            row["clear_button"] = clear_btn
            row["status_widget"] = status

    # ------------------------------------------------------------------
    # Validation / actions
    # ------------------------------------------------------------------
    def _validate(self):
        owners = {}
        for row in self._rows:
            key = row["editor"].keySequence().toString(QKeySequence.PortableText)
            row["current"] = key
            if key:
                owners.setdefault(key, []).append(row)

        for row in self._rows:
            key = row.get("current", "")
            status = row["status_widget"]
            editor = row["editor"]
            readonly = row["readonly"]
            others = [owner for owner in owners.get(key, []) if owner is not row] if key else []
            if not key:
                if readonly:
                    text, color = tr("只读（未设置）", "Read-only (not set)"), "#6B7280"
                else:
                    text, color = tr("未设置（已禁用）", "Not set (disabled)"), "#6B7280"
                editor.setStyleSheet("")
            else:
                qgis_label = self._qgis_shortcuts.get(key)
                if qgis_label:
                    text = tr(f"与 QGIS 冲突：{qgis_label}", f"Conflicts with QGIS: {qgis_label}")
                    color = "#C62828"
                    editor.setStyleSheet("QKeySequenceEdit { border:1px solid #C62828; }")
                elif others:
                    same_module = (
                        bool(row.get("rel_id"))
                        and all(owner.get("rel_id") == row.get("rel_id") for owner in others)
                    )
                    if same_module:
                        text = tr("本模块内重复", "Duplicate in this module")
                    else:
                        text = tr("与其他快捷键重复", "Duplicate shortcut")
                    color = "#F57C00"
                    editor.setStyleSheet("QKeySequenceEdit { border:1px solid #F57C00; }")
                else:
                    text, color = tr("✓ 正常", "✓ OK"), "#2E7D32"
                    editor.setStyleSheet("")
                if readonly:
                    text = tr(f"只读 · {text}", f"Read-only · {text}")
                    if color == "#2E7D32":
                        color = "#6B7280"
            status.setText(text)
            status.setStyleSheet(f"color:{color}; font-weight:bold;")
            status.setToolTip(text)

    def _confirm_restore_defaults(self):
        reply = QMessageBox.question(
            self,
            tr("确认恢复默认", "Restore Defaults"),
            tr(
                "确定要将所有快捷键恢复为默认值吗？\n"
                "这会清除所有已保存的自定义快捷键（包括当前未加载的模块），"
                "点击“保存并重载”后生效。",
                "Restore every shortcut to its default?\n"
                "This clears all saved overrides (including modules not currently loaded). "
                "Click \"Save & Reload\" to apply.",
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self._restore_defaults()

    def _restore_defaults(self):
        for row in self._rows:
            if row["readonly"]:
                continue
            row["editor"].setKeySequence(QKeySequence.fromString(row["default"], QKeySequence.PortableText))
        # Saving after this clears overrides for modules that are not loaded
        # right now as well; a global "restore defaults" should not leave
        # hidden custom bindings behind.
        self._reset_all = True
        self._validate()

    def _save_and_apply(self):
        overrides = self.plugin.config.get("shortcut_overrides", {})
        if self._reset_all:
            new_overrides = {}
        else:
            new_overrides = {key: dict(value) for key, value in overrides.items() if isinstance(value, dict)}

        for row in self._rows:
            if row["readonly"]:
                continue
            key = row["editor"].keySequence().toString(QKeySequence.PortableText)
            if row["kind"] == "plugin":
                entry = new_overrides.setdefault(PLUGIN_SHORTCUT_ID, {})
                if key == DEFAULT_PLUGIN_SHORTCUT:
                    entry.pop("toggle", None)
                else:
                    entry["toggle"] = key
                continue

            rel_id = row["rel_id"]
            entry = new_overrides.setdefault(rel_id, {})
            if key == _portable_key(row["default"]):
                entry.pop(row["action_id"], None)
            else:
                entry[row["action_id"]] = key
            if not entry:
                new_overrides.pop(rel_id, None)

        if not new_overrides.get(PLUGIN_SHORTCUT_ID):
            new_overrides.pop(PLUGIN_SHORTCUT_ID, None)

        self.plugin.config["shortcut_overrides"] = new_overrides
        self.plugin.save_config()
        self.plugin._apply_plugin_shortcut()
        apply_palette = getattr(self.plugin, "_apply_palette_shortcut", None)
        if callable(apply_palette):
            apply_palette()
        self.plugin._reload_all()
        self.accept()
