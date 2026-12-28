# Pro Toolbox

<div align="center">

<img src="assets/logo.png" width="96" alt="Pro Toolbox logo">

### An AI-Native Micro-App Workspace & Hot-Swappable Container for QGIS

**Stop installing one plugin per tiny job.** Drop a single `.py` file into `addons/`, and it becomes a clean tab inside one shared workbench — no boilerplate, no plugin-manager sprawl, no QGIS restart.

[English](./README.md) | [简体中文](./README_zh.md)

![QGIS](https://img.shields.io/badge/QGIS-%E2%89%A5%203.16-589632?style=flat-square&logo=qgis&logoColor=white)
![License](https://img.shields.io/badge/License-GPL--3.0-blue?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.x-3776AB?style=flat-square&logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey?style=flat-square)
![PRs](https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square)
![Version](https://img.shields.io/badge/version-1.3.4-orange?style=flat-square)

</div>

---

## What this is

Pro Toolbox is a **micro-kernel workspace** for QGIS, not another plugin bundle. The kernel (`main.py` plus the internal `pt_core/` and `pt_ui/` packages) owns one dock, a tab host, a module loader, a bilingual runtime, a command palette, current-layer suggestions, a unified task center and operation log, a module/category manager and a shared shortcut registry. Everything else — auto-save, QA/QC review, table-to-point mapping, Word reports, raster cleaning, raster auto enhancement, lookup-table attribute filling, even the AI module studio — is a **standalone micro-app** under `addons/`, discovered at runtime.

The result: ten production tools in one dock, organized into drag-and-drop category bookmarks, hot-swappable without restarting QGIS, and extensible by any GIS practitioner who can paste a prompt into an LLM.

| | |
|---|---|
| **Kernel** | `main.py` + `pt_core/` + `pt_ui/` — dock, loader, i18n, command palette, context suggestions, task center, module manager and shortcut registry |
| **Micro-app contract** | inherit `BaseAddon`, set `title` / `order`, implement `setup_ui()` and `unload()` |
| **Discovery** | `addons/*.py` plus one level of sub-folders; names starting with `_` are skipped |
| **Composition** | category bookmarks (per workflow) → global pins → drag-and-drop ordering |
| **UI** | runtime bilingual (中文 / English), no `.ts` / `.qm` build step |
| **Network** | none. No telemetry, no cloud calls, no API keys |
| **License** | GPL-3.0-or-later |

---

## ✨ New in v1.3.4

- **Global command palette (`Ctrl+K`)** — search modules, actions, settings and pinyin initials from the QGIS main window, the floating toolbox or another QGIS panel. The old module-name search box is merged into a clickable search button whose tooltip shows the current shortcut. Module buttons are indexed as safe locate-only actions; selected built-in safe actions run directly through `get_commands()`.
- **Current-layer context suggestions** — a compact bar above the tabs shows the active layer and a “What can I do?” menu with relevant tools. Raster layers suggest Auto Enhance and Raster Cleaner & VRT; vector layers suggest Attribute Review and Quick Fill; geometry-less tables only suggest Quick Fill; no layer offers Add Data. Attribute Review and Auto Enhance receive the active layer automatically.
- **Unified task center and operation log** — a bottom status bar shows running tasks with progress and Cancel, the last result and failure reason, an output-folder button and a log button. Auto-save, Shapefile batch export, table-to-points batch map export, Word reports and VRT mosaic report progress; recent task history is persisted in `workspace_config.json`. Auto-save shows enabled state, last save time and snapshot count without a countdown.
- **Compact dock and narrow layouts** — attached or narrow docks switch to compact top controls, module pages scroll instead of forcing the dock wide, and docked width is remembered. The language selector shows complete `中文` / `EN` labels in compact mode.
- **Auto-save and export safety** — the save path shows writable state and free disk space, a compact snapshot list is available (double-click to restore), and Shapefile/table exports show a pre-flight summary with layer count, CRS, overwrite conflicts, writable state and free space.

See [docs/release_notes_v1.3.4.md](docs/release_notes_v1.3.4.md) for the complete bilingual release notes.

---

## ⚡ See It in Action (No Restart, Pure Productivity)

### 1. Zero-Code AI Tool Builder
Don't know PyQGIS? No problem. Type your idea in plain words, copy the auto-generated architecture prompt to any AI (ChatGPT, Claude, DeepSeek), paste the code back, and click **Hot-Reload**. Your new tool appears on the spot—without restarting QGIS.

![AI Studio Builder](docs/gifs/en/ai_studio_1.gif)

#### Drop & Load Single `.py` Scripts
Got a `.py` script from a friend or AI? Open the `addons` folder, drop the file in, hit **Rescan**, and it instantly becomes an interactive UI tab.
![Hotload Single Script](docs/gifs/en/ai_studio_2.gif)

#### Mount Entire Toolpack Folders (Like Game Mods)
Drop a whole folder filled with `.py` scripts into `addons`. The toolbox automatically turns it into a category bookmark with the full suite of tools ready to go.
![Hotload Toolpack Folder](docs/gifs/en/ai_studio_3.gif)

---

### 🗂️ 2. Silky-Smooth Tab & Bookmark Management

#### Drag Tabs However You Like
Grab any top tab and drag it left or right to keep your daily drivers right under your fingertips.
![Reorder Tabs](docs/gifs/en/module_mgr_1.gif)

#### Smart Folders & Global Pinning (`📌`)
Right-click to create custom folders, drag tabs directly into categories, or pin (`📌`) your core tools so they stay visible no matter which folder you switch to.
![Folders and Pinning](docs/gifs/en/module_mgr_2.gif)

#### Full Control in One Panel
Freely reorder tools, toggle global pins (`📌`), and clean up or delete folders in the central Module Manager—everything updates in real time.
![Module Manager](docs/gifs/en/module_mgr_3.gif)

---

## 🖼️ Interface Gallery

Every panel is a real dock tab, not a mockup.

| | |
|:---:|:---:|
| **💾 Autosave**<br><img src="docs/screenshots/en/01_autosave.png" width="410"> | **🗂️ Layer switcher**<br><img src="docs/screenshots/en/02_layer_switch.png" width="410"> |
| **✅ Attribute review**<br><img src="docs/screenshots/en/03_qa_qc.png" width="410"> | **⚡ Quick input**<br><img src="docs/screenshots/en/04_quick_input.png" width="410"> |
| **📝 Word report**<br><img src="docs/screenshots/en/05_word_report.png" width="410"> | **🧹 Raster / NoData cleaner**<br><img src="docs/screenshots/en/06_raster_cleaner.png" width="410"> |
| **📊 Table to points**<br><img src="docs/screenshots/en/07_table_to_points.png" width="410"> | **✨ AI module studio**<br><img src="docs/screenshots/en/08_ai_studio.png" width="410"> |

Full-resolution originals live in [`docs/screenshots/en/`](docs/screenshots/en/).

## 💡 Why Pro Toolbox? Architecture & Philosophy

In the LLM era, **anyone can generate a 50-line PyQGIS tool in minutes**. The hard part is no longer writing the tool — it is *where to put it*: how to make it run, how to keep twenty of them from turning the QGIS toolbar into a junkyard, and how to hand it to a colleague without a packaging ceremony.

That is the problem this project solves. Not "more tools", but **a container for tools**.

### Four ways to compose work in QGIS

| Dimension | QGIS Plugin Manager | Processing Toolbox | User Profiles | **Pro Toolbox** |
|---|---|---|---|---|
| **Unit of composition** | A whole plugin: folder, `__init__.py`, `metadata.txt`, icon, registration, restart | A Processing algorithm: run-and-forget dialog, no persistent UI | The entire QGIS state: plugins, toolbars, settings, **a new process** | **A single `.py` micro-app**: inherit `BaseAddon`, drop it in, rescan |
| **Cost to add one 50-line tool** | Scaffolding + metadata + ZIP + restart + re-enable; 20 tools = 20 toolbar entries and a slower startup | Write a script, wrap an algorithm; still no dock, no hotkeys | Not applicable (profiles switch whole environments) | **One file, zero boilerplate, a tab in the shared dock, no restart** |
| **UI & human-computer interaction** | Each plugin owns its dock/toolbar; duplication everywhere | Modal dialog; cannot stay on screen, listen for global keys, or react to live canvas selection | None (pure environment switch) | **Persistent dock**: global hotkeys (`F8`/`F9`), live canvas selection, progress dashboard, map tools, inline forms |
| **Per-project composition & hot reload** | Enable/disable whole plugins; effectively a restart | Not applicable | Switching profile restarts QGIS and drops shared context | **Category bookmarks + global pin**: drag modules into per-workflow folders, pin the ones that must always be visible; hot reload in place, no restart |

### 1. Beyond the Plugin Manager — the Single-File Micro-App Protocol

The official plugin system is designed for **heavyweight, independently versioned software**. A 50-line utility still needs a directory, `__init__.py`, `metadata.txt`, an icon, a toolbar action, and a QGIS restart. Multiply that by a team's twenty small tools and you get toolbar explosion, slower startup, and a graveyard of half-maintained plugins.

Pro Toolbox replaces the packaging ceremony with a **single-file contract**:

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

Drop `08_hello.py` into `addons/`, click **Rescan & Reload**, and the tool appears as a tab — no metadata, no icon registration, no restart. The loader injects `tr` / `BaseAddon` and mounts every class that inherits the contract, in `order`, under a category folder if you put it in one.

### 2. Beyond Processing — the Interactive Dock Container

Processing is excellent at **batch, run-and-forget** work. It is structurally unable to be a high-frequency review console: an algorithm dialog cannot stay on screen, listen for `F8` while the user pans the canvas, keep a yellow highlight on the current polygon, or update a live "approved / flagged / remaining" dashboard.

Pro Toolbox is built for the opposite workload: **human-in-the-loop, keyboard-first, canvas-coupled**. The bundled QA/QC micro-app is the proof: one hand on `F8` / `F9`, the next unreviewed feature auto-selected and zoomed, red/green/purple outline rendering around it, and a progress bar that moves while you work.

### 3. Beyond User Profiles — Category Bookmarks and Drag-and-Drop

When a team accumulates dozens of modules, loading everything is not an option: the dock becomes unreadable and memory grows. QGIS **User Profiles** solve a different problem — they switch the entire environment and require launching a new process; shared configuration and the open project context are lost.

Pro Toolbox uses **physical category folders plus a drag-and-drop bookmark sidebar** instead of heavyweight presets:

- The ⚙️ **Module Manager** lists every discovered module with enable / pin / reorder actions and a drag-and-drop tree.
- Modules live in real sub-folders under `addons/` (e.g. `addons/02_遥感影像处理/`); the left **category bookmarks** switch between them, and folder names are displayed bilingually.
- Drag a module tab onto a bookmark to move it into that category, or onto the global pin slot to keep it visible in every category.
- External `.py` files can be dropped straight onto a bookmark or the manager tree: they are copied into the right folder and hot-mounted.
- Right-click a bookmark, tab or tree item to rename categories (including `中文名 | English Name` aliases), delete a category (its `.py` files are moved back to `addons/`, never deleted) or open the folder in the system file manager.
- Switching a category or the UI language performs an in-place **hot reload** — modules are unloaded and re-instantiated, usually well under a second, without restarting QGIS.
- The view and pins persist in `addons/workspace_config.json`; older configuration files remain readable, the legacy preset UI is simply no longer exposed.

### 4. AI-Native co-creation loop

The `99` **AI Module Studio** turns "I wish QGIS did X" into a mounted tab:

1. It generates a **32-line contract prompt** (contract, i18n, lifecycle, style rules).
2. You paste it into DeepSeek / ChatGPT / any model — **no API key, no network call from QGIS**.
3. Paste the returned single file back; the studio runs an **AST pre-check** (syntax, contract shape, forbidden patterns).
4. One click writes it into `addons/` and hot-mounts it — no restart.

Distribution is equally flat: a micro-app is **one `.py` file**. Send it in a chat, commit it, or drop it into a shared folder. That is the entire "release process".

> **What this is not:** it is not a replacement for the Plugin Manager (it does not install QGIS plugins), not a Processing replacement (it is for interactive work), and not a profile switcher (it composes modules, not environments). It is the missing layer between them.

---

## 🧩 Built-in micro-apps (v1.3.4)

| # | Module | What it does | Why it is different |
|---|---|---|---|
| 01 | 💾 **Auto-save** | Timed GPKG snapshots of the layers you are editing; **intervals with no edits are skipped** (compares undo-stack state and modified flags); rotation keeps the last *N*; one-click restore; save-path writable/free-space indicator and compact snapshot list; batch export to Shapefile with pre-flight summary | Crash-proof by design; snapshots are plain GPKG you can open anywhere |
| 02 | 🗂️ **Layer switcher** | `←` / `→` cycles layer visibility inside a named group, with an on-screen hint | Keyboard-only comparison workflow; no mouse trips to the layer tree |
| 03 | ⚡ **Quick input** | Numpad hotkeys inject configured text via the Win32 hotkey API (`SendInput`, Unicode) | Works while the map canvas has focus; never fights QGIS shortcuts; Windows-only |
| 04 | ✅ **Attribute review (QA/QC)** | Creates `QA_Status`; paints each feature with a **simple-line outline — red = unreviewed, green = approved, purple = flagged**. The interior stays fully transparent, so selecting features only highlights the border instead of covering the basemap; `F8` approve / `F9` flag; the next unreviewed feature is auto-selected and focused with QGIS native zoom / pan; live progress dashboard; previous / next / reset; outline colours editable | A one-hand review console: mark, jump, see progress — no dialogs, no layer reload |
| 05 | 📊 **Table to points** | Coordinate jump (decimal & DMS, swapped lat/lon correction, EPSG presets), pick-on-canvas, then map Excel/CSV rows to points, optional Shapefile export, batch map export at 96/150/300 DPI | Combines coordinate tools and batch cartography in one panel |
| 06 | 📝 **Word report** | Reads headers from an existing `.docx` table, lets you map each column to a field or an image, then fills one row per feature | Template-driven, not a fixed report; python-docx and lxml ship as offline wheels |
| 07 | 🖼️ **Raster cleaner & VRT mosaic** | **Tab 1**: removes black borders / NoData, exact RGB transparency, auto-watch newly added rasters, resampling, contrast stretch, opacity. **Tab 2**: builds a NoData-aware **VRT mosaic** from project layers or a folder — GDAL injects the background value + alpha at build time (no black overlap), CRS/band-count pre-flight, optional `.ovr` pyramids, background thread, sources read-only |
| 08 | 🏷️ **Quick Fill** | Imports a CSV/XLSX lookup table, maps lookup columns to layer fields in fill groups (e.g. before/after), **batch-fills** selected features or **auto-fills new shapes**, checks and repairs mismatches, aligns companion columns, searches by pinyin initials, and installs **native QGIS ValueMap drop-downs**; `Alt+1`–`Alt+5` recall recent entries and `Alt+Q` switches fill groups | Lookup-table attribute entry with grouped columns; batch operations form a single undo step |
| 09 | 🎨 **Auto Enhance** | One-click per-band display stretch from sampled histograms: mean ±2σ, soft clip (0.5–99.5%) or high-contrast clip (2–98%); optional skip-zero mask; one-shot stretch to the current map extent; 8 common band-combination presets; optional auto-enhance for newly loaded local rasters; restores the pre-enhancement style from a project-persisted snapshot | Display-only, never edits source pixels; **Reset to Original Style** restores the saved snapshot |
| 99 | ✨ **AI Module Studio** | Contract prompt → external LLM → AST pre-check → write to `addons/` → hot mount | The only "AI feature" that produces a **persistent QGIS tab**, not a chat window |
| — | 🧩 **Template** | `addons/_template_addon.py`, skipped by the loader | Copy it to start a new micro-app in 15 lines |

Plus the kernel UI: **command palette**, **current-layer suggestion bar**, **task center and operation log**, **Module Manager** (enable / pin / reorder / category folders / drag-and-drop tree), the **⌨️ Shortcuts** window beside it, the left **category bookmarks**, drag-and-drop tab reordering, right-click context menus, runtime **中文 / English** switch, and the rescan button. Long-running operations from 01, 05, 06 and 07 report progress and results to the unified task bar.

---

## 🏗 Architecture

```mermaid
flowchart LR
    subgraph Kernel["main.py — micro-kernel"]
        D[Dock + tab host]
        L[Module loader<br/>root + one sub-folder level]
        I[i18n runtime<br/>tr zh/en + QSettings]
        W[Category manager<br/>bookmarks + aliases]
        M[Module Manager<br/>enable / pin / drag-and-drop]
        K[Shared shortcut registry<br/>+ Settings window]
    end

    subgraph Modules["addons/ — micro-apps"]
        A1[01 auto-save]
        A2[02 layer switcher]
        A3[03 quick input]
        A4[04 QA/QC review]
        A5[05 table to points]
        A6[06 Word report]
        A7[07 raster cleaner]
        A8[08 quick fill]
        A09[09 auto enhance]
        A9[99 AI module studio]
        T[_template_addon.py]
    end

    subgraph Runtime["runtime helpers"]
        B[BaseAddon contract]
        R[Offline wheel loader<br/>libs/ + libs/_extracted]
        S[workspace_config.json]
    end

    D --> L
    L -->|discover + exec| Modules
    L --> B
    Modules -->|title / order / setup_ui / unload| D
    M --> S
    W --> S
    L --> I
    Modules -->|register shortcuts| K
    A6 --> R
    A9 -->|writes new .py| Modules
```

**Module lifecycle**

1. `main.py` scans `addons/` (root + one level of sub-folders), skipping names starting with `_` or `.`.
2. Each file is executed with `tr`, `BaseAddon`, `current_language`, `language_label` and `set_language` pre-injected.
3. Classes that inherit `BaseAddon` are sorted by `order` (pinned first, `99` always last) and mounted as tabs in the active category view.
4. Switching a category or the UI language calls `unload_all_addons()` (each module's `unload()` runs) and re-instantiates the visible files — a hot reload.
5. A module that raises during import is isolated: the rest of the workbench still loads.

---

## ⚡ Write your first micro-app in 3 minutes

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

1. Save the file into `addons/` (optionally a category sub-folder).
2. Click **🔄 Rescan & Reload**.
3. The tab appears — no restart, no metadata, no packaging.

Rules of the contract: keep `title`, `order`, `setup_ui(parent_widget)`, `unload()`; release every QObject/shortcut you create in `unload()`; write UI strings as `tr("中文", "English")`; do not hard-code absolute paths.

---

## 📦 Installation

### Option A — install from ZIP (recommended)

1. Download `pro_toolbox-1.3.4.zip` from [Releases](https://github.com/KGSINYA/qgis-pro-toolbox/releases).
2. QGIS → **Plugins → Manage and Install Plugins… → Install from ZIP**.
3. Select the ZIP, install, enable **Pro Toolbox**.
4. Open it from **Plugins → Pro Toolbox** (or the toolbar button).

The ZIP root is already `pro_toolbox/` — do not re-zip the folder yourself.

**Before upgrading from an installed copy:** QGIS Install from ZIP removes the old plugin directory first. Back up `addons/workspace_config.json` and any local custom modules, install the new ZIP, then restore the runtime files and fully restart QGIS.

### Option B — clone into the profile

```bash
git clone https://github.com/KGSINYA/qgis-pro-toolbox.git pro_toolbox
```

Move the `pro_toolbox` folder into your QGIS plugin directory:

| OS | Path |
|---|---|
| Windows | `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\` |
| macOS | `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/` |
| Linux | `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/` |

Then enable it in the Plugin Manager and click **Rescan & Reload**.

### Light vs full package

| Package | Size | Contents |
|---|---|---|
| `pro_toolbox-1.3.4.zip` | ≈ 8.1 MB | Plugin code + 4 offline wheels (the full experience) |
| `pro_toolbox-1.3.4-light.zip` | ≈ 210 KB | Plugin code only; everything except Word reports works immediately |

---

## 🧠 Offline wheels & runtime matrix

Python dependencies are vendored as wheels and unpacked **on first use** into `libs/_extracted/cp<major><minor>/`, which is prepended to `sys.path`. No `pip`, no network, no environment variables.

| Wheel | Tags | Used by |
|---|---|---|
| `python_docx-1.2.0-py3-none-any.whl` | pure Python | Word report |
| `typing_extensions-4.16.0-py3-none-any.whl` | pure Python | python-docx |
| `lxml-6.1.3-cp39-cp39-win_amd64.whl` | CPython 3.9 / Windows x64 | Word report on QGIS ≤ 3.39 |
| `lxml-6.1.3-cp312-cp312-win_amd64.whl` | CPython 3.12 / Windows x64 | Word report on QGIS ≥ 3.40 |

| QGIS / Python | Word report |
|---|---|
| QGIS 3.16–3.39 (Python 3.9) | ✅ cp39 wheel included |
| QGIS 3.40+ (Python 3.12) | ✅ cp312 wheel included |
| macOS / Linux | ⚠️ replace `lxml` with a wheel built for your platform (`pip download lxml --only-binary=:all: --platform <platform> --python-version <ver> -d libs`) |

The other nine micro-apps never touch `libs/`.

---

## ⌨️ Shortcuts

| Key | Module | Action |
|---|---|---|
| `Alt+T` | Pro Toolbox | Show / hide / restore the dock (configurable in Shortcut Settings) |
| `Ctrl+K` | Pro Toolbox | Open the global command palette (configurable; application-level scope) |
| `Alt+1`–`Alt+5` | 08 Quick Fill | Stamp selected shapes with one of the five most recent lookup entries in the active fill group |
| `Alt+Q` | 08 Quick Fill | Switch the active fill group (e.g. Default / Before / After) |
| `←` / `→` | 02 Layer switcher | Cycle visibility inside the selected layer group (enable in the 02 panel first) |
| `F8` | 04 QA/QC | Mark the current feature **approved (green)** and cruise to the next unreviewed one (active during a review session) |
| `F9` | 04 QA/QC | Mark the current feature **flagged (purple)** and cruise on (active during a review session) |
| Numpad keys | 03 Quick input | Inject the configured macro text (Windows only) |

Open **⌨️ Shortcuts** beside Module Manager to see every shortcut currently registered by the loaded modules and the plugin toggle in one window. It flags conflicts with native QGIS shortcuts and duplicate assignments in real time, lets you rebind or clear shortcut-registered keys, and can restore defaults; module-created raw `QShortcut` / `QAction` keys and the 03 numpad hotkeys are listed read-only. Shortcut overrides are stored in `workspace_config.json`.

QA/QC navigation also has **⬅️ Previous**, **⏭️ Next unreviewed** and **🔄 Reset (0)** buttons, plus a zoom-to-feature / pan-to-center mode switch.

---

## 🗂 Category bookmarks — one panel per workflow

1. Put modules into category folders (e.g. `addons/02_遥感影像处理/`), or create a folder from the manager's right-click menu.
2. Open **⚙️ Module Manager**: tick the modules to mount, pin the ones that must always be visible, and reorder the tree.
3. Drag a module tab onto the left **category bookmark** to move it into that workflow, or onto the pin slot to show it in every category.
4. Drag tabs left / right on the main tab bar to change their order — it is saved automatically.
5. Drop an external `.py` file onto a bookmark or the manager tree to copy it into that folder and hot-mount it.
6. Pins, ordering and folder aliases persist in `addons/workspace_config.json`; legacy configuration files still load.

Typical setups:

- **River survey**: auto-save, quick input, table-to-points and Word report under `03_矢量与拓扑处理`.
- **Remote-sensing QA**: QA/QC review and raster cleaner under `02_遥感影像处理`.
- **Everything**: no category filter, all modules in one list, for training and demos.

---

## 📖 Step-by-step guides

### Guide 1 — Put twenty scripts into one panel (5 steps)

1. Group your scripts into category folders: `addons/01_core/`, `addons/02_remote_sensing/` … (file names must not start with `_`).
2. In each script: `from base_addon import BaseAddon, tr`, inherit `BaseAddon`, and define `title`, `order`, `setup_ui()` and `unload()`.
3. Click **🔄 Rescan & Reload** in the dock header.
4. Open **⚙️ Module Manager**: tick the modules this project needs, pin the always-on ones, reorder the rest.
5. Drag tabs onto the left bookmarks to assign categories, or drop external `.py` files there to install them in place.

### Guide 2 — Build a new tool in 30 seconds (AI studio)

1. Open **99 · AI Module Studio**, describe the need in plain language (e.g. "rename layers by a code field"), and click **Generate prompt**.
2. Copy the prompt to DeepSeek / ChatGPT, then paste the returned single-file code back into the studio.
3. Click **Pre-check & install**: after the AST check passes, the file is written to `addons/` and hot-mounted — no restart.

### Guide 3 — Clean black borders and mosaic imagery (07)

1. Open **07 · Raster cleaner & VRT**. On **Tab 1**, pick the target raster (or enable **auto-watch newly added rasters**), choose *write 0/255 into NoData* or *exact RGB transparency*, then apply.
2. On **Tab 2 (VRT mosaic)**, choose project rasters or a disk folder, set the background value, optionally enable **alpha** and **.ovr pyramids**, then build. CRS and band count are pre-checked, only a `.vrt` is written (sources stay read-only), and the result loads with bilinear resampling.
3. Test on a copy first — review the output against your original imagery.

### Guide 4 — Fill attributes from a lookup table (08)

1. Open **08 · Quick Fill**, import a CSV/XLSX lookup table (or click **📄 Sample**), then choose the layer to fill.
2. Review the *Lookup column → Layer field* rows and their **Fill group** values. Common code/name/category headers are guessed; add, remove or adjust rows as needed.
3. Pick a lookup entry and use **✅ Fill selected shapes**, enable **✏️ Auto-fill newly drawn shapes**, or use the **🔍 Check & fix** tab to validate and repair the layer. **📋 Use as layer drop-down** installs the lookup as a native QGIS ValueMap. Full walkthrough: [Quick Fill guide](docs/module08_guide.md).

---

## 🔒 Privacy & no network

- No HTTP requests, no telemetry, no crash reporting, no API keys.
- Project data and generated files never leave the machine.
- The AI studio only **builds a prompt**; you copy it to a model yourself. Nothing is sent by QGIS.
- Generated modules are written locally and checked with `ast` before mounting; review the code before enabling, exactly as you would review any script.
- `workspace_config.json`, `numpad_macro_config.json` and `libs/_extracted/` are local runtime files and are git-ignored.

---

## ❓ FAQ

**Is this a plugin manager?**
No. It does not install QGIS plugins. It composes **modules inside one plugin** — a different unit of composition, with a different lifecycle (hot mount, per-project enable/disable, unmount without restart).

**Why not just use Processing?**
Processing is run-and-forget batch work. This is a persistent, keyboard-first console that reacts to the live canvas and holds state between actions.

**Why not User Profiles?**
Profiles switch the whole environment and require a new QGIS process. Category bookmarks here switch only the module set, in place, without closing the project.

**Does it work offline / on an intranet?**
Yes — that is the design goal. Wheels are bundled; no pip, no network.

**Which QGIS versions?**
3.16 to 3.99. The four bundled wheels cover Python 3.9 (QGIS ≤ 3.39) and Python 3.12 (QGIS ≥ 3.40) on Windows x64; other platforms need a matching `lxml` wheel for Word reports.

**Can I use my own modules?**
Yes. Copy `addons/_template_addon.py`, write `setup_ui()`, rescan. One file is a complete distribution unit.

**Does switching language lose module state?**
Yes — modules are re-instantiated on switch. This is intentional: it keeps the loader simple and robust. Finish the dialog before switching.

**Windows-only features?**
Quick input (numpad macros) uses the Win32 hotkey API and is hidden on other platforms. Everything else is cross-platform.

---

## 🗺 Roadmap

- **1.2** — mount **already-installed QGIS plugins** into category bookmarks (organise, not install); module API contract v1; Processing provider bridge for batch-friendly modules.
- **1.3** — export any micro-app as a standalone QGIS plugin; optional, curated module catalog with an AST capability scan.
- **2.0** — signed module manifests, one-click team distribution, cross-platform offline wheel bundles.

---

## 🤝 Contributing

- One micro-app per PR; keep it a single file where possible.
- Follow the contract (`title`, `order`, `setup_ui`, `unload`) and release every QObject.
- All UI strings must be `tr("中文", "English")`; comments and docstrings in English.
- No network calls, no absolute paths, no third-party binaries.
- Run `python -m py_compile` on every `.py` and, if you can, `tests/test_plugin_smoke.py` and `tests/test_shortcuts.py`.
- PRs that add a module should include a short screenshot and a one-line description.

---

## 📄 License

GPL-3.0-or-later. See [LICENSE](LICENSE) and [NOTICE](NOTICE) (third-party wheels: python-docx MIT, lxml BSD-3-Clause, typing_extensions PSF-2.0).

## 👤 Author

**KGSINYA** — <kgsinya@163.com>
Repository: <https://github.com/KGSINYA/qgis-pro-toolbox>

## ⚠️ Disclaimer

Provided as-is, without warranty. Auto-save snapshots and generated reports are conveniences, not a backup strategy — keep your own backups. Test new micro-apps on a copy of your project before using them on production data.
