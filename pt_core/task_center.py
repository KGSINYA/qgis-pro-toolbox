# -*- coding: utf-8 -*-
"""Thread-safe task registry shared by the workbench status bar and addons."""

import datetime
import threading
import uuid

from qgis.PyQt.QtCore import QObject, pyqtSignal


def _now():
    return datetime.datetime.now()


class TaskHandle:
    """Cooperative handle passed to a task producer."""

    def __init__(self, center, task_id):
        self._center = center
        self.task_id = task_id

    def set_progress(self, current=0, total=None, message=None):
        self._center.update_task(self.task_id, current=current, total=total, message=message)

    def set_message(self, message):
        self._center.update_task(self.task_id, message=message)

    def set_output_dir(self, output_dir):
        self._center.update_task(self.task_id, output_dir=output_dir)

    def is_cancelled(self):
        return self._center.is_cancel_requested(self.task_id)

    def finish_success(self, message="", output_dir=None):
        self._center.finish_task(
            self.task_id, "success", message=message, output_dir=output_dir
        )

    def finish_failed(self, error="", message="", output_dir=None):
        self._center.finish_task(
            self.task_id, "failed", message=message, error=error, output_dir=output_dir
        )

    def finish_cancelled(self, message=""):
        self._center.finish_task(self.task_id, "cancelled", message=message)


