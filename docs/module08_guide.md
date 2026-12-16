# 🏷️ Quick Fill — Complete Guide

## 1. Why this module? What problems does it solve?

### Pain point 1: Batch editing exists, but filling several fields is still tedious

**Scenario:** You are cleaning up land-use shapes. You select 50 paddy-field shapes and want to set the land-use code to 0101, the name to "Paddy field" and the category to "Cropland".

**Native QGIS workflow:**
1. Select the 50 shapes
2. Press the "Modify Attributes of Selected Features" shortcut (you have to assign one first)
3. The attribute form opens
4. Open the DLBM drop-down, find "0101" and click it
5. Open the DLMC drop-down, find "Paddy field" and click it
6. Open the DLFL drop-down, find "Cropland" and click it
7. Click OK

**Problems:**
- You have to search the drop-downs for the code, name and category separately
- With many entries (dozens of land-use types), you have to scroll through a long list
- The code and name are chosen separately, so it is easy to pick the wrong combination (e.g. code 0101 with the name "Irrigated land")
- Next time you need "0102 Irrigated land", you go through the same three drop-downs again

**Our solution:**
1. Click a row in the list, e.g. "0101 | Paddy field | Cropland" (one row shows code, name and category together)
2. Select the 50 shapes on the map
3. Click "✅ Fill selected shapes"
4. The code, name and category fields are filled at the same time

**Advantages:**
- **No searching through several drop-downs**: the code, name and category are on one row; one click selects all values instead of three separate drop-down searches
- **No mismatched values**: the code and name come from the same lookup row, so they cannot be mixed up
- **Faster search**: with a Chinese lookup table, type `st` to find 水田 (pinyin initials), or `0101` to filter directly, instead of paging through a drop-down
- **Recently used**: frequently used items appear as buttons at the top; press Alt+1 to fill without searching at all

---

### Pain point 2: Drawing new shapes means several drop-down clicks each time

**Scenario:** You need to draw 100 paddy-field shapes. After each one, QGIS opens the attribute form.

**Native QGIS workflow:**
1. Draw the first shape; the attribute form opens
2. Pick "0101" in DLBM
3. Pick "Paddy field" in DLMC
4. Pick "Cropland" in DLFL
5. Click OK
6. Draw the second shape, repeat steps 2–5
7. Draw the third shape, repeat steps 2–5
8. …
9. Draw the 100th shape, repeat steps 2–5

**If "Suppress attribute form" is enabled:**
- No form appears after drawing, so you can draw the next shape immediately
- But every field is empty and has to be batch-edited later

**Problems:**
- Each shape needs three drop-down choices plus OK: 400 actions for 100 shapes
- Switching to another land-use type mid-way (e.g. a few dry-land shapes) means selecting the three drop-downs again
- With the form suppressed, drawing is faster, but you still have to select the shapes and batch-edit them afterwards

**Our solution:**
1. Click "0101 | Paddy field | Cropland" in the list
2. Tick "✏️ Auto-fill new shapes with the selected item"
3. Start drawing. Every new shape gets the code, name and category automatically
4. Need dry land instead? Click "0103 | Dry land | Cropland" in the list and keep drawing
5. After 100 shapes: you ticked auto-fill once and clicked the list once at the start; during drawing you only click the list again when switching land-use type. All other shapes are filled automatically

**Advantages:**
- **Click once before drawing, then fully automatic**: you select the list item before drawing instead of filling drop-downs after drawing
- **Trivial switching**: to change land-use type, click another item; all following shapes use the new values
- **Keep drawing**: tick "Don't pop up the form" and continue directly after each shape
- **Existing shapes stay safe**: tick "Only fill empty fields" and shapes created by split, paste or undo keep their existing attributes

**Summary:** Native QGIS can batch-edit; Quick Fill "fills while you draw" after one click on the list.

---

### Pain point 3: Codes and names often do not match

**Scenario:** A layer contains 1000 shapes, some filled by hand and some imported from another system:
- code 0101 but the name is "Orchard"
- code 0201 but the name is empty
- code 9999, which is not in the standard table at all

