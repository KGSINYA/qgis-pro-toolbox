# Pro Toolbox v1.3.4 — Command palette, layer context suggestions, unified task center and compact dock

**Release date:** 2026-12-28 · **QGIS:** 3.16–3.99 · **License:** GPL-3.0-or-later

Pro Toolbox remains an offline, bilingual QGIS workbench with ten production
tools (01–09 plus 99). This release focuses on making the workbench faster to
use as the number of tools grows: a global command palette replaces the old
module-only search, a compact current-layer suggestion bar surfaces relevant
tools, long-running operations report progress in a unified task bar and
operation log, and the dock can now be made much narrower when attached to
QGIS.

## What's new

### Internal structure

- The plugin kernel was split into focused internal modules: pt_core for
  constants, helpers, command search, context rules and the task registry;
  pt_ui for dialogs, command palette, context bar, task bar, drag/drop widgets
  and the module manager.
- The single-file addon contract is unchanged. BaseAddon now exposes an
  optional task_center service and API_VERSION is 4.

### Command palette and global action search

- Press Ctrl+K from the QGIS main window, the floating toolbox or another QGIS
  panel to open the command palette. The shortcut is configurable in Shortcut
  Settings and has application-level scope.
- Search system actions, modules, addon-provided commands and module buttons
  by name, filename, Chinese/English keywords or pinyin initials (for example
  qhb, zj, cdlj).
- Pin or unpin commands with Ctrl+P; recent usage and frequency affect
  ordering after match quality.
- Existing module buttons are indexed as locate-only actions: selecting one
  switches to the module, focuses the button and asks for manual confirmation.
  It never clicks data-changing buttons automatically. Modules can implement
  get_commands() to expose explicit executable actions.
- The old module-name search box was merged into a clickable search button.
  Its tooltip shows the current palette shortcut and updates after rebinding.
- The palette has a close button, supports Esc, closes when clicking outside,
  and shows mouse-operation hints.
- Safe built-in get_commands() actions are now available for 01 (choose save
  folder, start/stop autosave guard), 02 (refresh layer groups, toggle layer
  shortcuts), 03 (start/stop quick input service, save config) and 04 (refresh
  layer list, apply outline colors); they execute directly from the palette.

### Current-layer context suggestions

- A compact bar above the tabs shows the active layer and a "What can I do?"
  menu with layer-appropriate actions.
- Raster layers suggest Auto Enhance and Raster Cleaner & VRT; vector layers
  suggest Attribute Review and Quick Fill; selected vector features get
  selection-aware labels; geometry-less attribute tables only suggest Quick
  Fill; no active layer offers Add Data.
- Attribute Review (04) and Auto Enhance (09) accept the active layer through
  the optional set_target_layer() hook. Quick Fill (08) already follows the
  active QGIS layer.
- Long layer names are elided with a full tooltip. The bar can be shown or
  hidden from the command palette or by setting show_context_bar to false.
- Addons may opt in with supported_layer_types, get_context_actions(layer)
  and set_target_layer(layer); older addons continue to work unchanged.

### Unified task center and operation log

- A compact bottom status bar shows running tasks with progress and a Cancel
  button, the last result with success/failure/cancelled status and failure
  reason, an output-folder button, and a button to open the operation log.
- The Task and Operation Log dialog lists active and recent operations with
  time, task name, status, result/details and output folder; it can open the
  selected output folder and clear completed history.
- Auto-save status is shown without a countdown: enabled/disabled state, last
  save time, snapshot count and save folder. Clicking the status opens the
  auto-save module.
- Integrations: 01 Auto-save and Shapefile batch export, 05 Table to Points
  and batch map export, 06 Word report generation, and 07 NoData-aware VRT
  mosaic. The VRT worker thread now reports progress and a Cancel button
  forwards cancellation to the thread.
- Recent completed task history is persisted in workspace_config.json so the
  operation log survives a QGIS restart.
