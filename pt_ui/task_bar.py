# -*- coding: utf-8 -*-
"""Bottom task status bar and the task/operation log dialog."""

import os

from qgis.PyQt.QtCore import Qt, QTimer, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QDialog, QFrame, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QProgressBar, QPushButton, QSizePolicy, QTableWidget,
    QTableWidgetItem, QToolButton, QVBoxLayout,
)

from i18n import tr
from safe_log import log_ignored

try:
    from ..pt_core.helpers import open_in_system_explorer
except ImportError:
    from pt_core.helpers import open_in_system_explorer


class _ElidedLabel(QLabel):
    clicked = pyqtSignal()

    def __init__(self, text="", parent=None, clickable=False):
        super().__init__(parent)
        self._full_text = ""
        self._clickable = bool(clickable)
        self.setTextFormat(Qt.PlainText)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        if self._clickable:
            self.setCursor(Qt.PointingHandCursor)
        self.set_full_text(text)

    def full_text(self):
        return self._full_text

    def set_full_text(self, text):
        self._full_text = str(text or "")
        self.setToolTip(self._full_text)
        self._refresh_elide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh_elide()

    def _refresh_elide(self):
        width = max(0, self.width() - 2)
        if width <= 0:
            self.setText(self._full_text)
            return
        try:
            self.setText(self.fontMetrics().elidedText(self._full_text, Qt.ElideRight, width))
        except Exception:
            self.setText(self._full_text)

    def mousePressEvent(self, event):
        if self._clickable and event.button() == Qt.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class TaskBar(QFrame):
    """Compact bottom status bar for active tasks, last result and autosave status."""

    def __init__(self, plugin, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self.task_center = getattr(plugin, "task_center", None)
        self._current_output = ""
        self._shutdown = False
        self.setObjectName("proToolboxTaskBar")
        self.setStyleSheet(
            "QFrame#proToolboxTaskBar { background:#F8FAFC; border-top:1px solid #CBD5E1; }"
            "QLabel { border:none; color:#334155; font-size:11px; }"
            "QToolButton { border:1px solid #CBD5E1; border-radius:3px; padding:2px 5px;"
            " background:#FFFFFF; color:#334155; font-size:11px; }"
            "QToolButton:hover { background:#EFF6FF; border-color:#93C5FD; color:#1D4ED8; }"
            "QToolButton:disabled { color:#94A3B8; background:#F1F5F9; }"
            "QProgressBar { border:1px solid #CBD5E1; border-radius:3px; background:#E2E8F0; }"
            "QProgressBar::chunk { background:#3B82F6; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(7, 3, 7, 3)
        layout.setSpacing(5)

        self.icon_label = QLabel("•")
        self.icon_label.setFixedWidth(16)
        self.icon_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.icon_label, 0)

        self.message_label = _ElidedLabel(tr("就绪", "Ready"), clickable=True)
        self.message_label.clicked.connect(self._open_log)
        layout.addWidget(self.message_label, 2)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(96)
        self.progress_bar.setFixedHeight(13)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar, 0)

        self.btn_cancel = QToolButton()
        self.btn_cancel.setText(tr("取消", "Cancel"))
        self.btn_cancel.setToolTip(tr("取消当前任务", "Cancel the current task"))
        self.btn_cancel.clicked.connect(self._cancel_current)
        self.btn_cancel.setVisible(False)
        layout.addWidget(self.btn_cancel, 0)

        self.btn_output = QToolButton()
        self.btn_output.setText("📂")
        self.btn_output.setToolTip(tr("打开输出目录", "Open output folder"))
        self.btn_output.clicked.connect(self._open_output)
        self.btn_output.setVisible(False)
        layout.addWidget(self.btn_output, 0)

        self.btn_log = QToolButton()
        self.btn_log.setText("📋")
        self.btn_log.setToolTip(tr("打开任务与操作日志", "Open task and operation log"))
        self.btn_log.clicked.connect(self._open_log)
        layout.addWidget(self.btn_log, 0)

        self.autosave_label = _ElidedLabel("", clickable=True)
        self.autosave_label.clicked.connect(self._open_autosave_module)
        layout.addWidget(self.autosave_label, 1)

        if self.task_center is not None:
            self.task_center.changed.connect(self.refresh)
        self._auto_timer = QTimer(self)
        self._auto_timer.setInterval(1500)
        self._auto_timer.timeout.connect(self.refresh_autosave)
        self._auto_timer.start()
        self.retranslate()

    def retranslate(self):
        self.btn_cancel.setToolTip(tr("取消当前任务", "Cancel the current task"))
        self.btn_output.setToolTip(tr("打开输出目录", "Open output folder"))
        self.btn_log.setToolTip(tr("打开任务与操作日志", "Open task and operation log"))
        self.refresh()
        self.refresh_autosave()

    def shutdown(self):
        self._shutdown = True
        try:
            self._auto_timer.stop()
        except Exception as exc:
            log_ignored("pt_ui/task_bar.py:shutdown", exc)
        if self.task_center is not None:
            try:
                self.task_center.changed.disconnect(self.refresh)
            except Exception as exc:
                log_ignored("pt_ui/task_bar.py:shutdown:disconnect", exc)

    def _open_log(self):
        if self.plugin is not None and callable(getattr(self.plugin, "open_task_log", None)):
            self.plugin.open_task_log()

    def _open_autosave_module(self):
        if self.plugin is None or not callable(getattr(self.plugin, "activate_module_by_rel_id", None)):
            return
        if "01_auto_save.py" in getattr(self.plugin, "loaded_rel_ids", []):
            self.plugin.activate_module_by_rel_id("01_auto_save.py")

    def _open_output(self):
        if self._current_output:
            open_in_system_explorer(self._current_output)

    def _cancel_current(self):
        if self.task_center is None:
            return
        active = self.task_center.active_tasks()
        if not active:
            return
        self.task_center.request_cancel(active[-1]["id"])
        self.refresh()

    def refresh(self):
        if self._shutdown or self.task_center is None:
            return
        active = self.task_center.active_tasks()
        if active:
            task = active[-1]
            self.icon_label.setText("⏹" if task.get("cancel_requested") else "⏳")
            title = str(task.get("title") or "")
            detail = str(task.get("message") or "")
            if task.get("cancel_requested"):
                detail = tr("正在取消…", "Cancelling…") + ((" · " + detail) if detail else "")
            full = f"{title} · {detail}" if detail else title
            self.message_label.set_full_text(full)
            total = int(task.get("total") or 0)
            if total > 0:
                self.progress_bar.setRange(0, total)
                self.progress_bar.setValue(min(total, max(0, int(task.get("current") or 0))))
            else:
                self.progress_bar.setRange(0, 0)
            self.progress_bar.setVisible(True)
            cancellable = bool(task.get("cancellable"))
            self.btn_cancel.setVisible(cancellable)
            self.btn_cancel.setEnabled(cancellable and not task.get("cancel_requested"))
            self.btn_cancel.setText(
                tr("取消中…", "Cancelling…") if task.get("cancel_requested") else tr("取消", "Cancel")
            )
            self._current_output = str(task.get("output_dir") or "")
            self.btn_output.setVisible(bool(self._current_output))
            self.btn_output.setToolTip(
                tr(f"打开输出目录：{self._current_output}", f"Open output folder: {self._current_output}")
                if self._current_output else tr("打开输出目录", "Open output folder")
            )
            return

        self.progress_bar.setVisible(False)
        self.btn_cancel.setVisible(False)
        last = self.task_center.last_task()
        if last is None:
            self.icon_label.setText("•")
            self.icon_label.setToolTip("")
            self.message_label.set_full_text(tr("就绪", "Ready"))
            self._current_output = ""
            self.btn_output.setVisible(False)
            return
        status = str(last.get("status") or "")
        icon_map = {"success": "✔", "failed": "✖", "cancelled": "⏹"}
        self.icon_label.setText(icon_map.get(status, "•"))
        status_label = {
            "success": tr("成功", "Success"),
            "failed": tr("失败", "Failed"),
            "cancelled": tr("已取消", "Cancelled"),
        }.get(status, status)
        self.icon_label.setToolTip(status_label)
        title = str(last.get("title") or "")
        message = str(last.get("message") or "")
        error = str(last.get("error") or "")
        detail = error or message
        if error and message and error not in message:
            detail = f"{message} · {error}"
        full = f"{status_label} · {title}" + (f" · {detail}" if detail else "")
        self.message_label.set_full_text(full)
        self._current_output = str(last.get("output_dir") or "")
        self.btn_output.setVisible(bool(self._current_output))
        self.btn_output.setToolTip(
            tr(f"打开输出目录：{self._current_output}", f"Open output folder: {self._current_output}")
            if self._current_output else tr("打开输出目录", "Open output folder")
        )

    def refresh_autosave(self):
        if self._shutdown:
            return
        info = None
        if self.plugin is not None:
            for addon, rel_id in zip(
                getattr(self.plugin, "loaded_addons", []),
                getattr(self.plugin, "loaded_rel_ids", []),
            ):
                if os.path.basename(str(rel_id)).lower() != "01_auto_save.py":
                    continue
                getter = getattr(addon, "get_status_info", None)
                if callable(getter):
                    try:
                        info = getter()
                    except Exception as exc:
                        log_ignored("pt_ui/task_bar.py:autosave_status", exc)
                break
        if not isinstance(info, dict):
            self.autosave_label.set_full_text(tr("💾 自动存档：未加载", "💾 Autosave: not loaded"))
            self.autosave_label.setToolTip(tr("自动存档模块当前未加载", "The autosave module is not loaded"))
            return
        enabled = bool(info.get("enabled"))
        folder = str(info.get("folder") or "")
        last_time = str(info.get("last_save_time") or "")
        snapshots = int(info.get("snapshot_count") or 0)
        if enabled:
            state_zh, state_en = "已开启", "On"
        elif folder:
            state_zh, state_en = "已关闭", "Off"
        else:
            state_zh, state_en = "未开启", "Off"
        zh_parts = [f"💾 自动存档：{state_zh}"]
        en_parts = [f"💾 Autosave: {state_en}"]
        short_time = ""
        if last_time:
            compact = last_time.replace("T", " ")
            short_time = compact[-8:-3] if len(compact) >= 16 else compact
            zh_parts.append(f"上次 {short_time}")
            en_parts.append(f"Last {short_time}")
        zh_parts.append(f"快照 {snapshots}")
        en_parts.append(f"Snapshots {snapshots}")
        self.autosave_label.set_full_text(tr(" · ".join(zh_parts), " · ".join(en_parts)))
        tooltip_zh = (
            f"自动存档：{state_zh}\n"
            f"上次存档：{last_time or '暂无'}\n"
            f"快照数量：{snapshots}\n"
            f"存档文件夹：{folder or '未设置'}"
        )
        tooltip_en = (
            f"Autosave: {state_en}\n"
            f"Last save: {last_time or 'None'}\n"
            f"Snapshots: {snapshots}\n"
            f"Save folder: {folder or 'Not set'}"
        )
        self.autosave_label.setToolTip(tr(tooltip_zh, tooltip_en))