**Native QGIS workflow:**
1. Open the attribute table and inspect rows by eye… with 1000 shapes this does not scale
2. Or write a complex SQL query to find code/name mismatches
3. Select the bad shapes and press "Modify Attributes of Selected Features" to fix them

**Problems:**
- Visual inspection misses errors; 1000 shapes are too many to check
- SQL expressions are not familiar to everyone
- You still have to look up the right name for each code in the standard table
- A correct code with a wrong name (e.g. 0101 named "Cropland") needs another manual lookup

**Our solution:**
1. Open the "🔍 Check & fix" tab
2. Click "🔍 Check current layer"
3. The plugin lists every problem:
   - 15 shapes: Missing (all fields empty)
   - 8 shapes: Not in table (9999 / unknown land-use type)
   - 23 shapes: Mismatch (code 0101 but name "Orchard")
4. Click a row; the map selects and zooms to the affected shapes
5. Choose the correct value from the drop-down, then click "✨ Fix this row"
6. Or click "🔗 Align other columns" to find the correct row by the first mapped column and fix the other columns

**Advantages:**
- **Automatic check**: one click checks the whole layer and lists all issues (time depends on size)
- **Visible results**: which shapes are wrong, what the problem is, and how many, all in one table
- **Automatic classification**: empty, unknown and mismatched values are listed separately; no SQL required
- **Automatic alignment**: when the code is right and a name is wrong, use the code to find the correct row and fix it without manual lookup

---

### Pain point 4: A standard lookup table needs repeated setup

**Scenario:** You have a standard land-use table (Excel) with code, name and category. You want DLBM, DLMC and DLFL to use it as a drop-down.

**Native QGIS workflow:**
1. Right-click the layer → Properties → Attributes Form
2. Select the "DLBM" field
3. Choose "Value Map" as the widget type
4. Click "Load Data from CSV File" (QGIS only reads CSV here, so convert Excel first)
5. Choose "Code" for both value and description columns
6. Click OK
7. Select the "DLMC" field, repeat steps 2–6, choose "Name" as description
8. Select the "DLFL" field, repeat steps 2–6, choose "Category" as description
9. Click OK to close Layer Properties

**Problems:**
- Each field is configured separately; three fields mean three repetitions
- QGIS's "Load Data from CSV File" does not read Excel; you must save the table as CSV first
- Switching to another layer or another standard table means doing it all over
- A Value Map description column shows only one column; showing "0101 | Paddy field | Cropland" is not possible
- Duplicated values stay duplicated (e.g. "Cropland" appears in 10 rows and therefore 10 times in the drop-down)

**Our solution:**
1. Click "📥 Import" and choose your Excel (.xlsx) or CSV table (only .xlsx and .csv; legacy .xls/.ods are not supported)
2. The plugin guesses the code, name and category columns from their common names (add rows manually if it cannot guess)
3. Check the "column mapping" table (usually the guess is already correct):
   - Code → DLBM
   - Name → DLMC
   - Category → DLFL
4. Click "📋 Use as layer drop-down"
5. The drop-downs for DLBM, DLMC and DLFL are ready

**Advantages:**
- **One setup for several fields**: three fields are configured in one operation instead of three
- **Excel support**: .xlsx can be read directly, no CSV conversion
- **Multi-column drop-down labels**: the label is built from the mapped columns of the same fill group, in the order of the mapping rows — typically "0101 | Paddy field | Cropland" instead of just "0101". Every field in the same fill group shares this label, so you can tell the land-use type at a glance
- **Automatic de-duplication**: a category such as "Cropland" that appears in 10 rows is listed once
- **Exportable settings**: use "🔄 Export/Import settings" to save the mapping as JSON, share it with a colleague or back it up for a new computer (the lookup table file itself is not included)

**Important:** after setup this drop-down is a native QGIS Value Map widget. It belongs to the layer's edit-form configuration and is saved in the project (.qgs/.qgz) or an exported QML style; it is **not written into .gpkg/.shp data files**. Share the project or the QML style and the recipient needs no plugin; a data file alone does not carry the drop-downs.

