# Pro Toolbox

<div align="center">

<img src="assets/logo.png" width="96" alt="Pro Toolbox 图标">

### QGIS 里的 AI 原生微应用工作台与热插拔容器

**别再为每个小需求装一个插件。** 把一个 `.py` 文件丢进 `addons/`，它就会成为统一工作台里的一个干净 Tab——零样板代码、零插件管理器臃肿、零重启。

[English](./README.md) | [简体中文](./README_zh.md)

![QGIS](https://img.shields.io/badge/QGIS-%E2%89%A5%203.16-589632?style=flat-square&logo=qgis&logoColor=white)
![License](https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.x-3776AB?style=flat-square&logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey?style=flat-square)
![PRs](https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square)
![Version](https://img.shields.io/badge/version-1.3.4-orange?style=flat-square)

</div>

---

## 这是什么

Pro Toolbox 是一个 QGIS 的**微内核工作台**，而不是又一份插件合集。内核（`main.py` 及内部 `pt_core/`、`pt_ui/` 模块）负责一个 Dock、一个 Tab 宿主、一个模块加载器、一个双语运行时、命令面板、当前图层建议、统一任务中心与操作日志、模块/分类管理器，以及共享快捷键注册表。其余一切——自动存档、质检审查、表格转点、Word 报表、影像去黑边、影像自动均衡、分类表快捷填属性，甚至 AI 模块工坊——都是 `addons/` 下的**独立微应用**，运行时被发现并挂载。

结果：10 个生产工具收在一个 Dock 里，按工作流归入可拖拽的分类书签，免重启热插拔；任何会向大模型提需求的 GIS 从业者，都能用一个文件继续扩展它。

| | |
|---|---|
| **内核** | `main.py` + `pt_core/` + `pt_ui/`——Dock、加载器、i18n、命令面板、上下文建议、任务中心、模块管理器和共享快捷键注册表 |
| **微应用契约** | 继承 `BaseAddon`，设置 `title` / `order`，实现 `setup_ui()` 与 `unload()` |
| **发现机制** | `addons/*.py` 及一层子文件夹；`_` 开头的文件名会被跳过 |
| **组合方式** | 分类书签（按工作流）→ 全局置顶 → 拖拽排序 |
| **界面** | 运行时双语（中文 / English），无 `.ts` / `.qm` 编译步骤 |
| **网络** | 无。无遥测、无云端调用、无 API Key |
| **许可** | GPL-3.0-or-later |

---

## ✨ v1.3.4 新特性

- **全局命令面板（`Ctrl+K`）** — 在 QGIS 主窗口、浮动工具箱或其他 QGIS 面板中搜索模块、动作、设置和拼音首字母。原来的模块名搜索框合并为一个可点击的搜索按钮，悬停提示显示当前快捷键。旧模块按钮以安全定位方式加入；部分内置安全动作通过 `get_commands()` 可直接执行。
- **当前图层上下文建议** — 标签页上方新增紧凑建议栏，根据当前活动图层推荐操作。栅格建议影像自动均衡和影像去黑边与 VRT；矢量建议属性质检和快捷填属性；无几何属性表只建议快捷填属性；没有图层时提供添加数据。属性质检和影像自动均衡会自动接收当前图层。
- **统一任务中心与操作日志** — 底部状态栏显示正在运行任务的进度和取消按钮、最近一次成功/失败原因、输出目录按钮和日志按钮。自动存档、Shapefile 批量导出、表格转点与批量出图、Word 报表和 VRT 虚拟镶嵌都会上报进度；最近任务记录持久化到 `workspace_config.json`。自动存档只显示是否开启、上次存档时间和快照数量，不显示倒计时。
- **吸附与窄窗口布局** — 吸附到 QGIS 或窗口变窄时顶部自动切换紧凑控件，模块页通过滚动容器访问，吸附宽度会被记住。紧凑模式语言选择器显示完整的 `中文` / `EN`。
- **自动存档与导出安全** — 存档路径显示是否可写及剩余空间，提供紧凑快照列表（双击可恢复）；Shapefile/表格导出前给出预检摘要，包括图层数量、CRS、覆盖冲突、目录可写性和剩余空间。

完整的中英文发布说明见 [docs/release_notes_v1.3.4.md](docs/release_notes_v1.3.4.md)。

---

## ⚡ 核心亮点实机演示（告别重启，怎么顺手怎么来）

### 1. 不会写代码？让 AI 替你造工具
完全不用啃枯燥的 PyQGIS 文档！输入文件名、标题和你的大白话需求，一键复制专属提示词发给任意 AI，把生成的代码贴回来点一下热加载，新工具立马出现在界面上，连 QGIS 都不用重启。

![AI工坊生成与热加载](docs/gifs/zh/ai_studio_1.gif)

#### 单个 `.py` 脚本拖入即用
别人发你的 `.py` 脚本怎么装？点开 `addons` 文件夹直接拖进去，点一下“重新扫描”，一秒变成你的可视化面板。
![单文件拖入热加载](docs/gifs/zh/ai_studio_2.gif)

#### 整个文件夹拖入，秒变专项工具合集
把装满多个 `.py` 脚本的整个文件夹直接丢进 `addons`，插件会自动识别并生成一个分类合集书签，全套专项工具一次性配齐。
![文件夹合集热加载](docs/gifs/zh/ai_studio_3.gif)

---

### 🗂️ 2. 丝滑的组件拖拽与书签归类

#### 顺手怎么来就怎么摆
嫌顶部标签页顺序不顺手？鼠标按住直接左右拖动换位置，把最常用的工具放在最顺手的地方。
![左右拖动调整顺序](docs/gifs/zh/module_mgr_1.gif)

#### 文件夹归类 + 全局常驻（`📌`）
右键新建分类文件夹，把顶部组件直接拖进去归类（或右键塞进文件夹）；高频工具一键设为“📌 全局常驻”，切换任何分类都随时待命。
![新建文件夹与全局常驻](docs/gifs/zh/module_mgr_2.gif)

#### 可视化总控面板
工具多了也不乱，在管理器里自由拖拽调换顺序、批量设置常驻组件、清理删除文件夹，所有配置实时生效。
![模块分类与管理器](docs/gifs/zh/module_mgr_3.gif)

---

## 🖼️ 界面一览

每一个面板都是真实 Dock 页签，不是效果图。

| | |
|:---:|:---:|
| **💾 自动存档**<br><img src="docs/screenshots/zh/01_autosave.png" width="410"> | **🗂️ 图层切换**<br><img src="docs/screenshots/zh/02_layer_switch.png" width="410"> |
| **✅ 属性质检**<br><img src="docs/screenshots/zh/03_qa_qc.png" width="410"> | **⚡ 快捷输入**<br><img src="docs/screenshots/zh/04_quick_input.png" width="410"> |
| **📝 Word 报表**<br><img src="docs/screenshots/zh/05_word_report.png" width="410"> | **🧹 影像去黑边**<br><img src="docs/screenshots/zh/06_raster_cleaner.png" width="410"> |
| **📊 表格转点制图**<br><img src="docs/screenshots/zh/07_table_to_points.png" width="410"> | **✨ 模块工坊**<br><img src="docs/screenshots/zh/08_ai_studio.png" width="410"> |

原图（可放大）在 [`docs/screenshots/zh/`](docs/screenshots/zh/)。

## 💡 为什么需要它？架构哲学与降维打击

在 AI 辅助编程时代，**任何人都能在几分钟内让大模型写出一个 50 行的 PyQGIS 小工具**。真正困难的已经不是“写工具”，而是“把工具放在哪”：怎么让它跑起来、怎么让二十个小工具不把 QGIS 顶栏塞爆、怎么把它交给同事而不必走一遍打包仪式。

这正是本项目要解决的问题：不是“更多工具”，而是**装工具的容器**。

### QGIS 里组合工作的四种方式

| 维度 | QGIS 插件管理器 | Processing 工具箱 | 用户配置（Profiles） | **Pro Toolbox** |
|---|---|---|---|---|
| **组合单元** | 一整个插件：目录、`__init__.py`、`metadata.txt`、图标、注册、重启 | 一个 Processing 算法：一次性弹窗，没有常驻 UI | 整个 QGIS 状态：插件、工具栏、设置，**还要新开进程** | **一个 `.py` 微应用**：继承 `BaseAddon`，丢进去，重新扫描 |
| **新增一个 50 行工具的成本** | 脚手架 + 元数据 + 打包 ZIP + 重启 + 重新启用；20 个工具 = 20 个工具栏按钮 + 更慢的启动 | 写脚本、包一层算法；仍然没有 Dock、没有全局快捷键 | 不适用（配置切换的是整套环境） | **一个文件、零样板、统一 Dock 里的一个 Tab、无需重启** |
| **UI 与交互能力** | 每个插件自带 Dock/工具栏，重复建设 | 模态对话框：无法常驻屏幕、无法监听全局按键、无法响应实时选择集 | 无（纯环境切换） | **常驻交互式 Dock**：全局快捷键（`F8`/`F9`）、画布实时选择、进度仪表盘、地图工具、内联表单 |
| **按项目组合与热重载** | 只能启停整插件，实际都要重启 | 不适用 | 切换配置要重启 QGIS，公共上下文丢失 | **分类书签 + 全局置顶**：把模块拖进按工作流划分的文件夹，常用模块置顶后在所有分类可见；原地热重载，不重启 |

### 1. 突破插件管理器 —— 单文件微应用协议

官方插件体系是为**重量级、独立发版的大软件**设计的。一个 50 行的小工具，仍然需要目录、`__init__.py`、`metadata.txt`、图标、工具栏按钮，以及一次 QGIS 重启。乘以团队里二十个小工具，就是顶栏爆炸、启动变慢，和一堆没人维护的半成品插件。

Pro Toolbox 用**单文件契约**替代整套打包仪式：

```python
from base_addon import BaseAddon, tr
from qgis.PyQt.QtWidgets import QLabel, QVBoxLayout


class HelloAddon(BaseAddon):
    title = tr("👋 你好", "👋 Hello")
    order = 8

    def setup_ui(self, parent):
        layout = QVBoxLayout(parent)
        layout.addWidget(QLabel(tr("你好，QGIS！", "Hello, QGIS!")))
        layout.addStretch()

    def unload(self):
        pass
```

把 `08_hello.py` 放进 `addons/`，点一下 **重新扫描并加载**，工具就以 Tab 的形式出现了——没有 metadata、没有图标注册、没有重启。加载器会自动注入 `tr` / `BaseAddon`，把每个继承契约的类按 `order` 挂载；放进分类子文件夹，它就会出现在对应分类下。

### 2. 突破 Processing —— 常驻交互式 Dock

Processing 擅长**批处理、跑完即走**。它在结构上无法成为高频审查控制台：算法对话框不能常驻屏幕，不能在你平移画布时监听 `F8`，不能让当前图斑保持亮黄高亮，更不能实时更新“已通过 / 存疑 / 剩余”的进度仪表盘。

Pro Toolbox 面向的是相反的工作负载：**人在回路、键盘优先、与画布高频联动**。内置的质检微应用就是证明：一只手按 `F8` / `F9`，下一个未审要素自动选中并缩放，红/绿/紫轮廓在要素边界实时渲染，进度条随着工作前进。

### 3. 突破用户配置 —— 分类书签与拖拽归类

当团队积累到几十个模块时，全部加载并不是选项：Dock 会拥挤到不可读，内存也会上涨。QGIS 的**用户配置**解决的是另一个问题——它切换整套环境，必须启动新进程，公共配置与当前工程上下文都会丢失。

Pro Toolbox 用的是**物理分类文件夹 + 可拖拽的书签侧栏**，而不是重量级的“预设”：

- ⚙️ **模块管理器**列出所有已发现的模块，支持启用、置顶、排序，并提供可拖拽的树形视图。
- 模块放在 `addons/` 下的真实子文件夹里（例如 `addons/02_遥感影像处理/`）；左侧**分类书签**在分类之间切换，目录名按当前语言自动显示中英双语。
- 把模块 Tab 拖到书签上，即可把它移入该分类；拖到全局置顶槽，则它在所有分类中都可见。
- 外部 `.py` 文件可以直接拖到书签或管理器树上：自动复制进对应文件夹并热挂载。
- 右键书签、Tab 或树节点，可以重命名分类（支持 `中文名 | English Name` 别名）、删除分类（内部 `.py` 会移回 `addons/` 根目录，不会删除源码），或在系统文件管理器中打开目录。
- 切换分类或界面语言会执行**原地热重载**——模块先卸载再重新实例化，通常远低于 1 秒，不需要重启 QGIS。
- 视图与置顶状态持久化在 `addons/workspace_config.json`，旧配置文件仍然可读，只是不再暴露旧版预设入口。

### 4. AI 原生的共创闭环

`99` **AI 模块工坊**把“我希望 QGIS 能做 X”变成一个新 Tab：

1. 生成一份 **32 行契约提示词**（契约、双语、生命周期、样式规范）。
2. 你把它粘给 DeepSeek / ChatGPT / 任意模型——**QGIS 不发请求、不需要 API Key**。
3. 把返回的单文件代码粘回来；工坊执行 **AST 预检**（语法、契约形状、危险写法）。
4. 一键写入 `addons/` 并热挂载，无需重启。

分发同样扁平：一个微应用就是**一个 `.py` 文件**。发到聊天里、提交进仓库、丢进共享目录，就是全部“发版流程”。

> **它不是什么：** 它不替代插件管理器（不安装 QGIS 插件），不替代 Processing（面向交互式工作），也不是配置切换器（它组合模块，不切换环境）。它是夹在这三者之间、此前缺失的那一层。

---

## 🧩 内置微应用（v1.3.4）

| # | 模块 | 做什么 | 差异点 |
|---|---|---|---|
| 01 | 💾 **自动存档** | 按定时器为正在编辑的图层保存 GPKG 快照；**没有新修改的时段会跳过**（比较撤销栈状态与图层已修改标记）；轮转保留最近 *N* 份；一键回溯；路径可写性/剩余空间提示和紧凑快照列表；批量导出 Shapefile 前显示预检摘要 | 面向崩溃设计；快照是任何软件都能直接打开的 GPKG |
| 02 | 🗂️ **图层切换** | `←` / `→` 在命名图层组内轮播可见性，并给出屏幕提示 | 纯键盘的对比工作流，手不用离开画布 |
| 03 | ⚡ **快速录入** | 小键盘热键通过 Win32 热键 API（`SendInput`，Unicode）注入配置文本 | 画布有焦点时也生效，不与 QGIS 快捷键打架；仅 Windows |
| 04 | ✅ **属性质检** | 创建 `QA_Status`；用**简单线轮廓**渲染——**红 = 未审、绿 = 已通过、紫 = 存疑**；内部完全透明，选中时只高亮边界、不涂黄遮挡底图；`F8` 通过 / `F9` 存疑；自动选中并用 QGIS 原生缩放/平移聚焦下一个未审要素；实时进度盘；上一 / 下一 / 重置；轮廓颜色可改 | 单手审查控制台：标记、跳转、看进度——没有对话框，没有图层重载 |
| 05 | 📊 **表格转点** | 坐标跳转（十进制与度分秒、经纬填反纠正、EPSG 预设）、图面拾取取点，再把 Excel/CSV 行映射为点；可导出 Shapefile；按 96/150/300 DPI 批量出图 | 坐标工具与批量制图合一 |
| 06 | 📝 **Word 报表** | 从既有 `.docx` 表格读取表头，让每列映射到字段或图片，再逐要素填一行 | 模板驱动，不是固定报表；python-docx 与 lxml 以离线 wheel 随包 |
| 07 | 🖼️ **影像去黑边与 VRT** | **Tab 1**：清除黑边 / NoData、精确 RGB 透明、自动监听新加入的栅格、重采样、对比度拉伸、透明度；**Tab 2**：从工程图层或文件夹构建无黑边 **VRT 虚拟镶嵌**——GDAL 构建时注入背景值 + Alpha（重叠区不再被黑边遮挡）、CRS/波段预检、可选 `.ovr` 金字塔、后台线程、源文件只读 |
| 08 | 🏷️ **快捷填属性** | 导入 CSV/XLSX 分类表，把分类表列映射到图层字段并可按填写组（如默认/前时相/后时相）区分；**批量填选中图形**、**画新图形时自动填**、查错与批量修复、自动对齐其他列、拼音首字母搜索，并可把分类表设为 **QGIS 原生 ValueMap 下拉**；`Alt+1`–`Alt+5` 用最近项，`Alt+Q` 切组 | 一张分类表驱动的属性录入；多列成组，批量修改可一步撤销 |
| 09 | 🎨 **影像自动均衡** | 按波段抽样直方图一键做显示拉伸：均值 ±2σ、温和截断（0.5–99.5%）或高对比度截断（2–98%）；可选跳过 0 值；按当前视野单次重新拉伸；8 组常见波段组合预设；可选对新加载的本地栅格自动均衡；首次美化前的样式快照随工程保存，可一键还原 | 只修改显示、不改源文件；**一键还原影像原始显示**恢复保存的快照 |
| 99 | ✨ **AI 模块工坊** | 契约提示词 → 外部大模型 → AST 预检 → 写入 `addons/` → 热挂载 | 唯一一个产出**持久 QGIS Tab**（而不是聊天窗口）的“AI 功能” |
| — | 🧩 **模板** | `addons/_template_addon.py`，加载器会跳过 | 复制它，15 行开始写新微应用 |

外加内核 UI：**命令面板**、**当前图层建议栏**、**任务中心与操作日志**、**模块管理器**（启用 / 置顶 / 排序 / 分类文件夹 / 可拖拽树）、旁边的 **⌨️ 快捷键设置**窗口、左侧**分类书签**、Tab 拖拽排序、右键菜单、运行时**中文 / English** 切换、重新扫描按钮。01、05、06、07 的耗时操作会统一上报到任务栏和操作日志。

---

## 🏗 架构

```mermaid
flowchart LR
    subgraph Kernel["main.py — 微内核"]
        D[Dock + Tab 宿主]
        L[模块加载器<br/>根目录 + 一层子文件夹]
        I[i18n 运行时<br/>tr zh/en + QSettings]
        W[分类管理器<br/>书签 + 别名]
        M[模块管理器<br/>启用 / 置顶 / 拖拽]
        K[共享快捷键注册表<br/>+ 设置窗口]
    end

    subgraph Modules["addons/ — 微应用"]
        A1[01 自动存档]
        A2[02 图层切换]
        A3[03 快速录入]
        A4[04 属性质检]
        A5[05 表格转点]
        A6[06 Word 报表]
        A7[07 影像去黑边]
        A8[08 快捷填属性]
        A09[09 影像自动均衡]
        A9[99 AI 模块工坊]
        T[_template_addon.py]
    end

    subgraph Runtime["运行时辅助"]
        B[BaseAddon 契约]
        R[离线 wheel 加载器<br/>libs/ + libs/_extracted]
        S[workspace_config.json]
    end

    D --> L
    L -->|发现 + 执行| Modules
    L --> B
    Modules -->|title / order / setup_ui / unload| D
    M --> S
    W --> S
    L --> I
    Modules -->|注册快捷键| K
    A6 --> R
    A9 -->|写入新 .py| Modules
```

**模块生命周期**

1. `main.py` 扫描 `addons/`（根目录 + 一层子文件夹），跳过 `_` 或 `.` 开头的文件。
2. 每个文件执行前预注入 `tr`、`BaseAddon`、`current_language`、`language_label`、`set_language`。
3. 继承 `BaseAddon` 的类按 `order` 排序（置顶优先、`99` 永远最后），挂载为当前分类视图的 Tab。
4. 切换分类或界面语言时调用 `unload_all_addons()`（逐个执行模块的 `unload()`）并重新实例化可见文件——即热重载。
5. 某个模块导入失败不会拖垮整体：其余模块继续加载。

---

## ⚡ 3 分钟写出第一个微应用

```python
# addons/10_hello.py
from base_addon import BaseAddon, tr
from qgis.PyQt.QtWidgets import QLabel, QVBoxLayout


class HelloAddon(BaseAddon):
    title = tr("👋 你好模块", "👋 Hello addon")
    order = 9

    def setup_ui(self, parent):
        layout = QVBoxLayout(parent)
        layout.addWidget(QLabel(tr("你好，QGIS！", "Hello, QGIS!")))
        layout.addStretch()

    def unload(self):
        pass
```

1. 把文件保存进 `addons/`（也可以放进分类子文件夹）。
2. 点 **🔄 重新扫描并加载**。
3. Tab 出现了——没有重启、没有 metadata、没有打包。

契约要点：保留 `title`、`order`、`setup_ui(parent_widget)`、`unload()`；在 `unload()` 里释放你创建的每个 QObject/快捷键；界面字符串写成 `tr("中文", "English")`；不要硬编码绝对路径。

---

## 📦 安装

### 方式 A —— ZIP 安装（推荐）

1. 从 [Releases](https://github.com/KGSINYA/qgis-pro-toolbox/releases) 下载 `pro_toolbox-1.3.4.zip`。
2. QGIS → **插件 → 管理并安装插件… → 从 ZIP 安装**。
3. 选择 ZIP、安装、启用 **Pro Toolbox**。
4. 从 **插件 → Pro Toolbox**（或工具栏按钮）打开。

ZIP 内层已经是 `pro_toolbox/`，不要再手动套一层文件夹。

**从已安装副本升级前：** QGIS“从 ZIP 安装”会先删除旧插件目录。请先备份 `addons/workspace_config.json` 和本地自定义模块，安装新 ZIP 后再恢复运行时文件，并完全重启 QGIS。

### 方式 B —— 克隆到配置目录

```bash
git clone https://github.com/KGSINYA/qgis-pro-toolbox.git pro_toolbox
```

把 `pro_toolbox` 文件夹放进 QGIS 插件目录：

| 系统 | 路径 |
|---|---|
| Windows | `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\` |
| macOS | `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/` |
| Linux | `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/` |

然后在插件管理器里启用，点 **重新扫描并加载**。

### light 包与完整包

| 包 | 体积 | 内容 |
|---|---|---|
| `pro_toolbox-1.3.4.zip` | ≈ 8.1 MB | 插件代码 + 4 个离线 wheel（完整体验） |
| `pro_toolbox-1.3.4-light.zip` | ≈ 210 KB | 仅插件代码；除 Word 报表外全部立即可用 |

---

## 🧠 离线 wheel 与运行时矩阵

Python 依赖以 wheel 形式随包，**首次使用时**解压到 `libs/_extracted/cp<主><次>/` 并前插到 `sys.path`。不需要 `pip`、不需要网络、不需要环境变量。

| Wheel | 标签 | 使用者 |
|---|---|---|
| `python_docx-1.2.0-py3-none-any.whl` | 纯 Python | Word 报表 |
| `typing_extensions-4.16.0-py3-none-any.whl` | 纯 Python | python-docx |
| `lxml-6.1.3-cp39-cp39-win_amd64.whl` | CPython 3.9 / Windows x64 | QGIS ≤ 3.39 的 Word 报表 |
| `lxml-6.1.3-cp312-cp312-win_amd64.whl` | CPython 3.12 / Windows x64 | QGIS ≥ 3.40 的 Word 报表 |

| QGIS / Python | Word 报表 |
|---|---|
| QGIS 3.16–3.39（Python 3.9） | ✅ 已内置 cp39 wheel |
| QGIS 3.40+（Python 3.12） | ✅ 已内置 cp312 wheel |
| macOS / Linux | ⚠️ 需替换为对应平台的 `lxml` wheel（`pip download lxml --only-binary=:all: --platform <平台> --python-version <版本> -d libs`） |

其余 9 个微应用完全不依赖 `libs/`。

---

## ⌨️ 快捷键

| 按键 | 模块 | 动作 |
|---|---|---|
| `Alt+T` | Pro Toolbox | 显示 / 隐藏 / 恢复 Dock（可在快捷键设置里改键） |
| `Ctrl+K` | Pro Toolbox | 打开全局命令面板（可改键，应用级作用域） |
| `Alt+1`–`Alt+5` | 08 快捷填属性 | 用当前填写组里最近 5 条之一，填进选中图形 |
| `Alt+Q` | 08 快捷填属性 | 切换填写组（默认 / 前时相 / 后时相等） |
| `←` / `→` | 02 图层切换 | 在当前图层组内轮播可见性（需先在 02 面板开启） |
| `F8` | 04 属性质检 | 标记当前要素**通过（绿色）**，并巡航到下一个未审要素（审查会话进行中生效） |
| `F9` | 04 属性质检 | 标记当前要素**存疑（紫色）**，并继续巡航（审查会话进行中生效） |
| 小键盘 | 03 快速录入 | 注入配置好的宏文本（仅 Windows） |

顶栏 **⌨️ 快捷键设置**（模块与分类管理旁边）是一个独立窗口：集中列出当前已加载模块注册的快捷键与插件总开关，实时标出与 QGIS 原生快捷键的冲突和重复，支持点击改键、✕ 清空与 ↺ 恢复默认；模块直接创建的 `QShortcut` / `QAction` 和 03 小键盘热键以只读方式展示。快捷键覆盖写入 `workspace_config.json`。

质检导航还有 **⬅️ 上一个**、**⏭️ 下一个未审**、**🔄 重置 (0)** 三个按钮，以及“缩放至要素 / 平移居中”模式切换。

---

## 🗂 分类书签 —— 一个工作流一个面板

1. 把模块放进分类文件夹（如 `addons/02_遥感影像处理/`），或在管理器里右键新建分类。
2. 打开 **⚙️ 模块管理器**：勾选要挂载的模块，把必须常驻的置顶，并可在树中拖拽排序。
3. 把模块 Tab 拖到左侧**分类书签**上，即可把它移入该工作流；拖到置顶槽则在所有分类可见。
4. 在主 Tab 栏左右拖动可直接调整顺序，自动保存。
5. 把外部 `.py` 文件拖到书签或管理器树上，会自动复制进对应文件夹并热挂载。
6. 置顶、顺序与分类别名持久化在 `addons/workspace_config.json`；旧配置文件仍可读取。

典型用法：

- **河道测绘流**：把自动存档、快速录入、表格转点、Word 报表归入 `03_矢量与拓扑处理`。
- **遥感质检流**：把属性质检、影像去黑边归入 `02_遥感影像处理`。
- **全部模块**：不筛选分类，所有模块同列，适合培训与演示。

---

## 📖 保姆级实操教程

### 教程一：把二十个脚本收进一个面板（5 步）

1. 把脚本按分类放进子文件夹：`addons/01_通用核心模块/`、`addons/02_遥感影像处理/`……（文件名不要以 `_` 开头）。
2. 每个脚本顶部写 `from base_addon import BaseAddon, tr`，类继承 `BaseAddon`，定义 `title`、`order`、`setup_ui()`、`unload()`。
3. 点 Dock 顶部的 **🔄 重新扫描并加载**。
4. 打开 **⚙️ 模块管理器**：勾选本项目需要的模块，把常驻模块置顶，其余排序。
5. 把 Tab 拖到左侧书签上完成分类归属，或把外部 `.py` 拖到书签里直接安装。

### 教程二：30 秒造一个新工具（AI 工坊）

1. 打开 **99 · AI 模块工坊**，用大白话描述需求（如“按编码字段批量重命名图层”），点 **生成提示词**。
2. 复制提示词 → 粘贴给 DeepSeek / ChatGPT → 把返回的单文件代码贴回工坊。
3. 点 **预检并安装**：AST 预检通过后自动写入 `addons/` 并热挂载，无需重启。

### 教程三：影像去黑边与 VRT 镶嵌（07）

1. 打开 **07 · 影像去黑边与 VRT**。在 **Tab 1** 选择目标栅格（或勾选 **自动监听新导入影像**），选择“把 0/255 写入 NoData”或“精确 RGB 透明”，点应用。
2. 在 **Tab 2（VRT 虚拟镶嵌）** 选择工程内栅格或硬盘文件夹，设定背景值，按需开启 **Alpha 通道** 与 **.ovr 金字塔**，点构建。构建前会自动预检 CRS 与波段数，只生成 `.vrt`（源 TIF 保持只读），完成后以双线性平滑加载。
3. 建议先在副本上试一次，并把输出与原图对照检查。

### 教程四：用分类表批量填属性（08）

1. 打开 **08 · 快捷填属性**，导入 CSV/XLSX 分类表（或点 **📄 示例**），再选择要填写的图层。
2. 检查“分类表的列 → 图层的列”与“填写组”。常见的编号/名称/分类表头会被自动猜出；可以手动加行、删行或调整。
3. 在列表里选中一条，点 **✅ 填进选中图形**；也可以勾选 **✏️ 画新图形时自动填当前已选项**，或去 **🔍 查错与批量修改** 页查错、修复。点 **📋 设为图层下拉菜单** 可把分类表设为 QGIS 原生 ValueMap 下拉。完整说明：[快捷填属性指南](docs/module08_guide_zh.md)。

---

## 🔒 隐私与无网络

- 无 HTTP 请求、无遥测、无崩溃上报、无 API Key。
- 工程数据与生成文件永不离开本机。
- AI 工坊只**生成提示词**，由你自行粘贴给模型；QGIS 本身不发送任何内容。
- 生成的模块先写入本地、经 `ast` 预检再挂载；启用前请像审查任何脚本一样审查代码。
- `workspace_config.json`、`numpad_macro_config.json`、`libs/_extracted/` 都是本地运行时文件，已被 git 忽略。

---

## ❓ 常见问题

**这是插件管理器吗？**
不是。它不安装 QGIS 插件。它组合的是**一个插件内部的模块**——不同的组合单元，不同的生命周期（热挂载、按项目启停、免重启卸载）。

**为什么不直接用 Processing？**
Processing 是跑完即走的批处理。这里是常驻、键盘优先、能响应实时画布并在操作之间保持状态的控制台。

**为什么不直接用用户配置（Profiles）？**
配置切换整套环境并要求新开进程；分类书签只切换模块集合，原地生效，不关闭工程。

**能离线 / 内网使用吗？**
能，这正是设计目标。wheel 随包，无需 pip、无需网络。

**支持哪些 QGIS 版本？**
3.16 到 3.99。内置的 4 个 wheel 覆盖 Windows x64 上的 Python 3.9（QGIS ≤ 3.39）与 Python 3.12（QGIS ≥ 3.40）；其他平台需要为 Word 报表替换匹配的 `lxml` wheel。

**能写自己的模块吗？**
能。复制 `addons/_template_addon.py`，实现 `setup_ui()`，重新扫描即可。一个文件就是一个完整的分发单元。

**切换语言会丢模块状态吗？**
会——切换时模块会重新实例化。这是有意为之：让加载器保持简单、稳健。请先完成手头对话框再切换。

**有哪些 Windows 专属功能？**
快速录入（小键盘宏）使用 Win32 热键 API，在其他平台自动隐藏。其余功能跨平台。

---

## 🗺 路线图

- **1.2** —— 把**已安装的 QGIS 插件**挂载进分类书签（只编排、不安装）；模块 API 契约 v1；为批处理型模块提供 Processing Provider 桥。
- **1.3** —— 任意微应用一键导出为独立 QGIS 插件；可选的策展模块目录 + AST 能力扫描。
- **2.0** —— 签名模块清单、团队一键分发、跨平台离线 wheel 包。

---

## 🤝 参与贡献

- 一个 PR 一个微应用；尽量保持单文件。
- 遵守契约（`title`、`order`、`setup_ui`、`unload`），释放你创建的每个 QObject。
- 所有界面字符串必须 `tr("中文", "English")`；注释与 docstring 使用英文。
- 不引入网络调用、绝对路径、第三方二进制。
- 对每个 `.py` 运行 `python -m py_compile`；如条件允许，再跑 `tests/test_plugin_smoke.py` 和 `tests/test_shortcuts.py`。
- 新增模块的 PR 请附一张截图和一行说明。

---

## 📄 许可

GPL-3.0-or-later。见 [LICENSE](LICENSE) 与 [NOTICE](NOTICE)（第三方 wheel：python-docx MIT、lxml BSD-3-Clause、typing_extensions PSF-2.0）。

## 👤 作者

**KGSINYA** — <kgsinya@163.com>
仓库：<https://github.com/KGSINYA/qgis-pro-toolbox>

## ⚠️ 免责声明

按“原样”提供，不附带任何担保。自动存档快照与生成的报表是便利功能，不是备份策略——请保留你自己的备份。在生产数据上使用新微应用前，请先在工程副本上测试。
