# -*- coding: utf-8 -*-
"""Dictionary-driven attribute filling for Pro Toolbox.

Load a lookup table (CSV or XLSX), map lookup-table columns to layer fields
(optionally in fill groups, e.g. before/after for change detection), fill
selected features, set native QGIS ValueMap drop-downs, auto-fill newly
digitized features, and check a layer against the lookup table.
"""

import csv
import json
import math
import os
import re
import shutil
import zipfile
import xml.etree.ElementTree as ET

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QKeySequence
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QShortcut,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from qgis.core import (
    NULL,
    Qgis,
    QgsEditFormConfig,
    QgsEditorWidgetSetup,
    QgsFeatureRequest,
    QgsFields,
    QgsProject,
    QgsVectorLayer,
)

# Compatible with both the Pro Toolbox loader (which injects these globals)
# and a standalone import of this single file.
try:
    BaseAddon  # noqa: F821
except NameError:
    from base_addon import BaseAddon

try:
    tr  # noqa: F821
except NameError:
    def tr(zh, en=None):
        return zh

DEFAULT_GROUP = "默认"
GROUP_PRESETS = ("默认", "前时相", "后时相")


def _group_display(name):
    """Return the display label of a fill group (custom names pass through)."""
    key = name or DEFAULT_GROUP
    return {
        "默认": tr("默认", "Default"),
        "前时相": tr("前时相", "Before"),
        "后时相": tr("后时相", "After"),
    }.get(key, key)


def _group_key(text):
    """Map a displayed group label back to the stored canonical name."""
    text = (text or "").strip()
    return {
        "默认": "默认",
        "Default": "默认",
        "前时相": "前时相",
        "Before": "前时相",
        "后时相": "后时相",
        "After": "后时相",
    }.get(text, text)

# =====================================================================
# Helpers: pinyin initials (no third-party dependency), null checks, readers
# =====================================================================
_GBK_PINYIN_BOUNDS = [
    (0xB0A1, "a"), (0xB0C5, "b"), (0xB2C1, "c"), (0xB4EE, "d"),
    (0xB6EA, "e"), (0xB7A2, "f"), (0xB8C1, "g"), (0xB9FE, "h"),
    (0xBBF7, "j"), (0xBFA6, "k"), (0xC0AC, "l"), (0xC2E8, "m"),
    (0xC4C3, "n"), (0xC5B6, "o"), (0xC5BE, "p"), (0xC6DA, "q"),
    (0xC8BB, "r"), (0xC8F6, "s"), (0xCBFA, "t"), (0xCDDA, "w"),
    (0xCEF4, "x"), (0xD1B9, "y"), (0xD4D1, "z"),
]

def get_pinyin_initials(text):
    """Return the pinyin initials of Chinese characters plus ASCII letters/digits."""
    if not text:
        return ""
    out = []
    for ch in str(text):
        if ch.isascii():
            if ch.isalnum():
                out.append(ch.lower())
            continue
        try:
            b = ch.encode("gbk")
        except UnicodeEncodeError:
            continue
        if len(b) == 2:
            code = (b[0] << 8) + b[1]
            if 0xB0A1 <= code <= 0xD7F9:
                letter = ""
                for bound, py in _GBK_PINYIN_BOUNDS:
                    if code >= bound:
                        letter = py
                    else:
                        break
                if letter:
                    out.append(letter)
    return "".join(out)

def is_null_value(val):
    """Safely check whether a QGIS attribute value is empty/NULL."""
    if val is None:
        return True
    try:
        if val == NULL:
            return True
    except Exception:
        pass
    if hasattr(val, "isNull") and callable(val.isNull):
        try:
            if val.isNull():
                return True
        except Exception:
            pass
    return str(val).strip() == ""

def _cell_to_text(value):
    """Excel cell value -> text; 101.0 becomes "101"."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()

def _col_letters_to_index(letters):
    idx = 0
    for ch in letters:
        if "A" <= ch <= "Z":
            idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1

def _parse_cell_ref(ref):
    match = re.match(r"^([A-Z]+)(\d+)$", ref.upper())
    if not match:
        return 0, 0
    return int(match.group(2)) - 1, _col_letters_to_index(match.group(1))

def _read_xlsx_via_stdlib(filepath):
    """Read the first worksheet of an .xlsx file with the standard library."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(filepath, "r") as zf:
        shared_strings = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root_ss = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root_ss.findall("m:si", ns):
                texts = [t.text or "" for t in si.findall(".//m:t", ns)]
                shared_strings.append("".join(texts))

        sheet_candidates = sorted(
            n for n in zf.namelist()
            if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
        )
        if not sheet_candidates:
            return []

        root_sh = ET.fromstring(zf.read(sheet_candidates[0]))
        grid = {}
        max_row = 0
        max_col = 0

        for row_el in root_sh.findall(".//m:sheetData/m:row", ns):
            for c_el in row_el.findall("m:c", ns):
                ref = c_el.attrib.get("r", "")
                if not ref:
                    continue
                r_idx, c_idx = _parse_cell_ref(ref)
                c_type = c_el.attrib.get("t", "")
                val = ""
                if c_type == "s":
                    v_el = c_el.find("m:v", ns)
                    if v_el is not None and v_el.text is not None:
                        s_idx = int(v_el.text)
                        if 0 <= s_idx < len(shared_strings):
                            val = shared_strings[s_idx]
                elif c_type == "inlineStr":
                    texts = [t.text or "" for t in c_el.findall(".//m:t", ns)]
                    val = "".join(texts)
                else:
                    v_el = c_el.find("m:v", ns)
                    if v_el is not None and v_el.text is not None:
                        val = v_el.text
                        if re.match(r"^-?\d+\.0+$", val):
                            val = val.split(".", 1)[0]
                grid[(r_idx, c_idx)] = val.strip()
                max_row = max(max_row, r_idx)
                max_col = max(max_col, c_idx)

        # Expand merged cells so every covered cell shows the top-left value.
        for mc in root_sh.findall(".//m:mergeCells/m:mergeCell", ns):
            ref_range = mc.attrib.get("ref", "")
            if ":" not in ref_range:
                continue
            start_ref, end_ref = ref_range.split(":", 1)
            r1, c1 = _parse_cell_ref(start_ref)
            r2, c2 = _parse_cell_ref(end_ref)
            top_val = grid.get((r1, c1), "")
            for r in range(r1, r2 + 1):
                for c in range(c1, c2 + 1):
                    if not grid.get((r, c)):
                        grid[(r, c)] = top_val

        rows = []
        for r in range(max_row + 1):
            row_vals = [grid.get((r, c), "") for c in range(max_col + 1)]
            if any(v != "" for v in row_vals):
                rows.append(row_vals)
        return rows

def read_tabular_file(filepath):
    """Read .csv or .xlsx and return (headers, list_of_dict_rows)."""
    ext = os.path.splitext(filepath)[1].lower()
    raw_rows = []

    if ext == ".xlsx":
        try:
            import openpyxl
            wb = openpyxl.load_workbook(filepath, data_only=True)
            ws = wb.active
            merged_map = {}
            for rng in ws.merged_cells.ranges:
                top_str = _cell_to_text(ws.cell(rng.min_row, rng.min_col).value)
                for r in range(rng.min_row, rng.max_row + 1):
                    for c in range(rng.min_col, rng.max_col + 1):
                        merged_map[(r, c)] = top_str
            for r_idx in range(1, ws.max_row + 1):
                row_vals = []
                for c_idx in range(1, ws.max_column + 1):
                    value = ws.cell(r_idx, c_idx).value
                    if value is None and (r_idx, c_idx) in merged_map:
                        row_vals.append(merged_map[(r_idx, c_idx)])
                    else:
                        row_vals.append(_cell_to_text(value))
                if any(x != "" for x in row_vals):
                    raw_rows.append(row_vals)
            wb.close()
        except ImportError:
            raw_rows = _read_xlsx_via_stdlib(filepath)
    else:
        decoded = False
        for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
            try:
                with open(filepath, "r", encoding=enc, newline="") as f:
                    raw_rows = [
                        [c.strip() for c in row]
                        for row in csv.reader(f)
                        if any(c.strip() for c in row)
                    ]
                decoded = True
                break
            except UnicodeDecodeError:
                continue
        if not decoded:
            raise ValueError(tr(
                "无法识别 CSV 文件编码，请另存为 UTF-8。",
                "Unsupported CSV encoding. Please save as UTF-8.",
            ))

    if len(raw_rows) < 2:
        return [], []

    # Empty headers get a placeholder name; duplicate headers get _2, _3...
    headers = []
    for i, h in enumerate(raw_rows[0]):
        name = h or "Col_%d" % (i + 1)
        base, n = name, 2
        while name in headers:
            name = "%s_%d" % (base, n)
            n += 1
        headers.append(name)

    records = []
    for row in raw_rows[1:]:
        padded = row + [""] * max(0, len(headers) - len(row))
        records.append({headers[i]: padded[i] for i in range(len(headers))})
    return headers, records