---

### Pain point 5: Change detection needs before and after states

**Scenario:** A change-detection layer has "before code QDLBM", "before name QDLMC", "after code HDLBM" and "after name HDLMC". One shape changes from "Paddy field" to "Orchard".

**Native QGIS workflow (with the shortcut):**
1. Select the shape
2. Press "Modify Attributes of Selected Features"
3. Pick "0101" in QDLBM
4. Pick "Paddy field" in QDLMC
5. Pick "0201" in HDLBM
6. Pick "Orchard" in HDLMC
7. Click OK

**Problems:**
- One shape needs four drop-down choices (two before, two after)
- It is easy to mix them up (e.g. before code 0101 with the after name "Orchard")

**Our solution:**
1. After importing the lookup table, the plugin assigns Q-prefixed target fields (e.g. QDLBM) to the "Before" fill group and H-prefixed fields (e.g. HDLBM) to the "After" group:
   - Code → QDLBM (Before)
   - Name → QDLMC (Before)
   - Code → HDLBM (After)
   - Name → HDLMC (After)
2. Choose "Before" in the "Fill group" combo
3. Select "0101 | Paddy field", select the shapes, click Fill → the before code and name are filled
4. Press **Alt+Q** to switch to "After"
5. Select "0201 | Orchard", click Fill → the after code and name are filled

**Advantages:**
- **Grouped filling**: before and after are separate groups, one group per fill, no confusion
- **One-key switching**: Alt+Q switches groups without touching the drop-down
- **Code and name stay matched**: they come from the same lookup row

---

## 2. Quick Fill compared with native QGIS

| Need | Native QGIS | Quick Fill | Advantage |
|------|-------------|------------|-----------|
| **Fill several fields** | Select shapes, press a shortcut, search three drop-downs | Click once in the list, all fields are filled | No drop-down hunting; code and name come from one row |
| **Fill while drawing** | For every shape, choose N drop-downs in the form; or suppress the form and batch-edit later | Tick "Auto-fill new shapes" once and pick an item; every new shape is filled | Select before drawing; switch land-use type by clicking the list again |
| **Search and history** | Value Map drop-downs have no filter or pinyin search (typing jumps to a matching value) and no history | Search by pinyin initials; the 5 most recent items appear as buttons (Alt+1–5) | Type `st` to find 水田 in a Chinese table; press Alt+1–5 for frequent items |
| **Check** | inspect the attribute table by eye, or write SQL | One click on "Check current layer" lists all issues | Whole layer checked at once, issues grouped |
| **Batch fix** | Write a field-calculator expression or edit each selection | Choose a problem row and the correct value, click "Fix this row" | Fix all errors in that row in one go |
| **Align other columns** | Not available; fix manually against the standard table | "Align other columns" finds the correct row from the first mapped column | Fixes correct-code/wrong-name shapes automatically |
| **Drop-down setup** | Configure every field separately; CSV only; one description column | Set several fields at once; Excel supported; multi-column labels | Three fields in one setup; labels such as "0101 \| Paddy field \| Cropland" |
| **Before/after filling** | Search N drop-downs for each state | Switch groups with Alt+Q, fill each group with one list click | No confusion between before and after |
| **Undo** | Each change is one step | Batch fill, batch fix and align each count as one step; Ctrl+Z undoes the batch | 100 shapes × 3 fields are restored with one undo |

---

## 3. Core features in detail

### 1. Bulk-fill several fields at once

**How it works:** import the lookup table and map lookup columns to layer fields. When you select a list row such as "0101 | Paddy field | Cropland", the plugin knows to write the row's "Code" into DLBM, "Name" into DLMC and "Category" into DLFL.

**Column mapping example:**

| Lookup column | Layer field | Fill group |
|---------------|-------------|------------|
| Code | DLBM | Default |
| Name | DLMC | Default |
| Category | DLFL | Default |

**Usage:**
1. Click "0101 | Paddy field | Cropland" in the list
2. Select the shapes on the map
3. Click "✅ Fill selected shapes"
4. DLBM, DLMC and DLFL are filled at once

