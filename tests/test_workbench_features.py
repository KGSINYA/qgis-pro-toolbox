# -*- coding: utf-8 -*-
"""Headless checks for the command palette and context suggestion bar.

Run with the QGIS Python interpreter::

    C:\my_computer\QGIS\QGIS3.34\bin\python-qgis.bat tests\test_workbench_features.py
"""

import os
import shutil
import sys
import tempfile
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from qgis.core import (
    QgsApplication, QgsFeature, QgsGeometry, QgsPointXY, QgsProject,
    QgsRasterLayer, QgsVectorLayer,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QKeySequence
from qgis.PyQt.QtWidgets import QApplication, QMainWindow, QScrollArea

QGIS_PREFIX = os.environ.get("QGIS_PREFIX_PATH", r"D:\QGIS3.34.1\apps\qgis")
QgsApplication.setPrefixPath(QGIS_PREFIX, True)
APP = QgsApplication([], False)
APP.initQgis()

PLUGIN_SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECKS = []


def check(name, condition, detail=""):
    ok = bool(condition)
    CHECKS.append((name, ok, detail))
    print(("PASS  " if ok else "FAIL  ") + name + ((" | " + detail) if detail else ""))
    return ok


class FakeMessageBar:
    def __init__(self):
        self.messages = []

    def pushMessage(self, *args, **kwargs):
        self.messages.append(args)


class DummyIface:
    def __init__(self, window):
        self._window = window
        self._bar = FakeMessageBar()
        self._active_layer = None

    def mainWindow(self):
        return self._window

    def messageBar(self):
        return self._bar

    def activeLayer(self):
        return self._active_layer

    def addPluginToMenu(self, *args):
        pass

    def removePluginMenu(self, *args):
        pass

    def addToolBarIcon(self, *args):
        pass

    def removeToolBarIcon(self, *args):
        pass

    def addDockWidget(self, *args):
        pass

    def removeDockWidget(self, *args):
        pass

    def openDataSourceManagerPage(self):
        self._bar.messages.append(("open_data_source_manager",))


def copy_plugin():
    target = os.path.join(tempfile.mkdtemp(prefix="pro_toolbox_wb_"), "pro_toolbox")
    ignore = shutil.ignore_patterns(
        ".git", ".dsh", ".market_snapshot", "marketing", "GIF", "docs", "assets",
        "dist", "tests", "libs", "__pycache__", "*.pyc", "*.zip", ".tmp*",
        "workspace_config.json", "numpad_macro_config.json", "qgis-auth.db",
        "symbology-style.db", "AGENTS.md", "交接", "build_zip.py",
    )
    shutil.copytree(PLUGIN_SRC, target, ignore=ignore)
    return target


def main():
    tmp_plugin = None
    plugin = None
    layer = None
    raster_layer = None
    raster_dir = None
    try:
        from pt_core.commands import get_pinyin_initials, rank_commands
        from pt_core.context import detect_layer_kind, find_module_rel_id

        check("pinyin initials offline", get_pinyin_initials("影像去黑边") == "yxqhb", get_pinyin_initials("影像去黑边"))
        check("pinyin initials for QA", get_pinyin_initials("属性质检") == "sxzj", get_pinyin_initials("属性质检"))

        exact = {"id": "exact", "title": "abcd", "kind": "module", "priority": 50}
        loose = {"id": "loose", "title": "a x b y c z d", "kind": "module", "priority": 10}
        ranked = rank_commands([loose, exact], "abcd", counts={"loose": 99}, recent=["loose"])
        check("exact match outranks frequent loose match", [x["id"] for x in ranked] == ["exact", "loose"], str([x["id"] for x in ranked]))

        module_item = {"id": "mod:a", "title": "Alpha", "kind": "module", "priority": 30}
        locate_item = {"id": "btn:a:idx0", "title": "Beta", "kind": "locate", "priority": 40}
        empty_ids = [x["id"] for x in rank_commands([module_item, locate_item], "")]
        query_ids = [x["id"] for x in rank_commands([module_item, locate_item], "beta")]
        check("locate items hidden when query is empty", empty_ids == ["mod:a"], str(empty_ids))
        check("locate items searchable by query", "btn:a:idx0" in query_ids, str(query_ids))

        check("no layer context kind", detect_layer_kind(None) == "none")
        layer = QgsVectorLayer("Point?crs=EPSG:4326", "wb_points", "memory")
        QgsProject.instance().addMapLayer(layer)
        check("empty vector layer kind", detect_layer_kind(layer) == "vector", detect_layer_kind(layer))
        feat = QgsFeature()
        feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(120.0, 30.0)))
        layer.dataProvider().addFeatures([feat])
        layer.updateExtents()
        layer.select(1)
        check("selected vector layer kind", detect_layer_kind(layer) == "vector_selected", detect_layer_kind(layer))
        table = QgsVectorLayer("None", "wb_table", "memory")
        check("attribute-only layer kind", detect_layer_kind(table) == "table", detect_layer_kind(table))
        check(
            "context rule resolves moved module basename",
            find_module_rel_id(
                [{"rel_id": "02_遥感影像处理/09_raster_beautify.py"}],
                ("09_raster_beautify.py",),
            ) == "02_遥感影像处理/09_raster_beautify.py",
        )

        tmp_plugin = copy_plugin()
        sys.path.insert(0, tmp_plugin)
        import main as plugin_main

        window = QMainWindow()
        iface = DummyIface(window)
        plugin = plugin_main.ProToolboxPlugin(iface)
        plugin.build_ui()
        check("workbench loads 10 modules", len(plugin.loaded_addons) == 10 and plugin.tabs.count() == 10)
        check("context bar created", plugin.context_bar is not None)
        check(
            "top search merged into clickable palette button with shortcut tooltip",
            plugin.btn_search is not None
            and ("搜索" in plugin.btn_search.text() or "Search" in plugin.btn_search.text())
            and "Ctrl+K" in plugin.btn_search.toolTip(),
            plugin.btn_search.toolTip() if plugin.btn_search is not None else "",
        )
        check("addon pages are wrapped in scroll containers", isinstance(plugin.tabs.widget(0), QScrollArea))
        plugin._apply_responsive_labels(False)
        plugin.dock_widget.resize(900, 660)
        QApplication.processEvents()
        wide_min = plugin.dock_widget.minimumSizeHint().width()
        plugin._apply_responsive_labels(True)
        plugin.dock_widget.resize(420, 660)
        QApplication.processEvents()
        compact_min = plugin.dock_widget.minimumSizeHint().width()
        check(
            "compact dock mode allows a much narrower width",
            compact_min < wide_min and plugin.dock_widget.width() <= 420,
            f"wide_min={wide_min}, compact_min={compact_min}, actual={plugin.dock_widget.width()}",
        )
        check(
            "compact mode shortens search button and top labels",
            len(plugin.btn_search.text()) <= 12 and len(plugin.btn_reload.text()) <= 4,
            f"{plugin.btn_search.text()} / {plugin.btn_reload.text()}",
        )
        plugin.lang_combo.setCurrentIndex(1)
        QApplication.processEvents()
        lang_w = plugin.lang_combo.width()
        lang_hint = plugin.lang_combo.sizeHint().width()
        check(
            "compact language selector shows its full label",
            plugin.lang_combo.currentText() in ("中文", "EN") and lang_w >= lang_hint - 2,
            f"text={plugin.lang_combo.currentText()} width={lang_w} hint={lang_hint}",
        )
        long_label = "💡 " + "Very long active layer name " * 5
        plugin.context_bar.resize(280, 30)
        plugin.context_bar.update_suggestions(long_label, [{"title": "X", "callback": None}])
        QApplication.processEvents()
        check(
            "context bar elides long layer names with full tooltip",
            plugin.context_bar.lbl.text() != long_label and plugin.context_bar.lbl.toolTip() == long_label,
            plugin.context_bar.lbl.toolTip()[:30],
        )
        cached_a = plugin._get_discovered()
        cached_b = plugin._get_discovered()
        check("discovery cache is reused", cached_a is cached_b and len(cached_a) == 10)

        commands = plugin.collect_all_commands()
        command_ids = {item["id"] for item in commands if isinstance(item, dict)}
        check("system command indexed", all(cid in command_ids for cid in ("sys:manager", "sys:context_bar", "sys:tasks")))
        check("module command indexed", "mod:01_auto_save.py" in command_ids, str(len(command_ids)))
        check("existing buttons indexed as locate commands", any(cid.startswith("btn:") for cid in command_ids))
        explicit_actions = {item["id"] for item in commands if item.get("kind") == "action"}
        check(
            "built-in safe get_commands actions indexed",
            all(cid in explicit_actions for cid in (
                "act:01_auto_save.py:choose_folder",
                "act:02_layer_switch.py:toggle_shortcuts",
                "act:03_numpad_macro.py:toggle_service",
                "act:04_qaqc.py:refresh_layers",
            )),
            str(sorted(explicit_actions)[:8]),
        )
        toggle_shortcut_cmd = next(
            item for item in commands if item.get("id") == "act:02_layer_switch.py:toggle_shortcuts"
        )
        toggle_shortcut_cmd["callback"]()
        layer_switch_addon = next(
            a for a, r in zip(plugin.loaded_addons, plugin.loaded_rel_ids)
            if r == "02_layer_switch.py"
        )
        check("built-in get_commands callback executes directly", layer_switch_addon.ls_is_active is True)
        layer_switch_addon.ls_toggle_status()

        plugin.config["command_palette"] = {
            "pinned": ["mod:old.py", "btn:old.py:idx0"],
            "recent": ["act:old.py:run"],
            "counts": {"btn:old.py:idx0": 3},
        }
        plugin.config["command_aliases"] = {"old.py": ["old"]}
        plugin._remap_palette_config_ids("old.py", "new.py")
        check(
            "exact module move remaps palette pins/history/aliases",
            plugin.config["command_palette"]["pinned"] == ["mod:new.py", "btn:new.py:idx0"]
            and plugin.config["command_palette"]["recent"] == ["act:new.py:run"]
            and "btn:new.py:idx0" in plugin.config["command_palette"]["counts"]
            and "new.py" in plugin.config["command_aliases"],
        )
        plugin.config["command_palette"] = {"pinned": ["mod:catA/04_qaqc.py"], "recent": [], "counts": {}}
        plugin._remap_palette_config_ids("catA/", "catB/")
        check(
            "category rename remaps palette ids",
            plugin.config["command_palette"]["pinned"] == ["mod:catB/04_qaqc.py"],
            str(plugin.config["command_palette"]["pinned"]),
        )
        plugin.config["command_palette"] = {"pinned": [], "recent": [], "counts": {}}
        plugin.config["command_aliases"] = {}

        palette = plugin_main.CommandPaletteDialog(plugin)
        palette._refresh("qhb")
        palette_titles = [palette.list_widget.item(i).text() for i in range(palette.list_widget.count())]
        check("command palette finds raster cleaner by pinyin", any("去黑边" in t or "Raster Cleaner" in t for t in palette_titles), str(palette_titles[:3]))
        palette._refresh("")
        default_kinds = []
        for i in range(palette.list_widget.count()):
            data = palette.list_widget.item(i).data(Qt.UserRole)
            if isinstance(data, dict):
                default_kinds.append(data.get("kind"))
        check("command palette hides locate noise on empty query", "locate" not in default_kinds, str(default_kinds[:5]))
        palette._refresh("Choose save folder")
        palette_matches = []
        for i in range(palette.list_widget.count()):
            data = palette.list_widget.item(i).data(Qt.UserRole)
            if isinstance(data, dict):
                palette_matches.append(data.get("title", ""))
        check("command palette searches action labels in English UI", bool(palette_matches), str(palette_matches[:3]))
        check("command palette has mouse/close hints and close button", palette.close_btn is not None and ("鼠标" in palette.footer_label.text() or "Click item" in palette.footer_label.text()))
        palette.show()
        QApplication.processEvents()
        palette.close_btn.click()
        QApplication.processEvents()
        check("command palette closes via close button", not palette.isVisible())
        palette.deleteLater()

        from qgis.PyQt.QtCore import QPoint
        from qgis.PyQt.QtTest import QTest
        window.move(0, 0)
        window.resize(800, 600)
        window.show()
        QApplication.processEvents()
        outside_palette = plugin_main.CommandPaletteDialog(plugin)
        outside_palette.move(420, 120)
        outside_palette.show()
        QApplication.processEvents()
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, QPoint(5, 5))
        QApplication.processEvents()
        check("command palette closes on outside mouse click", not outside_palette.isVisible())
        outside_palette.deleteLater()

        plugin.on_language_changed(1)
        palette_cn = plugin_main.CommandPaletteDialog(plugin)
        palette_cn._refresh("存档路径")
        cn_matches = []
        for i in range(palette_cn.list_widget.count()):
            data = palette_cn.list_widget.item(i).data(Qt.UserRole)
            if isinstance(data, dict):
                cn_matches.append(data.get("title", ""))
        check("Chinese action search finds choose-save-folder", any("存档路径" in t for t in cn_matches), str(cn_matches[:5]))
        palette_cn.deleteLater()

        iface._active_layer = None
        plugin.refresh_context_suggestions()
        no_layer_actions = plugin.context_bar.menu.actions()
        check("no-layer suggestion has add-data action", len(no_layer_actions) >= 1 and no_layer_actions[0].isEnabled(), str([a.text() for a in no_layer_actions]))

        iface._active_layer = layer
        layer.removeSelection()
        plugin.refresh_context_suggestions()
        vector_actions = [a.text() for a in plugin.context_bar.menu.actions()]
        check(
            "vector context offers QA and Quick Fill",
            any("属性质检" in t or "Attribute Review" in t for t in vector_actions)
            and any("快捷填属性" in t or "Quick Fill" in t for t in vector_actions),
            str(vector_actions),
        )
        addon = plugin.activate_module_by_rel_id("04_qaqc.py", layer)
        check("context activation selects module tab", addon is not None and plugin.loaded_rel_ids[plugin.tabs.currentIndex()] == "04_qaqc.py")
        check(
            "QA/QC receives the active layer",
            addon is not None and addon.qaqc_layer_combo.currentData() == layer.id(),
            str(addon.qaqc_layer_combo.currentData()) if addon is not None else "",
        )

        from osgeo import gdal, osr
        gdal.DontUseExceptions()
        raster_dir = tempfile.mkdtemp(prefix="pt_wb_raster_")
        raster_path = os.path.join(raster_dir, "wb_raster.tif")
        dataset = gdal.GetDriverByName("GTiff").Create(raster_path, 8, 8, 3, gdal.GDT_Byte)
        dataset.SetGeoTransform((120.0, 0.001, 0.0, 30.0, 0.0, -0.001))
        srs = osr.SpatialReference()
        srs.ImportFromEPSG(4326)
        dataset.SetProjection(srs.ExportToWkt())
        dataset = None
        raster_layer = QgsRasterLayer(raster_path, "wb_raster")
        check("temporary raster layer valid", raster_layer.isValid())
        QgsProject.instance().addMapLayer(raster_layer)
        iface._active_layer = raster_layer
        plugin.refresh_context_suggestions()
        raster_actions = [a.text() for a in plugin.context_bar.menu.actions()]
        check(
            "raster context offers Auto Enhance and Raster Cleaner",
            any("影像自动均衡" in t or "Auto Enhance" in t for t in raster_actions)
            and any("去黑边" in t or "Raster Cleaner" in t for t in raster_actions),
            str(raster_actions),
        )
        raster_addon = plugin.activate_module_by_rel_id("09_raster_beautify.py", raster_layer)
        check(
            "Auto Enhance receives the active raster",
            raster_addon is not None and raster_addon.layer_combo.currentData() == raster_layer.id(),
            str(raster_addon.layer_combo.currentData()) if raster_addon is not None else "",
        )
        iface._active_layer = layer

        plugin.config["show_context_bar"] = False
        plugin._apply_context_bar_visibility()
        check("context bar can be hidden from config", plugin.config["show_context_bar"] is False)
        plugin.config["show_context_bar"] = True
        plugin._apply_context_bar_visibility()

        plugin.initGui()
        check("palette action registered with default shortcut", plugin.palette_action is not None and plugin.palette_shortcut_text() == "Ctrl+K")
        check("palette shortcut uses application scope", plugin.palette_action.shortcutContext() == Qt.ApplicationShortcut)
        plugin.btn_search.click()
        QApplication.processEvents()
        check("clicking top search button opens non-modal command palette", plugin._command_palette is not None and plugin._command_palette.isVisible() and not plugin._command_palette.isModal())
        plugin._command_palette.close()
        QApplication.processEvents()
        check("closing palette clears plugin reference", plugin._command_palette is None)
        plugin.config.setdefault("shortcut_overrides", {})[plugin_main.PLUGIN_PALETTE_ID] = {"open": "Ctrl+Shift+K"}
        plugin._apply_palette_shortcut()
        check(
            "palette shortcut override applies",
            plugin.palette_action.shortcut().toString(QKeySequence.PortableText) == "Ctrl+Shift+K",
            plugin.palette_action.shortcut().toString(QKeySequence.PortableText),
        )
        check("top search button tooltip follows shortcut override", "Ctrl+Shift+K" in plugin.btn_search.toolTip(), plugin.btn_search.toolTip())
        shortcut_dialog = plugin_main.ShortcutSettingsDialog(plugin)
        palette_rows = [row for row in shortcut_dialog._rows if row["kind"] == "palette"]
        check("shortcut dialog lists palette row", len(palette_rows) == 1)
        check("shortcut dialog shows application scope for palette", bool(palette_rows) and int(palette_rows[0]["context"]) == int(Qt.ApplicationShortcut))
        palette_status = palette_rows[0]["status_widget"].text() if palette_rows else ""
        check(
            "palette action is not reported as QGIS self-conflict",
            bool(palette_rows) and "冲突" not in palette_status and "Conflict" not in palette_status,
            palette_status,
        )
        palette_rows[0]["editor"].setKeySequence(QKeySequence("Ctrl+Alt+K"))
        shortcut_dialog._save_and_apply()
        saved_palette = plugin.config.get("shortcut_overrides", {}).get(plugin_main.PLUGIN_PALETTE_ID, {}).get("open")
        check("palette override saved through shortcut dialog", saved_palette == "Ctrl+Alt+K", str(saved_palette))
        check(
            "palette action updated after shortcut dialog save",
            plugin.palette_action.shortcut().toString(QKeySequence.PortableText) == "Ctrl+Alt+K",
            plugin.palette_action.shortcut().toString(QKeySequence.PortableText),
        )
        shortcut_dialog.deleteLater()

        plugin.unload()
        plugin = None
    except Exception:
        traceback.print_exc()
        check("suite completed without exception", False)
    finally:
        try:
            if plugin is not None:
                plugin.unload()
        except Exception:
            traceback.print_exc()
        if layer is not None:
            try:
                QgsProject.instance().removeMapLayer(layer.id())
            except Exception:
                pass
        if raster_layer is not None:
            try:
                QgsProject.instance().removeMapLayer(raster_layer.id())
            except Exception:
                pass
        if raster_dir and os.path.isdir(raster_dir):
            shutil.rmtree(raster_dir, ignore_errors=True)
        if tmp_plugin and os.path.isdir(os.path.dirname(tmp_plugin)):
            shutil.rmtree(os.path.dirname(tmp_plugin), ignore_errors=True)
        APP.exitQgis()
        failed = [name for name, ok, _ in CHECKS if not ok]
        print("\n%d checks, %d failed" % (len(CHECKS), len(failed)))
        if failed:
            print("FAILED:", failed)
            print("RESULT: FAIL")
        else:
            print("RESULT: PASS")
        sys.stdout.flush()
        os._exit(1 if failed else 0)


if __name__ == "__main__":
    main()
