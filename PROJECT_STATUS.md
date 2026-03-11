# Hearing Report Builder — Project Status

**Date:** 2026-03-10

---

## 1. What Has Been Built

### Core Modules (Functional)

| Module | File | Status |
|--------|------|--------|
| **Config Manager** | `core/config_manager.py` | Complete. Full CRUD for settings, clinicians, snip zones. Handles defaults, file creation, last-used values. |
| **PDF Extractor** | `core/pdf_extractor.py` | Complete. Extracts patient info, WR scores (with masking), SRT/MCL/UCL (with masking, including binaural), and QuickSIN from audiogram PDFs using text-search-based parsing. |
| **PDF Snapper** | `core/pdf_snapper.py` | Complete. Renders rectangular PDF regions as PNG. Also provides `render_page()`, `get_page_count()`, `get_page_size()` helpers. |

### Application Entry Point

| File | Status |
|------|--------|
| `main.py` | Skeleton only. Creates a `QMainWindow` with clinic name in title bar and a "Loading..." placeholder label. No menu bar, no table, no folder watching, no functional UI. |

### Test/Development Tools (Functional)

| Tool | File | Status |
|------|------|--------|
| **CLI Extractor Test** | `test_extractor.py` | Complete. Runs extraction on a PDF and prints formatted results + full JSON. |
| **GUI Extractor Test** | `test_extractor_gui.py` | Complete. Full PyQt6 GUI with PDF preview, extraction results in tables, raw text viewer, drag-and-drop, copy JSON. |
| **GUI Snip Zone Test** | `test_snip_tool.py` | Complete. Full PyQt6 GUI with interactive rectangle selection on PDF preview, coordinate spinboxes, DPI control, snip preview, save PNG, copy coordinates. |
| **Batch launchers** | `test_tools/*.bat` | Complete. Launch the GUI test tools via venv. |

### Configuration Data (Populated with Defaults)

| File | Status |
|------|--------|
| `app_data/settings.json` | Populated with defaults (clinic name, folder paths empty, report types, template mappings, last-used values, physician CSV path). |
| `app_data/clinicians.json` | Two clinicians configured: Kris Anderson (Audiologist) and Mark (HIP), each with default test parameters. |
| `app_data/snip_zones.json` | Three zones defined: audiogram chart, tympanogram right, tympanogram left, with default coordinates and 200 DPI. |

### Infrastructure

