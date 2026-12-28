# -*- coding: utf-8 -*-
"""Headless checks for the unified task center, status bar and operation log."""

import os
import shutil
import sys
import tempfile
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from qgis.core import (
    QgsApplication, QgsFeature, QgsGeometry, QgsPointXY, QgsProject,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QFileDialog, QListWidgetItem, QMainWindow, QMessageBox,
)

QGIS_PREFIX = os.environ.get("QGIS_PREFIX_PATH", r"D:\QGIS3.34.1\apps\qgis")
QgsApplication.setPrefixPath(QGIS_PREFIX, True)
APP = QgsApplication([], False)
APP.initQgis()

PLUGIN_SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PLUGIN_SRC)

from pt_core.task_center import TaskCenter  # noqa: E402
from pt_ui.task_bar import TaskBar, TaskLogDialog  # noqa: E402

CHECKS = []


def check(name, condition, detail=""):
    ok = bool(condition)
    CHECKS.append((name, ok, detail))
    print(("PASS  " if ok else "FAIL  ") + name + ((" | " + detail) if detail else ""))
    return ok


class FakeBar:
    def __init__(self):
        self.messages = []

    def pushMessage(self, *args, **kwargs):
        self.messages.append(args)


class FakeStatusBar:
    def __init__(self):
        self.messages = []

    def showMessage(self, *args, **kwargs):
        self.messages.append(args)


class DummyIface:
    def __init__(self, window):
        self._window = window
        self._bar = FakeBar()
        self._status = FakeStatusBar()
        self._active = None

    def mainWindow(self):
        return self._window

    def messageBar(self):
        return self._bar

    def statusBarIface(self):
        return self._status

    def activeLayer(self):
        return self._active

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


class FakePlugin:
    def __init__(self, window, center):
        self.task_center = center
        self.dock_widget = None
        self.iface = DummyIface(window)
        self.loaded_addons = []
        self.loaded_rel_ids = []
        self.activated = []
        self.log_requests = 0

    def open_task_log(self):
        self.log_requests += 1

    def activate_module_by_rel_id(self, rel_id):
        self.activated.append(rel_id)


class FakeAutoSave:
    def __init__(self):
        self.info = {
            "enabled": True,
            "folder": "C:/tmp/save_folder",
            "last_save_time": "2026-12-28T15:04:05",
            "snapshot_count": 3,
            "last_result": "Autosaved 2 layers",
        }

    def get_status_info(self):
        return dict(self.info)


