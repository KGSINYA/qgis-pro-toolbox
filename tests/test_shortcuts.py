# -*- coding: utf-8 -*-
"""Headless tests for the shortcut registry and settings dialog.

Run with the QGIS interpreter::

    D:\\QGIS3.34.1\\bin\\python-qgis.bat tests\\test_shortcuts.py
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from qgis.core import QgsApplication
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QKeySequence
from qgis.PyQt.QtWidgets import QAction, QDockWidget, QMainWindow, QShortcut, QTabWidget, QWidget

QGIS_PREFIX = os.environ.get("QGIS_PREFIX_PATH", r"D:\QGIS3.34.1\apps\qgis")
QgsApplication.setPrefixPath(QGIS_PREFIX, True)
APP = QgsApplication([], False)
APP.initQgis()

import sys

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PLUGIN_DIR)

from base_addon import BaseAddon  # noqa: E402
from main import DEFAULT_PLUGIN_SHORTCUT, PLUGIN_SHORTCUT_ID, ShortcutSettingsDialog  # noqa: E402

CHECKS = []


def check(name, condition, detail=""):
    ok = bool(condition)
    CHECKS.append((name, ok, detail))
    print(("PASS  " if ok else "FAIL  ") + name + ((" | " + detail) if detail else ""))
    return ok


class FakeMessageBar:
    def pushMessage(self, *args, **kwargs):
        pass


class DummyIface:
    def __init__(self, window):
        self._window = window

    def mainWindow(self):
        return self._window

    def messageBar(self):
        return FakeMessageBar()


class DemoAddon(BaseAddon):
    title = "Demo"
    order = 90

    def __init__(self, iface, dock, plugin_dir):
        super().__init__(iface, dock, plugin_dir)
        self.fired = 0

    def _fire(self):
        self.fired += 1

    def setup_ui(self, parent_widget):
        self.register_shortcut("approve", "Approve feature", "F8", self._fire)
        self.register_shortcut("flag", "Flag feature", "F9", self._fire, enabled=False)


class StubPlugin:
    def __init__(self, iface, dock, addon):
        self.iface = iface
        self.dock_widget = dock
        self.loaded_addons = [addon]
        self.loaded_rel_ids = ["01_demo.py"]
        self.config = {"shortcut_overrides": {}}
        self.action = QAction("Pro Toolbox", iface.mainWindow())
        self.action.setShortcut(QKeySequence("Alt+T"))
        self.tabs = QTabWidget()
        self.saved = 0
        self.reloaded = False

    def save_config(self):
        self.saved += 1

    def plugin_shortcut_text(self):
        return str(self.config.get("shortcut_overrides", {}).get(PLUGIN_SHORTCUT_ID, {}).get("toggle", DEFAULT_PLUGIN_SHORTCUT))

    def _apply_plugin_shortcut(self):
        text = self.plugin_shortcut_text()
        self.action.setShortcut(QKeySequence(text) if text else QKeySequence())

    def _reload_all(self):
        self.reloaded = True


def main():
    window = QMainWindow()
    dock = QDockWidget("dock", window)
    window.addDockWidget(Qt.RightDockWidgetArea, dock)
    iface = DummyIface(window)

    addon = DemoAddon(iface, dock, PLUGIN_DIR)
    addon.setup_ui(QWidget())
    specs = {spec["action_id"]: spec for spec in addon.get_shortcut_specs()}
    check("registry records both shortcuts", set(specs) == {"approve", "flag"}, str(sorted(specs)))
    check("default keys F8/F9", specs["approve"]["key"] == "F8" and specs["flag"]["key"] == "F9")
    check("disabled shortcut stays disabled", specs["flag"]["enabled"] is False)
    check("enabled shortcut is enabled", specs["approve"]["enabled"] is True)

    overridden = DemoAddon(iface, dock, PLUGIN_DIR)
    overridden.shortcut_overrides = {"approve": "Ctrl+Shift+K"}
    overridden.setup_ui(QWidget())
    overridden_specs = {spec["action_id"]: spec for spec in overridden.get_shortcut_specs()}
    check("user override applied", overridden_specs["approve"]["key"] == "Ctrl+Shift+K", overridden_specs["approve"]["key"])
    check("non-overridden key keeps default", overridden_specs["flag"]["key"] == "F9")

    qgis_action = QAction("QGIS Approve", window)
    qgis_action.setShortcut(QKeySequence("F8"))
    window.addAction(qgis_action)

    plugin = StubPlugin(iface, dock, addon)
    dialog = ShortcutSettingsDialog(plugin)
    check("dialog lists three rows", dialog.table.rowCount() == 3, str(dialog.table.rowCount()))
    status_approve = dialog._rows[0]["status_widget"].text()
    check("F8 conflict with QGIS detected", "冲突" in status_approve or "Conflict" in status_approve, status_approve)
    plugin_row = next(row for row in dialog._rows if row["kind"] == "plugin")
    check("plugin toggle row present", plugin_row is not None)
    plugin_status = plugin_row["status_widget"].text()
    check(
        "plugin own action is not reported as QGIS conflict",
        "冲突" not in plugin_status and "Conflict" not in plugin_status,
        plugin_status,
    )
    check("clear button exists on editable row", "clear_button" in dialog._rows[0])

    dialog._rows[0]["editor"].setKeySequence(QKeySequence("Alt+T"))
    dialog._validate()
    duplicate_status = dialog._rows[0]["status_widget"].text()
    check(
        "duplicate with plugin toggle detected",
        "重复" in duplicate_status or "Duplicate" in duplicate_status,
        duplicate_status,
    )

    dialog._rows[0]["editor"].setKeySequence(QKeySequence("Ctrl+Shift+K"))
    dialog._validate()
    status_after = dialog._rows[0]["status_widget"].text()
    check("rebound key no longer conflicts", ("冲突" not in status_after) and ("Conflict" not in status_after), status_after)

    plugin_row["editor"].setKeySequence(QKeySequence("Ctrl+Alt+T"))
    dialog._save_and_apply()
    overrides = plugin.config["shortcut_overrides"]
    check("module override persisted", overrides.get("01_demo.py", {}).get("approve") == "Ctrl+Shift+K", str(overrides))
    check("plugin toggle override persisted", overrides.get(PLUGIN_SHORTCUT_ID, {}).get("toggle") == "Ctrl+Alt+T", str(overrides))
    check("save_config called", plugin.saved == 1)
    check("reload triggered", plugin.reloaded is True)
    check("action shortcut updated", plugin.action.shortcut().toString(QKeySequence.PortableText) == "Ctrl+Alt+T")
    check("dialog accepted", dialog.result() == dialog.Accepted)

    # Simulate a saved override for a module that is not loaded in this
    # filtered view; Restore Defaults must clear it too.
    plugin.config["shortcut_overrides"]["99_hidden.py"] = {"hidden_action": "Ctrl+Alt+H"}
    dialog2 = ShortcutSettingsDialog(plugin)
    dialog2._restore_defaults()
    dialog2._save_and_apply()
    overrides2 = plugin.config["shortcut_overrides"]
    check("restore defaults clears module override", "01_demo.py" not in overrides2, str(overrides2))
    check("restore defaults clears hidden module override", "99_hidden.py" not in overrides2, str(overrides2))
    check("restore defaults clears plugin override", PLUGIN_SHORTCUT_ID not in overrides2, str(overrides2))

    dialog3 = ShortcutSettingsDialog(plugin)
    clear_row = next(
        row for row in dialog3._rows
        if row["kind"] == "module" and row["action_id"] == "approve"
    )
    clear_row["clear_button"].click()
    dialog3._validate()
    check("clear button clears an editable shortcut", clear_row["editor"].keySequence().isEmpty())
    dialog3._save_and_apply()
    overrides3 = plugin.config["shortcut_overrides"]
    check(
        "cleared shortcut is stored as disabled",
        overrides3.get("01_demo.py", {}).get("approve") == "",
        str(overrides3),
    )

    cleared_addon = DemoAddon(iface, dock, PLUGIN_DIR)
    cleared_addon.shortcut_overrides = {"approve": ""}
    cleared_addon.setup_ui(QWidget())
    cleared_specs = {spec["action_id"]: spec for spec in cleared_addon.get_shortcut_specs()}
    check(
        "empty override disables a registered shortcut",
        cleared_specs["approve"]["key"] == "" and cleared_specs["approve"]["enabled"] is False,
        str(cleared_specs["approve"]),
    )

    # A third-party module that creates shortcuts directly (QAction or
    # QShortcut) is still surfaced as read-only, and its own action must not be
    # mistaken for a QGIS conflict.
    raw_tab = QWidget()
    raw_action = QAction("Third-party action", raw_tab)
    raw_action.setShortcut(QKeySequence("Ctrl+Alt+R"))
    raw_action.setShortcutContext(Qt.WidgetWithChildrenShortcut)
    raw_tab.addAction(raw_action)
    plugin.tabs.addTab(raw_tab, "Third-party tab")
    dock_raw = QShortcut(QKeySequence("Ctrl+Alt+J"), dock)
    dock_raw.setContext(Qt.WindowShortcut)

    dialog_raw = ShortcutSettingsDialog(plugin)
    raw_action_rows = [
        row for row in dialog_raw._rows
        if row["kind"] == "raw_action" and row["key"] == "Ctrl+Alt+R"
    ]
    raw_dock_rows = [
        row for row in dialog_raw._rows
        if row["kind"] == "raw_shortcut" and row["key"] == "Ctrl+Alt+J"
    ]
    check("raw QAction shortcut is listed", len(raw_action_rows) == 1, str(len(raw_action_rows)))
    check("raw QShortcut on the dock is listed", len(raw_dock_rows) == 1, str(len(raw_dock_rows)))
    check(
        "raw shortcuts are read-only",
        all(row["readonly"] for row in raw_action_rows + raw_dock_rows),
    )
    raw_action_status = raw_action_rows[0]["status_widget"].text() if raw_action_rows else ""
    check(
        "raw module action is not reported as QGIS conflict",
        "冲突" not in raw_action_status and "Conflict" not in raw_action_status,
        raw_action_status,
    )

    qgis_extra = QAction("QGIS Extra", window)
    qgis_extra.setShortcut(QKeySequence("Ctrl+Alt+R"))
    window.addAction(qgis_extra)
    dialog_raw2 = ShortcutSettingsDialog(plugin)
    raw_action_rows2 = [
        row for row in dialog_raw2._rows
        if row["kind"] == "raw_action" and row["key"] == "Ctrl+Alt+R"
    ]
    raw_action_status2 = raw_action_rows2[0]["status_widget"].text() if raw_action_rows2 else ""
    check(
        "read-only raw shortcut still reports a real QGIS conflict",
        "冲突" in raw_action_status2 or "Conflict" in raw_action_status2,
        raw_action_status2,
    )

    # Read-only info entries use valid Qt key-sequence text, so they render.
    DemoAddon.shortcut_info = [{"id": "numpad_1", "label": "Numpad 1 output", "key": "Num+1"}]
    dialog_info = ShortcutSettingsDialog(plugin)
    info_rows = [row for row in dialog_info._rows if row["kind"] == "info"]
    check("read-only info row present", len(info_rows) == 1, str(len(info_rows)))
    info_text = info_rows[0]["editor"].keySequence().toString(QKeySequence.PortableText) if info_rows else ""
    check("read-only info key renders", info_text == "Num+1", info_text)

    addon.clear_shortcuts()
    check("clear_shortcuts empties registry", addon.get_shortcut_specs() == [])

    # Layer switcher registers arrow keys disabled until enabled.
    import importlib.util

    spec = importlib.util.spec_from_file_location("pt_layer_switch", os.path.join(PLUGIN_DIR, "addons", "02_layer_switch.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    layer_addon = module.LayerSwitchAddon(iface, dock, PLUGIN_DIR)
    layer_parent = QWidget()
    layer_addon.setup_ui(layer_parent)
    layer_specs = {s["action_id"]: s for s in layer_addon.get_shortcut_specs()}
    check("layer switcher registers prev/next", set(layer_specs) == {"prev_layer", "next_layer"}, str(sorted(layer_specs)))
    check("arrow shortcuts start disabled", all(not s["enabled"] for s in layer_specs.values()))
    layer_addon.ls_toggle_status()
    check("toggle enables arrow shortcuts", all(s["enabled"] for s in layer_addon.get_shortcut_specs()))

    # Simulate QGIS reloading the plugin while an old base_addon stays cached.
    import types

    import main as main_module

    stale = types.ModuleType("base_addon")

    class OldBaseAddon:
        pass

    stale.BaseAddon = OldBaseAddon
    stale.tr = lambda zh, en: zh
    stale.__file__ = os.path.join(PLUGIN_DIR, "base_addon.py")
    previous = sys.modules.get("base_addon")
    sys.modules["base_addon"] = stale
    try:
        _, refreshed = main_module._ensure_core_modules()
        check("stale base_addon reloaded", hasattr(refreshed.BaseAddon, "register_shortcut"))
    finally:
        if previous is not None:
            sys.modules["base_addon"] = previous
        else:
            sys.modules.pop("base_addon", None)

    passed = sum(1 for _, ok, _ in CHECKS if ok)
    print("\nRESULT: %d checks, %d failed" % (len(CHECKS), len(CHECKS) - passed))
    sys.stdout.flush()
    os._exit(0 if passed == len(CHECKS) else 1)


if __name__ == "__main__":
    main()
