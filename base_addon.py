# -*- coding: utf-8 -*-
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QKeySequence
from qgis.PyQt.QtWidgets import QShortcut, QWidget

# ``tr`` is re-exported here so addons need a single import line:
#     from base_addon import BaseAddon, tr
from i18n import current_language, language_label, set_language, tr  # noqa: F401

# Bumped whenever the addon contract changes.  ``main.py`` checks this marker
# before it reuses a cached ``base_addon`` module left behind by a plugin reload.
API_VERSION = 4


class BaseAddon:
    """Template that every hot-swappable addon inherits from.

    Shortcut contract
    -----------------
    Addons should create keyboard shortcuts through :meth:`register_shortcut`
    instead of building ``QShortcut`` objects directly.  The registry lets the
    Main window list, customise and conflict-check every module shortcut, and
    lets users override the keys without editing the module source:

        self.register_shortcut(
            "approve", tr("标记通过", "Approve"), "F8", self.on_approve
        )

    ``main.py`` injects ``self.shortcut_overrides`` (from
    ``workspace_config.json``) before ``setup_ui`` runs, so the effective key is
    already the user's choice when the shortcut is created.

    Optional workbench services injected by ``main.py`` before ``setup_ui``:

    - ``self.task_center``: start/update/finish long-running operations so they
      appear in the unified task status bar and operation log.  Modules may
      ignore it and keep working; older code should use
      ``getattr(self, "task_center", None)`` when supporting old callers.
    """

    _is_pro_addon = True
    title = tr("🧩 未命名模块", "🧩 Untitled addon")
    order = 99  # lower number = tab appears earlier

    def __init__(self, iface, dock_widget, plugin_dir):
        self.iface = iface
        self.dock_widget = dock_widget
        self.plugin_dir = plugin_dir
        # action_id -> user key; injected by main.py before setup_ui().
        self.shortcut_overrides = {}
        # action_id -> {"label", "default", "key", "context", "shortcut"}
        self._shortcuts = {}
        # Optional service injected by main.py; None when a module is tested
        # standalone or loaded by an older host.
        self.task_center = None

    # ------------------------------------------------------------------
    # Shortcut registry
    # ------------------------------------------------------------------
    def _shortcut_parent(self, context):
        if context == Qt.ApplicationShortcut:
            return self.iface.mainWindow()
        return self.dock_widget

    def _resolve_shortcut(self, action_id, default_key):
        override = self.shortcut_overrides.get(action_id)
        return default_key if override is None else str(override)

    def register_shortcut(
        self,
        action_id,
        label,
        default_key,
        callback,
        context=Qt.ApplicationShortcut,
        enabled=True,
    ):
        """Create a shortcut that can be re-bound from the Shortcut Settings dialog.

        ``action_id`` must be stable per module (e.g. ``"approve"``); it is the
        key used in ``workspace_config.json``.  ``label`` is the human readable
        action name shown in the settings table.
        """
        key_text = self._resolve_shortcut(action_id, default_key)
        sequence = QKeySequence.fromString(key_text, QKeySequence.PortableText) if key_text else QKeySequence()
        shortcut = QShortcut(sequence, self._shortcut_parent(context))
        shortcut.setContext(context)
        shortcut.setEnabled(bool(enabled and key_text))
        shortcut.activated.connect(callback)
        self._shortcuts[action_id] = {
            "label": label,
            "default": default_key,
            "key": key_text,
            "context": context,
            "shortcut": shortcut,
        }
        return shortcut

    def set_shortcut_enabled(self, action_id, enabled):
        entry = self._shortcuts.get(action_id)
        if not entry:
            return
        entry["shortcut"].setEnabled(bool(enabled and entry["key"]))

    def shortcut_key_text(self, action_id, default=""):
        entry = self._shortcuts.get(action_id)
        if not entry:
            return default
        return entry["shortcut"].key().toString(QKeySequence.NativeText) or entry["key"]

    def get_shortcut_specs(self):
        """Return the shortcuts registered by this module (for the settings UI)."""
        specs = []
        for action_id, entry in self._shortcuts.items():
            specs.append(
                {
                    "action_id": action_id,
                    "label": entry["label"],
                    "default": entry["default"],
                    "key": entry["shortcut"].key().toString(QKeySequence.PortableText),
                    "context": int(entry["context"]),
                    "enabled": entry["shortcut"].isEnabled(),
                }
            )
        return specs

    def clear_shortcuts(self):
        """Delete every shortcut owned by this module (safe to call twice)."""
        for entry in self._shortcuts.values():
            shortcut = entry.get("shortcut")
            if shortcut is None:
                continue
            try:
                shortcut.setEnabled(False)
                shortcut.deleteLater()
            except Exception:
                pass
        self._shortcuts.clear()

    # ------------------------------------------------------------------
    # Lifecycle hooks
    # ------------------------------------------------------------------
    def setup_ui(self, parent_widget: QWidget):
        """Draw this addon's interface inside ``parent_widget``."""
        pass

    def unload(self):
        """Release timers, shortcuts, threads and canvas markers.

        QGIS calls this on shutdown, and ``main.py`` calls it again before
        rebuilding the tabs on a language switch, so it must be safe to call
        more than once.
        """
        pass
