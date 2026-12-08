# -*- coding: utf-8 -*-
import importlib
import importlib.util
import inspect
import json
import os
import re
import shutil
import sys
import traceback

from qgis.PyQt.QtCore import Qt, QMimeData, QUrl
from qgis.PyQt.QtGui import QColor, QDesktopServices, QDrag, QIcon, QKeySequence
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QAction, QComboBox, QDialog, QDockWidget,
    QFileDialog, QFrame, QHBoxLayout, QHeaderView, QInputDialog,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
    QPushButton, QTabBar, QTabWidget, QTextEdit, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)
from qgis.core import Qgis

current_dir = os.path.dirname(__file__)
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

from base_addon import BaseAddon
from i18n import LANG_EN, LANG_ZH, current_language, set_language, tr
from safe_log import log_ignored

STUDIO_FILE = "99_module_studio.py"
MIME_TAB_RELID = "application/x-protoolbox-relid"
MIME_TREE_RELID = "application/x-protoolbox-tree-relid"
INVALID_FS_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

DEFAULT_CATEGORY_FOLDERS = [
    "01_通用核心模块",
    "02_遥感影像处理",
    "03_矢量与拓扑处理",
    "04_属性与报表工具",
]

BUILTIN_FOLDER_I18N = {
    "01_通用核心模块": ("01_通用核心模块", "01_Core & General"),
    "01_general": ("01_通用核心模块", "01_Core & General"),
    "02_遥感影像处理": ("02_遥感影像处理", "02_Raster & Imagery"),
    "02_raster": ("02_遥感影像处理", "02_Raster & Imagery"),
    "03_矢量与拓扑处理": ("03_矢量与拓扑处理", "03_Vector & Topology"),
    "03_vector": ("03_矢量与拓扑处理", "03_Vector & Topology"),
    "04_属性与报表工具": ("04_属性与报表工具", "04_Attributes & Reports"),
    "04_qa_report": ("04_属性与报表工具", "04_Attributes & Reports"),
}

def _split_bilingual(text):
    parts = [p.strip() for p in text.split("|", 1)]
    return parts[0], parts[1]

def _sanitize_folder_input(raw_text):
    """解析用户输入的分类名（支持 '中文 | English'），返回 (folder_name, alias_dict_or_None, error_msg)。"""
    raw = (raw_text or "").strip()
    if not raw:
        return None, None, tr("分类名称不能为空。", "Category name cannot be empty.")

    alias_entry = None
    if "|" in raw:
        zh_name, en_name = _split_bilingual(raw)
        if not zh_name:
            return None, None, tr("“|”左侧的目录名称不能为空。", "Folder name before '|' cannot be empty.")
        base_name = zh_name
        alias_entry = {"zh": zh_name, "en": en_name or zh_name}
    else:
        base_name = raw

    clean = INVALID_FS_CHARS.sub("_", base_name).strip(" .")
    if not clean:
        return None, None, tr("分类名称包含非法字符或无效。", "Category name is invalid.")
    if clean.startswith(("_", ".")):
        return None, None, tr(
            "分类名称不能以“_”或“.”开头（会被扫描器忽略）。",
            "Category name cannot start with '_' or '.' (ignored by scanner).",
        )
    return clean, alias_entry, None

def _extract_py_urls(mime):
    if not mime.hasUrls():
        return []
    result = []
    for url in mime.urls():
        path = url.toLocalFile()
        if path and path.endswith(".py") and os.path.isfile(path):
            result.append(path)
    return result

def format_folder_display(folder_name, plugin_config=None):
    """根据当前语言返回分类文件夹的显示名称。"""
    if not folder_name:
        return tr("📂 根目录未归类", "📂 Root Uncategorized")
    is_zh = current_language() == LANG_ZH
    if plugin_config:
        alias = plugin_config.get("folder_aliases", {}).get(folder_name)
        if isinstance(alias, dict):
            return alias.get("zh" if is_zh else "en", folder_name)
        if isinstance(alias, str) and "|" in alias:
            zh_n, en_n = _split_bilingual(alias)
            return zh_n if is_zh else en_n
    if "|" in folder_name:
        zh_n, en_n = _split_bilingual(folder_name)
        return zh_n if is_zh else en_n
    if folder_name in BUILTIN_FOLDER_I18N:
        zh_n, en_n = BUILTIN_FOLDER_I18N[folder_name]
        return zh_n if is_zh else en_n
    return folder_name

def open_in_system_explorer(path, select_file=False):
    """使用系统默认文件管理器打开目录（跨平台 Qt 实现）。"""
    try:
        norm = os.path.normpath(path)
        target = os.path.dirname(norm) if os.path.isfile(norm) else norm
        if os.path.isdir(target):
            QDesktopServices.openUrl(QUrl.fromLocalFile(target))
    except Exception as exc:
        log_ignored("main.py:open_in_system_explorer", exc)

def _apply_windows_taskbar_style(widget):
    """在 Windows 下为浮动窗口启用任务栏图标（归组到 QGIS 任务栏下，最小化不再缩到左下角）。"""
    if sys.platform != "win32" or widget is None:
        return
    try:
        import ctypes
        from ctypes import wintypes

        GWL_EXSTYLE = -20
        WS_EX_TOOLWINDOW = 0x00000080
        WS_EX_APPWINDOW = 0x00040000
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_NOZORDER = 0x0004
        SWP_FRAMECHANGED = 0x0020

        user32 = ctypes.windll.user32
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long
        user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        user32.SetWindowLongW.restype = ctypes.c_long
        user32.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_uint,
        ]
        user32.SetWindowPos.restype = wintypes.BOOL

        hwnd = int(widget.winId())
        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        new_style = (ex_style | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW
        if new_style != ex_style:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
            user32.SetWindowPos(
                hwnd, 0, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED,
            )
    except Exception as exc:
        log_ignored("main.py:_apply_windows_taskbar_style", exc)

def _ensure_core_modules():
    global tr, current_language, set_language
    plugin_dir = os.path.abspath(current_dir)
    sys.path[:] = [p for p in sys.path if os.path.abspath(p) != plugin_dir]
    sys.path.insert(0, plugin_dir)

    def _load(name, required_attrs):
        mod = sys.modules.get(name)
        mod_file = getattr(mod, "__file__", None)
        foreign = mod is not None and (
            not mod_file or os.path.abspath(os.path.dirname(mod_file)) != plugin_dir
        )
        incomplete = mod is not None and any(not hasattr(mod, a) for a in required_attrs)
        if foreign or incomplete:
            sys.modules.pop(name, None)
            mod = None
        return mod or importlib.import_module(name)

    i18n_mod = _load("i18n", ("tr", "current_language", "set_language"))
    base_mod = _load("base_addon", ("BaseAddon", "tr"))
    tr = i18n_mod.tr
    current_language = i18n_mod.current_language
    set_language = i18n_mod.set_language
    return i18n_mod, base_mod

class StatefulDockWidget(QDockWidget):
    """支持在隐藏或关闭时自动保存几何尺寸与停靠状态的 DockWidget。"""

    def __init__(self, plugin, title, parent=None):
        super().__init__(title, parent)
        self.plugin = plugin

    def closeEvent(self, event):
        self.plugin.save_window_state()
        super().closeEvent(event)

    def hideEvent(self, event):
        if not self.isMinimized():
            self.plugin.save_window_state()
        super().hideEvent(event)

class DraggableTabBar(QTabBar):
    """支持栏内左右拖拽排序及拖出归类的自定义 TabBar。"""

    def __init__(self, plugin, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self._drag_start_pos = None
        self._drag_tab_index = -1
        self.setMovable(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)
        self.tabMoved.connect(self.plugin.on_main_tab_reordered)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_start_pos = event.pos()
            self._drag_tab_index = self.tabAt(event.pos())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            event.buttons() & Qt.LeftButton
            and self._drag_start_pos is not None
            and self._drag_tab_index >= 0
        ):
            pos = event.pos()
            if pos.x() < -12 or pos.y() < -18 or pos.y() > self.height() + 18:
                idx = self.currentIndex() if self.currentIndex() >= 0 else self._drag_tab_index
                rel_id = self.plugin.get_tab_rel_id(idx)
                if rel_id:
                    self._drag_start_pos = None
                    self._drag_tab_index = -1
                    drag = QDrag(self)
                    mime = QMimeData()
                    mime.setData(MIME_TAB_RELID, rel_id.encode("utf-8"))
                    mime.setText(rel_id)
                    drag.setMimeData(mime)
                    drag.exec_(Qt.MoveAction)
                    return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_start_pos = None
        self._drag_tab_index = -1
        super().mouseReleaseEvent(event)

    def _on_context_menu(self, pos):
        idx = self.tabAt(pos)
        rel_id = self.plugin.get_tab_rel_id(idx) if idx >= 0 else None
        if rel_id:
            self.plugin.show_module_tab_context_menu(rel_id, self.mapToGlobal(pos))

class DropSidebarList(QListWidget):
    """支持模块拖拽归类及外部 .py 拖入安装的侧边栏。"""

    def __init__(self, plugin, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.plugin.on_sidebar_context_menu)
        self.itemDoubleClicked.connect(self.plugin.on_sidebar_item_double_clicked)

    def _can_accept(self, mime):
        return mime.hasFormat(MIME_TAB_RELID) or mime.hasUrls()

    def dragEnterEvent(self, event):
        if self._can_accept(event.mimeData()):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if self._can_accept(event.mimeData()):
            item = self.itemAt(event.pos())
            if item:
                self.setCurrentItem(item)
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        item = self.itemAt(event.pos())
        nav_id = item.data(Qt.UserRole) if item else "cat:__root__"
        mime = event.mimeData()

        if mime.hasFormat(MIME_TAB_RELID):
            rel_id = bytes(mime.data(MIME_TAB_RELID)).decode("utf-8")
            self.plugin.handle_module_dropped_to_nav(rel_id, nav_id)
            event.acceptProposedAction()
            return

        py_files = _extract_py_urls(mime)
        if py_files:
            self.plugin.handle_external_py_dropped(py_files, nav_id)
            event.acceptProposedAction()
            return

        super().dropEvent(event)

class ManagerDragTreeWidget(QTreeWidget):
    """支持内部拖拽归类/排序及外部 .py 拖入的树形控件。"""

    def __init__(self, dialog, parent=None):
        super().__init__(parent)
        self.dialog = dialog
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)

    def _can_accept(self, mime):
        return (
            mime.hasFormat(MIME_TREE_RELID)
            or mime.hasFormat(MIME_TAB_RELID)
            or mime.hasUrls()
        )

    def startDrag(self, supportedActions):
        item = self.currentItem()
        if not item or item.parent() is None:
            return
        rel_id = item.data(0, Qt.UserRole)
        if not rel_id:
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(MIME_TREE_RELID, rel_id.encode("utf-8"))
        mime.setText(rel_id)
        drag.setMimeData(mime)
        drag.exec_(Qt.MoveAction)

    def dragEnterEvent(self, event):
        if self._can_accept(event.mimeData()):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if self._can_accept(event.mimeData()):
            target = self.itemAt(event.pos())
            if target:
                self.setCurrentItem(target)
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        mime = event.mimeData()
        target = self.itemAt(event.pos())
        target_folder = ""
        insert_before = None

        if target is not None:
            if target.parent() is None:
                target_folder = target.data(0, Qt.UserRole) or ""
            else:
                target_folder = target.parent().data(0, Qt.UserRole) or ""
                insert_before = target.data(0, Qt.UserRole)

        for fmt in (MIME_TREE_RELID, MIME_TAB_RELID):
            if mime.hasFormat(fmt):
                rel_id = bytes(mime.data(fmt)).decode("utf-8")
                self.dialog.handle_tree_module_drop(rel_id, target_folder, insert_before)
                event.acceptProposedAction()
                return

        py_files = _extract_py_urls(mime)
        if py_files:
            nav_id = f"cat:{target_folder}" if target_folder else "cat:__root__"
            self.dialog.plugin.handle_external_py_dropped(py_files, nav_id)
            self.dialog._populate_tree()
            event.acceptProposedAction()
            return

        super().dropEvent(event)