class TaskLogDialog(QDialog):
    """Shows active tasks and recent operation history."""

    def __init__(self, plugin, parent=None):
        super().__init__(parent or plugin.dock_widget or plugin.iface.mainWindow())
        self.plugin = plugin
        self.task_center = plugin.task_center
        self._tasks = []
        self.setWindowTitle(tr("📋 任务与操作日志", "📋 Task & Operation Log"))
        self.resize(860, 430)
        self._build_ui()
        if self.task_center is not None:
            self.task_center.changed.connect(self._refresh)
        self._refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        tip = QLabel(tr(
            "这里显示正在运行的任务和最近完成的操作记录；选中带输出目录的任务后可以打开输出目录。",
            "Active tasks and recently completed operations are listed here; select a task with an output folder to open it.",
        ))
        tip.setWordWrap(True)
        tip.setStyleSheet("color:#475569; padding:2px 2px 6px 2px;")
        layout.addWidget(tip)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels([
            tr("时间", "Time"),
            tr("任务", "Task"),
            tr("状态", "Status"),
            tr("结果 / 说明", "Result / Details"),
            tr("输出目录", "Output Folder"),
        ])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setWordWrap(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        header.setSectionResizeMode(4, QHeaderView.Interactive)
        self.table.setColumnWidth(4, 190)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.itemDoubleClicked.connect(lambda *_: self._open_selected())
        layout.addWidget(self.table, 1)

        bar = QHBoxLayout()
        self.btn_open = QPushButton(tr("📂 打开输出目录", "📂 Open Output Folder"))
        self.btn_open.clicked.connect(self._open_selected)
        self.btn_clear = QPushButton(tr("🧹 清空历史", "🧹 Clear History"))
        self.btn_clear.clicked.connect(self._clear_history)
        bar.addWidget(self.btn_open)
        bar.addWidget(self.btn_clear)
        bar.addStretch()
        btn_close = QPushButton(tr("关闭", "Close"))
        btn_close.clicked.connect(self.accept)
        bar.addWidget(btn_close)
        layout.addLayout(bar)

    @staticmethod
    def _format_time(value):
        try:
            return value.strftime("%m-%d %H:%M:%S")
        except Exception:
            return ""

    def _refresh(self):
        if self.task_center is None:
            self._tasks = []
        else:
            self._tasks = self.task_center.all_tasks()
        self.table.setRowCount(0)
        for task in self._tasks:
            row = self.table.rowCount()
            self.table.insertRow(row)
            status = str(task.get("status") or "")
            status_text = {
                "running": tr("进行中", "Running"),
                "success": tr("成功", "Success"),
                "failed": tr("失败", "Failed"),
                "cancelled": tr("已取消", "Cancelled"),
            }.get(status, status)
            detail = str(task.get("error") or task.get("message") or "")
            if status == "running":
                total = int(task.get("total") or 0)
                current = int(task.get("current") or 0)
                if total > 0:
                    detail = f"{current}/{total} · {detail}" if detail else f"{current}/{total}"
                if task.get("cancel_requested"):
                    detail = tr("正在取消…", "Cancelling…") + ((" · " + detail) if detail else "")
            time_text = self._format_time(task.get("started_at"))
            values = [
                time_text,
                str(task.get("title") or ""),
                status_text,
                detail,
                str(task.get("output_dir") or ""),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if col == 0:
                    item.setData(Qt.UserRole, task)
                self.table.setItem(row, col, item)
        self.table.resizeRowsToContents()
        self._update_buttons()

    def _update_buttons(self):
        task = self._selected_task()
        self.btn_open.setEnabled(bool(task and task.get("output_dir")))

    def _selected_task(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        return item.data(Qt.UserRole) if item is not None else None

    def _open_selected(self):
        task = self._selected_task()
        output_dir = str(task.get("output_dir") or "") if task else ""
        if not output_dir:
            return
        if not os.path.exists(output_dir):
            target = os.path.dirname(output_dir) if os.path.isfile(output_dir) else output_dir
            if not os.path.exists(target):
                QMessageBox.warning(
                    self,
                    tr("目录不存在", "Folder Missing"),
                    tr(f"输出目录不存在：\n{output_dir}", f"The output folder does not exist:\n{output_dir}"),
                )
                return
        open_in_system_explorer(output_dir)

    def _clear_history(self):
        if self.task_center is not None:
            self.task_center.clear_history()

    def done(self, result):
        if self.task_center is not None:
            try:
                self.task_center.changed.disconnect(self._refresh)
            except Exception as exc:
                log_ignored("pt_ui/task_bar.py:TaskLogDialog.done", exc)
        super().done(result)
