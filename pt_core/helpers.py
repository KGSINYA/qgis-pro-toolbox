# -*- coding: utf-8 -*-
"""Workspace/category helpers shared by main.py and the UI dialogs."""
import os

from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtGui import QDesktopServices

from i18n import LANG_ZH, current_language, tr
from safe_log import log_ignored

try:
    from .constants import BUILTIN_FOLDER_I18N, INVALID_FS_CHARS, STUDIO_FILE
except ImportError:
    from pt_core.constants import BUILTIN_FOLDER_I18N, INVALID_FS_CHARS, STUDIO_FILE

def _split_bilingual(text):
    parts = [p.strip() for p in text.split("|", 1)]
    return parts[0], parts[1]

def _normalize_custom_orders(orders):
    """把旧版 10/20/30... 权重迁移为 1/2/3... 名次，避免排序权重越滚越大。"""
    if not isinstance(orders, dict) or not orders:
        return orders if isinstance(orders, dict) else {}
    normalized = {}
    for rel_id, value in orders.items():
        if str(rel_id).endswith(STUDIO_FILE):
            normalized[rel_id] = value
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0 or value % 10 != 0:
            return orders
        normalized[rel_id] = value // 10
    return normalized

def _sanitize_folder_input(raw_text):
    """解析用户输入的分类名（支持 '中文 | English'），返回 (folder_name, alias_dict_or_None, error_msg)。"""
    raw = (raw_text or "").strip()
    if not raw:
        return None, None, tr("分类名称不能为空。", "Category name cannot be empty.")

    alias_entry = None
    if "|" in raw:
        zh_name, en_name = _split_bilingual(raw)
        if not zh_name:
            return None, None, tr("“|”左侧的目录名称不能为空。", "Folder name before '|' cannot be empty.")
        base_name = zh_name
        alias_entry = {"zh": zh_name, "en": en_name or zh_name}
    else:
        base_name = raw

    clean = INVALID_FS_CHARS.sub("_", base_name).strip(" .")
    if not clean:
        return None, None, tr("分类名称包含非法字符或无效。", "Category name is invalid.")
    if clean.startswith(("_", ".")):
        return None, None, tr(
            "分类名称不能以“_”或“.”开头（会被扫描器忽略）。",
            "Category name cannot start with '_' or '.' (ignored by scanner).",
        )
    return clean, alias_entry, None

def _extract_py_urls(mime):
    if not mime.hasUrls():
        return []
    result = []
    for url in mime.urls():
        path = url.toLocalFile()
        if path and path.endswith(".py") and os.path.isfile(path):
            result.append(path)
    return result

def format_folder_display(folder_name, plugin_config=None):
    """根据当前语言返回分类文件夹的显示名称。"""
    if not folder_name:
        return tr("📂 根目录未归类", "📂 Root Uncategorized")
    is_zh = current_language() == LANG_ZH
    if plugin_config:
        alias = plugin_config.get("folder_aliases", {}).get(folder_name)
        if isinstance(alias, dict):
            return alias.get("zh" if is_zh else "en", folder_name)
        if isinstance(alias, str) and "|" in alias:
            zh_n, en_n = _split_bilingual(alias)
            return zh_n if is_zh else en_n
    if "|" in folder_name:
        zh_n, en_n = _split_bilingual(folder_name)
        return zh_n if is_zh else en_n
    if folder_name in BUILTIN_FOLDER_I18N:
        zh_n, en_n = BUILTIN_FOLDER_I18N[folder_name]
        return zh_n if is_zh else en_n
    return folder_name

def open_in_system_explorer(path, select_file=False):
    """使用系统默认文件管理器打开目录（跨平台 Qt 实现）。"""
    try:
        norm = os.path.normpath(path)
        target = os.path.dirname(norm) if os.path.isfile(norm) else norm
        if os.path.isdir(target):
            QDesktopServices.openUrl(QUrl.fromLocalFile(target))
    except Exception as exc:
        log_ignored("pt_core/helpers.py:open_in_system_explorer", exc)
