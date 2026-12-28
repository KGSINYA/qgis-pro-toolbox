# -*- coding: utf-8 -*-
import os
import shutil
import datetime

from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtWidgets import (QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
                                 QFileDialog, QSpinBox, QMessageBox, QLineEdit, QApplication,
                                 QFrame, QListWidget, QListWidgetItem, QAbstractItemView)
from qgis.core import QgsProject, QgsVectorFileWriter, QgsMapLayer, Qgis

from base_addon import BaseAddon, tr
from safe_log import log_ignored

class AutoSaveAddon(BaseAddon):
    title = tr("💾 自动存档", "💾 Autosave")
    order = 1

    def __init__(self, iface, dock_widget, plugin_dir):
        super().__init__(iface, dock_widget, plugin_dir)
        self.timer = QTimer()
        self.timer.timeout.connect(self.execute_save)
        self.save_history = []
        self.save_folder = ""
        self._last_saved_states = {}
        self.last_save_time = None
        self.last_result = ""
        self.snapshot_dirs = []

    def get_status_info(self):
        """Return a compact status snapshot for the unified task bar."""
        return {
            "enabled": bool(self.timer.isActive()),
            "folder": self.save_folder,
            "last_save_time": (
                self.last_save_time.isoformat(timespec="seconds")
                if self.last_save_time is not None
                else ""
            ),
            "snapshot_count": len(self.snapshot_dirs),
            "last_result": self.last_result,
        }

    def get_commands(self):
        """Safe autosave actions exposed to the global command palette."""
        return [
            {
                "id": "choose_folder",
                "title": tr("选择存档路径", "Choose save folder"),
                "subtitle": tr("自动存档", "Autosave"),
                "keywords": ["存档路径", "存档文件夹", "save folder", "autosave"],
                "icon": "📁",
                "callback": self.choose_folder,
            },
            {
                "id": "toggle_guard",
                "title": (
                    tr("停止自动存档守护", "Stop autosave guard")
                    if self.timer.isActive()
                    else tr("开启自动存档守护", "Start autosave guard")
                ),
                "subtitle": tr("自动存档", "Autosave"),
                "keywords": ["自动存档", "守护", "开启", "停止", "autosave", "guard"],
                "icon": "💾",
                "callback": self.toggle_timer,
            },
        ]

    def unload(self):
        if self.timer.isActive():
            self.timer.stop()

    def setup_ui(self, parent_widget):
        layout = QVBoxLayout(parent_widget)

        btn_folder = QPushButton(tr("📁 选择存档路径", "📁 Choose save folder"))
        btn_folder.clicked.connect(self.choose_folder)

        self.txt_folder = QLineEdit()
        self.txt_folder.setReadOnly(True)
        self.txt_folder.setPlaceholderText(tr("尚未选择存档文件夹...", "No save folder selected yet..."))
        self.txt_folder.setStyleSheet(
            "background-color: #f5f5f5; color: #555; border: 1px solid #ccc; border-radius: 3px;")

        layout_interval = QHBoxLayout()
        layout_interval.addWidget(QLabel(tr("每", "Every")))
        self.spin_interval = QSpinBox()
        self.spin_interval.setRange(1, 120)
        self.spin_interval.setValue(10)
        self.spin_interval.setFixedWidth(60)
        layout_interval.addWidget(self.spin_interval)
        layout_interval.addWidget(QLabel(tr("分钟存一次", "minutes")))
        layout_interval.addStretch()

        layout_max = QHBoxLayout()
        layout_max.addWidget(QLabel(tr("最多保留", "Keep up to")))
        self.spin_max_saves = QSpinBox()
        self.spin_max_saves.setRange(1, 50)
        self.spin_max_saves.setValue(5)
        self.spin_max_saves.setFixedWidth(60)
        layout_max.addWidget(self.spin_max_saves)
        layout_max.addWidget(QLabel(tr("个文件", "backups")))
        layout_max.addStretch()

        self.btn_toggle = QPushButton(tr("▶ 开启守护", "▶ Start autosave"))
        self.btn_toggle.setMinimumHeight(40)
        self.btn_toggle.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold;")
        self.btn_toggle.clicked.connect(self.toggle_timer)

        layout.addWidget(btn_folder)
        layout.addWidget(self.txt_folder)
        self.lbl_path_status = QLabel(tr("📁 尚未选择存档路径", "📁 No save folder selected"))
        self.lbl_path_status.setStyleSheet("color: #64748B; font-size: 11px;")
        layout.addWidget(self.lbl_path_status)
        layout.addSpacing(10)
        layout.addLayout(layout_interval)
        layout.addLayout(layout_max)
        layout.addSpacing(10)
        layout.addWidget(self.btn_toggle)

        self.btn_restore = QPushButton(tr("⏪ 紧急回退到上一存档", "⏪ Emergency restore to previous save"))
        self.btn_restore.setMinimumHeight(35)
        self.btn_restore.setStyleSheet("background-color: #FF9800; color: white; font-weight: bold;")
        self.btn_restore.clicked.connect(self.restore_save)
        layout.addWidget(self.btn_restore)

        self.lbl_snapshots = QLabel(tr("🗂️ 已保存快照 (0)", "🗂️ Saved snapshots (0)"))
        self.lbl_snapshots.setStyleSheet("color: #475569; font-size: 11px;")
        layout.addWidget(self.lbl_snapshots)
        self.snapshot_list = QListWidget()
        self.snapshot_list.setFixedHeight(78)
        self.snapshot_list.setToolTip(tr("双击某个快照可恢复到该快照", "Double-click a snapshot to restore it"))
        self.snapshot_list.itemDoubleClicked.connect(self._restore_snapshot_item)
        layout.addWidget(self.snapshot_list)

        # --- Separator ---
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        line.setContentsMargins(0, 5, 0, 5)
        layout.addWidget(line)

        # --- Batch export UI ---
        layout.addWidget(QLabel(tr("<b>📦 批量数据导出 (Shapefile)</b>",
                                   "<b>📦 Batch data export (Shapefile)</b>")))

        btn_layout = QHBoxLayout()
        self.btn_get_selected = QPushButton(tr("📥 获取选中图层", "📥 Get selected layers"))
        self.btn_get_selected.clicked.connect(self.populate_selected_layers)

        self.btn_get_memory = QPushButton(tr("📝 获取临时图层", "📝 Get temporary layers"))
        self.btn_get_memory.clicked.connect(self.populate_memory_layers)

        btn_layout.addWidget(self.btn_get_selected)
        btn_layout.addWidget(self.btn_get_memory)
        layout.addLayout(btn_layout)

        self.export_list = QListWidget()
        self.export_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.export_list.setFixedHeight(100)
        layout.addWidget(self.export_list)

        self.btn_do_export = QPushButton(tr("🚀 执行批量导出", "🚀 Run batch export"))
        self.btn_do_export.setStyleSheet("background-color: #ff9800; color: white; font-weight: bold; height: 35px;")
        self.btn_do_export.clicked.connect(self.execute_batch_export)
        layout.addWidget(self.btn_do_export)

        layout.addStretch()
        self.update_path_status()
        self.refresh_snapshot_list()

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self.dock_widget, tr("选择存档路径", "Choose save folder"))
        if folder:
            if folder != self.save_folder:
                self._last_saved_states.clear()
                self.save_history.clear()
                self.last_save_time = None
                self.last_result = ""
            self.save_folder = folder
            self.txt_folder.setText(self.save_folder)
            self.txt_folder.setToolTip(tr(f"完整路径:\n{self.save_folder}", f"Full path:\n{self.save_folder}"))
            self.txt_folder.setCursorPosition(len(self.save_folder))
            self.update_path_status()
            self.refresh_snapshot_list()

    def update_path_status(self):
        if not hasattr(self, "lbl_path_status") or self.lbl_path_status is None:
            return
        if not self.save_folder:
            self.lbl_path_status.setText(tr("📁 尚未选择存档路径", "📁 No save folder selected"))
            self.lbl_path_status.setStyleSheet("color: #64748B; font-size: 11px;")
            self.lbl_path_status.setToolTip("")
            return
        if not os.path.isdir(self.save_folder):
            self.lbl_path_status.setText(tr("⚠️ 存档路径不存在", "⚠️ Save folder does not exist"))
            self.lbl_path_status.setStyleSheet("color: #C62828; font-size: 11px;")
            self.lbl_path_status.setToolTip(self.save_folder)
            return
        free_bytes = None
        try:
            free_bytes = shutil.disk_usage(self.save_folder).free
            free_text = (
                f"{free_bytes / (1024 ** 3):.1f} GB"
                if free_bytes >= 1024 ** 3
                else f"{free_bytes / (1024 ** 2):.0f} MB"
            )
        except Exception as exc:
            log_ignored("addons/01_auto_save.py:update_path_status", exc)
            free_text = tr("未知", "unknown")
        writable = os.access(self.save_folder, os.W_OK)
        if not writable:
            text = tr(f"⚠️ 路径不可写 · 剩余空间 {free_text}", f"⚠️ Not writable · Free space {free_text}")
            color = "#C62828"
        elif free_bytes is not None and free_bytes <= 50 * 1024 * 1024:
            text = tr(f"⚠️ 磁盘空间偏低（{free_text}）", f"⚠️ Low disk space ({free_text})")
            color = "#EF6C00"
        else:
            text = tr(f"✅ 路径可写 · 剩余空间 {free_text}", f"✅ Writable · Free space {free_text}")
            color = "#2E7D32"
        self.lbl_path_status.setText(text)
        self.lbl_path_status.setStyleSheet(f"color: {color}; font-size: 11px;")
        self.lbl_path_status.setToolTip(self.save_folder)

    def refresh_snapshot_list(self):
        if not hasattr(self, "snapshot_list") or self.snapshot_list is None:
            return
        self.snapshot_list.clear()
        dirs = []
        if self.save_folder and os.path.isdir(self.save_folder):
            try:
                for name in sorted(os.listdir(self.save_folder)):
                    path = os.path.join(self.save_folder, name)
                    if os.path.isdir(path) and name.startswith("Backup_"):
                        dirs.append(path)
            except Exception as exc:
                log_ignored("addons/01_auto_save.py:refresh_snapshot_list", exc)
        self.snapshot_dirs = dirs
        if dirs and self.last_save_time is None:
            try:
                self.last_save_time = datetime.datetime.strptime(
                    os.path.basename(dirs[-1]), "Backup_%Y%m%d_%H%M%S"
                )
            except ValueError:
                pass
        for path in reversed(dirs):
            item = QListWidgetItem(f"🕘 {os.path.basename(path)}")
            item.setData(Qt.UserRole, path)
            item.setToolTip(path)
            self.snapshot_list.addItem(item)
        if hasattr(self, "lbl_snapshots") and self.lbl_snapshots is not None:
            self.lbl_snapshots.setText(
                tr(f"🗂️ 已保存快照 ({len(dirs)})", f"🗂️ Saved snapshots ({len(dirs)})")
            )

    def toggle_timer(self):
        if not self.save_folder:
            QMessageBox.warning(self.dock_widget, tr("警告", "Warning"),
                                tr("请先选择存档文件夹！", "Please choose a save folder first."))
            return
        if not self.timer.isActive() and (
            not os.path.isdir(self.save_folder) or not os.access(self.save_folder, os.W_OK)
        ):
            QMessageBox.warning(
                self.dock_widget,
                tr("路径不可用", "Folder Unavailable"),
                tr("存档路径不存在或不可写，请重新选择。", "The save folder is missing or not writable. Choose another folder."),
            )
            self.update_path_status()
            return

        if self.timer.isActive():
            self.timer.stop()
            self.btn_toggle.setText(tr("▶ 开启守护", "▶ Start autosave"))
            self.btn_toggle.setStyleSheet("background-color: #4CAF50; color: white;")
        else:
            self._last_saved_states.clear()
            self.timer.start(self.spin_interval.value() * 60 * 1000)
            self.btn_toggle.setText(tr("⏹ 停止守护", "⏹ Stop autosave"))
            self.btn_toggle.setStyleSheet("background-color: #f44336; color: white;")

    def _get_layer_edit_state(self, layer):
        """Return the layer's edit-state fingerprint."""
        stack = layer.undoStack()
        if stack is not None:
            return (stack.index(), stack.count(), layer.isModified())
        return (None, None, layer.isModified())

    def execute_save(self):
        if not self.save_folder:
            return

        layers = QgsProject.instance().mapLayers().values()
        editing_layers = [lyr for lyr in layers if lyr.type() == QgsMapLayer.VectorLayer and lyr.isEditable()]

        if not editing_layers:
            return

        editing_ids = {lyr.id() for lyr in editing_layers}
        self._last_saved_states = {
            layer_id: state for layer_id, state in self._last_saved_states.items()
            if layer_id in editing_ids
        }
        current_states = {lyr.id(): self._get_layer_edit_state(lyr) for lyr in editing_layers}

        # Only create a new backup when an editable layer changed since the last save.
        if not any(self._last_saved_states.get(lid) != state for lid, state in current_states.items()):
            self.iface.statusBarIface().showMessage(
                tr("自动存档：无新修改，已跳过本次保存",
                   "Autosave: No new edits, skipped"), 3000)
            return

        now_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir_name = f"Backup_{now_str}"
        current_backup_path = os.path.join(self.save_folder, backup_dir_name)

        task_center = getattr(self, "task_center", None)
        task = None
        if task_center is not None:
            task = task_center.start_task(
                tr("自动存档", "Autosave"),
                kind="autosave",
                total=len(editing_layers),
                cancellable=False,
                output_dir=current_backup_path,
            )

        try:
            os.makedirs(current_backup_path, exist_ok=True)
        except Exception:
            if task is not None:
                task.finish_failed(
                    error=tr("无法创建备份文件夹", "Could not create the backup folder"),
                    output_dir=self.save_folder,
                )
            return

        saved_count = 0
        failed_count = 0
        for layer_index, layer in enumerate(editing_layers, start=1):
            if task is not None:
                task.set_progress(
                    layer_index - 1,
                    len(editing_layers),
                    tr(f"正在备份第 {layer_index}/{len(editing_layers)} 个图层...",
                       f"Backing up layer {layer_index}/{len(editing_layers)}..."),
                )
            safe_layer_name = "".join(c for c in layer.name() if c.isalnum() or c in (' ', '.', '_')).rstrip()
            file_name = f"{safe_layer_name}.gpkg"
            save_path = os.path.join(current_backup_path, file_name)

            options = QgsVectorFileWriter.SaveVectorOptions()
            options.driverName = "GPKG"
            options.layerName = layer.name()
            context = QgsProject.instance().transformContext()

            result = QgsVectorFileWriter.writeAsVectorFormatV2(layer, save_path, context, options)
            error_code = result[0] if isinstance(result, tuple) else result
            if error_code == QgsVectorFileWriter.NoError:
                saved_count += 1
                self._last_saved_states[layer.id()] = self._get_layer_edit_state(layer)
            else:
                failed_count += 1
        if task is not None:
            task.set_progress(len(editing_layers), len(editing_layers))

        if saved_count == 0:
            try:
                os.rmdir(current_backup_path)
            except OSError:
                pass
            self.last_result = tr("自动存档失败：未能写入备份", "Autosave failed: could not write backup")
            if task is not None:
                task.finish_failed(
                    error=self.last_result,
                    output_dir=self.save_folder,
                )
            self.iface.statusBarIface().showMessage(
                tr("自动存档失败：未能写入备份",
                   "Autosave failed: could not write the backup"), 5000)
            return

        self.save_history.append(current_backup_path)
        self.last_save_time = datetime.datetime.now()
        self.refresh_snapshot_list()
        max_saves = self.spin_max_saves.value()
        while len(self.snapshot_dirs) > max_saves:
            old_dir = self.snapshot_dirs.pop(0)
            if os.path.abspath(old_dir) == os.path.abspath(current_backup_path):
                break
            if os.path.exists(old_dir):
                try:
                    shutil.rmtree(old_dir)
                except Exception as exc:
                    log_ignored("addons/01_auto_save.py:rotate", exc)
        self.refresh_snapshot_list()
        self.update_path_status()

        if failed_count:
            result_msg = tr(
                f"已自动备份 {saved_count} 个图层，{failed_count} 个写入失败",
                f"Autosaved {saved_count} layers, {failed_count} failed to write",
            )
        else:
            result_msg = tr(
                f"已自动备份 {saved_count} 个编辑中图层",
                f"Autosaved {saved_count} layers in edit mode",
            )
        self.last_result = result_msg
        if task is not None:
            task.finish_success(message=result_msg, output_dir=current_backup_path)
        self.iface.statusBarIface().showMessage(result_msg, 5000 if failed_count else 3000)

    def restore_save(self):
        last_backup_dir = ""
        if self.snapshot_dirs:
            last_backup_dir = self.snapshot_dirs[-1]
        elif self.save_history:
            last_backup_dir = self.save_history[-1]
        self.restore_save_from_dir(last_backup_dir)

    def _restore_snapshot_item(self, item):
        if item is None:
            return
        self.restore_save_from_dir(item.data(Qt.UserRole) or "")

    def restore_save_from_dir(self, last_backup_dir):
        if not last_backup_dir:
            QMessageBox.warning(self.dock_widget, tr("警告", "Warning"),
                                tr("当前没有任何可用的存档记录！", "No saved backups are available."))
            return

        if not os.path.exists(last_backup_dir):
            QMessageBox.warning(self.dock_widget, tr("错误", "Error"),
                                tr("最近的存档文件夹已丢失！", "The most recent save folder is missing."))
            return

        reply = QMessageBox.question(
            self.dock_widget, tr("确认回溯", "Confirm restore"),
            tr(f"将加载上一存档文件夹中的所有图层: \n{os.path.basename(last_backup_dir)}\n确认执行？",
               f"All layers in the previous save folder will be loaded:\n{os.path.basename(last_backup_dir)}\nDo you want to continue?"),
            QMessageBox.Yes | QMessageBox.No)

        if reply == QMessageBox.Yes:
            loaded_count = 0
            for file_name in os.listdir(last_backup_dir):
                if file_name.endswith(".gpkg"):
                    file_path = os.path.join(last_backup_dir, file_name)
                    layer_name = f"{tr('回溯_', 'Restored_')}{file_name.replace('.gpkg', '')}"
                    layer = self.iface.addVectorLayer(file_path, layer_name, "ogr")
                    if layer:
                        loaded_count += 1

            if loaded_count > 0:
                self.iface.messageBar().pushMessage(
                    tr("回溯成功", "Restore complete"),
                    tr(f"已成功加载 {loaded_count} 个历史图层",
                       f"Restored {loaded_count} layers from the backup"),
                    level=Qgis.Success, duration=5)
            else:
                self.iface.messageBar().pushMessage(
                    tr("回溯失败", "Restore failed"),
                    tr("存档文件夹中没有找到有效数据", "No valid data was found in the save folder"),
                    level=Qgis.Warning, duration=3)

    def populate_selected_layers(self):
        """Collect the vector layers selected in the QGIS layer tree."""
        self.export_list.clear()
        selected_layers = self.iface.layerTreeView().selectedLayers()
        for layer in selected_layers:
            if layer.type() == QgsMapLayer.VectorLayer:
                item = QListWidgetItem(f"📄 {layer.name()}")
                item.setData(Qt.UserRole, layer.id())
                self.export_list.addItem(item)
        if self.export_list.count() == 0:
            self.iface.messageBar().pushMessage(
                tr("提示", "Notice"),
                tr("未在图层树中选中任何矢量图层", "No vector layers selected in the layer tree"),
                level=1, duration=2)

    def populate_memory_layers(self):
        """Collect every temporary (memory) layer in the project."""
        self.export_list.clear()
        for layer in QgsProject.instance().mapLayers().values():
            if layer.type() == QgsMapLayer.VectorLayer and layer.dataProvider().name() == 'memory':
                item = QListWidgetItem(f"📝 {layer.name()}" + tr(" [临时]", " [Temporary]"))
                item.setData(Qt.UserRole, layer.id())
                self.export_list.addItem(item)
        if self.export_list.count() == 0:
            self.iface.messageBar().pushMessage(
                tr("提示", "Notice"),
                tr("当前项目中没有找到临时图层", "No temporary layers found in the current project"),
                level=1, duration=2)

    def get_batch_export_preflight(self, export_dir):
        details = {
            "layers": [],
            "missing": [],
            "existing": [],
            "crs": [],
            "writable": os.access(export_dir, os.W_OK),
            "free_text": tr("未知", "unknown"),
        }
        if os.path.isdir(export_dir):
            try:
                free_bytes = shutil.disk_usage(export_dir).free
                details["free_text"] = (
                    f"{free_bytes / (1024 ** 3):.1f} GB"
                    if free_bytes >= 1024 ** 3
                    else f"{free_bytes / (1024 ** 2):.0f} MB"
                )
            except Exception as exc:
                log_ignored("addons/01_auto_save.py:preflight", exc)
        for i in range(self.export_list.count()):
            item = self.export_list.item(i)
            layer = QgsProject.instance().mapLayer(item.data(Qt.UserRole))
            if layer is None or layer.type() != QgsMapLayer.VectorLayer:
                details["missing"].append(item.text())
                continue
            safe_name = "".join(c for c in layer.name() if c not in r'\/:*?"<>|')
            path = os.path.join(export_dir, f"{safe_name}.shp")
            crs_obj = layer.crs()
            crs_text = crs_obj.authid() or crs_obj.description() or tr("未知", "Unknown")
            details["layers"].append((layer.name(), crs_text, path))
            if crs_text not in details["crs"]:
                details["crs"].append(crs_text)
            base = os.path.splitext(path)[0]
            if any(os.path.exists(base + ext) for ext in (".shp", ".dbf", ".shx", ".prj", ".cpg")):
                details["existing"].append(os.path.basename(path))
        return details

    def build_batch_export_preflight_text(self, details, export_dir):
        lines_zh = [f"将导出 {len(details['layers'])} 个图层到：\n{export_dir}"]
        lines_en = [f"{len(details['layers'])} layer(s) will be exported to:\n{export_dir}"]
        layer_names = ", ".join(item[0] for item in details["layers"][:5])
        more_layers = "" if len(details["layers"]) <= 5 else tr(f" 等 {len(details['layers'])} 个", f" (+{len(details['layers']) - 5} more)")
        lines_zh.append(f"图层：{layer_names}{more_layers}")
        lines_en.append(f"Layers: {layer_names}{more_layers}")
        crs_text = ", ".join(details["crs"]) or tr("未知", "Unknown")
        lines_zh.append(f"坐标系：{crs_text}")
        lines_en.append(f"CRS: {crs_text}")
        if details["existing"]:
            names = ", ".join(details["existing"][:5])
            more = "" if len(details["existing"]) <= 5 else tr(f" 等 {len(details['existing'])} 个", f" (+{len(details['existing']) - 5} more)")
            lines_zh.append(f"⚠️ 目标文件已存在，将被覆盖：{names}{more}")
            lines_en.append(f"⚠️ Existing target files will be overwritten: {names}{more}")
        else:
            lines_zh.append("目标文件：没有发现同名 Shapefile 覆盖风险")
            lines_en.append("Target files: no existing Shapefile conflicts")
        if details["missing"]:
            lines_zh.append(f"无效/已移除的列表项：{len(details['missing'])} 个")
            lines_en.append(f"Invalid/removed list entries: {len(details['missing'])}")
        if details["writable"]:
            lines_zh.append(f"输出目录可写 · 剩余空间：{details['free_text']}")
            lines_en.append(f"Output folder is writable · Free space: {details['free_text']}")
        else:
            lines_zh.append(f"⚠️ 输出目录不可写 · 剩余空间：{details['free_text']}")
            lines_en.append(f"⚠️ Output folder is not writable · Free space: {details['free_text']}")
        lines_zh.append("\n确认开始导出吗？")
        lines_en.append("\nProceed with export?")
        return tr("\n".join(lines_zh), "\n".join(lines_en))

    def execute_batch_export(self):
        """Export every listed layer to an ESRI Shapefile."""
        if self.export_list.count() == 0:
            self.iface.messageBar().pushMessage(
                tr("提示", "Notice"),
                tr("导出列表为空，请先点击获取图层按钮",
                   "The export list is empty. Add layers with the buttons above first"),
                level=1)
            return

        export_dir = QFileDialog.getExistingDirectory(self.dock_widget, tr("选择导出文件夹", "Choose export folder"))
        if not export_dir:
            return

        preflight = self.get_batch_export_preflight(export_dir)
        if not preflight["layers"]:
            QMessageBox.warning(
                self.dock_widget,
                tr("无法导出", "Cannot Export"),
                tr("导出列表中没有有效的矢量图层，请重新获取图层。",
                   "No valid vector layers are in the export list. Add layers again."),
            )
            return
        if not preflight["writable"]:
            QMessageBox.warning(
                self.dock_widget,
                tr("输出目录不可写", "Folder Not Writable"),
                tr(f"请选择可写的输出目录：\n{export_dir}", f"Choose a writable output folder:\n{export_dir}"),
            )
            self.update_path_status()
            return
        summary = self.build_batch_export_preflight_text(preflight, export_dir)
        reply = QMessageBox.question(
            self.dock_widget,
            tr("批量导出预检", "Batch Export Preflight"),
            summary,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        total = self.export_list.count()
        task = None
        task_center = getattr(self, "task_center", None)
        if task_center is not None:
            task = task_center.start_task(
                tr("批量导出 Shapefile", "Batch export Shapefile"),
                kind="export",
                total=total,
                cancellable=True,
                output_dir=export_dir,
            )

        success_count = 0
        error_count = 0
        cancelled = False
        self.btn_do_export.setEnabled(False)
        self.btn_get_selected.setEnabled(False)
        self.btn_get_memory.setEnabled(False)
        try:
            for i in range(total):
                if task is not None:
                    if task.is_cancelled():
                        cancelled = True
                        break
                    task.set_progress(
                        i,
                        total,
                        tr(f"正在导出第 {i + 1}/{total} 个图层...",
                           f"Exporting layer {i + 1}/{total}..."),
                    )
                    QApplication.processEvents()
                item = self.export_list.item(i)
                layer_id = item.data(Qt.UserRole)
                layer = QgsProject.instance().mapLayer(layer_id)
                if layer:
                    safe_name = "".join(c for c in layer.name() if c not in r'\/:*?"<>|')
                    path = os.path.join(export_dir, f"{safe_name}.shp")
                    options = QgsVectorFileWriter.SaveVectorOptions()
                    options.driverName = "ESRI Shapefile"
                    options.fileEncoding = "UTF-8"
                    try:
                        result = QgsVectorFileWriter.writeAsVectorFormatV3(
                            layer, path, QgsProject.instance().transformContext(), options
                        )
                        error_code = result[0] if isinstance(result, tuple) else result
                    except Exception as exc:
                        log_ignored("addons/01_auto_save.py:execute_batch_export", exc)
                        error_code = -1
                    if error_code == QgsVectorFileWriter.NoError:
                        success_count += 1
                    else:
                        error_count += 1
                if task is not None:
                    task.set_progress(i + 1, total)
        finally:
            self.btn_do_export.setEnabled(True)
            self.btn_get_selected.setEnabled(True)
            self.btn_get_memory.setEnabled(True)

        if cancelled:
            if task is not None:
                task.finish_cancelled(message=tr("已取消批量导出", "Batch export cancelled"))
            self.iface.messageBar().pushMessage(
                tr("已取消", "Cancelled"),
                tr("已取消批量导出，导出列表已保留。", "Batch export cancelled; the layer list was kept."),
                level=1,
                duration=3,
            )
            return

        self.export_list.clear()

        if error_count == 0:
            msg = tr(
                f"成功导出 {success_count} 个图层至: {export_dir}",
                f"Exported {success_count} layers to: {export_dir}",
            )
            if task is not None:
                task.finish_success(message=msg, output_dir=export_dir)
            self.iface.messageBar().pushMessage(
                tr("导出成功", "Export complete"),
                msg,
                level=0, duration=5)
        else:
            msg = tr(
                f"成功: {success_count} 个，失败: {error_count} 个",
                f"Succeeded: {success_count}, failed: {error_count}",
            )
            if task is not None:
                if success_count == 0:
                    task.finish_failed(error=msg, output_dir=export_dir)
                else:
                    task.finish_success(message=msg, output_dir=export_dir)
            self.iface.messageBar().pushMessage(
                tr("完成", "Finished"),
                msg,
                level=1, duration=5)
