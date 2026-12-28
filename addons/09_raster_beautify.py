# -*- coding: utf-8 -*-
"""
影像自动均衡 - 栅格影像自动色彩均衡与波段预设工具。
职责单一：不与 07 模块（去黑边/重采样）及 QGIS 原生符号系统滑块重复。
核心价值：利用 GDAL + NumPy 忽略无效/黑边像元，抽样估算各波段独立拉伸范围，
          一键解决影像发灰、发暗及偏色（偏黄/偏蓝/偏绿）问题。
"""

import numpy as np
from osgeo import gdal

from qgis.PyQt import sip
from qgis.PyQt.QtCore import QSettings
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)
from qgis.core import (
    Qgis,
    QgsContrastEnhancement,
    QgsMapLayer,
    QgsMapLayerStyle,
    QgsMultiBandColorRenderer,
    QgsProject,
    QgsRasterMinMaxOrigin,
    QgsRectangle,
)

from base_addon import BaseAddon, tr
from safe_log import log_ignored

SETTINGS_PREFIX = "QgisWorkbench/RasterAutoEnhance/"
STYLE_SNAPSHOT_PROPERTY = "pro_toolbox/raster_original_style"

# 全球常见遥感影像波段组合预设: (中文名, 英文名, (R, G, B))
BAND_PRESETS = [
    ("真彩色 RGB (1-2-3) - 常规航片 / 高分", "True Color RGB (1-2-3) - Aerial / Standard", (1, 2, 3)),
    ("反转真彩色 BGR (3-2-1) - 部分国产/商业卫星", "BGR Reversed (3-2-1) - Some Satellites", (3, 2, 1)),
    ("Sentinel-2 真彩色 (4-3-2)", "Sentinel-2 True Color (4-3-2)", (4, 3, 2)),
    ("Sentinel-2 假彩色植被 (8-4-3)", "Sentinel-2 Color Infrared (8-4-3)", (8, 4, 3)),
    ("Landsat 8/9 真彩色 (4-3-2)", "Landsat 8/9 True Color (4-3-2)", (4, 3, 2)),
    ("Landsat 8/9 假彩色植被 (5-4-3)", "Landsat 8/9 Color Infrared (5-4-3)", (5, 4, 3)),
    ("标准假彩色 CIR (4-3-2) - 常规4波段", "Standard CIR (4-3-2) - 4-Band Imagery", (4, 3, 2)),
    ("短波红外增强 SWIR (6-5-4) - Landsat 8/9", "SWIR Agriculture/Urban (6-5-4) - Landsat 8/9", (6, 5, 4)),
]

def _is_valid_gdal_raster(layer) -> bool:
    """仅匹配有效的本地/GDAL 栅格影像，跳过 XYZ/WMS/WMTS 等在线底图"""
    if layer is None:
        return False
    try:
        if sip.isdeleted(layer) or not layer.isValid():
            return False
        return (
            layer.type() == QgsMapLayer.RasterLayer
            and layer.providerType() == "gdal"
        )
    except RuntimeError:
        return False

