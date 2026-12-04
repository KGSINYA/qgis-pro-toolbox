# -*- coding: utf-8 -*-
import os
import sys
import json
import shutil
import inspect
import importlib
import importlib.util

from qgis.PyQt.QtCore import Qt, QMimeData, QUrl
from qgis.PyQt.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QTabWidget, QTabBar, QAction, QComboBox,
    QDialog, QTreeWidget, QTreeWidgetItem, QHeaderView,
    QInputDialog, QMessageBox, QAbstractItemView, QListWidget,
    QListWidgetItem, QFrame, QMenu, QApplication, QFileDialog
)
from qgis.PyQt.QtGui import QIcon, QDrag, QDesktopServices
from qgis.core import Qgis

current_dir = os.path.dirname(__file__)
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

from base_addon import BaseAddon
from safe_log import log_ignored
from i18n import LANG_EN, LANG_ZH, current_language, set_language, tr

# 默认分类目录
DEFAULT_CATEGORY_FOLDERS = [
    "01_通用核心模块",
    "02_遥感影像处理",
    "03_矢量与拓扑处理",
    "04_属性与报表工具"
]

# 默认分类目录的中英双语显示映射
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

def format_folder_display(folder_name, plugin_config=None):
    """Return the display name of a category folder for the active language."""
    if not folder_name:
        return tr("📂 根目录未归类", "📂 Root Uncategorized")
    if plugin_config:
        aliases = plugin_config.get("folder_aliases", {})
        if folder_name in aliases:
            alias_val = aliases[folder_name]
            if isinstance(alias_val, dict):
                return alias_val.get("zh" if current_language() == LANG_ZH else "en", folder_name)
            elif isinstance(alias_val, str) and "|" in alias_val:
                parts = [p.strip() for p in alias_val.split("|", 1)]
                return parts[0] if current_language() == LANG_ZH else parts[1]
    if "|" in folder_name:
        parts = [p.strip() for p in folder_name.split("|", 1)]
        return parts[0] if current_language() == LANG_ZH else parts[1]
    if folder_name in BUILTIN_FOLDER_I18N:
        zh_name, en_name = BUILTIN_FOLDER_I18N[folder_name]
        return zh_name if current_language() == LANG_ZH else en_name
    return folder_name

def open_in_system_explorer(path, select_file=False):
    """Open a folder with the desktop's native file manager (Qt cross-platform).

    Uses QDesktopServices instead of subprocess so the plugin ships without
    command-execution code paths (no Bandit B404/B603/B607 findings).
    """
    norm_path = os.path.normpath(path)
    try:
        if os.path.isfile(norm_path):
            target = os.path.dirname(norm_path)
        else:
            target = norm_path
        if os.path.isdir(target):
            QDesktopServices.openUrl(QUrl.fromLocalFile(target))
    except Exception as exc:
        log_ignored("main.py:open_in_system_explorer", exc)

def _ensure_core_modules():
    global tr, current_language, set_language
    plugin_dir = os.path.abspath(current_dir)
    sys.path[:] = [p for p in sys.path if os.path.abspath(p) != plugin_dir]
    sys.path.insert(0, plugin_dir)

    def _load(name, required_attrs):
        module = sys.modules.get(name)
        module_file = getattr(module, "__file__", None)
        foreign = module is not None and (
            not module_file
            or os.path.abspath(os.path.dirname(module_file)) != plugin_dir
        )
        incomplete = module is not None and any(
            not hasattr(module, attr) for attr in required_attrs
        )
        if foreign or incomplete:
            sys.modules.pop(name, None)
            module = None
        if module is None:
            module = importlib.import_module(name)
        return module

    i18n_module = _load("i18n", ("tr", "current_language", "set_language"))
    base_addon_module = _load("base_addon", ("BaseAddon", "tr"))

    tr = i18n_module.tr
    current_language = i18n_module.current_language
    set_language = i18n_module.set_language
    return i18n_module, base_addon_module

