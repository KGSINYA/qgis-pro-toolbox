# -*- coding: utf-8 -*-
"""Reusable Qt widgets for the Pro Toolbox dock."""
import sys

from qgis.PyQt.QtCore import Qt, QMimeData
from qgis.PyQt.QtGui import QDrag
from qgis.PyQt.QtWidgets import QAbstractItemView, QDockWidget, QListWidget, QTabBar

from safe_log import log_ignored

try:
    from ..pt_core.constants import MIME_TAB_RELID
    from ..pt_core.helpers import _extract_py_urls
except ImportError:
    from pt_core.constants import MIME_TAB_RELID
    from pt_core.helpers import _extract_py_urls

def _apply_windows_taskbar_style(widget):
    """在 Windows 下为浮动窗口启用任务栏图标（归组到 QGIS 任务栏下，最小化不再缩到左下角）。"""
    if sys.platform != "win32" or widget is None:
        return
    try:
        import ctypes
        from ctypes import wintypes

        GWL_EXSTYLE = -20
        WS_EX_TOOLWINDOW = 0x00000080
        WS_EX_APPWINDOW = 0x00040000
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_NOZORDER = 0x0004
        SWP_FRAMECHANGED = 0x0020

        user32 = ctypes.windll.user32
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long
        user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        user32.SetWindowLongW.restype = ctypes.c_long
        user32.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_uint,
        ]
        user32.SetWindowPos.restype = wintypes.BOOL

        hwnd = int(widget.winId())
        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        new_style = (ex_style | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW
        if new_style != ex_style:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
            user32.SetWindowPos(
                hwnd, 0, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED,
            )
    except Exception as exc:
        log_ignored("pt_ui/widgets.py:_apply_windows_taskbar_style", exc)

class StatefulDockWidget(QDockWidget):
    """支持在隐藏或关闭时自动保存几何尺寸与停靠状态的 DockWidget。"""

    def __init__(self, plugin, title, parent=None):
        super().__init__(title, parent)
        self.plugin = plugin

    def closeEvent(self, event):
        self.plugin.save_window_state()
        super().closeEvent(event)

    def hideEvent(self, event):
        if not self.isMinimized():
            self.plugin.save_window_state()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        callback = getattr(self.plugin, "on_dock_resized", None)
        if callable(callback):
            try:
                callback()
            except Exception as exc:
                log_ignored("pt_ui/widgets.py:StatefulDockWidget.resizeEvent", exc)

class DraggableTabBar(QTabBar):
    """支持栏内左右拖拽排序及拖出归类的自定义 TabBar。"""

    def __init__(self, plugin, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self._drag_start_pos = None
        self._drag_tab_index = -1
        self.setMovable(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)
        self.tabMoved.connect(self.plugin.on_main_tab_reordered)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_start_pos = event.pos()
            self._drag_tab_index = self.tabAt(event.pos())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            event.buttons() & Qt.LeftButton
            and self._drag_start_pos is not None
            and self._drag_tab_index >= 0
        ):
            pos = event.pos()
            if pos.x() < -12 or pos.y() < -18 or pos.y() > self.height() + 18:
                idx = self.currentIndex() if self.currentIndex() >= 0 else self._drag_tab_index
                rel_id = self.plugin.get_tab_rel_id(idx)
                if rel_id:
                    self._drag_start_pos = None
                    self._drag_tab_index = -1
                    drag = QDrag(self)
                    mime = QMimeData()
                    mime.setData(MIME_TAB_RELID, rel_id.encode("utf-8"))
                    mime.setText(rel_id)
                    drag.setMimeData(mime)
                    drag.exec_(Qt.MoveAction)
                    return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_start_pos = None
        self._drag_tab_index = -1
        super().mouseReleaseEvent(event)

    def _on_context_menu(self, pos):
        idx = self.tabAt(pos)
        rel_id = self.plugin.get_tab_rel_id(idx) if idx >= 0 else None
        if rel_id:
            self.plugin.show_module_tab_context_menu(rel_id, self.mapToGlobal(pos))

class DropSidebarList(QListWidget):
    """支持模块拖拽归类及外部 .py 拖入安装的侧边栏。"""

    def __init__(self, plugin, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.plugin.on_sidebar_context_menu)
        self.itemDoubleClicked.connect(self.plugin.on_sidebar_item_double_clicked)

    def _can_accept(self, mime):
        return mime.hasFormat(MIME_TAB_RELID) or mime.hasUrls()

    def dragEnterEvent(self, event):
        if self._can_accept(event.mimeData()):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if self._can_accept(event.mimeData()):
            item = self.itemAt(event.pos())
            if item:
                self.setCurrentItem(item)
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        item = self.itemAt(event.pos())
        nav_id = item.data(Qt.UserRole) if item else "cat:__root__"
        mime = event.mimeData()

        if mime.hasFormat(MIME_TAB_RELID):
            rel_id = bytes(mime.data(MIME_TAB_RELID)).decode("utf-8")
            self.plugin.handle_module_dropped_to_nav(rel_id, nav_id)
            event.acceptProposedAction()
            return

        py_files = _extract_py_urls(mime)
        if py_files:
            self.plugin.handle_external_py_dropped(py_files, nav_id)
            event.acceptProposedAction()
            return

        super().dropEvent(event)
