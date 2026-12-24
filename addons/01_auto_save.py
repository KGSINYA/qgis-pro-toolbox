# -*- coding: utf-8 -*-
import os
import shutil
import datetime

from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtWidgets import (QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
                                 QFileDialog, QSpinBox, QMessageBox, QLineEdit,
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

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self.dock_widget, tr("选择存档路径", "Choose save folder"))
        if folder:
            if folder != self.save_folder:
                self._last_saved_states.clear()
            self.save_folder = folder
            self.txt_folder.setText(self.save_folder)
            self.txt_folder.setToolTip(tr(f"完整路径:\n{self.save_folder}", f"Full path:\n{self.save_folder}"))
            self.txt_folder.setCursorPosition(len(self.save_folder))

    def toggle_timer(self):
        if not self.save_folder:
            QMessageBox.warning(self.dock_widget, tr("警告", "Warning"),
                                tr("请先选择存档文件夹！", "Please choose a save folder first."))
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

        try:
            os.makedirs(current_backup_path, exist_ok=True)
        except Exception:
            return

        saved_count = 0
        failed_count = 0
        for layer in editing_layers:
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

        if saved_count == 0:
            try:
                os.rmdir(current_backup_path)
            except OSError:
                pass
            self.iface.statusBarIface().showMessage(
                tr("自动存档失败：未能写入备份",
                   "Autosave failed: could not write the backup"), 5000)
            return

        self.save_history.append(current_backup_path)

        while len(self.save_history) > self.spin_max_saves.value():
            old_dir = self.save_history.pop(0)
            if os.path.exists(old_dir):
                try:
                    shutil.rmtree(old_dir)
                except Exception as exc:  # nosec B110
                    log_ignored("addons/01_auto_save.py:175", exc)

        if failed_count:
            self.iface.statusBarIface().showMessage(
                tr(f"已自动备份 {saved_count} 个图层，{failed_count} 个写入失败",
                   f"Autosaved {saved_count} layers, {failed_count} failed to write"), 5000)
        else:
            self.iface.statusBarIface().showMessage(
                tr(f"已自动备份 {saved_count} 个编辑中图层",
                   f"Autosaved {saved_count} layers in edit mode"), 3000)

    def restore_save(self):
        if not self.save_history:
            QMessageBox.warning(self.dock_widget, tr("警告", "Warning"),
                                tr("当前没有任何可用的存档记录！", "No saved backups are available."))
            return

        last_backup_dir = self.save_history[-1]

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

        success_count = 0
        error_count = 0

        for i in range(self.export_list.count()):
            item = self.export_list.item(i)
            layer_id = item.data(Qt.UserRole)
            layer = QgsProject.instance().mapLayer(layer_id)
            if layer:
                safe_name = "".join(c for c in layer.name() if c not in r'\/:*?"<>|')
                path = os.path.join(export_dir, f"{safe_name}.shp")
                options = QgsVectorFileWriter.SaveVectorOptions()
                options.driverName = "ESRI Shapefile"
                options.fileEncoding = "UTF-8"

                result = QgsVectorFileWriter.writeAsVectorFormatV3(
                    layer, path, QgsProject.instance().transformContext(), options
                )

                error_code = result[0] if isinstance(result, tuple) else result

                if error_code == QgsVectorFileWriter.NoError:
                    success_count += 1
                else:
                    error_count += 1

        self.export_list.clear()

        if error_count == 0:
            self.iface.messageBar().pushMessage(
                tr("导出成功", "Export complete"),
                tr(f"成功导出 {success_count} 个图层至: {export_dir}",
                   f"Exported {success_count} layers to: {export_dir}"),
                level=0, duration=5)
        else:
            self.iface.messageBar().pushMessage(
                tr("完成", "Finished"),
                tr(f"成功: {success_count} 个，失败: {error_count} 个",
                   f"Succeeded: {success_count}, failed: {error_count}"),
                level=1, duration=5)
