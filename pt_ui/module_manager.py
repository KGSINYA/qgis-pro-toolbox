# -*- coding: utf-8 -*-
"""Module/category manager dialog and its drag-and-drop tree."""
import json
import os

from qgis.PyQt.QtCore import Qt, QMimeData
from qgis.PyQt.QtGui import QColor, QDrag
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QDialog, QFileDialog, QHBoxLayout, QHeaderView,
    QLabel, QMenu, QMessageBox, QPushButton, QTextEdit, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout,
)
from i18n import tr

try:
    from ..pt_core.constants import MIME_TAB_RELID, MIME_TREE_RELID, STUDIO_FILE
    from ..pt_core.helpers import (
        _extract_py_urls, _normalize_custom_orders, format_folder_display,
        open_in_system_explorer,
    )
except ImportError:
    from pt_core.constants import MIME_TAB_RELID, MIME_TREE_RELID, STUDIO_FILE
    from pt_core.helpers import (
        _extract_py_urls, _normalize_custom_orders, format_folder_display,
        open_in_system_explorer,
    )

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
        export_keys = (
            "pinned_modules", "disabled_modules", "custom_orders", "folder_aliases",
            "shortcut_overrides", "show_left_sidebar", "show_context_bar",
            "command_aliases",
        )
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
            for k in (
                "pinned_modules", "disabled_modules", "custom_orders", "folder_aliases",
                "shortcut_overrides", "show_left_sidebar", "show_context_bar",
                "command_aliases",
            ):
                if k in data:
                    self.plugin.config[k] = data[k]
            self.plugin.config["custom_orders"] = _normalize_custom_orders(
                self.plugin.config.get("custom_orders", {})
            )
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
                    ch.setText(3, str(rank))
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
                    custom_orders[rel_id] = rank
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
                custom_orders[r_id] = idx + 1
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
