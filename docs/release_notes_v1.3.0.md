# Pro Toolbox v1.3.0 — Window state, live search, Alt+T and team config

**Release date:** 2026-12-08 · **QGIS:** 3.16–3.99 · **License:** GPL-3.0

This release turns the dock into a real daily driver: it remembers where it was,
comes back from the taskbar, finds the right tab in one keystroke, and lets a
whole team share the same workspace layout.

## ✨ Highlights

- **Windows taskbar grouping** — the floating dock now injects `WS_EX_APPWINDOW`, so minimizing it drops it into the QGIS taskbar group instead of shrinking to a tiny title bar in the corner.
- **Stateful dock** — window geometry, screen position, floating/docked state and the last active tab (`last_active_rel_id`) are persisted and restored on the next QGIS launch.
- **Live search with adaptive layout** — the navigation bar search box and the view combo share a 3:4 elastic layout; the combo stays compact when collapsed, widens its popup to the longest category folder name, and shows the full name in a tooltip.
- **Alt+T global hotkey** — summon, restore from minimize, or hide the dock without leaving the canvas.
- **Module isolation + Traceback viewer** — a crashing or syntactically broken module is no longer silently lost: it is highlighted as `❌ Load error` in the module manager, and double-clicking it opens the full Python traceback in a dark panel.
- **Team workspace config** — export/import the category aliases, sort weights, global pins and enabled list as a `.json` file.

## 🐛 Fixes and hardening

- First click no longer flickers or needs a second click (signal blocking and window-handle initialization reordered, plus `isMinimized()` restore handling).
- The sidebar "Category bookmarks" title now follows the English/Chinese switch.
- Module-manager sort weights now match what is actually persisted.
- Unloading a category or hot-reloading frees child widgets with `deleteLater()`, removing the memory leak.
- Deleting a category no longer uses recursive `shutil.rmtree`: modules are migrated back first, only empty folders are removed, and name conflicts or non-empty folders are blocked.
- Invalid Windows file names and `_` / `.` prefixes are rejected with a clear message.
- A deleted active category falls back to the "All tools" view instead of a broken navigation state.
- Module rescanning is roughly twice as fast: navigation refresh and hot reload now share a single scan pass.

## 📦 Assets

| File | Size | SHA-256 |
|---|---|---|
| `pro_toolbox-1.3.0.zip` | 8,417,139 B | `b8d81f5787aee277ecc8598442f854546f384053c5a5308c1237c0b2972c51dc` |
| `pro_toolbox-1.3.0-light.zip` | 122,017 B | `8034361d73dc411b16e4b6de92709177b61089276b3378e94db87e043ba8454c` |

The full package bundles four offline wheels (`python-docx`, `lxml` cp39 + cp312,
`typing_extensions`); the light package ships code only — every module except
Word reports works immediately.

## 🚀 Install

1. QGIS → **Plugins → Manage and Install Plugins → Install from ZIP** → pick `pro_toolbox-1.3.0.zip`.
2. Or clone this repository into your QGIS profile's `python/plugins/pro_toolbox` folder.
3. Once the plugin is approved on plugins.qgis.org, you can also search **Pro Toolbox** in the plugin manager.

---

# 中文更新说明

本版把插件 Dock 变成了真正能"日常挂着用"的工作台：记得上次的位置，能从任务栏回来，一次搜索就找到模块，还能让整个团队共用同一套工作区布局。

## ✨ 主要新增

- **Windows 任务栏分组最小化**：通过 `WS_EX_APPWINDOW` 让浮动窗口最小化后归入任务栏的 QGIS 图标组，不再缩成屏幕左下角的小标题栏。
- **窗口状态记忆**：位置、尺寸、浮动/停靠状态和最后激活的模块页签（`last_active_rel_id`）都会持久化，下次启动 QGIS 自动恢复。
- **实时搜索 + 自适应比例**：导航栏搜索框与视图下拉框按 3:4 弹性分配；下拉框收起时保持紧凑，弹出列表按最长分类文件夹名加宽，并支持 Tooltip 显示全称。
- **Alt+T 全局快捷键**：画布作业时随时呼出、从最小化还原或隐藏工具箱。
- **模块异常隔离 + Traceback 查看器**：加载失败的模块在管理器中以"❌ 加载异常"红色标出，双击即可查看完整 Python 报错堆栈。
- **团队工作台配置导入/导出**：分类双语别名、排序权重、全局常驻与启用清单可打包成 `.json`，团队一键同步。

## 🐛 修复与加固

- 修复首次点击闪烁、需要点两次才打开的问题（重排信号阻塞与窗口句柄初始化时序，补 `isMinimized()` 还原判断）。
- 修复侧边栏"分类书签"标题不随中英文切换的问题。
- 修复模块管理器排序权重显示与实际保存不一致。
- 卸载分类/热重载时用 `deleteLater()` 释放子控件，消除内存泄漏。
- 删除分类不再递归强删：先回迁模块、只清理空目录，重名或非空目录会主动拦截。
- 拦截 Windows 非法文件名与 `_` / `.` 前缀文件。
- 配置里的激活分类被外部删除时，自动回退到"全部工具"视图。
- 合并导航刷新与模块挂载的重复扫描，热重载约提速一倍。