| Item | Status |
|------|--------|
| `requirements.txt` | Complete: PyQt6, pymupdf, python-docx, Pillow, watchdog. |
| `setup.bat` | Creates venv, installs requirements. Does NOT run `create_sample_templates.py` (script doesn't exist yet). |
| `run.bat` | Activates venv and runs `main.py`. |
| `templates/` | Directory exists but is **empty**. No template .docx files created yet. |
| `assets/` | Directory exists but is **empty**. No placeholder logo. |
| `docs/extractor_manual.md` | Complete. Detailed documentation of the extractor's parsing strategy, output format, known quirks, and how to extend it. |

### Sample Input Files

Seven audiogram PDFs available for testing in `sample Input files/`:
- `audiogram1.pdf`, `AudiogramSample2.pdf`, `audiogramsample3.pdf`
- `Mark sample audio for claude March 9.pdf`, `vincent2.pdf`
- `Samborsky_Paul, D_20260302_19751203-2EARS.pdf`
- `test_test_20260220_1ear.pdf`

---

## 2. Spec/Prompt Files

### `HearingReportBuilder_Prompt_DRAFT.md` (Primary Spec — ~980 lines)

This is the comprehensive development prompt covering the entire application. Key sections:

- **Technology Stack:** Python 3.11+, PyQt6, pymupdf, python-docx, watchdog, Pillow, JSON config.
- **File Structure:** Defines the full target directory layout with all planned files.
- **Main Window:** Table of detected PDFs with folder watching, status column, "Generate Report" buttons.
- **Report Generation Dialog:** 5-section dialog (test parameters, extracted data with editable tables, otoscopy images, tympanometry PDF, report body text). Includes validation rules.
- **Gallery Picker:** Thumbnail grid for otoscopy image selection.
- **Settings Dialog:** 5-tab dialog (clinic/folders, clinicians, report types/templates, snip zones, text templates).
- **PDF Extraction Module:** Full specification of text-search extraction strategy for patient info, WR, SRT/MCL/UCL, QuickSIN.
- **PDF Snip Module:** Specification of rectangular PDF region rendering.
- **Report Builder Module:** Template placeholder system (text replacement + image replacement + dynamic tables + cleanup pass). Full placeholder reference (~40 placeholders).
- **Sample Templates:** Detailed layouts for 4 templates (standard, client summary, cerumen, extended).
- **Graceful Missing Data Handling:** Rules for every placeholder when data is absent.
- **Job File System:** JSON job files for report regeneration.
- **Referring Physician Selector:** CSV-based physician search widget, 12 physician placeholders. (Spec appears twice — duplicated in the document.)
- **Clinician Default Profiles & Last-Used Settings:** Per-clinician defaults, session persistence, priority order for pre-filling.
- **Audiometer Name:** Additional field and placeholder.
- **Deployment Notes:** setup.bat and run.bat scripts.

### `docs/extractor_manual.md` (Extractor Reference — ~260 lines)

Detailed technical documentation of the PDF extractor's internals:
- Cell-per-line format explanation
- Section boundary detection
- Column header skipping
- Positional sequential reading strategy
- Complete output format with all fields
- Known quirks (placeholder DOB, dash intensities, negative masking, etc.)
- Guide for adding new extraction fields

### `project.md`

Empty file (1 line, no content).

---

## 3. Architecture & Implementation Decisions Already Made

### Extraction Strategy
- **Text-based label searching** — never relies on fixed PDF coordinates for data extraction. Resilient to layout changes.
- **Cell-per-line parsing** — pymupdf extracts each table cell as a separate line; parser reads values sequentially in column order after identifying row-start tokens.
- **Masking handling differs by table:** SRT table always outputs masking cell (`--` when empty); WR table omits it entirely. Extractor counts values to determine which format is present.
- **Binaural support:** Both WR and SRT extractors handle "Left + right" as binaural ear label.

### Configuration Architecture
- All config in JSON files under `app_data/` — no database.
- `ConfigManager` is the single access point; auto-creates files with defaults on first run.
- Clinician profiles include per-clinician default test parameters.
- Last-used values persisted in `settings.json` for session continuity.

### Output Format
- Output is always `.docx` — never PDF. Users finalize in Microsoft Word.
- Template placeholder system uses `{{PLACEHOLDER_NAME}}` tags with optional width hints for images (`{{IMAGE:Xin}}`).
- Output filename pattern: `[LastName]_[FirstName]_[TestDate]_[ReportType]_[Timestamp].docx`

### UI Framework
- PyQt6 with Fusion style (used in test tools).
- Development tools use `QGraphicsView` for PDF preview with zoom support.

---

## 4. What Remains To Be Built

### Not Started (Major Components)

| Component | Spec File | Notes |
|-----------|-----------|-------|
| **Main Window UI** | `ui/main_window.py` | Only a placeholder label exists in `main.py`. Need: menu bar, PDF table, folder watching, notification banners. |
| **Report Generation Dialog** | `ui/report_dialog.py` | The central dialog with all 5 sections. Nothing built. |
| **Gallery Picker** | `ui/gallery_picker.py` | Image thumbnail grid for otoscopy selection. Nothing built. |
| **Settings Dialog** | `ui/settings_dialog.py` | 5-tab settings dialog. Nothing built. |
| **Snip Config Dialog** | `ui/snip_config_dialog.py` | Snip zone calibration UI (within settings). Nothing built. |
| **Progress Dialog** | `ui/progress_dialog.py` | Report generation progress indicator. Nothing built. |
| **Report Builder** | `core/report_builder.py` | Template fill engine using python-docx. Nothing built. |
| **Folder Watcher** | `core/folder_watcher.py` | Watchdog-based folder monitoring. Nothing built. |
| **Sample Templates** | `templates/*.docx` | 4 Word templates with placeholder tags. Directory is empty. |
| **Template Generator Script** | `create_sample_templates.py` | Script to generate template .docx files. Does not exist. |
| **Referring Physician Selector** | (within report dialog) | CSV parsing, search widget, 12 placeholders. Nothing built. |
| **Job File System** | (within report builder) | JSON job save/load for report regeneration. Nothing built. |
| **Text Templates** | `app_data/text_templates/` | Saved text snippets for report body. Directory and feature not built. |
| **Placeholder Logo** | `assets/placeholder_logo.png` | Not created. |
| **Sample Doctors CSV** | `app_data/sample_doctors.csv` | Not created. |

### Known Issues / Gaps

1. **`project.md` is empty** — appears to have been intended as a project notes file but has no content.
2. **Spec duplication** — the Referring Physician Selector section appears twice in `HearingReportBuilder_Prompt_DRAFT.md` (at lines ~686 and ~886) with slightly different wording.
3. **`setup.bat` references `create_sample_templates.py`** in the spec but doesn't actually call it; the script itself doesn't exist yet.
4. **`templates/` and `assets/` directories are empty** — these need to be populated before the app can generate reports.
5. **`ui/__init__.py` is empty** — no UI modules have been built yet.
6. **No first-launch setup wizard** — the spec mentions one should appear when settings.json doesn't exist, but nothing is built for this.
7. **No About dialog** — mentioned in spec but not implemented.
8. **No keyboard shortcuts** — Ctrl+O for manual PDF open specified in spec but not implemented.

---

## 5. Summary

The project has a solid foundation with **three complete core modules** (config, extraction, snipping) and **three functional development/test tools**. The extraction logic has been thoroughly developed and tested against 7 sample PDFs, with comprehensive documentation.

However, **the entire user-facing application is essentially unbuilt**. The main window is a stub, and none of the dialogs, the report builder engine, folder watcher, or Word templates exist yet. The remaining work represents roughly 70-80% of the total application.
