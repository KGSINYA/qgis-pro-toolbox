# Pro Toolbox v1.3.3 — Raster Auto Enhance, reliable QA view focus, and quieter autosave

**Release date:** 2026-12-24 · **QGIS:** 3.16–3.99 · **License:** GPL-3.0-or-later

Pro Toolbox now ships ten production tools (01–09 plus 99); `metadata.txt` and
both READMEs list the full set. This release adds the built-in
**09 · Raster Auto Enhance** module and fixes three pieces of everyday
behaviour carried over from 1.3.2: after a QA mark the next feature is focused
reliably across coordinate systems, autosave skips intervals that contain no
edits, and module sort weights are plain 1..N ranks again.

## ✨ What's new

### 09 · Raster Auto Enhance (影像自动均衡)

- **One-click display stretch** — computes per-band stretch limits from a
  sampled histogram with **StdDev ±2.0** (default), **Soft Clip 0.5–99.5%** or
  **High Contrast Clip 2–98%**, and applies them through the QGIS raster
  renderer. The optional **Skip zeros** mask treats zero as nodata / black
  border. Neither mode writes source pixels.
- **Stretch to the current extent (once)** — recalculates the percentile limits
  from the current map-canvas extent (transformed into the layer CRS) and
  applies them once; it does not change the saved default mode.
- **Band combination presets** — eight common combinations (true-colour BGR,
  Sentinel-2, Landsat 8/9, CIR, SWIR and more) both set the renderer bands and
  re-apply the current default stretch so contrast never runs out of step with
  a band switch.
- **Optional auto-enhance on load** — newly loaded local GDAL rasters can be
  processed with the chosen default mode. This is off until enabled.
- **Reset to Original Style** — the pre-enhancement style is stored as a
  lightweight snapshot in a layer custom property, so it travels with the
  project. The reset restores that snapshot and does nothing (with a clear
  message) when no snapshot exists. Clearing the snapshot property or creating
  a fresh layer removes the restore point.
- **What is sampled, not exact** — the min/max values come from a downsampled
  read (up to roughly 1,024 rows × 1,024 columns), not every pixel. Very small
  or very large rasters may therefore get a slightly different stretch from a
  full-resolution statistics pass.
- **Input checks** — the panel only lists valid local `gdal` rasters, not XYZ /
  WMS / XYZ tile layers. A raster with fewer than three bands, or with a
  missing band, gets an explanatory message; when one or more bands cannot be
  processed, the remaining bands are still handled and the result is reported
  as partially enhanced. If no band can be processed, the module falls back to
  QGIS's own statistics stretch.

### Attribute Review (QA/QC) — reliable next-feature view focus

After an `F8` approve or `F9` flag, the next unreviewed feature is selected and
focused using **QGIS native zoom / pan** on the layer rather than a raw
bounding-box extent. **Zoom** calls `zoomToSelected` followed by a small
1.25× tightening; **Pan** calls `panToSelected`. QGIS does the layer-CRS to
canvas-CRS conversion, so the map no longer jumps away when a layer in, for
example, EPSG:4326 is reviewed on an EPSG:3857 canvas.

### Autosave — skip unchanged intervals

The timer now compares each editable vector layer's undo-stack state and
modified flag with the state recorded after the previous successful snapshot.
If nothing changed, the interval is skipped with a clear status message and no
empty snapshot is created. The baseline is reset when the timer starts or the
folder is changed, so the first tick after that still saves. Failed saves do
not advance the baseline; a save that succeeds for a subset of layers reports
how many were saved and how many failed.

### Module Manager — plain sort weights

The manager no longer multiplies rank by 10 when it displays or stores custom
orders. New weights are plain 1..N integers (and the new module defaults to
order 43, after 08 at 42 and before 99). Existing configurations whose values
are positive multiples of 10 are divided by ten on load, so previously saved
orders stay in the same sequence instead of appearing as 10, 20, 30, ….

### Documentation and verification

- Both READMEs and `metadata.txt` now list **ten production tools (01–09 plus
  99)**. The module table, architecture diagram and example file name reflect
  the new module; the QA/QC row now says “native zoom / pan” instead of the old
  20% buffer claim.
- Tests on QGIS 3.34.1: **18/18 plugin smoke checks** and **37/37
  shortcut-settings checks** passed. `metadata.txt` declares QGIS 3.16 as the
  minimum version.
- Final packaging check: only official addons (01–09 and 99) are inside both
  ZIPs. No local workspace configuration, test module or `workspace_config.json`
  is included; the full ZIP carries the four offline wheels.

## 📦 Assets

| File | Size | SHA-256 |
|---|---|---|
| `pro_toolbox-1.3.3.zip` | 8,466,241 B | `1A98407E9954DF280CCD00E86785B6C0DAA3BF9D03855452EEE7CD5F3730CDB0` |
| `pro_toolbox-1.3.3-light.zip` | 171,119 B | `264A2D265F31116D8342DB5B059E00AC6648FF19765E38F4A83254EBF0F0500F` |

## 🚀 Install