**Difference from native:**
- The native "Modify Attributes of Selected Features" action can batch-edit, but you search three drop-downs
- Quick Fill selects one row in the list and fills code, name and category together; the values come from one row and cannot be mixed up
- The list supports search (including pinyin initials) and recently used buttons (Alt+1–5)

---

### 2. Fill while drawing (auto-fill)

**How it works:** the plugin listens for new shapes on the layer. After you draw one, it writes the currently selected item (e.g. "0101 | Paddy field | Cropland") into the shape's DLBM, DLMC and DLFL fields.

**Usage:**
1. Click "0101 | Paddy field | Cropland" in the list
2. Tick "✏️ Auto-fill new shapes with the selected item"
3. Draw shapes; each one is filled automatically

**Extra options:**
- **Don't pop up the form:** after drawing, continue with the next shape without the attribute form
- **Only fill empty fields:** shapes created by split or paste already have attributes and are not overwritten

**Difference from native:**
- The native attribute form requires a drop-down choice per shape, or batch editing after suppressing the form
- QGIS default values support a fixed value or an expression, not quick switching between lookup rows
- With Quick Fill you select the list item once; all new shapes use it until you click another item

---

### 3. Validation and bulk fixes

**How it works:** for every shape the plugin takes the fields of each fill group and compares them with the lookup table:
- all fields of the group are empty → "Missing"
- some fields are empty → "Partly empty: field name"
- the first mapped value is not found in the lookup table → "Not in table"
- the first value exists, but the other mapped fields do not match the lookup row → "Mismatch"

**Usage:**
1. Click "🔍 Check current layer"
2. The plugin lists every problem, for example:
   ```
   Missing                      15 shapes
   9999 / unknown land-use type  8 shapes     Not in table
   Mismatch (DLBM / DLMC)       23 shapes     Mismatch
   ```
3. Click a row; the map selects and zooms to the affected shapes
4. Choose the correct value (e.g. "0101 | Paddy field"), then click "✨ Fix this row"

**Align other columns:**
- If the first column is right but another column is wrong (e.g. DLBM is 0101 but the name is sometimes "Cropland"), click "🔗 Align other columns"
- Each fill group uses its **first mapping row** (usually the code) as the key; the group's other fields are set from the matching lookup row. Use a unique code as the first row
- If the first row maps to several lookup rows (ambiguous), those shapes are skipped and the message reports how many. If any value cannot be converted to the field type, nothing is changed
- A confirmation dialog appears first; the whole batch is one undo step (Ctrl+Z)

**Difference from native:**
- QGIS has no built-in "check attributes against a standard" tool; you write SQL yourself
- The native shortcut can batch-edit, but you must find the bad shapes and look up the right values yourself
- Quick Fill checks automatically, shows the problems, fixes several fields at once and aligns other columns from the code

---

### 4. One-click native drop-downs

**How it works:** QGIS's Value Map widget turns a field into a drop-down. Quick Fill converts lookup rows into Value Map configuration and applies it to every mapped field at once.

**Usage:**
1. Set up the column mapping
2. Click "📋 Use as layer drop-down"
3. The DLBM, DLMC and DLFL drop-downs are configured

**What the drop-down shows:**
- When the value is unique in its column (e.g. code 0101 appears in one row), the label joins the mapped columns of the same fill group in mapping-row order — typically "0101 | Paddy field | Cropland". Every field in the group shares this label
- When the value repeats (e.g. "Cropland" appears in 10 rows), the drop-down shows that value itself ("Cropland"), de-duplicated

**Difference from native:**
- QGIS's "Load Data from CSV File" configures one field at a time; you repeat it N times
- It does not read Excel, so you convert to CSV first
- The native description column picks one column; Quick Fill joins the mapped columns
- Duplicated values are kept by the CSV loader; Quick Fill de-duplicates them

**Important:** this creates native QGIS Value Map widgets. They are part of the layer's edit-form configuration, saved in the project (.qgs/.qgz) or a QML style, **not in .gpkg/.shp data files**. Share the project or QML style and the recipient needs no plugin; a data file alone does not carry the drop-downs.

