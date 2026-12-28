# -*- coding: utf-8 -*-
"""Shared constants for Pro Toolbox."""
import re

STUDIO_FILE = "99_module_studio.py"
MIME_TAB_RELID = "application/x-protoolbox-relid"
MIME_TREE_RELID = "application/x-protoolbox-tree-relid"
INVALID_FS_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

# Shortcut overrides are stored per module (rel_id) inside workspace_config.json.
# The plugin's own toggle action uses this reserved key instead of a rel_id.
PLUGIN_SHORTCUT_ID = "__plugin__"
DEFAULT_PLUGIN_SHORTCUT = "Alt+T"
PLUGIN_PALETTE_ID = "__palette__"
DEFAULT_PALETTE_SHORTCUT = "Ctrl+K"

DEFAULT_CATEGORY_FOLDERS = [
    "01_通用核心模块",
    "02_遥感影像处理",
    "03_矢量与拓扑处理",
    "04_属性与报表工具",
]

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