class ModuleManagerDialog(QDialog):
    """模块与分类管理对话框（支持异常查看与配置导入导出）。"""

    def __init__(self, plugin):
        super().__init__(plugin.dock_widget)
        self.plugin = plugin
        self.setWindowTitle(tr("模块与分类管理", "Module & Category Manager"))
        self.resize(800, 580)
        self._build_ui()
        self._populate_tree()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        tip = QLabel(tr(
            "<b>操作说明：</b><br>"
            "• <b>拖拽操作：</b>将模块拖入其他分类文件夹或上下拖动排序；也可从外部直接拖入 <code>.py</code> 文件。<br>"
            "• <b>右键与排错：</b>右键任意文件夹或模块可管理；标红的异常模块可<b>双击或右键查看完整报错堆栈</b>。<br>"
            "• <b>团队同步：</b>支持导出/导入工作台配置（含分类别名、排序、常驻与启用状态）。",
            "<b>Instructions:</b><br>"
            "• <b>Drag & Drop:</b> Drag modules between folders to categorize, drag up/down to reorder, or drop external <code>.py</code> files.<br>"
            "• <b>Context Menu & Debug:</b> Right-click any item for options; double-click red error modules to view full traceback.<br>"
            "• <b>Team Sync:</b> Export or import workspace configurations (aliases, order, pinned & enabled states).",
        ))
        tip.setWordWrap(True)
        tip.setStyleSheet("background:#F1F5F9; color:#334155; padding:8px; border:1px solid #CBD5E1; border-radius:4px;")
        layout.addWidget(tip)

        top_bar = QHBoxLayout()
        for label, cb in [
            (tr("📁 新建分类文件夹", "📁 New Category Folder"), self._create_category_folder),
            (tr("📥 导入外部 .py 模块...", "📥 Import .py Module..."), lambda: self._import_external_py("")),
            (tr("📂 打开 addons 目录", "📂 Open addons/ Directory"), lambda: open_in_system_explorer(self.plugin.addons_dir)),
            (tr("📤 导出配置...", "📤 Export Config..."), self._export_config),
            (tr("📥 导入配置...", "📥 Import Config..."), self._import_config),
        ]:
            btn = QPushButton(label)
            btn.setStyleSheet("padding: 5px 10px;")
            btn.clicked.connect(cb)
            top_bar.addWidget(btn)
        top_bar.addStretch()
        layout.addLayout(top_bar)

        self.tree = ManagerDragTreeWidget(self)
        self.tree.setHeaderLabels([
            tr("模块名称 / 分类目录", "Module / Category Folder"),
            tr("状态 / 属性", "Status / Pin Mode"),
            tr("相对路径", "Relative Path"),
            tr("排序权重", "Order"),
        ])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        for col in (1, 2, 3):
            self.tree.header().setSectionResizeMode(col, QHeaderView.ResizeToContents)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._on_tree_context_menu)
        self.tree.itemDoubleClicked.connect(self._on_tree_item_double_clicked)
        layout.addWidget(self.tree, 1)

        ctrl_bar = QHBoxLayout()
        for label, cb in [
            (tr("☑️ 全部启用", "☑️ Enable All"), lambda: self._set_all_checked(True)),
            (tr("⬜ 全部禁用", "⬜ Disable All"), lambda: self._set_all_checked(False)),
            (tr("📌 切换全局常驻", "📌 Toggle Global Pin"), self._toggle_pin_selected),
        ]:
            btn = QPushButton(label)
            btn.clicked.connect(cb)
            ctrl_bar.addWidget(btn)
        ctrl_bar.addStretch()
        for label, cb in [
            (tr("⬆️ 上移", "⬆️ Up"), lambda: self._move_selected(-1)),
            (tr("⬇️ 下移", "⬇️ Down"), lambda: self._move_selected(1)),
            (tr("📁 移动至分类...", "📁 Move to Category..."), self._move_to_subfolder),
        ]:
            btn = QPushButton(label)
            btn.clicked.connect(cb)
            ctrl_bar.addWidget(btn)
        layout.addLayout(ctrl_bar)

        bottom_bar = QHBoxLayout()
        bottom_bar.addStretch()
        btn_save = QPushButton(tr("保存并刷新", "Save & Refresh"))
        btn_save.setStyleSheet(
            "QPushButton { background-color: #1976D2; color: white; font-weight: bold; padding: 6px 16px; border-radius: 4px; }"
        )
        btn_save.clicked.connect(self._save_and_apply)

        btn_cancel = QPushButton(tr("取消", "Cancel"))
        btn_cancel.setStyleSheet("padding: 6px 14px;")
        btn_cancel.clicked.connect(self.reject)

        bottom_bar.addWidget(btn_save)
        bottom_bar.addWidget(btn_cancel)
        layout.addLayout(bottom_bar)

    def _populate_tree(self, select_rel_id=None, discovered=None):
        self.tree.blockSignals(True)
        self.tree.clear()

        discovered = discovered if discovered is not None else self.plugin.discover_all_addon_classes()
        disabled_set = set(self.plugin.config.get("disabled_modules", []))
        custom_orders = self.plugin.config.get("custom_orders", {})
        pinned_set = set(self.plugin.config.get("pinned_modules", []))

        groups = {"": []}
        for folder in self.plugin.get_all_subfolders(include_empty=True):
            groups[folder] = []

        discovered_rel_ids = set()
        for item in discovered:
            groups.setdefault(item["category"], []).append(item)
            discovered_rel_ids.add(item["rel_id"])

        # 将扫描阶段语法或导入报错的 .py 文件也纳入树中展示，方便用户排查或删除
        for err_rel_id, err_tb in self.plugin.broken_modules.items():
            if err_rel_id not in discovered_rel_ids:
                cat = os.path.dirname(err_rel_id).replace("\\", "/")
                groups.setdefault(cat, []).append({
                    "cls": None,
                    "category": cat,
                    "filepath": os.path.join(self.plugin.addons_dir, err_rel_id),
                    "rel_id": err_rel_id,
                    "default_order": 999,
                    "error": err_tb,
                })

        item_to_select = None
        for cat_name in sorted(groups.keys()):
            items = groups[cat_name]
            cat_node = QTreeWidgetItem(self.tree)
            if cat_name == "":
                label = tr(f"📂 addons 根目录未归类 ({len(items)})", f"📂 addons/ Root Uncategorized ({len(items)})")
            else:
                label = f"📁 {format_folder_display(cat_name, self.plugin.config)} ({len(items)})"
            cat_node.setText(0, label)
            cat_node.setData(0, Qt.UserRole, cat_name)
            cat_node.setFlags(
                (cat_node.flags() | Qt.ItemIsAutoTristate | Qt.ItemIsUserCheckable | Qt.ItemIsDropEnabled)
                & ~Qt.ItemIsDragEnabled
            )
            cat_node.setExpanded(True)

            items.sort(key=self.plugin._addon_sort_key)
            for info in items:
                child = QTreeWidgetItem(cat_node)
                rel_id = info["rel_id"]
                err_msg = info.get("error") or self.plugin.broken_modules.get(rel_id)
                is_pinned = (rel_id in pinned_set) or rel_id.endswith(STUDIO_FILE)

                if info.get("cls") is not None:
                    title_text = getattr(info["cls"], "title", info["cls"].__name__)
                else:
                    title_text = f"⚠️ {os.path.basename(rel_id)}"

                child.setText(0, title_text)
                if err_msg:
                    child.setText(1, tr("❌ 加载异常 (双击查看)", "❌ Error (Double-click)"))
                    for col in range(4):
                        child.setForeground(col, QColor("#DC2626"))
                    child.setToolTip(0, tr("双击或右键查看详细错误堆栈", "Double-click or right-click to view error traceback"))
                else:
                    child.setText(1, tr("📌 全局常驻", "📌 Pinned") if is_pinned else tr("常规", "Normal"))

                child.setText(2, rel_id)
                eff_order = 999999 if rel_id.endswith(STUDIO_FILE) else custom_orders.get(rel_id, info["default_order"])
                child.setText(3, str(eff_order))
                child.setData(0, Qt.UserRole, rel_id)
                child.setFlags(child.flags() | Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled | Qt.ItemIsUserCheckable)
                child.setCheckState(0, Qt.Unchecked if rel_id in disabled_set else Qt.Checked)
                if select_rel_id and rel_id == select_rel_id:
                    item_to_select = child

        self.tree.blockSignals(False)
        if item_to_select:
            self.tree.setCurrentItem(item_to_select)

    def _show_error_detail(self, rel_id):
        err_msg = self.plugin.broken_modules.get(rel_id)
        if not err_msg:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(tr(f"模块异常详情 - {rel_id}", f"Module Error Details - {rel_id}"))
        dlg.resize(660, 420)
        lay = QVBoxLayout(dlg)
        lbl = QLabel(tr(
            f"<b>模块文件：</b><code>{rel_id}</code><br>以下为完整 Python 异常堆栈信息：",
            f"<b>Module File:</b> <code>{rel_id}</code><br>Full Python traceback:",
        ))
        lay.addWidget(lbl)
        txt = QTextEdit()
        txt.setReadOnly(True)
        txt.setPlainText(err_msg)
        txt.setStyleSheet("font-family: Consolas, Monaco, monospace; font-size: 12px; background: #1E293B; color: #F8FAFC; padding: 8px;")
        lay.addWidget(txt, 1)
        btn_close = QPushButton(tr("关闭", "Close"))
        btn_close.clicked.connect(dlg.accept)
        lay.addWidget(btn_close, alignment=Qt.AlignRight)
        dlg.exec_()

    def _export_config(self):
        self._sync_tree_state_to_config()
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("导出 Pro Toolbox 工作台配置", "Export Pro Toolbox Configuration"),
            "pro_toolbox_config.json",
            "JSON Files (*.json)",
        )
        if not path:
            return
        export_keys = ("pinned_modules", "disabled_modules", "custom_orders", "folder_aliases", "show_left_sidebar")
        payload = {k: self.plugin.config.get(k) for k in export_keys if k in self.plugin.config}
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            QMessageBox.information(self, tr("导出成功", "Export Successful"), tr(f"配置已导出至：\n{path}", f"Configuration exported to:\n{path}"))
        except Exception as exc:
            QMessageBox.critical(self, tr("导出失败", "Export Failed"), str(exc))

    def _import_config(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("导入 Pro Toolbox 工作台配置", "Import Pro Toolbox Configuration"),
            "",
            "JSON Files (*.json)",
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("Invalid JSON object")
            for k in ("pinned_modules", "disabled_modules", "custom_orders", "folder_aliases", "show_left_sidebar"):
                if k in data:
                    self.plugin.config[k] = data[k]
            for folder in self.plugin.config.get("folder_aliases", {}).keys():
                os.makedirs(os.path.join(self.plugin.addons_dir, folder), exist_ok=True)
            self.plugin.save_config()
            self._populate_tree()
            self.plugin._reload_all()
            QMessageBox.information(self, tr("导入成功", "Import Successful"), tr("工作台配置已导入并生效。", "Configuration imported and applied."))
        except Exception as exc:
            QMessageBox.critical(self, tr("导入失败", "Import Failed"), str(exc))

    def _refresh_order_column(self):
        """同步刷新树中所有节点的全局排序权重列，确保显示与持久化一致。"""
        root = self.tree.invisibleRootItem()
        rank = 1
        for i in range(root.childCount()):
            cat_node = root.child(i)
            for j in range(cat_node.childCount()):
                ch = cat_node.child(j)
                rel_id = ch.data(0, Qt.UserRole) or ""
                if rel_id.endswith(STUDIO_FILE):
                    ch.setText(3, "999999")
                else:
                    ch.setText(3, str(rank * 10))
                    rank += 1

    def _sync_tree_state_to_config(self):
        disabled = []
        custom_orders = self.plugin.config.setdefault("custom_orders", {})
        root = self.tree.invisibleRootItem()
        rank = 1
        for i in range(root.childCount()):
            cat_node = root.child(i)
            for j in range(cat_node.childCount()):
                ch = cat_node.child(j)
                rel_id = ch.data(0, Qt.UserRole)
                if not rel_id:
                    continue
                if ch.checkState(0) != Qt.Checked:
                    disabled.append(rel_id)
                if not rel_id.endswith(STUDIO_FILE):
                    custom_orders[rel_id] = rank * 10
                    rank += 1

        self.plugin.config["disabled_modules"] = disabled
        self.plugin.config.setdefault("workspaces", {})["🌟 全部模块 (All)"] = {"disabled": disabled}
        self.plugin.save_config()

    def handle_tree_module_drop(self, rel_id, target_folder, insert_before_rel_id=None):
        self._sync_tree_state_to_config()
        new_rel_id = self.plugin.move_module_file(rel_id, target_folder)
        if not new_rel_id:
            return

        discovered = self.plugin.discover_all_addon_classes()
        if insert_before_rel_id and insert_before_rel_id != new_rel_id:
            custom_orders = self.plugin.config.setdefault("custom_orders", {})
            discovered.sort(key=self.plugin._addon_sort_key)
            ordered = [d["rel_id"] for d in discovered if not d["rel_id"].endswith(STUDIO_FILE)]
            if new_rel_id in ordered:
                ordered.remove(new_rel_id)
            if insert_before_rel_id in ordered:
                ordered.insert(ordered.index(insert_before_rel_id), new_rel_id)
            else:
                ordered.append(new_rel_id)
            for idx, r_id in enumerate(ordered):
                custom_orders[r_id] = (idx + 1) * 10
            self.plugin.save_config()

        self._populate_tree(select_rel_id=new_rel_id, discovered=discovered)
        self.plugin._reload_all(discovered=discovered)

    def _on_tree_item_double_clicked(self, item, column):
        if not item:
            return
        if item.parent() is None:
            folder_name = item.data(0, Qt.UserRole)
            if folder_name:
                self.plugin.prompt_rename_category_folder(folder_name)
                self._populate_tree()
        else:
            rel_id = item.data(0, Qt.UserRole)
            if rel_id in self.plugin.broken_modules:
                self._show_error_detail(rel_id)

    def _on_tree_context_menu(self, pos):
        item = self.tree.itemAt(pos)
        menu = QMenu(self.tree)

        if item is None:
            menu.addAction(tr("📁 新建分类文件夹...", "📁 New Category Folder...")).triggered.connect(self._create_category_folder)
            menu.addAction(tr("📥 导入外部 .py 模块至根目录...", "📥 Import .py to Root...")).triggered.connect(lambda: self._import_external_py(""))
            menu.addSeparator()
            menu.addAction(tr("📂 打开 addons 目录", "📂 Open addons/ Directory")).triggered.connect(
                lambda: open_in_system_explorer(self.plugin.addons_dir)
            )
            menu.exec_(self.tree.viewport().mapToGlobal(pos))
            return

        if item.parent() is None:
            folder = item.data(0, Qt.UserRole) or ""
            folder_abs = os.path.join(self.plugin.addons_dir, folder) if folder else self.plugin.addons_dir
            menu.addAction(tr("📥 导入外部 .py 模块至此分类...", "📥 Import .py into Category...")).triggered.connect(
                lambda: self._import_external_py(folder)
            )
            menu.addAction(tr("📁 新建分类文件夹...", "📁 New Category Folder...")).triggered.connect(self._create_category_folder)
            if folder:
                menu.addSeparator()
                menu.addAction(tr("✏️ 重命名分类文件夹...", "✏️ Rename Category Folder...")).triggered.connect(
                    lambda: (self.plugin.prompt_rename_category_folder(folder), self._populate_tree())
                )
                menu.addAction(tr("🗑️ 删除分类文件夹 (保留模块文件)...", "🗑️ Delete Category (Keep Module Files)...")).triggered.connect(
                    lambda: (self.plugin.prompt_delete_category_folder(folder), self._populate_tree())
                )
            menu.addSeparator()
            menu.addAction(tr("📂 在文件管理器中打开", "📂 Open in System Explorer")).triggered.connect(
                lambda: open_in_system_explorer(folder_abs)
            )
            menu.exec_(self.tree.viewport().mapToGlobal(pos))
            return

        rel_id = item.data(0, Qt.UserRole)
        if not rel_id:
            return
        self.tree.setCurrentItem(item)

        if rel_id in self.plugin.broken_modules:
            menu.addAction(tr("🔍 查看异常报错详情...", "🔍 View Error Traceback...")).triggered.connect(
                lambda: self._show_error_detail(rel_id)
            )
            menu.addSeparator()

        is_pinned = rel_id in self.plugin.config.get("pinned_modules", [])
        menu.addAction(
            tr("📌 取消全局常驻" if is_pinned else "📌 设为全局常驻", "📌 Unpin from Global" if is_pinned else "📌 Pin Globally")
        ).triggered.connect(self._toggle_pin_selected)

        move_menu = menu.addMenu(tr("📁 移动至其他分类", "📁 Move to Category"))
        for folder in [""] + self.plugin.get_all_subfolders(include_empty=True):
            act = move_menu.addAction(format_folder_display(folder, self.plugin.config))
            act.triggered.connect(lambda checked=False, f=folder: self.handle_tree_module_drop(rel_id, f))

        menu.addSeparator()
        menu.addAction(tr("⬆️ 上移", "⬆️ Move Up")).triggered.connect(lambda: self._move_selected(-1))
        menu.addAction(tr("⬇️ 下移", "⬇️ Move Down")).triggered.connect(lambda: self._move_selected(1))
        menu.addSeparator()
        abs_file = os.path.join(self.plugin.addons_dir, rel_id)
        menu.addAction(tr("📂 在文件管理器中定位文件", "📂 Reveal in System Explorer")).triggered.connect(
            lambda: open_in_system_explorer(abs_file, select_file=True)
        )
        if not rel_id.endswith(STUDIO_FILE):
            menu.addSeparator()
            menu.addAction(tr("🗑️ 从磁盘删除该模块 (.py)...", "🗑️ Delete Module (.py) from Disk...")).triggered.connect(
                lambda: self._delete_module_from_disk(rel_id)
            )
        menu.exec_(self.tree.viewport().mapToGlobal(pos))

    def _import_external_py(self, target_folder):
        files, _ = QFileDialog.getOpenFileNames(
            self, tr("选择要导入的 .py 模块文件", "Select .py Module Files to Import"), "", "Python Addon Files (*.py)"
        )
        if files:
            nav_id = f"cat:{target_folder}" if target_folder else "cat:__root__"
            self.plugin.handle_external_py_dropped(files, nav_id)
            self._populate_tree()

    def _delete_module_from_disk(self, rel_id):
        if self.plugin.prompt_delete_module_file(rel_id, parent=self):
            self._populate_tree()

    def _set_all_checked(self, checked):
        state = Qt.Checked if checked else Qt.Unchecked
        root = self.tree.invisibleRootItem()
        self.tree.blockSignals(True)
        for i in range(root.childCount()):
            cat_node = root.child(i)
            for j in range(cat_node.childCount()):
                cat_node.child(j).setCheckState(0, state)
        self.tree.blockSignals(False)

    def _require_module_item(self):
        item = self.tree.currentItem()
        if not item or not item.parent():
            QMessageBox.information(
                self, tr("提示", "Information"), tr("请先在列表中选择一个具体的模块项。", "Please select a module item first.")
            )
            return None
        return item

    def _toggle_pin_selected(self):
        item = self._require_module_item()
        if not item:
            return
        rel_id = item.data(0, Qt.UserRole)
        pinned = self.plugin.config.setdefault("pinned_modules", [])
        if rel_id in pinned:
            pinned.remove(rel_id)
            if rel_id not in self.plugin.broken_modules:
                item.setText(1, tr("常规", "Normal"))
        else:
            pinned.append(rel_id)
            if rel_id not in self.plugin.broken_modules:
                item.setText(1, tr("📌 全局常驻", "📌 Pinned"))
        self.plugin.save_config()
        self.plugin._reload_all()

    def _move_selected(self, direction):
        item = self.tree.currentItem()
        if not item or not item.parent():
            return
        parent = item.parent()
        idx = parent.indexOfChild(item)
        new_idx = idx + direction
        if 0 <= new_idx < parent.childCount():
            self.tree.blockSignals(True)
            taken = parent.takeChild(idx)
            parent.insertChild(new_idx, taken)
            self.tree.setCurrentItem(taken)
            self._refresh_order_column()
            self.tree.blockSignals(False)

    def _create_category_folder(self):
        if self.plugin.prompt_create_category_folder(parent=self):
            self._populate_tree()

    def _move_to_subfolder(self):
        item = self._require_module_item()
        if item and self.plugin.prompt_move_module_to_folder(item.data(0, Qt.UserRole), parent=self):
            self._populate_tree()

    def _save_and_apply(self):
        self._sync_tree_state_to_config()
        self.plugin._reload_all()
        self.accept()

class ProToolboxPlugin:
    """Pro Toolbox 主插件类。"""

    def __init__(self, iface):
        self.iface = iface
        self.plugin_dir = os.path.dirname(__file__)
        self.addons_dir = os.path.join(self.plugin_dir, "addons")
        self.config_path = os.path.join(self.addons_dir, "workspace_config.json")
        self.dock_widget = None
        self.action = None
        self.loaded_addons = []
        self.loaded_rel_ids = []
        self.broken_modules = {}
        self.search_keyword = ""
        self.tabs = None
        self.custom_tab_bar = None
        self.sidebar_frame = None
        self.sidebar_list = None
        self.sb_title = None
        self.lbl_status = None
        self.lbl_nav = None
        self.search_input = None
        self.btn_reload = None
        self.btn_manage = None
        self.btn_sidebar = None
        self.btn_quick_folder = None
        self.ws_combo = None
        self.lang_combo = None
        self._ensure_default_subfolders()
        self.config = self.load_config()

    def _ensure_default_subfolders(self):
        os.makedirs(self.addons_dir, exist_ok=True)
        for folder in DEFAULT_CATEGORY_FOLDERS:
            try:
                os.makedirs(os.path.join(self.addons_dir, folder), exist_ok=True)
            except Exception as exc:
                log_ignored("main.py:_ensure_default_subfolders", exc)

    def get_all_subfolders(self, include_empty=True):
        folders = []
        if not os.path.isdir(self.addons_dir):
            return folders
        for name in sorted(os.listdir(self.addons_dir)):
            full_p = os.path.join(self.addons_dir, name)
            if os.path.isdir(full_p) and not name.startswith(("_", ".")):
                if include_empty or any(
                    f.endswith(".py") and not f.startswith("_") for f in os.listdir(full_p)
                ):
                    folders.append(name)
        return folders

    def load_config(self):
        cfg = {
            "active_workspace": "🌟 全部模块 (All)",
            "active_nav": "all",
            "show_left_sidebar": True,
            "pinned_modules": ["01_auto_save.py", STUDIO_FILE],
            "disabled_modules": [],
            "custom_orders": {},
            "folder_aliases": {},
            "last_active_rel_id": "",
            "window_geometry": None,
            "is_floating": True,
            "dock_area": int(Qt.RightDockWidgetArea),
            "workspaces": {"🌟 全部模块 (All)": {"disabled": []}},
        }
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    cfg.update(data)
            except Exception as exc:
                log_ignored("main.py:load_config", exc)

        if str(cfg.get("active_nav", "all")).startswith("ws:"):
            cfg["active_nav"] = "all"
        if not isinstance(cfg.get("disabled_modules"), list):
            cfg["disabled_modules"] = []
        if not isinstance(cfg.get("pinned_modules"), list):
            cfg["pinned_modules"] = ["01_auto_save.py", STUDIO_FILE]
        if not isinstance(cfg.get("custom_orders"), dict):
            cfg["custom_orders"] = {}
        if not isinstance(cfg.get("folder_aliases"), dict):
            cfg["folder_aliases"] = {}

        self.config = cfg
        self.save_config()
        return cfg

    def save_config(self):
        os.makedirs(self.addons_dir, exist_ok=True)
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
        except Exception as exc:
            log_ignored("main.py:save_config", exc)

    def save_window_state(self):
        """持久化窗口坐标、尺寸、停靠状态及当前激活的模块标签页。"""
        if not self.dock_widget:
            return
        try:
            self.config["is_floating"] = bool(self.dock_widget.isFloating())
            area = self.iface.mainWindow().dockWidgetArea(self.dock_widget)
            if area != Qt.NoDockWidgetArea:
                self.config["dock_area"] = int(area)
            if not self.dock_widget.isMinimized():
                geom = self.dock_widget.geometry()
                if geom.width() > 100 and geom.height() > 100:
                    self.config["window_geometry"] = [geom.x(), geom.y(), geom.width(), geom.height()]
            if self.tabs is not None and 0 <= self.tabs.currentIndex() < len(self.loaded_rel_ids):
                self.config["last_active_rel_id"] = self.loaded_rel_ids[self.tabs.currentIndex()]
            self.save_config()
        except Exception as exc:
            log_ignored("main.py:save_window_state", exc)

    def _addon_sort_key(self, item):
        rel_id = item["rel_id"]
        if rel_id.endswith(STUDIO_FILE):
            return (999999, 999999, rel_id)
        default_ord = item.get("default_order", 99)
        user_ord = self.config.get("custom_orders", {}).get(rel_id, default_ord)
        return (user_ord, default_ord, rel_id)

    def _update_config_rel_id(self, old_rel_id, new_rel_id=None):
        """在移动或删除模块时，同步更新配置中的 rel_id 引用。"""
        for key in ("pinned_modules", "disabled_modules"):
            lst = self.config.get(key, [])
            if old_rel_id in lst:
                lst.remove(old_rel_id)
                if new_rel_id and new_rel_id not in lst:
                    lst.append(new_rel_id)
        orders = self.config.get("custom_orders", {})
        if old_rel_id in orders:
            val = orders.pop(old_rel_id)
            if new_rel_id:
                orders[new_rel_id] = val
        if self.config.get("last_active_rel_id") == old_rel_id:
            self.config["last_active_rel_id"] = new_rel_id or ""

    def _reload_all(self, discovered=None):
        """单次扫描并同步刷新导航栏与模块标签页，避免重复执行模块文件。"""
        discovered = discovered if discovered is not None else self.discover_all_addon_classes()
        self.refresh_navigation_ui(discovered=discovered)
        self.load_all_addons(discovered=discovered)

    def initGui(self):
        self.action = QAction(
            tr("🛠️ Pro Toolbox 生产提效工具箱 (Alt+T)", "🛠️ Pro Toolbox (Alt+T)"),
            self.iface.mainWindow(),
        )
        self.action.setIcon(self._plugin_icon())
        self.action.setShortcut(QKeySequence("Alt+T"))
        self.action.setToolTip(tr("打开/隐藏 Pro Toolbox 工具箱 (快捷键: Alt+T)", "Toggle Pro Toolbox (Shortcut: Alt+T)"))
        self.action.triggered.connect(self.toggle_window)
        self.iface.addPluginToMenu("Pro Toolbox", self.action)
        self.iface.addToolBarIcon(self.action)

    def unload(self):
        self.save_window_state()
        self.unload_all_addons()
        if self.action:
            self.iface.removePluginMenu("Pro Toolbox", self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action = None
        if self.dock_widget:
            self.iface.removeDockWidget(self.dock_widget)
            self.dock_widget.deleteLater()
            self.dock_widget = None

    def _plugin_icon(self):
        icon_path = os.path.join(self.plugin_dir, "icon.png")
        return QIcon(icon_path) if os.path.exists(icon_path) else QIcon()

    def _dock_title(self):
        return tr("Pro Toolbox 生产提效工具箱", "Pro Toolbox")

    def _status_text(self):
        err_cnt = len(self.broken_modules)
        base = tr(f"当前显示: {len(self.loaded_addons)} 个模块", f"Showing: {len(self.loaded_addons)}")
        if err_cnt:
            base += tr(f" (⚠️ {err_cnt} 个异常)", f" (⚠️ {err_cnt} errors)")
        return base

    def get_tab_rel_id(self, tab_idx):
        return self.loaded_rel_ids[tab_idx] if 0 <= tab_idx < len(self.loaded_rel_ids) else None

    def on_current_tab_changed(self, idx):
        if 0 <= idx < len(self.loaded_rel_ids):
            self.config["last_active_rel_id"] = self.loaded_rel_ids[idx]
            self.save_config()

    def on_search_text_changed(self, text):
        self.search_keyword = (text or "").strip().lower()
        self.load_all_addons()

    def on_main_tab_reordered(self, from_idx, to_idx):
        """同步主界面标签页拖拽后的排列顺序并持久化。"""
        if not (0 <= from_idx < len(self.loaded_rel_ids) and 0 <= to_idx < len(self.loaded_rel_ids)) or from_idx == to_idx:
            return
        self.loaded_rel_ids.insert(to_idx, self.loaded_rel_ids.pop(from_idx))
        self.loaded_addons.insert(to_idx, self.loaded_addons.pop(from_idx))

        custom_orders = self.config.setdefault("custom_orders", {})
        discovered = self.discover_all_addon_classes()
        discovered.sort(key=self._addon_sort_key)
        all_ids = [d["rel_id"] for d in discovered]

        visible_set = set(self.loaded_rel_ids)
        vis_iter = iter(self.loaded_rel_ids)
        merged = [next(vis_iter) if r_id in visible_set else r_id for r_id in all_ids]
        for rank, r_id in enumerate(merged):
            if not r_id.endswith(STUDIO_FILE):
                custom_orders[r_id] = (rank + 1) * 10
        self.save_config()

    def apply_language(self, discovered=None):
        if self.action:
            self.action.setText(tr("🛠️ Pro Toolbox 生产提效工具箱 (Alt+T)", "🛠️ Pro Toolbox (Alt+T)"))
            self.action.setToolTip(tr("打开/隐藏 Pro Toolbox 工具箱 (快捷键: Alt+T)", "Toggle Pro Toolbox (Shortcut: Alt+T)"))
        if self.dock_widget:
            self.dock_widget.setWindowTitle(self._dock_title())
        if self.lbl_status:
            self.lbl_status.setText(self._status_text())
        if self.lbl_nav:
            self.lbl_nav.setText(tr("🧭 当前视图:", "🧭 View:"))
        if self.search_input:
            self.search_input.setPlaceholderText(tr("🔍 搜索模块名称/文件名...", "🔍 Search modules..."))
        if self.sb_title:
            self.sb_title.setText(tr("📑 分类书签", "📑 Category Bookmarks"))
        if self.btn_manage:
            self.btn_manage.setText(tr("⚙️ 模块与分类管理", "⚙️ Module Manager"))
        if self.btn_sidebar:
            shown = self.config.get("show_left_sidebar", True)
            self.btn_sidebar.setText(
                tr("◀ 收起左侧书签" if shown else "▶ 展开左侧书签", "◀ Hide Bookmarks" if shown else "▶ Show Bookmarks")
            )
        if self.btn_reload:
            self.btn_reload.setText(tr("🔄 重新扫描加载", "🔄 Rescan & Reload"))
        if self.btn_quick_folder:
            self.btn_quick_folder.setText(tr("➕ 新建分类文件夹", "➕ New Folder"))
        self.refresh_navigation_ui(discovered=discovered)

    def on_language_changed(self, index):
        lang = LANG_ZH if index == 1 else LANG_EN
        if not set_language(lang):
            return
        discovered = self.discover_all_addon_classes()
        self.apply_language(discovered=discovered)
        self.load_all_addons(discovered=discovered)
        self.iface.messageBar().pushMessage(
            tr("语言已切换", "Language switched"),
            tr("已切换为中文界面", "Switched to English interface"),
            level=Qgis.Success,
            duration=3,
        )

    def _on_floating_changed(self, is_floating):
        if not self.dock_widget:
            return
        was_visible = self.dock_widget.isVisible()
        flags = (
            Qt.Window | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint | Qt.WindowCloseButtonHint
            if is_floating
            else Qt.Widget
        )
        self.dock_widget.setWindowFlags(flags)
        if is_floating:
            _apply_windows_taskbar_style(self.dock_widget)
        if was_visible:
            self.dock_widget.show()
        self.save_window_state()

    def toggle_window(self):
        if not self.dock_widget:
            self.build_ui()
            is_floating = bool(self.config.get("is_floating", True))
            dock_area = Qt.DockWidgetArea(int(self.config.get("dock_area", int(Qt.RightDockWidgetArea))))

            self.dock_widget.blockSignals(True)
            self.iface.addDockWidget(dock_area, self.dock_widget)
            self.dock_widget.setFloating(is_floating)
            if is_floating:
                self.dock_widget.setWindowFlags(
                    Qt.Window | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint | Qt.WindowCloseButtonHint
                )
                _apply_windows_taskbar_style(self.dock_widget)
            geom = self.config.get("window_geometry")
            if isinstance(geom, list) and len(geom) == 4 and is_floating:
                self.dock_widget.setGeometry(int(geom[0]), int(geom[1]), int(geom[2]), int(geom[3]))
            self.dock_widget.blockSignals(False)
            self.dock_widget.topLevelChanged.connect(self._on_floating_changed)
            self.dock_widget.show()
            self.dock_widget.raise_()
            self.dock_widget.activateWindow()
            return

        if self.dock_widget.isMinimized():
            self.dock_widget.showNormal()
            self.dock_widget.raise_()
            self.dock_widget.activateWindow()
        elif self.dock_widget.isVisible():
            self.save_window_state()
            self.dock_widget.hide()
        else:
            if self.dock_widget.isFloating():
                _apply_windows_taskbar_style(self.dock_widget)
            self.dock_widget.show()
            self.dock_widget.raise_()
            self.dock_widget.activateWindow()

    def build_ui(self):
        self.dock_widget = StatefulDockWidget(self, self._dock_title(), self.iface.mainWindow())
        self.dock_widget.setAllowedAreas(Qt.AllDockWidgetAreas)
        self.dock_widget.setWindowIcon(self._plugin_icon())

        main_container = QWidget()
        main_layout = QVBoxLayout(main_container)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(5)

        row1 = QHBoxLayout()
        row1.setSpacing(6)
        self.btn_reload = QPushButton(tr("🔄 重新扫描加载", "🔄 Rescan & Reload"))
        self.btn_reload.setStyleSheet("padding: 4px 10px; font-weight: bold;")
        self.btn_reload.clicked.connect(self.rescan_all)

        self.btn_manage = QPushButton(tr("⚙️ 模块与分类管理", "⚙️ Module Manager"))
        self.btn_manage.setStyleSheet("padding: 4px 10px; font-weight: bold; color: #1565C0;")
        self.btn_manage.clicked.connect(self.open_module_manager)

        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["🌐 English", "🌐 中文界面"])
        self.lang_combo.setCurrentIndex(1 if current_language() == LANG_ZH else 0)
        self.lang_combo.setMinimumWidth(98)
        self.lang_combo.activated.connect(self.on_language_changed)

        self.lbl_status = QLabel(self._status_text())
        self.lbl_status.setStyleSheet("color: #555; font-size: 12px;")

        row1.addWidget(self.btn_reload)
        row1.addWidget(self.btn_manage)
        row1.addStretch()
        row1.addWidget(self.lbl_status)
        row1.addWidget(self.lang_combo)
        main_layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(6)
        shown = self.config.get("show_left_sidebar", True)
        self.btn_sidebar = QPushButton(
            tr("◀ 收起左侧书签" if shown else "▶ 展开左侧书签", "◀ Hide Bookmarks" if shown else "▶ Show Bookmarks")
        )
        self.btn_sidebar.setStyleSheet("padding: 4px 10px; font-weight: bold; color: #2E7D32;")
        self.btn_sidebar.clicked.connect(self.toggle_left_sidebar)

        self.lbl_nav = QLabel(tr("🧭 当前视图:", "🧭 View:"))
        self.lbl_nav.setStyleSheet("font-weight: bold; color: #333;")

        # 成熟软件做法：收起时固定按比例紧凑显示，不被超长分类名撑宽；点开下拉列表时自动加宽显示全称
        self.ws_combo = QComboBox()
        self.ws_combo.setMinimumWidth(115)
        self.ws_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.ws_combo.setMinimumContentsLength(10)
        self.ws_combo.view().setTextElideMode(Qt.ElideNone)
        self.ws_combo.setStyleSheet("padding: 3px 6px; font-weight: bold;")
        self.ws_combo.currentIndexChanged.connect(self.on_top_combo_switched)

        # 搜索框保证最小可读宽度，并与下拉框按 3:4 比例协同弹性伸缩
        self.search_input = QLineEdit()
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setPlaceholderText(tr("🔍 搜索模块名称/文件名...", "🔍 Search modules..."))
        self.search_input.setMinimumWidth(175)
        self.search_input.setStyleSheet("padding: 3px 6px; border: 1px solid #CBD5E1; border-radius: 4px;")
        self.search_input.textChanged.connect(self.on_search_text_changed)

        row2.addWidget(self.btn_sidebar)
        row2.addWidget(self.lbl_nav)
        row2.addWidget(self.ws_combo, 3)  # 下拉框占 3 份弹性空间（约搜索框的四分之三）
        row2.addWidget(self.search_input, 4)  # 搜索框占 4 份弹性空间，更宽敞
        main_layout.addLayout(row2)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(6)

        self.sidebar_frame = QFrame()
        self.sidebar_frame.setFixedWidth(182)
        self.sidebar_frame.setStyleSheet(
            "QFrame { background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 5px; }")
        sb_layout = QVBoxLayout(self.sidebar_frame)
        sb_layout.setContentsMargins(4, 6, 4, 6)
        sb_layout.setSpacing(4)

        self.sb_title = QLabel(tr("📑 分类书签", "📑 Category Bookmarks"))
        self.sb_title.setStyleSheet(
            "font-weight: bold; color: #1E293B; font-size: 12px; border: none; padding: 2px 4px;")
        sb_layout.addWidget(self.sb_title)

        self.sidebar_list = DropSidebarList(self)
        self.sidebar_list.setStyleSheet(
            "QListWidget { background: transparent; border: none; font-size: 12px; }"
            "QListWidget::item { padding: 7px 6px; border-radius: 4px; margin-bottom: 2px; color: #334155; }"
            "QListWidget::item:selected { background: #1976D2; color: white; font-weight: bold; }"
            "QListWidget::item:hover:!selected { background: #E2E8F0; }"
        )
        self.sidebar_list.currentRowChanged.connect(self.on_sidebar_row_changed)
        sb_layout.addWidget(self.sidebar_list, 1)

        self.btn_quick_folder = QPushButton(tr("➕ 新建分类文件夹", "➕ New Folder"))
        self.btn_quick_folder.setStyleSheet(
            "QPushButton { background: #E2E8F0; color: #1E293B; font-weight: bold; padding: 5px; border-radius: 4px; border: none; }"
            "QPushButton:hover { background: #CBD5E1; }"
        )
        self.btn_quick_folder.clicked.connect(lambda: self.prompt_create_category_folder())
        sb_layout.addWidget(self.btn_quick_folder)
        self.sidebar_frame.setVisible(shown)

        self.tabs = QTabWidget()
        self.custom_tab_bar = DraggableTabBar(self, self.tabs)
        self.tabs.setTabBar(self.custom_tab_bar)
        self.tabs.setMovable(True)
        self.tabs.setTabPosition(QTabWidget.North)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.currentChanged.connect(self.on_current_tab_changed)

        body.addWidget(self.sidebar_frame)
        body.addWidget(self.tabs, 1)
        main_layout.addLayout(body, 1)

        self.dock_widget.setWidget(main_container)
        # 兼顾小屏幕显示器：保持紧凑友好的初始宽高
        self.dock_widget.resize(700 if shown else 520, 660)
        self._reload_all()

    def move_module_file(self, rel_id, target_folder):
        """移动模块文件至指定分类目录，并同步更新配置中的路径引用。"""
        if rel_id.endswith(STUDIO_FILE) and target_folder != "":
            QMessageBox.information(
                self.dock_widget,
                tr("提示", "Notice"),
                tr("99_module_studio 模块工坊需保留在根目录。", "99_module_studio must remain in the root directory."),
            )
            return None

        old_abs = os.path.join(self.addons_dir, rel_id)
        if not os.path.exists(old_abs):
            return None

        fname = os.path.basename(rel_id)
        if target_folder:
            target_dir = os.path.join(self.addons_dir, target_folder)
            os.makedirs(target_dir, exist_ok=True)
            new_abs = os.path.join(target_dir, fname)
            new_rel_id = f"{target_folder}/{fname}"
        else:
            new_abs = os.path.join(self.addons_dir, fname)
            new_rel_id = fname

        if os.path.abspath(old_abs) == os.path.abspath(new_abs):
            return new_rel_id

        if os.path.exists(new_abs):
            reply = QMessageBox.question(
                self.dock_widget,
                tr("目标文件已存在", "Target File Exists"),
                tr(
                    f"目标位置已存在同名文件 [{new_rel_id}]，是否覆盖？",
                    f"Target [{new_rel_id}] already exists. Overwrite?",
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return None

        try:
            shutil.move(old_abs, new_abs)
            self._update_config_rel_id(rel_id, new_rel_id)
            self.save_config()
            return new_rel_id
        except Exception as exc:
            QMessageBox.critical(self.dock_widget, tr("移动模块失败", "Failed to Move Module"), str(exc))
            return None

    def prompt_delete_module_file(self, rel_id, parent=None):
        parent_w = parent or self.dock_widget
        if rel_id.endswith(STUDIO_FILE):
            QMessageBox.information(
                parent_w,
                tr("提示", "Notice"),
                tr("99_module_studio 为系统组件，不可删除。", "99_module_studio is a built-in component and cannot be deleted."),
            )
            return False

        abs_path = os.path.join(self.addons_dir, rel_id)
        if not os.path.exists(abs_path):
            return False

        reply = QMessageBox.question(
            parent_w,
            tr("确认删除模块", "Confirm Delete Module"),
            tr(
                f"确定要从磁盘删除模块文件 [{rel_id}] 吗？\n（若仅需隐藏模块，可在管理窗口中取消勾选）",
                f"Are you sure you want to delete [{rel_id}] from disk?\n(To hide it temporarily, uncheck it in Module Manager)",
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return False

        try:
            self.unload_all_addons()
            os.remove(abs_path)
            self.broken_modules.pop(rel_id, None)
            self._update_config_rel_id(rel_id, None)
            self.save_config()
            self._reload_all()
            return True
        except Exception as exc:
            QMessageBox.critical(parent_w, tr("删除失败", "Delete Failed"), str(exc))
            self.load_all_addons()
            return False

    def handle_module_dropped_to_nav(self, rel_id, nav_id):
        if nav_id == "pin:only":
            pinned = self.config.setdefault("pinned_modules", [])
            if rel_id not in pinned:
                pinned.append(rel_id)
                self.save_config()
                self._reload_all()
                self.iface.messageBar().pushMessage(
                    tr("全局常驻", "Global Pin"),
                    tr(f"已将模块设为全局常驻: {os.path.basename(rel_id)}", f"Pinned module globally: {os.path.basename(rel_id)}"),
                    level=Qgis.Info,
                    duration=3,
                )
            return

        if nav_id.startswith("cat:"):
            target_folder = "" if nav_id[4:] == "__root__" else nav_id[4:]
            if self.move_module_file(rel_id, target_folder):
                disp = format_folder_display(target_folder, self.config)
                self.config["active_nav"] = nav_id
                self.save_config()
                self._reload_all()
                self.iface.messageBar().pushMessage(
                    tr("分类已更新", "Category Updated"),
                    tr(f"已移动模块: {os.path.basename(rel_id)} -> {disp}", f"Moved module: {os.path.basename(rel_id)} -> {disp}"),
                    level=Qgis.Info,
                    duration=3,
                )

    def handle_external_py_dropped(self, py_files, nav_id):
        target_folder = ""
        if nav_id.startswith("cat:"):
            cat = nav_id[4:]
            target_folder = "" if cat == "__root__" else cat

        target_dir = os.path.join(self.addons_dir, target_folder) if target_folder else self.addons_dir
        os.makedirs(target_dir, exist_ok=True)

        installed, skipped, ignored_prefix = [], [], []
        for src_path in py_files:
            fname = os.path.basename(src_path)
            if fname.startswith("_"):
                ignored_prefix.append(fname)
                continue
            dst_path = os.path.join(target_dir, fname)
            try:
                if os.path.exists(dst_path) and os.path.abspath(src_path) != os.path.abspath(dst_path):
                    reply = QMessageBox.question(
                        self.dock_widget,
                        tr("文件已存在", "File Exists"),
                        tr(f"模块文件 [{fname}] 已存在，是否覆盖？", f"Module file [{fname}] already exists. Overwrite?"),
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No,
                    )
                    if reply != QMessageBox.Yes:
                        skipped.append(fname)
                        continue
                if os.path.abspath(src_path) != os.path.abspath(dst_path):
                    shutil.copy2(src_path, dst_path)
                installed.append(fname)
            except Exception as exc:
                log_ignored("main.py:handle_external_py_dropped", exc)
                skipped.append(fname)

        if ignored_prefix:
            QMessageBox.warning(
                self.dock_widget,
                tr("部分文件被跳过", "Some Files Skipped"),
                tr(
                    f"以下文件以下划线“_”开头，会被模块扫描器忽略，未导入：\n{', '.join(ignored_prefix)}",
                    f"Files starting with '_' are ignored by the scanner and were not imported:\n{', '.join(ignored_prefix)}",
                ),
            )

        if installed:
            if nav_id.startswith("cat:"):
                self.config["active_nav"] = nav_id
                self.save_config()
            self._reload_all()
            disp = format_folder_display(target_folder, self.config)
            msg = tr(f"已导入模块: {', '.join(installed)} -> {disp}", f"Imported: {', '.join(installed)} -> {disp}")
            if skipped:
                msg += tr(f"（跳过: {', '.join(skipped)}）", f" (Skipped: {', '.join(skipped)})")
            self.iface.messageBar().pushMessage(tr("模块已导入", "Module Imported"), msg, level=Qgis.Success, duration=3)

    def prompt_create_category_folder(self, parent=None):
        parent_w = parent or self.dock_widget
        name, ok = QInputDialog.getText(
            parent_w,
            tr("新建分类文件夹", "New Category Folder"),
            tr("请输入分类名称（支持“中文名 | English Name”双语格式）：", "Enter folder name (supports 'Chinese | English' bilingual format):"),
        )
        if not ok:
            return None

        clean_folder, alias_entry, err = _sanitize_folder_input(name)
        if err:
            QMessageBox.warning(parent_w, tr("名称无效", "Invalid Name"), err)
            return None

        try:
            os.makedirs(os.path.join(self.addons_dir, clean_folder), exist_ok=True)
        except Exception as exc:
            QMessageBox.critical(parent_w, tr("创建失败", "Creation Failed"), str(exc))
            return None

        if alias_entry:
            self.config.setdefault("folder_aliases", {})[clean_folder] = alias_entry
        self.config["active_nav"] = f"cat:{clean_folder}"
        self.save_config()
        self._reload_all()
        return clean_folder

    def prompt_rename_category_folder(self, old_folder):
        if not old_folder:
            return
        cur_alias = self.config.get("folder_aliases", {}).get(old_folder)
        if isinstance(cur_alias, dict):
            default_text = f"{cur_alias.get('zh', old_folder)} | {cur_alias.get('en', old_folder)}"
        elif old_folder in BUILTIN_FOLDER_I18N:
            zh_n, en_n = BUILTIN_FOLDER_I18N[old_folder]
            default_text = f"{zh_n} | {en_n}"
        else:
            default_text = old_folder

        new_text, ok = QInputDialog.getText(
            self.dock_widget,
            tr("重命名分类文件夹", "Rename Category Folder"),
            tr("请输入新名称（支持“中文名 | English Name”双语格式）：", "Enter new name (supports 'Chinese | English' bilingual format):"),
            text=default_text,
        )
        if not ok:
            return

        new_folder, alias_entry, err = _sanitize_folder_input(new_text)
        if err:
            QMessageBox.warning(self.dock_widget, tr("名称无效", "Invalid Name"), err)
            return

        old_dir = os.path.join(self.addons_dir, old_folder)
        new_dir = os.path.join(self.addons_dir, new_folder)

        try:
            if os.path.abspath(old_dir) != os.path.abspath(new_dir):
                if os.path.exists(new_dir):
                    QMessageBox.warning(self.dock_widget, tr("提示", "Notice"), tr("同名文件夹已存在。", "A folder with this name already exists."))
                    return
                os.rename(old_dir, new_dir)

                prefix, new_prefix = f"{old_folder}/", f"{new_folder}/"
                for key in ("pinned_modules", "disabled_modules"):
                    self.config[key] = [
                        (new_prefix + x[len(prefix):] if x.startswith(prefix) else x)
                        for x in self.config.get(key, [])
                    ]
                self.config["custom_orders"] = {
                    (new_prefix + k[len(prefix):] if k.startswith(prefix) else k): v
                    for k, v in self.config.get("custom_orders", {}).items()
                }
                last_rel = self.config.get("last_active_rel_id", "")
                if last_rel.startswith(prefix):
                    self.config["last_active_rel_id"] = new_prefix + last_rel[len(prefix):]

            aliases = self.config.setdefault("folder_aliases", {})
            aliases.pop(old_folder, None)
            if alias_entry:
                aliases[new_folder] = alias_entry
            if self.config.get("active_nav") == f"cat:{old_folder}":
                self.config["active_nav"] = f"cat:{new_folder}"

            self.save_config()
            self._reload_all()
        except Exception as exc:
            QMessageBox.critical(self.dock_widget, tr("重命名失败", "Rename Failed"), str(exc))

    def prompt_delete_category_folder(self, folder_name):
        if not folder_name:
            return
        folder_dir = os.path.join(self.addons_dir, folder_name)
        if not os.path.isdir(folder_dir):
            return

        py_files = [f for f in os.listdir(folder_dir) if f.endswith(".py") and not f.startswith("_")]
        disp = format_folder_display(folder_name, self.config)
        reply = QMessageBox.question(
            self.dock_widget,
            tr("确认删除分类", "Confirm Delete Category"),
            tr(
                f"确定删除分类文件夹 [{disp}] 吗？\n文件夹内的 {len(py_files)} 个 .py 模块文件将自动移回 addons 根目录。",
                f"Delete category folder [{disp}]?\nAll {len(py_files)} .py module files inside will be moved back to the addons/ root directory.",
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        failed = []
        for fname in py_files:
            if not self.move_module_file(f"{folder_name}/{fname}", ""):
                failed.append(fname)

        if failed:
            QMessageBox.warning(
                self.dock_widget,
                tr("已中止删除分类", "Category Deletion Aborted"),
                tr(
                    f"以下模块未能移回根目录，为防止误删，分类文件夹已保留：\n{', '.join(failed)}",
                    f"The following modules could not be moved to root; folder kept to prevent data loss:\n{', '.join(failed)}",
                ),
            )
            self._reload_all()
            return

        pycache = os.path.join(folder_dir, "__pycache__")
        if os.path.isdir(pycache):
            shutil.rmtree(pycache, ignore_errors=True)
        try:
            os.rmdir(folder_dir)
        except OSError:
            QMessageBox.information(
                self.dock_widget,
                tr("目录非空已保留", "Non-Empty Folder Kept"),
                tr(
                    f"所有模块已移回根目录，但 [{disp}] 内仍有其他文件或子目录，已保留该目录供手动清理。",
                    f"All modules were moved to root, but [{disp}] still contains other files and was kept for manual cleanup.",
                ),
            )
            self._reload_all()
            return

        self.config.get("folder_aliases", {}).pop(folder_name, None)
        if self.config.get("active_nav") == f"cat:{folder_name}":
            self.config["active_nav"] = "all"
        self.save_config()
        self._reload_all()

    def prompt_move_module_to_folder(self, rel_id, parent=None):
        parent_w = parent or self.dock_widget
        root_opt = tr("📂 [移回 addons 根目录]", "📂 [Move to addons/ Root]")
        folders = [root_opt] + self.get_all_subfolders(include_empty=True)

        choice, ok = QInputDialog.getItem(
            parent_w,
            tr("移动至分类文件夹", "Move to Category Folder"),
            tr("请选择目标分类文件夹（或直接输入新文件夹名称）：", "Select target category folder (or type a new folder name):"),
            folders,
            1 if len(folders) > 1 else 0,
            True,
        )
        if not ok or not choice.strip():
            return False

        if choice.strip() == root_opt:
            target = ""
        else:
            target, alias_entry, err = _sanitize_folder_input(choice)
            if err:
                QMessageBox.warning(parent_w, tr("名称无效", "Invalid Name"), err)
                return False
            if alias_entry:
                self.config.setdefault("folder_aliases", {})[target] = alias_entry

        if self.move_module_file(rel_id, target):
            self._reload_all()
            return True
        return False

    def on_sidebar_item_double_clicked(self, item):
        nav_id = item.data(Qt.UserRole) if item else None
        if nav_id and nav_id.startswith("cat:"):
            folder = nav_id[4:]
            if folder and folder != "__root__":
                self.prompt_rename_category_folder(folder)

    def on_sidebar_context_menu(self, pos):
        item = self.sidebar_list.itemAt(pos)
        menu = QMenu(self.sidebar_list)
        menu.addAction(tr("➕ 新建分类文件夹...", "➕ New Category Folder...")).triggered.connect(
            lambda: self.prompt_create_category_folder()
        )

        nav_id = item.data(Qt.UserRole) if item else None
        if nav_id and nav_id.startswith("cat:"):
            folder = nav_id[4:]
            target_folder = "" if folder == "__root__" else folder
            folder_abs = os.path.join(self.addons_dir, target_folder) if target_folder else self.addons_dir

            menu.addSeparator()
            assign_menu = menu.addMenu(tr("☑️ 勾选包含的模块", "☑️ Assign Modules"))
            for info in self.discover_all_addon_classes():
                rel_id = info["rel_id"]
                if rel_id.endswith(STUDIO_FILE):
                    continue
                act = QAction(getattr(info["cls"], "title", info["cls"].__name__), assign_menu)
                act.setCheckable(True)
                act.setChecked(info["category"] == target_folder)
                act.triggered.connect(
                    lambda checked, r=rel_id, t=target_folder: self._reload_all() if self.move_module_file(r, t if checked else "") else None
                )
                assign_menu.addAction(act)

            def _import_here(checked=False, n_id=nav_id):
                files, _ = QFileDialog.getOpenFileNames(
                    self.dock_widget, tr("选择要导入的 .py 模块文件", "Select .py Module Files"), "", "Python Addon Files (*.py)"
                )
                if files:
                    self.handle_external_py_dropped(files, n_id)

            menu.addAction(tr("📥 导入外部 .py 模块至此分类...", "📥 Import .py into Category...")).triggered.connect(_import_here)
            if target_folder:
                menu.addAction(tr("✏️ 重命名分类...", "✏️ Rename Category...")).triggered.connect(
                    lambda: self.prompt_rename_category_folder(target_folder)
                )
            menu.addAction(tr("📂 在文件管理器中打开", "📂 Open in System Explorer")).triggered.connect(
                lambda: open_in_system_explorer(folder_abs)
            )
            if target_folder:
                menu.addSeparator()
                menu.addAction(tr("🗑️ 删除分类 (保留模块文件)...", "🗑️ Delete Category (Keep Module Files)...")).triggered.connect(
                    lambda: self.prompt_delete_category_folder(target_folder)
                )
        else:
            menu.addSeparator()
            menu.addAction(tr("📂 打开 addons 目录", "📂 Open addons/ Directory")).triggered.connect(
                lambda: open_in_system_explorer(self.addons_dir)
            )

        menu.exec_(self.sidebar_list.mapToGlobal(pos))

    def show_module_tab_context_menu(self, rel_id, global_pos):
        menu = QMenu(self.tabs)
        pinned = self.config.setdefault("pinned_modules", [])
        is_pinned = rel_id in pinned

        def _toggle_pin():
            if rel_id in pinned:
                pinned.remove(rel_id)
            else:
                pinned.append(rel_id)
            self.save_config()
            self._reload_all()

        menu.addAction(
            tr("📌 取消全局常驻" if is_pinned else "📌 设为全局常驻", "📌 Unpin from Global" if is_pinned else "📌 Pin Globally")
        ).triggered.connect(_toggle_pin)

        move_menu = menu.addMenu(tr("📁 移动至其他分类", "📁 Move to Category"))
        for folder in [""] + self.get_all_subfolders(include_empty=True):
            act = move_menu.addAction(format_folder_display(folder, self.config))
            act.triggered.connect(
                lambda checked=False, f=folder: self._reload_all() if self.move_module_file(rel_id, f) else None
            )

        menu.addSeparator()
        abs_file = os.path.join(self.addons_dir, rel_id)
        menu.addAction(tr("📂 在文件管理器中定位文件", "📂 Reveal in System Explorer")).triggered.connect(
            lambda: open_in_system_explorer(abs_file, select_file=True)
        )
        if not rel_id.endswith(STUDIO_FILE):
            menu.addSeparator()
            menu.addAction(tr("🗑️ 从磁盘删除该模块 (.py)...", "🗑️ Delete Module (.py) from Disk...")).triggered.connect(
                lambda: self.prompt_delete_module_file(rel_id)
            )
        menu.exec_(global_pos)

    def refresh_navigation_ui(self, discovered=None):
        if self.ws_combo is None or self.sidebar_list is None:
            return

        self.ws_combo.blockSignals(True)
        self.sidebar_list.blockSignals(True)
        self.ws_combo.clear()
        self.sidebar_list.clear()

        discovered = discovered if discovered is not None else self.discover_all_addon_classes()
        disabled_set = set(self.config.get("disabled_modules", []))
        enabled = [d for d in discovered if d["rel_id"] not in disabled_set]

        cat_counts = {}
        for item in enabled:
            cat_counts[item["category"]] = cat_counts.get(item["category"], 0) + 1

        pinned_set = set(self.config.get("pinned_modules", []))
        pinned_cnt = sum(1 for d in enabled if d["rel_id"] in pinned_set or d["rel_id"].endswith(STUDIO_FILE))

        nav_entries = [
            ("all", tr(f"🌟 全部工具 ({len(enabled)})", f"🌟 All Tools ({len(enabled)})")),
            ("pin:only", tr(f"📌 全局常驻 ({pinned_cnt})", f"📌 Pinned Core ({pinned_cnt})")),
        ]
        for folder in self.get_all_subfolders(include_empty=True):
            nav_entries.append((f"cat:{folder}", f"📁 {format_folder_display(folder, self.config)} ({cat_counts.get(folder, 0)})"))
        nav_entries.append((
            "cat:__root__",
            tr(f"📂 根目录未归类 ({cat_counts.get('', 0)})", f"📂 Root Uncategorized ({cat_counts.get('', 0)})"),
        ))

        active_nav = self.config.get("active_nav", "all")
        if not any(nid == active_nav for nid, _ in nav_entries):
            active_nav = "all"
            self.config["active_nav"] = "all"
            self.save_config()

        selected_idx = 0
        fm = self.ws_combo.fontMetrics()
        max_popup_width = 220

        for idx, (nav_id, label) in enumerate(nav_entries):
            self.ws_combo.addItem(label, nav_id)
            # 为下拉项设置悬停提示，收起状态遇到超长文件夹名时鼠标放上去也能看全称
            self.ws_combo.setItemData(idx, label, Qt.ToolTipRole)
            max_popup_width = max(max_popup_width, fm.horizontalAdvance(label) + 48)

            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, nav_id)
            item.setToolTip(tr(
                f"{label}\n支持拖入模块归类，或右键打开管理菜单",
                f"{label}\nDrop module tabs here to categorize, or right-click for options",
            ))
            self.sidebar_list.addItem(item)
            if nav_id == active_nav:
                selected_idx = idx

        # 让下拉弹出面板根据最长文件夹名自动加宽（上限 520px），而收起状态的按钮本体保持紧凑
        self.ws_combo.view().setMinimumWidth(min(max_popup_width, 520))

        if nav_entries:
            self.ws_combo.setCurrentIndex(selected_idx)
            self.sidebar_list.setCurrentRow(selected_idx)
            self.ws_combo.setToolTip(nav_entries[selected_idx][1])

        self.ws_combo.blockSignals(False)
        self.sidebar_list.blockSignals(False)

    def on_top_combo_switched(self, idx):
        nav_id = self.ws_combo.itemData(idx) if (self.ws_combo and idx >= 0) else None
        if nav_id:
            self._activate_nav(nav_id, sync_sidebar=True, sync_combo=False)

    def on_sidebar_row_changed(self, row):
        item = self.sidebar_list.item(row) if (self.sidebar_list and row >= 0) else None
        nav_id = item.data(Qt.UserRole) if item else None
        if nav_id:
            self._activate_nav(nav_id, sync_sidebar=False, sync_combo=True)

    def _activate_nav(self, nav_id, sync_sidebar=True, sync_combo=True):
        self.config["active_nav"] = nav_id
        self.save_config()

        if sync_combo and self.ws_combo is not None:
            self.ws_combo.blockSignals(True)
            for i in range(self.ws_combo.count()):
                if self.ws_combo.itemData(i) == nav_id:
                    self.ws_combo.setCurrentIndex(i)
                    break
            self.ws_combo.blockSignals(False)

        if sync_sidebar and self.sidebar_list is not None:
            self.sidebar_list.blockSignals(True)
            for i in range(self.sidebar_list.count()):
                if self.sidebar_list.item(i).data(Qt.UserRole) == nav_id:
                    self.sidebar_list.setCurrentRow(i)
                    break
            self.sidebar_list.blockSignals(False)

        self.load_all_addons()

    def toggle_left_sidebar(self):
        new_val = not self.config.get("show_left_sidebar", True)
        self.config["show_left_sidebar"] = new_val
        self.save_config()
        if self.sidebar_frame is not None:
            self.sidebar_frame.setVisible(new_val)
        if self.btn_sidebar is not None:
            self.btn_sidebar.setText(
                tr("◀ 收起左侧书签" if new_val else "▶ 展开左侧书签", "◀ Hide Bookmarks" if new_val else "▶ Show Bookmarks")
            )

    def rescan_all(self):
        self._ensure_default_subfolders()
        self._reload_all()

    def open_module_manager(self):
        ModuleManagerDialog(self).exec_()

    def unload_all_addons(self):
        for addon in self.loaded_addons:
            try:
                addon.unload()
            except Exception as exc:
                log_ignored(f"main.py:unload:{getattr(addon, 'title', addon)}", exc)
        self.loaded_addons.clear()
        self.loaded_rel_ids.clear()
        if self.tabs is not None:
            self.tabs.blockSignals(True)
            while self.tabs.count():
                widget = self.tabs.widget(0)
                self.tabs.removeTab(0)
                if widget is not None:
                    widget.deleteLater()
            self.tabs.blockSignals(False)

    def discover_all_addon_classes(self):
        i18n_mod, base_mod = _ensure_core_modules()
        tr_fn = i18n_mod.tr
        base_cls = base_mod.BaseAddon

        self.broken_modules.clear()
        os.makedirs(self.addons_dir, exist_ok=True)
        py_files = []
        for entry in sorted(os.listdir(self.addons_dir)):
            full_path = os.path.join(self.addons_dir, entry)
            if os.path.isfile(full_path):
                if entry.endswith(".py") and not entry.startswith("_"):
                    py_files.append(("", full_path, entry))
            elif os.path.isdir(full_path) and not entry.startswith(("_", ".")):
                for sub in sorted(os.listdir(full_path)):
                    if sub.endswith(".py") and not sub.startswith("_"):
                        py_files.append((entry, os.path.join(full_path, sub), f"{entry}/{sub}"))

        discovered = []
        for category, filepath, rel_id in py_files:
            safe_id = rel_id[:-3].replace("/", "_").replace("\\", "_")
            mod_name = f"qgis_pro_addon_{safe_id}"
            try:
                spec = importlib.util.spec_from_file_location(mod_name, filepath)
                if spec is None or spec.loader is None:
                    continue
                module = importlib.util.module_from_spec(spec)
                module.tr = tr_fn
                module.BaseAddon = base_cls
                module.current_language = i18n_mod.current_language
                module.language_label = i18n_mod.language_label
                module.set_language = i18n_mod.set_language
                spec.loader.exec_module(module)

                for _, obj in inspect.getmembers(module, inspect.isclass):
                    if getattr(obj, "_is_pro_addon", False) and obj is not base_cls and obj.__name__ != "BaseAddon":
                        discovered.append({
                            "cls": obj,
                            "category": category,
                            "filepath": filepath,
                            "rel_id": rel_id,
                            "default_order": getattr(obj, "order", 99),
                        })
            except Exception as exc:
                self.broken_modules[rel_id] = traceback.format_exc()
                self.iface.messageBar().pushMessage(
                    tr_fn("模块读取失败 (可在管理器查看详情)", "Failed to read addon (See Manager for details)"),
                    f"{rel_id}: {exc}",
                    level=Qgis.Warning,
                    duration=5,
                )
        return discovered

    def load_all_addons(self, discovered=None):
        if self.tabs is None:
            return
        target_rel_id = self.config.get("last_active_rel_id", "")
        self.unload_all_addons()
        discovered = list(discovered) if discovered is not None else self.discover_all_addon_classes()
        discovered.sort(key=self._addon_sort_key)

        active_nav = self.config.get("active_nav", "all")
        pinned_set = set(self.config.get("pinned_modules", []))
        disabled_set = set(self.config.get("disabled_modules", []))
        enabled = [d for d in discovered if d["rel_id"] not in disabled_set]

        if self.search_keyword:
            kw = self.search_keyword
            filtered = [
                d for d in enabled
                if kw in getattr(d["cls"], "title", d["cls"].__name__).lower()
                   or kw in d["rel_id"].lower()
                   or kw in format_folder_display(d["category"], self.config).lower()
            ]
        elif active_nav.startswith("cat:"):
            target_cat = "" if active_nav[4:] == "__root__" else active_nav[4:]
            filtered = [
                d for d in enabled
                if d["category"] == target_cat or d["rel_id"] in pinned_set or d["rel_id"].endswith(STUDIO_FILE)
            ]
        elif active_nav == "pin:only":
            filtered = [
                d for d in enabled
                if d["rel_id"] in pinned_set or d["rel_id"].endswith(STUDIO_FILE)
            ]
        else:
            filtered = enabled

        self.tabs.blockSignals(True)
        restore_idx = 0
        for info in filtered:
            cls = info["cls"]
            rel_id = info["rel_id"]
            addon_instance = None
            tab_widget = None
            try:
                addon_instance = cls(self.iface, self.dock_widget, self.plugin_dir)
                tab_widget = QWidget()
                addon_instance.setup_ui(tab_widget)

                is_pinned = rel_id in pinned_set
                title = f"📌 {addon_instance.title}" if is_pinned else addon_instance.title
                tab_idx = self.tabs.addTab(tab_widget, title)

                tips = []
                if is_pinned:
                    tips.append(tr("📌 全局常驻模块", "📌 Pinned Module"))
                if info["category"]:
                    tips.append(f"📁 {format_folder_display(info['category'], self.config)}")
                tips.append(tr(
                    "支持左右拖动排序、拖向左侧书签归类或右键管理",
                    "Drag left/right to reorder, drag to left bookmarks to categorize, or right-click",
                ))
                self.tabs.setTabToolTip(tab_idx, " | ".join(tips))

                self.loaded_addons.append(addon_instance)
                self.loaded_rel_ids.append(rel_id)
                if target_rel_id and rel_id == target_rel_id:
                    restore_idx = tab_idx
            except Exception as exc:
                self.broken_modules[rel_id] = traceback.format_exc()
                if addon_instance is not None:
                    try:
                        addon_instance.unload()
                    except Exception as unload_exc:
                        log_ignored("main.py:load_all_addons:cleanup", unload_exc)
                if tab_widget is not None:
                    tab_widget.deleteLater()
                self.iface.messageBar().pushMessage(
                    tr("模块启动失败 (可在管理器查看详情)", "Failed to start addon (See Manager for details)"),
                    f"{getattr(cls, 'title', cls.__name__)}: {exc}",
                    level=Qgis.Critical,
                    duration=5,
                )

        if self.tabs.count() > 0:
            self.tabs.setCurrentIndex(restore_idx)
        self.tabs.blockSignals(False)

        if self.lbl_status is not None:
            self.lbl_status.setText(self._status_text())