---

### 5. Fill groups (for change detection)

**How it works:** one lookup table can feed several groups of layer fields, and each group is filled independently. For example:
- "Before" group: Code → QDLBM, Name → QDLMC
- "After" group: Code → HDLBM, Name → HDLMC

"Fill selected shapes" fills only the group currently chosen in the "Fill group" combo.

**Usage:**
1. After importing the table, target fields starting with Q (e.g. QDLBM) are guessed into "Before", fields starting with H (e.g. HDLBM) into "After"
2. Or type a group name directly in the "Fill group" column (e.g. "Primary", "Secondary")
3. Choose "Before", select "0101 | Paddy field", click Fill → the before fields are set
4. Press **Alt+Q** to switch to "After", select "0201 | Orchard", click Fill → the after fields are set

**Difference from native:**
- Native editing needs four drop-down selections (two before, two after)
- Quick Fill splits before and after into groups, each requiring one list selection, and Alt+Q switches groups

---

### 6. Recently used (Alt+1 to Alt+5)

**How it works:** after a batch fill (button or Alt+1–5) or auto-fill, the plugin remembers the item (e.g. "0101 | Paddy field"). The five most recent items appear as buttons at the top of the panel, separately per fill group. Check/batch-fix and align do not record recent items.

**Usage:**
1. After using a few items, they appear under "⚡ Recently used"
2. Click a button or press Alt+1 to Alt+5 to fill directly
3. No need to search the list

**Difference from native:**
- The native drop-down has no recent-history feature; you search every time
- Quick Fill remembers automatically, and each fill group has its own recent list

---

## 4. Why not just use native QGIS features?

### 1. We build on native features instead of replacing them

QGIS's native "Modify Attributes of Selected Features" is powerful. But:
- **Native features are generic**: they serve many scenarios, so they take several steps and several drop-down searches
- **Quick Fill is focused**: it is optimised for "fill several fields from a standard lookup table"

You can write code in Notepad or in VS Code; both work, but VS Code adds highlighting, completion and one-key runs.

### 2. We reduce repetitive operations

**Scenario: batch-filling 100 paddy-field shapes**

| Step | Native QGIS | Quick Fill |
|------|-------------|------------|
| Select shapes | ✓ | ✓ |
| Open attribute editing | Press a shortcut | Click "Fill selected shapes" |
| Find "0101" in the DLBM drop-down | ✓ | — |
| Find "Paddy field" in the DLMC drop-down | ✓ | — |
| Find "Cropland" in the DLFL drop-down | ✓ | — |
| Click OK | ✓ | — |

Native editing needs four actions per form (three drop-downs and OK); Quick Fill needs one click after selecting an item.

### 3. We keep related fields together

**Native QGIS:** DLBM, DLMC and DLFL are three independent drop-downs; a wrong combination is possible (code 0101 with name "Orchard").

**Quick Fill:** code, name and category come from one lookup row; one selection sets all three values.

### 4. Search and memory

**Native QGIS:** Value Map drop-downs have no filter or pinyin search (typing jumps to a matching value) and no history.

**Quick Fill:** the search box supports pinyin initials for Chinese lookup data (type `st` to find 水田); the 5 most recent items appear as buttons (Alt+1–5).

### 5. Fill while drawing

**Native QGIS:** for every new shape, choose the drop-downs in the form, or suppress the form and batch-edit later.

**Quick Fill:** click the list once before drawing; every following shape is filled. Click another item to change land-use type for later shapes.

### 6. Validation and fixes

**Native QGIS:** write SQL to find problems, then batch-edit.

**Quick Fill:** one click lists every problem (empty, not in table, mismatch, partly empty) and "Align other columns" fixes other columns from the code.

---

## 5. Where it helps

### 1. Land, forestry and planning shape processing
- Land-use shapes: code, name, level-1 category, level-2 category
- Forest shapes: forest type, ownership, dominant species
- Land-application shapes: land-use code, name, classification

### 2. Change-detection projects
- Before and after codes and names
- Change type and change reason

