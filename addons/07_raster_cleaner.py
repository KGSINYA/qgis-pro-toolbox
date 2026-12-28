# -*- coding: utf-8 -*-
"""
07_raster_cleaner.py - 栅格影像去黑边与无黑边虚拟栅格(VRT)智能拼接工具。
符合 BaseAddon 规范：
  - order = 7
  - title = tr(...)
  - __init__(self, iface, dock_widget, plugin_dir)
  - setup_ui(self, parent_widget)
  - unload(self)
"""

import os
from qgis.PyQt.QtCore import Qt, QThread, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
    QPushButton, QLineEdit, QCheckBox, QComboBox, QSlider,
    QRadioButton, QMessageBox, QSpinBox, QFileDialog,
    QProgressBar, QTabWidget, QWidget
)
from qgis.core import (
    QgsProject, QgsRasterLayer, QgsRasterRange,
    QgsRasterTransparency, QgsContrastEnhancement,
    QgsBilinearRasterResampler, QgsCubicRasterResampler,
    Qgis
)

from base_addon import BaseAddon, tr
from safe_log import log_ignored

class VrtWorkerThread(QThread):
    """后台运行 GDAL 构建 VRT，防止多景海量影像卡死 QGIS 主界面"""
    finished_signal = pyqtSignal(bool, str, str)
    progress_signal = pyqtSignal(int, str)

    def __init__(self, input_files, output_vrt, bg_val, add_alpha, resample_mode, build_pyramid):
        super().__init__()
        self.input_files = input_files
        self.output_vrt = output_vrt
        self.bg_val = bg_val
        self.add_alpha = add_alpha
        self.resample_mode = resample_mode
        self.build_pyramid = build_pyramid
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        try:
            from osgeo import gdal
            gdal.UseExceptions()
            if self._is_cancelled:
                self.finished_signal.emit(False, tr("任务已被用户取消。", "Task cancelled by user."), "")
                return
            self.progress_signal.emit(5, tr("正在准备构建 VRT...", "Preparing VRT build..."))

            vrt_kwargs = {
                "addAlpha": self.add_alpha,
                "resampleAlg": self.resample_mode,
            }

            # 核心排雷：仅在明确指定了背景值时传参，避免 None 转为 "None" 字符串报错
            if self.bg_val is not None:
                vrt_kwargs["srcNodata"] = str(self.bg_val)
                # 当开启 Alpha 通道时，GDAL 推荐不强行设置 VRTNodata 以免多波段透明冲突
                if not self.add_alpha:
                    vrt_kwargs["VRTNodata"] = str(self.bg_val)

            vrt_options = gdal.BuildVRTOptions(**vrt_kwargs)
            ds = gdal.BuildVRT(self.output_vrt, self.input_files, options=vrt_options)
            if ds is None:
                self.finished_signal.emit(
                    False,
                    tr("GDAL 构建 VRT 失败，未生成有效数据集。", "GDAL could not build a valid VRT dataset."),
                    "",
                )
                return

            ds.FlushCache()

            # 可选金字塔生成
            if self.build_pyramid and not self._is_cancelled:
                self.progress_signal.emit(60, tr("正在生成金字塔...", "Building overviews..."))
                ds.BuildOverviews("NEAR", [2, 4, 8, 16, 32, 64])
                ds.FlushCache()

            ds = None
            if self._is_cancelled:
                self.finished_signal.emit(False, tr("任务已被用户取消。", "Task cancelled by user."), "")
            else:
                self.progress_signal.emit(95, tr("正在整理结果...", "Finalizing..."))
                self.finished_signal.emit(True, "", self.output_vrt)

        except Exception as e:
            self.finished_signal.emit(False, str(e), "")