- New addons can use the injected task_center service and TaskHandle API to
  report progress, cancellation, result messages and output folders.

### Auto-save and export safety

- Auto-save shows whether the chosen save folder exists and is writable,
  reports free disk space, and warns when space is low or the folder is not
  writable. A compact snapshot list shows existing Backup_* folders and
  supports double-click restore; auto-save rotation stays limited by the
  configured maximum.
- Shapefile batch export from 01 and table/point/map export from 05 show a
  pre-flight confirmation with item count, CRS or target paths, overwrite
  conflicts, folder writability and free disk space before work begins.

### Compact and narrow dock layout

- When attached to QGIS (or when the window is narrowed), the top chrome
  switches to compact labels/icons while keeping full descriptions in
  tooltips. Status/view labels are hidden in compact mode.
- The search button no longer stretches with empty space; it sizes to its
  content and shows the shortcut in its tooltip.
- Module pages are wrapped in scroll containers when they do not already
  provide one, so the dock can be narrowed without clipping controls.
- Long context-bar layer names are elided with full tooltips.
- The language selector shows complete short labels (中文 / EN) in compact
  mode and full labels when floating wide.
- Docked width is persisted as docked_width and restored on startup; floating
  geometry continues to use window_geometry.

### Packaging and safety

- build_zip.py now excludes AGENTS.md, the 交接 directory and oauth2-cache so
  internal handoff notes and local login caches cannot enter a release ZIP.
- Test builds do not include workspace_config.json, numpad_macro_config.json
  or local test modules. Installing a ZIP with QGIS's Install from ZIP removes
  the old plugin directory first, so back up local runtime config and custom
  modules before upgrading, then restore them and re-dock if needed.

## Verification

Automated tests on QGIS 3.34.1 offscreen:

- test_shortcuts.py: 37 checks, 0 failed
- test_plugin_smoke.py: 18 checks, 0 failed, RESULT: PASS
- test_workbench_features.py: 52 checks, 0 failed, RESULT: PASS
- test_task_center.py: 29 checks, 0 failed, RESULT: PASS

The workbench test covers command search, pinyin matching, context rules,
layer handoff to 04/09, shortcut dialog integration, palette closing behavior,
safe get_commands callbacks and compact layout. The task-center test covers
task lifecycle, cancellation, operation log, task-history persistence,
auto-save path/snapshot status, 01 batch export pre-flight and 07 VRT
progress/cancel. The automated suite does not execute the full 05 and 06
long-running export flows end to end.

## Known limitations

- Module buttons without an explicit get_commands() registration remain
  locate-only in the command palette.
- Jumping to a module hidden by a category or filtered view rebuilds module
  tabs and may reset transient unsaved form state.
- Auto-save intentionally has no countdown display.

## Assets

| File | Size | SHA-256 |
|---|---|---|
| pro_toolbox-1.3.4.zip | 8,506,065 B | 540482A133B35B69AF2723487A2EEB73EBEF75FA6EF3736879C13C5513A40F9F |
| pro_toolbox-1.3.4-light.zip | 210,943 B | 5223E6A9184E8F8959189BF5396FBDD3F7F2EE4D73F360A503589B4BE61B5CF6 |

## Install

1. Download the full or light ZIP from GitHub Releases.
2. Back up addons/workspace_config.json and any local custom modules from the
   installed plugin directory.
3. In QGIS open Plugins → Manage and Install Plugins… → Install from ZIP,
   select the ZIP and install or overwrite Pro Toolbox.
4. Restore local runtime configuration/custom modules if needed and fully
   restart QGIS. Re-dock and resize the toolbox as desired.

Source: KGSINYA/qgis-pro-toolbox · License: GPL-3.0-or-later

---

# 中文更新说明

Pro Toolbox 仍然是完全离线、中英双语的 QGIS 生产工具箱，内置 10 个工具
（01–09 加 99）。本版重点是让工具变多以后更好用：全局命令面板取代原来
只按模块名过滤的搜索框，新增当前图层上下文建议栏，耗时操作有了统一任务
状态栏和操作日志，吸附到 QGIS 后的工具箱也可以缩得更窄。

