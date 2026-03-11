# PDF Extractor Manual

## Overview

The PDF extractor (`core/pdf_extractor.py`) reads audiogram PDFs produced by the clinic's audiometry software and extracts structured data: patient info, Word Recognition (WR) scores, Speech Reception Threshold (SRT) / Most Comfortable Level (MCL) / Uncomfortable Loudness Level (UCL) values with masking levels, and QuickSIN results.

It uses **text-based label searching** — it never relies on fixed pixel coordinates. This makes it resilient to layout changes like row height adjustments or repositioned tables.

---

## How It Works

### 1. Text Extraction

The extractor uses pymupdf (fitz) to pull the full text layer from every page of the PDF, concatenates it, then splits into a clean list of non-empty, stripped lines.

### 2. Cell-Per-Line Format

**Key insight:** pymupdf extracts each table cell as its own separate line, not as multi-column rows. A single logical table row like:

| Ear | Test | Intensity | Masking |
|-----|------|-----------|---------|
| Right | MCL | 105 | 75 |

appears in the extracted text as **four separate lines**:

```
Right
MCL
105
75
```

All parsing logic works with this sequential format.

### 3. Section Boundary Detection

The PDF contains distinct sections, each identified by a header line:

| Section | Header Pattern | End Boundary |
|---------|---------------|--------------|
| WR | `"WR"` or `"WR    AC PTA Right: ..."` | Start of SRT section |
| SRT | `"SRT"` or `"SRT    AC PTA Right: ..."` | `"QuickSIN Results"` |
| QuickSIN | `"QuickSIN Results"` | `"AUD YYYY-MM-DD"` line |

When a table has no data, the header appears with just column labels and no data lines between it and the next section.

### 4. Column Header Skipping

Between each section header and its data, there are column header lines like `"Transducer"`, `"WR"`, `"Intensity"`, `"Masking"`, `"Score"`, etc. The extractor skips past these using known sets of header values before reading data.

### 5. Positional Sequential Reading

Within each section's data range, the extractor reads values **in column order** after identifying the row start. This is critical because it correctly separates intensity from masking from score.

**WR table** — after finding an ear label:
1. Read WR-list (`WR1`, `WR2`)
2. Collect all remaining data values until next ear label
3. Assign by count: 2 values = [intensity, score], 3 values = [intensity, masking, score]

**SRT table** — after finding an ear label:
1. Read test type (`HL`, `MCL`, `UCL`)
2. Read next value = intensity
3. Read next value = masking

The SRT table **always** outputs a masking cell (`--` when empty), so every row has exactly: ear, test_type, intensity, masking. The WR table **omits** the masking cell when empty, so rows have either 2 or 3 values after the WR-list.

---

## What It Extracts

### Patient Info

| Field | How Found | Notes |
|-------|-----------|-------|
| First name | Line starting with `"First name"` | Remainder of line is the value |
| Last name | Line starting with `"Last name"` | Remainder of line is the value |
| Date of birth | Line starting with `"Birth date"` | `"0001-01-01"` flagged as missing |
| Test date | Line matching `"AUD YYYY-MM-DD"` | Date extracted from this line |

### WR Scores

A list of dictionaries, one per test row:

```
{
    "ear": "Right" | "Left" | "Left + right",
    "list": "WR1" | "WR2" | ...,
    "intensity": "50" | "110" | "-- | --" | ...,
    "masking": "60" | null,
    "score": "96" | "4" | "31" | ...
}
```

Typical configurations:
- **2 rows:** Right + Left (most common)
- **3 rows:** Right + Left + binaural ("Left + right")
- **0 rows:** No WR testing performed

### SRT / MCL / UCL

Intensity and masking fields for each ear side (right, left, binaural):

| Field | Key | Masking Key |
|-------|-----|-------------|
| SRT Right | `srt_right_hl` | `srt_right_hl_masking` |
| SRT Left | `srt_left_hl` | `srt_left_hl_masking` |
| MCL Right | `mcl_right` | `mcl_right_masking` |
| MCL Left | `mcl_left` | `mcl_left_masking` |
| UCL Right | `ucl_right` | `ucl_right_masking` |
| UCL Left | `ucl_left` | `ucl_left_masking` |
| SRT Binaural | `srt_binaural_hl` | `srt_binaural_hl_masking` |
| MCL Binaural | `mcl_binaural` | `mcl_binaural_masking` |
| UCL Binaural | `ucl_binaural` | `ucl_binaural_masking` |

Each intensity is a dB string (e.g., `"50"`) or `None` if not tested. Each masking value is `"--"` (no masking applied), a dB string (e.g., `"75"`), a negative number (e.g., `"-10"`), or `None`.

Typical configurations:
- **4 rows:** SRT + MCL for each ear (most common)
- **6 rows:** SRT + MCL + UCL for each ear
- **2 rows:** MCL only (rare, e.g. Vincent2 sample)
- **0 rows:** No speech testing
- Binaural rows (`Left + right`) may also appear

### QuickSIN

A list of dictionaries:

```
{
    "session": "2026-03-06 9:49 AM",
    "ear": "Binaural" | "Right" | "Left" | "Binaural HF" | "Right HF" | "Left HF",
    "snr": "3.5 dB (1 Track)",
    "snr_aided": "-"
}
```

Typical configurations:
- **1 row:** Binaural (most common)
- **2-3 rows:** Multiple ears or repeat tests
- **0 rows:** No QuickSIN performed

---

## Handling Variable Data

### Empty Tables

