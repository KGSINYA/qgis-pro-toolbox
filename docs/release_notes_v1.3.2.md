# Pro Toolbox v1.3.2 — Lookup-table Quick Fill and a shared Shortcut Settings window

**Release date:** 2026-12-16 · **QGIS:** 3.16–3.99 · **License:** GPL-3.0-or-later

Pro Toolbox now ships nine production tools (01–08 plus 99); `metadata.txt` and
both READMEs list the full set. This release adds the new built-in
**08 · Quick Fill** module and a shared **Shortcut Settings** window. Quick Fill
turns CSV/XLSX lookup tables into repeatable attribute entry; Shortcut Settings
makes the shortcuts registered by the currently loaded modules visible,
rebindable and conflict-checked.

## ✨ What's new

### 08 · Quick Fill (快捷填属性)

- **Lookup tables and mapping** — import CSV or `.xlsx` lookup tables; merged
  cells are expanded when reading, and only `.xlsx` and `.csv` are accepted
  (legacy `.xls` / `.ods` are not). Common header keywords drive an initial
  lookup-column → layer-field guess, and mapping rows can be added, removed or
  edited manually. Rows live in **Default**, **Before** and **After** fill
  groups; custom group names pass through unchanged.
- **Fill selected features, or while drawing** — one click writes the selected
  lookup row into every mapped field of the active fill group on the selected
  features. With auto-fill enabled, newly drawn features receive the active row;
  **Only fill empty fields** avoids overwriting existing values, and
  **Don't pop up the form** suppresses the attribute dialog while drawing.
- **QA scan and repairs** — check the current layer per fill group for four
  classes of problems: empty, partly empty, a value not present in the lookup
  table, and a multi-column mismatch. The scan is read-only. Select a problem
  group and batch-fix its features with the chosen lookup row, or **Align other
  columns** using the first mapping row of each group as the key.
- **Native QGIS drop-downs** — set every mapped field on a layer up as a native
  QGIS ValueMap widget in one operation; after confirmation this replaces the
  current widget setup for those fields. The widget setup is stored with the
  project (`.qgs`/`.qgz`) or an exported QML style, **not inside `.gpkg`/`.shp`
  data files** — share the project or QML/style to pass the drop-downs on.
- **Search and hotkeys** — search covers all lookup columns and pinyin initials;
  `Alt+1`–`Alt+5` recall the five most recent items for the active fill group,
  and `Alt+Q` switches fill groups. All of these can be rebound in
  **Shortcut Settings**.
- **Settings and undo** — settings live in `dicts/_painter_config.json`, keyed
  by lookup-table name. Column mappings target layer field names, so they apply
  to any layer with those fields. Batch fill, QA batch fix and column alignment
  are each a single undo step; auto-fill writes each new feature as it is created
  and does not form a single batch undo step.
- **Walkthrough** — [Quick Fill guide](module08_guide.md) ·
  [中文完整指南](module08_guide_zh.md).

### ⌨️ Shortcut Settings

- **A separate window, not a tab** — open it from the **⌨️ Shortcuts** button in
  the plugin top bar, right next to **⚙️ Module Manager**. The window itself is
  titled **⌨️ Shortcut Settings**.
- **One flat table** — Module / Action / Shortcut / Scope / Status, listing the
  shortcuts registered by the currently loaded modules plus the plugin's own
  `Alt+T` toggle. Hidden or unloaded modules are not listed.
- **Rebinding** — click a Shortcut cell and press a new combination; use `✕` to
  clear it. **Save & Reload** applies the changes. **Restore Defaults** asks for
  confirmation, and once saved it clears every override, including overrides for
  modules that are not currently loaded.
- **Live status** — red for a conflict with a native QGIS shortcut, orange for a
  duplicate plugin shortcut, green for OK. The plugin's own toggle action is
  excluded from the QGIS conflict scan.
