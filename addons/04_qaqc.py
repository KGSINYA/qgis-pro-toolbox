# -*- coding: utf-8 -*-
from qgis.PyQt import sip
from qgis.PyQt.QtCore import Qt, QVariant
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QColorDialog,
    QComboBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)
from qgis.core import (
    QgsFeatureRequest,
    QgsField,
    QgsFillSymbol,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsProject,
    QgsRuleBasedRenderer,
    QgsSimpleLineSymbolLayer,
    QgsWkbTypes,
)

from base_addon import BaseAddon, tr

def _is_valid_layer(layer) -> bool:
    if layer is None:
        return False
    try:
        if sip.isdeleted(layer):
            return False
        return layer.isValid()
    except RuntimeError:
        return False

class QaqcAddon(BaseAddon):
    title = tr("属性质检", "Attribute Review")
    order = 4

    def __init__(self, iface, dock_widget, plugin_dir):
        super().__init__(iface, dock_widget, plugin_dir)
        self.qaqc_target_layer_id = None
        self.history_ids = []
        self._approve_key = "F8"
        self._flag_key = "F9"

        # 默认状态配色：未审(警示红)、已通过(翡翠绿)、存疑待改(醒目紫)
        self.color_unreviewed = QColor("#FF3B30")
        self.color_approved = QColor("#28CD41")
        self.color_flagged = QColor("#AF52DE")

    def unload(self):
        self._clear_shortcuts()

    def _clear_shortcuts(self):
        """Disable (not delete) the review hotkeys; main.py clears them on unmount."""
        self.set_shortcut_enabled("qa_pass", False)
        self.set_shortcut_enabled("qa_flag", False)

    def get_commands(self):
        return [
            {
                "id": "refresh_layers",
                "title": tr("刷新质检图层列表", "Refresh QA/QC layer list"),
                "subtitle": tr("属性质检", "Attribute Review"),
                "keywords": ["质检", "图层列表", "刷新", "QA", "refresh"],
                "icon": "🔄",
                "callback": self.qaqc_populate_layers,
            },
            {
                "id": "apply_symbology",
                "title": tr("应用质检轮廓配色", "Apply QA outline colors"),
                "subtitle": tr("属性质检", "Attribute Review"),
                "keywords": ["质检", "轮廓", "配色", "QA", "symbology"],
                "icon": "🎨",
                "callback": self.qaqc_apply_symbology,
            },
        ]

    def setup_ui(self, parent_widget):
        # Registered disabled; enabled while a review task runs.
        self.register_shortcut(
            "qa_pass",
            tr("标记通过(1)", "Approve (1)"),
            "F8",
            lambda: self.qaqc_run_logic(status_val=1),
            context=Qt.ApplicationShortcut,
            enabled=False,
        )
        self.register_shortcut(
            "qa_flag",
            tr("标记存疑(2)", "Flag (2)"),
            "F9",
            lambda: self.qaqc_run_logic(status_val=2),
            context=Qt.ApplicationShortcut,
            enabled=False,
        )
        self._approve_key = self.shortcut_key_text("qa_pass", "F8")
        self._flag_key = self.shortcut_key_text("qa_flag", "F9")

        layout = QVBoxLayout(parent_widget)
        layout.setSpacing(6)

        # ==================== 1. 选择目标图层 ====================
        layer_top_layout = QHBoxLayout()
        layer_top_layout.addWidget(
            QLabel(tr("<b>1. 选择目标矢量图层:</b>", "<b>1. Select Target Vector Layer:</b>"))
        )
        self.qaqc_refresh_btn = QPushButton(tr("🔄 刷新列表", "🔄 Refresh"))
        self.qaqc_refresh_btn.clicked.connect(self.qaqc_populate_layers)
        layer_top_layout.addWidget(self.qaqc_refresh_btn)
        layout.addLayout(layer_top_layout)

        self.qaqc_layer_combo = QComboBox()
        self.qaqc_layer_combo.currentIndexChanged.connect(self.qaqc_update_progress)
        layout.addWidget(self.qaqc_layer_combo)

        # ==================== 2. 初始化与简单线轮廓渲染 ====================
        sym_group = QGroupBox(tr("2. 状态字段与简单线轮廓渲染", "2. Status Field & Simple Line Outline"))
        sym_layout = QVBoxLayout(sym_group)
        sym_layout.setSpacing(5)

        self.qaqc_init_btn = QPushButton(
            tr(
                "🛠️ 初始化 QA_Status 字段并应用简单线配色",
                "🛠️ Init QA_Status Field & Apply Simple Line Rules",
            )
        )
        self.qaqc_init_btn.setStyleSheet(
            "background-color: #E6F4FF; color: #0958D9; font-weight: bold; padding: 5px;"
        )
        self.qaqc_init_btn.clicked.connect(self.qaqc_init_layer)
        sym_layout.addWidget(self.qaqc_init_btn)

        # 颜色选择行
        color_row = QHBoxLayout()
        self.btn_color_unrev = QPushButton()
        self.btn_color_unrev.clicked.connect(lambda: self.pick_color("unreviewed"))
        self.btn_color_pass = QPushButton()
        self.btn_color_pass.clicked.connect(lambda: self.pick_color("approved"))
        self.btn_color_flag = QPushButton()
        self.btn_color_flag.clicked.connect(lambda: self.pick_color("flagged"))

        self._update_color_buttons()

        color_row.addWidget(self.btn_color_unrev)
        color_row.addWidget(self.btn_color_pass)
        color_row.addWidget(self.btn_color_flag)
        sym_layout.addLayout(color_row)

        self.btn_apply_sym = QPushButton(tr("🎨 刷新图层轮廓配色", "🎨 Apply Outline Colors"))
        self.btn_apply_sym.clicked.connect(self.qaqc_apply_symbology)
        sym_layout.addWidget(self.btn_apply_sym)

        layout.addWidget(sym_group)

        # ==================== 3. 快捷键与视图跳转设置 ====================
        key_group = QGroupBox(tr("3. 快捷键与视图跳转设置", "3. Hotkeys & Navigation"))
        key_vbox = QVBoxLayout(key_group)
        key_vbox.setSpacing(5)

        hotkey_info = QLabel(
            tr(
                f"⌨️ <b>固定快捷键：</b> 按 <b><font color='#28CD41'>{self._approve_key}</font></b> 标记【合格通过(1)】 ｜ 按 <b><font color='#AF52DE'>{self._flag_key}</font></b> 标记【存疑待改(2)】<br>"
                "💡 <i>图层采用 <b>轮廓：简单线</b> 渲染，选中时仅高亮边界轮廓，内部完全透明不遮挡底图。</i>",
                f"⌨️ <b>Fixed Hotkeys:</b> Press <b><font color='#28CD41'>{self._approve_key}</font></b> = Approve(1) ｜ Press <b><font color='#AF52DE'>{self._flag_key}</font></b> = Flag(2)<br>"
                "💡 <i>Rendered with <b>Outline: Simple Line</b> so selection only highlights the border.</i>",
            )
        )
        hotkey_info.setWordWrap(True)
        hotkey_info.setStyleSheet("font-size: 11px; color: #334155;")
        key_vbox.addWidget(hotkey_info)

        zoom_row = QHBoxLayout()
        zoom_row.addWidget(QLabel(tr("🔍 跳转视角模式:", "🔍 Navigation Mode:")))
        self.qaqc_zoom_combo = QComboBox()
        self.qaqc_zoom_combo.addItems(
            [
                tr("自动缩放至图斑 (推荐)", "Zoom to Feature (with buffer)"),
                tr("仅平移中心 (保持当前地图比例尺)", "Pan to Center (keep current scale)"),
            ]
        )
        zoom_row.addWidget(self.qaqc_zoom_combo, 1)
        key_vbox.addLayout(zoom_row)

        layout.addWidget(key_group)

        # ==================== 4. 实时进度仪表盘 ====================
        prog_frame = QFrame()
        prog_frame.setStyleSheet(
            "QFrame { background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 4px; padding: 4px; }"
        )
        prog_layout = QVBoxLayout(prog_frame)
        prog_layout.setContentsMargins(6, 4, 6, 4)
        prog_layout.setSpacing(3)

        self.qaqc_prog_label = QLabel(tr("📊 进度统计: 等待选择图层...", "📊 Progress: Waiting for layer..."))
        self.qaqc_prog_label.setStyleSheet("font-size: 11px; font-weight: bold; color: #334155; border: none;")
        prog_layout.addWidget(self.qaqc_prog_label)

        self.qaqc_prog_bar = QProgressBar()
        self.qaqc_prog_bar.setMaximumHeight(14)
        self.qaqc_prog_bar.setValue(0)
        self.qaqc_prog_bar.setStyleSheet(
            "QProgressBar { border: 1px solid #CBD5E1; border-radius: 3px; text-align: center; font-size: 10px; }"
            "QProgressBar::chunk { background-color: #28CD41; }"
        )
        prog_layout.addWidget(self.qaqc_prog_bar)
        layout.addWidget(prog_frame)

        # ==================== 5. 启动审查主按钮 & 手动操控栏 ====================
        self.qaqc_start_btn = QPushButton(
            tr(
                f"4. ▶ 启动高速审查任务 ({self._approve_key}通过 / {self._flag_key}存疑)",
                f"4. ▶ Start High-Speed Review ({self._approve_key} / {self._flag_key})",
            )
        )
        self.qaqc_start_btn.setCheckable(True)
        self.qaqc_start_btn.setStyleSheet(
            "background-color: #E6FFFB; color: #006D75; font-weight: bold; height: 34px; font-size: 13px;"
        )
        self.qaqc_start_btn.clicked.connect(self.qaqc_toggle_shortcut)
        layout.addWidget(self.qaqc_start_btn)

        nav_row = QHBoxLayout()
        self.btn_prev = QPushButton(tr("⬅️ 上一个", "⬅️ Prev"))
        self.btn_prev.setToolTip(tr("撤回刚才审查过的上一个要素并重新高亮", "Go back to previously reviewed feature"))
        self.btn_prev.clicked.connect(self.qaqc_go_previous)

        self.btn_next = QPushButton(tr("⏭️ 跳至下一个未审", "⏭️ Next Unreviewed"))
        self.btn_next.clicked.connect(self.qaqc_manual_next)

        self.btn_reset_cur = QPushButton(tr("🔄 设为未审(0)", "🔄 Reset(0)"))
        self.btn_reset_cur.setToolTip(tr("将当前选中的要素重置为未审状态", "Reset active feature to unreviewed"))
        self.btn_reset_cur.clicked.connect(lambda: self.qaqc_mark_current(0, jump_next=False))

        nav_row.addWidget(self.btn_prev)
        nav_row.addWidget(self.btn_next)
        nav_row.addWidget(self.btn_reset_cur)
        layout.addLayout(nav_row)

        self.qaqc_status_label = QLabel(tr("当前状态: 未启动", "Status: Not started"))
        self.qaqc_status_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.qaqc_status_label)

        layout.addStretch()
        self.qaqc_populate_layers()

    # ==========================================================
    # 颜色选择器与按钮样式更新
    # ==========================================================
    def _update_color_buttons(self):
        self.btn_color_unrev.setText(
            tr(f"🔴 未审边框 ({self.color_unreviewed.name()})", f"🔴 Unreviewed ({self.color_unreviewed.name()})")
        )
        self.btn_color_unrev.setStyleSheet(
            f"background-color: {self.color_unreviewed.name()}; color: white; font-weight: bold; padding: 4px; border-radius: 3px;"
        )
        self.btn_color_pass.setText(
            tr(f"🟢 已审边框 ({self.color_approved.name()})", f"🟢 Approved ({self.color_approved.name()})")
        )
        self.btn_color_pass.setStyleSheet(
            f"background-color: {self.color_approved.name()}; color: white; font-weight: bold; padding: 4px; border-radius: 3px;"
        )
        self.btn_color_flag.setText(
            tr(f"🟣 存疑边框 ({self.color_flagged.name()})", f"🟣 Flagged ({self.color_flagged.name()})")
        )
        self.btn_color_flag.setStyleSheet(
            f"background-color: {self.color_flagged.name()}; color: white; font-weight: bold; padding: 4px; border-radius: 3px;"
        )

    def pick_color(self, target_type):
        init_c = {
            "unreviewed": self.color_unreviewed,
            "approved": self.color_approved,
            "flagged": self.color_flagged,
        }.get(target_type, self.color_unreviewed)

        c = QColorDialog.getColor(init_c, self.dock_widget, tr("选择边框渲染颜色", "Select Outline Color"))
        if c.isValid():
            if target_type == "unreviewed":
                self.color_unreviewed = c
            elif target_type == "approved":
                self.color_approved = c
            elif target_type == "flagged":
                self.color_flagged = c
            self._update_color_buttons()
            self.qaqc_apply_symbology()

    # ==========================================================
    # 图层安全获取与列表刷新
    # ==========================================================
    def _get_current_layer(self):
        layer_id = self.qaqc_layer_combo.currentData()
        if not layer_id:
            return None
        lyr = QgsProject.instance().mapLayer(layer_id)
        return lyr if _is_valid_layer(lyr) else None

    def qaqc_populate_layers(self):
        current_id = self.qaqc_layer_combo.currentData()
        self.qaqc_layer_combo.blockSignals(True)
        self.qaqc_layer_combo.clear()

        for layer in QgsProject.instance().mapLayers().values():
            if _is_valid_layer(layer) and layer.type() == 0:  # VectorLayer
                status = tr(" [编辑中]", " [Editing]") if layer.isEditable() else ""
                self.qaqc_layer_combo.addItem(layer.name() + status, layer.id())

        if current_id:
            idx = self.qaqc_layer_combo.findData(current_id)
            if idx != -1:
                self.qaqc_layer_combo.setCurrentIndex(idx)
        self.qaqc_layer_combo.blockSignals(False)
        self.qaqc_update_progress()

    def set_target_layer(self, layer):
        """Select a vector layer passed from the workbench context bar."""
        if not _is_valid_layer(layer) or layer.type() != 0:
            return False
        self.qaqc_populate_layers()
        idx = self.qaqc_layer_combo.findData(layer.id())
        if idx < 0:
            return False
        self.qaqc_layer_combo.setCurrentIndex(idx)
        self.qaqc_update_progress()
        return True

    def qaqc_init_layer(self):
        layer = self._get_current_layer()
        if not layer:
            return

        if not layer.isEditable():
            layer.startEditing()

        if layer.fields().indexOf("QA_Status") == -1:
            layer.dataProvider().addAttributes([QgsField("QA_Status", QVariant.Int)])
            layer.updateFields()
            self.iface.messageBar().pushMessage(
                tr("操作成功", "Success"),
                tr("已在图层中创建 QA_Status 字段并应用简单线轮廓渲染。", "QA_Status field created and simple line outline applied."),
                level=0,
            )
        else:
            self.iface.messageBar().pushMessage(
                tr("提示", "Notice"),
                tr("QA_Status 字段已存在，已为您同步更新简单线轮廓渲染。", "QA_Status exists. Updated simple line outline."),
                level=0,
            )

        self.qaqc_apply_symbology()
        self.qaqc_populate_layers()

    # ==========================================================
    # 核心：使用“轮廓：简单线”渲染，选中时仅高亮轮廓不涂黄面
    # ==========================================================
    def _create_symbol_for_layer(self, layer, color: QColor):
        geom_type = layer.geometryType()
        r, g, b = color.red(), color.green(), color.blue()

        if geom_type == QgsWkbTypes.PolygonGeometry:
            sym = QgsFillSymbol()
            sym.deleteSymbolLayer(0)  # 移除默认的“简单填充”

            # 改用“轮廓：简单线”，彻底避免选中时整个面变黄
            line_layer = QgsSimpleLineSymbolLayer()
            line_layer.setColor(QColor(r, g, b, 255))
            line_layer.setWidth(0.6)
            sym.appendSymbolLayer(line_layer)

        elif geom_type == QgsWkbTypes.LineGeometry:
            sym = QgsLineSymbol.createSimple(
                {
                    "line_color": f"{r},{g},{b},255",
                    "line_width": "0.6",
                }
            )
        else:
            sym = QgsMarkerSymbol.createSimple(
                {
                    "name": "circle",
                    "color": "0,0,0,0",
                    "outline_color": f"{r},{g},{b},255",
                    "outline_width": "0.6",
                    "size": "4.0",
                }
            )
        return sym

    def qaqc_apply_symbology(self):
        layer = self._get_current_layer()
        if not layer or layer.fields().indexOf("QA_Status") == -1:
            return

        root_rule = QgsRuleBasedRenderer.Rule(None)

        rules_cfg = [
            (
                tr("🔴 未审查 (Unreviewed)", "🔴 Unreviewed"),
                '"QA_Status" IS NULL OR "QA_Status" = 0',
                self.color_unreviewed,
            ),
            (
                tr("🟢 已审通过 (Approved)", "🟢 Approved"),
                '"QA_Status" = 1',
                self.color_approved,
            ),
            (
                tr("🟣 存疑待改 (Flagged)", "🟣 Flagged"),
                '"QA_Status" = 2',
                self.color_flagged,
            ),
        ]

        for label, expr, col in rules_cfg:
            sym = self._create_symbol_for_layer(layer, col)
            rule = QgsRuleBasedRenderer.Rule(sym)
            rule.setLabel(label)
            rule.setFilterExpression(expr)
            root_rule.appendChild(rule)

        renderer = QgsRuleBasedRenderer(root_rule)
        layer.setRenderer(renderer)
        layer.triggerRepaint()
        self.iface.mapCanvas().refresh()
        self.iface.layerTreeView().refreshLayerSymbology(layer.id())
        self.qaqc_update_progress()

    # ==========================================================
    # 进度统计更新
    # ==========================================================
    def qaqc_update_progress(self):
        layer = self._get_current_layer()
        if not layer:
            self.qaqc_prog_label.setText(tr("📊 进度统计: 未选择图层", "📊 Progress: No layer selected"))
            self.qaqc_prog_bar.setValue(0)
            return

        idx = layer.fields().indexOf("QA_Status")
        total = layer.featureCount()
        if idx == -1 or total <= 0:
            self.qaqc_prog_label.setText(
                tr(
                    f"📊 总要素: {total} (尚未初始化 QA_Status 字段)",
                    f"📊 Total: {total} (QA_Status not initialized)",
                )
            )
            self.qaqc_prog_bar.setValue(0)
            return

        approved = 0
        flagged = 0
        req = QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry).setSubsetOfAttributes([idx])
        for feat in layer.getFeatures(req):
            val = feat.attribute(idx)
            if val == 1:
                approved += 1
            elif val == 2:
                flagged += 1

        unrev = max(0, total - approved - flagged)
        done = approved + flagged
        pct = int(round((done / total) * 100)) if total > 0 else 0

        self.qaqc_prog_label.setText(
            tr(
                f"📊 已审通过: {approved} ｜ 存疑: {flagged} ｜ 待审: {unrev} (总计: {total})",
                f"📊 Approved: {approved} | Flagged: {flagged} | Remaining: {unrev} (Total: {total})",
            )
        )
        self.qaqc_prog_bar.setValue(pct)

    # ==========================================================
    # 启动/停止快捷键监听
    # ==========================================================
    def qaqc_toggle_shortcut(self, checked):
        if checked:
            layer = self._get_current_layer()
            if not layer:
                self.qaqc_start_btn.setChecked(False)
                return

            self.qaqc_target_layer_id = layer.id()

            if not layer.isEditable():
                layer.startEditing()
            if layer.fields().indexOf("QA_Status") == -1:
                self.qaqc_init_layer()
            else:
                self.qaqc_apply_symbology()

            self._clear_shortcuts()

            self.set_shortcut_enabled("qa_pass", True)
            self.set_shortcut_enabled("qa_flag", True)

            self.qaqc_start_btn.setText(tr("4. ⏹ 停止审查任务", "4. ⏹ Stop Review Task"))
            self.qaqc_start_btn.setStyleSheet(
                "background-color: #FFEFE6; color: #D4380D; font-weight: bold; height: 34px; font-size: 13px;"
            )
            self.qaqc_status_label.setText(
                tr(
                    f"🟢 运行中: [{self._approve_key}] 标记通过 ｜ [{self._flag_key}] 标记存疑 ｜ 简单线轮廓无遮挡",
                    f"🟢 Running: [{self._approve_key}] = Approve ｜ [{self._flag_key}] = Flag ｜ Simple line outline",
                )
            )
            self.qaqc_status_label.setStyleSheet("color: #0066CC; font-weight: bold;")

            self.qaqc_layer_combo.setEnabled(False)
            self.qaqc_refresh_btn.setEnabled(False)

            self.qaqc_jump_to_next(layer)
        else:
            self._clear_shortcuts()
            layer = self._get_target_layer()
            if layer:
                layer.removeSelection()
            self.qaqc_target_layer_id = None

            self.qaqc_start_btn.setText(
                tr(
                    f"4. ▶ 启动高速审查任务 ({self._approve_key}通过 / {self._flag_key}存疑)",
                    f"4. ▶ Start High-Speed Review ({self._approve_key} / {self._flag_key})",
                )
            )
            self.qaqc_start_btn.setStyleSheet(
                "background-color: #E6FFFB; color: #006D75; font-weight: bold; height: 34px; font-size: 13px;"
            )
            self.qaqc_status_label.setText(tr("当前状态: 未启动", "Status: Not started"))
            self.qaqc_status_label.setStyleSheet("color: black;")

            self.qaqc_layer_combo.setEnabled(True)
            self.qaqc_refresh_btn.setEnabled(True)
            self.qaqc_populate_layers()

    # ==========================================================
    # 审查打标与自动跳转逻辑
    # ==========================================================
    def _get_target_layer(self):
        if not self.qaqc_target_layer_id:
            return self._get_current_layer()
        lyr = QgsProject.instance().mapLayer(self.qaqc_target_layer_id)
        return lyr if _is_valid_layer(lyr) else self._get_current_layer()

    def _get_active_feature_id(self, layer):
        sel = layer.selectedFeatureIds()
        return list(sel)[0] if sel else None

    def qaqc_run_logic(self, status_val=1):
        layer = self._get_target_layer()
        if not layer or not layer.isEditable():
            self.iface.messageBar().pushMessage(
                tr("错误", "Error"),
                tr("目标图层已退出编辑模式，任务中止。", "The target layer left edit mode. Task aborted."),
                level=2,
            )
            if self.qaqc_start_btn.isChecked():
                self.qaqc_start_btn.click()
            return

        fid = self._get_active_feature_id(layer)
        if fid is None:
            self.qaqc_jump_to_next(layer)
            return

        self.qaqc_mark_current(status_val, jump_next=True, target_fid=fid)

    def qaqc_mark_current(self, status_val, jump_next=True, target_fid=None):
        layer = self._get_target_layer()
        if not layer:
            return
        if not layer.isEditable():
            layer.startEditing()

        fid = target_fid if target_fid is not None else self._get_active_feature_id(layer)
        if fid is None:
            return

        field_idx = layer.fields().indexOf("QA_Status")
        if field_idx == -1:
            self.iface.messageBar().pushMessage(
                tr("错误", "Error"),
                tr("未找到 QA_Status 字段，请先点击初始化按钮。", "QA_Status field not found. Run Initialization first."),
                level=2,
            )
            return

        layer.beginEditCommand("Update QA Status")
        layer.changeAttributeValue(fid, field_idx, status_val)
        if status_val in (1, 2):
            self.history_ids.append(fid)
        layer.endEditCommand()

        layer.removeSelection()
        layer.triggerRepaint()
        self.iface.mapCanvas().refresh()
        self.qaqc_update_progress()

        if jump_next:
            self.qaqc_jump_to_next(layer)

    def qaqc_manual_next(self):
        layer = self._get_target_layer()
        if layer:
            self.qaqc_jump_to_next(layer)

    def qaqc_go_previous(self):
        layer = self._get_target_layer()
        if not layer or not self.history_ids:
            self.iface.messageBar().pushMessage(
                tr("提示", "Notice"),
                tr("没有可退回的上一条审查记录。", "No previous review history available."),
                level=0,
            )
            return

        prev_fid = self.history_ids.pop()
        req = QgsFeatureRequest().setFilterFid(prev_fid)
        feat = next(layer.getFeatures(req), None)
        if feat:
            self._focus_feature(layer, feat)

    def _focus_feature(self, layer, feat):
        """使用 QGIS 原生缩放/平移，自动处理图层与画布的坐标系转换。"""
        layer.selectByIds([feat.id()])

        canvas = self.iface.mapCanvas()
        geom = feat.geometry()
        if geom and not geom.isEmpty():
            if self.qaqc_zoom_combo.currentIndex() == 0:
                # 缩放至选中图斑后再拉远 25%，给四周留出边距。
                canvas.zoomToSelected(layer)
                canvas.zoomByFactor(1.25)
            else:
                # 只平移中心，保持当前比例尺。
                canvas.panToSelected(layer)
        canvas.refresh()

    def qaqc_jump_to_next(self, layer):
        request = QgsFeatureRequest().setFilterExpression('"QA_Status" IS NULL OR "QA_Status" = 0')
        request.setLimit(1)
        next_features = list(layer.getFeatures(request))

        if next_features:
            self._focus_feature(layer, next_features[0])
        else:
            layer.removeSelection()
            layer.triggerRepaint()
            self.iface.mapCanvas().refresh()
            self.iface.messageBar().pushMessage(
                tr("🎉 任务完成", "🎉 Task Completed"),
                tr("当前图层所有要素已全部审查完毕！", "All unreviewed features in the current layer have been reviewed!"),
                level=0,
            )
