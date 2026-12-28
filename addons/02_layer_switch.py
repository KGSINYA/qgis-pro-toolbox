# -*- coding: utf-8 -*-
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QComboBox
from qgis.core import QgsProject, Qgis

from base_addon import BaseAddon, tr

class LayerSwitchAddon(BaseAddon):
    title = tr("🗂️ 图层切换", "🗂️ Layer switcher")
    order = 2

    def __init__(self, iface, dock_widget, plugin_dir):
        super().__init__(iface, dock_widget, plugin_dir)
        self.ls_is_active = False

    def get_commands(self):
        return [
            {
                "id": "refresh_groups",
                "title": tr("刷新图层组列表", "Refresh layer groups"),
                "subtitle": tr("图层切换", "Layer switcher"),
                "keywords": ["图层组", "刷新", "layer group", "refresh"],
                "icon": "🔄",
                "callback": self.ls_refresh_groups,
            },
            {
                "id": "toggle_shortcuts",
                "title": (
                    tr("关闭图层切换快捷键", "Disable layer switch shortcuts")
                    if self.ls_is_active
                    else tr("开启图层切换快捷键", "Enable layer switch shortcuts")
                ),
                "subtitle": tr("图层切换", "Layer switcher"),
                "keywords": ["图层切换", "快捷键", "左右键", "layer switch", "shortcut"],
                "icon": "🗂️",
                "callback": self.ls_toggle_status,
            },
        ]

    def unload(self):
        if self.ls_is_active:
            self.ls_toggle_status()

    def setup_ui(self, parent_widget):
        # Registered up-front but disabled until the user turns the service on.
        # Keys can be rebound in the shortcut settings dialog.
        self.register_shortcut(
            "prev_layer",
            tr("上一图层", "Previous layer"),
            "Left",
            lambda: self.ls_switch_layer("prev"),
            context=Qt.ApplicationShortcut,
            enabled=False,
        )
        self.register_shortcut(
            "next_layer",
            tr("下一图层", "Next layer"),
            "Right",
            lambda: self.ls_switch_layer("next"),
            context=Qt.ApplicationShortcut,
            enabled=False,
        )

        layout = QVBoxLayout(parent_widget)

        group_layout = QHBoxLayout()
        group_layout.addWidget(QLabel(tr("📁 目标图层组:", "📁 Target layer group:")))
        self.group_combo = QComboBox()
        self.group_combo.setEditable(True)
        self.ls_refresh_groups()
        group_layout.addWidget(self.group_combo)

        refresh_btn = QPushButton(tr("🔄 刷新", "🔄 Refresh"))
        refresh_btn.setToolTip(tr("重新读取 QGIS 图层组", "Reload layer groups from QGIS"))
        refresh_btn.clicked.connect(self.ls_refresh_groups)
        group_layout.addWidget(refresh_btn)

        layout.addLayout(group_layout)

        prev_key = self.shortcut_key_text("prev_layer", "Left")
        next_key = self.shortcut_key_text("next_layer", "Right")
        tips = QLabel(tr(
            f"快捷键: 【{prev_key}】上一张 / 【{next_key}】下一张\n(注意: 开启后属性表内将无法使用左右键移动光标)",
            f"Shortcuts: [{prev_key}] previous / [{next_key}] next\n(Note: while enabled, arrow keys won't move the attribute table cursor)",
        ))
        tips.setStyleSheet("color: gray; font-size: 11px;")
        layout.addWidget(tips)

        self.btn_ls_toggle = QPushButton(tr("🟩 点击开启快捷键 (当前: 关)", "🟩 Enable shortcuts (currently off)"))
        self.btn_ls_toggle.setMinimumHeight(40)
        self.btn_ls_toggle.setStyleSheet("font-weight: bold;")
        self.btn_ls_toggle.clicked.connect(self.ls_toggle_status)
        layout.addWidget(self.btn_ls_toggle)

        layout.addStretch()

    def ls_refresh_groups(self):
        self.group_combo.clear()
        root = QgsProject.instance().layerTreeRoot()
        groups = [child.name() for child in root.children() if child.nodeType() == 0]
        self.group_combo.addItems(groups)

        if tr("影像对比", "Image comparison") in groups:
            self.group_combo.setCurrentText(tr("影像对比", "Image comparison"))

    def ls_toggle_status(self):
        self.ls_is_active = not self.ls_is_active
        self.set_shortcut_enabled("prev_layer", self.ls_is_active)
        self.set_shortcut_enabled("next_layer", self.ls_is_active)

        if self.ls_is_active:
            self.btn_ls_toggle.setText(tr("🟦 点击关闭快捷键 (当前: 开)", "🟦 Disable shortcuts (currently on)"))
            self.btn_ls_toggle.setStyleSheet("background-color: #c8e6c9; color: #2e7d32; font-weight: bold;")
        else:
            self.btn_ls_toggle.setText(tr("🟩 点击开启快捷键 (当前: 关)", "🟩 Enable shortcuts (currently off)"))
            self.btn_ls_toggle.setStyleSheet("font-weight: bold;")

    def ls_switch_layer(self, direction):
        group_name = self.group_combo.currentText()
        root = QgsProject.instance().layerTreeRoot()
        group = root.findGroup(group_name)

        if not group:
            self.iface.messageBar().pushMessage(tr("错误", "Error"), tr(f"找不到图层组 '{group_name}'", f"Layer group '{group_name}' not found"), level=Qgis.Warning, duration=3)
            return

        layers = group.findLayers()
        if not layers:
            return

        current_index = -1
        for i, l in enumerate(layers):
            if l.isVisible():
                current_index = i
                break

        if direction == "next":
            next_index = (current_index + 1) % len(layers)
        else:
            next_index = (current_index - 1) % len(layers)

        current_layer_name = ""
        for i, l in enumerate(layers):
            is_target = (i == next_index)
            l.setItemVisibilityChecked(is_target)
            if is_target:
                current_layer_name = l.name()

        self.iface.messageBar().pushMessage(tr("切换成功", "Layer switched"), tr(f"当前显示: {current_layer_name}", f"Now showing: {current_layer_name}"), level=Qgis.Success,
                                            duration=1)