### 3. Any repeated filling from a standard table
- Administrative division codes and names
- Soil types and codes
- Vegetation types and codes
- Building types and uses

---

## 6. Getting started in 3 steps

### Step 1: Prepare the lookup table (Excel or CSV)

The first row holds the column names; each following row is one classification, for example:

| Category | Code | Name |
|----------|------|------|
| Cropland | 0101 | Paddy field |
| Cropland | 0102 | Irrigated land |
| Cropland | 0103 | Dry land |
| Garden | 0201 | Orchard |
| Woodland | 0301 | Arbor woodland |

**Notes:**
- Common column names are recognised automatically: code / code / id, name / description, category / type / group, etc.; if guessing fails, add a row manually in the mapping table
- If you have no table yet, click "📄 Sample" to create one
- Merged cells are supported (expanded while reading)
- Only .xlsx and .csv are supported; legacy .xls / .ods are not

### Step 2: Import the table and set the mapping

1. Select the target layer in the QGIS layer panel (e.g. a land-use shape layer)
2. Open the plugin panel and find "🏷️ Quick Fill"
3. Click "📥 Import" and choose your Excel or CSV table
4. The plugin guesses which lookup columns correspond to which layer fields
5. Check the mapping table, remove wrong rows with "−", add correct rows with "+ Add row"

**Mapping example:**

| Lookup column | Layer field | Fill group |
|---------------|-------------|------------|
| Code | DLBM | Default |
| Name | DLMC | Default |
| Category | DLFL | Default |

### Step 3: Start filling

1. Click the item you need in the list, e.g. "0101 | Paddy field | Cropland"
2. Select the shapes on the map
3. Click "✅ Fill selected shapes"

**Done!** The selected shapes now have DLBM, DLMC and DLFL filled.

---

## 7. Advanced features

### ⚡ Recently used (Alt+1 to Alt+5)

After a few uses, frequent items appear as buttons above the list. Click one or press Alt+1 to Alt+5 to fill without searching.

### ✏️ Fill while drawing

1. Select an item in the list (e.g. "0101 | Paddy field")
2. Tick "✏️ Auto-fill new shapes with the selected item"
3. Draw new shapes; each one gets the code and name automatically

**Tips:**
- Tick "Don't pop up the form" to keep drawing without the attribute form
- Tick "Only fill empty fields" so shapes created by paste or split keep their attributes

### 🔍 Check and batch-fix

1. Switch to the "🔍 Check & fix" tab
2. Click "🔍 Check current layer"
3. The plugin lists missing, partly empty, unknown and mismatched values
4. Click a row; the map selects and zooms to the affected shapes
5. Choose the correct value in the drop-down and click "✨ Fix this row"
6. Or click "🔗 Align other columns" to find correct names from codes and fix them

### 📋 Use as layer drop-down

1. Set up the mapping
2. Click "📋 Use as layer drop-down"
3. In QGIS's attribute form, DLBM, DLMC, etc. become drop-downs filled from the lookup table
4. Share the project (.qgs/.qgz) or exported QML style with a colleague; the drop-downs travel with it and no plugin is needed. A .gpkg/.shp data file alone does not carry them

### Fill groups (for change detection)

1. After importing the table, target fields starting with Q (e.g. QDLBM) go to "Before", fields starting with H (e.g. HDLBM) to "After"
2. Choose "Before", select "0101 | Paddy field", select shapes, click Fill → the before fields are set
3. Press **Alt+Q** to switch to "After", select "0201 | Orchard", click Fill → the after fields are set

> The built-in group names appear as 默认 / 前时相 / 后时相 in the Chinese UI and Default / Before / After in the English UI. You can rename groups freely; existing configurations remain compatible. Alt+Q and Alt+1–5 can be rebound in "⌨️ Shortcuts" and take part in QGIS shortcut conflict detection.

---

## 8. FAQ

### Q1: The plugin did not change my layer. Why?

**A:** Check the "Enable Quick Fill" switch at the top of the panel. When off, every write operation is disabled, but you can still browse the table and edit the mapping.

### Q2: I switched to another layer and the mapping disappeared?