1. Download `pro_toolbox-1.3.3.zip` (or the light package) from
   [GitHub Releases](https://github.com/KGSINYA/qgis-pro-toolbox/releases).
2. In QGIS, open **Plugins → Manage and Install Plugins… → Install from ZIP**,
   select the ZIP, install it and enable **Pro Toolbox**.
3. If the QGIS Plugin Repository listing is still under review, use the GitHub
   Releases ZIP.

**Upgrading from 1.3.2:** install 1.3.3 from ZIP the same way. The local
`addons/workspace_config.json`, `addons/dicts/_painter_config.json` and any
locally generated test modules are runtime data and are not part of either
release ZIP.

Source: [KGSINYA/qgis-pro-toolbox](https://github.com/KGSINYA/qgis-pro-toolbox).

---

# 中文更新说明

Pro Toolbox 现内置 10 个生产工具（01–09 加 99），`metadata.txt` 与中英文 README
均已列出完整工具集。本版新增 **09 · 影像自动均衡** 模块，并修复 1.3.2 留下的
三处日常体验：属性质检的下一要素视图聚焦在不同坐标系下不再把地图带走，
自动存档会跳过没有修改的时段，模块排序权重改回 1..N 的普通名次。

## ✨ 新增内容

### 09 · 影像自动均衡（Raster Auto Enhance）

- **一键显示拉伸** — 用抽样直方图分别计算每个波段的拉伸范围，提供
  **均值 ±2σ**（默认）、**温和截断 0.5–99.5%**、**高对比度截断 2–98%**，并通过
  QGIS 栅格渲染器生效。勾选 **跳过 0 值** 可把 0 当作黑边 / 无效像元；
  上述处理都不写入源像元。
- **按当前视野重新拉伸（单次）** — 按当前地图画布范围重新估算百分比限值
  （先转换到图层坐标系）并只应用这一次，不会改动已保存的默认模式。
- **8 组常见波段组合预设** — 包括真彩色 BGR、Sentinel-2、Landsat 8/9、
  CIR、SWIR 等；切换波段后会按当前默认拉伸模式重新计算对比度，波段与
  拉伸不会脱节。
- **可选新加载自动处理** — 对新加载的本地 GDAL 栅格套用当前默认模式；
  默认关闭，可在面板中启用。
- **一键还原影像原始显示** — 首次美化前的样式以轻量快照保存在图层自定义
  属性里，随工程一起保存。有快照时还原到该样式；没有快照时只给出提示，
  不会擅自修改显示。清除该自定义属性或新建图层后不再有还原点。
- **抽样估算，不是全量精确统计** — 最小 / 最大值来自降采样读取（约最多
  1,024 行 × 1,024 列），并非逐像元。极小或极大的影像与全分辨率统计得到的
  拉伸值可能略有差别。
- **输入处理** — 面板只列出有效的本地 `gdal` 栅格，不会列出 XYZ / WMS /
  XYZ 瓦片等在线底图。波段少于三个或某个波段缺失时会说明原因；部分波段可
  处理时仍会完成其余波段并提示“部分完成”；一个波段都处理不了时回退到
  QGIS 原生统计拉伸。

### 属性质检（QA/QC）— 可靠的下一要素视图聚焦

按 `F8` 通过或 `F9` 存疑后，下一个未审要素现在用 **QGIS 原生缩放 / 平移**
聚焦图层要素，而不是直接把以图层坐标系表示的包围盒当成画布范围使用。
**自动缩放** 先 `zoomToSelected` 再收紧到 1.25 倍；**仅平移** 用
`panToSelected`。坐标系转换由 QGIS 完成，因此在 EPSG:3857 画布上审查
EPSG:4326 图层时，地图不会再突然跳到别处。

### 自动存档 — 没有新修改就跳过

定时器现在会比较每个可编辑矢量图层的撤销栈状态与“已修改”标记，并和
上一次成功快照之后记录的状态对比：没有变化就跳过本次并给出明确状态提示，
不会生成空快照。启动定时器或切换保存文件夹会把基线清空，所以之后的第一次
定时仍会保存。保存失败时不会推进基线；只有部分图层保存成功时会分别报告成功
与失败的数量。

### 模块管理 — 排序权重改回普通名次

模块管理器显示和保存自定义排序时不再把名次乘以 10。新权重是 1..N 的普通
整数（新模块默认 order 43，在 08 的 42 之后、99 之前）。旧配置中所有值为
10 的正整数倍时，加载时会自动除以 10，已保存的先后顺序保持不变，不会再
显示成 10、20、30……

### 文档与验证

- 两个 README 与 `metadata.txt` 现在都列出 **10 个生产工具（01–09 加 99）**；
  模块表、架构图与示例文件名同步更新。属性质检一行改成“原生缩放 / 平移”，
  不再使用旧的“20% 缓冲”说法。
- 在 QGIS 3.34.1 上：**18/18 项插件冒烟检查**、**37/37 项快捷键设置检查**
  全部通过；`metadata.txt` 最低声明 QGIS 3.16。
- 最终打包检查：两个 ZIP 都只包含官方模块（01–09 与 99），不含本地工作区
  配置、测试模块或 `workspace_config.json`；完整包内含 4 个离线 wheel。

## 📦 文件

（文件大小与 SHA-256 见上方 Assets 表。）

## 🚀 安装

1. 从 [GitHub Releases](https://github.com/KGSINYA/qgis-pro-toolbox/releases)
   下载 `pro_toolbox-1.3.3.zip`（或 light 包）。
2. QGIS → **插件 → 管理并安装插件… → 从 ZIP 安装**，选择 ZIP 安装并启用
   **Pro Toolbox**。
3. 若 QGIS 官方插件库的该版本仍在审核，请使用 GitHub Releases 的 ZIP。

**从 1.3.2 升级：** 同样通过 ZIP 安装 1.3.3。本地
`addons/workspace_config.json`、`addons/dicts/_painter_config.json` 及任何
本地生成的测试模块均属运行时数据，不包含在两个发布 ZIP 中。

**仓库：** [KGSINYA/qgis-pro-toolbox](https://github.com/KGSINYA/qgis-pro-toolbox) ·
**许可证：** GPL-3.0-or-later
