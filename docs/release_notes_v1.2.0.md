# Pro Toolbox v1.2.0 Release Notes

This release refactors the navigation architecture and introduces drag-and-drop interaction across the main panel and the Module Manager.

## What's Changed (English)

* **Drag-and-Drop Ordering and Categorization**
  * **Main tab bar (`DraggableTabBar`)**: drag module tabs left or right to reorder them directly in the dock; the order is persisted automatically.
  * **Bookmark drop (`DropSidebarList`)**: drag a module tab onto the left category bookmarks to move it into that category folder or pin it globally.
  * **Manager tree (`ManagerDragTreeWidget`)**: drag modules between folder nodes or reorder them inside the Module Manager.
  * **External `.py` installation**: drop external `.py` addon files from the file manager onto a bookmark or the manager tree to copy and hot-reload them.
* **Context Menus and System File Manager**
  * Right-click bookmarks, tabs or manager items to assign modules, create or rename categories, safely delete a category (its `.py` files are moved back to `addons/`, never deleted), or open the folder in the system file manager.
* **Bilingual Folder Mapping**
  * Built-in category folders are displayed in English or Chinese automatically (`BUILTIN_FOLDER_I18N`).
  * Custom folder aliases support the `Chinese | English` format while keeping the native local folder name.
* **Unified Navigation Model**
  * Replaced the old workspace-preset UI with Category Bookmarks + Global Pin (`📌`) + drag-and-drop, while remaining backward compatible with existing `workspace_config.json` files.
* **QA/QC Colour Customization**
  * The Attribute Review module now exposes three configurable status colours (unreviewed / approved / flagged) through a colour dialog; the rule-based renderer is re-applied immediately so the map refreshes without a restart.
* **Bilingual AI Module Studio**
  * The studio now generates its contract prompt in the active UI language: English installations receive a fully English prompt (zero Chinese characters), Chinese installations keep the original Chinese prompt.
* **Security**
  * Removed `subprocess` entirely; folders are opened with `QDesktopServices.openUrl()`, clearing Bandit B404/B603/B607 for the plugins.qgis.org scan.

---

## 更新内容（中文说明）

本次 v1.2.0 重构了分类导航架构，并在主界面与管理窗口中全面引入拖拽交互与右键快捷管理。

* **拖拽排序与分类归属**
  * **主界面标签页拖拽**：在主界面顶部左右拖动模块标签调整顺序，自动持久化保存。
  * **跨栏拖拽归类**：把主界面模块标签拖入左侧分类书签栏，完成分类目录移动或设为全局常驻。
  * **管理器树形拖拽**：在“模块与分类管理”窗口中，通过鼠标把模块拖入其他文件夹节点或上下拖动调整顺序。
  * **外部脚本拖入安装**：从系统文件管理器把外部 `.py` 模块文件拖入左侧书签或管理器列表，自动完成复制与热重载。
* **右键菜单与本地目录联动**
  * 为左侧书签栏、顶部模块标签页及管理器列表新增右键菜单：批量分配模块、新建/重命名分类、安全删除分类（内部 `.py` 自动移回 `addons/` 根目录，不删除源码），以及在系统文件管理器中打开对应目录。
* **分类目录智能双语映射**
  * 内置标准分类目录的中英双语映射，切换界面语言时自动同步显示。
  * 支持 `中文名 | English Name` 格式的自定义双语目录别名，同时兼容纯本地化文件夹命名。
* **导航模型统一**
  * 移除旧的“工作区预设”切换，统一为“全部模块 + 全局常驻（`📌`）+ 分类文件夹书签”的单层结构，并自动兼容旧版配置文件。
* **属性质检自定义配色**
  * “属性质检”模块新增三种状态颜色的取色器（未审 / 通过 / 存疑），改色后立即重新应用规则渲染，无需重启即可看到地图配色变化。
* **AI 模块工坊双语提示词**
  * 工坊按当前界面语言生成开发契约提示词：英文界面输出纯英文提示词（零中文字符），中文界面保留原中文提示词。
* **安全**
  * 移除 `subprocess`，改用 `QDesktopServices` 打开目录，消除 Bandit B404/B603/B607 告警。

---

## Assets

| File | Size | SHA-256 |
|---|---|---|
| `pro_toolbox-1.2.0.zip` | 8,409,900 B | `d575a1e6bb1ab12e1a6438d8dd86bcdf967a68dd91d487454ce85b9a45a56001` |
| `pro_toolbox-1.2.0-light.zip` | 114,778 B | `670f1caed4d70595fd4183a71bfd175d83ff1a2a8f43828691a4ce58c8a63a93` |

Full package ships the four offline wheels (Word reports work out of the box); the light package is code only.