class RasterCleanerAddon(BaseAddon):
    order = 7
    title = tr("🖼️ 影像去黑边与VRT", "🧹 Raster Cleaner & VRT")

    def __init__(self, iface, dock_widget, plugin_dir):
        super().__init__(iface, dock_widget, plugin_dir)
        self.title = tr("🖼️ 影像去黑边与VRT", "🧹 Raster Cleaner & VRT")
        self.auto_clean_enabled = False
        self._signal_connected = False
        self._vrt_thread = None
        self._vrt_task = None

    def setup_ui(self, parent_widget):
        main_layout = QVBoxLayout(parent_widget)
        main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.setSpacing(6)

        tabs = QTabWidget()

        # ==================== TAB 1: 批量去黑边与原生显示优化 ====================
        tab_clean = QWidget()
        clean_layout = QVBoxLayout(tab_clean)
        clean_layout.setSpacing(8)

        # 1. 作用范围
        scope_group = QGroupBox(tr("🎯 1. 处理作用范围", "🎯 1. Target Scope"))
        scope_layout = QHBoxLayout(scope_group)
        self.rb_all = QRadioButton(tr("所有图层", "All Layers"))
        self.rb_selected = QRadioButton(tr("仅图层树中选中的栅格", "Selected Only"))
        self.rb_all.setChecked(True)
        scope_layout.addWidget(self.rb_all)
        scope_layout.addWidget(self.rb_selected)
        clean_layout.addWidget(scope_group)

        # 2. 去黑边设置（原生视图属性方式）
        nodata_group = QGroupBox(tr("✂️ 2. 批量去除黑边 / 背景值 (仅视图渲染，不改原文件)", "✂️ 2. Remove Borders (Display Only)"))
        nodata_layout = QVBoxLayout(nodata_group)

        val_layout = QHBoxLayout()
        val_layout.addWidget(QLabel(tr("背景值:", "Value:")))
        self.combo_preset = QComboBox()
        self.combo_preset.addItems([
            tr("0 (标准黑边 - 最常用)", "0 (Black Border)"),
            tr("255 (标准白边)", "255 (White Border)"),
            tr("-9999 (DEM异常值)", "-9999 (DEM NoData)"),
            tr("自定义数值...", "Custom...")
        ])
        self.combo_preset.currentIndexChanged.connect(self._on_preset_changed)
        val_layout.addWidget(self.combo_preset, 1)

        self.edit_val = QLineEdit("0")
        self.edit_val.setFixedWidth(70)
        val_layout.addWidget(self.edit_val)
        nodata_layout.addLayout(val_layout)

        self.chk_nodata_attr = QCheckBox(tr("设为附加无数据 (等同于图层属性中填附加 NoData)", "Set as Additional NoData"))
        self.chk_nodata_attr.setChecked(True)
        nodata_layout.addWidget(self.chk_nodata_attr)

        self.chk_rgb_exact = QCheckBox(tr("注入 RGB 精确透明表 (防影像内部暗色穿孔麻点)", "RGB Transparency List (Prevent dark holes)"))
        self.chk_rgb_exact.setChecked(True)
        nodata_layout.addWidget(self.chk_rgb_exact)

        tol_layout = QHBoxLayout()
        tol_layout.addWidget(QLabel(tr("压缩杂边容差 (0~15, 去除黑灰毛刺):", "Tolerance (0~15):")))
        self.spin_tol = QSpinBox()
        self.spin_tol.setRange(0, 50)
        self.spin_tol.setValue(0)
        tol_layout.addWidget(self.spin_tol)
        tol_layout.addStretch()
        nodata_layout.addLayout(tol_layout)

        btn_layout = QHBoxLayout()
        self.btn_apply_nodata = QPushButton(tr("🚀 批量去黑边/背景", "🚀 Remove Borders"))
        self.btn_apply_nodata.setStyleSheet("background-color: #2E7D32; color: white; font-weight: bold; padding: 6px; border-radius: 4px;")
        self.btn_apply_nodata.clicked.connect(self.batch_remove_background)

        self.btn_reset_nodata = QPushButton(tr("🔄 恢复原始显示", "🔄 Reset"))
        self.btn_reset_nodata.clicked.connect(self.batch_reset_background)
        btn_layout.addWidget(self.btn_apply_nodata, 2)
        btn_layout.addWidget(self.btn_reset_nodata, 1)
        nodata_layout.addLayout(btn_layout)

        self.chk_auto_watch = QCheckBox(tr("⚡ 开启后台哨兵：新拖入的 TIF 自动去黑边", "⚡ Auto-watch newly added TIFs"))
        self.chk_auto_watch.setStyleSheet("color: #D97706; font-weight: bold; margin-top: 4px;")
        self.chk_auto_watch.toggled.connect(self._toggle_auto_watch)
        nodata_layout.addWidget(self.chk_auto_watch)

        clean_layout.addWidget(nodata_group)

        # 3. 画质与平滑
        enhance_group = QGroupBox(tr("✨ 3. 增强画质与拉伸", "✨ 3. Quality & Resampling"))
        enhance_layout = QVBoxLayout(enhance_group)

        resamp_layout = QHBoxLayout()
        resamp_layout.addWidget(QLabel(tr("平滑算法:", "Smooth:")))
        self.combo_resamp = QComboBox()
        self.combo_resamp.addItems([
            tr("双线性平滑 (消除马赛克锯齿)", "Bilinear (Smooth)"),
            tr("立方卷积 (柔和清晰)", "Cubic (Sharp)"),
            tr("最近邻 (原始像素点)", "Nearest (Raw)")
        ])
        resamp_layout.addWidget(self.combo_resamp, 1)
        btn_resamp = QPushButton(tr("应用平滑", "Apply"))
        btn_resamp.clicked.connect(self.batch_apply_resampling)
        resamp_layout.addWidget(btn_resamp)
        enhance_layout.addLayout(resamp_layout)

        btn_stretch = QPushButton(tr("☀️ 批量最小-最大色彩高亮拉伸 (拯救灰暗航片)", "☀️ Min-Max Contrast Stretch"))
        btn_stretch.clicked.connect(self.batch_stretch_contrast)
        enhance_layout.addWidget(btn_stretch)

        opa_layout = QHBoxLayout()
        opa_layout.addWidget(QLabel(tr("整体不透明度:", "Opacity:")))
        self.slider_opacity = QSlider(Qt.Horizontal)
        self.slider_opacity.setRange(10, 100)
        self.slider_opacity.setValue(100)
        self.lbl_opacity = QLabel("100%")
        self.lbl_opacity.setFixedWidth(38)
        self.slider_opacity.valueChanged.connect(lambda v: self.lbl_opacity.setText(f"{v}%"))
        btn_opa = QPushButton(tr("同步", "Sync"))
        btn_opa.clicked.connect(self.batch_set_opacity)
        opa_layout.addWidget(self.slider_opacity, 1)
        opa_layout.addWidget(self.lbl_opacity)
        opa_layout.addWidget(btn_opa)
        enhance_layout.addLayout(opa_layout)

        clean_layout.addWidget(enhance_group)
        clean_layout.addStretch()
        tabs.addTab(tab_clean, tr("🧹 去黑边与画质", "Cleaner"))

        # ==================== TAB 2: 无黑边虚拟栅格 (VRT) 镶嵌 ====================
        tab_vrt = QWidget()
        vrt_layout = QVBoxLayout(tab_vrt)
        vrt_layout.setSpacing(8)

        vrt_hint = QLabel(tr(
            "<b>💡 什么是 VRT (虚拟栅格镶嵌)?</b><br>"
            "1. 生成一个仅几 KB 的播放清单文件，<b>完全不修改、不复制原始 TIF</b>。<br>"
            "2. 本功能在 GDAL 内核中自动声明黑边为无数据，<b>多图重叠处绝不遮挡真实地物</b>。<br>"
            "⚠️ <b>注意：</b>待拼影像的<b>坐标系（CRS）与波段数必须完全一致</b>。",
            "<b>💡 What is a VRT?</b><br>"
            "1. Builds a tiny XML manifest without altering or duplicating raw TIFs.<br>"
            "2. Removes black borders at engine level so overlaps never occlude real pixels.<br>"
            "⚠️ <b>Notice:</b> Input rasters must share the exact same CRS and band count."
        ))
        vrt_hint.setWordWrap(True)
        vrt_hint.setStyleSheet("background: #F0FDF4; border: 1px solid #BBF7D0; border-radius: 4px; padding: 6px; font-size: 11px; color: #166534;")
        vrt_layout.addWidget(vrt_hint)

        vrt_cfg_group = QGroupBox(tr("⚙️ 虚拟镶嵌设置", "⚙️ Mosaic Settings"))
        vrt_grid = QVBoxLayout(vrt_cfg_group)
        vrt_grid.setSpacing(6)

        # 来源选择（Tab 2 独享，不与 Tab 1 冲突）
        src_row = QHBoxLayout()
        src_row.addWidget(QLabel(tr("影像来源:", "Input:")))
        self.rb_vrt_from_layers = QRadioButton(tr("当前工程所有栅格", "All Rasters in Project"))
        self.rb_vrt_from_folder = QRadioButton(tr("指定硬盘文件夹", "Folder on Disk"))
        self.rb_vrt_from_layers.setChecked(True)
        self.rb_vrt_from_folder.toggled.connect(self._toggle_vrt_source)
        src_row.addWidget(self.rb_vrt_from_layers)
        src_row.addWidget(self.rb_vrt_from_folder)
        vrt_grid.addLayout(src_row)

        self.folder_box = QWidget()
        folder_layout = QHBoxLayout(self.folder_box)
        folder_layout.setContentsMargins(0, 0, 0, 0)
        self.edit_folder = QLineEdit()
        self.edit_folder.setPlaceholderText(tr("选择包含 TIF 的文件夹路径...", "Directory containing TIFs..."))
        btn_choose_folder = QPushButton(tr("浏览...", "Browse..."))
        btn_choose_folder.clicked.connect(self._select_input_folder)
        folder_layout.addWidget(self.edit_folder, 1)
        folder_layout.addWidget(btn_choose_folder)
        self.folder_box.setVisible(False)
        vrt_grid.addWidget(self.folder_box)

        vrt_nodata_row = QHBoxLayout()
        vrt_nodata_row.addWidget(QLabel(tr("剔除黑边值:", "NoData Value:")))
        self.combo_vrt_nodata = QComboBox()
        self.combo_vrt_nodata.addItems([
            tr("0 (纯黑边 - 推荐)", "0 (Black Border)"),
            tr("255 (纯白边)", "255 (White Border)"),
            tr("无 (不处理背景)", "None")
        ])
        vrt_nodata_row.addWidget(self.combo_vrt_nodata, 1)
        vrt_grid.addLayout(vrt_nodata_row)

        self.chk_add_alpha = QCheckBox(tr("生成 Alpha 纯透明通道 (推荐，彻底消灭重叠黑边)", "Add Alpha Mask (Recommended)"))
        self.chk_add_alpha.setChecked(True)
        vrt_grid.addWidget(self.chk_add_alpha)

        self.chk_build_ovr = QCheckBox(tr("同时生成外部金字塔 (.ovr) (海量影像缩放秒开，但需耗时读取像素)", "Build Pyramids (.ovr) (Takes time)"))
        self.chk_build_ovr.setChecked(False)  # 默认关闭，避免耗时与占用空间引发困惑
        vrt_grid.addWidget(self.chk_build_ovr)

        self.chk_auto_load_vrt = QCheckBox(tr("生成后立即加载到 QGIS 画布", "Load into project upon completion"))
        self.chk_auto_load_vrt.setChecked(True)
        vrt_grid.addWidget(self.chk_auto_load_vrt)

        vrt_layout.addWidget(vrt_cfg_group)

        # 保存路径
        out_group = QGroupBox(tr("💾 保存路径", "💾 Output VRT"))
        out_layout = QHBoxLayout(out_group)
        self.edit_vrt_path = QLineEdit()
        self.edit_vrt_path.setPlaceholderText(tr("选择保存的 .vrt 文件路径...", "Output .vrt path..."))
        btn_vrt_browse = QPushButton(tr("选择路径...", "Save To..."))
        btn_vrt_browse.clicked.connect(self._select_output_vrt)
        out_layout.addWidget(self.edit_vrt_path, 1)
        out_layout.addWidget(btn_vrt_browse)
        vrt_layout.addWidget(out_group)

        self.vrt_prog = QProgressBar()
        self.vrt_prog.setRange(0, 0)
        self.vrt_prog.setVisible(False)
        vrt_layout.addWidget(self.vrt_prog)

        self.btn_run_vrt = QPushButton(tr("🚀 一键生成无黑边拼图 VRT", "🚀 Build Clean Mosaic VRT Now"))
        self.btn_run_vrt.setStyleSheet("background-color: #0958D9; color: white; font-weight: bold; font-size: 13px; height: 36px; border-radius: 4px;")
        self.btn_run_vrt.clicked.connect(self.build_clean_vrt)
        vrt_layout.addWidget(self.btn_run_vrt)

        vrt_layout.addStretch()
        tabs.addTab(tab_vrt, tr("🧩 无黑边 VRT 虚拟镶嵌", "VRT Mosaic"))

        main_layout.addWidget(tabs)

    def unload(self):
        if self._signal_connected:
            try:
                QgsProject.instance().layersAdded.disconnect(self._on_layers_added)
            except Exception as exc:
                log_ignored("addons/07_raster_cleaner.py:unload", exc)
            self._signal_connected = False

        thread = self._vrt_thread
        if thread is not None:
            try:
                thread.progress_signal.disconnect(self._on_vrt_progress)
            except Exception as exc:
                log_ignored("addons/07_raster_cleaner.py:unload:progress", exc)
            try:
                thread.finished_signal.disconnect(self._on_vrt_finished)
            except Exception as exc:
                log_ignored("addons/07_raster_cleaner.py:unload:finished", exc)
            if thread.isRunning():
                thread.cancel()
                thread.wait(2000)
            self._vrt_thread = None
        if self._vrt_task is not None:
            self._vrt_task.finish_cancelled(
                message=tr("模块卸载，已取消 VRT 任务", "VRT task cancelled because the module was unloaded")
            )
            self._vrt_task = None

    # ==================== TAB 1: 批量去黑边实现 ====================
    def _on_preset_changed(self, idx):
        presets = ["0", "255", "-9999"]
        if idx < len(presets):
            self.edit_val.setText(presets[idx])

    def _get_target_rasters(self):
        if self.rb_selected.isChecked():
            layers = self.iface.layerTreeView().selectedLayers()
        else:
            layers = list(QgsProject.instance().mapLayers().values())
        return [lyr for lyr in layers if isinstance(lyr, QgsRasterLayer) and lyr.isValid()]

    def _clean_single_raster(self, lyr: QgsRasterLayer, bg_val: float, tol: int = 0,
                             use_nodata_attr: bool = True, use_rgb_list: bool = True):
        provider = lyr.dataProvider()
        renderer = lyr.renderer()
        if not provider or not renderer:
            return False

        if use_nodata_attr:
            r_range = QgsRasterRange(bg_val - tol, bg_val + tol)
            for band in range(1, lyr.bandCount() + 1):
                provider.setUseSourceNoDataValue(band, True)
                provider.setUserNoDataValue(band, [r_range])
        else:
            for band in range(1, lyr.bandCount() + 1):
                provider.setUserNoDataValue(band, [])

        if use_rgb_list:
            rt = QgsRasterTransparency()
            band_count = lyr.bandCount()
            if band_count >= 3:
                px_list = []
                if tol == 0:
                    px = QgsRasterTransparency.TransparentThreeValuePixel()
                    px.red = bg_val
                    px.green = bg_val
                    px.blue = bg_val
                    px.percentTransparent = 100.0
                    px_list.append(px)
                else:
                    step = 1 if tol <= 5 else max(1, tol // 4)
                    for v in range(max(0, int(bg_val - tol)), int(bg_val + tol) + 1, step):
                        px = QgsRasterTransparency.TransparentThreeValuePixel()
                        px.red = float(v)
                        px.green = float(v)
                        px.blue = float(v)
                        px.percentTransparent = 100.0
                        px_list.append(px)
                rt.setTransparentThreeValuePixelList(px_list)
            else:
                px = QgsRasterTransparency.TransparentSingleValuePixel()
                px.min = bg_val - tol
                px.max = bg_val + tol
                px.percentTransparent = 100.0
                rt.setTransparentSingleValuePixelList([px])

            renderer.setRasterTransparency(rt)

        lyr.triggerRepaint()
        return True

    def batch_remove_background(self):
        rasters = self._get_target_rasters()
        if not rasters:
            self.iface.messageBar().pushMessage(
                tr("提示", "Info"), tr("未找到可处理的栅格影像(TIF)图层！", "No target raster layers!"),
                level=Qgis.Warning, duration=3
            )
            return

        try:
            bg_val = float(self.edit_val.text().strip())
        except ValueError:
            QMessageBox.warning(self.dock_widget, tr("参数错误", "Invalid Input"), tr("请输入有效的数字背景值！", "Invalid value!"))
            return

        tol = self.spin_tol.value()
        use_nodata = self.chk_nodata_attr.isChecked()
        use_rgb = self.chk_rgb_exact.isChecked()

        count = 0
        for lyr in rasters:
            if self._clean_single_raster(lyr, bg_val, tol, use_nodata, use_rgb):
                count += 1

        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage(
            tr("去黑边成功", "Success"),
            tr(f"已批量去除 {count} 个栅格图层的背景值 ({bg_val})！", f"Cleaned {count} layers!"),
            level=Qgis.Success, duration=4
        )

    def batch_reset_background(self):
        rasters = self._get_target_rasters()
        if not rasters:
            return
        for lyr in rasters:
            provider = lyr.dataProvider()
            renderer = lyr.renderer()
            if provider:
                for band in range(1, lyr.bandCount() + 1):
                    provider.setUserNoDataValue(band, [])
            if renderer:
                renderer.setRasterTransparency(QgsRasterTransparency())
            lyr.triggerRepaint()

        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage(
            tr("已恢复", "Reset"), tr(f"已清除 {len(rasters)} 个栅格的附加透明设置。", f"Reset {len(rasters)} layers."),
            level=Qgis.Info, duration=3
        )

    def _toggle_auto_watch(self, checked):
        self.auto_clean_enabled = checked
        if checked and not self._signal_connected:
            QgsProject.instance().layersAdded.connect(self._on_layers_added)
            self._signal_connected = True
            self.iface.messageBar().pushMessage(
                tr("自动去黑边已开启", "Auto-Clean Enabled"),
                tr("后续新拖入 QGIS 的 TIF 影像将自动去除背景黑边！", "Auto-clean active!"),
                level=Qgis.Success, duration=3
            )

    def _on_layers_added(self, layers):
        if not self.auto_clean_enabled:
            return
        try:
            bg_val = float(self.edit_val.text().strip())
        except ValueError:
            bg_val = 0.0
        tol = self.spin_tol.value()

        cleaned = 0
        for lyr in layers:
            if isinstance(lyr, QgsRasterLayer) and lyr.isValid():
                self._clean_single_raster(
                    lyr, bg_val, tol,
                    self.chk_nodata_attr.isChecked(),
                    self.chk_rgb_exact.isChecked()
                )
                cleaned += 1
        if cleaned > 0:
            self.iface.messageBar().pushMessage(
                tr("自动去黑边", "Auto-Cleaned"),
                tr(f"已自动为新导入的 {cleaned} 个影像去除黑边！", f"Auto-cleaned {cleaned} rasters!"),
                level=Qgis.Info, duration=3
            )

    def batch_apply_resampling(self):
        rasters = self._get_target_rasters()
        if not rasters:
            return
        idx = self.combo_resamp.currentIndex()
        for lyr in rasters:
            pipe = lyr.pipe()
            if not pipe or not pipe.resampler():
                continue
            resampler = pipe.resampler()
            if idx == 0:
                resampler.setZoomedInResampler(QgsBilinearRasterResampler())
                resampler.setZoomedOutResampler(QgsBilinearRasterResampler())
            elif idx == 1:
                resampler.setZoomedInResampler(QgsCubicRasterResampler())
                resampler.setZoomedOutResampler(QgsBilinearRasterResampler())
            else:
                resampler.setZoomedInResampler(None)
                resampler.setZoomedOutResampler(None)
            lyr.triggerRepaint()
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage(
            tr("平滑已生效", "Resampling OK"), tr(f"已更新 {len(rasters)} 个影像的平滑渲染模式！", f"Updated {len(rasters)} layers!"),
            level=Qgis.Success, duration=3
        )

    def batch_stretch_contrast(self):
        rasters = self._get_target_rasters()
        if not rasters:
            return
        for lyr in rasters:
            lyr.setContrastEnhancement(QgsContrastEnhancement.StretchToMinimumMaximum)
            lyr.triggerRepaint()
        self.iface.mapCanvas().refreshAllLayers()
        self.iface.messageBar().pushMessage(
            tr("拉伸完成", "Done"), tr(f"已对 {len(rasters)} 个图层应用高亮对比度拉伸！", f"Applied to {len(rasters)} layers!"),
            level=Qgis.Success, duration=3
        )

    def batch_set_opacity(self):
        rasters = self._get_target_rasters()
        if not rasters:
            return
        opacity = self.slider_opacity.value() / 100.0
        for lyr in rasters:
            if lyr.renderer():
                lyr.renderer().setOpacity(opacity)
                lyr.triggerRepaint()
        self.iface.mapCanvas().refreshAllLayers()

    # ==================== TAB 2: 无黑边 VRT 虚拟镶嵌实现 ====================
    def _toggle_vrt_source(self, is_folder):
        self.folder_box.setVisible(is_folder)

    def _select_input_folder(self):
        folder = QFileDialog.getExistingDirectory(self.dock_widget, tr("选择包含 TIF 的文件夹", "Select TIF Directory"))
        if folder:
            self.edit_folder.setText(folder)
            if not self.edit_vrt_path.text():
                self.edit_vrt_path.setText(os.path.join(folder, "mosaic_clean.vrt"))

    def _select_output_vrt(self):
        path, _ = QFileDialog.getSaveFileName(
            self.dock_widget, tr("保存虚拟栅格 VRT 文件", "Save VRT File"),
            "mosaic_clean.vrt", "Virtual Raster (*.vrt)"
        )
        if path:
            if not path.lower().endswith(".vrt"):
                path += ".vrt"
            self.edit_vrt_path.setText(path)

    def _validate_inputs(self, file_paths):
        """核心预检：检查所有影像的坐标系与波段数是否一致，防止 GDAL 生成异常废图"""
        from osgeo import gdal
        gdal.UseExceptions()

        first_crs = None
        first_bands = None
        first_file = None

        for fp in file_paths:
            try:
                ds = gdal.Open(fp, gdal.GA_ReadOnly)
                if ds is None:
                    continue
                crs = ds.GetProjection()
                bands = ds.RasterCount

                if first_crs is None:
                    first_crs = crs
                    first_bands = bands
                    first_file = os.path.basename(fp)
                else:
                    if bands != first_bands:
                        return False, (
                            f"【波段数不匹配】\n"
                            f"基准文件 [{first_file}] 为 {first_bands} 个波段，\n"
                            f"但文件 [{os.path.basename(fp)}] 包含 {bands} 个波段。\n"
                            f"VRT 拼接要求所有影像波段数必须完全相同。"
                        )
                    if first_crs and crs and first_crs != crs:
                        return False, (
                            f"【坐标系/投影不一致】\n"
                            f"基准文件 [{first_file}] 与文件 [{os.path.basename(fp)}] 的投影信息不一致。\n"
                            f"VRT 拼接要求所有影像必须处于同一坐标参考系中。"
                        )
                ds = None
            except Exception as e:
                return False, f"读取影像 [{os.path.basename(fp)}] 失败: {str(e)}"

        return True, ""

    def build_clean_vrt(self):
        """构建无黑边遮挡的 VRT 虚拟镶嵌文件（完全不改写原文件）"""
        input_files = []

        if self.rb_vrt_from_folder.isChecked():
            folder = self.edit_folder.text().strip()
            if not folder or not os.path.exists(folder):
                QMessageBox.warning(self.dock_widget, tr("提示", "Notice"), tr("请先选择有效的输入文件夹！", "Invalid input folder!"))
                return
            exts = (".tif", ".tiff", ".img")
            for root, _, files in os.walk(folder):
                for f in files:
                    if f.lower().endswith(exts):
                        input_files.append(os.path.normpath(os.path.join(root, f)))
        else:
            # 独立获取工程中的所有有效栅格，彻底解耦 Tab 1
            for r in QgsProject.instance().mapLayers().values():
                if isinstance(r, QgsRasterLayer) and r.isValid():
                    src = r.source()
                    if os.path.isfile(src) and src.lower().endswith((".tif", ".tiff", ".img", ".vrt")):
                        input_files.append(os.path.normpath(src))

        if not input_files:
            QMessageBox.warning(self.dock_widget, tr("提示", "Notice"), tr("未找到任何待拼接的 TIF 影像！", "No TIF images found!"))
            return

        out_vrt = self.edit_vrt_path.text().strip()
        if not out_vrt:
            self._select_output_vrt()
            out_vrt = self.edit_vrt_path.text().strip()
            if not out_vrt:
                return

        # 预先检查坐标系与波段数（秒级预检，避免耗时后失败）
        valid, err_msg = self._validate_inputs(input_files)
        if not valid:
            QMessageBox.critical(self.dock_widget, tr("预检未通过", "Validation Failed"), err_msg)
            return

        # 确定 NoData 参数（彻底消灭 None 字符串 Bug）
        nodata_idx = self.combo_vrt_nodata.currentIndex()
        if nodata_idx == 0:
            bg_val = 0
        elif nodata_idx == 1:
            bg_val = 255
        else:
            bg_val = None

        add_alpha = self.chk_add_alpha.isChecked()
        build_ovr = self.chk_build_ovr.isChecked()

        self.btn_run_vrt.setEnabled(False)
        self.btn_run_vrt.setText(tr("⏳ 正在构建虚拟栅格...", "⏳ Building Clean VRT..."))
        self.vrt_prog.setVisible(True)

        task_center = getattr(self, "task_center", None)
        self._vrt_task = None
        if task_center is not None:
            self._vrt_task = task_center.start_task(
                tr("VRT 虚拟镶嵌", "VRT Mosaic"),
                kind="raster",
                total=100,
                cancellable=True,
                output_dir=os.path.dirname(os.path.abspath(out_vrt)),
                message=tr("正在准备构建 VRT...", "Preparing VRT build..."),
                cancel_callback=self._cancel_vrt_task,
            )

        self._vrt_thread = VrtWorkerThread(
            input_files=input_files,
            output_vrt=out_vrt,
            bg_val=bg_val,
            add_alpha=add_alpha,
            resample_mode="bilinear",
            build_pyramid=build_ovr
        )
        self._vrt_thread.progress_signal.connect(self._on_vrt_progress)
        self._vrt_thread.finished_signal.connect(self._on_vrt_finished)
        self._vrt_thread.start()

    def _cancel_vrt_task(self):
        if self._vrt_thread is not None:
            self._vrt_thread.cancel()

    def _on_vrt_progress(self, percent, message):
        if self._vrt_task is not None:
            self._vrt_task.set_progress(percent, 100, message=message or None)

    def _on_vrt_finished(self, success, err_msg, vrt_path):
        was_cancelled = bool(self._vrt_thread and getattr(self._vrt_thread, "_is_cancelled", False))
        self._vrt_thread = None
        task = self._vrt_task
        self._vrt_task = None
        self.btn_run_vrt.setEnabled(True)
        self.btn_run_vrt.setText(tr("🚀 一键生成无黑边拼图 VRT", "🚀 Build Clean Mosaic VRT Now"))
        self.vrt_prog.setVisible(False)

        if not success:
            if task is not None:
                if was_cancelled:
                    task.finish_cancelled(message=tr("已取消 VRT 构建", "VRT build cancelled"))
                else:
                    task.finish_failed(error=err_msg)
            if was_cancelled:
                QMessageBox.information(
                    self.dock_widget,
                    tr("已取消", "Cancelled"),
                    tr("VRT 构建已取消。", "VRT build was cancelled."),
                )
            else:
                QMessageBox.critical(
                    self.dock_widget,
                    tr("构建失败", "Build Failed"),
                    f"{tr('错误信息:', 'Error:')}\n{err_msg}",
                )
            return

        if task is not None:
            task.set_progress(100, 100)
            task.finish_success(
                message=tr("无黑边 VRT 构建完成", "Clean VRT built successfully"),
                output_dir=os.path.dirname(os.path.abspath(vrt_path)),
            )

        if self.chk_auto_load_vrt.isChecked() and os.path.isfile(vrt_path):
            layer_name = os.path.splitext(os.path.basename(vrt_path))[0]
            vrt_layer = QgsRasterLayer(vrt_path, layer_name)
            if vrt_layer.isValid():
                pipe = vrt_layer.pipe()
                if pipe and pipe.resampler():
                    pipe.resampler().setZoomedInResampler(QgsBilinearRasterResampler())
                    pipe.resampler().setZoomedOutResampler(QgsBilinearRasterResampler())
                QgsProject.instance().addMapLayer(vrt_layer)

        QMessageBox.information(
            self.dock_widget,
            tr("生成成功", "Success"),
            tr(f"🎉 无黑边虚拟栅格构建完成！\n\n文件保存路径:\n{vrt_path}\n\n已配置 NoData 穿透，多图交叠处绝不遮挡真实影像。",
               f"🎉 Clean VRT built successfully!\nPath: {vrt_path}")
        )
