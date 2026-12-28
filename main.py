# -*- coding: utf-8 -*-
import importlib
import importlib.util
import inspect
import json
import os
import shutil
import sys
import traceback

from qgis.PyQt.QtCore import QPoint, Qt, QTimer
from qgis.PyQt.QtGui import QIcon, QKeySequence
from qgis.PyQt.QtWidgets import (
    QAction, QComboBox, QFileDialog, QFrame, QHBoxLayout, QInputDialog,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
    QPushButton, QScrollArea, QSizePolicy, QTabWidget, QVBoxLayout, QWidget,
)
from qgis.core import Qgis, QgsMapLayer

current_dir = os.path.dirname(__file__)
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

from base_addon import BaseAddon
from i18n import LANG_EN, LANG_ZH, current_language, set_language, tr
from safe_log import log_ignored

# Internal modules are kept importable from both QGIS package loading
# (pro_toolbox.main) and headless/tests top-level main.py loading.
try:
    from .pt_core.constants import (
        BUILTIN_FOLDER_I18N, DEFAULT_CATEGORY_FOLDERS, DEFAULT_PALETTE_SHORTCUT,
        DEFAULT_PLUGIN_SHORTCUT, INVALID_FS_CHARS, MIME_TAB_RELID, MIME_TREE_RELID,
        PLUGIN_PALETTE_ID, PLUGIN_SHORTCUT_ID, STUDIO_FILE,
    )
    from .pt_core.context import (
        DEFAULT_CONTEXT_RULES, detect_layer_kind, find_module_rel_id,
    )
    from .pt_core.commands import get_default_module_keywords
    from .pt_core.task_center import TaskCenter
    from .pt_core.helpers import (
        _extract_py_urls, _normalize_custom_orders, _sanitize_folder_input,
        _split_bilingual, format_folder_display, open_in_system_explorer,
    )
    from .pt_ui.command_palette import CommandPaletteDialog, collect_locate_commands
    from .pt_ui.context_bar import ContextBar
    from .pt_ui.module_manager import ModuleManagerDialog
    from .pt_ui.shortcut_settings import (
        ShortcutSettingsDialog, _portable_key, _shortcut_context_label,
        collect_qgis_shortcuts,
    )
    from .pt_ui.task_bar import TaskBar, TaskLogDialog
    from .pt_ui.widgets import (
        DraggableTabBar, DropSidebarList, StatefulDockWidget,
        _apply_windows_taskbar_style,
    )
except ImportError:
    from pt_core.constants import (
        BUILTIN_FOLDER_I18N, DEFAULT_CATEGORY_FOLDERS, DEFAULT_PALETTE_SHORTCUT,
        DEFAULT_PLUGIN_SHORTCUT, INVALID_FS_CHARS, MIME_TAB_RELID, MIME_TREE_RELID,
        PLUGIN_PALETTE_ID, PLUGIN_SHORTCUT_ID, STUDIO_FILE,
    )
    from pt_core.context import (
        DEFAULT_CONTEXT_RULES, detect_layer_kind, find_module_rel_id,
    )
    from pt_core.commands import get_default_module_keywords
    from pt_core.task_center import TaskCenter
    from pt_core.helpers import (
        _extract_py_urls, _normalize_custom_orders, _sanitize_folder_input,
        _split_bilingual, format_folder_display, open_in_system_explorer,
    )
    from pt_ui.command_palette import CommandPaletteDialog, collect_locate_commands
    from pt_ui.context_bar import ContextBar
    from pt_ui.module_manager import ModuleManagerDialog
    from pt_ui.shortcut_settings import (
        ShortcutSettingsDialog, _portable_key, _shortcut_context_label,
        collect_qgis_shortcuts,
    )
    from pt_ui.task_bar import TaskBar, TaskLogDialog
    from pt_ui.widgets import (
        DraggableTabBar, DropSidebarList, StatefulDockWidget,
        _apply_windows_taskbar_style,
    )

def _ensure_core_modules():
    global tr, current_language, set_language, BaseAddon
    plugin_dir = os.path.abspath(current_dir)
    sys.path[:] = [p for p in sys.path if os.path.abspath(p) != plugin_dir]
    sys.path.insert(0, plugin_dir)

    def _load(name, required_attrs, extra_check=None):
        mod = sys.modules.get(name)
        mod_file = getattr(mod, "__file__", None)
        foreign = mod is not None and (
            not mod_file or os.path.abspath(os.path.dirname(mod_file)) != plugin_dir
        )
        incomplete = mod is not None and any(not hasattr(mod, a) for a in required_attrs)
        if mod is not None and extra_check is not None:
            try:
                incomplete = incomplete or not extra_check(mod)
            except Exception as exc:
                log_ignored(f"main.py:_ensure_core_modules:{name}", exc)
                incomplete = True
        if foreign or incomplete:
            sys.modules.pop(name, None)
            mod = None
        return mod or importlib.import_module(name)

    i18n_mod = _load("i18n", ("tr", "current_language", "set_language"))
    # QGIS keeps top-level helper modules (base_addon/i18n) in sys.modules when a
    # plugin is reloaded. Older copies miss the shortcut registry, so require the
    # API marker and the method itself before reusing a cached module.
    base_mod = _load(
        "base_addon",
        ("BaseAddon", "tr", "API_VERSION"),
        lambda m: hasattr(m.BaseAddon, "register_shortcut"),
    )
    tr = i18n_mod.tr
    current_language = i18n_mod.current_language
    set_language = i18n_mod.set_language
    BaseAddon = base_mod.BaseAddon
    return i18n_mod, base_mod