**A:** It is not lost. Settings live in `dicts/_painter_config.json` in the plugin directory, saved per lookup table. The mapping records layer field names, so a layer with the same field names uses it automatically, and switching back restores it. If a layer field was removed or renamed, the mapping table shows "[not in layer]", but the setting is kept for a layer that has the field.

### Q3: The lookup table has several columns called "Code" and the plugin picked the wrong one.

**A:** Use the "−" button to remove the wrong mapping row and "+ Add row" to add the right one.

### Q4: Can I import several lookup tables?

**A:** Yes. Every imported table appears in the "Lookup table" combo. Each table keeps its own mapping settings.

### Q5: Can I share the mapping with a colleague?

**A:** Yes. "🔄 Export/Import settings" exports the plugin's lookup-table settings (mappings, recent items, etc.) as JSON. **Note:** the JSON holds settings only, not the lookup table file itself. Send the table separately and have the colleague import it with "📥 Import".

### Q6: Can I undo a fill?

**A:** Yes. Batch fill, batch fix and align each count as one step; one **Ctrl+Z** restores the whole batch. Auto-fill changes each new shape when it is created, so undo applies to the individual shape changes one by one.

### Q7: A number field does not accept my value, or 0101 becomes 101.

**A:** The plugin converts values to the layer field type:
- **Text field:** stored as-is; 0101 stays 0101
- **Number field:** converted; "0101" becomes 101 and leading zeros are lost
- **Too-long text:** a value longer than the field limit is reported, not forced in

**Advice:** keep code fields such as DLBM as text, not numbers.

### Q8: I already configured native Value Map drop-downs. Can I still use Quick Fill?

**A:** Yes. Quick Fill does not overwrite existing drop-downs unless you click "📋 Use as layer drop-down". What it sets is also native QGIS Value Map, the same kind of widget, just configured in bulk.

### Q9: How is this better than QGIS's "Modify Attributes of Selected Features"?

**A:** Four points:
1. **No drop-down hunting:** one list selection fills code, name and category; native editing requires three searches
2. **No mixing up:** code and name come from the same lookup row; native editing can pair code 0101 with name "Orchard"
3. **Search and history:** pinyin-initial search for Chinese names (`st` → 水田) and Alt+1–5; native drop-downs have no filter, pinyin search or history
4. **Fill while drawing:** select once before drawing; native editing requires a choice for every shape

---

## 9. Tips

1. **Keep codes as text:** land-use codes and administrative codes with leading zeros must be text fields, not integers
2. **Put a unique column first in each group:** "Align other columns" uses the first mapping row as the key; use the code, not a repeating category
3. **Use the search box:** type part of a code or name, or pinyin initials for Chinese names (e.g. `st` for 水田)
4. **Export settings after mapping:** share with colleagues or back up for a new computer
5. **Check before saving the layer:** batch changes can be undone with Ctrl+Z; save when satisfied
6. **Try the sample first:** click "📄 Sample" and create a test layer with three text fields (DLBM, DLMC, DLFL) before using real data
7. **Combine with native shortcuts:** use Quick Fill for most shapes and native attribute editing for individual exceptions

---

## 10. Summary

**🏷️ Quick Fill builds on native QGIS and turns "search three drop-downs" into "click the list once".**

Instead of replacing "Modify Attributes of Selected Features", it adds:
- **Fewer actions:** three drop-downs become one list click
- **Fewer mistakes:** code and name come from the same lookup row
- **Search and memory:** pinyin-initial search plus recently used buttons (Alt+1–5)
- **Automatic filling:** fill while drawing after one selection
- **Validation and repair:** automatic check, visible results, one-click fixes, column alignment

**It is not a replacement for QGIS — it polishes, simplifies and speeds up repetitive work on top of it.**

---

## Feedback and support

If you find a problem or have an idea, open an Issue or Pull Request on GitHub:
**https://github.com/KGSINYA/qgis-pro-toolbox** (Issues: https://github.com/KGSINYA/qgis-pro-toolbox/issues)

Thanks for using Quick Fill!
