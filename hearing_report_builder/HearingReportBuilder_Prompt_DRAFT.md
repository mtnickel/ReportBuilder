# Hearing Report Builder — Complete Development Prompt

Build a Windows desktop application called **Hearing Report Builder** using Python 3.11+ and PyQt6. This app is used in an audiology clinic to assemble professional reports by merging extracted data and snipped images from source audiogram PDFs, otoscopy photos, and tympanometry PDFs into a Word (.docx) template. The finished .docx opens automatically in Microsoft Word for any final manual edits before saving or printing.

---

## TECHNOLOGY STACK

- **Language:** Python 3.11+
- **UI:** PyQt6
- **PDF rendering, image snipping, and text extraction:** pymupdf (fitz)
- **Word document generation:** python-docx
- **Folder watching:** watchdog
- **Image handling:** Pillow
- **Config/persistence:** JSON files in /app_data/
- **No PDF generation, no ReportLab, no WeasyPrint, no Markdown conversion required**

---

## CORE CONCEPT

The app is a smart mail-merge tool for audiology reports. It:
1. Monitors a configurable folder for new audiogram PDFs
2. Extracts structured data (patient info, speech scores) from the PDF using text search
3. Snips defined image zones from the PDF as high-resolution PNG files (audiogram chart, and separately from the tympanometry PDF: left and right tympanogram images)
4. Collects up to 4 otoscopy images with user-defined per-image labels
5. Collects clinician selection, test parameters, and report body text
6. Merges everything into a chosen Word .docx template using placeholder tags
7. Saves the finished .docx to the output folder and opens it automatically in Microsoft Word

The app never generates a PDF. Output is always .docx. The user makes any final tweaks in Word.

---

## FILE STRUCTURE

```
hearing_report_builder/
├── main.py
├── requirements.txt
├── ui/
│   ├── main_window.py
│   ├── report_dialog.py
│   ├── gallery_picker.py
│   ├── settings_dialog.py
│   ├── snip_config_dialog.py
│   └── progress_dialog.py
├── core/
│   ├── folder_watcher.py
│   ├── pdf_extractor.py
│   ├── pdf_snapper.py
│   ├── report_builder.py
│   └── config_manager.py
├── app_data/
│   ├── settings.json
│   ├── clinicians.json
│   └── snip_zones.json
├── templates/
│   ├── template_standard.docx
│   ├── template_client_summary.docx
│   ├── template_cerumen.docx
│   └── template_extended.docx
└── assets/
    └── placeholder_logo.png
```

---

## REQUIREMENTS.TXT

```
PyQt6>=6.6.0
pymupdf>=1.24.0
python-docx>=1.1.0
Pillow>=10.0.0
watchdog>=4.0.0
```

---

## SETTINGS.JSON STRUCTURE

```json
{
  "clinic_name": "Tsawwassen Hearing Centre",
  "clinic_logo_path": "",
  "audiogram_watch_folder": "",
  "tympanometry_folder": "",
  "otoscopy_images_folder": "",
  "report_output_folder": "",
  "report_types": [
    "Audiological Evaluation",
    "Hearing Aid Consultation",
    "Follow-Up Assessment",
    "Cerumen Management"
  ],
  "default_image_labels": ["Right Ear", "Left Ear", "Right After", "Left After"]
}
```

---

## CLINICIANS.JSON STRUCTURE

```json
[
  {
    "id": "1",
    "name": "Dr. Jane Smith",
    "title": "Registered Audiologist",
    "signature_image_path": "C:/path/to/signature.png"
  }
]
```

---

## SNIP_ZONES.JSON STRUCTURE

Each snip zone defines a rectangular region on a specific page of a PDF to render as a PNG image.

```json
{
  "audiogram": {
    "label": "Audiogram Chart",
    "source": "audiogram",
    "page": 0,
    "x0": 50,
    "y0": 60,
    "x1": 620,
    "y1": 500,
    "dpi": 200
  },
  "tympanogram_right": {
    "label": "Tympanogram Right",
    "source": "tympanometry",
    "page": 0,
    "x0": 30,
    "y0": 30,
    "x1": 380,
    "y1": 320,
    "dpi": 200
  },
  "tympanogram_left": {
    "label": "Tympanogram Left",
    "source": "tympanometry",
    "page": 0,
    "x0": 400,
    "y0": 30,
    "x1": 750,
    "y1": 320,
    "dpi": 200
  }
}
```

Coordinates are in PDF points (72 points per inch). The snip config dialog allows visual calibration.

---

## MAIN WINDOW

### Layout
- Title bar: "Hearing Report Builder — [Clinic Name from settings]"
- Menu bar: File | Settings | Help
- Main area: A table listing recently detected or opened audiogram PDFs
  - Columns: Filename | Date Detected | Patient Name (if extractable) | Status
  - Status values: "Pending", "Report Generated", "Error"
- Each row has a "Generate Report" button on the right
- A manual "Open Audiogram PDF..." button at the top for browsing
- Bottom status bar: "Watching: [folder path]" and watcher status (Active/Inactive)

### Folder Watching
- On launch, start a watchdog observer on the configured audiogram watch folder
- When a new PDF appears, add it to the top of the table with status "Pending" and flash a brief notification banner
- Run the PDF extractor immediately on detection to pre-populate the patient name in the table
- Use QThread to run the watcher so the UI stays responsive

---

## REPORT GENERATION DIALOG