class ProToolboxPlugin:
    """Pro Toolbox 主插件类。"""

    def __init__(self, iface):
        self.iface = iface
        self.plugin_dir = os.path.dirname(__file__)
        self.addons_dir = os.path.join(self.plugin_dir, "addons")
        self.config_path = os.path.join(self.addons_dir, "workspace_config.json")
        self.dock_widget = None
        self.action = None
        self.loaded_addons = []
        self.loaded_rel_ids = []
        self.broken_modules = {}
        self.tabs = None
        self.custom_tab_bar = None
        self.sidebar_frame = None
        self.sidebar_list = None
        self.sb_title = None
        self.lbl_status = None
        self.lbl_nav = None
        self.btn_reload = None
        self.btn_manage = None
        self.btn_shortcuts = None
        self.btn_search = None
        self.btn_sidebar = None
        self.btn_quick_folder = None
        self.ws_combo = None
        self.lang_combo = None
        self.palette_action = None
        self._command_palette = None
        self.context_bar = None
        self._context_timer = None
        self._watched_vector_layer = None
        self._discovered_cache = None
        self._compact_ui = None
        self.task_bar = None
        self.task_center = None
        self._ensure_default_subfolders()
        self.config = self.load_config()
        try:
            task_parent = self.iface.mainWindow()
        except Exception:
            task_parent = None
        self.task_center = TaskCenter(task_parent)
        self.task_center.load_history(self.config.get("task_history", []))
        self.task_center.historyChanged.connect(self._save_task_history)

    def _ensure_default_subfolders(self):
        os.makedirs(self.addons_dir, exist_ok=True)
        for folder in DEFAULT_CATEGORY_FOLDERS:
            try:
                os.makedirs(os.path.join(self.addons_dir, folder), exist_ok=True)
            except Exception as exc:
                log_ignored("main.py:_ensure_default_subfolders", exc)

    def get_all_subfolders(self, include_empty=True):
        folders = []
        if not os.path.isdir(self.addons_dir):
            return folders
        for name in sorted(os.listdir(self.addons_dir)):
            full_p = os.path.join(self.addons_dir, name)
            if os.path.isdir(full_p) and not name.startswith(("_", ".")):
                if include_empty or any(
                    f.endswith(".py") and not f.startswith("_") for f in os.listdir(full_p)
                ):
                    folders.append(name)
        return folders

    def load_config(self):
        cfg = {
            "active_workspace": "🌟 全部模块 (All)",
            "active_nav": "all",
            "show_left_sidebar": True,
            "pinned_modules": ["01_auto_save.py", STUDIO_FILE],
            "disabled_modules": [],
            "custom_orders": {},
            "folder_aliases": {},
            "shortcut_overrides": {},
            "show_context_bar": True,
            "command_palette": {"pinned": [], "recent": [], "counts": {}},
            "command_aliases": {},
            "last_active_rel_id": "",
            "window_geometry": None,
            "is_floating": True,
            "dock_area": int(Qt.RightDockWidgetArea),
            "docked_width": 460,
            "task_history": [],
            "workspaces": {"🌟 全部模块 (All)": {"disabled": []}},
        }
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    cfg.update(data)
            except Exception as exc:
                log_ignored("main.py:load_config", exc)

        if str(cfg.get("active_nav", "all")).startswith("ws:"):
            cfg["active_nav"] = "all"
        if not isinstance(cfg.get("disabled_modules"), list):
            cfg["disabled_modules"] = []
        if not isinstance(cfg.get("pinned_modules"), list):
            cfg["pinned_modules"] = ["01_auto_save.py", STUDIO_FILE]
        if not isinstance(cfg.get("custom_orders"), dict):
            cfg["custom_orders"] = {}
        else:
            cfg["custom_orders"] = _normalize_custom_orders(cfg["custom_orders"])
        if not isinstance(cfg.get("folder_aliases"), dict):
            cfg["folder_aliases"] = {}
        if not isinstance(cfg.get("shortcut_overrides"), dict):
            cfg["shortcut_overrides"] = {}
        if not isinstance(cfg.get("show_context_bar"), bool):
            cfg["show_context_bar"] = True
        if not isinstance(cfg.get("command_aliases"), dict):
            cfg["command_aliases"] = {}
        palette_cfg = cfg.get("command_palette")
        if not isinstance(palette_cfg, dict):
            palette_cfg = {}
        pinned_cmds = palette_cfg.get("pinned")
        recent_cmds = palette_cfg.get("recent")
        raw_counts = palette_cfg.get("counts")
        clean_counts = {}
        if isinstance(raw_counts, dict):
            for key, value in raw_counts.items():
                if not isinstance(key, str) or isinstance(value, bool):
                    continue
                try:
                    clean_counts[key] = max(0, int(value))
                except (TypeError, ValueError):
                    continue
        cfg["command_palette"] = {
            "pinned": [x for x in pinned_cmds if isinstance(x, str)] if isinstance(pinned_cmds, list) else [],
            "recent": [x for x in recent_cmds if isinstance(x, str)] if isinstance(recent_cmds, list) else [],
            "counts": clean_counts,
        }
        try:
            docked_width = int(cfg.get("docked_width", 460))
        except (TypeError, ValueError):
            docked_width = 460
        cfg["docked_width"] = max(260, min(docked_width, 2000))
        history = cfg.get("task_history")
        cfg["task_history"] = [item for item in history if isinstance(item, dict)][:30] if isinstance(history, list) else []

        self.config = cfg
        self.save_config()
        return cfg

    def save_config(self):
        os.makedirs(self.addons_dir, exist_ok=True)
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
        except Exception as exc:
            log_ignored("main.py:save_config", exc)

    def save_window_state(self):
        """持久化窗口坐标、尺寸、停靠状态及当前激活的模块标签页。"""
        if not self.dock_widget:
            return
        try:
            is_floating = bool(self.dock_widget.isFloating())
            self.config["is_floating"] = is_floating
            area = self.iface.mainWindow().dockWidgetArea(self.dock_widget)
            if area != Qt.NoDockWidgetArea:
                self.config["dock_area"] = int(area)
            if not self.dock_widget.isMinimized():
                geom = self.dock_widget.geometry()
                if is_floating and geom.width() > 100 and geom.height() > 100:
                    self.config["window_geometry"] = [geom.x(), geom.y(), geom.width(), geom.height()]
                elif not is_floating and geom.width() >= 200:
                    self.config["docked_width"] = int(geom.width())
            if self.tabs is not None and 0 <= self.tabs.currentIndex() < len(self.loaded_rel_ids):
                self.config["last_active_rel_id"] = self.loaded_rel_ids[self.tabs.currentIndex()]
            self.save_config()
        except Exception as exc:
            log_ignored("main.py:save_window_state", exc)

    def _addon_sort_key(self, item):
        rel_id = item["rel_id"]
        if rel_id.endswith(STUDIO_FILE):
            return (999999, 999999, rel_id)
        default_ord = item.get("default_order", 99)
        user_ord = self.config.get("custom_orders", {}).get(rel_id, default_ord)
        return (user_ord, default_ord, rel_id)

    def _update_config_rel_id(self, old_rel_id, new_rel_id=None):
        """在移动或删除模块时，同步更新配置中的 rel_id 引用。"""
        for key in ("pinned_modules", "disabled_modules"):
            lst = self.config.get(key, [])
            if old_rel_id in lst:
                lst.remove(old_rel_id)
                if new_rel_id and new_rel_id not in lst:
                    lst.append(new_rel_id)
        orders = self.config.get("custom_orders", {})
        if old_rel_id in orders:
            val = orders.pop(old_rel_id)
            if new_rel_id:
                orders[new_rel_id] = val
        shortcuts = self.config.get("shortcut_overrides", {})
        if old_rel_id in shortcuts:
            val = shortcuts.pop(old_rel_id)
            if new_rel_id:
                shortcuts[new_rel_id] = val
        if self.config.get("last_active_rel_id") == old_rel_id:
            self.config["last_active_rel_id"] = new_rel_id or ""
        self._remap_palette_config_ids(old_rel_id, new_rel_id)

    def _remap_palette_command_id(self, command_id, old_prefix, new_prefix):
        if not isinstance(command_id, str):
            return command_id
        for prefix in ("mod:", "act:", "btn:"):
            head = prefix + old_prefix
            is_folder_prefix = old_prefix.endswith(("/", "\\"))
            if (is_folder_prefix and command_id.startswith(head)) or (
                not is_folder_prefix and (command_id == head or command_id.startswith(head + ":"))
            ):
                if not new_prefix:
                    return None
                return prefix + new_prefix + command_id[len(head):]
        return command_id

    def _remap_palette_config_ids(self, old_prefix, new_prefix):
        """Keep command palette pins/history/aliases valid after move/rename/delete."""
        if not old_prefix:
            return
        palette_cfg = self.config.get("command_palette")
        if isinstance(palette_cfg, dict):
            for key in ("pinned", "recent"):
                values = palette_cfg.get(key)
                if not isinstance(values, list):
                    continue
                remapped = []
                for value in values:
                    new_value = self._remap_palette_command_id(value, old_prefix, new_prefix)
                    if new_value and new_value not in remapped:
                        remapped.append(new_value)
                palette_cfg[key] = remapped
            counts = palette_cfg.get("counts")
            if isinstance(counts, dict):
                new_counts = {}
                for key, value in counts.items():
                    new_key = self._remap_palette_command_id(key, old_prefix, new_prefix)
                    if new_key:
                        new_counts[new_key] = value
                palette_cfg["counts"] = new_counts
        aliases = self.config.get("command_aliases")
        if isinstance(aliases, dict):
            new_aliases = {}
            for key, value in aliases.items():
                if isinstance(key, str) and key.startswith(old_prefix):
                    new_key = (new_prefix + key[len(old_prefix):]) if new_prefix else None
                else:
                    new_key = key
                if new_key:
                    new_aliases[new_key] = value
            self.config["command_aliases"] = new_aliases

    def _reload_all(self, discovered=None):
        """单次扫描并同步刷新导航栏与模块标签页，避免重复执行模块文件。"""
        discovered = discovered if discovered is not None else self.discover_all_addon_classes()
        self._discovered_cache = discovered
        self._apply_plugin_shortcut()
        self._apply_palette_shortcut()
        self.refresh_navigation_ui(discovered=discovered)
        self.load_all_addons(discovered=discovered)
        self._apply_context_bar_visibility()

    def plugin_shortcut_text(self):
        """Return the user-configured shortcut for the plugin toggle action."""
        overrides = self.config.get("shortcut_overrides", {}).get(PLUGIN_SHORTCUT_ID, {})
        return str(overrides.get("toggle", DEFAULT_PLUGIN_SHORTCUT))

    def _apply_plugin_shortcut(self):
        """Refresh the toolbar action label / shortcut from the configuration."""
        if not self.action:
            return
        text = self.plugin_shortcut_text()
        sequence = QKeySequence.fromString(text, QKeySequence.PortableText) if text else QKeySequence()
        self.action.setShortcut(sequence)
        self.action.setText(tr(f"🛠️ Pro Toolbox 生产提效工具箱 ({text})", f"🛠️ Pro Toolbox ({text})"))
        self.action.setToolTip(
            tr(f"打开/隐藏 Pro Toolbox 工具箱 (快捷键: {text})", f"Toggle Pro Toolbox (Shortcut: {text})")
        )

    def palette_shortcut_text(self):
        """Return the user-configured shortcut for the command palette action."""
        overrides = self.config.get("shortcut_overrides", {}).get(PLUGIN_PALETTE_ID, {})
        if not isinstance(overrides, dict):
            overrides = {}
        return str(overrides.get("open", DEFAULT_PALETTE_SHORTCUT))

    def _apply_palette_shortcut(self):
        """Refresh the command palette QAction, top search button and shortcut hints."""
        text = self.palette_shortcut_text()
        sequence = QKeySequence.fromString(text, QKeySequence.PortableText) if text else QKeySequence()
        if self.palette_action:
            self.palette_action.setShortcut(sequence)
            label = tr(f"🔎 命令面板 ({text})", f"🔎 Command Palette ({text})") if text else tr("🔎 命令面板", "🔎 Command Palette")
            self.palette_action.setText(label)
            self.palette_action.setToolTip(
                tr(f"打开全局命令面板 (快捷键: {text})", f"Open Command Palette (Shortcut: {text})")
            )
        if self.btn_search is not None:
            shortcut_hint = text or tr("未设置", "Not set")
            search_label = (
                tr("🔎 搜索", "🔎 Search")
                if self._compact_ui
                else tr("🔎 搜索模块 / 命令...", "🔎 Search modules / commands...")
            )
            self.btn_search.setText(search_label)
            self.btn_search.setToolTip(tr(
                f"搜索模块、动作和设置\n点击打开命令面板\n快捷键：{shortcut_hint}（可在快捷键设置中修改）",
                f"Search modules, actions and settings\nClick to open the command palette\nShortcut: {shortcut_hint} (change it in Shortcut Settings)",
            ))

    def initGui(self):
        shortcut_text = self.plugin_shortcut_text()
        self.action = QAction(
            tr(f"🛠️ Pro Toolbox 生产提效工具箱 ({shortcut_text})", f"🛠️ Pro Toolbox ({shortcut_text})"),
            self.iface.mainWindow(),
        )
        self.action.setIcon(self._plugin_icon())
        self._apply_plugin_shortcut()
        self.action.triggered.connect(self.toggle_window)
        self.iface.addPluginToMenu("Pro Toolbox", self.action)
        self.iface.addToolBarIcon(self.action)
        self.palette_action = QAction(tr("🔎 命令面板", "🔎 Command Palette"), self.iface.mainWindow())
        self.palette_action.setShortcutContext(Qt.ApplicationShortcut)
        self.palette_action.triggered.connect(self.open_command_palette)
        self.iface.addPluginToMenu("Pro Toolbox", self.palette_action)
        self._apply_palette_shortcut()

    def unload(self):
        self.save_window_state()
        if self._command_palette is not None:
            try:
                self._command_palette.close()
            except RuntimeError:
                pass
            self._command_palette = None
        self._disconnect_layer_signals()
        if self._context_timer is not None:
            self._context_timer.stop()
            self._context_timer = None
        if self.task_bar is not None:
            self.task_bar.shutdown()
            self.task_bar = None
        if self.task_center is not None:
            self._save_task_history()
            self.task_center.request_cancel_all()
        self.unload_all_addons()
        self._discovered_cache = None
        self.context_bar = None
        if self.action:
            self.iface.removePluginMenu("Pro Toolbox", self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action = None
        if self.palette_action:
            self.iface.removePluginMenu("Pro Toolbox", self.palette_action)
            try:
                self.palette_action.setShortcut(QKeySequence())
                self.palette_action.triggered.disconnect(self.open_command_palette)
            except Exception as exc:
                log_ignored("main.py:unload:palette_action", exc)
            self.palette_action.deleteLater()
            self.palette_action = None
        if self.dock_widget:
            self.iface.removeDockWidget(self.dock_widget)
            self.dock_widget.deleteLater()
            self.dock_widget = None
        if self.task_center is not None:
            self.task_center.deleteLater()
            self.task_center = None

    def _save_task_history(self):
        if self.task_center is None:
            return
        try:
            self.config["task_history"] = self.task_center.export_history(limit=30)
            self.save_config()
        except Exception as exc:
            log_ignored("main.py:_save_task_history", exc)

    def _plugin_icon(self):
        icon_path = os.path.join(self.plugin_dir, "icon.png")
        return QIcon(icon_path) if os.path.exists(icon_path) else QIcon()

    def _dock_title(self):
        return tr("Pro Toolbox 生产提效工具箱", "Pro Toolbox")

    def _status_text(self):
        err_cnt = len(self.broken_modules)
        base = tr(f"当前显示: {len(self.loaded_addons)} 个模块", f"Showing: {len(self.loaded_addons)}")
        if err_cnt:
            base += tr(f" (⚠️ {err_cnt} 个异常)", f" (⚠️ {err_cnt} errors)")
        return base

    def get_tab_rel_id(self, tab_idx):
        return self.loaded_rel_ids[tab_idx] if 0 <= tab_idx < len(self.loaded_rel_ids) else None

    def on_current_tab_changed(self, idx):
        if 0 <= idx < len(self.loaded_rel_ids):
            self.config["last_active_rel_id"] = self.loaded_rel_ids[idx]
            self.save_config()

    def on_main_tab_reordered(self, from_idx, to_idx):
        """同步主界面标签页拖拽后的排列顺序并持久化。"""
        if not (0 <= from_idx < len(self.loaded_rel_ids) and 0 <= to_idx < len(self.loaded_rel_ids)) or from_idx == to_idx:
            return
        self.loaded_rel_ids.insert(to_idx, self.loaded_rel_ids.pop(from_idx))
        self.loaded_addons.insert(to_idx, self.loaded_addons.pop(from_idx))

        custom_orders = self.config.setdefault("custom_orders", {})
        discovered = self.discover_all_addon_classes()
        discovered.sort(key=self._addon_sort_key)
        all_ids = [d["rel_id"] for d in discovered]

        visible_set = set(self.loaded_rel_ids)
        vis_iter = iter(self.loaded_rel_ids)
        merged = [next(vis_iter) if r_id in visible_set else r_id for r_id in all_ids]
        for rank, r_id in enumerate(merged):
            if not r_id.endswith(STUDIO_FILE):
                custom_orders[r_id] = rank + 1
        self.save_config()

    def apply_language(self, discovered=None):
        self._apply_plugin_shortcut()
        if self.dock_widget:
            self.dock_widget.setWindowTitle(self._dock_title())
        if self.sb_title:
            self.sb_title.setText(tr("📑 分类书签", "📑 Category Bookmarks"))
        if self.btn_quick_folder:
            self.btn_quick_folder.setText(tr("➕ 新建分类文件夹", "➕ New Folder"))
        self._update_responsive_ui(force=True)
        if self.task_bar is not None:
            self.task_bar.retranslate()
        self.refresh_navigation_ui(discovered=discovered)

    def on_language_changed(self, index):
        lang = LANG_ZH if index == 1 else LANG_EN
        if not set_language(lang):
            return
        discovered = self.discover_all_addon_classes()
        self.apply_language(discovered=discovered)
        self.load_all_addons(discovered=discovered)
        self.iface.messageBar().pushMessage(
            tr("语言已切换", "Language switched"),
            tr("已切换为中文界面", "Switched to English interface"),
            level=Qgis.Success,
            duration=3,
        )

    def _on_floating_changed(self, is_floating):
        if not self.dock_widget:
            return
        was_visible = self.dock_widget.isVisible()
        flags = (
            Qt.Window | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint | Qt.WindowCloseButtonHint
            if is_floating
            else Qt.Widget
        )
        self.dock_widget.setWindowFlags(flags)
        if is_floating:
            _apply_windows_taskbar_style(self.dock_widget)
        if was_visible:
            self.dock_widget.show()
        if not is_floating:
            self._restore_docked_width()
        self._update_responsive_ui(force=True)
        self.save_window_state()

    def _restore_docked_width(self):
        if not self.dock_widget or self.dock_widget.isFloating():
            return
        try:
            width = int(self.config.get("docked_width", 460))
        except (TypeError, ValueError):
            width = 460
        width = max(240, min(width, 2000))
        try:
            main_window = self.iface.mainWindow()
            resize_docks = getattr(main_window, "resizeDocks", None)
            if callable(resize_docks):
                resize_docks([self.dock_widget], [width], Qt.Horizontal)
        except Exception as exc:
            log_ignored("main.py:_restore_docked_width", exc)

    def on_dock_resized(self):
        self._update_responsive_ui()

    def _compact_status_text(self):
        err_cnt = len(self.broken_modules)
        base = tr(f"{len(self.loaded_addons)} 模块", f"{len(self.loaded_addons)} mods")
        if err_cnt:
            base += f" ⚠{err_cnt}"
        return base

    def _update_sidebar_button_label(self):
        if self.btn_sidebar is None:
            return
        shown = bool(self.config.get("show_left_sidebar", True))
        if self._compact_ui:
            label = tr("◀" if shown else "▶", "◀" if shown else "▶")
        else:
            label = tr(
                "◀ 收起左侧书签" if shown else "▶ 展开左侧书签",
                "◀ Hide Bookmarks" if shown else "▶ Show Bookmarks",
            )
        self.btn_sidebar.setText(label)
        self.btn_sidebar.setToolTip(
            tr("隐藏/显示左侧分类书签栏", "Show/hide the left category bookmarks")
        )

    def _update_responsive_ui(self, force=False):
        if self.dock_widget is None:
            return
        try:
            width = int(self.dock_widget.width())
            is_floating = bool(self.dock_widget.isFloating())
        except RuntimeError:
            return
        compact = (not is_floating) or width < 640
        if not force and compact == self._compact_ui:
            return
        self._compact_ui = compact
        self._apply_responsive_labels(compact)

    def _apply_responsive_labels(self, compact):
        compact = bool(compact)
        self._compact_ui = compact
        if self.btn_reload is not None:
            self.btn_reload.setText(
                tr("🔄", "🔄") if compact else tr("🔄 重新扫描加载", "🔄 Rescan & Reload")
            )
            self.btn_reload.setToolTip(
                tr("重新扫描并加载 addons/ 目录中的模块", "Rescan and reload modules in addons/")
            )
        if self.btn_manage is not None:
            self.btn_manage.setText(
                tr("⚙️", "⚙️") if compact else tr("⚙️ 模块与分类管理", "⚙️ Module Manager")
            )
            self.btn_manage.setToolTip(
                tr("模块与分类管理：启用、禁用、排序和配置导入导出", "Module & Category Manager: enable, order, config import/export")
            )
        if self.btn_shortcuts is not None:
            self.btn_shortcuts.setText(
                tr("⌨️", "⌨️") if compact else tr("⌨️ 快捷键设置", "⌨️ Shortcuts")
            )
            self.btn_shortcuts.setToolTip(
                tr("查看并自定义所有模块的快捷键，检测与 QGIS 的冲突", "View and rebind module shortcuts, detect QGIS conflicts")
            )
        if self.lang_combo is not None:
            self.lang_combo.blockSignals(True)
            self.lang_combo.setItemText(0, "EN" if compact else "🌐 English")
            self.lang_combo.setItemText(1, "中文" if compact else "🌐 中文")
            self.lang_combo.blockSignals(False)
            if current_language() == LANG_ZH:
                self.lang_combo.setToolTip(
                    tr("当前界面语言：中文\n点击切换为英文", "Current UI language: Chinese\nClick to switch to English")
                )
            else:
                self.lang_combo.setToolTip(
                    tr("当前界面语言：英文\n点击切换为中文", "Current UI language: English\nClick to switch to Chinese")
                )
        if self.lbl_status is not None:
            self.lbl_status.setText(self._compact_status_text() if compact else self._status_text())
            self.lbl_status.setToolTip(self._status_text())
            self.lbl_status.setVisible(not compact)
        if self.lbl_nav is not None:
            self.lbl_nav.setText(tr("🧭 当前视图:", "🧭 View:"))
            self.lbl_nav.setVisible(not compact)
        if self.ws_combo is not None:
            self.ws_combo.setMinimumWidth(70 if compact else 115)
            self.ws_combo.setMinimumContentsLength(5 if compact else 10)
        if self.sidebar_frame is not None:
            self.sidebar_frame.setFixedWidth(150 if compact else 182)
        self._update_sidebar_button_label()
        if self.context_bar is not None:
            self.context_bar.set_compact(compact)
        self._apply_palette_shortcut()
        try:
            container = self.dock_widget.widget() if self.dock_widget is not None else None
            if container is not None and container.layout() is not None:
                container.layout().invalidate()
                container.layout().activate()
            if self.dock_widget is not None:
                self.dock_widget.updateGeometry()
        except Exception as exc:
            log_ignored("main.py:_apply_responsive_labels:layout", exc)

    def toggle_window(self):
        if not self.dock_widget:
            self.build_ui()
            is_floating = bool(self.config.get("is_floating", True))
            dock_area = Qt.DockWidgetArea(int(self.config.get("dock_area", int(Qt.RightDockWidgetArea))))

            self.dock_widget.blockSignals(True)
            self.iface.addDockWidget(dock_area, self.dock_widget)
            self.dock_widget.setFloating(is_floating)
            if is_floating:
                self.dock_widget.setWindowFlags(
                    Qt.Window | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint | Qt.WindowCloseButtonHint
                )
                _apply_windows_taskbar_style(self.dock_widget)
            geom = self.config.get("window_geometry")
            if isinstance(geom, list) and len(geom) == 4 and is_floating:
                self.dock_widget.setGeometry(int(geom[0]), int(geom[1]), int(geom[2]), int(geom[3]))
            self.dock_widget.blockSignals(False)
            self.dock_widget.topLevelChanged.connect(self._on_floating_changed)
            self.dock_widget.show()
            self.dock_widget.raise_()
            self.dock_widget.activateWindow()
            if not is_floating:
                QTimer.singleShot(0, self._restore_docked_width)
            self._update_responsive_ui(force=True)
            return

        if self.dock_widget.isMinimized():
            self.dock_widget.showNormal()
            self.dock_widget.raise_()
            self.dock_widget.activateWindow()
        elif self.dock_widget.isVisible():
            self.save_window_state()
            self.dock_widget.hide()
        else:
            if self.dock_widget.isFloating():
                _apply_windows_taskbar_style(self.dock_widget)
            self.dock_widget.show()
            self.dock_widget.raise_()
            self.dock_widget.activateWindow()
        self._update_responsive_ui(force=True)

    def build_ui(self):
        self.dock_widget = StatefulDockWidget(self, self._dock_title(), self.iface.mainWindow())
        self.dock_widget.setAllowedAreas(Qt.AllDockWidgetAreas)
        self.dock_widget.setWindowIcon(self._plugin_icon())

        main_container = QWidget()
        main_layout = QVBoxLayout(main_container)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(5)

        row1 = QHBoxLayout()
        row1.setSpacing(6)
        self.btn_reload = QPushButton(tr("🔄 重新扫描加载", "🔄 Rescan & Reload"))
        self.btn_reload.setStyleSheet("padding: 4px 10px; font-weight: bold;")
        self.btn_reload.clicked.connect(self.rescan_all)

        self.btn_manage = QPushButton(tr("⚙️ 模块与分类管理", "⚙️ Module Manager"))
        self.btn_manage.setStyleSheet("padding: 4px 10px; font-weight: bold; color: #1565C0;")
        self.btn_manage.clicked.connect(self.open_module_manager)

        self.btn_shortcuts = QPushButton(tr("⌨️ 快捷键设置", "⌨️ Shortcuts"))
        self.btn_shortcuts.setStyleSheet("padding: 4px 10px; font-weight: bold; color: #6A1B9A;")
        self.btn_shortcuts.setToolTip(
            tr("查看并自定义所有模块的快捷键，检测与 QGIS 的冲突", "View and rebind module shortcuts, detect QGIS conflicts")
        )
        self.btn_shortcuts.clicked.connect(self.open_shortcut_settings)

        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["🌐 English", "🌐 中文"])
        self.lang_combo.setCurrentIndex(1 if current_language() == LANG_ZH else 0)
        self.lang_combo.setMinimumWidth(0)
        self.lang_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.lang_combo.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        self.lang_combo.setToolTip(tr("切换界面语言", "Switch interface language"))
        self.lang_combo.activated.connect(self.on_language_changed)

        self.lbl_status = QLabel(self._status_text())
        self.lbl_status.setStyleSheet("color: #555; font-size: 12px;")

        row1.addWidget(self.btn_reload)
        row1.addWidget(self.btn_manage)
        row1.addWidget(self.btn_shortcuts)
        row1.addStretch()
        row1.addWidget(self.lbl_status)
        row1.addWidget(self.lang_combo)
        main_layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(6)
        shown = self.config.get("show_left_sidebar", True)
        self.btn_sidebar = QPushButton(
            tr("◀ 收起左侧书签" if shown else "▶ 展开左侧书签", "◀ Hide Bookmarks" if shown else "▶ Show Bookmarks")
        )
        self.btn_sidebar.setStyleSheet("padding: 4px 10px; font-weight: bold; color: #2E7D32;")
        self.btn_sidebar.clicked.connect(self.toggle_left_sidebar)

        self.lbl_nav = QLabel(tr("🧭 当前视图:", "🧭 View:"))
        self.lbl_nav.setStyleSheet("font-weight: bold; color: #333;")

        # 成熟软件做法：收起时固定按比例紧凑显示，不被超长分类名撑宽；点开下拉列表时自动加宽显示全称
        self.ws_combo = QComboBox()
        self.ws_combo.setMinimumWidth(115)
        self.ws_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.ws_combo.setMinimumContentsLength(10)
        self.ws_combo.view().setTextElideMode(Qt.ElideNone)
        self.ws_combo.setStyleSheet("padding: 3px 6px; font-weight: bold;")
        self.ws_combo.currentIndexChanged.connect(self.on_top_combo_switched)

        # 顶部搜索已合并进命令面板；这里只保留一个可点击入口。
        self.btn_search = QPushButton()
        self.btn_search.setCursor(Qt.PointingHandCursor)
        self.btn_search.setMinimumWidth(0)
        self.btn_search.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.btn_search.setStyleSheet(
            "QPushButton { text-align:left; padding:4px 8px; border:1px solid #CBD5E1;"
            " border-radius:4px; background:#FFFFFF; color:#475569; }"
            "QPushButton:hover { background:#EFF6FF; border-color:#93C5FD; color:#1D4ED8; }"
            "QPushButton:pressed { background:#DBEAFE; }"
        )
        self.btn_search.clicked.connect(self.open_command_palette)
        self._apply_palette_shortcut()

        row2.addWidget(self.btn_sidebar)
        row2.addWidget(self.lbl_nav)
        row2.addWidget(self.ws_combo, 1)
        row2.addWidget(self.btn_search, 0)
        main_layout.addLayout(row2)

        self.context_bar = ContextBar(main_container)
        self.context_bar.setVisible(bool(self.config.get("show_context_bar", True)))
        main_layout.addWidget(self.context_bar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(6)

        self.sidebar_frame = QFrame()
        self.sidebar_frame.setFixedWidth(182)
        self.sidebar_frame.setStyleSheet(
            "QFrame { background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 5px; }")
        sb_layout = QVBoxLayout(self.sidebar_frame)
        sb_layout.setContentsMargins(4, 6, 4, 6)
        sb_layout.setSpacing(4)

        self.sb_title = QLabel(tr("📑 分类书签", "📑 Category Bookmarks"))
        self.sb_title.setStyleSheet(
            "font-weight: bold; color: #1E293B; font-size: 12px; border: none; padding: 2px 4px;")
        sb_layout.addWidget(self.sb_title)

        self.sidebar_list = DropSidebarList(self)
        self.sidebar_list.setStyleSheet(
            "QListWidget { background: transparent; border: none; font-size: 12px; }"
            "QListWidget::item { padding: 7px 6px; border-radius: 4px; margin-bottom: 2px; color: #334155; }"
            "QListWidget::item:selected { background: #1976D2; color: white; font-weight: bold; }"
            "QListWidget::item:hover:!selected { background: #E2E8F0; }"
        )
        self.sidebar_list.currentRowChanged.connect(self.on_sidebar_row_changed)
        sb_layout.addWidget(self.sidebar_list, 1)

        self.btn_quick_folder = QPushButton(tr("➕ 新建分类文件夹", "➕ New Folder"))
        self.btn_quick_folder.setStyleSheet(
            "QPushButton { background: #E2E8F0; color: #1E293B; font-weight: bold; padding: 5px; border-radius: 4px; border: none; }"
            "QPushButton:hover { background: #CBD5E1; }"
        )
        self.btn_quick_folder.clicked.connect(lambda: self.prompt_create_category_folder())
        sb_layout.addWidget(self.btn_quick_folder)
        self.sidebar_frame.setVisible(shown)

        self.tabs = QTabWidget()
        self.tabs.setMinimumWidth(0)
        self.tabs.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.custom_tab_bar = DraggableTabBar(self, self.tabs)
        self.tabs.setTabBar(self.custom_tab_bar)
        self.tabs.setMovable(True)
        self.tabs.setTabPosition(QTabWidget.North)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.currentChanged.connect(self.on_current_tab_changed)

        body.addWidget(self.sidebar_frame)
        body.addWidget(self.tabs, 1)
        main_layout.addLayout(body, 1)

        self.task_bar = TaskBar(self, main_container)
        main_layout.addWidget(self.task_bar)

        self.dock_widget.setWidget(main_container)
        # 兼顾小屏幕显示器：保持紧凑友好的初始宽高
        self.dock_widget.resize(700 if shown else 520, 660)
        self._reload_all()
        self._context_timer = QTimer(self.dock_widget)
        self._context_timer.setSingleShot(True)
        self._context_timer.setInterval(120)
        self._context_timer.timeout.connect(self.refresh_context_suggestions)
        self._connect_layer_signals()
        self.refresh_context_suggestions()
        self._update_responsive_ui(force=True)
        if self.task_bar is not None:
            self.task_bar.refresh()
            self.task_bar.refresh_autosave()

    def move_module_file(self, rel_id, target_folder):
        """移动模块文件至指定分类目录，并同步更新配置中的路径引用。"""
        if rel_id.endswith(STUDIO_FILE) and target_folder != "":
            QMessageBox.information(
                self.dock_widget,
                tr("提示", "Notice"),
                tr("99_module_studio 模块工坊需保留在根目录。", "99_module_studio must remain in the root directory."),
            )
            return None

        old_abs = os.path.join(self.addons_dir, rel_id)
        if not os.path.exists(old_abs):
            return None

        fname = os.path.basename(rel_id)
        if target_folder:
            target_dir = os.path.join(self.addons_dir, target_folder)
            os.makedirs(target_dir, exist_ok=True)
            new_abs = os.path.join(target_dir, fname)
            new_rel_id = f"{target_folder}/{fname}"
        else:
            new_abs = os.path.join(self.addons_dir, fname)
            new_rel_id = fname

        if os.path.abspath(old_abs) == os.path.abspath(new_abs):
            return new_rel_id

        if os.path.exists(new_abs):
            reply = QMessageBox.question(
                self.dock_widget,
                tr("目标文件已存在", "Target File Exists"),
                tr(
                    f"目标位置已存在同名文件 [{new_rel_id}]，是否覆盖？",
                    f"Target [{new_rel_id}] already exists. Overwrite?",
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return None

        try:
            shutil.move(old_abs, new_abs)
            self._update_config_rel_id(rel_id, new_rel_id)
            self.save_config()
            return new_rel_id
        except Exception as exc:
            QMessageBox.critical(self.dock_widget, tr("移动模块失败", "Failed to Move Module"), str(exc))
            return None

    def prompt_delete_module_file(self, rel_id, parent=None):
        parent_w = parent or self.dock_widget
        if rel_id.endswith(STUDIO_FILE):
            QMessageBox.information(
                parent_w,
                tr("提示", "Notice"),
                tr("99_module_studio 为系统组件，不可删除。", "99_module_studio is a built-in component and cannot be deleted."),
            )
            return False

        abs_path = os.path.join(self.addons_dir, rel_id)
        if not os.path.exists(abs_path):
            return False

        reply = QMessageBox.question(
            parent_w,
            tr("确认删除模块", "Confirm Delete Module"),
            tr(
                f"确定要从磁盘删除模块文件 [{rel_id}] 吗？\n（若仅需隐藏模块，可在管理窗口中取消勾选）",
                f"Are you sure you want to delete [{rel_id}] from disk?\n(To hide it temporarily, uncheck it in Module Manager)",
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return False

        try:
            self.unload_all_addons()
            os.remove(abs_path)
            self.broken_modules.pop(rel_id, None)
            self._update_config_rel_id(rel_id, None)
            self.save_config()
            self._reload_all()
            return True
        except Exception as exc:
            QMessageBox.critical(parent_w, tr("删除失败", "Delete Failed"), str(exc))
            self.load_all_addons()
            return False

    def handle_module_dropped_to_nav(self, rel_id, nav_id):
        if nav_id == "pin:only":
            pinned = self.config.setdefault("pinned_modules", [])
            if rel_id not in pinned:
                pinned.append(rel_id)
                self.save_config()
                self._reload_all()
                self.iface.messageBar().pushMessage(
                    tr("全局常驻", "Global Pin"),
                    tr(f"已将模块设为全局常驻: {os.path.basename(rel_id)}", f"Pinned module globally: {os.path.basename(rel_id)}"),
                    level=Qgis.Info,
                    duration=3,
                )
            return

        if nav_id.startswith("cat:"):
            target_folder = "" if nav_id[4:] == "__root__" else nav_id[4:]
            if self.move_module_file(rel_id, target_folder):
                disp = format_folder_display(target_folder, self.config)
                self.config["active_nav"] = nav_id
                self.save_config()
                self._reload_all()
                self.iface.messageBar().pushMessage(
                    tr("分类已更新", "Category Updated"),
                    tr(f"已移动模块: {os.path.basename(rel_id)} -> {disp}", f"Moved module: {os.path.basename(rel_id)} -> {disp}"),
                    level=Qgis.Info,
                    duration=3,
                )

    def handle_external_py_dropped(self, py_files, nav_id):
        target_folder = ""
        if nav_id.startswith("cat:"):
            cat = nav_id[4:]
            target_folder = "" if cat == "__root__" else cat

        target_dir = os.path.join(self.addons_dir, target_folder) if target_folder else self.addons_dir
        os.makedirs(target_dir, exist_ok=True)

        installed, skipped, ignored_prefix = [], [], []
        for src_path in py_files:
            fname = os.path.basename(src_path)
            if fname.startswith("_"):
                ignored_prefix.append(fname)
                continue
            dst_path = os.path.join(target_dir, fname)
            try:
                if os.path.exists(dst_path) and os.path.abspath(src_path) != os.path.abspath(dst_path):
                    reply = QMessageBox.question(
                        self.dock_widget,
                        tr("文件已存在", "File Exists"),
                        tr(f"模块文件 [{fname}] 已存在，是否覆盖？", f"Module file [{fname}] already exists. Overwrite?"),
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No,
                    )
                    if reply != QMessageBox.Yes:
                        skipped.append(fname)
                        continue
                if os.path.abspath(src_path) != os.path.abspath(dst_path):
                    shutil.copy2(src_path, dst_path)
                installed.append(fname)
            except Exception as exc:
                log_ignored("main.py:handle_external_py_dropped", exc)
                skipped.append(fname)

        if ignored_prefix:
            QMessageBox.warning(
                self.dock_widget,
                tr("部分文件被跳过", "Some Files Skipped"),
                tr(
                    f"以下文件以下划线“_”开头，会被模块扫描器忽略，未导入：\n{', '.join(ignored_prefix)}",
                    f"Files starting with '_' are ignored by the scanner and were not imported:\n{', '.join(ignored_prefix)}",
                ),
            )

        if installed:
            if nav_id.startswith("cat:"):
                self.config["active_nav"] = nav_id
                self.save_config()
            self._reload_all()
            disp = format_folder_display(target_folder, self.config)
            msg = tr(f"已导入模块: {', '.join(installed)} -> {disp}", f"Imported: {', '.join(installed)} -> {disp}")
            if skipped:
                msg += tr(f"（跳过: {', '.join(skipped)}）", f" (Skipped: {', '.join(skipped)})")
            self.iface.messageBar().pushMessage(tr("模块已导入", "Module Imported"), msg, level=Qgis.Success, duration=3)

    def prompt_create_category_folder(self, parent=None):
        parent_w = parent or self.dock_widget
        name, ok = QInputDialog.getText(
            parent_w,
            tr("新建分类文件夹", "New Category Folder"),
            tr("请输入分类名称（支持“中文名 | English Name”双语格式）：", "Enter folder name (supports 'Chinese | English' bilingual format):"),
        )
        if not ok:
            return None

        clean_folder, alias_entry, err = _sanitize_folder_input(name)
        if err:
            QMessageBox.warning(parent_w, tr("名称无效", "Invalid Name"), err)
            return None

        try:
            os.makedirs(os.path.join(self.addons_dir, clean_folder), exist_ok=True)
        except Exception as exc:
            QMessageBox.critical(parent_w, tr("创建失败", "Creation Failed"), str(exc))
            return None

        if alias_entry:
            self.config.setdefault("folder_aliases", {})[clean_folder] = alias_entry
        self.config["active_nav"] = f"cat:{clean_folder}"
        self.save_config()
        self._reload_all()
        return clean_folder

    def prompt_rename_category_folder(self, old_folder):
        if not old_folder:
            return
        cur_alias = self.config.get("folder_aliases", {}).get(old_folder)
        if isinstance(cur_alias, dict):
            default_text = f"{cur_alias.get('zh', old_folder)} | {cur_alias.get('en', old_folder)}"
        elif old_folder in BUILTIN_FOLDER_I18N:
            zh_n, en_n = BUILTIN_FOLDER_I18N[old_folder]
            default_text = f"{zh_n} | {en_n}"
        else:
            default_text = old_folder

        new_text, ok = QInputDialog.getText(
            self.dock_widget,
            tr("重命名分类文件夹", "Rename Category Folder"),
            tr("请输入新名称（支持“中文名 | English Name”双语格式）：", "Enter new name (supports 'Chinese | English' bilingual format):"),
            text=default_text,
        )
        if not ok:
            return

        new_folder, alias_entry, err = _sanitize_folder_input(new_text)
        if err:
            QMessageBox.warning(self.dock_widget, tr("名称无效", "Invalid Name"), err)
            return

        old_dir = os.path.join(self.addons_dir, old_folder)
        new_dir = os.path.join(self.addons_dir, new_folder)

        try:
            if os.path.abspath(old_dir) != os.path.abspath(new_dir):
                if os.path.exists(new_dir):
                    QMessageBox.warning(self.dock_widget, tr("提示", "Notice"), tr("同名文件夹已存在。", "A folder with this name already exists."))
                    return
                os.rename(old_dir, new_dir)

                prefix, new_prefix = f"{old_folder}/", f"{new_folder}/"
                for key in ("pinned_modules", "disabled_modules"):
                    self.config[key] = [
                        (new_prefix + x[len(prefix):] if x.startswith(prefix) else x)
                        for x in self.config.get(key, [])
                    ]
                self.config["custom_orders"] = {
                    (new_prefix + k[len(prefix):] if k.startswith(prefix) else k): v
                    for k, v in self.config.get("custom_orders", {}).items()
                }
                last_rel = self.config.get("last_active_rel_id", "")
                if last_rel.startswith(prefix):
                    self.config["last_active_rel_id"] = new_prefix + last_rel[len(prefix):]
                shortcuts = self.config.get("shortcut_overrides", {})
                if isinstance(shortcuts, dict):
                    remapped_shortcuts = {}
                    for key, value in shortcuts.items():
                        if isinstance(key, str) and key.startswith(prefix):
                            remapped_shortcuts[new_prefix + key[len(prefix):]] = value
                        else:
                            remapped_shortcuts[key] = value
                    self.config["shortcut_overrides"] = remapped_shortcuts
                self._remap_palette_config_ids(prefix, new_prefix)

            aliases = self.config.setdefault("folder_aliases", {})
            aliases.pop(old_folder, None)
            if alias_entry:
                aliases[new_folder] = alias_entry
            if self.config.get("active_nav") == f"cat:{old_folder}":
                self.config["active_nav"] = f"cat:{new_folder}"

            self.save_config()
            self._reload_all()
        except Exception as exc:
            QMessageBox.critical(self.dock_widget, tr("重命名失败", "Rename Failed"), str(exc))

    def prompt_delete_category_folder(self, folder_name):
        if not folder_name:
            return
        folder_dir = os.path.join(self.addons_dir, folder_name)
        if not os.path.isdir(folder_dir):
            return

        py_files = [f for f in os.listdir(folder_dir) if f.endswith(".py") and not f.startswith("_")]
        disp = format_folder_display(folder_name, self.config)
        reply = QMessageBox.question(
            self.dock_widget,
            tr("确认删除分类", "Confirm Delete Category"),
            tr(
                f"确定删除分类文件夹 [{disp}] 吗？\n文件夹内的 {len(py_files)} 个 .py 模块文件将自动移回 addons 根目录。",
                f"Delete category folder [{disp}]?\nAll {len(py_files)} .py module files inside will be moved back to the addons/ root directory.",
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        failed = []
        for fname in py_files:
            if not self.move_module_file(f"{folder_name}/{fname}", ""):
                failed.append(fname)

        if failed:
            QMessageBox.warning(
                self.dock_widget,
                tr("已中止删除分类", "Category Deletion Aborted"),
                tr(
                    f"以下模块未能移回根目录，为防止误删，分类文件夹已保留：\n{', '.join(failed)}",
                    f"The following modules could not be moved to root; folder kept to prevent data loss:\n{', '.join(failed)}",
                ),
            )
            self._reload_all()
            return

        pycache = os.path.join(folder_dir, "__pycache__")
        if os.path.isdir(pycache):
            shutil.rmtree(pycache, ignore_errors=True)
        try:
            os.rmdir(folder_dir)
        except OSError:
            QMessageBox.information(
                self.dock_widget,
                tr("目录非空已保留", "Non-Empty Folder Kept"),
                tr(
                    f"所有模块已移回根目录，但 [{disp}] 内仍有其他文件或子目录，已保留该目录供手动清理。",
                    f"All modules were moved to root, but [{disp}] still contains other files and was kept for manual cleanup.",
                ),
            )
            self._reload_all()
            return

        self.config.get("folder_aliases", {}).pop(folder_name, None)
        if self.config.get("active_nav") == f"cat:{folder_name}":
            self.config["active_nav"] = "all"
        self.save_config()
        self._reload_all()

    def prompt_move_module_to_folder(self, rel_id, parent=None):
        parent_w = parent or self.dock_widget
        root_opt = tr("📂 [移回 addons 根目录]", "📂 [Move to addons/ Root]")
        folders = [root_opt] + self.get_all_subfolders(include_empty=True)

        choice, ok = QInputDialog.getItem(
            parent_w,
            tr("移动至分类文件夹", "Move to Category Folder"),
            tr("请选择目标分类文件夹（或直接输入新文件夹名称）：", "Select target category folder (or type a new folder name):"),
            folders,
            1 if len(folders) > 1 else 0,
            True,
        )
        if not ok or not choice.strip():
            return False

        if choice.strip() == root_opt:
            target = ""
        else:
            target, alias_entry, err = _sanitize_folder_input(choice)
            if err:
                QMessageBox.warning(parent_w, tr("名称无效", "Invalid Name"), err)
                return False
            if alias_entry:
                self.config.setdefault("folder_aliases", {})[target] = alias_entry

        if self.move_module_file(rel_id, target):
            self._reload_all()
            return True
        return False

    def on_sidebar_item_double_clicked(self, item):
        nav_id = item.data(Qt.UserRole) if item else None
        if nav_id and nav_id.startswith("cat:"):
            folder = nav_id[4:]
            if folder and folder != "__root__":
                self.prompt_rename_category_folder(folder)

    def on_sidebar_context_menu(self, pos):
        item = self.sidebar_list.itemAt(pos)
        menu = QMenu(self.sidebar_list)
        menu.addAction(tr("➕ 新建分类文件夹...", "➕ New Category Folder...")).triggered.connect(
            lambda: self.prompt_create_category_folder()
        )

        nav_id = item.data(Qt.UserRole) if item else None
        if nav_id and nav_id.startswith("cat:"):
            folder = nav_id[4:]
            target_folder = "" if folder == "__root__" else folder
            folder_abs = os.path.join(self.addons_dir, target_folder) if target_folder else self.addons_dir

            menu.addSeparator()
            assign_menu = menu.addMenu(tr("☑️ 勾选包含的模块", "☑️ Assign Modules"))
            for info in self.discover_all_addon_classes():
                rel_id = info["rel_id"]
                if rel_id.endswith(STUDIO_FILE):
                    continue
                act = QAction(getattr(info["cls"], "title", info["cls"].__name__), assign_menu)
                act.setCheckable(True)
                act.setChecked(info["category"] == target_folder)
                act.triggered.connect(
                    lambda checked, r=rel_id, t=target_folder: self._reload_all() if self.move_module_file(r, t if checked else "") else None
                )
                assign_menu.addAction(act)

            def _import_here(checked=False, n_id=nav_id):
                files, _ = QFileDialog.getOpenFileNames(
                    self.dock_widget, tr("选择要导入的 .py 模块文件", "Select .py Module Files"), "", "Python Addon Files (*.py)"
                )
                if files:
                    self.handle_external_py_dropped(files, n_id)

            menu.addAction(tr("📥 导入外部 .py 模块至此分类...", "📥 Import .py into Category...")).triggered.connect(_import_here)
            if target_folder:
                menu.addAction(tr("✏️ 重命名分类...", "✏️ Rename Category...")).triggered.connect(
                    lambda: self.prompt_rename_category_folder(target_folder)
                )
            menu.addAction(tr("📂 在文件管理器中打开", "📂 Open in System Explorer")).triggered.connect(
                lambda: open_in_system_explorer(folder_abs)
            )
            if target_folder:
                menu.addSeparator()
                menu.addAction(tr("🗑️ 删除分类 (保留模块文件)...", "🗑️ Delete Category (Keep Module Files)...")).triggered.connect(
                    lambda: self.prompt_delete_category_folder(target_folder)
                )
        else:
            menu.addSeparator()
            menu.addAction(tr("📂 打开 addons 目录", "📂 Open addons/ Directory")).triggered.connect(
                lambda: open_in_system_explorer(self.addons_dir)
            )

        menu.exec_(self.sidebar_list.mapToGlobal(pos))

    def show_module_tab_context_menu(self, rel_id, global_pos):
        menu = QMenu(self.tabs)
        pinned = self.config.setdefault("pinned_modules", [])
        is_pinned = rel_id in pinned

        def _toggle_pin():
            if rel_id in pinned:
                pinned.remove(rel_id)
            else:
                pinned.append(rel_id)
            self.save_config()
            self._reload_all()

        menu.addAction(
            tr("📌 取消全局常驻" if is_pinned else "📌 设为全局常驻", "📌 Unpin from Global" if is_pinned else "📌 Pin Globally")
        ).triggered.connect(_toggle_pin)

        move_menu = menu.addMenu(tr("📁 移动至其他分类", "📁 Move to Category"))
        for folder in [""] + self.get_all_subfolders(include_empty=True):
            act = move_menu.addAction(format_folder_display(folder, self.config))
            act.triggered.connect(
                lambda checked=False, f=folder: self._reload_all() if self.move_module_file(rel_id, f) else None
            )

        menu.addSeparator()
        abs_file = os.path.join(self.addons_dir, rel_id)
        menu.addAction(tr("📂 在文件管理器中定位文件", "📂 Reveal in System Explorer")).triggered.connect(
            lambda: open_in_system_explorer(abs_file, select_file=True)
        )
        if not rel_id.endswith(STUDIO_FILE):
            menu.addSeparator()
            menu.addAction(tr("🗑️ 从磁盘删除该模块 (.py)...", "🗑️ Delete Module (.py) from Disk...")).triggered.connect(
                lambda: self.prompt_delete_module_file(rel_id)
            )
        menu.exec_(global_pos)

    def refresh_navigation_ui(self, discovered=None):
        if self.ws_combo is None or self.sidebar_list is None:
            return

        self.ws_combo.blockSignals(True)
        self.sidebar_list.blockSignals(True)
        self.ws_combo.clear()
        self.sidebar_list.clear()

        discovered = discovered if discovered is not None else self.discover_all_addon_classes()
        disabled_set = set(self.config.get("disabled_modules", []))
        enabled = [d for d in discovered if d["rel_id"] not in disabled_set]

        cat_counts = {}
        for item in enabled:
            cat_counts[item["category"]] = cat_counts.get(item["category"], 0) + 1

        pinned_set = set(self.config.get("pinned_modules", []))
        pinned_cnt = sum(1 for d in enabled if d["rel_id"] in pinned_set or d["rel_id"].endswith(STUDIO_FILE))

        nav_entries = [
            ("all", tr(f"🌟 全部工具 ({len(enabled)})", f"🌟 All Tools ({len(enabled)})")),
            ("pin:only", tr(f"📌 全局常驻 ({pinned_cnt})", f"📌 Pinned Core ({pinned_cnt})")),
        ]
        for folder in self.get_all_subfolders(include_empty=True):
            nav_entries.append((f"cat:{folder}", f"📁 {format_folder_display(folder, self.config)} ({cat_counts.get(folder, 0)})"))
        nav_entries.append((
            "cat:__root__",
            tr(f"📂 根目录未归类 ({cat_counts.get('', 0)})", f"📂 Root Uncategorized ({cat_counts.get('', 0)})"),
        ))

        active_nav = self.config.get("active_nav", "all")
        if not any(nid == active_nav for nid, _ in nav_entries):
            active_nav = "all"
            self.config["active_nav"] = "all"
            self.save_config()

        selected_idx = 0
        fm = self.ws_combo.fontMetrics()
        max_popup_width = 220

        for idx, (nav_id, label) in enumerate(nav_entries):
            self.ws_combo.addItem(label, nav_id)
            # 为下拉项设置悬停提示，收起状态遇到超长文件夹名时鼠标放上去也能看全称
            self.ws_combo.setItemData(idx, label, Qt.ToolTipRole)
            max_popup_width = max(max_popup_width, fm.horizontalAdvance(label) + 48)

            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, nav_id)
            item.setToolTip(tr(
                f"{label}\n支持拖入模块归类，或右键打开管理菜单",
                f"{label}\nDrop module tabs here to categorize, or right-click for options",
            ))
            self.sidebar_list.addItem(item)
            if nav_id == active_nav:
                selected_idx = idx

        # 让下拉弹出面板根据最长文件夹名自动加宽（上限 520px），而收起状态的按钮本体保持紧凑
        self.ws_combo.view().setMinimumWidth(min(max_popup_width, 520))

        if nav_entries:
            self.ws_combo.setCurrentIndex(selected_idx)
            self.sidebar_list.setCurrentRow(selected_idx)
            self.ws_combo.setToolTip(nav_entries[selected_idx][1])

        self.ws_combo.blockSignals(False)
        self.sidebar_list.blockSignals(False)

    def on_top_combo_switched(self, idx):
        nav_id = self.ws_combo.itemData(idx) if (self.ws_combo and idx >= 0) else None
        if nav_id:
            self._activate_nav(nav_id, sync_sidebar=True, sync_combo=False)

    def on_sidebar_row_changed(self, row):
        item = self.sidebar_list.item(row) if (self.sidebar_list and row >= 0) else None
        nav_id = item.data(Qt.UserRole) if item else None
        if nav_id:
            self._activate_nav(nav_id, sync_sidebar=False, sync_combo=True)

    def _activate_nav(self, nav_id, sync_sidebar=True, sync_combo=True):
        self.config["active_nav"] = nav_id
        self.save_config()

        if sync_combo and self.ws_combo is not None:
            self.ws_combo.blockSignals(True)
            for i in range(self.ws_combo.count()):
                if self.ws_combo.itemData(i) == nav_id:
                    self.ws_combo.setCurrentIndex(i)
                    break
            self.ws_combo.blockSignals(False)

        if sync_sidebar and self.sidebar_list is not None:
            self.sidebar_list.blockSignals(True)
            for i in range(self.sidebar_list.count()):
                if self.sidebar_list.item(i).data(Qt.UserRole) == nav_id:
                    self.sidebar_list.setCurrentRow(i)
                    break
            self.sidebar_list.blockSignals(False)

        self.load_all_addons()

    def toggle_left_sidebar(self):
        new_val = not self.config.get("show_left_sidebar", True)
        self.config["show_left_sidebar"] = new_val
        self.save_config()
        if self.sidebar_frame is not None:
            self.sidebar_frame.setVisible(new_val)
        self._update_sidebar_button_label()

    # ------------------------------------------------------------------
    # Global command palette / module activation
    # ------------------------------------------------------------------
    def _ensure_dock_visible(self):
        if self.dock_widget is None or not self.dock_widget.isVisible() or self.dock_widget.isMinimized():
            self.toggle_window()

    def activate_module_by_rel_id(self, rel_id, target_layer=None):
        """Show the dock, switch to a module, and optionally hand over a layer."""
        if not rel_id:
            return None
        self._ensure_dock_visible()
        if self.tabs is None:
            return None
        disabled = set(self.config.get("disabled_modules", []))
        if rel_id in disabled:
            self.iface.messageBar().pushMessage(
                tr("模块已禁用", "Module Disabled"),
                tr(f"{rel_id} 在模块管理器中处于禁用状态。", f"{rel_id} is disabled in Module Manager."),
                level=Qgis.Warning,
                duration=3,
            )
            return None
        if rel_id not in self.loaded_rel_ids:
            self._activate_nav("all", sync_sidebar=True, sync_combo=True)
        if rel_id not in self.loaded_rel_ids:
            return None
        idx = self.loaded_rel_ids.index(rel_id)
        self.tabs.setCurrentIndex(idx)
        addon = self.loaded_addons[idx]
        if target_layer is not None:
            setter = getattr(addon, "set_target_layer", None)
            if callable(setter):
                try:
                    setter(target_layer)
                except Exception as exc:
                    log_ignored(f"main.py:set_target_layer:{rel_id}", exc)
        return addon

    def open_command_palette(self, *_args):
        existing = self._command_palette
        if existing is not None:
            try:
                if existing.isVisible():
                    existing.close()
                    return
                existing.deleteLater()
            except RuntimeError:
                pass
            self._command_palette = None
        anchor = self.dock_widget if (self.dock_widget is not None and self.dock_widget.isVisible()) else self.iface.mainWindow()
        dialog = CommandPaletteDialog(self, anchor)
        self._command_palette = dialog
        dialog.finished.connect(lambda _result=0, d=dialog: self._on_command_palette_finished(d))
        try:
            if self.dock_widget is not None and self.dock_widget.isVisible():
                origin = self.dock_widget.mapToGlobal(QPoint(0, 0))
                area_w, area_h = self.dock_widget.width(), self.dock_widget.height()
            else:
                origin = anchor.mapToGlobal(QPoint(0, 0))
                area_w, area_h = anchor.width(), anchor.height()
            x = origin.x() + max(0, (area_w - dialog.width()) // 2)
            y = origin.y() + max(40, (area_h - dialog.height()) // 2)
            dialog.move(x, y)
        except Exception as exc:
            log_ignored("main.py:open_command_palette:position", exc)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _on_command_palette_finished(self, dialog):
        if self._command_palette is dialog:
            self._command_palette = None
        dialog.deleteLater()

    def _palette_config(self):
        palette_cfg = self.config.get("command_palette")
        if not isinstance(palette_cfg, dict):
            palette_cfg = {}
        pinned = palette_cfg.get("pinned")
        recent = palette_cfg.get("recent")
        counts = palette_cfg.get("counts")
        palette_cfg = {
            "pinned": [x for x in pinned if isinstance(x, str)] if isinstance(pinned, list) else [],
            "recent": [x for x in recent if isinstance(x, str)] if isinstance(recent, list) else [],
            "counts": dict(counts) if isinstance(counts, dict) else {},
        }
        self.config["command_palette"] = palette_cfg
        return palette_cfg

    def record_command_usage(self, cmd_id):
        if not cmd_id:
            return
        palette_cfg = self._palette_config()
        recent = [x for x in palette_cfg["recent"] if x != cmd_id]
        recent.insert(0, cmd_id)
        palette_cfg["recent"] = recent[:20]
        try:
            count = int(palette_cfg["counts"].get(cmd_id, 0) or 0)
        except (TypeError, ValueError):
            count = 0
        palette_cfg["counts"][cmd_id] = count + 1
        self.save_config()

    def toggle_command_pin(self, cmd_id):
        if not cmd_id:
            return
        palette_cfg = self._palette_config()
        if cmd_id in palette_cfg["pinned"]:
            palette_cfg["pinned"].remove(cmd_id)
        else:
            palette_cfg["pinned"].append(cmd_id)
        self.save_config()

    def collect_all_commands(self):
        cmds = [
            {
                "id": "sys:reload",
                "title": tr("重新扫描并加载模块", "Rescan & Reload Modules"),
                "subtitle": tr("内置动作", "Built-in"),
                "keywords": ["刷新", "重载", "扫描", "reload", "rescan"],
                "icon": "🔄",
                "priority": 10,
                "kind": "system",
                "callback": self.rescan_all,
            },
            {
                "id": "sys:manager",
                "title": tr("模块与分类管理", "Module & Category Manager"),
                "subtitle": tr("设置 / 启用禁用 / 排序", "Settings / Enable / Order"),
                "keywords": ["管理", "模块", "分类", "配置", "manager"],
                "icon": "⚙️",
                "priority": 12,
                "kind": "system",
                "callback": self.open_module_manager,
            },
            {
                "id": "sys:shortcuts",
                "title": tr("快捷键设置与冲突检测", "Shortcut Settings & Conflicts"),
                "subtitle": tr("设置 / 检测与 QGIS 冲突", "Settings / Conflict Check"),
                "keywords": ["快捷键", "冲突", "shortcut", "conflict"],
                "icon": "⌨️",
                "priority": 14,
                "kind": "system",
                "callback": self.open_shortcut_settings,
            },
            {
                "id": "sys:tasks",
                "title": tr("任务与操作日志", "Task & Operation Log"),
                "subtitle": tr("进度 / 结果 / 输出目录", "Progress / Results / Output"),
                "keywords": ["任务", "日志", "进度", "输出", "tasks", "log"],
                "icon": "📋",
                "priority": 16,
                "kind": "system",
                "callback": self.open_task_log,
            },
            {
                "id": "sys:sidebar",
                "title": tr("切换左侧分类书签栏", "Toggle Left Category Sidebar"),
                "subtitle": tr("视图", "View"),
                "keywords": ["书签", "侧边栏", "收起", "展开", "sidebar"],
                "icon": "📑",
                "priority": 20,
                "kind": "system",
                "callback": self.toggle_left_sidebar,
            },
            {
                "id": "sys:context_bar",
                "title": tr("显示/隐藏当前图层建议", "Show/Hide Layer Suggestions"),
                "subtitle": tr("视图", "View"),
                "keywords": ["图层", "建议", "上下文", "context", "layer"],
                "icon": "💡",
                "priority": 22,
                "kind": "system",
                "callback": self.toggle_context_bar,
            },
            {
                "id": "sys:toggle_window",
                "title": tr("显示/隐藏 Pro Toolbox 工具箱", "Show/Hide Pro Toolbox"),
                "subtitle": tr("视图", "View"),
                "keywords": ["工具箱", "显示", "隐藏", "toggle", "dock"],
                "icon": "🛠️",
                "priority": 24,
                "kind": "system",
                "callback": self.toggle_window,
            },
        ]

        disabled = set(self.config.get("disabled_modules", []))
        aliases = self.config.get("command_aliases")
        if not isinstance(aliases, dict):
            aliases = {}
        for info in self._get_discovered():
            rel_id = info["rel_id"]
            if rel_id in disabled:
                continue
            cls = info["cls"]
            title = str(getattr(cls, "title", cls.__name__))
            cat = format_folder_display(info["category"], self.config)
            base = os.path.basename(rel_id)
            keywords = [title, base, rel_id, cat] + get_default_module_keywords(rel_id)
            extra = aliases.get(rel_id) or aliases.get(base) or []
            if isinstance(extra, str):
                keywords.append(extra)
            elif isinstance(extra, (list, tuple)):
                keywords.extend(str(x) for x in extra if x)
            cmds.append({
                "id": f"mod:{rel_id}",
                "title": title,
                "subtitle": f"{cat} · {rel_id}",
                "keywords": keywords,
                "icon": "🧩",
                "priority": 30,
                "kind": "module",
                "callback": lambda r=rel_id: self.activate_module_by_rel_id(r),
            })

        for addon, rel_id in zip(self.loaded_addons, self.loaded_rel_ids):
            mod_title = str(getattr(addon, "title", rel_id))
            fn = getattr(addon, "get_commands", None)
            if not callable(fn):
                continue
            try:
                addon_cmds = fn() or []
            except Exception as exc:
                log_ignored(f"main.py:get_commands:{rel_id}", exc)
                addon_cmds = []
            for ac in addon_cmds:
                if not isinstance(ac, dict) or not ac.get("title"):
                    continue
                ac_id = ac.get("id") or ac["title"]
                handler = ac.get("callback")
                raw_keywords = ac.get("keywords") or []
                if isinstance(raw_keywords, str):
                    extra_keywords = [raw_keywords]
                else:
                    extra_keywords = [str(x) for x in raw_keywords if x]
                keywords = extra_keywords + [mod_title, rel_id, os.path.basename(rel_id)]

                def _run(r=rel_id, h=handler):
                    self.activate_module_by_rel_id(r)
                    if callable(h):
                        h()

                cmds.append({
                    "id": f"act:{rel_id}:{ac_id}",
                    "title": str(ac["title"]),
                    "subtitle": str(ac.get("subtitle") or mod_title),
                    "keywords": keywords,
                    "icon": ac.get("icon", "⚡"),
                    "priority": 25,
                    "kind": "action",
                    "callback": _run,
                })

        cmds.extend(collect_locate_commands(self))
        return cmds

    # ------------------------------------------------------------------
    # Current-layer context suggestions
    # ------------------------------------------------------------------
    def _active_layer(self):
        try:
            return self.iface.activeLayer()
        except Exception:
            return None

    def _connect_layer_signals(self):
        try:
            self.iface.currentLayerChanged.connect(self._on_active_layer_changed)
        except Exception as exc:
            log_ignored("main.py:_connect_layer_signals", exc)
        self._watch_vector_selection(self._active_layer())

    def _disconnect_layer_signals(self):
        try:
            self.iface.currentLayerChanged.disconnect(self._on_active_layer_changed)
        except Exception as exc:
            log_ignored("main.py:_disconnect_layer_signals", exc)
        self._unwatch_vector_selection()

    def _unwatch_vector_selection(self):
        layer = self._watched_vector_layer
        if layer is not None:
            try:
                layer.selectionChanged.disconnect(self._on_selection_changed)
            except Exception as exc:
                log_ignored("main.py:_unwatch_vector_selection", exc)
            self._watched_vector_layer = None

    def _watch_vector_selection(self, layer):
        self._unwatch_vector_selection()
        if layer is None:
            return
        try:
            if layer.type() == QgsMapLayer.VectorLayer:
                layer.selectionChanged.connect(self._on_selection_changed)
                self._watched_vector_layer = layer
        except Exception as exc:
            log_ignored("main.py:_watch_vector_selection", exc)

    def _schedule_context_refresh(self):
        if self._context_timer is not None:
            self._context_timer.start()
        else:
            self.refresh_context_suggestions()

    def _on_selection_changed(self, *_args):
        self._schedule_context_refresh()

    def _on_active_layer_changed(self, layer):
        self._watch_vector_selection(layer)
        self._schedule_context_refresh()

    def _find_rel_id_by_basename(self, basenames):
        disabled = set(self.config.get("disabled_modules", []))
        return find_module_rel_id(self._get_discovered(), basenames, disabled=disabled)

    def _apply_context_bar_visibility(self):
        if self.context_bar is None:
            return
        shown = bool(self.config.get("show_context_bar", True))
        self.context_bar.setVisible(shown)
        if shown:
            self.refresh_context_suggestions()

    def toggle_context_bar(self):
        self.config["show_context_bar"] = not bool(self.config.get("show_context_bar", True))
        self.save_config()
        self._apply_context_bar_visibility()

    def refresh_context_suggestions(self, *_args):
        if self.context_bar is None:
            return
        layer = self._active_layer()
        try:
            kind = detect_layer_kind(layer)
        except Exception as exc:
            log_ignored("main.py:refresh_context_suggestions:kind", exc)
            kind = "none"
        suggestions = []
        seen = set()

        def add(title, callback, dedupe_key=None):
            title = str(title or "")
            if not title or len(suggestions) >= 6:
                return
            key = dedupe_key if dedupe_key is not None else ("title", title)
            if key in seen:
                return
            seen.add(key)
            suggestions.append({"title": title, "callback": callback})

        if kind == "none" or layer is None:
            label = tr("💡 未选中图层", "💡 No active layer")
            add(tr("➕ 添加数据", "➕ Add Data"), self._open_data_source_manager, dedupe_key="add_data")
        else:
            lname = ""
            try:
                lname = layer.name()
            except Exception:
                lname = ""
            selected_count = 0
            try:
                selected_count = int(layer.selectedFeatureCount())
            except Exception:
                selected_count = 0
            labels = {
                "raster": tr(f"💡 栅格：{lname}", f"💡 Raster: {lname}"),
                "vector": tr(f"💡 矢量：{lname}", f"💡 Vector: {lname}"),
                "vector_selected": tr(
                    f"💡 矢量：{lname}（已选 {selected_count} 个要素）",
                    f"💡 Vector: {lname} ({selected_count} selected)",
                ),
                "table": tr(f"💡 属性表：{lname}", f"💡 Table: {lname}"),
                "table_selected": tr(
                    f"💡 属性表：{lname}（已选 {selected_count} 行）",
                    f"💡 Table: {lname} ({selected_count} selected)",
                ),
            }
            label = labels.get(kind, tr(f"💡 当前图层：{lname}", f"💡 Active layer: {lname}"))

            covered_modules = set()
            for addon, rel_id in zip(self.loaded_addons, self.loaded_rel_ids):
                fn = getattr(addon, "get_context_actions", None)
                if callable(fn):
                    try:
                        actions = fn(layer) or []
                    except Exception as exc:
                        log_ignored(f"main.py:get_context_actions:{rel_id}", exc)
                        actions = []
                    useful = [a for a in actions if isinstance(a, dict) and a.get("title")]
                    if useful:
                        covered_modules.add(rel_id)
                    for act in useful[:3]:
                        callback = act.get("callback")
                        if not callable(callback):
                            callback = lambda r=rel_id, l=layer: self.activate_module_by_rel_id(r, l)
                        add(act["title"], callback, dedupe_key=("ctx", rel_id, str(act["title"])))
                sup = getattr(addon, "supported_layer_types", None) or []
                if isinstance(sup, str):
                    sup = [sup]
                if kind in sup or "any" in sup:
                    add(
                        str(getattr(addon, "title", rel_id)),
                        lambda r=rel_id, l=layer: self.activate_module_by_rel_id(r, l),
                        dedupe_key=("module", rel_id),
                    )
            for rule in DEFAULT_CONTEXT_RULES.get(kind, []):
                rel_id = self._find_rel_id_by_basename(rule.get("basenames", ()))
                if not rel_id or rel_id in covered_modules:
                    continue
                zh_title, en_title = rule["title"]
                add(
                    tr(zh_title, en_title),
                    lambda r=rel_id, l=layer: self.activate_module_by_rel_id(r, l),
                    dedupe_key=("module", rel_id),
                )
        self.context_bar.update_suggestions(label, suggestions)

    def _open_data_source_manager(self):
        opener = getattr(self.iface, "openDataSourceManagerPage", None)
        if callable(opener):
            try:
                opener()
                return
            except Exception as exc:
                log_ignored("main.py:_open_data_source_manager:page", exc)
        try:
            action = self.iface.mainWindow().findChild(QAction, "mActionDataSourceManager")
            if action is not None:
                action.trigger()
                return
        except Exception as exc:
            log_ignored("main.py:_open_data_source_manager:action", exc)
        try:
            self.iface.messageBar().pushMessage(
                tr("提示", "Notice"),
                tr(
                    "请通过菜单 图层 → 添加图层 打开数据源管理器。",
                    "Use Layer → Add Layer to open the Data Source Manager.",
                ),
                level=Qgis.Info,
                duration=4,
            )
        except Exception as exc:
            log_ignored("main.py:_open_data_source_manager:message", exc)

    def _get_discovered(self):
        if self._discovered_cache is None:
            self.discover_all_addon_classes()
        return self._discovered_cache or []

    def rescan_all(self):
        self._ensure_default_subfolders()
        self._reload_all()

    def open_module_manager(self):
        ModuleManagerDialog(self).exec_()

    def open_shortcut_settings(self):
        ShortcutSettingsDialog(self).exec_()

    def open_task_log(self):
        if self.task_center is None:
            return
        TaskLogDialog(self, self.dock_widget or self.iface.mainWindow()).exec_()

    def unload_all_addons(self):
        for addon in self.loaded_addons:
            try:
                addon.unload()
            except Exception as exc:
                log_ignored(f"main.py:unload:{getattr(addon, 'title', addon)}", exc)
            try:
                addon.clear_shortcuts()
            except Exception as exc:
                log_ignored(f"main.py:clear_shortcuts:{getattr(addon, 'title', addon)}", exc)
        self.loaded_addons.clear()
        self.loaded_rel_ids.clear()
        if self.tabs is not None:
            self.tabs.blockSignals(True)
            while self.tabs.count():
                widget = self.tabs.widget(0)
                self.tabs.removeTab(0)
                if widget is not None:
                    widget.deleteLater()
            self.tabs.blockSignals(False)

    def discover_all_addon_classes(self):
        i18n_mod, base_mod = _ensure_core_modules()
        tr_fn = i18n_mod.tr
        base_cls = base_mod.BaseAddon

        self.broken_modules.clear()
        os.makedirs(self.addons_dir, exist_ok=True)
        py_files = []
        for entry in sorted(os.listdir(self.addons_dir)):
            full_path = os.path.join(self.addons_dir, entry)
            if os.path.isfile(full_path):
                if entry.endswith(".py") and not entry.startswith("_"):
                    py_files.append(("", full_path, entry))
            elif os.path.isdir(full_path) and not entry.startswith(("_", ".")):
                for sub in sorted(os.listdir(full_path)):
                    if sub.endswith(".py") and not sub.startswith("_"):
                        py_files.append((entry, os.path.join(full_path, sub), f"{entry}/{sub}"))

        discovered = []
        for category, filepath, rel_id in py_files:
            safe_id = rel_id[:-3].replace("/", "_").replace("\\", "_")
            mod_name = f"qgis_pro_addon_{safe_id}"
            try:
                spec = importlib.util.spec_from_file_location(mod_name, filepath)
                if spec is None or spec.loader is None:
                    continue
                module = importlib.util.module_from_spec(spec)
                module.tr = tr_fn
                module.BaseAddon = base_cls
                module.current_language = i18n_mod.current_language
                module.language_label = i18n_mod.language_label
                module.set_language = i18n_mod.set_language
                spec.loader.exec_module(module)

                for _, obj in inspect.getmembers(module, inspect.isclass):
                    if getattr(obj, "_is_pro_addon", False) and obj is not base_cls and obj.__name__ != "BaseAddon":
                        discovered.append({
                            "cls": obj,
                            "category": category,
                            "filepath": filepath,
                            "rel_id": rel_id,
                            "default_order": getattr(obj, "order", 99),
                        })
            except Exception as exc:
                self.broken_modules[rel_id] = traceback.format_exc()
                self.iface.messageBar().pushMessage(
                    tr_fn("模块读取失败 (可在管理器查看详情)", "Failed to read addon (See Manager for details)"),
                    f"{rel_id}: {exc}",
                    level=Qgis.Warning,
                    duration=5,
                )
        self._discovered_cache = discovered
        return discovered

    def load_all_addons(self, discovered=None):
        if self.tabs is None:
            return
        target_rel_id = self.config.get("last_active_rel_id", "")
        self.unload_all_addons()
        discovered = list(discovered) if discovered is not None else self.discover_all_addon_classes()
        discovered.sort(key=self._addon_sort_key)
        self._discovered_cache = discovered

        active_nav = self.config.get("active_nav", "all")
        pinned_set = set(self.config.get("pinned_modules", []))
        disabled_set = set(self.config.get("disabled_modules", []))
        enabled = [d for d in discovered if d["rel_id"] not in disabled_set]

        if active_nav.startswith("cat:"):
            target_cat = "" if active_nav[4:] == "__root__" else active_nav[4:]
            filtered = [
                d for d in enabled
                if d["category"] == target_cat or d["rel_id"] in pinned_set or d["rel_id"].endswith(STUDIO_FILE)
            ]
        elif active_nav == "pin:only":
            filtered = [
                d for d in enabled
                if d["rel_id"] in pinned_set or d["rel_id"].endswith(STUDIO_FILE)
            ]
        else:
            filtered = enabled

        self.tabs.blockSignals(True)
        restore_idx = 0
        for info in filtered:
            cls = info["cls"]
            rel_id = info["rel_id"]
            addon_instance = None
            tab_widget = None
            try:
                addon_instance = cls(self.iface, self.dock_widget, self.plugin_dir)
                addon_instance.shortcut_overrides = dict(
                    self.config.get("shortcut_overrides", {}).get(rel_id, {}) or {}
                )
                addon_instance.task_center = self.task_center
                content_widget = QWidget()
                tab_widget = content_widget
                addon_instance.setup_ui(content_widget)
                # Keep a scroll container around pages that do not provide one so
                # the dock can be narrowed without clipping the module controls.
                if not content_widget.findChildren(QScrollArea):
                    scroll = QScrollArea()
                    scroll.setWidgetResizable(True)
                    scroll.setFrameShape(QFrame.NoFrame)
                    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
                    scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
                    scroll.setMinimumWidth(0)
                    scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
                    scroll.setWidget(content_widget)
                    tab_widget = scroll

                is_pinned = rel_id in pinned_set
                title = f"📌 {addon_instance.title}" if is_pinned else addon_instance.title
                tab_idx = self.tabs.addTab(tab_widget, title)

                tips = []
                if is_pinned:
                    tips.append(tr("📌 全局常驻模块", "📌 Pinned Module"))
                if info["category"]:
                    tips.append(f"📁 {format_folder_display(info['category'], self.config)}")
                tips.append(tr(
                    "支持左右拖动排序、拖向左侧书签归类或右键管理",
                    "Drag left/right to reorder, drag to left bookmarks to categorize, or right-click",
                ))
                self.tabs.setTabToolTip(tab_idx, " | ".join(tips))

                self.loaded_addons.append(addon_instance)
                self.loaded_rel_ids.append(rel_id)
                if target_rel_id and rel_id == target_rel_id:
                    restore_idx = tab_idx
            except Exception as exc:
                self.broken_modules[rel_id] = traceback.format_exc()
                if addon_instance is not None:
                    try:
                        addon_instance.unload()
                    except Exception as unload_exc:
                        log_ignored("main.py:load_all_addons:cleanup", unload_exc)
                if tab_widget is not None:
                    tab_widget.deleteLater()
                self.iface.messageBar().pushMessage(
                    tr("模块启动失败 (可在管理器查看详情)", "Failed to start addon (See Manager for details)"),
                    f"{getattr(cls, 'title', cls.__name__)}: {exc}",
                    level=Qgis.Critical,
                    duration=5,
                )

        if self.tabs.count() > 0:
            self.tabs.setCurrentIndex(restore_idx)
        self.tabs.blockSignals(False)

        if self.lbl_status is not None:
            self.lbl_status.setText(self._status_text())