class DraggableTabBar(QTabBar):
    """Custom tab bar that supports in-bar reordering and cross-region drops."""
    def __init__(self, plugin, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self._drag_start_pos = None
        self._drag_tab_index = -1
        self.setMovable(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)
        self.tabMoved.connect(self._on_tab_moved)

    def _on_tab_moved(self, from_idx, to_idx):
        self.plugin.on_main_tab_reordered(from_idx, to_idx)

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
            out_of_bar = (
                pos.x() < -12
                or pos.y() < -18
                or pos.y() > self.height() + 18
            )
            if out_of_bar:
                cur_idx = self.currentIndex() if self.currentIndex() >= 0 else self._drag_tab_index
                rel_id = self.plugin.get_tab_rel_id(cur_idx)
                if rel_id:
                    self._drag_start_pos = None
                    self._drag_tab_index = -1
                    drag = QDrag(self)
                    mime = QMimeData()
                    mime.setData("application/x-protoolbox-relid", rel_id.encode("utf-8"))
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
        tab_idx = self.tabAt(pos)
        if tab_idx < 0:
            return
        rel_id = self.plugin.get_tab_rel_id(tab_idx)
        if not rel_id:
            return
        self.plugin.show_module_tab_context_menu(rel_id, self.mapToGlobal(pos))

class DropSidebarList(QListWidget):
    """Sidebar list that accepts module drops and external .py files."""
    def __init__(self, plugin, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.plugin.on_sidebar_context_menu)
        self.itemDoubleClicked.connect(self.plugin.on_sidebar_item_double_clicked)

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if mime.hasFormat("application/x-protoolbox-relid") or mime.hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        mime = event.mimeData()
        if mime.hasFormat("application/x-protoolbox-relid") or mime.hasUrls():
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

        if mime.hasFormat("application/x-protoolbox-relid"):
            rel_id = bytes(mime.data("application/x-protoolbox-relid")).decode("utf-8")
            self.plugin.handle_module_dropped_to_nav(rel_id, nav_id)
            event.acceptProposedAction()
            return

        if mime.hasUrls():
            py_files = []
            for url in mime.urls():
                local_path = url.toLocalFile()
                if local_path and local_path.endswith(".py") and os.path.isfile(local_path):
                    py_files.append(local_path)
            if py_files:
                self.plugin.handle_external_py_dropped(py_files, nav_id)
                event.acceptProposedAction()
                return

        super().dropEvent(event)

class ManagerDragTreeWidget(QTreeWidget):
    """Tree widget that supports drag-to-categorize, reordering and external .py drops."""
    def __init__(self, dialog, parent=None):
        super().__init__(parent)
        self.dialog = dialog
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self._dragged_rel_id = None

    def startDrag(self, supportedActions):
        item = self.currentItem()
        if not item or item.parent() is None:
            return
        rel_id = item.data(0, Qt.UserRole)
        if not rel_id:
            return
        self._dragged_rel_id = rel_id
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData("application/x-protoolbox-tree-relid", rel_id.encode("utf-8"))
        mime.setText(rel_id)
        drag.setMimeData(mime)
        drag.exec_(Qt.MoveAction)
        self._dragged_rel_id = None

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if (
            mime.hasFormat("application/x-protoolbox-tree-relid")
            or mime.hasFormat("application/x-protoolbox-relid")
            or mime.hasUrls()
        ):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        mime = event.mimeData()
        if (
            mime.hasFormat("application/x-protoolbox-tree-relid")
            or mime.hasFormat("application/x-protoolbox-relid")
            or mime.hasUrls()
        ):
            target_item = self.itemAt(event.pos())
            if target_item:
                self.setCurrentItem(target_item)
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        mime = event.mimeData()
        pos = event.pos()
        target_item = self.itemAt(pos)

        target_folder = ""
        insert_before_rel_id = None

        if target_item is not None:
            if target_item.parent() is None:
                target_folder = target_item.data(0, Qt.UserRole) or ""
            else:
                parent_node = target_item.parent()
                target_folder = parent_node.data(0, Qt.UserRole) or ""
                insert_before_rel_id = target_item.data(0, Qt.UserRole)

        if mime.hasFormat("application/x-protoolbox-tree-relid") or mime.hasFormat("application/x-protoolbox-relid"):
            fmt = (
                "application/x-protoolbox-tree-relid"
                if mime.hasFormat("application/x-protoolbox-tree-relid")
                else "application/x-protoolbox-relid"
            )
            rel_id = bytes(mime.data(fmt)).decode("utf-8")
            self.dialog.handle_tree_module_drop(rel_id, target_folder, insert_before_rel_id)
            event.acceptProposedAction()
            return

        if mime.hasUrls():
            py_files = []
            for url in mime.urls():
                local_path = url.toLocalFile()
                if local_path and local_path.endswith(".py") and os.path.isfile(local_path):
                    py_files.append(local_path)
            if py_files:
                nav_id = f"cat:{target_folder}" if target_folder else "cat:__root__"
                self.dialog.plugin.handle_external_py_dropped(py_files, nav_id)
                self.dialog._populate_tree()
                event.acceptProposedAction()
                return

        super().dropEvent(event)

class ModuleManagerDialog(QDialog):
    """Module and category manager dialog."""
    def __init__(self, plugin):
        super().__init__(plugin.dock_widget)
        self.plugin = plugin
        self.setWindowTitle(tr("模块与分类管理", "Module & Category Manager"))
        self.resize(750, 560)
        self._build_ui()
        self._populate_tree()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        tip = QLabel(tr(
            "<b>操作说明：</b><br>"
            "• <b>拖拽操作：</b>可在下方列表中将模块直接拖入其他分类文件夹，或上下拖动调整显示顺序；也支持从外部直接拖入 <code>.py</code> 文件。<br>"
            "• <b>右键菜单：</b>右键点击任意文件夹或模块项，可执行新建、导入、重命名、设为常驻或删除操作。<br>"
            "• <b>主界面快捷操作：</b>在主界面直接左右拖动标签页可调整顺序，将标签页拖向左侧书签栏可归入对应分类。",
            "<b>Instructions:</b><br>"
            "• <b>Drag & Drop:</b> Drag modules between folders to categorize, drag up/down to reorder, or drop external <code>.py</code> files into the list.<br>"
            "• <b>Context Menu:</b> Right-click any folder or module for creation, import, rename, global pin, or deletion options.<br>"
            "• <b>Main Window Shortcuts:</b> Drag tabs left/right to reorder, or drag a tab onto the left bookmark panel to categorize."
        ))
        tip.setWordWrap(True)
        tip.setStyleSheet("background:#F1F5F9; color:#334155; padding:8px; border:1px solid #CBD5E1; border-radius:4px;")
        layout.addWidget(tip)

        top_bar = QHBoxLayout()
        btn_new_folder = QPushButton(tr("📁 新建分类文件夹", "📁 New Category Folder"))
        btn_new_folder.setStyleSheet("padding: 5px 10px;")
        btn_new_folder.clicked.connect(self._create_category_folder)

        btn_import_py = QPushButton(tr("📥 导入外部 .py 模块...", "📥 Import .py Module..."))
        btn_import_py.setStyleSheet("padding: 5px 10px;")
        btn_import_py.clicked.connect(lambda: self._import_external_py_to_folder(""))

        btn_open_explorer = QPushButton(tr("📂 打开 addons 目录", "📂 Open addons/ Directory"))
        btn_open_explorer.setStyleSheet("padding: 5px 10px;")
        btn_open_explorer.clicked.connect(lambda: open_in_system_explorer(self.plugin.addons_dir))

        top_bar.addWidget(btn_new_folder)
        top_bar.addWidget(btn_import_py)
        top_bar.addWidget(btn_open_explorer)
        top_bar.addStretch()
        layout.addLayout(top_bar)

        self.tree = ManagerDragTreeWidget(self)
        self.tree.setHeaderLabels([
            tr("模块名称 / 分类目录", "Module / Category Folder"),
            tr("显示属性", "Pin Mode"),
            tr("相对路径", "Relative Path"),
            tr("排序权重", "Order")
        ])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._on_tree_context_menu)
        self.tree.itemDoubleClicked.connect(self._on_tree_item_double_clicked)
        self.tree.itemChanged.connect(self._on_tree_item_checked_changed)
        layout.addWidget(self.tree, 1)

        ctrl_bar = QHBoxLayout()
        btn_all = QPushButton(tr("☑️ 全部启用", "☑️ Enable All"))
        btn_all.clicked.connect(lambda: self._set_all_checked(True))
        btn_none = QPushButton(tr("⬜ 全部禁用", "⬜ Disable All"))
        btn_none.clicked.connect(lambda: self._set_all_checked(False))

        btn_pin = QPushButton(tr("📌 切换全局常驻", "📌 Toggle Global Pin"))
        btn_pin.setStyleSheet("padding: 4px 8px;")
        btn_pin.clicked.connect(self._toggle_pin_selected)

        btn_up = QPushButton(tr("⬆️ 上移", "⬆️ Up"))
        btn_up.clicked.connect(lambda: self._move_selected(-1))
        btn_down = QPushButton(tr("⬇️ 下移", "⬇️ Down"))
        btn_down.clicked.connect(lambda: self._move_selected(1))

        btn_move_folder = QPushButton(tr("📁 移动至分类...", "📁 Move to Category..."))
        btn_move_folder.setStyleSheet("padding: 4px 10px;")
        btn_move_folder.clicked.connect(self._move_to_subfolder)

        ctrl_bar.addWidget(btn_all)
        ctrl_bar.addWidget(btn_none)
        ctrl_bar.addWidget(btn_pin)
        ctrl_bar.addStretch()
        ctrl_bar.addWidget(btn_up)
        ctrl_bar.addWidget(btn_down)
        ctrl_bar.addWidget(btn_move_folder)
        layout.addLayout(ctrl_bar)

        bottom_bar = QHBoxLayout()
        bottom_bar.addStretch()
        btn_save = QPushButton(tr("保存并刷新", "Save & Refresh"))
        btn_save.setStyleSheet(
            "QPushButton { background-color: #1976D2; color: white; font-weight: bold; padding: 6px 16px; border-radius: 4px; }"
        )
        btn_save.clicked.connect(self._save_and_apply)

        btn_cancel = QPushButton(tr("关闭", "Close"))
        btn_cancel.setStyleSheet("padding: 6px 14px;")
        btn_cancel.clicked.connect(self._save_and_apply)

        bottom_bar.addWidget(btn_save)
        bottom_bar.addWidget(btn_cancel)
        layout.addLayout(bottom_bar)

    def _get_disabled_set(self):
        disabled = self.plugin.config.get("disabled_modules", [])
        return set(disabled)

    def _populate_tree(self, select_rel_id=None):
        self.tree.blockSignals(True)
        self.tree.clear()

        discovered = self.plugin.discover_all_addon_classes()
        disabled_set = self._get_disabled_set()
        custom_orders = self.plugin.config.get("custom_orders", {})
        pinned_set = set(self.plugin.config.get("pinned_modules", []))

        groups = {"": []}
        for folder in self.plugin.get_all_subfolders(include_empty=True):
            groups[folder] = []

        for item in discovered:
            cat = item["category"]
            groups.setdefault(cat, []).append(item)

        item_to_select = None

        for cat_name in sorted(groups.keys()):
            items = groups[cat_name]
            cat_node = QTreeWidgetItem(self.tree)
            if cat_name == "":
                cat_label = tr(
                    f"📂 addons 根目录未归类 ({len(items)})",
                    f"📂 addons/ Root Uncategorized ({len(items)})"
                )
            else:
                disp = format_folder_display(cat_name, self.plugin.config)
                cat_label = f"📁 {disp} ({len(items)})"
            cat_node.setText(0, cat_label)
            cat_node.setData(0, Qt.UserRole, cat_name)
            cat_node.setFlags(
                (cat_node.flags() | Qt.ItemIsAutoTristate | Qt.ItemIsUserCheckable | Qt.ItemIsDropEnabled)
                & ~Qt.ItemIsDragEnabled
            )
            cat_node.setExpanded(True)

            items.sort(key=lambda x: (
                999999 if x["rel_id"].endswith("99_module_studio.py") else custom_orders.get(x["rel_id"], x["default_order"]),
                x["default_order"],
                x["rel_id"]
            ))

            for info in items:
                child = QTreeWidgetItem(cat_node)
                title_str = getattr(info["cls"], "title", info["cls"].__name__)
                rel_id = info["rel_id"]
                is_pinned = (rel_id in pinned_set) or rel_id.endswith("99_module_studio.py")

                child.setText(0, title_str)
                child.setText(1, tr("📌 全局常驻", "📌 Pinned") if is_pinned else tr("常规", "Normal"))
                child.setText(2, rel_id)
                eff_order = custom_orders.get(rel_id, info["default_order"])
                child.setText(3, str(eff_order))
                child.setData(0, Qt.UserRole, rel_id)
                child.setFlags(child.flags() | Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled | Qt.ItemIsUserCheckable)

                is_enabled = rel_id not in disabled_set
                child.setCheckState(0, Qt.Checked if is_enabled else Qt.Unchecked)

                if select_rel_id and rel_id == select_rel_id:
                    item_to_select = child

        self.tree.blockSignals(False)
        if item_to_select:
            self.tree.setCurrentItem(item_to_select)

    def _sync_tree_state_to_config(self):
        disabled = []
        custom_orders = self.plugin.config.setdefault("custom_orders", {})
        root = self.tree.invisibleRootItem()
        global_rank = 1
        for i in range(root.childCount()):
            cat_node = root.child(i)
            for j in range(cat_node.childCount()):
                ch = cat_node.child(j)
                rel_id = ch.data(0, Qt.UserRole)
                if not rel_id:
                    continue
                if ch.checkState(0) != Qt.Checked:
                    disabled.append(rel_id)
                if not rel_id.endswith("99_module_studio.py"):
                    custom_orders[rel_id] = global_rank * 10
                    global_rank += 1

        self.plugin.config["disabled_modules"] = disabled
        ws_dict = self.plugin.config.setdefault("workspaces", {})
        ws_dict["🌟 全部模块 (All)"] = {"disabled": disabled}
        self.plugin.save_config()

    def _on_tree_item_checked_changed(self, item, column):
        if column == 0:
            self._sync_tree_state_to_config()

    def handle_tree_module_drop(self, rel_id, target_folder, insert_before_rel_id=None):
        self._sync_tree_state_to_config()

        new_rel_id = self.plugin.move_module_file(rel_id, target_folder)
        if not new_rel_id:
            return

        if insert_before_rel_id and insert_before_rel_id != new_rel_id:
            custom_orders = self.plugin.config.setdefault("custom_orders", {})
            discovered = self.plugin.discover_all_addon_classes()
            discovered.sort(key=lambda x: (
                999999 if x["rel_id"].endswith("99_module_studio.py") else custom_orders.get(x["rel_id"], x["default_order"]),
                x["default_order"],
                x["rel_id"]
            ))
            ordered_ids = [d["rel_id"] for d in discovered if not d["rel_id"].endswith("99_module_studio.py")]
            if new_rel_id in ordered_ids:
                ordered_ids.remove(new_rel_id)
            if insert_before_rel_id in ordered_ids:
                ins_idx = ordered_ids.index(insert_before_rel_id)
                ordered_ids.insert(ins_idx, new_rel_id)
            else:
                ordered_ids.append(new_rel_id)
            for idx, r_id in enumerate(ordered_ids):
                custom_orders[r_id] = (idx + 1) * 10
            self.plugin.save_config()

        self._populate_tree(select_rel_id=new_rel_id)
        self.plugin.refresh_navigation_ui()
        self.plugin.load_all_addons()

    def _on_tree_item_double_clicked(self, item, column):
        if not item:
            return
        if item.parent() is None:
            folder_name = item.data(0, Qt.UserRole)
            if folder_name:
                self.plugin.prompt_rename_category_folder(folder_name)
                self._populate_tree()

    def _on_tree_context_menu(self, pos):
        item = self.tree.itemAt(pos)
        menu = QMenu(self.tree)

        if item is None:
            act_new = menu.addAction(tr("📁 新建分类文件夹...", "📁 New Category Folder..."))
            act_new.triggered.connect(self._create_category_folder)
            act_imp = menu.addAction(tr("📥 导入外部 .py 模块至根目录...", "📥 Import .py to Root..."))
            act_imp.triggered.connect(lambda: self._import_external_py_to_folder(""))
            menu.addSeparator()
            act_open = menu.addAction(tr("📂 打开 addons 目录", "📂 Open addons/ Directory"))
            act_open.triggered.connect(lambda: open_in_system_explorer(self.plugin.addons_dir))
            menu.exec_(self.tree.viewport().mapToGlobal(pos))
            return

        if item.parent() is None:
            folder_name = item.data(0, Qt.UserRole) or ""
            folder_abs = os.path.join(self.plugin.addons_dir, folder_name) if folder_name else self.plugin.addons_dir

            act_imp = menu.addAction(tr("📥 导入外部 .py 模块至此分类...", "📥 Import .py into Category..."))
            act_imp.triggered.connect(lambda: self._import_external_py_to_folder(folder_name))

            act_new = menu.addAction(tr("📁 新建分类文件夹...", "📁 New Category Folder..."))
            act_new.triggered.connect(self._create_category_folder)

            if folder_name:
                menu.addSeparator()
                act_ren = menu.addAction(tr("✏️ 重命名分类文件夹...", "✏️ Rename Category Folder..."))
                act_ren.triggered.connect(lambda: (self.plugin.prompt_rename_category_folder(folder_name), self._populate_tree()))

                act_del = menu.addAction(tr("🗑️ 删除分类文件夹 (保留模块文件)...", "🗑️ Delete Category (Keep Module Files)..."))
                act_del.triggered.connect(lambda: (self.plugin.prompt_delete_category_folder(folder_name), self._populate_tree()))

            menu.addSeparator()
            act_open = menu.addAction(tr("📂 在文件管理器中打开", "📂 Open in System Explorer"))
            act_open.triggered.connect(lambda: open_in_system_explorer(folder_abs))
            menu.exec_(self.tree.viewport().mapToGlobal(pos))
            return

        rel_id = item.data(0, Qt.UserRole)
        if not rel_id:
            return
        self.tree.setCurrentItem(item)
        pinned_list = self.plugin.config.setdefault("pinned_modules", [])
        is_pinned = rel_id in pinned_list

        act_pin = menu.addAction(
            tr("📌 取消全局常驻" if is_pinned else "📌 设为全局常驻",
               "📌 Unpin from Global" if is_pinned else "📌 Pin Globally")
        )
        act_pin.triggered.connect(self._toggle_pin_selected)

        move_menu = menu.addMenu(tr("📁 移动至其他分类", "📁 Move to Category"))
        for folder in [""] + self.plugin.get_all_subfolders(include_empty=True):
            disp = format_folder_display(folder, self.plugin.config)
            act_f = move_menu.addAction(disp)

            def _do_move(checked=False, f_name=folder):
                self.handle_tree_module_drop(rel_id, f_name)

            act_f.triggered.connect(_do_move)

        menu.addSeparator()
        act_up = menu.addAction(tr("⬆️ 上移", "⬆️ Move Up"))
        act_up.triggered.connect(lambda: self._move_selected(-1))
        act_down = menu.addAction(tr("⬇️ 下移", "⬇️ Move Down"))
        act_down.triggered.connect(lambda: self._move_selected(1))

        menu.addSeparator()
        abs_file = os.path.join(self.plugin.addons_dir, rel_id)
        act_loc = menu.addAction(tr("📂 在文件管理器中定位文件", "📂 Reveal in System Explorer"))
        act_loc.triggered.connect(lambda: open_in_system_explorer(abs_file, select_file=True))

        if not rel_id.endswith("99_module_studio.py"):
            menu.addSeparator()
            act_del_mod = menu.addAction(tr("🗑️ 从磁盘删除该模块 (.py)...", "🗑️ Delete Module (.py) from Disk..."))
            act_del_mod.triggered.connect(lambda: self._delete_module_from_disk(rel_id))

        menu.exec_(self.tree.viewport().mapToGlobal(pos))

    def _import_external_py_to_folder(self, target_folder):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            tr("选择要导入的 .py 模块文件", "Select .py Module Files to Import"),
            "",
            "Python Addon Files (*.py)"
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
        self._sync_tree_state_to_config()

    def _toggle_pin_selected(self):
        item = self.tree.currentItem()
        if not item or not item.parent():
            QMessageBox.information(
                self,
                tr("提示", "Information"),
                tr("请先在列表中选择一个具体的模块项。", "Please select a module item first.")
            )
            return
        rel_id = item.data(0, Qt.UserRole)
        pinned_list = self.plugin.config.setdefault("pinned_modules", [])
        if rel_id in pinned_list:
            pinned_list.remove(rel_id)
            item.setText(1, tr("常规", "Normal"))
        else:
            pinned_list.append(rel_id)
            item.setText(1, tr("📌 全局常驻", "📌 Pinned"))
        self.plugin.save_config()
        self.plugin.refresh_navigation_ui()
        self.plugin.load_all_addons()

    def _move_selected(self, direction):
        item = self.tree.currentItem()
        if not item or not item.parent():
            return
        parent = item.parent()
        idx = parent.indexOfChild(item)
        new_idx = idx + direction
        if new_idx < 0 or new_idx >= parent.childCount():
            return
        self.tree.blockSignals(True)
        taken = parent.takeChild(idx)
        parent.insertChild(new_idx, taken)
        self.tree.setCurrentItem(taken)

        for i in range(parent.childCount()):
            ch = parent.child(i)
            ch.setText(3, str((i + 1) * 10))
        self.tree.blockSignals(False)

        self._sync_tree_state_to_config()
        self.plugin.load_all_addons()

    def _create_category_folder(self):
        folder_name = self.plugin.prompt_create_category_folder(parent=self)
        if folder_name:
            self._populate_tree()

    def _move_to_subfolder(self):
        item = self.tree.currentItem()
        if not item or not item.parent():
            QMessageBox.information(
                self,
                tr("提示", "Information"),
                tr("请先在列表中选择一个具体的模块项。", "Please select a module item first.")
            )
            return

        rel_id = item.data(0, Qt.UserRole)
        if self.plugin.prompt_move_module_to_folder(rel_id, parent=self):
            self._populate_tree()

    def _save_and_apply(self):
        self._sync_tree_state_to_config()
        self.plugin.refresh_navigation_ui()
        self.plugin.load_all_addons()
        self.accept()

