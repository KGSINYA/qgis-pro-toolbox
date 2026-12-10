# Pro Toolbox v1.3.1 — Outline-based QA rendering and NoData-aware VRT mosaics

**Release date:** 2026-12-10 · **QGIS:** 3.16–3.99 · **License:** GPL-3.0

Two of the daily-driver modules got a substantial upgrade: the QA/QC console now
draws outlines instead of filled polygons, and the raster cleaner can build a
black-border-free virtual mosaic without touching a single source TIFF.

## ✨ What's new

### 04 · Attribute review (QA/QC)

- **Simple-line outline rendering** — `QA_Status` drives red (unreviewed) / green (approved) / purple (flagged) outline layers. The interior stays fully transparent, so selecting a feature highlights only its border instead of covering the basemap with yellow fill.
- **Configurable outline colours** — pick each status colour in the panel and re-apply instantly.
- **Dual-key blind marking** — `F8` = approve (1), `F9` = flag (2), then auto-cruise to the next unreviewed feature. The pair avoids native QGIS shortcut conflicts and keeps working while the panel is floating.

### 07 · Raster cleaner & VRT mosaic

- **NoData-aware VRT mosaic (new tab)** — build a `.vrt` from every raster in the project or from a disk folder. GDAL injects the background value (e.g. RGB `0 0 0`) and an alpha channel at build time, so overlapping upper tiles no longer cover valid imagery with black edges.
- **Pre-flight validation** — input CRS and band counts are checked before the build; mismatched rasters are reported and blocked instead of producing a broken mosaic.
- **Optional `.ovr` pyramids** — off by default for instant VRT creation; enable when hundreds of scenes need faster zooming.
- **Background thread + cancel-safe shutdown** — heavy mosaics no longer freeze the QGIS window.
- **Sources stay read-only** — original TIFF files and their metadata are never modified; only the `.vrt` (and optional `.ovr`) is written.

### Packaging and docs

- `metadata.txt` built-in module list now follows the human reading order 01 → 07 → 99 instead of starting with 04.
- READMEs updated with the new shortcuts, the VRT workflow and refreshed package sizes.

## 📦 Assets

| File | Size | SHA-256 |
|---|---|---|
| `pro_toolbox-1.3.1.zip` | 8,421,417 B | `e18e17c95af5da7c3ac7dd3dee58d424deac6aee35630134fcef8a3c6c1b2f64` |
| `pro_toolbox-1.3.1-light.zip` | 126,295 B | `adb69df772ec9c2f9a70b5d08cae1edfadacd52d5f46398f7bde482adf37507b` |

## 🚀 Install

QGIS → **Plugins → Manage and Install Plugins → Install from ZIP** → pick `pro_toolbox-1.3.1.zip`.
Once approved on plugins.qgis.org, **Pro Toolbox** can also be installed from the plugin manager directly.

---

# 中文更新说明

04 与 07 两个高频模块迎来实质性升级：属性质检改为“只画轮廓”的渲染方式，影像去黑边新增无黑边 VRT 虚拟镶嵌。

## ✨ 新增内容

### 04 · 属性质检

- **简单线轮廓渲染**：按 `QA_Status` 自动生成红（未审）/ 绿（已通过）/ 紫（存疑）三态轮廓，内部 100% 透明，选中要素时只高亮边界、不再用黄色填充遮挡底图。
- **轮廓配色可改**：面板里直接取色，立即重绘。
- **双键盲操打标**：`F8` = 合格通过（1），`F9` = 存疑待改（2），打标后自动跳转下一个未审图斑；避开 QGIS 原生快捷键冲突，面板浮动时依然响应。

### 07 · 影像去黑边与 VRT 虚拟镶嵌

- **无黑边 VRT 虚拟镶嵌（新增 Tab 2）**：从工程图层树或指定文件夹批量构建 `.vrt`。GDAL 在构建内核层直接注入背景值（如 RGB `0 0 0`）与 Alpha 通道，重叠区上层黑边不再遮挡下层有效影像。
- **拼接前安全预检**：自动校验所有输入影像的 CRS 与波段数，混入异常影像时弹窗拦截，避免生成错乱结果。
- **可选 `.ovr` 外部金字塔**：默认关闭以保持秒级生成，海量影像需要快速缩放时再勾选。
- **后台线程 + 安全退出**：大任务不再卡死 QGIS 主界面。
- **源文件只读**：原始 TIFF 及其元数据全程不改，只写出 `.vrt`（及可选的 `.ovr`）。

### 打包与文档

- `metadata.txt` 的内置模块列表改为按人类阅读习惯 01 → 07 → 99 排列，不再从 04 开头。
- 两版 README 同步新快捷键、VRT 流程与包体大小。
