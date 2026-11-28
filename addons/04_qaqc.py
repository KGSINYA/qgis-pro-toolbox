# -*- coding: utf-8 -*-
from qgis.PyQt.QtCore import Qt, QVariant
from qgis.PyQt.QtGui import QKeySequence, QColor
from qgis.PyQt.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QShortcut, QColorDialog, QCheckBox,
    QProgressBar, QGroupBox, QFrame
)
from qgis.core import (
    QgsProject, QgsField, QgsFeatureRequest, QgsWkbTypes,
    QgsSymbol, QgsRuleBasedRenderer, QgsFillSymbol,
    QgsLineSymbol, QgsMarkerSymbol
)

from base_addon import BaseAddon, tr
from safe_log import log_ignored

class QaqcAddon(BaseAddon):
    title = tr("属性质检", "Attribute Review")
    order = 4

    def __init__(self, iface, dock_widget, plugin_dir):
        super().__init__(iface, dock_widget, plugin_dir)
        self.qaqc_shortcut_pass = None
        self.qaqc_shortcut_flag = None
        self.qaqc_target_layer = None
        self.history_ids = []  # 记录审查历史，支持“返回上一个”

        # 默认状态配色：未审(玫红)、已通过(翠绿)、存疑待改(亮紫/蓝紫)
        self.color_unreviewed = QColor("#FF3B30")  # 纯正警示红
        self.color_approved = QColor("#28CD41")    # 纯正翡翠绿
        self.color_flagged = QColor("#AF52DE")     # 醒目紫罗兰

    def unload(self):
        self._clear_shortcuts()

    def _clear_shortcuts(self):
        for attr in ("qaqc_shortcut_pass", "qaqc_shortcut_flag"):
            sc = getattr(self, attr, None)
            if sc is not None:
                try:
                    sc.setEnabled(False)
                    sc.deleteLater()
                except Exception as exc:  # nosec B110
                    log_ignored("addons/04_qaqc.py:43", exc)
                setattr(self, attr, None)

    def setup_ui(self, parent_widget):
        layout = QVBoxLayout(parent_widget)
        layout.setSpacing(6)

        # ==================== 1. 选择目标图层 ====================
        layer_top_layout = QHBoxLayout()
        layer_top_layout.addWidget(QLabel(tr("<b>1. 选择目标矢量图层:</b>", "<b>1. Select Target Vector Layer:</b>")))
        self.qaqc_refresh_btn = QPushButton(tr("🔄 刷新列表", "🔄 Refresh"))
        self.qaqc_refresh_btn.clicked.connect(self.qaqc_populate_layers)
        layer_top_layout.addWidget(self.qaqc_refresh_btn)
        layout.addLayout(layer_top_layout)

        self.qaqc_layer_combo = QComboBox()
        self.qaqc_layer_combo.currentIndexChanged.connect(self.qaqc_update_progress)
        layout.addWidget(self.qaqc_layer_combo)

        # ==================== 2. 初始化与颜色渲染设置 ====================
        sym_group = QGroupBox(tr("2. 状态字段与动态颜色渲染", "2. Status Field & Dynamic Symbology"))
        sym_layout = QVBoxLayout(sym_group)
        sym_layout.setSpacing(5)

        self.qaqc_init_btn = QPushButton(tr(
            "🛠️ 初始化 QA_Status 字段并应用颜色渲染",
            "🛠️ Init QA_Status Field & Apply Color Rules"
        ))
        self.qaqc_init_btn.setStyleSheet("background-color: #E6F4FF; color: #0958D9; font-weight: bold; padding: 5px;")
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

        # 半透选项 + 单独重新应用渲染按钮
        opt_row = QHBoxLayout()
        self.chk_hollow = QCheckBox(tr("半透明填充 (不遮挡底图影像)", "Semi-transparent fill (see basemap)"))
        self.chk_hollow.setChecked(True)
        self.chk_hollow.stateChanged.connect(self.qaqc_apply_symbology)
        opt_row.addWidget(self.chk_hollow)

        self.btn_apply_sym = QPushButton(tr("🎨 刷新图层配色", "🎨 Apply Colors"))
        self.btn_apply_sym.clicked.connect(self.qaqc_apply_symbology)
        opt_row.addWidget(self.btn_apply_sym)
        sym_layout.addLayout(opt_row)

        layout.addWidget(sym_group)

        # ==================== 3. 快捷键与跳转模式 ====================
        key_group = QGroupBox(tr("3. 快捷键与视图跳转设置", "3. Hotkeys & Navigation Settings"))
        key_vbox = QVBoxLayout(key_group)
        key_vbox.setSpacing(5)

        # 固定快捷键说明：F4 合格通过，F5 存疑待改（选中图斑保持 QGIS 默认亮黄色高亮）
        hotkey_info = QLabel(tr(
            "⌨️ <b>固定快捷键：</b> 按 <b><font color='#28CD41'>F4</font></b> 标记【合格通过(1)】 ｜ 按 <b><font color='#AF52DE'>F5</font></b> 标记【存疑待改(2)】<br>"
            "💡 <i>提示：当前正在审查的图斑会以 <b>亮黄色</b> 高亮选中，方便一眼定位。</i>",
            "⌨️ <b>Fixed Hotkeys:</b> Press <b><font color='#28CD41'>F4</font></b> = Approve(1) ｜ Press <b><font color='#AF52DE'>F5</font></b> = Flag(2)<br>"
            "💡 <i>Tip: The currently reviewed feature is highlighted in <b>bright yellow</b>.</i>"
        ))
        hotkey_info.setWordWrap(True)
        hotkey_info.setStyleSheet("font-size: 11px; color: #334155;")
        key_vbox.addWidget(hotkey_info)

        zoom_row = QHBoxLayout()
        zoom_row.addWidget(QLabel(tr("🔍 跳转视角模式:", "🔍 Navigation Mode:")))
        self.qaqc_zoom_combo = QComboBox()
        self.qaqc_zoom_combo.addItems([
            tr("自动缩放至图斑 (推荐)", "Zoom to Feature (with buffer)"),
            tr("仅平移中心 (保持当前地图比例尺)", "Pan to Center (keep current scale)")
        ])
        zoom_row.addWidget(self.qaqc_zoom_combo, 1)
        key_vbox.addLayout(zoom_row)

        layout.addWidget(key_group)

        # ==================== 4. 实时进度仪表盘 ====================
        prog_frame = QFrame()
        prog_frame.setStyleSheet("QFrame { background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 4px; padding: 4px; }")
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
        self.qaqc_start_btn = QPushButton(tr("4. ▶ 启动高速审查任务 (F4通过 / F5存疑)", "4. ▶ Start High-Speed Review (F4 / F5)"))
        self.qaqc_start_btn.setCheckable(True)
        self.qaqc_start_btn.setStyleSheet("background-color: #E6FFFB; color: #006D75; font-weight: bold; height: 34px; font-size: 13px;")
        self.qaqc_start_btn.clicked.connect(self.qaqc_toggle_shortcut)
        layout.addWidget(self.qaqc_start_btn)

        # 手动辅助操作行（上一个 / 跳下一个 / 重置未审）
        nav_row = QHBoxLayout()
        self.btn_prev = QPushButton(tr("⬅️ 上一个", "⬅️ Prev"))
        self.btn_prev.setToolTip(tr("撤回刚才审查过的上一个要素并重新选中", "Go back to previously reviewed feature"))
        self.btn_prev.clicked.connect(self.qaqc_go_previous)

        self.btn_next = QPushButton(tr("⏭️ 跳至下一个未审", "⏭️ Next Unreviewed"))
        self.btn_next.clicked.connect(self.qaqc_manual_next)

        self.btn_reset_cur = QPushButton(tr("🔄 设为未审(0)", "🔄 Reset(0)"))
        self.btn_reset_cur.setToolTip(tr("将当前选中的要素重置为未审状态", "Reset selected features to unreviewed"))
        self.btn_reset_cur.clicked.connect(lambda: self.qaqc_mark_selected(0, jump_next=False))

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
        self.btn_color_unrev.setText(tr(f"🔴 未审颜色 ({self.color_unreviewed.name()})", f"🔴 Unreviewed ({self.color_unreviewed.name()})"))
        self.btn_color_unrev.setStyleSheet(
            f"background-color: {self.color_unreviewed.name()}; color: white; font-weight: bold; padding: 4px; border-radius: 3px;"
        )
        self.btn_color_pass.setText(tr(f"🟢 已审颜色 ({self.color_approved.name()})", f"🟢 Approved ({self.color_approved.name()})"))
        self.btn_color_pass.setStyleSheet(
            f"background-color: {self.color_approved.name()}; color: white; font-weight: bold; padding: 4px; border-radius: 3px;"
        )
        self.btn_color_flag.setText(tr(f"🟣 存疑颜色 ({self.color_flagged.name()})", f"🟣 Flagged ({self.color_flagged.name()})"))
        self.btn_color_flag.setStyleSheet(
            f"background-color: {self.color_flagged.name()}; color: white; font-weight: bold; padding: 4px; border-radius: 3px;"
        )

    def pick_color(self, target_type):
        init_c = {
            "unreviewed": self.color_unreviewed,
            "approved": self.color_approved,
            "flagged": self.color_flagged,
        }.get(target_type, self.color_unreviewed)

        c = QColorDialog.getColor(init_c, self.dock_widget, tr("选择状态渲染颜色", "Select Status Color"))
        if c.isValid():
            if target_type == "unreviewed":
                self.color_unreviewed = c
            elif target_type == "approved":
                self.color_approved = c
            elif target_type == "flagged":
                self.color_flagged = c
            self._update_color_buttons()
            # 选完颜色立即自动刷新当前图层渲染！
            self.qaqc_apply_symbology()

    # ==========================================================
    # 图层列表与初始化
    # ==========================================================
    def _get_current_layer(self):
        layer_id = self.qaqc_layer_combo.currentData()
        if not layer_id:
            return None
        return QgsProject.instance().mapLayer(layer_id)

    def qaqc_populate_layers(self):
        current_id = self.qaqc_layer_combo.currentData()
        self.qaqc_layer_combo.blockSignals(True)
        self.qaqc_layer_combo.clear()

        for layer in QgsProject.instance().mapLayers().values():
            if layer.type() == 0:  # VectorLayer
                status = tr(" [编辑中]", " [Editing]") if layer.isEditable() else ""
                self.qaqc_layer_combo.addItem(layer.name() + status, layer.id())

        if current_id:
            idx = self.qaqc_layer_combo.findData(current_id)
            if idx != -1:
                self.qaqc_layer_combo.setCurrentIndex(idx)
        self.qaqc_layer_combo.blockSignals(False)
        self.qaqc_update_progress()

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
                tr("已在图层中创建 QA_Status 字段并应用状态颜色渲染。", "QA_Status field created and color rules applied."),
                level=0
            )
        else:
            self.iface.messageBar().pushMessage(
                tr("提示", "Notice"),
                tr("QA_Status 字段已存在，已为您同步更新状态颜色渲染。", "QA_Status exists. Updated color rules."),
                level=0
            )

        # 无论是否是以前建好过字段的旧图层，统一强制刷新配色！
        self.qaqc_apply_symbology()
        self.qaqc_populate_layers()

    # ==========================================================
    # 核心：根据点/线/面自动生成未审/已审/存疑规则渲染器
    # ==========================================================
    def _create_symbol_for_layer(self, layer, color: QColor, is_hollow: bool):
        geom_type = layer.geometryType()
        fill_alpha = 65 if is_hollow else 210

        r, g, b = color.red(), color.green(), color.blue()

        if geom_type == QgsWkbTypes.PolygonGeometry:
            sym = QgsFillSymbol.createSimple({
                "color": f"{r},{g},{b},{fill_alpha}",
                "outline_color": f"{r},{g},{b},255",
                "outline_width": "0.85"
            })
        elif geom_type == QgsWkbTypes.LineGeometry:
            sym = QgsLineSymbol.createSimple({
                "line_color": f"{r},{g},{b},255",
                "line_width": "1.1"
            })
        else:
            sym = QgsMarkerSymbol.createSimple({
                "name": "circle",
                "color": f"{r},{g},{b},220",
                "outline_color": "255,255,255,255",
                "outline_width": "0.4",
                "size": "3.6"
            })
        return sym

    def qaqc_apply_symbology(self):
        layer = self._get_current_layer()
        if not layer or layer.fields().indexOf("QA_Status") == -1:
            return

        is_hollow = self.chk_hollow.isChecked()
        root_rule = QgsRuleBasedRenderer.Rule(None)

        rules_cfg = [
            (
                tr("🔴 未审查 (Unreviewed)", "🔴 Unreviewed"),
                '"QA_Status" IS NULL OR "QA_Status" = 0',
                self.color_unreviewed
            ),
            (
                tr("🟢 已审通过 (Approved)", "🟢 Approved"),
                '"QA_Status" = 1',
                self.color_approved
            ),
            (
                tr("🟣 存疑待改 (Flagged)", "🟣 Flagged"),
                '"QA_Status" = 2',
                self.color_flagged
            )
        ]

        for label, expr, col in rules_cfg:
            sym = self._create_symbol_for_layer(layer, col, is_hollow)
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
            self.qaqc_prog_label.setText(tr(
                f"📊 总要素: {total} (尚未初始化 QA_Status 字段)",
                f"📊 Total: {total} (QA_Status not initialized)"
            ))
            self.qaqc_prog_bar.setValue(0)
            return

        approved = 0
        flagged = 0
        for feat in layer.getFeatures():
            val = feat.attribute(idx)
            if val == 1:
                approved += 1
            elif val == 2:
                flagged += 1

        unrev = max(0, total - approved - flagged)
        done = approved + flagged
        pct = int(round((done / total) * 100)) if total > 0 else 0

        self.qaqc_prog_label.setText(tr(
            f"📊 已审通过: {approved} ｜ 存疑: {flagged} ｜ 待审: {unrev} (总计: {total})",
            f"📊 Approved: {approved} | Flagged: {flagged} | Remaining: {unrev} (Total: {total})"
        ))
        self.qaqc_prog_bar.setValue(pct)

    # ==========================================================
    # 启动/停止快捷键监听（固定 F4 = 通过，F5 = 存疑）
    # ==========================================================
    def qaqc_toggle_shortcut(self, checked):
        if checked:
            layer = self._get_current_layer()
            self.qaqc_target_layer = layer

            if not layer:
                self.qaqc_start_btn.setChecked(False)
                return

            # 自动确保开启编辑模式、初始化字段并强制挂载最新颜色渲染！
            if not layer.isEditable():
                layer.startEditing()
            if layer.fields().indexOf("QA_Status") == -1:
                self.qaqc_init_layer()
            else:
                self.qaqc_apply_symbology()

            self._clear_shortcuts()

            # 固定绑定 F4 为合格通过 (1)
            self.qaqc_shortcut_pass = QShortcut(QKeySequence("F4"), self.iface.mainWindow())
            self.qaqc_shortcut_pass.activated.connect(lambda: self.qaqc_run_logic(status_val=1))

            # 固定绑定 F5 为存疑待改 (2)
            self.qaqc_shortcut_flag = QShortcut(QKeySequence("F5"), self.iface.mainWindow())
            self.qaqc_shortcut_flag.activated.connect(lambda: self.qaqc_run_logic(status_val=2))

            self.qaqc_start_btn.setText(tr("4. ⏹ 停止审查任务", "4. ⏹ Stop Review Task"))
            self.qaqc_start_btn.setStyleSheet("background-color: #FFEFE6; color: #D4380D; font-weight: bold; height: 34px; font-size: 13px;")
            self.qaqc_status_label.setText(tr(
                "🟢 运行中: 按 [F4] 标记通过(绿) ｜ 按 [F5] 标记存疑(紫)",
                "🟢 Running: [F4] = Approve(Green) ｜ [F5] = Flag(Purple)"
            ))
            self.qaqc_status_label.setStyleSheet("color: #0066CC; font-weight: bold;")

            self.qaqc_layer_combo.setEnabled(False)
            self.qaqc_refresh_btn.setEnabled(False)

            # 启动时如果当前没有选中要素，自动跳到第一个未审要素（以亮黄色高亮显示当前待审目标）
            if not layer.selectedFeatureIds():
                self.qaqc_jump_to_next(layer)
        else:
            self._clear_shortcuts()
            self.qaqc_start_btn.setText(tr("4. ▶ 启动高速审查任务 (F4通过 / F5存疑)", "4. ▶ Start High-Speed Review (F4 / F5)"))
            self.qaqc_start_btn.setStyleSheet("background-color: #E6FFFB; color: #006D75; font-weight: bold; height: 34px; font-size: 13px;")
            self.qaqc_status_label.setText(tr("当前状态: 未启动", "Status: Not started"))
            self.qaqc_status_label.setStyleSheet("color: black;")

            self.qaqc_layer_combo.setEnabled(True)
            self.qaqc_refresh_btn.setEnabled(True)
            self.qaqc_populate_layers()

    # ==========================================================
    # 审查打标与自动跳转逻辑
    # ==========================================================
    def qaqc_run_logic(self, status_val=1):
        layer = self.qaqc_target_layer
        if not layer or not layer.isEditable():
            self.iface.messageBar().pushMessage(
                tr("错误", "Error"),
                tr("目标图层已退出编辑模式，任务中止。", "The target layer left edit mode. Task aborted."),
                level=2
            )
            self.qaqc_start_btn.click()
            return

        selected_ids = layer.selectedFeatureIds()
        if not selected_ids:
            self.qaqc_jump_to_next(layer)
            return

        self.qaqc_mark_selected(status_val, jump_next=True)

    def qaqc_mark_selected(self, status_val, jump_next=True):
        layer = self.qaqc_target_layer or self._get_current_layer()
        if not layer:
            return
        if not layer.isEditable():
            layer.startEditing()

        selected_ids = layer.selectedFeatureIds()
        if not selected_ids:
            return

        field_idx = layer.fields().indexOf("QA_Status")
        if field_idx == -1:
            self.iface.messageBar().pushMessage(
                tr("错误", "Error"),
                tr("未找到 QA_Status 字段，请先点击初始化按钮。", "QA_Status field not found. Run Initialization first."),
                level=2
            )
            return

        layer.beginEditCommand("Update QA Status")
        for fid in selected_ids:
            layer.changeAttributeValue(fid, field_idx, status_val)
            if status_val in (1, 2):
                self.history_ids.append(fid)
        layer.endEditCommand()

        layer.triggerRepaint()
        self.iface.mapCanvas().refresh()
        self.qaqc_update_progress()

        if jump_next:
            self.qaqc_jump_to_next(layer)

    def qaqc_manual_next(self):
        layer = self.qaqc_target_layer or self._get_current_layer()
        if layer:
            self.qaqc_jump_to_next(layer)

    def qaqc_go_previous(self):
        layer = self.qaqc_target_layer or self._get_current_layer()
        if not layer or not self.history_ids:
            self.iface.messageBar().pushMessage(
                tr("提示", "Notice"),
                tr("没有可退回的上一条审查记录。", "No previous review history available."),
                level=0
            )
            return

        prev_fid = self.history_ids.pop()
        layer.removeSelection()
        layer.select(prev_fid)
        self._navigate_to_selected(layer)

    def _navigate_to_selected(self, layer):
        canvas = self.iface.mapCanvas()
        if self.qaqc_zoom_combo.currentIndex() == 0:
            canvas.zoomToSelected(layer)
            # 适度外扩 20% 视野，避免多边形顶满屏幕边缘看不清周边环境
            canvas.zoomByFactor(1.2)
        else:
            canvas.panToSelected(layer)
        canvas.refresh()

    def qaqc_jump_to_next(self, layer):
        request = QgsFeatureRequest().setFilterExpression('"QA_Status" IS NULL OR "QA_Status" = 0')
        request.setLimit(1)
        next_features = list(layer.getFeatures(request))

        if next_features:
            layer.removeSelection()
            # 选中下一个待审要素（此时在画布和属性表中均以 QGIS 默认亮黄色高亮标识当前待审图斑！）
            layer.select(next_features[0].id())
            self._navigate_to_selected(layer)
        else:
            # 所有要素全部审完时，清空选中状态，消除最后一个图斑的亮黄色高亮，满屏展示红/绿/紫成果！
            layer.removeSelection()
            layer.triggerRepaint()
            self.iface.mapCanvas().refresh()
            self.iface.messageBar().pushMessage(
                tr("🎉 任务完成", "🎉 Task Completed"),
                tr("当前图层所有要素已全部审查完毕！", "All unreviewed features in the current layer have been reviewed!"),
                level=0
            )