When a test wasn't performed, the PDF still shows the section header and column labels, but no data rows appear between the header and the next section. The extractor handles this gracefully — it returns an empty list for WR/QuickSIN, and `None` for all SRT/MCL/UCL fields.

### Extra UCL Rows

The SRT table in the PDF grows when more tests are performed. The audiometry software adjusts row heights dynamically — when only SRT+MCL are present (4 rows), the last row is taller to fill the table space. When UCL rows are added (6 rows), all rows become a normal height.

**This does not affect extraction** because the extractor reads text, not pixel coordinates. It simply reads more sequential lines (ear, test type, intensity, masking) within the SRT section boundaries. The test type token (`"HL"`, `"MCL"`, `"UCL"`) determines which field each row maps to.

### Binaural SRT/MCL/UCL

The audiometry software uses `"Left + right"` as the ear label for binaural testing in both the WR and SRT tables. The extractor maps this to `"binaural"` in the result keys (e.g., `ucl_binaural`, `ucl_binaural_masking`).

### Masking Values

Masking behaves differently in the two tables:

- **SRT table**: The masking cell is **always present** in the text — it shows `"--"` when no masking was applied, or a number (possibly negative) when masking was used.
- **WR table**: The masking cell is **omitted** from the text when empty. When masking was applied, an extra numeric value appears between intensity and score.

The extractor handles both behaviors:
- SRT: reads exactly 2 values after test_type (intensity, masking)
- WR: counts values after WR-list (2 = intensity+score, 3 = intensity+masking+score)

### Multiple QuickSIN Rows

Each QuickSIN row starts with a date-time line (e.g., `"2026-03-06 9:49 AM"`). The extractor reads as many rows as exist between the `"QuickSIN Results"` header and the `"AUD"` date line at the bottom of the PDF.

---

## Known Quirks

### 1. Placeholder DOB (`0001-01-01`)

The audiometry software writes `"0001-01-01"` when no date of birth was entered for the patient. The extractor detects this and sets `dob_missing = True`. The GUI tool highlights this in orange.

### 2. Dash Intensity Values

Some rows show `"--"` or `"-- | --"` as the intensity instead of a number. This is a real value from the audiometry software — possibly when the binaural test uses the same level as the monaural tests, or when the software can't represent 3-digit numbers in that field. The extractor stores these as-is. The GUI tool highlights them in orange for review.

### 3. Negative Masking Values

Masking values like `"-10"` can appear in the data. These are real values from the audiometry software and are stored as-is.

### 4. Test Date on Separate Line

The test date appears as `"AUD 2026-03-05"` on one line and `"Test Date"` on a separate line. The extractor matches the `"AUD YYYY-MM-DD"` pattern directly, ignoring the `"Test Date"` label line.

### 5. Column Header Variations

When data is present, column headers may include pipe-separated labels like `"Aided | Binau ISF440 list"`. When no data is present, these appear as separate lines: `"Aided"`, `"ISF440 list"`. Both variations are handled by the header-skipping logic.

### 6. WR Section Header Variation

- With data: `"WR    AC PTA Right: -   AC PTA Left: -"`
- Without data: `"WR"`

Same pattern applies to SRT headers. The extractor accepts both forms.

### 7. WR Masking Omission

The WR table omits the masking cell entirely when no masking was applied (unlike SRT which always shows `"--"`). The extractor detects this by counting values: 2 values = no masking, 3 values = masking present.

---

## Output Format

The `extract_all()` method always returns a dictionary with every key present:

```python
{
    "first_name": str | None,
    "last_name": str | None,
    "dob": str | None,
    "dob_missing": bool,
    "test_date": str | None,

    "wr_scores": [{"ear": str, "list": str|None, "intensity": str|None,
                    "masking": str|None, "score": str|None}],

    # Per-ear SRT/MCL/UCL with masking
    "srt_right_hl": str | None,         "srt_right_hl_masking": str | None,
    "srt_left_hl": str | None,          "srt_left_hl_masking": str | None,
    "mcl_right": str | None,            "mcl_right_masking": str | None,
    "mcl_left": str | None,             "mcl_left_masking": str | None,
    "ucl_right": str | None,            "ucl_right_masking": str | None,
    "ucl_left": str | None,             "ucl_left_masking": str | None,

    # Binaural SRT/MCL/UCL with masking
    "srt_binaural_hl": str | None,      "srt_binaural_hl_masking": str | None,
    "mcl_binaural": str | None,         "mcl_binaural_masking": str | None,
    "ucl_binaural": str | None,         "ucl_binaural_masking": str | None,

    "quicksin_scores": [{"session": str, "ear": str, "snr": str, "snr_aided": str}],
    "extraction_warnings": [str],
}
```

Missing values are `None` (for single fields) or empty lists (for WR/QuickSIN). Masking values are `"--"` when no masking was applied, a numeric string when masking was used, or `None` when the test wasn't performed at all. The extractor never raises exceptions — all errors are captured in `extraction_warnings`.

---

## Adding Support for New Fields

1. **Identify the label text** that appears in the PDF near the target value
2. **Determine section boundaries** — what appears before and after the new data
3. **Add the new field** to the result dict in `extract_all()` with a `None` or empty default
4. **Create or extend** an extraction method:
   - Find the section start line using `_find_line()` or `_find_line_startswith()`
   - Find the end boundary
   - Skip column headers
   - Parse data values positionally (read in column order, don't scan by type)
5. **Add a warning** if the field couldn't be found
6. **Update the GUI test tool** (`test_extractor_gui.py`) to display the new field
