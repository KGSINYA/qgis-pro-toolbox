# -*- coding: utf-8 -*-
"""Current-layer context rules used by the compact workbench suggestion bar."""

import os

from qgis.core import QgsMapLayer, QgsWkbTypes


DEFAULT_CONTEXT_RULES = {
    "raster": [
        {
            "key": "auto_enhance",
            "title": ("影像自动均衡", "Auto Enhance"),
            "basenames": ("09_raster_beautify.py", "raster_beautify"),
        },
        {
            "key": "raster_cleaner",
            "title": ("影像去黑边与 VRT", "Raster Cleaner & VRT"),
            "basenames": ("07_raster_cleaner.py", "raster_cleaner"),
        },
    ],
    "vector": [
        {
            "key": "qaqc",
            "title": ("属性质检", "Attribute Review"),
            "basenames": ("04_qaqc.py", "qaqc"),
        },
        {
            "key": "quick_fill",
            "title": ("快捷填属性", "Quick Fill"),
            "basenames": ("08_dict_painter.py", "dict_painter"),
        },
    ],
    "vector_selected": [
        {
            "key": "qaqc",
            "title": ("属性质检（已选要素）", "Attribute Review (selected)"),
            "basenames": ("04_qaqc.py", "qaqc"),
        },
        {
            "key": "quick_fill",
            "title": ("快捷填属性（已选要素）", "Quick Fill (selected)"),
            "basenames": ("08_dict_painter.py", "dict_painter"),
        },
    ],
    "table": [
        {
            "key": "quick_fill",
            "title": ("快捷填属性", "Quick Fill"),
            "basenames": ("08_dict_painter.py", "dict_painter"),
        },
    ],
    "table_selected": [
        {
            "key": "quick_fill",
            "title": ("快捷填属性（已选行）", "Quick Fill (selected rows)"),
            "basenames": ("08_dict_painter.py", "dict_painter"),
        },
    ],
}


def detect_layer_kind(layer):
    """Classify the active layer for context rules."""
    if layer is None:
        return "none"
    try:
        if not layer.isValid():
            return "none"
    except Exception:
        return "none"
    try:
        if layer.type() == QgsMapLayer.RasterLayer:
            return "raster"
        if layer.type() == QgsMapLayer.VectorLayer:
            is_table = False
            try:
                is_table = layer.wkbType() == QgsWkbTypes.NoGeometry
            except Exception:
                try:
                    is_table = layer.geometryType() == QgsWkbTypes.NullGeometry
                except Exception:
                    is_table = False
            try:
                selected = layer.selectedFeatureCount() > 0
            except Exception:
                selected = False
            if is_table:
                return "table_selected" if selected else "table"
            return "vector_selected" if selected else "vector"
    except RuntimeError:
        return "none"
    return "other"


def find_module_rel_id(discovered, basenames, disabled=None):
    """Resolve a context rule to a discovered module rel_id."""
    disabled = set(disabled or ())
    wanted = [str(name).lower() for name in basenames if name]
    for info in discovered:
        rel_id = info.get("rel_id") or ""
        if not rel_id or rel_id in disabled:
            continue
        base = os.path.basename(rel_id).lower()
        if any(token == base or token in base for token in wanted):
            return rel_id
    return None