- **Editable rows** — shortcuts registered through
  `BaseAddon.register_shortcut(...)` can be edited. That covers module 08
  (`Alt+1`–`Alt+5`, `Alt+Q`), module 02 (`←` / `→` for the previous / next
  layer, disabled by default), module 04 (`F8` pass / `F9` flag while a review
  session is active) and the plugin toggle `Alt+T`. Module 03's `Num+1`…`Num+5`
  numpad hotkeys are read-only, as are rows created directly as `QShortcut` /
  `QAction`; read-only rows can still report QGIS conflicts.
- **Scope** — only module 03's numpad macros are Windows-global hotkeys; every
  other entry is a QGIS-window-level shortcut and does not fire outside QGIS.
- **Persistence** — overrides are stored under `shortcut_overrides` in
  `workspace_config.json`, are included in workspace config export/import, and
  survive plugin reloads. Click **Save & Reload** to apply them. See the README
  shortcuts sections: [English](../README.md) · [中文](../README_zh.md).

### Packaging, docs and verification

- Both release packages were rebuilt. The full ZIP carries the four offline
  wheels (`python-docx`, `typing_extensions`, and `lxml` for cp39/cp312); the
  light ZIP is code only.
- A final packaging check confirms the ZIPs contain only the official addons
  (01–08 and 99), with no local workspace or test modules.
- Tests on QGIS 3.34.1: 18/18 plugin smoke checks and 37/37 shortcut-settings
  checks passed. `metadata.txt` sets the minimum QGIS version to 3.16.
- The new Quick Fill guides are available in [English](module08_guide.md) and
  [中文](module08_guide_zh.md). Both READMEs and `metadata.txt` now list all nine
  production tools (01–08 plus 99).

## 📦 Assets

| File | Size | SHA-256 |
|---|---|---|
| `pro_toolbox-1.3.2.zip` | 8,456,710 B | `DEF1E476225FCFE2C2B3D36196B867AFA09868DAD59DFAC60E9092F51902B110` |
| `pro_toolbox-1.3.2-light.zip` | 161,588 B | `5169DA656E94C19105575E3D8BD2414621D1FE0E053E6F2200C88640611AF6BB` |

## 🚀 Install