class ProToolboxPlugin:
    """Main Pro Toolbox plugin class."""
    def __init__(self, iface):
        self.iface = iface
        self.plugin_dir = os.path.dirname(__file__)
        self.addons_dir = os.path.join(self.plugin_dir, "addons")
        self.config_path = os.path.join(self.addons_dir, "workspace_config.json")
        self.dock_widget = None
        self.action = None
        self.loaded_addons = []
        self.loaded_rel_ids = []
        self.tabs = None
        self.sidebar_frame = None
        self.sidebar_list = None
        self.lbl_status = None
        self.lbl_nav = None
        self.btn_reload = None
        self.btn_manage = None
        self.btn_sidebar = None
        self.btn_quick_folder = None
        self.ws_combo = None
        self.lang_combo = None
        self._ensure_default_subfolders()
        self.config = self.load_config()

    def _ensure_default_subfolders(self):
        if not os.path.exists(self.addons_dir):
            os.makedirs(self.addons_dir)
        for folder in DEFAULT_CATEGORY_FOLDERS:
            p = os.path.join(self.addons_dir, folder)
            if not os.path.exists(p):
                try:
                    os.makedirs(p, exist_ok=True)
                except Exception as exc:
                    log_ignored("main.py:_ensure_default_subfolders", exc)

    def get_all_subfolders(self, include_empty=True):
        folders = []
        if os.path.exists(self.addons_dir):
            for name in sorted(os.listdir(self.addons_dir)):
                full_p = os.path.join(self.addons_dir, name)
                if os.path.isdir(full_p) and not name.startswith("_") and not name.startswith("."):
                    if include_empty:
                        folders.append(name)
                    else:
                        has_py = any(
                            f.endswith(".py") and not f.startswith("_")
                            for f in os.listdir(full_p)
                        )
                        if has_py:
                            folders.append(name)
        return folders

    def load_config(self):
        default_workspaces = {
            "🌟 全部模块 (All)": {"disabled": []}
        }
        cfg = {
            "active_workspace": "🌟 全部模块 (All)",
            "active_nav": "all",
            "show_left_sidebar": True,
            "pinned_modules": ["01_auto_save.py", "99_module_studio.py"],
            "disabled_modules": [],
            "custom_orders": {},
            "folder_aliases": {},
            "workspaces": default_workspaces
        }
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    cfg.update(data)
            except Exception as exc:
                log_ignored("main.py:load_config", exc)

        active_nav = cfg.get("active_nav", "all")
        if active_nav.startswith("ws:"):
            cfg["active_nav"] = "all"
        if not isinstance(cfg.get("disabled_modules"), list):
            cfg["disabled_modules"] = []
        if not isinstance(cfg.get("folder_aliases"), dict):
            cfg["folder_aliases"] = {}

        self.config = cfg
        self.save_config()
        return cfg

    def save_config(self):
        if not os.path.exists(self.addons_dir):
            os.makedirs(self.addons_dir)
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[ProToolbox] Failed to save config: {e}")

    def initGui(self):
        self.action = QAction(
            tr("🛠️ Pro Toolbox 生产提效工具箱", "🛠️ Pro Toolbox"),
            self.iface.mainWindow()
        )
        self.action.setIcon(self._plugin_icon())
        self.action.triggered.connect(self.toggle_window)
        self.iface.addPluginToMenu("Pro Toolbox", self.action)
        self.iface.addToolBarIcon(self.action)

    def unload(self):
        self.unload_all_addons()
        if self.action:
            self.iface.removePluginMenu("Pro Toolbox", self.action)
            self.iface.removeToolBarIcon(self.action)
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
        return tr(
            f"当前显示: {len(self.loaded_addons)} 个模块",
            f"Showing: {len(self.loaded_addons)}"
        )

    def get_tab_rel_id(self, tab_idx):
        if 0 <= tab_idx < len(self.loaded_rel_ids):
            return self.loaded_rel_ids[tab_idx]
        return None

    def on_main_tab_reordered(self, from_idx, to_idx):
        """Persist the tab order after a drag in the main tab bar."""
        if (
            0 <= from_idx < len(self.loaded_rel_ids)
            and 0 <= to_idx < len(self.loaded_rel_ids)
            and from_idx != to_idx
        ):
            rel_item = self.loaded_rel_ids.pop(from_idx)
            self.loaded_rel_ids.insert(to_idx, rel_item)

            addon_item = self.loaded_addons.pop(from_idx)
            self.loaded_addons.insert(to_idx, addon_item)

            custom_orders = self.config.setdefault("custom_orders", {})
            discovered = self.discover_all_addon_classes()
            discovered.sort(key=lambda x: (
                999999 if x["rel_id"].endswith("99_module_studio.py") else custom_orders.get(x["rel_id"], x["default_order"]),
                x["default_order"],
                x["rel_id"]
            ))
            all_ordered_ids = [d["rel_id"] for d in discovered]

            visible_set = set(self.loaded_rel_ids)
            vis_iter = iter(self.loaded_rel_ids)
            merged_ids = [next(vis_iter) if r_id in visible_set else r_id for r_id in all_ordered_ids]

            for rank, r_id in enumerate(merged_ids):
                if not r_id.endswith("99_module_studio.py"):
                    custom_orders[r_id] = (rank + 1) * 10

            self.save_config()

    def _populate_language_combo(self):
        """Fill the language selector with labels written in the active language."""
        combo = getattr(self, "lang_combo", None)
        if combo is None:
            return
        if current_language() == LANG_ZH:
            items = ["🌐 英文", "🌐 中文"]
        else:
            items = ["🌐 English", "🌐 Chinese"]
        previous = combo.blockSignals(True)
        combo.clear()
        combo.addItems(items)
        combo.setCurrentIndex(1 if current_language() == LANG_ZH else 0)
        combo.blockSignals(previous)

    def apply_language(self):
        if self.action:
            self.action.setText(tr("🛠️ Pro Toolbox 生产提效工具箱", "🛠️ Pro Toolbox"))
        if self.dock_widget:
            self.dock_widget.setWindowTitle(self._dock_title())
        if self.lbl_status:
            self.lbl_status.setText(self._status_text())
        if self.lbl_nav:
            self.lbl_nav.setText(tr("🧭 当前视图:", "🧭 View:"))
        if self.btn_manage:
            self.btn_manage.setText(tr("⚙️ 模块与分类管理", "⚙️ Module Manager"))
        if self.btn_sidebar:
            shown = self.config.get("show_left_sidebar", True)
            self.btn_sidebar.setText(
                tr("◀ 收起左侧书签" if shown else "▶ 展开左侧书签",
                   "◀ Hide Bookmarks" if shown else "▶ Show Bookmarks")
            )
        if self.btn_reload:
            self.btn_reload.setText(tr("🔄 重新扫描加载", "🔄 Rescan & Reload"))
        self._populate_language_combo()
        if self.btn_quick_folder:
            self.btn_quick_folder.setText(tr("➕ 新建分类文件夹", "➕ New Folder"))
        self.refresh_navigation_ui()

    def on_language_changed(self, index):
        lang = LANG_ZH if index == 1 else LANG_EN
        if not set_language(lang):
            return
        self.apply_language()
        self.load_all_addons()
        self.iface.messageBar().pushMessage(
            tr("语言已切换", "Language switched"),
            tr("已切换为中文界面", "Switched to English interface"),
            level=Qgis.Success,
            duration=3
        )

    def toggle_window(self):
        if not self.dock_widget:
            self.build_ui()
            self.iface.addDockWidget(Qt.RightDockWidgetArea, self.dock_widget)
            self.dock_widget.setFloating(True)

        if self.dock_widget.isVisible():
            self.dock_widget.hide()
        else:
            self.dock_widget.show()
            self.dock_widget.raise_()

    def build_ui(self):
        self.dock_widget = QDockWidget(self._dock_title(), self.iface.mainWindow())
        self.dock_widget.setAllowedAreas(Qt.AllDockWidgetAreas)
        self.dock_widget.setWindowIcon(self._plugin_icon())

        def on_floating_changed(is_floating):
            if is_floating:
                self.dock_widget.setWindowFlags(
                    Qt.Window
                    | Qt.WindowMinimizeButtonHint
                    | Qt.WindowMaximizeButtonHint
                    | Qt.WindowCloseButtonHint
                )
                self.dock_widget.show()
            else:
                self.dock_widget.setWindowFlags(Qt.Widget)
                self.dock_widget.show()

        self.dock_widget.topLevelChanged.connect(on_floating_changed)

        main_container = QWidget()
        main_layout = QVBoxLayout(main_container)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(5)

        row1_bar = QHBoxLayout()
        row1_bar.setSpacing(6)

        self.btn_reload = QPushButton(tr("🔄 重新扫描加载", "🔄 Rescan & Reload"))
        self.btn_reload.setStyleSheet("padding: 4px 10px; font-weight: bold;")
        self.btn_reload.clicked.connect(self.rescan_all)

        self.btn_manage = QPushButton(tr("⚙️ 模块与分类管理", "⚙️ Module Manager"))
        self.btn_manage.setStyleSheet("padding: 4px 10px; font-weight: bold; color: #1565C0;")
        self.btn_manage.clicked.connect(self.open_module_manager)

        self.lang_combo = QComboBox()
        self._populate_language_combo()
        self.lang_combo.setMinimumWidth(98)
        self.lang_combo.activated.connect(self.on_language_changed)

        self.lbl_status = QLabel(self._status_text())
        self.lbl_status.setStyleSheet("color: #555; font-size: 12px;")

        row1_bar.addWidget(self.btn_reload)
        row1_bar.addWidget(self.btn_manage)
        row1_bar.addStretch()
        row1_bar.addWidget(self.lbl_status)
        row1_bar.addWidget(self.lang_combo)
        main_layout.addLayout(row1_bar)

        row2_bar = QHBoxLayout()
        row2_bar.setSpacing(6)

        shown = self.config.get("show_left_sidebar", True)
        self.btn_sidebar = QPushButton(
            tr("◀ 收起左侧书签" if shown else "▶ 展开左侧书签",
               "◀ Hide Bookmarks" if shown else "▶ Show Bookmarks")
        )
        self.btn_sidebar.setStyleSheet("padding: 4px 10px; font-weight: bold; color: #2E7D32;")
        self.btn_sidebar.clicked.connect(self.toggle_left_sidebar)

        self.lbl_nav = QLabel(tr("🧭 当前视图:", "🧭 View:"))
        self.lbl_nav.setStyleSheet("font-weight: bold; color: #333;")

        self.ws_combo = QComboBox()
        self.ws_combo.setMinimumWidth(200)
        self.ws_combo.setStyleSheet("padding: 3px 6px; font-weight: bold;")
        self.ws_combo.currentIndexChanged.connect(self.on_top_combo_switched)

        row2_bar.addWidget(self.btn_sidebar)
        row2_bar.addWidget(self.lbl_nav)
        row2_bar.addWidget(self.ws_combo, 1)
        main_layout.addLayout(row2_bar)

        body_layout = QHBoxLayout()
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(6)

        self.sidebar_frame = QFrame()
        self.sidebar_frame.setFixedWidth(182)
        self.sidebar_frame.setStyleSheet(
            "QFrame { background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 5px; }"
        )
        sb_layout = QVBoxLayout(self.sidebar_frame)
        sb_layout.setContentsMargins(4, 6, 4, 6)
        sb_layout.setSpacing(4)

        sb_title = QLabel(tr("📑 分类书签", "📑 Category Bookmarks"))
        sb_title.setStyleSheet("font-weight: bold; color: #1E293B; font-size: 12px; border: none; padding: 2px 4px;")
        sb_layout.addWidget(sb_title)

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

        body_layout.addWidget(self.sidebar_frame)
        body_layout.addWidget(self.tabs, 1)
        main_layout.addLayout(body_layout, 1)

        self.dock_widget.setWidget(main_container)
        self.dock_widget.resize(680 if shown else 490, 680)

        self.refresh_navigation_ui()
        self.load_all_addons()

    def move_module_file(self, rel_id, target_folder):
        """Move a module file into a category folder and update config references."""
        if rel_id.endswith("99_module_studio.py") and target_folder != "":
            QMessageBox.information(
                self.dock_widget,
                tr("提示", "Notice"),
                tr("99_module_studio 模块工坊需保留在根目录。", "99_module_studio must remain in the root directory.")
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

        try:
            shutil.move(old_abs, new_abs)
            pinned = self.config.get("pinned_modules", [])
            if rel_id in pinned:
                pinned.remove(rel_id)
                if new_rel_id not in pinned:
                    pinned.append(new_rel_id)
            disabled = self.config.get("disabled_modules", [])
            if rel_id in disabled:
                disabled.remove(rel_id)
                if new_rel_id not in disabled:
                    disabled.append(new_rel_id)
            orders = self.config.get("custom_orders", {})
            if rel_id in orders:
                orders[new_rel_id] = orders.pop(rel_id)

            self.save_config()
            return new_rel_id
        except Exception as e:
            QMessageBox.critical(
                self.dock_widget,
                tr("移动模块失败", "Failed to Move Module"),
                str(e)
            )
            return None

    def prompt_delete_module_file(self, rel_id, parent=None):
        """Confirm and delete the given module .py file from disk."""
        parent_widget = parent or self.dock_widget
        if rel_id.endswith("99_module_studio.py"):
            QMessageBox.information(
                parent_widget,
                tr("提示", "Notice"),
                tr("99_module_studio 为系统组件，不可删除。", "99_module_studio is a built-in component and cannot be deleted.")
            )
            return False

        abs_path = os.path.join(self.addons_dir, rel_id)
        if not os.path.exists(abs_path):
            return False

        reply = QMessageBox.question(
            parent_widget,
            tr("确认删除模块", "Confirm Delete Module"),
            tr(
                f"确定要从磁盘删除模块文件 [{rel_id}] 吗？\n（若仅需隐藏模块，可在管理窗口中取消勾选）",
                f"Are you sure you want to delete [{rel_id}] from disk?\n(To hide it temporarily, uncheck it in Module Manager)"
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return False

        try:
            self.unload_all_addons()
            os.remove(abs_path)
            pinned = self.config.get("pinned_modules", [])
            if rel_id in pinned:
                pinned.remove(rel_id)
            disabled = self.config.get("disabled_modules", [])
            if rel_id in disabled:
                disabled.remove(rel_id)
            self.config.get("custom_orders", {}).pop(rel_id, None)
            self.save_config()
            self.refresh_navigation_ui()
            self.load_all_addons()
            return True
        except Exception as e:
            QMessageBox.critical(parent_widget, tr("删除失败", "Delete Failed"), str(e))
            self.load_all_addons()
            return False

    def handle_module_dropped_to_nav(self, rel_id, nav_id):
        if nav_id == "pin:only":
            pinned = self.config.setdefault("pinned_modules", [])
            if rel_id not in pinned:
                pinned.append(rel_id)
                self.save_config()
                self.refresh_navigation_ui()
                self.load_all_addons()
                self.iface.messageBar().pushMessage(
                    tr("全局常驻", "Global Pin"),
                    tr(f"已将模块设为全局常驻: {os.path.basename(rel_id)}",
                       f"Pinned module globally: {os.path.basename(rel_id)}"),
                    level=Qgis.Info,
                    duration=3
                )
            return

        if nav_id.startswith("cat:"):
            target_folder = nav_id[4:]
            if target_folder == "__root__":
                target_folder = ""
            new_rel = self.move_module_file(rel_id, target_folder)
            if new_rel:
                disp = format_folder_display(target_folder, self.config)
                self.config["active_nav"] = nav_id
                self.save_config()
                self.refresh_navigation_ui()
                self.load_all_addons()
                self.iface.messageBar().pushMessage(
                    tr("分类已更新", "Category Updated"),
                    tr(f"已移动模块: {os.path.basename(rel_id)} -> {disp}",
                       f"Moved module: {os.path.basename(rel_id)} -> {disp}"),
                    level=Qgis.Info,
                    duration=3
                )

    def handle_external_py_dropped(self, py_files, nav_id):
        target_folder = ""
        if nav_id.startswith("cat:"):
            cat = nav_id[4:]
            target_folder = "" if cat == "__root__" else cat

        target_dir = os.path.join(self.addons_dir, target_folder) if target_folder else self.addons_dir
        os.makedirs(target_dir, exist_ok=True)

        installed = []
        for src_path in py_files:
            fname = os.path.basename(src_path)
            dst_path = os.path.join(target_dir, fname)
            try:
                if os.path.abspath(src_path) != os.path.abspath(dst_path):
                    shutil.copy2(src_path, dst_path)
                installed.append(fname)
            except Exception as exc:
                log_ignored("main.py:handle_external_py_dropped", exc)

        if installed:
            if nav_id.startswith("cat:"):
                self.config["active_nav"] = nav_id
                self.save_config()
            self.refresh_navigation_ui()
            self.load_all_addons()
            disp = format_folder_display(target_folder, self.config)
            self.iface.messageBar().pushMessage(
                tr("模块已导入", "Module Imported"),
                tr(f"已导入模块: {', '.join(installed)} -> {disp}",
                   f"Imported: {', '.join(installed)} -> {disp}"),
                level=Qgis.Success,
                duration=3
            )

    def prompt_create_category_folder(self, parent=None):
        parent_widget = parent or self.dock_widget
        name, ok = QInputDialog.getText(
            parent_widget,
            tr("新建分类文件夹", "New Category Folder"),
            tr("请输入分类名称（支持“中文名 | English Name”双语格式）：",
               "Enter folder name (supports 'Chinese | English' bilingual format):")
        )
        if not ok or not name.strip():
            return None

        raw_input = name.strip()
        if "|" in raw_input:
            parts = [p.strip() for p in raw_input.split("|", 1)]
            clean_folder = parts[0].replace("/", "_").replace("\\", "_")
            self.config.setdefault("folder_aliases", {})[clean_folder] = {
                "zh": parts[0],
                "en": parts[1]
            }
        else:
            clean_folder = raw_input.replace("/", "_").replace("\\", "_")

        target_dir = os.path.join(self.addons_dir, clean_folder)
        os.makedirs(target_dir, exist_ok=True)
        self.config["active_nav"] = f"cat:{clean_folder}"
        self.save_config()
        self.refresh_navigation_ui()
        self.load_all_addons()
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
            tr("请输入新名称（支持“中文名 | English Name”双语格式）：",
               "Enter new name (supports 'Chinese | English' bilingual format):"),
            text=default_text
        )
        if not ok or not new_text.strip():
            return

        raw_input = new_text.strip()
        if "|" in raw_input:
            parts = [p.strip() for p in raw_input.split("|", 1)]
            new_folder = parts[0].replace("/", "_").replace("\\", "_")
            alias_entry = {"zh": parts[0], "en": parts[1]}
        else:
            new_folder = raw_input.replace("/", "_").replace("\\", "_")
            alias_entry = None

        old_dir = os.path.join(self.addons_dir, old_folder)
        new_dir = os.path.join(self.addons_dir, new_folder)

        try:
            if os.path.abspath(old_dir) != os.path.abspath(new_dir):
                if os.path.exists(new_dir):
                    QMessageBox.warning(
                        self.dock_widget,
                        tr("提示", "Notice"),
                        tr("同名文件夹已存在。", "A folder with this name already exists.")
                    )
                    return
                os.rename(old_dir, new_dir)

                prefix = f"{old_folder}/"
                new_prefix = f"{new_folder}/"
                self.config["pinned_modules"] = [
                    (new_prefix + x[len(prefix):] if x.startswith(prefix) else x)
                    for x in self.config.get("pinned_modules", [])
                ]
                self.config["disabled_modules"] = [
                    (new_prefix + x[len(prefix):] if x.startswith(prefix) else x)
                    for x in self.config.get("disabled_modules", [])
                ]
                new_orders = {}
                for k, v in self.config.get("custom_orders", {}).items():
                    nk = new_prefix + k[len(prefix):] if k.startswith(prefix) else k
                    new_orders[nk] = v
                self.config["custom_orders"] = new_orders

            aliases = self.config.setdefault("folder_aliases", {})
            aliases.pop(old_folder, None)
            if alias_entry:
                aliases[new_folder] = alias_entry

            if self.config.get("active_nav") == f"cat:{old_folder}":
                self.config["active_nav"] = f"cat:{new_folder}"

            self.save_config()
            self.refresh_navigation_ui()
            self.load_all_addons()
        except Exception as e:
            QMessageBox.critical(
                self.dock_widget,
                tr("重命名失败", "Rename Failed"),
                str(e)
            )

    def prompt_delete_category_folder(self, folder_name):
        if not folder_name:
            return
        folder_dir = os.path.join(self.addons_dir, folder_name)
        if not os.path.exists(folder_dir):
            return

        py_files = [
            f for f in os.listdir(folder_dir)
            if f.endswith(".py") and not f.startswith("_")
        ]
        disp = format_folder_display(folder_name, self.config)
        msg = tr(
            f"确定删除分类文件夹 [{disp}] 吗？\n文件夹内的 {len(py_files)} 个 .py 模块文件不会被删除，将自动移回 addons 根目录。",
            f"Delete category folder [{disp}]?\nAll {len(py_files)} .py module files inside will be kept and moved back to the addons/ root directory."
        )
        reply = QMessageBox.question(
            self.dock_widget,
            tr("确认删除分类", "Confirm Delete Category"),
            msg,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        try:
            for fname in py_files:
                self.move_module_file(f"{folder_name}/{fname}", "")
            shutil.rmtree(folder_dir, ignore_errors=True)
            self.config.get("folder_aliases", {}).pop(folder_name, None)
            self.config["active_nav"] = "all"
            self.save_config()
            self.refresh_navigation_ui()
            self.load_all_addons()
        except Exception as e:
            QMessageBox.critical(
                self.dock_widget,
                tr("删除分类失败", "Failed to Delete Category"),
                str(e)
            )

    def prompt_move_module_to_folder(self, rel_id, parent=None):
        parent_widget = parent or self.dock_widget
        root_opt = tr("📂 [移回 addons 根目录]", "📂 [Move to addons/ Root]")
        existing_folders = [root_opt]
        for folder in self.get_all_subfolders(include_empty=True):
            if folder not in existing_folders:
                existing_folders.append(folder)

        folder_name, ok = QInputDialog.getItem(
            parent_widget,
            tr("移动至分类文件夹", "Move to Category Folder"),
            tr("请选择目标分类文件夹（或直接输入新文件夹名称）：",
               "Select target category folder (or type a new folder name):"),
            existing_folders,
            1 if len(existing_folders) > 1 else 0,
            True
        )
        if not ok or not folder_name.strip():
            return False

        target = "" if folder_name.strip() == root_opt else folder_name.strip().replace("/", "_").replace("\\", "_")
        new_rel = self.move_module_file(rel_id, target)
        if new_rel:
            self.refresh_navigation_ui()
            self.load_all_addons()
            return True
        return False

    def on_sidebar_item_double_clicked(self, item):
        if not item:
            return
        nav_id = item.data(Qt.UserRole)
        if nav_id and nav_id.startswith("cat:"):
            folder = nav_id[4:]
            if folder and folder != "__root__":
                self.prompt_rename_category_folder(folder)

    def on_sidebar_context_menu(self, pos):
        item = self.sidebar_list.itemAt(pos)
        menu = QMenu(self.sidebar_list)

        act_new = menu.addAction(tr("➕ 新建分类文件夹...", "➕ New Category Folder..."))
        act_new.triggered.connect(lambda: self.prompt_create_category_folder())

        if item:
            nav_id = item.data(Qt.UserRole)
            if nav_id and nav_id.startswith("cat:"):
                folder = nav_id[4:]
                target_folder = "" if folder == "__root__" else folder
                folder_abs = os.path.join(self.addons_dir, target_folder) if target_folder else self.addons_dir

                menu.addSeparator()
                assign_menu = menu.addMenu(tr("☑️ 勾选包含的模块", "☑️ Assign Modules"))
                discovered = self.discover_all_addon_classes()
                for info in discovered:
                    rel_id = info["rel_id"]
                    if rel_id.endswith("99_module_studio.py"):
                        continue
                    title_str = getattr(info["cls"], "title", info["cls"].__name__)
                    act_mod = QAction(title_str, assign_menu)
                    act_mod.setCheckable(True)
                    is_in_this_cat = (info["category"] == target_folder)
                    act_mod.setChecked(is_in_this_cat)

                    def _on_toggle(checked, r_id=rel_id, t_folder=target_folder):
                        dest = t_folder if checked else ""
                        if self.move_module_file(r_id, dest):
                            self.refresh_navigation_ui()
                            self.load_all_addons()

                    act_mod.triggered.connect(_on_toggle)
                    assign_menu.addAction(act_mod)

                act_imp = menu.addAction(tr("📥 导入外部 .py 模块至此分类...", "📥 Import .py into Category..."))

                def _import_here(checked=False, n_id=nav_id):
                    files, _ = QFileDialog.getOpenFileNames(
                        self.dock_widget,
                        tr("选择要导入的 .py 模块文件", "Select .py Module Files"),
                        "",
                        "Python Addon Files (*.py)"
                    )
                    if files:
                        self.handle_external_py_dropped(files, n_id)

                act_imp.triggered.connect(_import_here)

                if target_folder:
                    act_rename = menu.addAction(tr("✏️ 重命名分类...", "✏️ Rename Category..."))
                    act_rename.triggered.connect(lambda: self.prompt_rename_category_folder(target_folder))

                act_open = menu.addAction(tr("📂 在文件管理器中打开", "📂 Open in System Explorer"))
                act_open.triggered.connect(lambda: open_in_system_explorer(folder_abs))

                if target_folder:
                    menu.addSeparator()
                    act_del = menu.addAction(tr("🗑️ 删除分类 (保留模块文件)...", "🗑️ Delete Category (Keep Module Files)..."))
                    act_del.triggered.connect(lambda: self.prompt_delete_category_folder(target_folder))
            else:
                menu.addSeparator()
                act_open = menu.addAction(tr("📂 打开 addons 目录", "📂 Open addons/ Directory"))
                act_open.triggered.connect(lambda: open_in_system_explorer(self.addons_dir))
        else:
            menu.addSeparator()
            act_open = menu.addAction(tr("📂 打开 addons 目录", "📂 Open addons/ Directory"))
            act_open.triggered.connect(lambda: open_in_system_explorer(self.addons_dir))

        menu.exec_(self.sidebar_list.mapToGlobal(pos))

    def show_module_tab_context_menu(self, rel_id, global_pos):
        menu = QMenu(self.tabs)
        pinned_list = self.config.setdefault("pinned_modules", [])
        is_pinned = rel_id in pinned_list

        act_pin = menu.addAction(
            tr("📌 取消全局常驻" if is_pinned else "📌 设为全局常驻",
               "📌 Unpin from Global" if is_pinned else "📌 Pin Globally")
        )

        def _toggle_pin():
            if rel_id in pinned_list:
                pinned_list.remove(rel_id)
            else:
                pinned_list.append(rel_id)
            self.save_config()
            self.refresh_navigation_ui()
            self.load_all_addons()

        act_pin.triggered.connect(_toggle_pin)

        move_menu = menu.addMenu(tr("📁 移动至其他分类", "📁 Move to Category"))
        for folder in [""] + self.get_all_subfolders(include_empty=True):
            disp = format_folder_display(folder, self.config)
            act_f = move_menu.addAction(disp)

            def _do_move(checked=False, f_name=folder):
                if self.move_module_file(rel_id, f_name):
                    self.refresh_navigation_ui()
                    self.load_all_addons()

            act_f.triggered.connect(_do_move)

        menu.addSeparator()
        abs_file = os.path.join(self.addons_dir, rel_id)
        act_locate = menu.addAction(tr("📂 在文件管理器中定位文件", "📂 Reveal in System Explorer"))
        act_locate.triggered.connect(lambda: open_in_system_explorer(abs_file, select_file=True))

        if not rel_id.endswith("99_module_studio.py"):
            menu.addSeparator()
            act_del = menu.addAction(tr("🗑️ 从磁盘删除该模块 (.py)...", "🗑️ Delete Module (.py) from Disk..."))
            act_del.triggered.connect(lambda: self.prompt_delete_module_file(rel_id))

        menu.exec_(global_pos)

    def refresh_navigation_ui(self):
        if self.ws_combo is None or self.sidebar_list is None:
            return

        self.ws_combo.blockSignals(True)
        self.sidebar_list.blockSignals(True)
        self.ws_combo.clear()
        self.sidebar_list.clear()

        discovered = self.discover_all_addon_classes()
        disabled_set = set(self.config.get("disabled_modules", []))
        enabled_discovered = [d for d in discovered if d["rel_id"] not in disabled_set]

        cat_counts = {}
        for item in enabled_discovered:
            c = item["category"]
            cat_counts[c] = cat_counts.get(c, 0) + 1

        nav_entries = []

        nav_entries.append((
            "all",
            tr(f"🌟 全部工具 ({len(enabled_discovered)})", f"🌟 All Tools ({len(enabled_discovered)})")
        ))

        pinned_set = set(self.config.get("pinned_modules", []))
        pinned_cnt = sum(
            1 for d in enabled_discovered
            if d["rel_id"] in pinned_set or d["rel_id"].endswith("99_module_studio.py")
        )
        nav_entries.append((
            "pin:only",
            tr(f"📌 全局常驻 ({pinned_cnt})", f"📌 Pinned Core ({pinned_cnt})")
        ))

        for folder in self.get_all_subfolders(include_empty=True):
            cnt = cat_counts.get(folder, 0)
            nav_id = f"cat:{folder}"
            disp_name = format_folder_display(folder, self.config)
            nav_entries.append((nav_id, f"📁 {disp_name} ({cnt})"))

        root_cnt = cat_counts.get("", 0)
        nav_entries.append((
            "cat:__root__",
            tr(f"📂 根目录未归类 ({root_cnt})", f"📂 Root Uncategorized ({root_cnt})")
        ))

        active_nav = self.config.get("active_nav", "all")
        selected_idx = 0

        for idx, (nav_id, label) in enumerate(nav_entries):
            self.ws_combo.addItem(label, nav_id)
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, nav_id)
            item.setToolTip(tr(
                f"{label}\n支持拖入模块归类，或右键打开管理菜单",
                f"{label}\nDrop module tabs here to categorize, or right-click for options"
            ))
            self.sidebar_list.addItem(item)
            if nav_id == active_nav:
                selected_idx = idx

        if nav_entries:
            self.ws_combo.setCurrentIndex(selected_idx)
            self.sidebar_list.setCurrentRow(selected_idx)
            self.config["active_nav"] = nav_entries[selected_idx][0]

        self.ws_combo.blockSignals(False)
        self.sidebar_list.blockSignals(False)

    def on_top_combo_switched(self, idx):
        if idx < 0 or self.ws_combo is None:
            return
        nav_id = self.ws_combo.itemData(idx)
        if not nav_id:
            return
        self._activate_nav(nav_id, sync_sidebar=True, sync_combo=False)

    def on_sidebar_row_changed(self, row):
        if row < 0 or self.sidebar_list is None:
            return
        item = self.sidebar_list.item(row)
        if not item:
            return
        nav_id = item.data(Qt.UserRole)
        if not nav_id:
            return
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
        cur = self.config.get("show_left_sidebar", True)
        new_val = not cur
        self.config["show_left_sidebar"] = new_val
        self.save_config()
        if self.sidebar_frame is not None:
            self.sidebar_frame.setVisible(new_val)
        if self.btn_sidebar is not None:
            self.btn_sidebar.setText(
                tr("◀ 收起左侧书签" if new_val else "▶ 展开左侧书签",
                   "◀ Hide Bookmarks" if new_val else "▶ Show Bookmarks")
            )

    def rescan_all(self):
        self._ensure_default_subfolders()
        self.refresh_navigation_ui()
        self.load_all_addons()

    def open_module_manager(self):
        dlg = ModuleManagerDialog(self)
        dlg.exec_()

    def unload_all_addons(self):
        for addon in self.loaded_addons:
            try:
                addon.unload()
            except Exception as e:
                print(f"[ProToolbox] Failed to unload {addon.title}: {e}")
        self.loaded_addons.clear()
        self.loaded_rel_ids.clear()
        if self.tabs is not None:
            self.tabs.clear()

    def discover_all_addon_classes(self):
        i18n_module, base_addon_module = _ensure_core_modules()
        tr_fn = i18n_module.tr
        base_addon_cls = base_addon_module.BaseAddon

        if not os.path.exists(self.addons_dir):
            os.makedirs(self.addons_dir)

        discovered = []
        py_files = []
        for entry in sorted(os.listdir(self.addons_dir)):
            full_path = os.path.join(self.addons_dir, entry)
            if os.path.isfile(full_path):
                if entry.endswith(".py") and not entry.startswith("_"):
                    py_files.append(("", full_path, entry))
            elif os.path.isdir(full_path) and not entry.startswith("_") and not entry.startswith("."):
                for sub_entry in sorted(os.listdir(full_path)):
                    if sub_entry.endswith(".py") and not sub_entry.startswith("_"):
                        sub_full = os.path.join(full_path, sub_entry)
                        rel_id = f"{entry}/{sub_entry}"
                        py_files.append((entry, sub_full, rel_id))

        for category, filepath, rel_id in py_files:
            safe_mod_id = rel_id[:-3].replace("/", "_").replace("\\", "_")
            module_name = f"qgis_pro_addon_{safe_mod_id}"
            try:
                spec = importlib.util.spec_from_file_location(module_name, filepath)
                module = importlib.util.module_from_spec(spec)
                module.tr = tr_fn
                module.BaseAddon = base_addon_cls
                module.current_language = i18n_module.current_language
                module.language_label = i18n_module.language_label
                module.set_language = i18n_module.set_language
                spec.loader.exec_module(module)

                for name, obj in inspect.getmembers(module, inspect.isclass):
                    if getattr(obj, "_is_pro_addon", False) and obj is not base_addon_cls and obj.__name__ != "BaseAddon":
                        default_order = getattr(obj, "order", 99)
                        discovered.append({
                            "cls": obj,
                            "category": category,
                            "filepath": filepath,
                            "rel_id": rel_id,
                            "default_order": default_order
                        })
            except Exception as e:
                self.iface.messageBar().pushMessage(
                    tr_fn("模块读取失败", "Failed to read addon"),
                    f"{rel_id}: {e}",
                    level=Qgis.Warning,
                    duration=5
                )

        return discovered

    def load_all_addons(self):
        self.unload_all_addons()
        discovered = self.discover_all_addon_classes()

        active_nav = self.config.get("active_nav", "all")
        custom_orders = self.config.get("custom_orders", {})
        pinned_set = set(self.config.get("pinned_modules", []))
        disabled_set = set(self.config.get("disabled_modules", []))

        def _sort_key(item):
            rel_id = item["rel_id"]
            if rel_id.endswith("99_module_studio.py"):
                return (999999, 999999, rel_id)
            user_ord = custom_orders.get(rel_id, item["default_order"])
            return (user_ord, item["default_order"], rel_id)

        discovered.sort(key=_sort_key)
        enabled_list = [d for d in discovered if d["rel_id"] not in disabled_set]

        filtered = []
        if active_nav == "all" or active_nav.startswith("ws:"):
            filtered = enabled_list
        elif active_nav.startswith("cat:"):
            target_cat = active_nav[4:]
            if target_cat == "__root__":
                target_cat = ""
            for info in enabled_list:
                rel_id = info["rel_id"]
                if info["category"] == target_cat or rel_id in pinned_set or rel_id.endswith("99_module_studio.py"):
                    filtered.append(info)
        elif active_nav == "pin:only":
            for info in enabled_list:
                rel_id = info["rel_id"]
                if rel_id in pinned_set or rel_id.endswith("99_module_studio.py"):
                    filtered.append(info)
        else:
            filtered = enabled_list

        for info in filtered:
            cls = info["cls"]
            rel_id = info["rel_id"]
            try:
                addon_instance = cls(self.iface, self.dock_widget, self.plugin_dir)
                tab_widget = QWidget()
                addon_instance.setup_ui(tab_widget)

                is_pinned = rel_id in pinned_set
                tab_title = f"📌 {addon_instance.title}" if is_pinned else addon_instance.title
                tab_idx = self.tabs.addTab(tab_widget, tab_title)

                tip_parts = []
                if is_pinned:
                    tip_parts.append(tr("📌 全局常驻模块", "📌 Pinned Module"))
                if info["category"]:
                    disp_cat = format_folder_display(info["category"], self.config)
                    tip_parts.append(f"📁 {disp_cat}")
                tip_parts.append(tr(
                    "支持左右拖动排序、拖向左侧书签归类或右键管理",
                    "Drag left/right to reorder, drag to left bookmarks to categorize, or right-click"
                ))
                self.tabs.setTabToolTip(tab_idx, " | ".join(tip_parts))

                self.loaded_addons.append(addon_instance)
                self.loaded_rel_ids.append(rel_id)
            except Exception as e:
                self.iface.messageBar().pushMessage(
                    tr("模块启动失败", "Failed to start addon"),
                    f"{getattr(cls, 'title', cls.__name__)}: {e}",
                    level=Qgis.Critical,
                    duration=5
                )

        if self.lbl_status is not None:
            self.lbl_status.setText(self._status_text())