# =====================================================================
# Addon: dictionary stamping
# =====================================================================
class DictAttributePainterAddon(BaseAddon):
    _is_pro_addon = True
    order = 42
    title = tr("🏷️ 快捷填属性", "🏷️ Quick Fill")

    # Only used by the "Guess" button to suggest mappings.
    KEY_FIELD_HINTS = ("dlbm", "code", "class_code", "type_code", "bm", "编码", "地类编码")
    VAL_FIELD_HINTS = ("dlmc", "name", "class_name", "type_name", "mc", "名称", "地类名称")
    CATEGORY_FIELD_HINTS = ("dlfl", "category", "fl", "类别", "分类", "一级类")

    def __init__(self, iface, dock_widget, plugin_dir):
        super().__init__(iface, dock_widget, plugin_dir)
        self.dicts_dir = os.path.join(self.plugin_dir, "dicts")
        os.makedirs(self.dicts_dir, exist_ok=True)
        self.cfg_path = os.path.join(self.dicts_dir, "_painter_config.json")
        self.painter_cfg = self._load_painter_cfg()

        self.headers = []
        self.raw_records = []
        self.dict_items = []       # [{"sig", "label", "row", "search"}]
        self.active_item = None
        self._auto_layer = None
        self._watched_layer = None
        self._saved_suppress = {}  # {layer_id: original suppress enum}
        self._is_stamping = False
        self._local_shortcuts = []
        self._qa_rows = []
        self._qa_items = []
        self._qa_layer_id = ""
        self._mapping_loading = False

    # -----------------------------------------------------------------
    # Configuration
    # -----------------------------------------------------------------
    def _load_painter_cfg(self):
        default = {"last_dict": "", "dict_settings": {}, "enabled": True}
        if os.path.exists(self.cfg_path):
            try:
                with open(self.cfg_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    default.update(data)
            except Exception:
                # Keep a copy of the broken file so the next save can't destroy it.
                try:
                    shutil.copy2(self.cfg_path, self.cfg_path + ".broken.json")
                except Exception:
                    pass
        if not isinstance(default.get("dict_settings"), dict):
            default["dict_settings"] = {}
        return default

    def _save_painter_cfg(self):
        tmp_path = self.cfg_path + ".tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(self.painter_cfg, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.cfg_path)
        except Exception:
            pass

    def _current_dict_name(self):
        combo = getattr(self, "combo_dict", None)
        return (combo.currentData() or "") if combo is not None else ""

    def _get_dict_setting(self, dict_name=None):
        name = dict_name or self._current_dict_name()
        all_settings = self.painter_cfg.get("dict_settings")
        if not isinstance(all_settings, dict):
            all_settings = {}
            self.painter_cfg["dict_settings"] = all_settings
        setting = all_settings.get(name)
        if not isinstance(setting, dict):
            setting = {}
            all_settings[name] = setting
        return setting

    # -----------------------------------------------------------------
    # UI
    # -----------------------------------------------------------------
    def setup_ui(self, container_widget):
        root_layout = QVBoxLayout(container_widget)
        root_layout.setContentsMargins(6, 6, 6, 6)
        root_layout.setSpacing(6)

        switch_bar = QHBoxLayout()
        self.chk_enabled = QCheckBox(tr("启用快捷填属性", "Enable Quick Fill"))
        self.chk_enabled.setChecked(bool(self.painter_cfg.get("enabled", True)))
        self.chk_enabled.setStyleSheet("font-weight: bold;")
        self.chk_enabled.setToolTip(tr(
            "只控制本模块。关闭后，本模块不会改动任何图层属性："
            "填写按钮、快捷键、边画边填、下拉菜单设置、查错修改都会停用。"
            "分类表和对应关系仍可查看和设置。",
            "Only affects this module. When off, it never changes layer attributes: "
            "fill buttons, shortcuts, auto-fill, drop-down setup and fixes are disabled. "
            "You can still browse the table and edit the mapping.",
        ))
        self.lbl_enabled_state = QLabel()
        switch_bar.addWidget(self.chk_enabled)
        switch_bar.addWidget(self.lbl_enabled_state, 1)
        root_layout.addLayout(switch_bar)

        top_box = QGroupBox(tr(
            "1. 选择分类表、图层，设置填写对应关系",
            "1. Lookup table, layer and column mapping",
        ))
        top_grid = QGridLayout(top_box)
        top_grid.setContentsMargins(6, 8, 6, 6)
        top_grid.setSpacing(5)

        top_grid.addWidget(QLabel(tr("分类表:", "Lookup table:")), 0, 0)
        self.combo_dict = QComboBox()
        self.combo_dict.currentIndexChanged.connect(self._on_dict_selected)
        top_grid.addWidget(self.combo_dict, 0, 1, 1, 2)

        btn_bar = QHBoxLayout()
        btn_bar.setSpacing(4)
        btn_import = QPushButton(tr("📥 导入", "📥 Import"))
        btn_import.setToolTip(tr(
            "把 Excel 或 CSV 分类表导入到插件的 dicts 文件夹",
            "Import an Excel or CSV table into the plugin's dicts folder",
        ))
        btn_import.clicked.connect(self._import_dict_file)

        btn_sample = QPushButton(tr("📄 示例", "📄 Sample"))
        btn_sample.setToolTip(tr("生成一份示例分类表，方便马上试用", "Create a sample table to try it out"))
        btn_sample.clicked.connect(self._create_sample_dict)

        btn_cfg_io = QPushButton(tr("🔄 导出/导入设置", "🔄 Export/Import settings"))
        btn_cfg_io.setToolTip(tr(
            "把对应关系设置导出发给别人，或导入别人发来的设置",
            "Share your mapping settings or import someone else's",
        ))
        btn_cfg_io.clicked.connect(self._sync_team_config)

        btn_bar.addWidget(btn_import)
        btn_bar.addWidget(btn_sample)
        btn_bar.addWidget(btn_cfg_io)
        top_grid.addLayout(btn_bar, 0, 3)

        top_grid.addWidget(QLabel(tr("填写的图层:", "Target layer:")), 1, 0)
        self.lbl_layer = QLabel(tr(
            "(请先在左侧图层列表选中一个矢量图层)",
            "(Select a vector layer in the layer panel first)",
        ))
        self.lbl_layer.setStyleSheet("font-weight: bold; color: #1565C0;")
        top_grid.addWidget(self.lbl_layer, 1, 1, 1, 2)

        self.btn_inject = QPushButton(tr("📋 设为图层下拉菜单", "📋 Use as layer drop-down"))
        self.btn_inject.setToolTip(tr(
            "把对应关系里每个图层列都设成 QGIS 下拉菜单，选项来自分类表对应的列",
            "Turn every mapped layer field into a QGIS drop-down using its lookup column",
        ))
        self.btn_inject.setStyleSheet(
            "background: #E3F2FD; color: #0D47A1; font-weight: bold; padding: 3px 8px;"
        )
        self.btn_inject.clicked.connect(self._inject_native_valuemap)
        top_grid.addWidget(self.btn_inject, 1, 3)

        map_label = QLabel(tr(
            "填写对应关系：每行把分类表的一列填进图层的一列。"
            "做变化检测时，把前时相、后时相的列分到不同的“填写组”。",
            "Column mapping: each row fills one layer field from one lookup column. "
            "For change detection, put before/after fields in different fill groups.",
        ))
        map_label.setWordWrap(True)
        map_label.setToolTip(tr(
            "例如：编号 → QDLBM（前时相），名称 → QDLMC（前时相），"
            "编号 → HDLBM（后时相），名称 → HDLMC（后时相）。",
            "Example: Code → QDLBM (before), Name → QDLMC (before), "
            "Code → HDLBM (after), Name → HDLMC (after).",
        ))
        top_grid.addWidget(map_label, 2, 0, 1, 4)

        self.tbl_mapping = QTableWidget(0, 4)
        self.tbl_mapping.setHorizontalHeaderLabels([
            tr("分类表的列", "Lookup column"),
            tr("图层的列", "Layer field"),
            tr("填写组", "Fill group"),
            "",
        ])
        header = self.tbl_mapping.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tbl_mapping.setColumnWidth(2, 90)
        self.tbl_mapping.verticalHeader().setVisible(False)
        self.tbl_mapping.setSelectionMode(QAbstractItemView.NoSelection)
        self.tbl_mapping.setMinimumHeight(90)
        self.tbl_mapping.setMaximumHeight(150)
        top_grid.addWidget(self.tbl_mapping, 3, 0, 1, 3)

        map_btns = QVBoxLayout()
        map_btns.setSpacing(3)
        self.btn_guess_mapping = QPushButton(tr("🪄 自动猜", "🪄 Guess"))
        self.btn_guess_mapping.setToolTip(tr(
            "按分类表列名和图层列名猜一组对应关系（会替换现在的设置，替换前会先问你）",
            "Guess mappings from column names (asks before replacing current rows)",
        ))
        self.btn_add_mapping = QPushButton(tr("＋ 加一行", "+ Add row"))
        self.btn_guess_mapping.clicked.connect(lambda checked=False: self._reset_mapping_rows())
        self.btn_add_mapping.clicked.connect(lambda checked=False: self._add_mapping_row())
        map_btns.addWidget(self.btn_guess_mapping)
        map_btns.addWidget(self.btn_add_mapping)
        map_btns.addStretch()
        top_grid.addLayout(map_btns, 3, 3)

        self.lbl_mapping_status = QLabel()
        self.lbl_mapping_status.setWordWrap(True)
        self.lbl_mapping_status.setStyleSheet("font-size: 11px;")
        top_grid.addWidget(self.lbl_mapping_status, 4, 0, 1, 4)

        root_layout.addWidget(top_box)

        self.sub_tabs = QTabWidget()
        self._build_stamp_tab()
        self._build_qa_tab()
        self.sub_tabs.addTab(self.tab_stamp, tr("✏️ 批量填与边画边填", "✏️ Batch fill & draw"))
        self.sub_tabs.addTab(self.tab_qa, tr("🔍 查错与批量修改", "🔍 Check & fix"))
        root_layout.addWidget(self.sub_tabs, 1)

        self.chk_enabled.toggled.connect(self._on_enabled_toggled)
        try:
            self.iface.currentLayerChanged.connect(self._on_active_layer_changed)
        except Exception:
            pass
        try:
            QgsProject.instance().layersWillBeRemoved.connect(self._on_layers_will_be_removed)
        except Exception:
            pass

        self._bind_quick_shortcuts()
        self._scan_dict_files()
        self._on_active_layer_changed(self.iface.activeLayer())
        self._apply_enabled_state()

    def _build_stamp_tab(self):
        self.tab_stamp = QWidget()
        layout = QVBoxLayout(self.tab_stamp)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        recent_frame = QFrame()
        recent_frame.setStyleSheet(
            "QFrame { background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 4px; }"
        )
        recent_v = QVBoxLayout(recent_frame)
        recent_v.setContentsMargins(6, 4, 6, 4)
        recent_v.setSpacing(4)
        lbl_rec = QLabel(tr(
            "⚡ 最近常用（点一下直接填进选中图形，快捷键 Alt+1 ~ Alt+5）：",
            "⚡ Recently used (click to fill selected shapes, or press Alt+1~5):",
        ))
        lbl_rec.setStyleSheet("color: #475569; font-size: 11px; border: none;")
        recent_v.addWidget(lbl_rec)

        self.recent_btn_layout = QHBoxLayout()
        self.recent_btn_layout.setSpacing(4)
        recent_v.addLayout(self.recent_btn_layout)
        layout.addWidget(recent_frame)

        self.edit_search = QLineEdit()
        self.edit_search.setClearButtonEnabled(True)
        self.edit_search.setPlaceholderText(tr(
            "搜分类表里任意一列，或拼音首字母（如 0101 / st / 耕地）...",
            "Search any lookup column or pinyin initials...",
        ))
        self.edit_search.textChanged.connect(self._refresh_item_list)
        layout.addWidget(self.edit_search)

        self.list_items = QListWidget()
        self.list_items.setAlternatingRowColors(True)
        self.list_items.currentItemChanged.connect(self._on_list_item_selected)
        self.list_items.itemDoubleClicked.connect(self._on_list_item_double_clicked)
        layout.addWidget(self.list_items, 1)

        stamp_bar = QHBoxLayout()
        self.lbl_active_stamp = QLabel(tr("当前已选: (未选择)", "Selected: (none)"))
        self.lbl_active_stamp.setStyleSheet("font-weight: bold; color: #2E7D32;")

        self.lbl_fill_group = QLabel(tr("本次填入:", "Fill group:"))
        self.combo_fill_group = QComboBox()
        self.combo_fill_group.setMinimumWidth(80)
        self.combo_fill_group.setToolTip(tr(
            "只填写属于这一组的图层列，Alt+Q 切换",
            "Only fill the layer fields of this group. Alt+Q to switch",
        ))
        self.combo_fill_group.currentIndexChanged.connect(self._on_fill_group_changed)

        self.btn_stamp = QPushButton(tr("✅ 填进选中图形", "✅ Fill selected shapes"))
        self.btn_stamp.setStyleSheet(
            "QPushButton { background: #1976D2; color: white; font-weight: bold;"
            " padding: 6px 14px; border-radius: 4px; }"
            "QPushButton:hover { background: #1565C0; }"
            "QPushButton:disabled { background: #B0BEC5; }"
        )
        self.btn_stamp.clicked.connect(lambda checked=False: self._stamp_selected_features())

        stamp_bar.addWidget(self.lbl_active_stamp, 1)
        stamp_bar.addWidget(self.lbl_fill_group)
        stamp_bar.addWidget(self.combo_fill_group)
        stamp_bar.addWidget(self.btn_stamp)
        layout.addLayout(stamp_bar)

        auto_bar = QHBoxLayout()
        self.chk_auto_stamp = QCheckBox(tr(
            "✏️ 画新图形时自动填当前已选项",
            "✏️ Auto-fill new shapes with the selected item",
        ))
        self.chk_auto_stamp.setToolTip(tr(
            "开启后，当前图层新画的图形会自动按“本次填入”这一组填写",
            "New shapes on the current layer are filled using the current fill group",
        ))
        self.chk_auto_stamp.toggled.connect(self._on_auto_stamp_toggled)
        auto_bar.addWidget(self.chk_auto_stamp)
        auto_bar.addStretch()
        layout.addLayout(auto_bar)

        auto_opts = QHBoxLayout()
        self.chk_suppress_form = QCheckBox(tr("画完不弹窗", "Don't pop up the form"))
        self.chk_suppress_form.setChecked(True)
        self.chk_suppress_form.setToolTip(tr(
            "画完不弹属性窗口；取消勾选或关闭边画边填就恢复原设置",
            "Don't show the attribute form after drawing; restored when turned off",
        ))
        self.chk_suppress_form.toggled.connect(self._sync_form_suppress_state)

        self.chk_only_empty = QCheckBox(tr("只填空着的列", "Only fill empty fields"))
        self.chk_only_empty.setChecked(bool(self.painter_cfg.get("auto_only_empty", True)))
        self.chk_only_empty.setToolTip(tr(
            "勾选后，边画边填只填新图形里还空着的列。分割图形、复制粘贴、"
            "撤销删除得到的图形本来就有属性，不会被改掉。",
            "Only fill fields that are still empty. Shapes created by split, paste or "
            "undo already have attributes and won't be overwritten.",
        ))
        self.chk_only_empty.toggled.connect(self._on_only_empty_toggled)

        auto_opts.addWidget(self.chk_suppress_form)
        auto_opts.addWidget(self.chk_only_empty)
        auto_opts.addStretch()
        layout.addLayout(auto_opts)

    def _build_qa_tab(self):
        self.tab_qa = QWidget()
        layout = QVBoxLayout(self.tab_qa)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        qa_top = QHBoxLayout()
        self.btn_scan = QPushButton(tr("🔍 检查当前图层", "🔍 Check current layer"))
        self.btn_scan.setStyleSheet(
            "background: #F57C00; color: white; font-weight: bold; padding: 5px 12px; border-radius: 4px;"
        )
        self.btn_scan.setToolTip(tr("只读检查，不会改动图层", "Read-only check, changes nothing"))
        self.btn_scan.clicked.connect(lambda checked=False: self._run_qa_scan())

        self.btn_align = QPushButton(tr("🔗 自动对齐其他列", "🔗 Align other columns"))
        self.btn_align.setToolTip(tr(
            "每个填写组按第一行对应关系（比如编号）在分类表里找到同一行，"
            "再把这一组的其他列改成分类表里的值。第一行最好用不会重复的编号列。",
            "For each fill group, use its first mapping row (e.g. the code) to find the lookup row, "
            "then align the group's other fields. The first row should be a unique code column.",
        ))
        self.btn_align.clicked.connect(lambda checked=False: self._align_other_columns())

        self.lbl_qa_summary = QLabel()
        self.lbl_qa_summary.setWordWrap(True)

        qa_top.addWidget(self.btn_scan)
        qa_top.addWidget(self.btn_align)
        qa_top.addStretch()
        layout.addLayout(qa_top)
        layout.addWidget(self.lbl_qa_summary)

        self.tbl_qa = QTableWidget(0, 3)
        self.tbl_qa.setHorizontalHeaderLabels([
            tr("填错或漏填的内容", "Wrong or missing value"),
            tr("图形数量", "Shapes"),
            tr("问题类型", "Issue"),
        ])
        self.tbl_qa.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_qa.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl_qa.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tbl_qa.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_qa.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_qa.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_qa.itemSelectionChanged.connect(self._on_qa_row_selected)
        layout.addWidget(self.tbl_qa, 1)

        fix_bar = QHBoxLayout()
        fix_bar.addWidget(QLabel(tr("统一改成:", "Replace with:")))
        self.combo_qa_target = QComboBox()
        fix_bar.addWidget(self.combo_qa_target, 1)

        self.btn_fix = QPushButton(tr("✨ 批量改好选中这一行", "✨ Fix this row"))
        self.btn_fix.setStyleSheet(
            "background: #2E7D32; color: white; font-weight: bold; padding: 5px 10px; border-radius: 4px;"
        )
        self.btn_fix.clicked.connect(lambda checked=False: self._fix_selected_qa_group())
        fix_bar.addWidget(self.btn_fix)
        layout.addLayout(fix_bar)

        self._clear_qa_results()

    # -----------------------------------------------------------------
    # Enable switch (this module only)
    # -----------------------------------------------------------------
    def _is_enabled(self):
        chk = getattr(self, "chk_enabled", None)
        return bool(chk is not None and chk.isChecked())

    def _require_enabled(self):
        if self._is_enabled():
            return True
        self._push_msg(
            tr("快捷填属性已关闭", "Quick Fill is off"),
            tr("先勾选面板顶部的“启用快捷填属性”", "Tick \"Enable Quick Fill\" at the top first"),
            Qgis.Warning,
        )
        return False

    def _on_enabled_toggled(self, checked):
        self.painter_cfg["enabled"] = bool(checked)
        self._save_painter_cfg()
        self._apply_enabled_state()

    def _apply_enabled_state(self):
        on = self._is_enabled()
        if not on and self.chk_auto_stamp.isChecked():
            self.chk_auto_stamp.setChecked(False)  # disconnects and restores the form
        for widget in (self.btn_stamp, self.btn_inject, self.btn_fix,
                       self.btn_align, self.chk_auto_stamp):
            widget.setEnabled(on)
        for i in range(self.recent_btn_layout.count()):
            widget = self.recent_btn_layout.itemAt(i).widget()
            if isinstance(widget, QPushButton):
                widget.setEnabled(on)
        if on:
            self.lbl_enabled_state.setText(tr("● 已启用：可以填写和修改属性", "● On: can fill and fix attributes"))
            self.lbl_enabled_state.setStyleSheet("color: #2E7D32;")
        else:
            self.lbl_enabled_state.setText(tr(
                "● 已关闭：本模块不会改动任何图层属性",
                "● Off: this module won't change any attributes",
            ))
            self.lbl_enabled_state.setStyleSheet("color: #B71C1C;")

    def _on_only_empty_toggled(self, checked):
        self.painter_cfg["auto_only_empty"] = bool(checked)
        self._save_painter_cfg()

    # -----------------------------------------------------------------
    # Shortcut wiring (works with the BaseAddon registry or standalone)
    # -----------------------------------------------------------------
    def _bind_quick_shortcuts(self):
        self._clear_local_shortcuts()
        for idx in range(5):
            self._bind_one_shortcut(
                "quick_stamp_%d" % (idx + 1),
                tr("快速填写 Alt+%d" % (idx + 1), "Quick fill Alt+%d" % (idx + 1)),
                "Alt+%d" % (idx + 1),
                lambda checked=False, slot=idx: self._trigger_recent_shortcut(slot),
            )
        self._bind_one_shortcut(
            "switch_fill_group",
            tr("切换填写组", "Switch fill group"),
            "Alt+Q",
            lambda checked=False: self._cycle_fill_group(),
        )

    def _bind_one_shortcut(self, key, label, seq, callback):
        register = getattr(self, "register_shortcut", None)
        if callable(register):
            try:
                register(key, label, seq, callback, Qt.WindowShortcut)
                return
            except Exception:
                pass
        sc = QShortcut(QKeySequence(seq), self.dock_widget)
        sc.setContext(Qt.WindowShortcut)
        sc.activated.connect(callback)
        self._local_shortcuts.append(sc)

    def _clear_local_shortcuts(self):
        for sc in self._local_shortcuts:
            try:
                sc.setKey(QKeySequence())
                sc.deleteLater()
            except Exception:
                pass
        self._local_shortcuts.clear()

    def _trigger_recent_shortcut(self, slot_idx):
        if not self._require_enabled():
            return
        sigs = self._recent_sigs()
        if not (0 <= slot_idx < len(sigs)):
            return
        match = next((it for it in self.dict_items if it["sig"] == sigs[slot_idx]), None)
        if match:
            self._set_active_item(match)
            self._stamp_selected_features()

    # -----------------------------------------------------------------
    # Dictionary files
    # -----------------------------------------------------------------
    def _scan_dict_files(self, select_name=None):
        os.makedirs(self.dicts_dir, exist_ok=True)
        files = sorted(
            f for f in os.listdir(self.dicts_dir)
            if os.path.splitext(f)[1].lower() in (".xlsx", ".csv") and not f.startswith("~")
        )
        self.combo_dict.blockSignals(True)
        self.combo_dict.clear()
        for f in files:
            self.combo_dict.addItem(f, f)
        target = select_name or self.painter_cfg.get("last_dict", "")
        if target in files:
            self.combo_dict.setCurrentIndex(files.index(target))
        self.combo_dict.blockSignals(False)

        if files:
            self._on_dict_selected(self.combo_dict.currentIndex())
        else:
            self.headers = []
            self.raw_records = []
            self._set_active_item(None)
            self._clear_qa_results()
            self._load_mapping_rows(self._get_active_vector_layer())

    def _import_dict_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self.dock_widget,
            tr("选择分类表（Excel 或 CSV）", "Choose a lookup table (Excel or CSV)"),
            "",
            "Table Files (*.xlsx *.csv)",
        )
        if not path:
            return
        fname = os.path.basename(path)
        dst = os.path.join(self.dicts_dir, fname)
        same_file = os.path.abspath(path) == os.path.abspath(dst)
        if not same_file and os.path.exists(dst):
            ans = QMessageBox.question(
                self.dock_widget, tr("文件已存在", "File exists"),
                tr("dicts 文件夹里已经有 %s，要用新文件替换吗？\n（这个分类表的对应关系设置会保留）" % fname,
                   "%s already exists in the dicts folder. Replace it?\n(Its mapping settings are kept)" % fname),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if ans != QMessageBox.Yes:
                return
        try:
            if not same_file:
                shutil.copy2(path, dst)
            self._scan_dict_files(select_name=fname)
            self._push_msg(tr("分类表已导入", "Lookup table imported"), fname, Qgis.Success)
        except Exception as exc:
            QMessageBox.critical(self.dock_widget, tr("导入失败", "Import Failed"), str(exc))

    def _create_sample_dict(self):
        fname = tr("示例_分类表.csv", "sample_lookup.csv")
        sample_path = os.path.join(self.dicts_dir, fname)
        if os.path.exists(sample_path):
            # Don't overwrite a sample the user may have edited.
            self._scan_dict_files(select_name=fname)
            return
        rows = [
            [tr("分类", "Category"), tr("编号", "Code"), tr("名称", "Name")],
            [tr("耕地", "Cropland"), "0101", tr("水田", "Paddy field")],
            [tr("耕地", "Cropland"), "0102", tr("水浇地", "Irrigated land")],
            [tr("耕地", "Cropland"), "0103", tr("旱地", "Dry land")],
            [tr("园地", "Garden"), "0201", tr("果园", "Orchard")],
            [tr("园地", "Garden"), "0202", tr("茶园", "Tea plantation")],
            [tr("林地", "Woodland"), "0301", tr("乔木林地", "Arbor woodland")],
            [tr("林地", "Woodland"), "0305", tr("灌木林地", "Shrubland")],
            [tr("林地", "Woodland"), "0307", tr("其他林地", "Other woodland")],
            [tr("草地", "Grassland"), "0401", tr("天然牧草地", "Natural grassland")],
            [tr("草地", "Grassland"), "0404", tr("其他草地", "Other grassland")],
            [tr("建设用地", "Construction land"), "0701", tr("城镇住宅用地", "Urban residential land")],
            [tr("建设用地", "Construction land"), "0702", tr("农村宅基地", "Rural homestead")],
            [tr("水域", "Water"), "1101", tr("河流水面", "River surface")],
            [tr("水域", "Water"), "1104", tr("坑塘水面", "Pond surface")],
        ]
        try:
            with open(sample_path, "w", encoding="utf-8-sig", newline="") as f:
                csv.writer(f).writerows(rows)
            self._scan_dict_files(select_name=fname)
            self._push_msg(tr("示例已生成", "Sample created"), sample_path, Qgis.Success)
        except Exception as exc:
            QMessageBox.critical(self.dock_widget, tr("创建失败", "Failed"), str(exc))

    def _on_dict_selected(self, _idx=None):
        fname = self._current_dict_name()
        self._set_active_item(None)
        self._clear_qa_results()
        self.headers, self.raw_records = [], []

        if fname:
            filepath = os.path.join(self.dicts_dir, fname)
            try:
                self.headers, self.raw_records = read_tabular_file(filepath)
            except Exception as exc:
                QMessageBox.warning(
                    self.dock_widget, tr("读取分类表失败", "Couldn't read the lookup table"), str(exc),
                )
            if not self.headers:
                self._push_msg(
                    tr("分类表是空的", "Empty lookup table"),
                    tr("%s 里至少要有表头和一行内容" % fname,
                       "%s needs a header row and at least one data row" % fname),
                    Qgis.Warning,
                )
            self.painter_cfg["last_dict"] = fname
            setting = self._get_dict_setting(fname)
            for stale in ("group_col", "key_col", "val_col", "recent_keys"):
                setting.pop(stale, None)
            self._save_painter_cfg()

        # Saved mappings are kept even if the file failed to load.
        self._load_mapping_rows(self._get_active_vector_layer())

    # -----------------------------------------------------------------
    # Item list and recent stamps
    # -----------------------------------------------------------------
    def _display_sources(self, group):
        """Lookup columns shown in the list: the group's mapped sources."""
        sources = self._group_sources(group)
        return sources or list(self.headers[:3])

    @staticmethod
    def _row_sig(row, sources):
        return "\x1f".join(str(row.get(s, "") or "").strip() for s in sources)

    def _build_items(self, group):
        """One item per distinct combination of the group's mapped values."""
        sources = self._display_sources(group)
        items = []
        seen = set()
        for row in self.raw_records:
            values = [str(row.get(s, "") or "").strip() for s in sources]
            if not any(values):
                continue
            sig = "\x1f".join(values)
            if sig in seen:
                continue
            seen.add(sig)
            all_text = [str(v or "").strip() for v in row.values() if str(v or "").strip()]
            search = " ".join(all_text).lower() + " " + " ".join(
                get_pinyin_initials(t) for t in all_text
            )
            items.append({
                "sig": sig,
                "label": " | ".join(v for v in values if v),
                "row": row,
                "search": search,
            })
        return items

    def _rebuild_dict_items(self):
        group = self._current_fill_group()
        self.dict_items = self._build_items(group)
        if self.active_item:
            sig = self._row_sig(self.active_item["row"], self._display_sources(group))
            match = next((it for it in self.dict_items if it["sig"] == sig), None)
            self._set_active_item(match)
        self._refresh_recent_buttons()
        self._refresh_item_list()

    def _refresh_item_list(self, *_args):
        kw = self.edit_search.text().strip().lower()
        active_sig = self.active_item["sig"] if self.active_item else None

        self.list_items.blockSignals(True)
        self.list_items.clear()
        current = None
        if not self.dict_items:
            hint = QListWidgetItem(tr(
                "(还没有内容：先导入分类表，再在上面添加对应关系)",
                "(Nothing yet: import a lookup table and add mappings above)",
            ))
            hint.setFlags(Qt.NoItemFlags)
            self.list_items.addItem(hint)
        for idx, it in enumerate(self.dict_items):
            if kw and kw not in it["search"]:
                continue
            item = QListWidgetItem(it["label"])
            item.setData(Qt.UserRole, idx)
            self.list_items.addItem(item)
            if it["sig"] == active_sig:
                current = item
        if current is not None:
            self.list_items.setCurrentItem(current)
        self.list_items.blockSignals(False)

    def _item_from_list(self, list_item):
        if list_item is None:
            return None
        idx = list_item.data(Qt.UserRole)
        if isinstance(idx, int) and 0 <= idx < len(self.dict_items):
            return self.dict_items[idx]
        return None

    def _on_list_item_selected(self, current, _prev):
        item = self._item_from_list(current)
        if item:
            self._set_active_item(item)

    def _on_list_item_double_clicked(self, list_item):
        item = self._item_from_list(list_item)
        if item:
            self._set_active_item(item)
            self._stamp_selected_features()

    def _set_active_item(self, item_dict):
        self.active_item = item_dict
        if not hasattr(self, "lbl_active_stamp"):
            return
        if not item_dict:
            self.lbl_active_stamp.setText(tr("当前已选: (未选择)", "Selected: (none)"))
            return
        self.lbl_active_stamp.setText(tr(
            "当前已选: %s" % item_dict["label"], "Selected: %s" % item_dict["label"],
        ))

    def _recent_sigs(self):
        if not self._current_dict_name():
            return []
        recent = self._get_dict_setting().get("recent")
        if not isinstance(recent, dict):
            return []
        sigs = recent.get(self._current_fill_group(), [])
        return [s for s in sigs if isinstance(s, str)] if isinstance(sigs, list) else []

    def _record_recent_usage(self, item):
        if not item or not self._current_dict_name():
            return
        setting = self._get_dict_setting()
        recent = setting.get("recent")
        if not isinstance(recent, dict):
            recent = {}
            setting["recent"] = recent
        group = self._current_fill_group()
        sigs = [s for s in recent.get(group, []) if s != item["sig"]]
        sigs.insert(0, item["sig"])
        recent[group] = sigs[:5]
        self._save_painter_cfg()
        self._refresh_recent_buttons()

    def _refresh_recent_buttons(self):
        while self.recent_btn_layout.count():
            child = self.recent_btn_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        by_sig = {it["sig"]: it for it in self.dict_items}
        enabled = self._is_enabled()
        shown = 0
        for it in (by_sig.get(s) for s in self._recent_sigs()):
            if not it:
                continue
            shown += 1
            label = it["label"]
            short = label if len(label) <= 8 else label[:8] + "…"
            btn = QPushButton("[%d] %s" % (shown, short))
            btn.setToolTip("Alt+%d: %s" % (shown, label))
            btn.setEnabled(enabled)
            btn.setStyleSheet(
                "QPushButton { background: #FFFFFF; border: 1px solid #94A3B8;"
                " border-radius: 3px; padding: 3px 6px; font-size: 11px; }"
                "QPushButton:hover { background: #DBEAFE; border-color: #2563EB; }"
            )
            btn.clicked.connect(
                lambda checked=False, d=it: (self._set_active_item(d), self._stamp_selected_features())
            )
            self.recent_btn_layout.addWidget(btn)

        if shown == 0:
            hint = QLabel(tr("(用过几次后，常用的会自动排在这里)", "(Frequently used items will appear here)"))
            hint.setStyleSheet("color: #94A3B8; font-size: 11px; border: none;")
            self.recent_btn_layout.addWidget(hint)
        self.recent_btn_layout.addStretch()# -----------------------------------------------------------------
    # Fill groups
    # -----------------------------------------------------------------
    def _current_fill_group(self):
        combo = getattr(self, "combo_fill_group", None)
        if combo is not None:
            data = combo.currentData()
            if data:
                return data
            return _group_key(combo.currentText()) or DEFAULT_GROUP
        return DEFAULT_GROUP

    def _group_sources(self, group):
        """Lookup columns mapped in this group, in table order, no duplicates."""
        out = []
        for r in self._mapping_rows_raw():
            if r["group"] == group and r["source"] in self.headers and r["source"] not in out:
                out.append(r["source"])
        return out

    def _refresh_fill_groups(self):
        groups = []
        for r in self._mapping_rows_raw():
            if r["group"] not in groups:
                groups.append(r["group"])
        if not groups:
            groups = [DEFAULT_GROUP]
        current = self.combo_fill_group.currentData() or self._current_fill_group()
        self.combo_fill_group.blockSignals(True)
        self.combo_fill_group.clear()
        for g in groups:
            self.combo_fill_group.addItem(_group_display(g), g)
        idx = self.combo_fill_group.findData(current)
        self.combo_fill_group.setCurrentIndex(idx if idx >= 0 else 0)
        self.combo_fill_group.blockSignals(False)
        visible = len(groups) > 1
        self.combo_fill_group.setVisible(visible)
        self.lbl_fill_group.setVisible(visible)

    def _on_fill_group_changed(self, *_args):
        self._rebuild_dict_items()

    def _cycle_fill_group(self):
        n = self.combo_fill_group.count()
        if n < 2:
            self._push_msg(
                tr("只有一个填写组", "Only one fill group"),
                tr("在对应关系表的“填写组”列里分出不同的组后才能切换",
                   "Use different names in the Fill group column to switch"),
                Qgis.Info,
            )
            return
        self.combo_fill_group.setCurrentIndex((self.combo_fill_group.currentIndex() + 1) % n)
        self._push_msg(tr("本次填入", "Fill group"), self.combo_fill_group.currentText(), Qgis.Info)

    # -----------------------------------------------------------------
    # Column mapping table: lookup column -> layer field (+ fill group)
    # -----------------------------------------------------------------
    def _mapping_rows_raw(self):
        """Every row as shown, including unfinished rows and missing fields."""
        rows = []
        tbl = getattr(self, "tbl_mapping", None)
        if tbl is None:
            return rows
        for r in range(tbl.rowCount()):
            s_cb, t_cb, g_cb = tbl.cellWidget(r, 0), tbl.cellWidget(r, 1), tbl.cellWidget(r, 2)
            rows.append({
                "source": (s_cb.currentData() or "") if s_cb else "",
                "target": (t_cb.currentData() or "") if t_cb else "",
                "group": _group_key(g_cb.currentText() if g_cb else "") or DEFAULT_GROUP,
            })
        return rows

    @staticmethod
    def _blocked_origins():
        bad = []
        for name in ("OriginJoin", "OriginExpression"):
            v = getattr(QgsFields, name, None)
            if v is not None:
                bad.append(v)
        fo = getattr(Qgis, "FieldOrigin", None)
        if fo is not None:
            for name in ("Join", "Expression"):
                v = getattr(fo, name, None)
                if v is not None:
                    bad.append(v)
        return bad

    def _fillable_fields(self, layer):
        """{field name: index} for fields this module may write to."""
        out = {}
        if layer is None:
            return out
        try:
            fields = layer.fields()
            pk = set(layer.primaryKeyAttributes())
        except RuntimeError:
            return out
        bad = self._blocked_origins()
        for i in range(fields.count()):
            if i in pk:
                continue
            try:
                if fields.fieldOrigin(i) in bad:
                    continue
            except Exception:
                pass
            out[fields.at(i).name()] = i
        return out

    def _valid_rows(self, layer=None, group=None):
        """[(source, target, group, field_index)] that can really be written."""
        if layer is None:
            layer = self._get_active_vector_layer()
        if layer is None:
            return []
        fillable = self._fillable_fields(layer)
        rows = self._mapping_rows_raw()
        counts = {}
        for r in rows:
            if r["target"]:
                counts[r["target"]] = counts.get(r["target"], 0) + 1
        out = []
        for r in rows:
            if group is not None and r["group"] != group:
                continue
            if (r["source"] in self.headers and r["target"] in fillable
                    and counts.get(r["target"]) == 1):
                out.append((r["source"], r["target"], r["group"], fillable[r["target"]]))
        return out

    def _make_target_combo(self, layer, target):
        cb = QComboBox()
        cb.addItem(tr("(不填)", "(Do not fill)"), "")
        fillable = self._fillable_fields(layer)
        for name in fillable:
            cb.addItem(name, name)
        if target and cb.findData(target) < 0:
            try:
                all_names = [f.name() for f in layer.fields()] if layer else []
            except RuntimeError:
                all_names = []
            if target in all_names:
                note = tr("[不能填写]", "[read-only]")
            else:
                note = tr("[当前图层没有]", "[not in layer]")
            cb.addItem("%s %s" % (target, note), target)
        if target:
            cb.setCurrentIndex(cb.findData(target))
        cb.currentIndexChanged.connect(self._on_mapping_changed)
        return cb

    def _make_group_combo(self, group):
        cb = QComboBox()
        cb.setEditable(True)
        names = list(GROUP_PRESETS)
        for r in self._mapping_rows_raw():
            if r["group"] not in names:
                names.append(r["group"])
        for name in names:
            cb.addItem(_group_display(name), name)
        cb.setCurrentText(_group_display(group or DEFAULT_GROUP))
        cb.setToolTip(tr(
            "同一组的列一起填写；可以直接输入新组名",
            "Fields in one group are filled together; type a new name to add a group",
        ))
        cb.currentIndexChanged.connect(self._on_mapping_changed)
        cb.lineEdit().editingFinished.connect(self._on_mapping_changed)
        return cb

    def _insert_mapping_row(self, source, target, group, layer):
        row = self.tbl_mapping.rowCount()
        self.tbl_mapping.insertRow(row)

        source_cb = QComboBox()
        source_cb.addItem(tr("(请选择)", "(Choose)"), "")
        for h in self.headers:
            source_cb.addItem(h, h)
        if source and source_cb.findData(source) < 0:
            source_cb.addItem(tr("%s [分类表里没有]" % source, "%s [not in table]" % source), source)
        if source:
            source_cb.setCurrentIndex(source_cb.findData(source))
        source_cb.currentIndexChanged.connect(self._on_mapping_changed)
        self.tbl_mapping.setCellWidget(row, 0, source_cb)

        self.tbl_mapping.setCellWidget(row, 1, self._make_target_combo(layer, target))
        self.tbl_mapping.setCellWidget(row, 2, self._make_group_combo(group))

        btn = QPushButton("✕")
        btn.setFixedWidth(26)
        btn.setToolTip(tr("删除这一行", "Remove this row"))
        btn.clicked.connect(lambda checked=False, b=btn: self._remove_mapping_row(b))
        self.tbl_mapping.setCellWidget(row, 3, btn)

    def _add_mapping_row(self, source="", target="", group=""):
        if not hasattr(self, "tbl_mapping"):
            return
        rows = self._mapping_rows_raw()
        if not group:
            group = rows[-1]["group"] if rows else self._current_fill_group()
        self._mapping_loading = True
        try:
            self._insert_mapping_row(source, target, group, self._get_active_vector_layer())
        finally:
            self._mapping_loading = False
        self._on_mapping_changed()

    def _remove_mapping_row(self, button):
        for r in range(self.tbl_mapping.rowCount()):
            if self.tbl_mapping.cellWidget(r, 3) == button:
                self.tbl_mapping.removeRow(r)
                break
        self._on_mapping_changed()

    def _save_mapping(self):
        name = self._current_dict_name()
        if not name or self._mapping_loading:
            return
        self._get_dict_setting(name)["column_mappings"] = self._mapping_rows_raw()
        self._save_painter_cfg()

    def _on_mapping_changed(self, *_args):
        if self._mapping_loading:
            return
        self._save_mapping()
        self._refresh_mapping_state()

    def _refresh_mapping_state(self):
        self._validate_mapping()
        self._refresh_fill_groups()
        self._rebuild_dict_items()

    def _mark_mapping_row(self, row, color):
        style = "QComboBox { background-color: %s; }" % color if color else ""
        for col in (0, 1):
            w = self.tbl_mapping.cellWidget(row, col)
            if w is not None:
                w.setStyleSheet(style)

    def _validate_mapping(self):
        """Colour problem rows and explain them under the table."""
        layer = self._get_active_vector_layer()
        fillable = self._fillable_fields(layer)
        try:
            all_names = [f.name() for f in layer.fields()] if layer else []
        except RuntimeError:
            all_names = []
        rows = self._mapping_rows_raw()
        counts = {}
        for r in rows:
            if r["target"]:
                counts[r["target"]] = counts.get(r["target"], 0) + 1

        notes = []
        usable = 0
        for n, r in enumerate(rows):
            problem, color = "", ""
            if not r["source"]:
                problem = tr("还没选分类表的列", "no lookup column chosen")
            elif r["source"] not in self.headers:
                problem = tr("分类表里没有“%s”这一列" % r["source"], "lookup table has no column \"%s\"" % r["source"])
                color = "#FFEBEE"
            elif not r["target"]:
                problem = tr("还没选图层的列", "no layer field chosen")
            elif counts.get(r["target"], 0) > 1:
                problem = tr("和其他行都填 %s，这几行都不生效" % r["target"],
                             "%s is used by several rows; all of them are ignored" % r["target"])
                color = "#FFCDD2"
            elif layer is None:
                pass
            elif r["target"] not in all_names:
                problem = tr("当前图层没有 %s（设置会保留，换回有这列的图层就能用）" % r["target"],
                             "current layer has no %s (kept for other layers)" % r["target"])
                color = "#FFF8E1"
            elif r["target"] not in fillable:
                problem = tr("%s 是主键、连接或虚拟字段，不能填" % r["target"],
                             "%s is a key, joined or virtual field" % r["target"])
                color = "#FFEBEE"
            else:
                usable += 1
                field = layer.fields().at(fillable[r["target"]])
                if field.isNumeric() and any(
                    re.match(r"^0\d", str(rec.get(r["source"], "") or "").strip())
                    for rec in self.raw_records
                ):
                    problem = tr("“%s”有 0 开头的值，填进数字列 %s 会丢掉开头的 0" % (r["source"], r["target"]),
                                 "\"%s\" has leading zeros that number field %s will drop" % (r["source"], r["target"]))
                    color = "#FFF8E1"
            self._mark_mapping_row(n, color)
            if problem:
                notes.append(tr("第 %d 行：%s" % (n + 1, problem), "Row %d: %s" % (n + 1, problem)))

        if not rows:
            text = tr("还没有对应关系，点“＋ 加一行”或“🪄 自动猜”。",
                      "No mapping yet. Click Add row or Guess.")
            style = "color: #B71C1C; font-size: 11px;"
        elif layer is None:
            text = tr("选中一个矢量图层后才能检查图层的列。", "Select a vector layer to check the fields.")
            style = "color: #475569; font-size: 11px;"
        else:
            head = tr("✅ %d 行可用" % usable, "✅ %d usable rows" % usable)
            sep = tr("；", "; ")
            text = head if not notes else head + sep + sep.join(notes[:4]) + ("…" if len(notes) > 4 else "")
            style = "color: %s; font-size: 11px;" % ("#2E7D32" if not notes else "#E65100")
        self.lbl_mapping_status.setText(text)
        self.lbl_mapping_status.setStyleSheet(style)

    def _header_kind(self, head):
        """Classify a lookup-table column by its name (only used by Guess)."""
        low = (head or "").lower()
        if low == "id" or any(w in low for w in ("编号", "编码", "代码", "code")):
            return "code"
        if any(w in low for w in ("名称", "名字", "name", "说明")):
            return "name"
        if any(w in low for w in ("分类", "类别", "大类", "地类", "一级类", "group", "category")):
            return "category"
        return ""

    def _suggest_mappings(self, field_names):
        """Guess [(source, target, group)]; QXXX/HXXX fields go to before/after groups."""
        out, used = [], set()
        lows = {n.lower(): n for n in field_names}
        kinds = (
            ("code", self.KEY_FIELD_HINTS),
            ("name", self.VAL_FIELD_HINTS),
            ("category", self.CATEGORY_FIELD_HINTS),
        )
        for kind, hints in kinds:
            source = next((h for h in self.headers if self._header_kind(h) == kind), "")
            if not source:
                continue
            found = False
            for hint in hints:
                h = hint.lower()
                for prefix, group in (("", DEFAULT_GROUP), ("q", "前时相"), ("h", "后时相")):
                    name = lows.get(prefix + h)
                    if name and name not in used:
                        out.append((source, name, group))
                        used.add(name)
                        found = True
                if found:
                    break
            if not found:
                name = next((n for n in field_names if n not in used
                             and any(x.lower() in n.lower() for x in hints)), "")
                if name:
                    out.append((source, name, DEFAULT_GROUP))
                    used.add(name)
        if not out:
            for h in self.headers:
                if h in field_names:
                    out.append((h, h, DEFAULT_GROUP))
        return out

    def _load_mapping_rows(self, layer=None):
        """Load saved rows for this table; migrate old settings or guess if none."""
        if not hasattr(self, "tbl_mapping"):
            return
        dict_name = self._current_dict_name()
        rows = []
        if dict_name:
            setting = self._get_dict_setting(dict_name)
            saved = setting.get("column_mappings")
            if isinstance(saved, list):
                for item in saved:
                    if isinstance(item, dict):
                        rows.append((
                            str(item.get("source", "") or ""),
                            str(item.get("target", "") or ""),
                            str(item.get("group", "") or "") or DEFAULT_GROUP,
                        ))
            if not rows:
                old_key = str(setting.pop("target_key_field", "") or "")
                old_val = str(setting.pop("target_val_field", "") or "")
                code_col = next((h for h in self.headers if self._header_kind(h) == "code"), "")
                name_col = next((h for h in self.headers if self._header_kind(h) == "name"), "")
                if old_key and code_col:
                    rows.append((code_col, old_key, DEFAULT_GROUP))
                if old_val and name_col and old_val != old_key:
                    rows.append((name_col, old_val, DEFAULT_GROUP))
            if not rows and layer is not None and self.headers:
                rows = self._suggest_mappings(list(self._fillable_fields(layer)))

        self._mapping_loading = True
        try:
            self.tbl_mapping.setRowCount(0)
            for source, target, group in rows:
                self._insert_mapping_row(source, target, group, layer)
        finally:
            self._mapping_loading = False
        self._save_mapping()
        self._refresh_mapping_state()

    def _rebuild_mapping_targets(self, layer):
        """Refresh layer-field choices; saved targets survive as placeholders."""
        self._mapping_loading = True
        try:
            for r in range(self.tbl_mapping.rowCount()):
                old = self.tbl_mapping.cellWidget(r, 1)
                target = (old.currentData() or "") if old else ""
                self.tbl_mapping.setCellWidget(r, 1, self._make_target_combo(layer, target))
        finally:
            self._mapping_loading = False
        self._refresh_mapping_state()

    def _reset_mapping_rows(self):
        layer = self._get_active_vector_layer()
        if not layer:
            QMessageBox.information(
                self.dock_widget, tr("提示", "Notice"),
                tr("请先在 QGIS 里选中一个矢量图层。", "Select a vector layer in QGIS first."),
            )
            return
        suggested = self._suggest_mappings(list(self._fillable_fields(layer)))
        if not suggested:
            QMessageBox.information(
                self.dock_widget, tr("提示", "Notice"),
                tr("没猜到合适的对应关系，请手动添加。", "No matching columns found - add rows manually."),
            )
            return
        if self.tbl_mapping.rowCount():
            ans = QMessageBox.question(
                self.dock_widget, tr("替换对应关系", "Replace mapping"),
                tr("自动猜会替换现在的 %d 行对应关系，继续吗？" % self.tbl_mapping.rowCount(),
                   "Guess replaces the current %d rows. Continue?" % self.tbl_mapping.rowCount()),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if ans != QMessageBox.Yes:
                return
        self._mapping_loading = True
        try:
            self.tbl_mapping.setRowCount(0)
            for source, target, group in suggested:
                self._insert_mapping_row(source, target, group, layer)
        finally:
            self._mapping_loading = False
        self._on_mapping_changed()

    # -----------------------------------------------------------------
    # Value conversion and comparison
    # -----------------------------------------------------------------
    @staticmethod
    def _field_is_integer(field):
        name = (field.typeName() or "").lower()
        if "int" in name or "serial" in name:
            return True
        try:
            from qgis.PyQt.QtCore import QVariant
            return field.type() in (QVariant.Int, QVariant.UInt, QVariant.LongLong, QVariant.ULongLong)
        except Exception:
            return False

    @staticmethod
    def _field_is_text(field):
        name = (field.typeName() or "").lower()
        return any(k in name for k in ("char", "string", "text", "str"))

    def _convert_for_field(self, field, text):
        """Return (True, value) or (False, error message)."""
        text = "" if text is None else str(text).strip()
        if text == "":
            return True, NULL
        if field.isNumeric():
            try:
                num = float(text)
            except ValueError:
                num = None
            if num is None or not math.isfinite(num):
                return False, tr("“%s”不是数字，不能填进数字列 %s" % (text, field.name()),
                                 "\"%s\" is not a number for field %s" % (text, field.name()))
            if self._field_is_integer(field):
                if not num.is_integer():
                    return False, tr("“%s”不是整数，不能填进整数列 %s" % (text, field.name()),
                                     "\"%s\" is not an integer for field %s" % (text, field.name()))
                return True, int(num)
            return True, num
        if self._field_is_text(field) and field.length() > 0 and len(text) > field.length():
            return False, tr("“%s”有 %d 个字，超过 %s 的长度 %d" % (text, len(text), field.name(), field.length()),
                             "\"%s\" is longer than %s allows (%d)" % (text, field.name(), field.length()))
        return True, text

    @staticmethod
    def _norm(field, value):
        """Comparable text; in number fields "0101" and 101 compare equal."""
        if is_null_value(value):
            return ""
        text = str(value).strip()
        if field is not None and field.isNumeric():
            try:
                num = float(text)
            except ValueError:
                return text
            if math.isfinite(num) and num.is_integer():
                return str(int(num))
            return repr(num)
        return text

    def _prepare_values(self, layer, group, row):
        """[(field_index, target, value)] for one lookup row, plus error messages."""
        fields = layer.fields()
        out, errors = [], []
        for source, target, _g, idx in self._valid_rows(layer, group):
            ok, value = self._convert_for_field(fields.at(idx), row.get(source, ""))
            if ok:
                out.append((idx, target, value))
            else:
                errors.append(value)
        return out, errors

    @staticmethod
    def _iter_features(layer, indices):
        req = QgsFeatureRequest()
        try:
            req.setSubsetOfAttributes(sorted(set(indices)))
        except Exception:
            pass
        try:
            req.setFlags(QgsFeatureRequest.NoGeometry)
        except Exception:
            pass
        return layer.getFeatures(req)

    # -----------------------------------------------------------------
    # Editing helpers
    # -----------------------------------------------------------------
    def _ensure_editable(self, layer):
        if layer.isEditable():
            return True
        if layer.readOnly() or not layer.startEditing():
            QMessageBox.warning(
                self.dock_widget, tr("无法编辑", "Read-Only"),
                tr("这个图层不能编辑（可能是只读格式或没有写权限）。",
                   "This layer can't be edited (read-only format or no permission)."),
            )
            return False
        self._push_msg(tr("已开启编辑", "Editing on"),
                       tr("改完记得保存图层", "Remember to save the layer"), Qgis.Info)
        return True

    def _apply_changes(self, layer, changes, command_text):
        """Write [(fid, idx, value)] as one undo step; roll back if any write fails."""
        if not changes or not self._ensure_editable(layer):
            return False
        layer.beginEditCommand(command_text)
        try:
            for fid, idx, value in changes:
                if not layer.changeAttributeValue(fid, idx, value):
                    raise RuntimeError(tr(
                        "图形 %s 的 %s 列写入失败，已全部撤回" % (fid, layer.fields().at(idx).name()),
                        "Writing %s on feature %s failed; all changes rolled back"
                        % (layer.fields().at(idx).name(), fid),
                    ))
        except Exception as exc:
            layer.destroyEditCommand()
            QMessageBox.critical(self.dock_widget, tr("修改失败", "Edit failed"), str(exc))
            return False
        layer.endEditCommand()
        layer.triggerRepaint()
        return True

    # -----------------------------------------------------------------
    # Layer tracking
    # -----------------------------------------------------------------
    def _get_active_vector_layer(self):
        layer = self.iface.activeLayer()
        return layer if isinstance(layer, QgsVectorLayer) else None

    @staticmethod
    def _layer_id(layer):
        try:
            return layer.id() if layer is not None else ""
        except RuntimeError:
            return ""

    def _watch_layer(self, layer):
        self._unwatch_layer()
        if isinstance(layer, QgsVectorLayer):
            try:
                layer.updatedFields.connect(self._on_layer_fields_changed)
                self._watched_layer = layer
            except Exception:
                self._watched_layer = None

    def _unwatch_layer(self):
        if self._watched_layer is not None:
            try:
                self._watched_layer.updatedFields.disconnect(self._on_layer_fields_changed)
            except Exception:
                pass
            self._watched_layer = None

    def _on_layer_fields_changed(self):
        layer = self._get_active_vector_layer()
        if layer is not None and self._layer_id(layer) == self._layer_id(self._watched_layer):
            self._rebuild_mapping_targets(layer)
            if self._qa_layer_id == self._layer_id(layer):
                self._clear_qa_results()

    def _on_layers_will_be_removed(self, layers):
        ids = set()
        for item in layers or []:
            if isinstance(item, str):
                ids.add(item)
            else:
                ids.add(self._layer_id(item))
        if self._auto_layer is not None and self._layer_id(self._auto_layer) in ids:
            self._disconnect_auto_layer()
            self.chk_auto_stamp.blockSignals(True)
            self.chk_auto_stamp.setChecked(False)
            self.chk_auto_stamp.blockSignals(False)
        if self._watched_layer is not None and self._layer_id(self._watched_layer) in ids:
            self._unwatch_layer()
        if self._qa_layer_id in ids:
            self._clear_qa_results()
        for lid in ids:
            self._saved_suppress.pop(lid, None)

    def _on_active_layer_changed(self, layer):
        auto_on = self.chk_auto_stamp.isChecked()
        self._disconnect_auto_layer()
        vlayer = layer if isinstance(layer, QgsVectorLayer) else None
        self._watch_layer(vlayer)

        if vlayer is None:
            self.lbl_layer.setText(tr("(当前不是矢量图层)", "(Not a vector layer)"))
        else:
            count = vlayer.featureCount()
            self.lbl_layer.setText(
                tr("%s（%d 个图形）" % (vlayer.name(), count), "%s (%d shapes)" % (vlayer.name(), count))
                if count >= 0 else vlayer.name()
            )

        if self._qa_layer_id and self._qa_layer_id != self._layer_id(vlayer):
            self._clear_qa_results()

        if self.tbl_mapping.rowCount() == 0:
            self._load_mapping_rows(vlayer)
        else:
            self._rebuild_mapping_targets(vlayer)

        if auto_on:
            if vlayer is not None and self._is_enabled():
                self._connect_auto_layer(vlayer)
            else:
                self.chk_auto_stamp.blockSignals(True)
                self.chk_auto_stamp.setChecked(False)
                self.chk_auto_stamp.blockSignals(False)
                self._push_msg(
                    tr("边画边填已关闭", "Auto-fill off"),
                    tr("当前图层不是矢量图层", "The current layer is not a vector layer"),
                    Qgis.Info,
                )

    # -----------------------------------------------------------------
    # Native ValueMap drop-downs
    # -----------------------------------------------------------------
    def _inject_native_valuemap(self):
        if not self._require_enabled():
            return
        layer = self._get_active_vector_layer()
        if not layer:
            QMessageBox.warning(self.dock_widget, tr("提示", "Notice"),
                                tr("请先选择一个矢量图层。", "Select a vector layer first."))
            return
        if not self.raw_records:
            QMessageBox.warning(self.dock_widget, tr("提示", "Notice"),
                                tr("请先导入或选择分类表。", "Import or choose a lookup table first."))
            return
        valid = self._valid_rows(layer)
        if not valid:
            QMessageBox.warning(self.dock_widget, tr("提示", "Notice"),
                                tr("对应关系表里没有可用的行，请看表格下面的提示。",
                                   "No usable mapping rows; see the note under the table."))
            return
        targets = ", ".join(t for _s, t, _g, _i in valid)
        ans = QMessageBox.question(
            self.dock_widget, tr("设为下拉菜单", "Set drop-downs"),
            tr("会把这些列改成下拉菜单，替换它们原来的编辑控件设置：\n%s\n继续吗？" % targets,
               "These fields will become drop-downs, replacing their current widget setup:\n%s\nContinue?" % targets),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return

        fields = layer.fields()
        done, skipped = [], 0
        for source, target, group, idx in valid:
            field = fields.at(idx)
            group_sources = self._group_sources(group)
            by_value, order = {}, []
            for rec in self.raw_records:
                text = str(rec.get(source, "") or "").strip()
                if not text:
                    continue
                ok, value = self._convert_for_field(field, text)
                if not ok:
                    skipped += 1
                    continue
                key = self._norm(field, text)
                label = " | ".join(
                    v for v in (str(rec.get(s, "") or "").strip() for s in group_sources) if v
                )
                if key not in by_value:
                    by_value[key] = (value, set())
                    order.append(key)
                by_value[key][1].add(label)

            vm_list, used_disp = [], set()
            for key in order:
                value, labels = by_value[key]
                # A value shared by several rows (e.g. a category) shows only itself.
                disp = next(iter(labels)) if len(labels) == 1 else str(value)
                if disp in used_disp:
                    disp = "%s (%s)" % (disp, value)
                used_disp.add(disp)
                vm_list.append({disp: value})
            if vm_list:
                layer.setEditorWidgetSetup(idx, QgsEditorWidgetSetup("ValueMap", {"map": vm_list}))
                done.append(target)

        msg = tr("已设置: %s" % ", ".join(done), "Set for: %s" % ", ".join(done))
        if skipped:
            msg += tr("（%d 个值和列类型不符，已跳过）" % skipped, " (%d values skipped: wrong type)" % skipped)
        self._push_msg(tr("下拉菜单已设置好", "Drop-downs ready"), msg,
                       Qgis.Success if not skipped else Qgis.Warning)

    # -----------------------------------------------------------------
    # Batch fill
    # -----------------------------------------------------------------
    def _stamp_selected_features(self):
        if not self._require_enabled():
            return
        layer = self._get_active_vector_layer()
        if not layer:
            self._push_msg(tr("还没选图层", "No layer"),
                           tr("请先在左侧图层列表选中一个矢量图层", "Select a vector layer first"),
                           Qgis.Warning)
            return
        item = self.active_item
        if not item:
            self._push_msg(tr("还没选要填的内容", "Nothing selected"),
                           tr("请先在列表里点选一项", "Pick an item from the list first"), Qgis.Warning)
            return
        fids = layer.selectedFeatureIds()
        if not fids:
            self._push_msg(tr("还没选中图形", "No shapes selected"),
                           tr("请先在地图上选中要填写的图形", "Select shapes on the map first"),
                           Qgis.Warning)
            return

        group = self._current_fill_group()
        values, errors = self._prepare_values(layer, group, item["row"])
        if errors:
            QMessageBox.warning(self.dock_widget, tr("没有填写", "Not filled"),
                                "\n".join(errors[:5]))
            return
        if not values:
            self._push_msg(
                tr("没有可用的对应关系", "No usable mapping"),
                tr("“%s”组没有能填的列，请看对应关系表下面的提示" % _group_display(group),
                   "Group \"%s\" has no usable fields; see the note under the table" % _group_display(group)),
                Qgis.Warning,
            )
            return

        changes = [(fid, idx, value) for fid in fids for idx, _t, value in values]
        if not self._apply_changes(layer, changes, tr("批量填写: %s" % item["label"], "Fill: %s" % item["label"])):
            return
        self._record_recent_usage(item)
        targets = ", ".join(t for _i, t, _v in values)
        self._push_msg(
            tr("填写完成", "Filled"),
            tr("已把 %s 填进 %d 个图形（%s：%s）" % (item["label"], len(fids), _group_display(group), targets),
               "Filled %d shapes with %s (%s: %s)" % (len(fids), item["label"], _group_display(group), targets)),
            Qgis.Success,
        )

    # -----------------------------------------------------------------
    # Auto-fill while digitizing
    # -----------------------------------------------------------------
    def _on_auto_stamp_toggled(self, checked):
        if not checked:
            self._disconnect_auto_layer()
            return
        layer = self._get_active_vector_layer()
        if not self._is_enabled() or not layer:
            self.chk_auto_stamp.blockSignals(True)
            self.chk_auto_stamp.setChecked(False)
            self.chk_auto_stamp.blockSignals(False)
            if self._is_enabled():
                self._push_msg(tr("提示", "Notice"),
                               tr("请先选中一个矢量图层，再开启边画边填", "Select a vector layer first"),
                               Qgis.Warning)
            return
        self._connect_auto_layer(layer)
        if not self._valid_rows(layer, self._current_fill_group()):
            self._push_msg(tr("提示", "Notice"),
                           tr("当前填写组没有能填的列，新图形不会被填写",
                              "The current fill group has no usable fields"), Qgis.Warning)
        elif not self.active_item:
            self._push_msg(tr("提示", "Notice"),
                           tr("在列表里点选一项后，新画的图形才会被填写",
                              "Pick an item from the list to start filling"), Qgis.Info)

    def _connect_auto_layer(self, layer):
        self._disconnect_auto_layer()
        if not isinstance(layer, QgsVectorLayer):
            return
        try:
            layer.featureAdded.connect(self._on_feature_added)
            self._auto_layer = layer
        except Exception:
            self._auto_layer = None
            return
        self._sync_form_suppress_state()

    def _disconnect_auto_layer(self):
        if self._auto_layer is not None:
            try:
                self._auto_layer.featureAdded.disconnect(self._on_feature_added)
            except Exception:
                pass
            self._restore_form_suppress(self._auto_layer)
            self._auto_layer = None

    def _sync_form_suppress_state(self, *_args):
        if self._auto_layer is None:
            return
        try:
            lid = self._auto_layer.id()
            form_cfg = self._auto_layer.editFormConfig()
            if (self._is_enabled() and self.chk_auto_stamp.isChecked()
                    and self.chk_suppress_form.isChecked()):
                if lid not in self._saved_suppress:
                    self._saved_suppress[lid] = form_cfg.suppress()
                form_cfg.setSuppress(QgsEditFormConfig.SuppressOn)
                self._auto_layer.setEditFormConfig(form_cfg)
            else:
                self._restore_form_suppress(self._auto_layer)
        except Exception:
            pass

    def _restore_form_suppress(self, layer):
        try:
            lid = layer.id()
            if lid in self._saved_suppress:
                form_cfg = layer.editFormConfig()
                form_cfg.setSuppress(self._saved_suppress.pop(lid))
                layer.setEditFormConfig(form_cfg)
        except Exception:
            pass

    def _on_feature_added(self, fid):
        if self._is_stamping or not self._is_enabled() or not self.active_item:
            return
        layer = self._auto_layer
        if layer is None:
            return
        item = self.active_item
        try:
            values, errors = self._prepare_values(layer, self._current_fill_group(), item["row"])
        except RuntimeError:
            return
        if errors:
            self._push_msg(tr("新图形没有填写", "New shape not filled"), errors[0], Qgis.Warning)
            return
        if values and self.chk_only_empty.isChecked():
            feat = layer.getFeature(fid)
            if feat.isValid():
                values = [v for v in values if is_null_value(feat.attribute(v[0]))]
        if not values:
            return

        self._is_stamping = True
        try:
            for idx, _target, value in values:
                layer.changeAttributeValue(fid, idx, value)
        finally:
            self._is_stamping = False
        if self._recent_sigs()[:1] != [item["sig"]]:
            self._record_recent_usage(item)

    # -----------------------------------------------------------------
    # QA scan and fixes (checked per fill group)
    # -----------------------------------------------------------------
    def _clear_qa_results(self):
        self._qa_rows = []
        self._qa_items = []
        self._qa_layer_id = ""
        if not hasattr(self, "tbl_qa"):
            return
        self.tbl_qa.setRowCount(0)
        self.combo_qa_target.clear()
        self.lbl_qa_summary.setText(tr(
            "点“检查当前图层”，按每个填写组找出漏填、不在分类表里、几列对不上的图形",
            "Click Check to find missing, unknown or mismatched values in each fill group",
        ))
        self.lbl_qa_summary.setStyleSheet("color: #475569; font-size: 12px;")

    def _run_qa_scan(self):
        layer = self._get_active_vector_layer()
        if not layer:
            QMessageBox.warning(self.dock_widget, tr("提示", "Notice"),
                                tr("请先选择一个矢量图层。", "Select a vector layer first."))
            return
        if not self.raw_records:
            QMessageBox.warning(self.dock_widget, tr("提示", "Notice"),
                                tr("请先导入或选择分类表。", "Import or choose a lookup table first."))
            return
        valid = self._valid_rows(layer)
        if not valid:
            QMessageBox.warning(self.dock_widget, tr("提示", "Notice"),
                                tr("对应关系表里没有可用的行，请看表格下面的提示。",
                                   "No usable mapping rows; see the note under the table."))
            return

        fields = layer.fields()
        groups = []
        for _s, _t, g, _i in valid:
            if g not in groups:
                groups.append(g)
        plans = []
        for g in groups:
            rows_g = [(s, t, i) for s, t, gg, i in valid if gg == g]
            combos, keys = set(), set()
            for rec in self.raw_records:
                vals = tuple(self._norm(fields.at(i), rec.get(s, "")) for s, _t, i in rows_g)
                if any(vals):
                    combos.add(vals)
                    keys.add(vals[0])
            plans.append({"group": g, "rows": rows_g, "combos": combos, "keys": keys})

        results = {}
        total = 0
        for feat in self._iter_features(layer, [v[3] for v in valid]):
            total += 1
            for p in plans:
                vals = tuple(self._norm(fields.at(i), feat.attribute(i)) for _s, _t, i in p["rows"])
                if vals in p["combos"]:
                    continue
                if not any(vals):
                    kind, label = "empty", tr("没填", "Empty")
                elif not all(vals):
                    missing = [t for (_s, t, _i), v in zip(p["rows"], vals) if not v]
                    kind = "empty"
                    label = tr("部分没填：%s" % ", ".join(missing), "Partly empty: %s" % ", ".join(missing))
                elif vals[0] not in p["keys"]:
                    kind, label = "invalid", " / ".join(vals)
                else:
                    kind = "mismatch"
                    label = tr("几列对不上（%s）" % " / ".join(t for _s, t, _i in p["rows"]),
                               "Mismatch (%s)" % " / ".join(t for _s, t, _i in p["rows"]))
                results.setdefault((p["group"], kind, label), []).append(feat.id())

        issue_text = {
            "empty": (tr("漏填", "Missing"), "#C62828"),
            "invalid": (tr("不在分类表里", "Not in table"), "#C62828"),
            "mismatch": (tr("几列对不上", "Mismatch"), "#E65100"),
        }
        kind_order = {"empty": 0, "invalid": 1, "mismatch": 2}
        ordered = sorted(
            results.items(),
            key=lambda kv: (groups.index(kv[0][0]), kind_order[kv[0][1]], -len(kv[1])),
        )

        self._clear_qa_results()
        self._qa_layer_id = layer.id()
        multi = len(groups) > 1
        per_group = {}
        for (group, kind, label), fids in ordered:
            row_idx = self.tbl_qa.rowCount()
            self.tbl_qa.insertRow(row_idx)
            shown = "[%s] %s" % (_group_display(group), label) if multi else label
            self.tbl_qa.setItem(row_idx, 0, QTableWidgetItem(shown))
            self.tbl_qa.setItem(row_idx, 1, QTableWidgetItem(str(len(fids))))
            text, color = issue_text[kind]
            issue_item = QTableWidgetItem(text)
            issue_item.setForeground(QColor(color))
            self.tbl_qa.setItem(row_idx, 2, issue_item)
            self._qa_rows.append({"group": group, "kind": kind, "label": label, "fids": fids})
            per_group[group] = per_group.get(group, 0) + len(fids)

        if not ordered:
            self.lbl_qa_summary.setText(tr("✅ 共检查 %d 个图形，全部都对！" % total,
                                           "✅ Checked %d shapes: all good!" % total))
            self.lbl_qa_summary.setStyleSheet("color: #2E7D32; font-weight: bold;")
        else:
            detail = tr("；", "; ").join(
                "%s %d" % (_group_display(g), n) for g, n in per_group.items()
            )
            self.lbl_qa_summary.setText(tr(
                "⚠️ 共检查 %d 个图形，有问题的：%s（点一行可在地图上定位）" % (total, detail),
                "⚠️ Checked %d shapes. Problems: %s (click a row to locate)" % (total, detail),
            ))
            self.lbl_qa_summary.setStyleSheet("color: #C62828; font-weight: bold;")

    def _on_qa_row_selected(self):
        row = self.tbl_qa.currentRow()
        if row < 0 or row >= len(self._qa_rows):
            return
        info = self._qa_rows[row]
        layer = QgsProject.instance().mapLayer(self._qa_layer_id)
        if isinstance(layer, QgsVectorLayer):
            layer.selectByIds(info["fids"])
            try:
                self.iface.mapCanvas().zoomToSelected(layer)
            except Exception:
                pass
        self._qa_items = self._build_items(info["group"])
        self.combo_qa_target.clear()
        for it in self._qa_items:
            self.combo_qa_target.addItem(it["label"])

    def _fix_selected_qa_group(self):
        if not self._require_enabled():
            return
        row = self.tbl_qa.currentRow()
        if row < 0 or row >= len(self._qa_rows):
            QMessageBox.information(self.dock_widget, tr("提示", "Notice"),
                                    tr("请先在上方表格里点中一行。", "Click a row in the table first."))
            return
        idx = self.combo_qa_target.currentIndex()
        if not (0 <= idx < len(self._qa_items)):
            QMessageBox.warning(self.dock_widget, tr("提示", "Notice"),
                                tr("请从下拉列表里选一个正确的内容。", "Choose a correct value from the list."))
            return
        layer = QgsProject.instance().mapLayer(self._qa_layer_id)
        if not isinstance(layer, QgsVectorLayer):
            QMessageBox.warning(self.dock_widget, tr("提示", "Notice"),
                                tr("检查结果对应的图层已经不在了，请重新检查。",
                                   "The checked layer is gone. Please check again."))
            return

        info = self._qa_rows[row]
        item = self._qa_items[idx]
        values, errors = self._prepare_values(layer, info["group"], item["row"])
        if errors:
            QMessageBox.warning(self.dock_widget, tr("没有修改", "Not changed"), "\n".join(errors[:5]))
            return
        if not values:
            return
        ans = QMessageBox.question(
            self.dock_widget, tr("批量修改", "Batch fix"),
            tr("要把 %d 个图形的“%s”组改成：%s 吗？\n（可以用 Ctrl+Z 一次撤回）"
               % (len(info["fids"]), _group_display(info["group"]), item["label"]),
               "Set group \"%s\" of %d shapes to %s?\n(Ctrl+Z undoes it in one step)"
               % (_group_display(info["group"]), len(info["fids"]), item["label"])),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return
        changes = [(fid, i, v) for fid in info["fids"] for i, _t, v in values]
        if self._apply_changes(layer, changes, tr("批量修改: %s" % item["label"], "Fix: %s" % item["label"])):
            self._push_msg(tr("修改完成", "Fixed"),
                           tr("已改好 %d 个图形" % len(info["fids"]), "Fixed %d shapes" % len(info["fids"])),
                           Qgis.Success)
            self._run_qa_scan()

    def _align_other_columns(self):
        if not self._require_enabled():
            return
        layer = self._get_active_vector_layer()
        if not layer or not self.raw_records:
            QMessageBox.warning(self.dock_widget, tr("提示", "Notice"),
                                tr("请先选择矢量图层和分类表。", "Select a layer and a lookup table first."))
            return
        valid = self._valid_rows(layer)
        fields = layer.fields()
        groups = []
        for _s, _t, g, _i in valid:
            if g not in groups:
                groups.append(g)

        changes, errors, touched = [], [], set()
        ambiguous = 0
        checked_groups = 0
        for g in groups:
            rows_g = [(s, t, i) for s, t, gg, i in valid if gg == g]
            if len(rows_g) < 2:
                continue
            checked_groups += 1
            key_source, _key_target, key_idx = rows_g[0]
            key_field = fields.at(key_idx)
            lookup = {}  # key -> (combo, record), or None if the key is not unique
            for rec in self.raw_records:
                k = self._norm(key_field, rec.get(key_source, ""))
                if not k:
                    continue
                combo = tuple(self._norm(fields.at(i), rec.get(s, "")) for s, _t, i in rows_g)
                if k not in lookup:
                    lookup[k] = (combo, rec)
                elif lookup[k] is not None and lookup[k][0] != combo:
                    lookup[k] = None
            for feat in self._iter_features(layer, [r[2] for r in rows_g]):
                k = self._norm(key_field, feat.attribute(key_idx))
                if not k or k not in lookup:
                    continue
                if lookup[k] is None:
                    ambiguous += 1
                    continue
                rec = lookup[k][1]
                for s, _t, i in rows_g[1:]:
                    f = fields.at(i)
                    if self._norm(f, feat.attribute(i)) == self._norm(f, rec.get(s, "")):
                        continue
                    ok, value = self._convert_for_field(f, rec.get(s, ""))
                    if not ok:
                        errors.append(value)
                        continue
                    changes.append((feat.id(), i, value))
                    touched.add(feat.id())

        if checked_groups == 0:
            QMessageBox.information(self.dock_widget, tr("提示", "Notice"),
                                    tr("每个填写组至少要有两行可用的对应关系，才有其他列可以对齐。",
                                       "A fill group needs at least two usable rows to align."))
            return
        if errors:
            QMessageBox.warning(self.dock_widget, tr("没有修改", "Not changed"),
                                tr("有值和列类型不符，没有做任何修改：\n", "Type errors, nothing changed:\n")
                                + "\n".join(sorted(set(errors))[:5]))
            return
        note = tr("\n另有 %d 个图形的第一列在分类表里对应多行，已跳过。" % ambiguous,
                  "\n%d shapes skipped: their first column matches several rows." % ambiguous) if ambiguous else ""
        if not changes:
            self._push_msg(tr("不用改", "Nothing to fix"),
                           tr("其他列已经和第一行对上了", "Other columns already match") + note, Qgis.Info)
            return
        ans = QMessageBox.question(
            self.dock_widget, tr("自动对齐其他列", "Align other columns"),
            tr("会修改 %d 个图形的 %d 处属性，继续吗？（可以用 Ctrl+Z 一次撤回）" % (len(touched), len(changes)),
               "This changes %d values on %d shapes. Continue? (Ctrl+Z undoes it)" % (len(changes), len(touched)))
            + note,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return
        if self._apply_changes(layer, changes, tr("按第一行对齐其他列", "Align other columns")):
            self._push_msg(tr("改好了", "Fixed"),
                           tr("已对齐 %d 个图形" % len(touched), "Aligned %d shapes" % len(touched)),
                           Qgis.Success)
            self._run_qa_scan()

    # -----------------------------------------------------------------
    # Team config import/export
    # -----------------------------------------------------------------
    def _sync_team_config(self):
        box = QMessageBox(self.dock_widget)
        box.setWindowTitle(tr("导出或导入设置", "Export or import settings"))
        box.setText(tr("可以把对应关系设置导出发给别人，或导入别人发来的设置：",
                       "Share your mapping settings, or import someone else's:"))
        btn_exp = box.addButton(tr("📤 导出配置 JSON", "📤 Export JSON"), QMessageBox.AcceptRole)
        btn_imp = box.addButton(tr("📥 导入配置 JSON", "📥 Import JSON"), QMessageBox.ActionRole)
        box.addButton(tr("取消", "Cancel"), QMessageBox.RejectRole)
        box.exec_()
        clicked = box.clickedButton()

        if clicked == btn_exp:
            out_path, _ = QFileDialog.getSaveFileName(
                self.dock_widget, tr("导出设置", "Export settings"),
                "dict_painter_config.json", "JSON (*.json)",
            )
            if not out_path:
                return
            try:
                with open(out_path, "w", encoding="utf-8") as f:
                    json.dump({"dict_settings": self.painter_cfg.get("dict_settings", {})},
                              f, ensure_ascii=False, indent=2)
                self._push_msg(tr("导出成功", "Exported"), out_path, Qgis.Success)
            except Exception as exc:
                QMessageBox.critical(self.dock_widget, tr("导出失败", "Export Failed"), str(exc))

        elif clicked == btn_imp:
            in_path, _ = QFileDialog.getOpenFileName(
                self.dock_widget, tr("导入设置", "Import settings"), "", "JSON (*.json)",
            )
            if not in_path:
                return
            try:
                with open(in_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception as exc:
                QMessageBox.critical(self.dock_widget, tr("导入失败", "Import Failed"), str(exc))
                return
            incoming = data.get("dict_settings") if isinstance(data, dict) else None
            incoming = {k: v for k, v in (incoming or {}).items() if isinstance(v, dict)}
            if not incoming:
                QMessageBox.warning(self.dock_widget, tr("导入失败", "Import Failed"),
                                    tr("文件里没有可用的设置。", "No usable settings in this file."))
                return
            existing = [k for k in incoming if k in self.painter_cfg.get("dict_settings", {})]
            if existing:
                ans = QMessageBox.question(
                    self.dock_widget, tr("覆盖设置", "Overwrite settings"),
                    tr("这些分类表的设置会被覆盖：\n%s\n继续吗？" % "\n".join(existing),
                       "Settings for these tables will be overwritten:\n%s\nContinue?" % "\n".join(existing)),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
                )
                if ans != QMessageBox.Yes:
                    return
            self.painter_cfg.setdefault("dict_settings", {}).update(incoming)
            self._save_painter_cfg()
            self._on_dict_selected()
            self._push_msg(tr("导入成功", "Imported"),
                           tr("已导入 %d 个分类表的设置" % len(incoming),
                              "Imported settings for %d tables" % len(incoming)), Qgis.Success)

    # -----------------------------------------------------------------
    # Misc
    # -----------------------------------------------------------------
    def _push_msg(self, title, text, level=Qgis.Info):
        try:
            self.iface.messageBar().pushMessage(title, text, level=level, duration=3)
        except Exception:
            pass

    def unload(self):
        self._disconnect_auto_layer()
        self._unwatch_layer()
        self._clear_local_shortcuts()
        try:
            self.clear_shortcuts()
        except Exception:
            pass
        try:
            self.iface.currentLayerChanged.disconnect(self._on_active_layer_changed)
        except Exception:
            pass
        try:
            QgsProject.instance().layersWillBeRemoved.disconnect(self._on_layers_will_be_removed)
        except Exception:
            pass
        try:
            super().unload()
        except Exception:
            pass