1. Download `pro_toolbox-1.3.2.zip` (or the light package) from
   [GitHub Releases](https://github.com/KGSINYA/qgis-pro-toolbox/releases).
2. In QGIS, open **Plugins → Manage and Install Plugins… → Install from ZIP**,
   select the downloaded ZIP, install it, and enable **Pro Toolbox**.
3. The QGIS Plugin Repository listing may still be pending review; if the
   plugin is not listed yet, use the GitHub Releases ZIP.

**Upgrading from 1.3.1:** install 1.3.2 from ZIP the same way. Keep your local
`addons/workspace_config.json` private — it is runtime configuration and
**must not** be distributed. The release packages exclude it.

Source: [KGSINYA/qgis-pro-toolbox](https://github.com/KGSINYA/qgis-pro-toolbox).

---

# 中文更新说明

Pro Toolbox 现内置 9 个生产工具（01–08 加 99），`metadata.txt` 与中英文 README
均已列出完整工具集。本版新增内置 **08 · 快捷填属性** 模块与共享的
**⌨️ 快捷键设置** 窗口：前者把 CSV/XLSX 分类表变成可复用的属性录入流程，后者集中
展示、改键并检测当前已加载模块注册的快捷键。

## ✨ 新增内容

### 08 · 快捷填属性（Quick Fill）

- **分类表与对应关系**：支持导入 CSV 与 `.xlsx` 分类表，读取时自动展开合并
  单元格；仅接受 `.xlsx` 与 `.csv`，不支持旧版 `.xls`/`.ods`。按常见表头关键词
  自动猜测“分类表列 → 图层字段”，也可手动增删或修改对应关系行。映射归入
  **默认**、**前时相**、**后时相** 填写组，自定义组名原样保留。
- **批量填写与边画边填**：把当前分类表行写入当前填写组的选中要素。开启
  “画新图形时自动填当前已选项”后，新绘要素在创建时接收当前选中行；可勾选
  “只填空着的列”保留已有值，也可勾选“画完不弹窗”抑制属性表单。
- **查错与修复**：按填写组检查当前图层的空值、部分空值、值不在分类表中、
  多列不匹配四类问题；扫描本身只读。选中问题组并用目标分类表行批量修复其要素，
  也可用每个填写组第一行对应关系作为键，自动对齐该组其他列。
- **原生 QGIS 下拉**：为当前图层的已映射字段一次性设置原生值映射（ValueMap）
  控件；确认后会替换这些字段原有的控件设置。这套控件设置随工程
  （`.qgs`/`.qgz`）或导出的 QML 样式保存，**不会写进 `.gpkg`/`.shp` 数据文件**
  ——要分享请提供工程或 QML/样式文件。
- **搜索与快捷键**：搜索覆盖各分类表列并支持拼音首字母；`Alt+1`–`Alt+5`
  调用当前填写组最近 5 项，`Alt+Q` 切换填写组，均可在 **⌨️ 快捷键设置** 中改键。
- **设置与撤销**：设置保存在 `dicts/_painter_config.json`，按分类表名分开记录；
  对应关系记录图层字段名，具有这些字段的图层均可匹配。批量填写、查错批量修复、
  自动对齐各为一个撤销步骤；边画边填在创建要素时逐条写入，不属于上述单步
  批量撤销。
- **完整说明**：[英文指南](module08_guide.md) · [中文指南](module08_guide_zh.md)。

### ⌨️ 快捷键设置

- **独立窗口，不是标签页**：从顶栏 **⌨️ 快捷键设置** 按钮（紧邻
  **⚙️ 模块与分类管理** / Module Manager）打开独立窗口，它不在模块管理器内部。
- **平铺的 5 列表格**：模块 / 功能 / 快捷键 / 作用域 / 状态，列出当前已加载
  模块注册的快捷键与插件自身的 `Alt+T` 总开关；隐藏或未加载的模块不会列出。
- **改键与恢复默认**：点击“快捷键”单元格后直接按新的组合键，`✕` 可清空；
  点 **💾 保存并重载** 后生效。**↺ 恢复默认** 会先请求确认，保存后清除全部
  覆盖项，包括当前未加载模块的覆盖项。
- **实时状态**：与 QGIS 原生快捷键冲突显示红色，与其他插件快捷键重复显示橙色，
  正常显示绿色；插件自身的开关动作不参与 QGIS 冲突扫描。
- **可改键范围**：通过 `BaseAddon.register_shortcut(...)` 注册的快捷键可编辑。
  参与的条目包括 08（`Alt+1`–`Alt+5`、`Alt+Q`）、
  02（`←` / `→` 切换上/下一图层，默认关闭）、04（审查会话进行中时 `F8` 通过 /
  `F9` 存疑）以及插件总开关 `Alt+T`。03 的小键盘 `Num+1`…`Num+5` 为只读，模块直接创建的 `QShortcut` /
  `QAction` 行也属于只读；只读行仍可显示 QGIS 冲突。
- **作用域**：只有 03 的小键盘热键是 Windows 全局热键；其余条目均为 QGIS
  窗口级快捷键，在 QGIS 之外不会触发。
- **持久化**：覆盖项保存在 `workspace_config.json` 的 `shortcut_overrides`
  下，随工作区配置的导出/导入一并传递，并在插件重载后保留；点
  **💾 保存并重载** 后生效。详见 [README 快捷键章节](../README_zh.md)。

### 打包、文档与验证

- 两个发布包均已重新构建。完整包包含 4 个离线 wheel（`python-docx`、
  `typing_extensions` 以及 cp39/cp312 的 `lxml`）；light 包仅包含代码。
- 最终打包检查确认，ZIP 内只有官方模块（01–08、99），没有本地工作区模块或
  测试模块。
- 在 QGIS 3.34.1 上，18/18 项插件冒烟检查与 37/37 项快捷键设置检查全部通过；
  `metadata.txt` 声明的最低兼容版本为 QGIS 3.16。
- 新增中英文快捷填属性完整指南；两个 README 与 `metadata.txt` 现均列出 9 个
  生产工具（01–08 加 99）。

---

**Repository:** [KGSINYA/qgis-pro-toolbox](https://github.com/KGSINYA/qgis-pro-toolbox) ·
**License:** GPL-3.0-or-later