## 新增内容

### 内部结构调整

- 主程序拆分为更清晰的内部模块：pt_core 负责常量、工具函数、命令搜索、
  上下文规则和任务注册表；pt_ui 负责对话框、命令面板、上下文栏、任务栏、
  拖拽控件和模块管理器。
- 单文件 addon 契约保持不变。BaseAddon 增加可选的 task_center 服务注入，
  API_VERSION 升到 4。

### 命令面板与全局动作搜索

- 在 QGIS 主窗口、浮动工具箱或其他 QGIS 面板中都可以按 Ctrl+K 打开
  命令面板；快捷键可在快捷键设置中修改，作用域为全局。
- 支持搜索系统动作、模块、模块提供的命令和模块按钮，可按名称、文件名、
  中英文关键词或拼音首字母搜索（例如 qhb、zj、cdlj）。
- Ctrl+P 可以固定/取消固定；排序先看匹配质量，再看固定、最近使用和频次。
- 现有模块按钮以“定位”方式加入搜索：选中后会切到对应模块并聚焦按钮，
  提示用户手动确认，不会自动点击会改数据或执行任务的按钮。后续模块可
  实现 get_commands() 提供可直接执行的动作。
- 原来的模块名搜索框已合并为一个可点击的搜索按钮，悬停提示会显示当前
  命令面板快捷键，修改快捷键后自动更新。
- 命令面板新增关闭按钮，支持 Esc、点击面板外部关闭，并在底部给出鼠标
  点击执行的提示。
- 内置安全 get_commands() 动作已覆盖：01（选择存档路径、开启/停止守护）、
  02（刷新图层组、切换图层快捷键）、03（启动/停止快捷输入服务、保存配置）、
  04（刷新质检图层列表、应用轮廓配色），这些动作可从命令面板直接执行。

### 当前图层上下文建议

- 标签页上方新增紧凑的一行：左侧显示当前活动图层，右侧“现在可以做什么”
  给出当前图层适用的动作。
- 栅格图层建议“影像自动均衡”和“影像去黑边与 VRT”；矢量图层建议
  “属性质检”和“快捷填属性”；已选矢量要素带“已选要素”提示；无几何
  属性表只建议“快捷填属性”；没有图层时提供“添加数据”。
- 属性质检（04）和影像自动均衡（09）通过可选的 set_target_layer() 接收
  当前图层；快捷填属性（08）原本就会跟随 QGIS 当前活动图层。
- 长图层名中间省略显示，完整名称放在悬停提示中。可通过命令面板或配置
  show_context_bar=false 隐藏建议栏。
- 模块可按需实现 supported_layer_types、get_context_actions(layer) 和
  set_target_layer(layer)，未实现的旧模块照常工作。

### 统一任务中心与操作日志

- 底部状态栏统一显示正在运行的任务、进度、取消按钮、最近一次任务结果、
  失败原因和输出目录按钮；点击消息或日志按钮可打开“任务与操作日志”。
- 日志窗口列出进行中和最近完成的任务，包含时间、任务名、状态、结果说明
  和输出目录；可打开选中任务的输出目录，也可清空已完成历史。
- 自动存档状态只显示是否开启、上次存档时间、快照数量和存档文件夹，
  按之前约定不显示倒计时；点击状态可跳到自动存档模块。
- 已接入：01 自动存档与 Shapefile 批量导出、05 表格转点与批量出图、
  06 Word 报表生成、07 NoData-aware VRT 虚拟镶嵌。VRT 后台线程会报告
  进度，取消按钮会真正传递取消请求。
- 最近完成的任务历史会保存到 workspace_config.json，重启 QGIS 后仍可查看
  操作日志。