class TaskCenter(QObject):
    """Stores active tasks and recent completed tasks for UI/log consumption."""

    changed = pyqtSignal()
    historyChanged = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lock = threading.RLock()
        self._active = {}
        self._history = []
        self._max_history = 60
        self._seq = 0

    def _next_id(self):
        self._seq += 1
        return "task-%d-%s" % (self._seq, uuid.uuid4().hex[:6])

    @staticmethod
    def _public(record):
        if not isinstance(record, dict):
            return None
        return {key: value for key, value in record.items() if not key.startswith("_")}

    def _emit_changed(self):
        try:
            self.changed.emit()
        except RuntimeError:
            pass

    def start_task(
        self,
        title,
        kind="generic",
        total=0,
        cancellable=True,
        output_dir="",
        message="",
        cancel_callback=None,
        source="",
    ):
        try:
            total = max(0, int(total or 0))
        except (TypeError, ValueError):
            total = 0
        task_id = self._next_id()
        record = {
            "id": task_id,
            "title": str(title or ""),
            "kind": str(kind or "generic"),
            "source": str(source or ""),
            "status": "running",
            "current": 0,
            "total": total,
            "progress": None,
            "message": str(message or ""),
            "error": "",
            "output_dir": str(output_dir or ""),
            "cancellable": bool(cancellable),
            "cancel_requested": False,
            "started_at": _now(),
            "finished_at": None,
            "_cancel_callback": cancel_callback,
        }
        with self._lock:
            self._active[task_id] = record
        self._emit_changed()
        return TaskHandle(self, task_id)

    def update_task(
        self,
        task_id,
        current=None,
        total=None,
        message=None,
        output_dir=None,
    ):
        changed = False
        with self._lock:
            record = self._active.get(task_id)
            if record is None:
                return
            if current is not None:
                try:
                    record["current"] = max(0, int(current))
                except (TypeError, ValueError):
                    pass
                changed = True
            if total is not None:
                try:
                    record["total"] = max(0, int(total))
                except (TypeError, ValueError):
                    pass
                changed = True
            if message is not None:
                record["message"] = str(message)
                changed = True
            if output_dir is not None:
                record["output_dir"] = str(output_dir)
                changed = True
            current_val = record.get("current", 0) or 0
            total_val = record.get("total", 0) or 0
            record["progress"] = (
                max(0.0, min(1.0, float(current_val) / float(total_val)))
                if total_val > 0
                else None
            )
        if changed:
            self._emit_changed()

    def is_cancel_requested(self, task_id):
        with self._lock:
            record = self._active.get(task_id)
            return bool(record and record.get("cancel_requested"))

    def request_cancel(self, task_id):
        callback = None
        marked = False
        with self._lock:
            record = self._active.get(task_id)
            if record is None or not record.get("cancellable"):
                return False
            if not record.get("cancel_requested"):
                record["cancel_requested"] = True
                marked = True
            callback = record.get("_cancel_callback")
        if marked:
            self._emit_changed()
        if callable(callback):
            try:
                callback()
            except Exception as exc:
                record_error = "Cancel callback failed: %s" % exc
                self.update_task(task_id, message=record_error)
        return True

    def finish_task(
        self,
        task_id,
        status="success",
        message="",
        error="",
        output_dir=None,
    ):
        with self._lock:
            record = self._active.pop(task_id, None)
            if record is None:
                return
            record["status"] = str(status)
            record["finished_at"] = _now()
            if message:
                record["message"] = str(message)
            if error:
                record["error"] = str(error)
            if output_dir is not None:
                record["output_dir"] = str(output_dir)
            if record.get("total", 0) > 0 and record.get("status") == "success":
                record["current"] = record["total"]
                record["progress"] = 1.0
            record.pop("_cancel_callback", None)
            self._history.insert(0, record)
            if len(self._history) > self._max_history:
                del self._history[self._max_history:]
        self._emit_changed()
        try:
            self.historyChanged.emit()
        except RuntimeError:
            pass

    def active_tasks(self):
        with self._lock:
            return [self._public(r) for r in self._active.values()]

    def history(self):
        with self._lock:
            return [self._public(r) for r in self._history]

    def all_tasks(self):
        return self.active_tasks() + self.history()

    def last_task(self):
        with self._lock:
            return self._public(self._history[0]) if self._history else None

    def clear_history(self):
        with self._lock:
            self._history = []
        self._emit_changed()
        try:
            self.historyChanged.emit()
        except RuntimeError:
            pass

    def export_history(self, limit=None):
        """Serialize completed tasks for workspace_config.json."""
        with self._lock:
            records = list(self._history[:limit] if limit else self._history)
        result = []
        for record in records:
            pub = self._public(record)
            if not isinstance(pub, dict) or not pub.get("title"):
                continue
            for key in ("started_at", "finished_at"):
                value = pub.get(key)
                if isinstance(value, datetime.datetime):
                    pub[key] = value.isoformat()
                elif value:
                    pub[key] = str(value)
                else:
                    pub[key] = ""
            result.append(pub)
        return result

    def load_history(self, records):
        """Restore completed tasks serialized by export_history()."""
        parsed = []
        if isinstance(records, list):
            for raw in records:
                if not isinstance(raw, dict) or not raw.get("title"):
                    continue
                status = str(raw.get("status") or "success")
                if status not in ("success", "failed", "cancelled"):
                    continue
                record = dict(raw)
                record["id"] = str(record.get("id") or self._next_id())
                record["title"] = str(record.get("title") or "")
                record["kind"] = str(record.get("kind") or "generic")
                record["source"] = str(record.get("source") or "")
                record["status"] = status
                try:
                    record["current"] = int(record.get("current") or 0)
                    record["total"] = int(record.get("total") or 0)
                except (TypeError, ValueError):
                    record["current"] = 0
                    record["total"] = 0
                record["progress"] = record.get("progress")
                record["message"] = str(record.get("message") or "")
                record["error"] = str(record.get("error") or "")
                record["output_dir"] = str(record.get("output_dir") or "")
                record["cancellable"] = bool(record.get("cancellable", True))
                record["cancel_requested"] = False
                for key in ("started_at", "finished_at"):
                    value = record.get(key)
                    if isinstance(value, str) and value:
                        try:
                            record[key] = datetime.datetime.fromisoformat(value)
                        except ValueError:
                            record[key] = _now() if key == "started_at" else None
                    elif not isinstance(value, datetime.datetime):
                        record[key] = _now() if key == "started_at" else None
                record.pop("_cancel_callback", None)
                parsed.append(record)
        with self._lock:
            self._history = parsed[:self._max_history]
        self._emit_changed()

    def request_cancel_all(self):
        for record in self.active_tasks():
            if record.get("cancellable") and not record.get("cancel_requested"):
                self.request_cancel(record["id"])