def copy_plugin():
    target = os.path.join(tempfile.mkdtemp(prefix="pro_toolbox_task_"), "pro_toolbox")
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
    export_layer = None
    try:
        center = TaskCenter()
        changed_count = [0]
        center.changed.connect(lambda: changed_count.__setitem__(0, changed_count[0] + 1))
        cancel_calls = []
        handle = center.start_task(
            "Test export",
            kind="export",
            total=4,
            cancellable=True,
            output_dir="/tmp/out",
            cancel_callback=lambda: cancel_calls.append("cancel"),
        )
        handle.set_progress(2, 4, "halfway")
        active = center.active_tasks()
        check("task starts and reports progress", len(active) == 1 and active[0]["current"] == 2 and active[0]["progress"] == 0.5 and active[0]["message"] == "halfway")
        check("cancel callback runs", center.request_cancel(handle.task_id) and handle.is_cancelled() and cancel_calls == ["cancel"])
        handle.finish_cancelled("stopped")
        check("cancelled task archived", not center.active_tasks() and center.last_task()["status"] == "cancelled" and center.last_task()["output_dir"] == "/tmp/out")
        check("task signals emitted", changed_count[0] >= 3, str(changed_count[0]))
        failed = center.start_task("Failing job", total=0, cancellable=False)
        failed.finish_failed(error="disk full", output_dir="/tmp/fail")
        check("failure reason stored", center.last_task()["status"] == "failed" and center.last_task()["error"] == "disk full")
        ok_handle = center.start_task("Successful job", total=2)
        ok_handle.set_progress(2, 2)
        ok_handle.finish_success("all done", output_dir="/tmp/success")
        check("success task stored", center.last_task()["status"] == "success" and center.last_task()["message"] == "all done" and center.last_task()["progress"] == 1.0)
        exported = center.export_history()
        restored_center = TaskCenter()
        restored_center.load_history(exported)
        check(
            "task history can be exported and restored",
            restored_center.last_task() is not None
            and restored_center.last_task()["message"] == "all done"
            and restored_center.last_task()["output_dir"] == "/tmp/success",
        )
        center.clear_history()
        check("history can be cleared", center.history() == [])

        window = QMainWindow()
        fake_plugin = FakePlugin(window, center)
        bar = TaskBar(fake_plugin)
        active_handle = center.start_task("Running export", total=5, cancellable=True, output_dir="/tmp/export")
        active_handle.set_progress(3, 5, "layer 3/5")
        bar.refresh()
        check("task bar shows running task", "Running export" in bar.message_label.full_text() and not bar.progress_bar.isHidden() and bar.progress_bar.value() == 3)
        check("task bar shows cancel button", not bar.btn_cancel.isHidden() and bar.btn_cancel.isEnabled())
        bar.btn_cancel.click()
        check("task bar cancel requests task cancel", center.active_tasks()[0]["cancel_requested"] is True)
        active_handle.finish_cancelled("cancelled by user")
        bar.refresh()
        check("task bar shows last result", "cancelled" in bar.message_label.full_text().lower() or "取消" in bar.message_label.full_text())

        fake_auto = FakeAutoSave()
        fake_plugin.loaded_addons = [fake_auto]
        fake_plugin.loaded_rel_ids = ["01_auto_save.py"]
        bar.refresh_autosave()
        auto_text = bar.autosave_label.full_text()
        auto_tip = bar.autosave_label.toolTip()
        check("autosave status shows state/time/snapshots", "3" in auto_text and "15:04" in auto_text and "3" in auto_tip)
        check("autosave status does not show countdown", "倒计时" not in auto_text and "countdown" not in auto_tip.lower())
        bar.btn_log.click()
        check("log button delegates to plugin", fake_plugin.log_requests == 1)

        done = center.start_task("Done export", total=1, output_dir="/tmp/done_output")
        done.set_progress(1, 1)
        done.finish_success("exported 1 layer", "/tmp/done_output")
        log_dialog = TaskLogDialog(fake_plugin, window)
        check("task log lists active/history rows", log_dialog.table.rowCount() == len(center.all_tasks()) and log_dialog.table.rowCount() >= 1)
        log_dialog.table.selectRow(0)
        log_dialog._update_buttons()
        check("task log output button enabled for task with folder", log_dialog.btn_open.isEnabled())
        log_dialog._clear_history()
        check("task log clear history works", center.history() == [])
        log_dialog.accept()
        bar.shutdown()

        tmp_plugin = copy_plugin()
        sys.path.insert(0, tmp_plugin)
        import main as plugin_main

        iface = DummyIface(QMainWindow())
        plugin = plugin_main.ProToolboxPlugin(iface)
        plugin.build_ui()
        check("plugin owns task center and bottom bar", plugin.task_center is not None and plugin.task_bar is not None)
        check("task center injected into addons", all(addon.task_center is plugin.task_center for addon in plugin.loaded_addons))
        autosave = next(a for a, r in zip(plugin.loaded_addons, plugin.loaded_rel_ids) if r == "01_auto_save.py")
        info = autosave.get_status_info()
        check("autosave reports status info", set(("enabled", "folder", "last_save_time", "snapshot_count")) <= set(info))
        save_dir = tempfile.mkdtemp(prefix="pt_task_snapshots_")
        for name in ("Backup_20261228_150405", "Backup_20261228_160506"):
            os.makedirs(os.path.join(save_dir, name), exist_ok=True)
        autosave.save_folder = save_dir
        autosave.last_save_time = None
        autosave.update_path_status()
        autosave.refresh_snapshot_list()
        check(
            "autosave path status and snapshot list update",
            autosave.snapshot_list.count() == 2
            and autosave.get_status_info()["snapshot_count"] == 2
            and ("可写" in autosave.lbl_path_status.text() or "Writable" in autosave.lbl_path_status.text()),
            autosave.lbl_path_status.text(),
        )
        shutil.rmtree(save_dir, ignore_errors=True)
        autosave.save_folder = ""
        autosave.update_path_status()
        autosave.refresh_snapshot_list()
        plugin.task_bar.refresh_autosave()
        check("bottom bar reflects autosave module", "快照" in plugin.task_bar.autosave_label.full_text() or "Snapshots" in plugin.task_bar.autosave_label.full_text())

        export_dir = tempfile.mkdtemp(prefix="pt_task_export_")
        export_layer = QgsVectorLayer("Point?crs=EPSG:4326", "wb_task_points", "memory")
        QgsProject.instance().addMapLayer(export_layer)
        feat = QgsFeature(export_layer.fields())
        feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(120.0, 30.0)))
        export_layer.dataProvider().addFeatures([feat])
        export_layer.updateExtents()
        item = QListWidgetItem("wb_task_points")
        item.setData(Qt.UserRole, export_layer.id())
        autosave.export_list.addItem(item)
        original_get_dir = QFileDialog.getExistingDirectory
        original_question = QMessageBox.question
        preflight_messages = []
        QFileDialog.getExistingDirectory = staticmethod(lambda *args, **kwargs: export_dir)
        QMessageBox.question = staticmethod(
            lambda parent, title, text, *args, **kwargs: (
                preflight_messages.append((title, text)) or QMessageBox.Yes
            )
        )
        try:
            autosave.execute_batch_export()
        finally:
            QFileDialog.getExistingDirectory = original_get_dir
            QMessageBox.question = original_question
        check(
            "batch export preflight shows layer/CRS summary",
            bool(preflight_messages)
            and "wb_task_points" in preflight_messages[0][1]
            and "EPSG:4326" in preflight_messages[0][1],
            preflight_messages[0][1][:120] if preflight_messages else "",
        )
        last_task = plugin.task_center.last_task()
        check(
            "batch export records success task with output folder",
            last_task is not None and last_task["status"] == "success" and last_task["output_dir"] == export_dir,
            str(last_task),
        )
        check(
            "batch export writes Shapefile and task history has title",
            os.path.exists(os.path.join(export_dir, "wb_task_points.shp"))
            and "Shapefile" in last_task["title"],
            last_task["title"] if last_task else "",
        )
        persisted_history = plugin.config.get("task_history", [])
        check(
            "completed task history persisted to config",
            any(item.get("title") == last_task["title"] and item.get("status") == "success" for item in persisted_history),
            str(len(persisted_history)),
        )

        vrt_addon = next(
            a for a, r in zip(plugin.loaded_addons, plugin.loaded_rel_ids)
            if r == "07_raster_cleaner.py"
        )
        vrt_handle = plugin.task_center.start_task(
            "VRT task", kind="raster", total=100, cancellable=True,
            output_dir=export_dir, cancel_callback=vrt_addon._cancel_vrt_task,
        )

        class FakeVrtThread:
            _is_cancelled = False

            def cancel(self):
                self._is_cancelled = True
                vrt_addon._on_vrt_finished(False, "Task cancelled by user.", "")

        vrt_addon._vrt_task = vrt_handle
        vrt_addon._vrt_thread = FakeVrtThread()
        vrt_addon._on_vrt_progress(60, "Building overviews...")
        check(
            "VRT progress updates task center",
            plugin.task_center.active_tasks()[0]["current"] == 60,
            str(plugin.task_center.active_tasks()[0]["current"]),
        )
        original_info = QMessageBox.information
        QMessageBox.information = staticmethod(lambda *args, **kwargs: QMessageBox.Ok)
        try:
            plugin.task_center.request_cancel(vrt_handle.task_id)
        finally:
            QMessageBox.information = original_info
        vrt_last = plugin.task_center.last_task()
        check(
            "VRT cancellation finishes task cleanly",
            vrt_last is not None and vrt_last["status"] == "cancelled" and not plugin.task_center.active_tasks(),
            str(vrt_last.get("status") if vrt_last else None),
        )
        shutil.rmtree(export_dir, ignore_errors=True)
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
        if export_layer is not None:
            try:
                QgsProject.instance().removeMapLayer(export_layer.id())
            except Exception:
                pass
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