- 新模块可以通过注入的 task_center 和 TaskHandle API 上报进度、取消、
  结果说明和输出目录。

### 自动存档与导出安全

- 自动存档会显示所选目录是否存在、是否可写及剩余磁盘空间，目录不可写或
  空间偏低时给出提示。新增紧凑快照列表，显示已有 Backup_* 文件夹，双击
  可恢复；自动存档轮转仍遵守“最多保留”设置。
- 01 的 Shapefile 批量导出和 05 的表格转点/批量出图会在开始前显示预检
  确认摘要，包括数量、CRS 或输出路径、覆盖冲突、目录可写性和剩余空间。

### 吸附与窄窗口布局

- 工具箱吸附到 QGIS 或窗口变窄时，顶部按钮自动切换为紧凑文字/图标，
  完整说明保留在悬停提示里；紧凑模式隐藏状态和视图文字。
- 搜索按钮不再被拉伸出一大片空白，按内容决定宽度，悬停提示显示快捷键。
- 没有自带滚动区域的模块页会包一层滚动容器，窗口拉窄后可通过滚动条访问
  控件，不会被裁掉。
- 上下文栏长图层名省略显示，悬停可看全名。
- 紧凑模式语言选择器显示完整的“中文 / EN”，浮动宽窗口显示完整
  “🌐 English / 🌐 中文”。
- 吸附宽度保存为 docked_width，启动时恢复；浮动窗口继续使用
  window_geometry。

### 打包与安全

- build_zip.py 排除 AGENTS.md、交接目录和 oauth2-cache，避免内部交接材料
  或本地登录缓存进入发布包。
- 测试包不包含 workspace_config.json、numpad_macro_config.json 和本地
  试验模块。注意：QGIS“从 ZIP 安装”会先删除旧插件目录，升级前请备份
  本地运行时配置和自定义模块，安装后恢复配置并按需重新吸附。

## 验证结果

本机 QGIS 3.34.1 offscreen 实测：

- test_shortcuts.py：37 checks，0 failed
- test_plugin_smoke.py：18 checks，0 failed，RESULT: PASS
- test_workbench_features.py：52 checks，0 failed，RESULT: PASS
- test_task_center.py：29 checks，0 failed，RESULT: PASS

功能测试覆盖命令搜索、拼音匹配、上下文规则、04/09 图层带入、快捷键
设置、命令面板关闭行为、安全 get_commands 回调和紧凑布局；任务中心测试
覆盖任务生命周期、取消、操作日志、任务历史持久化、自动存档路径/快照
状态、01 批量导出预检和 07 VRT 进度/取消。自动化测试没有完整执行 05 和
06 的长流程端到端导出。

## 已知限制

- 未显式注册 get_commands() 的模块按钮在命令面板中仍只定位不自动执行。
- 从分类或过滤视图跳转到被隐藏模块时会重建页签，可能重置未保存的临时
  表单状态。
- 自动存档按约定不显示倒计时。

## 文件

| 文件 | 大小 | SHA-256 |
|---|---|---|
| pro_toolbox-1.3.4.zip | 8,506,065 B | 540482A133B35B69AF2723487A2EEB73EBEF75FA6EF3736879C13C5513A40F9F |
| pro_toolbox-1.3.4-light.zip | 210,943 B | 5223E6A9184E8F8959189BF5396FBDD3F7F2EE4D73F360A503589B4BE61B5CF6 |

## 安装

1. 从 GitHub Releases 下载 full 或 light ZIP。
2. 先备份已安装插件目录中的 addons/workspace_config.json 和任何本地自定义
   模块。
3. QGIS → 插件 → 管理并安装插件… → 从 ZIP 安装，选择 ZIP 安装或覆盖
   Pro Toolbox。
4. 需要时恢复本地运行时配置/自定义模块，并完全重启 QGIS；按需重新吸附
   并调整宽度。

**仓库：** KGSINYA/qgis-pro-toolbox · **许可证：** GPL-3.0-or-later