class RasterAutoEnhanceAddon(BaseAddon):
    order = 43
    title = tr("🎨 影像自动均衡", "🎨 Auto Enhance")

    def __init__(self, iface, dock_widget, plugin_dir):
        super().__init__(iface, dock_widget, plugin_dir)
        self.title = tr("🎨 影像自动均衡", "🎨 Auto Enhance")
        self._auto_connected = False
        # 缓存图层原始完整样式（并写入图层属性），用于无损「一键还原」与工程重开后的恢复
        self._original_styles = {}

    def unload(self):
        self._set_auto_connection(False)
        self._original_styles.clear()
        super().unload()

    def setup_ui(self, parent_widget):
        layout = QVBoxLayout(parent_widget)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(8)

        # ==================== 1. 目标影像选择 ====================
        top_row = QHBoxLayout()
        top_row.addWidget(QLabel(tr("<b>1. 目标栅格影像</b>", "<b>1. Target Raster</b>")))
        btn_refresh = QPushButton(tr("🔄 刷新", "🔄 Refresh"))
        btn_refresh.clicked.connect(self.populate_rasters)
        top_row.addWidget(btn_refresh)
        layout.addLayout(top_row)

        self.layer_combo = QComboBox()
        layout.addWidget(self.layer_combo)

        # ==================== 2. 一键自动色彩均衡 ====================
        enhance_group = QGroupBox(tr("2. 一键自动色彩均衡（新手推荐）", "2. One-Click Auto Color Balance"))
        enhance_layout = QVBoxLayout(enhance_group)
        enhance_layout.setSpacing(6)

        hint = QLabel(tr(
            "按波段抽样（每波段最多 1024×1024 个像元）估算拉伸范围，"
            "自动改善影像发灰、发暗及偏色（偏黄/偏蓝/偏绿）现象。",
            "Uses GDAL + NumPy to sample up to 1024×1024 pixels per band and estimate "
            "stretch limits, automatically fixing dullness, low contrast, and color casts."
        ))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #555555; font-size: 11px;")
        enhance_layout.addWidget(hint)

        btn_auto_balance = QPushButton(tr("✨ 自动去偏色均衡（标准差 ±2.0）", "✨ Auto Color Balance (StdDev ±2.0)"))
        btn_auto_balance.setToolTip(tr(
            "对 R/G/B 各波段独立按 [均值 ± 2.0×标准差] 拉伸，等效自动白平衡，适合多数偏色或发灰影像。",
            "Independent per-band Mean ± 2.0 StdDev stretch. Acts as auto white balance for color casts."
        ))
        btn_auto_balance.setStyleSheet(
            "background-color: #0958D9; color: white; font-weight: bold; padding: 7px; border-radius: 4px;"
        )
        btn_auto_balance.clicked.connect(lambda: self.apply_enhance(mode="stddev"))
        enhance_layout.addWidget(btn_auto_balance)

        btn_soft_clip = QPushButton(tr("🌤️ 温和截断拉伸（0.5% ~ 99.5%）", "🌤️ Soft Percent Clip (0.5% - 99.5%)"))
        btn_soft_clip.setToolTip(tr(
            "剔除极少数极端暗点/亮点，最大程度保留原始色彩层次与高光细节。",
            "Removes extreme outlier pixels while preserving natural color tones and highlights."
        ))
        btn_soft_clip.setStyleSheet("padding: 5px;")
        btn_soft_clip.clicked.connect(lambda: self.apply_enhance(mode="clip", clip_low=0.5, clip_high=99.5))
        enhance_layout.addWidget(btn_soft_clip)

        btn_strong_clip = QPushButton(tr("🔆 高对比度截断（2% ~ 98%）", "🔆 High Contrast Clip (2% - 98%)"))
        btn_strong_clip.setToolTip(tr(
            "增强明暗反差，适合整体对比度偏低、雾蒙蒙的遥感影像。",
            "Boosts contrast for hazy or low-contrast imagery."
        ))
        btn_strong_clip.setStyleSheet("padding: 5px;")
        btn_strong_clip.clicked.connect(lambda: self.apply_enhance(mode="clip", clip_low=2.0, clip_high=98.0))
        enhance_layout.addWidget(btn_strong_clip)

        btn_dra = QPushButton(tr("🔍 按当前视野重新拉伸（单次）", "🔍 Stretch to Current Extent (Once)"))
        btn_dra.setToolTip(tr(
            "仅根据当前屏幕可见区域重新计算拉伸。平移画面后不会自动改变，需要时可再次点击。",
            "Computes stretch limits from the current map view only. Does not auto-update when panning."
        ))
        btn_dra.clicked.connect(lambda: self.apply_enhance(mode="clip", clip_low=2.0, clip_high=98.0, use_canvas_extent=True))
        enhance_layout.addWidget(btn_dra)

        btn_reset = QPushButton(tr("↺ 一键还原影像原始显示", "↺ Reset to Original Style"))
        btn_reset.setToolTip(tr("恢复该图层首次美化前的原始渲染设置。", "Restores the layer's original rendering style."))
        btn_reset.clicked.connect(self.reset_layer_style)
        enhance_layout.addWidget(btn_reset)

        layout.addWidget(enhance_group)

        # ==================== 3. 全球常见波段组合预设 ====================
        band_group = QGroupBox(tr("3. 常见波段组合预设", "3. Band Combination Presets"))
        band_layout = QVBoxLayout(band_group)
        band_layout.setSpacing(5)

        band_row = QHBoxLayout()
        self.band_combo = QComboBox()
        for zh_name, en_name, bands in BAND_PRESETS:
            self.band_combo.addItem(tr(zh_name, en_name), bands)
        band_row.addWidget(self.band_combo, 1)

        btn_apply_band = QPushButton(tr("切换", "Apply"))
        btn_apply_band.clicked.connect(self.apply_band_preset)
        band_row.addWidget(btn_apply_band)
        band_layout.addLayout(band_row)

        layout.addWidget(band_group)

        # ==================== 4. 自动化选项 ====================
        auto_group = QGroupBox(tr("4. 导入时自动处理", "4. Auto-Enhance on Load"))
        auto_layout = QVBoxLayout(auto_group)
        auto_layout.setSpacing(5)

        self.chk_auto_on_load = QCheckBox(
            tr("⚡ 新拖入 TIF 影像时自动均衡（不修改原文件）", "⚡ Auto-enhance newly loaded TIFFs (display only)")
        )
        self.chk_auto_on_load.setStyleSheet("font-weight: bold; color: #0958D9;")
        self.chk_auto_on_load.toggled.connect(self._on_auto_toggled)
        auto_layout.addWidget(self.chk_auto_on_load)

        self.chk_ignore_zero = QCheckBox(
            tr("⚪ 跳过 0 值（把 0 当作黑边/无效像元）", "⚪ Skip zeros (treat 0 as nodata)")
        )
        self.chk_ignore_zero.setChecked(True)
        self.chk_ignore_zero.setToolTip(tr(
            "默认勾选：统计拉伸范围时跳过 0 值，避免黑边拉低对比度。"
            "若 0 是影像里的正常数据，请取消勾选。",
            "Checked by default: exclude zero pixels from stretch statistics. "
            "Uncheck if zero is valid data."
        ))
        self.chk_ignore_zero.toggled.connect(self._save_ignore_zero)
        auto_layout.addWidget(self.chk_ignore_zero)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel(tr("默认模式:", "Default Mode:")))
        self.auto_mode_combo = QComboBox()
        self.auto_mode_combo.addItem(tr("自动去偏色均衡（标准差 ±2.0）", "Auto Color Balance (StdDev ±2.0)"), "stddev")
        self.auto_mode_combo.addItem(tr("温和截断拉伸（0.5% ~ 99.5%）", "Soft Clip (0.5% - 99.5%)"), "soft_clip")
        self.auto_mode_combo.addItem(tr("高对比度截断（2% ~ 98%）", "High Contrast Clip (2% - 98%)"), "strong_clip")
        self.auto_mode_combo.currentIndexChanged.connect(self._save_auto_mode)
        mode_row.addWidget(self.auto_mode_combo, 1)
        auto_layout.addLayout(mode_row)

        layout.addWidget(auto_group)
        layout.addStretch()

        self._load_settings()
        self.populate_rasters()

    # ==========================================================
    # 图层管理与原始快照
    # ==========================================================
    def _get_target_raster(self):
        layer_id = self.layer_combo.currentData()
        if layer_id:
            lyr = QgsProject.instance().mapLayer(layer_id)
            if _is_valid_gdal_raster(lyr):
                return lyr
        active = self.iface.activeLayer()
        return active if _is_valid_gdal_raster(active) else None

    def populate_rasters(self):
        cur_id = self.layer_combo.currentData()
        self.layer_combo.clear()
        for lyr in QgsProject.instance().mapLayers().values():
            if _is_valid_gdal_raster(lyr):
                self.layer_combo.addItem(lyr.name(), lyr.id())
        if cur_id:
            idx = self.layer_combo.findData(cur_id)
            if idx >= 0:
                self.layer_combo.setCurrentIndex(idx)

    def set_target_layer(self, layer):
        """Select a raster layer passed from the workbench context bar."""
        if layer is None or layer.type() != QgsMapLayer.RasterLayer:
            return False
        self.populate_rasters()
        idx = self.layer_combo.findData(layer.id())
        if idx < 0:
            return False
        self.layer_combo.setCurrentIndex(idx)
        return True

    def _snapshot_original_style(self, layer):
        """首次操作某图层前保存完整原始样式，并存入图层属性以便工程重开后可还原。"""
        lid = layer.id()
        if lid in self._original_styles:
            return
        saved = layer.customProperty(STYLE_SNAPSHOT_PROPERTY) or ""
        if saved:
            try:
                style = QgsMapLayerStyle(str(saved))
                if style.isValid():
                    self._original_styles[lid] = style
                    return
            except Exception as exc:
                log_ignored("09_my_custom_tool.py:_snapshot_original_style", exc)
        if layer.renderer() is None:
            return
        try:
            style = QgsMapLayerStyle()
            style.readFromLayer(layer)
            if style.isValid():
                self._original_styles[lid] = style
                layer.setCustomProperty(STYLE_SNAPSHOT_PROPERTY, style.xmlData())
        except Exception as exc:
            log_ignored("09_my_custom_tool.py:_snapshot_original_style", exc)

    # ==========================================================
    # 核心：GDAL + NumPy 精确计算各波段拉伸范围
    # ==========================================================
    def _compute_accurate_minmax(self, layer, band_idx, mode="stddev",
                                 clip_low=0.5, clip_high=99.5, stddev_n=2.0,
                                 ignore_zero=True):
        """
        绕开 QGIS 粗略直方图估算，降采样读取缩略图并在内存中忽略 NoData 与可选的 0 值，
        估算波段拉伸范围（每波段最多 1024×1024 个像元，不修改图层 NoData 设置）。
        """
        uri = layer.dataProvider().dataSourceUri().split("|")[0]
        ds = gdal.Open(uri, gdal.GA_ReadOnly)
        if ds is None:
            return None

        try:
            band = ds.GetRasterBand(band_idx)
            if band is None:
                return None

            buf_x = min(ds.RasterXSize, 1024)
            buf_y = min(ds.RasterYSize, 1024)
            arr = band.ReadAsArray(0, 0, ds.RasterXSize, ds.RasterYSize, buf_x, buf_y)
            if arr is None:
                return None

            arr = arr.astype(np.float64)
            mask = np.isfinite(arr)
            if ignore_zero:
                mask &= (arr > 0)

            nd = band.GetNoDataValue()
            if nd is not None:
                mask &= (arr != nd)

            valid = arr[mask]
            if valid.size < 10:
                return None

            if mode == "stddev":
                mean = float(np.mean(valid))
                std = float(np.std(valid))
                vmin = max(float(np.min(valid)), mean - stddev_n * std)
                vmax = min(float(np.max(valid)), mean + stddev_n * std)
            else:
                vmin, vmax = np.percentile(valid, [clip_low, clip_high])
                vmin, vmax = float(vmin), float(vmax)

            if vmax <= vmin:
                return None
            return vmin, vmax
        except Exception as exc:
            log_ignored("addons/09_raster_beautify.py:_compute_accurate_minmax", exc)
            return None
        finally:
            ds = None  # 及时释放句柄，防止文件锁定

    def apply_enhance(self, layer=None, mode="stddev", clip_low=0.5, clip_high=99.5, use_canvas_extent=False):
        target = layer if layer is not None else self._get_target_raster()
        if not _is_valid_gdal_raster(target):
            self.iface.messageBar().pushMessage(
                tr("提示", "Info"),
                tr("请先在工程中加载并选择一个有效的本地栅格影像。", "Please select a valid local raster layer."),
                level=Qgis.Warning, duration=3,
            )
            return

        self._snapshot_original_style(target)
        renderer = target.renderer()
        dp = target.dataProvider()

        if isinstance(renderer, QgsMultiBandColorRenderer) and not use_canvas_extent:
            band_setters = [
                (renderer.redBand(), renderer.setRedContrastEnhancement),
                (renderer.greenBand(), renderer.setGreenContrastEnhancement),
                (renderer.blueBand(), renderer.setBlueContrastEnhancement),
            ]
            applied = 0
            required = sum(1 for b_idx, _ in band_setters if b_idx > 0)
            ignore_zero = self.chk_ignore_zero.isChecked()
            for b_idx, setter in band_setters:
                if b_idx <= 0:
                    continue
                res = self._compute_accurate_minmax(
                    target, b_idx, mode=mode,
                    clip_low=clip_low, clip_high=clip_high, stddev_n=2.0,
                    ignore_zero=ignore_zero,
                )
                if res is not None:
                    vmin, vmax = res
                    ce = QgsContrastEnhancement(dp.dataType(b_idx))
                    ce.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)
                    ce.setMinimumValue(vmin)
                    ce.setMaximumValue(vmax)
                    setter(ce)
                    applied += 1

            if applied > 0:
                target.triggerRepaint()
                self.iface.mapCanvas().refresh()
                if applied < required:
                    self.iface.messageBar().pushMessage(
                        tr("部分完成", "Partially Enhanced"),
                        tr(f"仅成功处理 {applied}/{required} 个波段；其余波段没有足够的有效像元，"
                           "或者数据源无法读取。",
                           f"Only {applied}/{required} bands were enhanced; the remaining bands had "
                           "not enough valid pixels or could not be read."),
                        level=Qgis.Warning, duration=4,
                    )
                else:
                    self.iface.messageBar().pushMessage(
                        tr("均衡完成", "Enhanced"),
                        tr(f"已对 [{target.name()}] 完成各波段独立拉伸（抽样估算）。",
                           f"Applied per-band stretch to [{target.name()}] (sampled estimate)."),
                        level=Qgis.Success, duration=2,
                    )
                return

            self.iface.messageBar().pushMessage(
                tr("已改用 QGIS 默认拉伸", "Using QGIS Default Stretch"),
                tr("未能从采样像元估算出有效范围，已回退到 QGIS 的统计拉伸。",
                   "Could not estimate valid limits from sampled pixels; using QGIS default statistics."),
                level=Qgis.Warning, duration=3,
            )

        # 当前视野拉伸 (DRA) 或单波段影像
        if use_canvas_extent:
            try:
                canvas = self.iface.mapCanvas()
                extent = canvas.mapSettings().mapToLayerCoordinates(target, canvas.extent())
            except Exception as exc:
                log_ignored("09_my_custom_tool.py:apply_enhance(extent)", exc)
                self.iface.messageBar().pushMessage(
                    tr("无法获取当前视野", "Extent Unavailable"),
                    tr("无法把当前视野转换到图层坐标系，请重试。",
                       "Could not transform the current map extent to the layer CRS."),
                    level=Qgis.Warning, duration=4,
                )
                return
        else:
            extent = QgsRectangle()
        limits = QgsRasterMinMaxOrigin.StdDev if mode == "stddev" else QgsRasterMinMaxOrigin.CumulativeCut
        target.setContrastEnhancement(
            QgsContrastEnhancement.StretchToMinimumMaximum,
            limits, extent, 250000, True,
        )
        target.triggerRepaint()
        self.iface.mapCanvas().refresh()

    def apply_band_preset(self):
        target = self._get_target_raster()
        if not _is_valid_gdal_raster(target):
            return
        renderer = target.renderer()
        if not isinstance(renderer, QgsMultiBandColorRenderer):
            self.iface.messageBar().pushMessage(
                tr("提示", "Info"),
                tr("当前影像不是多波段彩色渲染，无法切换波段组合。", "Selected layer is not a multi-band color raster."),
                level=Qgis.Warning, duration=3,
            )
            return

        r, g, b = self.band_combo.currentData()
        max_band = max(r, g, b)
        if target.bandCount() < max_band:
            self.iface.messageBar().pushMessage(
                tr("波段不足", "Insufficient Bands"),
                tr(f"该预设需要至少 {max_band} 个波段，但当前影像只有 {target.bandCount()} 个波段。",
                   f"This preset requires {max_band} bands, but layer only has {target.bandCount()}."),
                level=Qgis.Warning, duration=4,
            )
            return

        self._snapshot_original_style(target)
        renderer.setRedBand(r)
        renderer.setGreenBand(g)
        renderer.setBlueBand(b)
        self._apply_auto_mode(target)

    def reset_layer_style(self):
        target = self._get_target_raster()
        if not _is_valid_gdal_raster(target):
            return
        lid = target.id()
        style = self._original_styles.get(lid)
        if style is None:
            saved = target.customProperty(STYLE_SNAPSHOT_PROPERTY) or ""
            if saved:
                try:
                    style = QgsMapLayerStyle(str(saved))
                    if style.isValid():
                        self._original_styles[lid] = style
                    else:
                        style = None
                except Exception as exc:
                    log_ignored("09_my_custom_tool.py:reset_layer_style", exc)
        if style is None:
            self.iface.messageBar().pushMessage(
                tr("无需还原", "Nothing to Restore"),
                tr(f"[{target.name()}] 还没有通过本插件美化过，未做任何改动。",
                   f"[{target.name()}] was not enhanced by this plugin; no changes were made."),
                level=Qgis.Info, duration=3,
            )
            return
        try:
            style.writeToLayer(target)
            # writeToLayer 会用快照覆盖图层自定义属性，写回快照以便重复还原。
            target.setCustomProperty(STYLE_SNAPSHOT_PROPERTY, style.xmlData())
        except Exception as exc:
            log_ignored("09_my_custom_tool.py:reset_layer_style", exc)
            self.iface.messageBar().pushMessage(
                tr("还原失败", "Reset Failed"), str(exc), level=Qgis.Critical, duration=4
            )
            return
        target.triggerRepaint()
        self.iface.mapCanvas().refresh()
        self.iface.messageBar().pushMessage(
            tr("已还原", "Reset"),
            tr(f"已恢复 [{target.name()}] 的原始渲染样式。", f"Restored original style for [{target.name()}]."),
            level=Qgis.Info, duration=2,
        )

    # ==========================================================
    # 设置持久化 & 拖入自动均衡
    # ==========================================================
    def _load_settings(self):
        s = QSettings()
        mode_key = s.value(SETTINGS_PREFIX + "auto_mode", "stddev")
        idx = self.auto_mode_combo.findData(mode_key)
        if idx >= 0:
            self.auto_mode_combo.setCurrentIndex(idx)

        ignore_zero = str(s.value(SETTINGS_PREFIX + "ignore_zero", "true")).lower() == "true"
        self.chk_ignore_zero.setChecked(ignore_zero)

        auto_on = str(s.value(SETTINGS_PREFIX + "auto_on_load", "false")).lower() == "true"
        self.chk_auto_on_load.setChecked(auto_on)
        self._set_auto_connection(auto_on)

    def _save_auto_mode(self):
        QSettings().setValue(SETTINGS_PREFIX + "auto_mode", self.auto_mode_combo.currentData())

    def _save_ignore_zero(self, checked):
        QSettings().setValue(SETTINGS_PREFIX + "ignore_zero", bool(checked))

    def _on_auto_toggled(self, checked):
        QSettings().setValue(SETTINGS_PREFIX + "auto_on_load", checked)
        self._set_auto_connection(checked)

    def _set_auto_connection(self, enable):
        proj = QgsProject.instance()
        if enable and not self._auto_connected:
            proj.layersAdded.connect(self._on_layers_added)
            self._auto_connected = True
        elif not enable and self._auto_connected:
            try:
                proj.layersAdded.disconnect(self._on_layers_added)
            except Exception as exc:
                log_ignored("addons/09_raster_beautify.py:_set_auto_connection", exc)
            self._auto_connected = False

    def _on_layers_added(self, layers):
        self.populate_rasters()
        for lyr in layers:
            if not _is_valid_gdal_raster(lyr):
                continue
            self._apply_auto_mode(lyr)

    def _apply_auto_mode(self, layer):
        """按界面保存的默认模式处理一个图层（拖入自动处理与切换波段后共用）。"""
        mode_key = self.auto_mode_combo.currentData() or "stddev"
        if mode_key == "stddev":
            self.apply_enhance(layer=layer, mode="stddev")
        elif mode_key == "soft_clip":
            self.apply_enhance(layer=layer, mode="clip", clip_low=0.5, clip_high=99.5)
        else:
            self.apply_enhance(layer=layer, mode="clip", clip_low=2.0, clip_high=98.0)