Opened when the user clicks "Generate Report" on any row. This is a single scrollable dialog (or tabbed — developer's choice based on what fits better) with clearly labeled sections. A "Generate Report" button is fixed at the bottom.

### STEP 0 — Report Type Selection (top of dialog, always visible)
- Label: "Report Type"
- Dropdown populated from settings.json report_types list
- Selecting the report type determines which template is loaded and which sections are shown/hidden
- Report type to template mapping (configurable in settings):
  - "Audiological Evaluation" → template_standard.docx
  - "Hearing Aid Consultation" → template_standard.docx
  - "Follow-Up Assessment" → template_extended.docx
  - "Cerumen Management" → template_cerumen.docx
  - "Client Summary" → template_client_summary.docx
- For Cerumen Management: hide speech scores section, hide audiogram snip, hide tympanometry section
- For Client Summary: hide tympanometry section
- All other types: show all sections

### SECTION 1 — Test Parameters
- Dropdown: "Clinician" — populated from clinicians.json. Required field.
- Radio buttons or dropdown: "Transducer" — ["Insert Earphones", "Supra-aural Headphones"]
- Two independent checkboxes: "Stimulus: Warble" and "Stimulus: Pulse" — both can be checked simultaneously
- Dropdown: "Test Reliability" — ["Poor", "Fair", "Good"]

### SECTION 2 — Extracted Patient Data & Speech Scores

Run pdf_extractor.py on the source PDF as soon as the dialog opens. Pre-fill all fields with extracted values. Show a banner at the top of this section:

> "Data extracted from PDF — please verify and correct if needed."

If any critical field could not be extracted, highlight it in yellow and show:
> "Could not detect [field name] — please enter manually."

**Patient Info fields (all editable QLineEdit):**
- First Name
- Last Name
- Date of Birth — if the extracted value is "0001-01-01" or blank, highlight the field in orange with warning: "Date of birth not found in source PDF — please enter before generating."
- Test Date

**WR (Word Recognition) Scores — dynamic table display:**

Show an editable table widget with columns: Ear | List | Intensity (dB) | Score (%)

Pre-populate with all WR rows found. There may be 0, 1, or 2 rows per ear. The table supports:
- Editing any cell inline
- "Add Row" button to manually add a result
- "Remove Row" button to delete a selected row

**SRT / MCL / UCL fields — individual labeled fields:**

These are extracted from the SRT table. Each is a single dB value per ear, or blank if not tested. Fields:
- SRT Right (HL) | SRT Left (HL)
- MCL Right | MCL Left
- UCL Right | UCL Left

**QuickSIN — dynamic table display:**

Show an editable table widget with columns: Session Date/Time | Ear | SNR | SNR Aided

Pre-populate with all QuickSIN rows found. There may be 0–4 rows (binaural, right monaural, left monaural, HF variants). The table supports inline editing, Add Row, and Remove Row.

**"Re-Extract" button:** Re-runs extraction on the source PDF and refreshes all fields, asking user to confirm if they have made edits.

### SECTION 3 — Otoscopy Images

Four image slots arranged in a 2x2 grid. Each slot contains:
- An editable label field at the top (QLineEdit), pre-filled with default labels from settings: "Right Ear", "Left Ear", "Right After", "Left After"
- A large drop zone (minimum 180x180px) that accepts drag-and-drop image files
- Three buttons below the drop zone: "Browse...", "Gallery", "Clear"
- When an image is loaded, show a thumbnail preview filling the drop zone
- "Browse..." opens a standard file dialog filtered to image files (JPG, PNG, BMP, TIFF)
- "Gallery" opens the gallery picker window (see below) pointed at the configured otoscopy images folder
- Slots not filled are simply skipped during report generation — no error

For Cerumen Management report type, all 4 slots are shown and default labels are "Right Ear Before", "Left Ear Before", "Right Ear After", "Left Ear After".
For other report types, only slots 1 and 2 are shown by default, with an "Add additional image slots" toggle to reveal slots 3 and 4.

### SECTION 4 — Tympanometry PDF

- Label: "Tympanometry Source PDF"
- File path field with "Browse..." button that opens the configured tympanometry folder filtered to PDFs
- Once selected, show filename and a "Preview" button (opens in system default PDF viewer)
- Hidden for Cerumen Management report type

### SECTION 5 — Report Body Text

- Label: "Clinical Findings & Recommendations"
- Large QPlainTextEdit (minimum 200px tall, resizable)
- User pastes plain text or lightly formatted text here
- This text maps to {{REPORT_BODY}} in the template
- Note: No Markdown conversion is performed. Text is inserted as plain text into the Word document. The user can apply formatting manually in Word after generation.
- A "Load Template Text..." dropdown above the field loads pre-saved text snippets from /app_data/text_templates/ as starting points

### GENERATE BUTTON

Fixed at the bottom of the dialog. Validates:
- Clinician is selected
- Report type is selected
- Patient first name and last name are not blank
- Date of birth is not "0001-01-01" and not blank (warn with a "Are you sure you want to proceed without a valid date of birth?" confirmation dialog — allow proceeding)
- Source audiogram PDF is set

Shows a progress dialog during generation. On success, shows:
> "Report generated successfully."
> [Open in Word] [Open Output Folder] [Close]

---

## GALLERY PICKER WINDOW

A separate QDialog opened when the user clicks "Gallery" on any image slot.

- Scans the configured otoscopy images folder for all image files (JPG, PNG, BMP, TIFF)
- Displays them as a grid of thumbnails (target size: 150x150px, maintain aspect ratio)
- Thumbnails are generated using Pillow and cached for performance
- User double-clicks a thumbnail to select it — the window closes and the image is loaded into the originating slot
- Include a search/filter bar at the top to filter by filename
- Include a folder path display and a "Change Folder..." button to browse to a different folder without changing the global setting

---

## SETTINGS DIALOG

Accessible from the Settings menu. Uses a tabbed layout.

### Tab 1 — Clinic & Folders
- Clinic Name (text field)
- Clinic Logo Path (file path field + Browse button, filtered to PNG/JPG)
- Logo preview (small thumbnail)
- Audiogram Watch Folder (path + Browse)
- Tympanometry Folder (path + Browse)
- Otoscopy Images Folder (path + Browse)
- Report Output Folder (path + Browse)

### Tab 2 — Clinicians
- List widget showing all saved clinicians
- Selecting a clinician shows their details in fields to the right:
  - Full Name
  - Title / Credentials
  - Signature Image Path (file path + Browse, filtered to PNG/JPG)
  - Signature preview (show thumbnail of the signature image)
- Buttons: "Add New", "Save Changes", "Delete Selected"
- Data persisted to clinicians.json

### Tab 3 — Report Types & Templates
- A list of report type entries, each with:
  - Report type name (editable)
  - Linked template file path (Browse button, filtered to .docx)
- Buttons: Add, Remove
- Default image labels for the 4 otoscopy slots (4 editable text fields)

### Tab 4 — Snip Zone Configuration
This is the calibration tool for defining where on the PDFs to snip images.

Shows three snip zones: "Audiogram Chart", "Tympanogram Right", "Tympanogram Left"

For each zone:
- Page number (0-indexed, integer spinner)
- x0, y0, x1, y1 coordinate fields (integer spinners, in PDF points)
- DPI setting (integer spinner, default 200, range 72–400)
- Source type label ("Audiogram PDF" or "Tympanometry PDF")
- **"Test Snip..." button** — opens a file dialog to select a sample PDF of the appropriate type, renders the snip zone as a PNG at the specified DPI, and displays the result in a preview window so the user can visually confirm the crop is correct
- The preview window shows the snipped image at full size with scrollbars if needed, and displays the pixel dimensions of the output

**How to find coordinates (shown as help text in the dialog):**
> "To find coordinates: open your sample PDF in a PDF viewer, note the approximate position of the area you want to snip. PDF points are 72 per inch. An A4/Letter page is approximately 612 x 792 points. Use the Test Snip button to iteratively adjust until the crop is correct."

All zone config persisted to snip_zones.json.

### Tab 5 — Text Templates
- A list of saved text snippet names
- A large text editor showing the selected snippet content
- Buttons: New, Save, Delete
- Snippets saved to /app_data/text_templates/ as individual .txt files

---

## PDF EXTRACTION MODULE (pdf_extractor.py)

Uses pymupdf (fitz) for all extraction. Extraction is text-search based — locate labeled fields by searching for known label text and reading the adjacent value. Do not rely on fixed coordinates for text extraction.

### Strategy
Open the PDF, extract full text from page 0 (and additional pages if needed). Use string searching and line parsing to locate values.

### Patient Info Extraction

Search for these patterns in the extracted text:
- `"First name"` → capture the text on the same line after the label
- `"Last name"` → same
- `"Birth date"` → same. If value equals "0001-01-01" flag as missing.
- `"Test Date"` → search for "Test Date" followed by "AUD" pattern, capture the date portion (format: YYYY-MM-DD)

### WR Scores Extraction

Locate the WR table by searching for the header text `"WR"` and `"AC PTA Right"`. Then parse the rows below it.

Each data row has the pattern: `[Ear] [List] [Intensity] [Masking?] [Score] [Aided?] [ISF440 list?]`

Known values for Ear: "Right", "Left"
Known values for List: "WR1", "WR2"

Extract all rows found. Store as a list of dicts:
```python
{"ear": "Right", "list": "WR1", "intensity": "65", "score": "88"}
```

There may be 0, 1, or 2 rows per ear. Collect all.

### SRT / MCL / UCL Extraction

Locate the SRT table by searching for the header text `"SRT"` and `"AC PTA Right"`. Then parse the rows below it.

Each data row has the pattern: `[Transducer] [Ear] [Test type] [Intensity] [Masking?] ...`

Known values for Test type: "HL", "MCL", "UCL"
Known values for Transducer: "Insert Right", "Insert Left", "Right", "Left"

Extract the Intensity value for each combination of ear + test type found. Store as:
```python
{
  "srt_right_hl": "40",
  "srt_left_hl": "40",
  "mcl_right": "60",
  "mcl_left": "60",
  "ucl_right": None,
  "ucl_left": None
}
```

Ear is inferred from the Transducer field: "Insert Right" or "Right" → right ear. "Insert Left" or "Left" → left ear.

### QuickSIN Extraction

Locate the QuickSIN section by searching for `"QuickSIN Results"`. Parse the table rows below the header `"Session | Ear | SNR | SNR (Aided)"`.

Extract all rows found. Store as a list of dicts:
```python
{"session": "2026-02-20 3:08 PM", "ear": "Binaural", "snr": "2.0 dB (2 Tracks)", "snr_aided": "-"}
```

There may be 0–4 rows. Collect all.

### Error Handling
- Any field that cannot be found returns None
- Extraction never raises an exception to the UI — all errors are caught and returned as None values with an error flag
- The UI displays warnings for missing fields, never crashes

---

## PDF SNIP MODULE (pdf_snapper.py)

Uses pymupdf (fitz) to render a rectangular region of a PDF page as a PNG image.

```python
def snip_zone(pdf_path: str, page: int, x0: float, y0: float, 
              x1: float, y1: float, dpi: int = 200) -> bytes:
    """
    Opens pdf_path, renders the specified rectangle on the given page 
    at the given DPI, returns PNG image bytes.
    """
    doc = fitz.open(pdf_path)
    page_obj = doc[page]
    rect = fitz.Rect(x0, y0, x1, y1)
    mat = fitz.Matrix(dpi / 72, dpi / 72)
    clip = rect
    pix = page_obj.get_pixmap(matrix=mat, clip=clip)
    return pix.tobytes("png")
```

The returned PNG bytes are written to a temporary file during report generation and deleted after the .docx is saved. For the "Test Snip" preview in settings, the bytes are displayed directly in a QLabel via QPixmap.

---

## REPORT BUILDER MODULE (report_builder.py)

Uses python-docx to fill a .docx template with all collected data.

### Template Placeholder System

Placeholders in the Word template are plain text tags in the format `{{PLACEHOLDER_NAME}}`. They can appear anywhere in the document — paragraphs, table cells, headers, footers.

The builder performs two passes:
1. **Text replacement pass:** Find all paragraphs and table cells containing placeholder tags and replace with the appropriate value
2. **Image replacement pass:** Find all paragraphs containing image placeholder tags and replace the entire paragraph with an inline image at a specified width

**Important for text replacement:** When replacing text in a paragraph, preserve the paragraph's existing formatting (font, size, bold, alignment). Replace only the run text containing the placeholder. If a placeholder is the entire content of a paragraph, preserve that paragraph's style.

**Important for image replacement:** When a placeholder like `{{AUDIOGRAM_IMAGE}}` is found alone in a paragraph, replace that paragraph with a picture using `add_picture()`. The image width in the template is controlled by adding a width hint comment next to the placeholder, e.g. `{{AUDIOGRAM_IMAGE:6in}}`. Parse the width hint if present; default to 6 inches if not specified.

### Clean-up Pass

After all replacements, do a final pass over the entire document and remove any remaining `{{...}}` placeholders that were not filled (because that data was not present). Replace them with an empty string. This ensures no placeholder text appears in the finished document.

### Dynamic Tables

For WR scores and QuickSIN, the template contains a single-row placeholder table. The builder:
1. Finds the table containing the placeholder tag in its first data row
2. Reads the column structure from that row
3. Deletes the placeholder row
4. Inserts one real data row per result, formatted to match the table's existing style

### Full Placeholder Reference

#### Patient & Session
- `{{PATIENT_FIRST_NAME}}` — patient first name
- `{{PATIENT_LAST_NAME}}` — patient last name
- `{{PATIENT_FULL_NAME}}` — first + last name combined
- `{{PATIENT_DOB}}` — date of birth
- `{{TEST_DATE}}` — date of audiological test
- `{{REPORT_DATE}}` — today's date (date report was generated)

#### Clinician
- `{{CLINICIAN_NAME}}` — clinician full name
- `{{CLINICIAN_TITLE}}` — clinician title/credentials
- `{{CLINICIAN_SIGNATURE}}` — clinician signature image (image placeholder)

#### Clinic
- `{{CLINIC_NAME}}` — clinic name from settings
- `{{CLINIC_LOGO}}` — clinic logo image (image placeholder)

#### Test Parameters
- `{{REPORT_TYPE}}` — selected report type name
- `{{TRANSDUCER}}` — "Insert Earphones" or "Supra-aural Headphones"
- `{{STIMULUS_TYPES}}` — "Warble", "Pulse", or "Warble, Pulse" depending on checkboxes
- `{{TEST_RELIABILITY}}` — "Poor", "Fair", or "Good"

#### Speech Scores — Simple Fields
- `{{SRT_RIGHT}}` — SRT HL value for right ear in dB
- `{{SRT_LEFT}}` — SRT HL value for left ear in dB
- `{{MCL_RIGHT}}` — MCL value for right ear in dB
- `{{MCL_LEFT}}` — MCL value for left ear in dB
- `{{UCL_RIGHT}}` — UCL value for right ear in dB
- `{{UCL_LEFT}}` — UCL value for left ear in dB

#### Speech Scores — Dynamic Tables
- `{{WR_SCORES_TABLE}}` — placed in a table cell; table is expanded with one row per WR result found
  - Table columns: Ear | List | Intensity (dB HL) | Score (%)
- `{{QUICKSIN_TABLE}}` — placed in a table cell; table is expanded with one row per QuickSIN result found
  - Table columns: Date/Time | Ear | SNR Loss | SNR Loss (Aided)

#### Images
- `{{AUDIOGRAM_IMAGE}}` or `{{AUDIOGRAM_IMAGE:Xin}}` — snipped audiogram chart PNG
- `{{TYMPANOGRAM_RIGHT}}` or `{{TYMPANOGRAM_RIGHT:Xin}}` — snipped right tympanogram PNG
- `{{TYMPANOGRAM_LEFT}}` or `{{TYMPANOGRAM_LEFT:Xin}}` — snipped left tympanogram PNG
- `{{IMAGE_1}}` or `{{IMAGE_1:Xin}}` — otoscopy image slot 1
- `{{IMAGE_1_LABEL}}` — label text for image slot 1
- `{{IMAGE_2}}` or `{{IMAGE_2:Xin}}` — otoscopy image slot 2
- `{{IMAGE_2_LABEL}}` — label text for image slot 2
- `{{IMAGE_3}}` or `{{IMAGE_3:Xin}}` — otoscopy image slot 3
- `{{IMAGE_3_LABEL}}` — label text for image slot 3
- `{{IMAGE_4}}` or `{{IMAGE_4:Xin}}` — otoscopy image slot 4
- `{{IMAGE_4_LABEL}}` — label text for image slot 4

#### Report Body
- `{{REPORT_BODY}}` — the full plain text from the body text field, inserted as a paragraph

### Output File Naming

Save output to the configured report output folder with filename:
`[LastName]_[FirstName]_[TestDate]_[ReportType]_[Timestamp].docx`

Example: `Simon_Deena_2026-02-20_AudiologicalEvaluation_20260224-143022.docx`

After saving, open the file using `os.startfile()` (Windows) to launch it in Microsoft Word automatically.

---

## SAMPLE TEMPLATES

Create all four template .docx files using python-docx in a script called `create_sample_templates.py`. Run this script once during setup to generate the template files. Each template should be professionally formatted with placeholder content demonstrating all available tags.

### template_standard.docx — Standard 2-Page Audiological Report

**Page 1:**
- Header: `{{CLINIC_LOGO:1.5in}}` left-aligned, clinic name right-aligned, thin horizontal rule
- Title: `{{REPORT_TYPE}}` — large bold heading
- Patient info block (small table, no visible borders):
  - Patient: `{{PATIENT_FULL_NAME}}` | DOB: `{{PATIENT_DOB}}` | Test Date: `{{TEST_DATE}}`
- Test parameters line: Transducer: `{{TRANSDUCER}}` | Stimulus: `{{STIMULUS_TYPES}}` | Reliability: `{{TEST_RELIABILITY}}`
- Section heading: "Audiogram"
- `{{AUDIOGRAM_IMAGE:5.5in}}` — centered
- Section heading: "Otoscopy"
- Two-column layout: left column contains `{{IMAGE_1_LABEL}}` above `{{IMAGE_1:2.5in}}`, right column contains `{{IMAGE_2_LABEL}}` above `{{IMAGE_2:2.5in}}`
- Section heading: "Tympanometry"
- Two-column layout: `{{TYMPANOGRAM_RIGHT:2.5in}}` and `{{TYMPANOGRAM_LEFT:2.5in}}`

**Page 2 (explicit page break):**
- Section heading: "Speech Audiometry Results"
- Subsection: "Word Recognition Scores (WRS)"
- `{{WR_SCORES_TABLE}}` — 4-column table
- Subsection: "Speech Recognition Thresholds & Loudness Levels"
- Small 3-column table (manually constructed in template):
  |  | Right | Left |
  | SRT | `{{SRT_RIGHT}}` dB HL | `{{SRT_LEFT}}` dB HL |
  | MCL | `{{MCL_RIGHT}}` dB HL | `{{MCL_LEFT}}` dB HL |
  | UCL | `{{UCL_RIGHT}}` dB HL | `{{UCL_LEFT}}` dB HL |
- Subsection: "QuickSIN Results"
- `{{QUICKSIN_TABLE}}` — 4-column table
- Section heading: "Clinical Findings & Recommendations"
- `{{REPORT_BODY}}`
- Signature block at bottom:
  - "Report prepared by:"
  - `{{CLINICIAN_SIGNATURE:2in}}`
  - `{{CLINICIAN_NAME}}`, `{{CLINICIAN_TITLE}}`
  - "Date: `{{REPORT_DATE}}`"
- Footer on all pages: `{{CLINIC_NAME}}` | Page number

### template_client_summary.docx — 1-Page Client Summary

- Header with logo and clinic name
- Title: "Hearing Assessment Summary"
- Patient name and test date
- Audiogram image (larger, prominent)
- Key findings box: SRT Right/Left, WRS Right/Left (first result only per ear)
- Section: "Our Recommendations" → `{{REPORT_BODY}}`
- Clinician signature block
- No tympanometry, no QuickSIN, no UCL/MCL

### template_cerumen.docx — Cerumen Management Report

- Header with logo and clinic name
- Title: "Cerumen Management Report"
- Patient info block
- Section: "Otoscopy Findings"
- 2x2 image grid using a 2-column table:
  - Row 1: `{{IMAGE_1_LABEL}}` above `{{IMAGE_1:2.5in}}` | `{{IMAGE_2_LABEL}}` above `{{IMAGE_2:2.5in}}`
  - Row 2: `{{IMAGE_3_LABEL}}` above `{{IMAGE_3:2.5in}}` | `{{IMAGE_4_LABEL}}` above `{{IMAGE_4:2.5in}}`
- Section: "Clinical Notes" → `{{REPORT_BODY}}`
- Clinician signature block
- No audiogram, no speech scores, no tympanometry

### template_extended.docx — Extended 3-4 Page Report

- Same as template_standard.docx for pages 1–2
- Page 3: Additional findings section with extra `{{REPORT_BODY}}` space
- All 4 image slots available (2 on page 1, 2 on page 3)
- Suitable for reports requiring more detailed narrative

---

## COMPLEX SAMPLE DATA (for testing and template development)

Use this fictional patient data when running and testing the app:

**Patient:** Sarah Thompson | DOB: 1952-08-14 | Test Date: 2026-02-20

**WR Scores (2 per ear — maximum complexity):**
| Ear | List | Intensity | Score |
|-----|------|-----------|-------|
| Right | WR1 | 65 dB | 76% |
| Right | WR2 | 80 dB | 84% |
| Left | WR1 | 65 dB | 92% |
| Left | WR2 | 80 dB | 96% |

**SRT / MCL / UCL (all three types present — maximum complexity):**
| | Right | Left |
|--|-------|------|
| SRT (HL) | 45 dB | 40 dB |
| MCL | 65 dB | 60 dB |
| UCL | 90 dB | 90 dB |

**QuickSIN (all 4 variants — maximum complexity):**
| Session | Ear | SNR Loss | SNR Loss Aided |
|---------|-----|----------|----------------|
| 2026-02-20 2:15 PM | Binaural | 3.5 dB | 1.0 dB |
| 2026-02-20 2:20 PM | Binaural HF | 5.0 dB | 2.5 dB |
| 2026-02-20 2:25 PM | Right | 4.0 dB | — |
| 2026-02-20 2:30 PM | Left | 3.0 dB | — |

---

## GRACEFUL HANDLING OF MISSING DATA

- Any placeholder that has no data is replaced with an empty string — never left as `{{PLACEHOLDER}}`
- If IMAGE_3 and IMAGE_4 are not provided, their placeholders and label placeholders are removed
- If WR_SCORES_TABLE has no data rows, replace the placeholder with the text "(No WRS results recorded)" or remove the entire table — configurable
- If QUICKSIN_TABLE has no data rows, same as above
- If UCL or MCL values are absent, their cells in the SRT summary table are left blank (empty string)
- If TYMPANOGRAM_RIGHT or TYMPANOGRAM_LEFT images were not snipped (no tympanometry PDF selected), remove those image placeholders
- Never crash on missing data — always degrade gracefully

---

## JOB FILE SYSTEM

After each successful report generation, save a JSON "job file" to the output folder alongside the .docx:
`Simon_Deena_2026-02-20_AudiologicalEvaluation_20260224-143022_job.json`

The job file contains all inputs used to generate the report:
- Source audiogram PDF path
- Tympanometry PDF path
- Selected clinician ID
- All extracted and user-confirmed data values
- Image paths for all 4 otoscopy slots
- Image labels
- Test parameters
- Report body text
- Template used
- Snip zone config used

Include a "Regenerate from Job..." option in the File menu that loads a job file and re-populates the report dialog with all previous values, allowing the user to make changes and regenerate.

---

## REFERRING PHYSICIAN SELECTOR

### Overview
An optional field in the report generation dialog allowing the user to select a referring physician from a CSV exported from their CRM. Entirely optional — if no physician is selected, all related placeholders are cleaned to empty strings in the output.

### CSV Format
The app expects a CSV with the following column headers. Include this header list in the app documentation and provide a sample file at `/app_data/sample_doctors.csv`:

```
Title,Healthcare provider,Address,Email,Phone #,Fax #,NPI #,Type,Status,Given name,Initial,Surname,Qualifications,Apt/Unit,Street #,Street,City,Province,Postal code,Clinic name
```

Example row:
```
Dr.,"Ableman, Darryl","Foothills Medical Clinic",,,,,General,Active,Darryl,,Ableman,ENT,#203,3387,David Avenue,Coquitlam,BC,V3E 0K4,Foothills Medical Clinic
```

Notes:
- Use Python's `csv` module for parsing — the Address column may contain embedded newlines
- Skip rows where Surname is blank
- Only show rows where Status is "Active" or blank — filter out "Inactive"
- The "Healthcare provider" column is "Surname, Givenname" format — use the individual Given name/Surname columns for all display and placeholders
- CSV path is configured in Settings Tab 1

### UI — Physician Selector Widget

Add as an optional collapsible section in the report dialog, positioned after Section 1 (Test Parameters). Label: **"Referring Physician (Optional)"** with a collapse/expand toggle arrow.

Contents:
- A search QLineEdit at top: placeholder text "Type to search by name or clinic..."
- A QListWidget below showing matches (initially empty, showing helper text "Start typing to search...")
- A "Clear Selection" link/button
- A read-only info panel below the list showing selected physician details

**Search behaviour:**
- Load all active physicians from CSV into memory once when the dialog opens
- Filter in Python on every keystroke (2+ characters minimum) — no database needed, 300 records is trivial
- Match against Surname, Given name, and Clinic name — case-insensitive partial match
- Display each list item as: `Dr. Darryl Ableman, ENT — Foothills Medical Clinic, Coquitlam`
  Format: `{Title} {Given name} {Surname}{, Qualifications} — {Clinic name}, {City}`
- Clicking an item selects it and populates the info panel with: full name, clinic, reconstructed address, phone, fax
- Reconstruct address from fields: `{Apt/Unit} {Street #} {Street}, {City}, {Province} {Postal code}`
- Pressing Enter selects the first match in the list

### Settings — Physicians CSV
In Settings Tab 1 add:
- "Physicians CSV Path" — file path + Browse button (filtered to .csv)
- "Reload" button — reloads CSV without restarting
- Status label: "304 physicians loaded" shown after load

### Physician Placeholders

- `{{PHYSICIAN_FULL_NAME}}` — e.g. "Dr. Darryl Ableman"
- `{{PHYSICIAN_TITLE}}` — e.g. "Dr."
- `{{PHYSICIAN_GIVEN_NAME}}`
- `{{PHYSICIAN_SURNAME}}`
- `{{PHYSICIAN_QUALIFICATIONS}}` — e.g. "ENT" or "MD"
- `{{PHYSICIAN_CLINIC}}` — clinic name
- `{{PHYSICIAN_ADDRESS}}` — full reconstructed single-line address
- `{{PHYSICIAN_CITY}}`
- `{{PHYSICIAN_PHONE}}`
- `{{PHYSICIAN_FAX}}` — useful for fax cover sheet templates
- `{{PHYSICIAN_EMAIL}}`
- `{{PHYSICIAN_TYPE}}` — e.g. "General", "Specialist"

All physician placeholders are removed (empty string) if no physician was selected.

Include the selected physician data dict in the job JSON file for full regeneration.

Update template_standard.docx and template_extended.docx to include a "Referring Physician" row in the patient info block: `{{PHYSICIAN_FULL_NAME}}` — `{{PHYSICIAN_CLINIC}}`.

---

## CLINICIAN DEFAULT PROFILES & LAST-USED SETTINGS

### Overview
Each clinician can have a set of default test parameter values that pre-fill the report dialog when they are selected. This saves time for clinicians who consistently use the same equipment and settings. Additionally, the app remembers the last-used value for certain fields as a fallback.

This is configured per clinician in the Clinicians tab of Settings.

### Clinician Profile — Extended Fields

Update `clinicians.json` to include default preferences per clinician:

```json
[
  {
    "id": "1",
    "name": "Kris Anderson",
    "title": "Registered Audiologist",
    "signature_image_path": "C:/path/to/kris_signature.png",
    "defaults": {
      "transducer": "Insert Earphones",
      "stimulus_warble": true,
      "stimulus_pulse": false,
      "test_reliability": "Good",
      "audiometer_name": "Interacoustics AC40"
    }
  },
  {
    "id": "2",
    "name": "Mark",
    "title": "Hearing Instrument Practitioner",
    "signature_image_path": "C:/path/to/mark_signature.png",
    "defaults": {
      "transducer": "Supra-aural Headphones",
      "stimulus_warble": false,
      "stimulus_pulse": true,
      "test_reliability": "Good",
      "audiometer_name": "Interacoustics AC40"
    }
  }
]
```

### Behaviour in the Report Dialog

When the user selects a clinician from the dropdown in Section 1:
- Immediately apply that clinician's defaults to all relevant fields:
  - Transducer radio buttons → set to clinician's default transducer
  - Stimulus Warble checkbox → set to clinician's default
  - Stimulus Pulse checkbox → set to clinician's default
  - Test Reliability dropdown → set to clinician's default
  - Audiometer Name field → set to clinician's default
- The user can still change any of these after the clinician is selected — defaults are just starting values, not locked

If a clinician has no defaults set (empty defaults object), fall back to the **last-used values** for those fields (see below).

### Last-Used Values (Session Persistence)

For the following fields, remember the last value used in any report generation and pre-fill on next dialog open, as a fallback when no clinician default applies:

- Transducer
- Stimulus Warble (checkbox state)
- Stimulus Pulse (checkbox state)
- Test Reliability
- Report Type
- Audiometer Name

Store these in `app_data/settings.json` under a `"last_used"` key:

```json
"last_used": {
  "transducer": "Insert Earphones",
  "stimulus_warble": true,
  "stimulus_pulse": false,
  "test_reliability": "Good",
  "report_type": "Audiological Evaluation",
  "audiometer_name": "Interacoustics AC40",
  "clinician_id": "1"
}
```

Update `last_used` values in settings.json every time a report is successfully generated.

**Priority order for pre-filling fields when dialog opens:**
1. Clinician defaults (if a clinician was last used and has defaults set)
2. Last-used values from settings.json
3. Hardcoded fallback defaults (Insert Earphones, no stimulus selected, Good reliability)

### Settings — Clinician Defaults UI

In the Clinicians tab of Settings, add a "Default Settings" group box below the existing name/title/signature fields for the selected clinician:

- Transducer: radio buttons — Insert Earphones / Supra-aural Headphones / (No default)
- Stimulus Warble: checkbox
- Stimulus Pulse: checkbox
- Test Reliability: dropdown — Poor / Fair / Good / (No default)
- Audiometer Name: QLineEdit — e.g. "Interacoustics AC40"
  - Note: shown as helper text — "This can also be set directly in your Word template if it never changes"

Include a "Clear Defaults" button that resets all defaults to unset for that clinician.

### Audiometer Name Field in Report Dialog

Add an "Audiometer" field to Section 1 of the report dialog:
- QLineEdit, editable
- Pre-filled from clinician defaults or last-used value
- Maps to placeholder `{{AUDIOMETER_NAME}}`
- Included in the test parameters line in templates: e.g. "Audiometer: {{AUDIOMETER_NAME}}"

Add `{{AUDIOMETER_NAME}}` to the full placeholder reference and implement in report_builder.py. Add it to the patient info / test parameters block in all standard templates.

---

## ADDITIONAL IMPLEMENTATION NOTES

- Use QThread for the folder watcher — never block the main UI thread
- Generate thumbnails for the gallery picker asynchronously using QRunnable + QThreadPool
- The snip zone test preview window should show actual pixel dimensions of the output image to help with DPI calibration
- On first launch (no settings.json), show a setup wizard that prompts for all folder paths and creates the app_data directory structure
- Include a simple About dialog: app name, version "1.0.0", clinic name
- All dialogs should be properly modal (QDialog.exec())
- Window geometry (size and position) should be saved and restored between sessions
- The main window table should support sorting by column header click
- Include tooltips on all buttons and non-obvious controls
- Keyboard shortcut: Ctrl+O to open an audiogram PDF manually

---

## REFERRING PHYSICIAN SELECTOR

### Overview
An optional field in the report generation dialog that allows the user to select a referring physician from a CSV file exported from their CRM. This field is entirely optional — if no physician is selected, related placeholders are simply left blank in the output document.

### CSV Format
The app expects a CSV with the following column headers (based on the clinic's CRM export format). Include this exact header list in the app's documentation and in a sample file at `/app_data/sample_doctors.csv`:

```
Title,Healthcare provider,Address,Email,Phone #,Fax #,NPI #,Type,Status,Given name,Initial,Surname,Qualifications,Apt/Unit,Street #,Street,City,Province,Postal code,Clinic name
```

Example row:
```
Dr.,"Ableman, Darryl","Foothills Medical Clinic\n203-3387 David Avenue\nCoquitlam BC  Canada\nV3E 0K4",,,,,General,Active,Darryl,,Ableman,ENT,#203,3387,David Avenue,Coquitlam,BC,V3E 0K4,Foothills Medical Clinic
```

Notes on the CSV:
- The "Healthcare provider" column is formatted as "Surname, Given name" — use the individual Given name/Surname columns for display and placeholders
- The Address column may contain embedded newlines — handle with Python's csv module (not string splitting)
- Rows with blank Surname should be skipped silently when loading
- Only rows with Status == "Active" (or blank Status) should be shown; rows with Status == "Inactive" should be filtered out
- The CSV path is configured in Settings Tab 1 — a "Physicians CSV Path" field with Browse button

### UI — Physician Selector Widget

Add this as an optional collapsible section in the report generation dialog, placed after Section 1 (Test Parameters) and before Section 2 (Extracted Data). Label it "Referring Physician (Optional)".

The widget contains:
- A search bar (QLineEdit) at the top with placeholder text "Type to search by name or clinic..."
- A scrollable list below (QListWidget) showing matching physicians
- A "Clear Selection" button
- A small info panel below the list showing the selected physician's details once chosen

**Search behaviour:**
- On dialog open, load all active physicians from the CSV into memory (not the list widget — load lazily)
- The list widget is initially empty with helper text "Start typing to search"
- As the user types (minimum 2 characters), filter the in-memory list and populate the QListWidget with matches
- Search matches against: Surname, Given name, Clinic name — case-insensitive, partial match
- Display each list item as: "Dr. Darryl Ableman, ENT — Foothills Medical Clinic, Coquitlam"
  Format: `{Title} {Given name} {Surname}{, Qualifications if present} — {Clinic name}, {City}`
- Clicking an item in the list selects that physician and shows their details in the info panel
- The info panel shows:
  - Full name and qualifications
  - Clinic name
  - Address (reconstructed from individual fields: Apt/Unit + Street # + Street, City, Province, Postal code)
  - Phone and Fax if present
- The user can also just start typing and press Enter to select the first matching result

**Performance:** With 300+ records, filtering should be near-instant. Load the CSV once on dialog open, store as a list of dicts in memory, filter in Python — no database needed.

### Settings — CSV Configuration
In Settings Tab 1, add:
- "Physicians CSV Path" — file path field + Browse button (filtered to .csv)
- "Reload Physicians" button — reloads the CSV from disk without restarting the app
- A small label showing: "X physicians loaded" after loading

### New Placeholders for Referring Physician

Add these to the placeholder reference and implement in report_builder.py:

- `{{PHYSICIAN_TITLE}}` — e.g. "Dr."
- `{{PHYSICIAN_FULL_NAME}}` — e.g. "Dr. Darryl Ableman"
- `{{PHYSICIAN_GIVEN_NAME}}` — e.g. "Darryl"
- `{{PHYSICIAN_SURNAME}}` — e.g. "Ableman"
- `{{PHYSICIAN_QUALIFICATIONS}}` — e.g. "ENT" or "MD"
- `{{PHYSICIAN_CLINIC}}` — clinic name
- `{{PHYSICIAN_ADDRESS}}` — full reconstructed address as a single string
- `{{PHYSICIAN_CITY}}` — city only
- `{{PHYSICIAN_PHONE}}` — phone number
- `{{PHYSICIAN_FAX}}` — fax number (useful for fax cover sheets)
- `{{PHYSICIAN_EMAIL}}` — email if present
- `{{PHYSICIAN_TYPE}}` — e.g. "General", "Specialist"

All physician placeholders are cleaned up (replaced with empty string) if no physician was selected.

### Job File
Include the selected physician's full data dict in the job JSON file so reports can be fully regenerated with the same physician pre-selected.

### Sample Templates
Update template_standard.docx and template_extended.docx to include a "Referring Physician" line in the patient info block near the top of the report:
`Referring Physician: {{PHYSICIAN_FULL_NAME}}{{, PHYSICIAN_CLINIC}}`
Only include this line if the placeholder is filled — since it's in a table cell, an empty value will just show a blank cell which is acceptable.

---

## DEPLOYMENT NOTES

The app is intended to run on Windows 10/11 with Python 3.11 installed. Include a `setup.bat` script that:
1. Creates a virtual environment: `python -m venv venv`
2. Activates it and installs requirements: `pip install -r requirements.txt`
3. Runs `create_sample_templates.py` to generate the template files
4. Launches the app: `python main.py`

Also include a `run.bat` that simply activates the venv and runs main.py for day-to-day use.
