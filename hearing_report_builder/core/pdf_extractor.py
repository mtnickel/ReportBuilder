"""
PDFExtractor — text-search-based data extraction from audiogram PDFs.

Uses pymupdf (fitz) to extract the full text layer from an audiogram PDF.
All extraction is label-search-based: locate known label text and read the
adjacent value.  Never relies on fixed PDF coordinates for data fields.

IMPORTANT: pymupdf extracts PDF table cells as one value per line, not as
multi-column rows.  All parsing logic uses **positional sequential reading**
— after identifying a row-starting field (ear label), it reads the next N
values in column order rather than scanning by type.

Never raises to the caller — every public method catches all exceptions and
returns None / empty values with warnings in ``extraction_warnings``.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Column header lines that appear between the section header and data rows.
# Used to skip past them when scanning for data values.
_WR_COLUMN_HEADERS = {
    "Transducer", "WR", "Intensity", "Masking", "Score",
    "Aided", "ISF440 list", "Aided | Binau ISF440 list",
    "Binau", "ISF440",
}

_SRT_COLUMN_HEADERS = {
    "Transducer", "Test type", "Intensity", "Masking",
    "Aided", "ISF440 list", "Aided | Bina ISF440 list",
    "Bina", "ISF440",
}

_QUICKSIN_COLUMN_HEADERS = {"Session", "Ear", "SNR", "SNR (Aided)"}

# Ear labels recognised in WR and SRT data rows.
_EAR_VALUES = {"Right", "Left", "Left + right", "Insert Right", "Insert Left"}

# Test types in SRT table.
_SRT_TEST_TYPES = {"HL", "MCL", "UCL"}

# Ear labels for QuickSIN (longer patterns first so "Binaural HF" matches
# before plain "Binaural").
_QUICKSIN_EAR_PATTERNS = [
    "Binaural HF", "Right HF", "Left HF",
    "Binaural", "Right", "Left",
]

# Regex for a date-time string that starts a QuickSIN data row.
_SESSION_DATE_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}\s+\d{1,2}:\d{2}(?:\s*[AP]M?)?$"
)

# Regex: matches a "data value" — a number (possibly negative), a dash
# pattern like "--" or "-- | --", or any non-label token that appears in
# table data cells.
_IS_NUMERIC_RE = re.compile(r"^-?\d+$")
_IS_DASH_RE = re.compile(r"^[-| ]+$")


def _is_data_value(val: str) -> bool:
    """Return True if *val* looks like a table data value (number or dashes)."""
    return bool(_IS_NUMERIC_RE.match(val) or _IS_DASH_RE.match(val))


def _ear_side(label: str) -> str:
    """Map an ear label to 'right', 'left', or 'binaural'."""
    if "Right" in label and "Left" not in label:
        return "right"
    if "Left" in label and "Right" not in label and "+" not in label:
        return "left"
    return "binaural"


class PDFExtractor:
    """Extract patient data, speech scores and QuickSIN from an audiogram PDF.

    Parameters
    ----------
    pdf_path : str
        Filesystem path to the source audiogram PDF.
    """

    def __init__(self, pdf_path: str) -> None:
        self.pdf_path = Path(pdf_path)
        self.raw_text: str = ""
        self.lines: list[str] = []
        self._warnings: list[str] = []

        try:
            import fitz  # pymupdf

            doc = fitz.open(str(self.pdf_path))
            pages_text: list[str] = []
            for page_num in range(len(doc)):
                pages_text.append(doc[page_num].get_text())
            doc.close()
            self.raw_text = "\n".join(pages_text)
        except Exception as exc:
            logger.error("Could not open PDF %s: %s", self.pdf_path, exc)
            self._warnings.append(f"Could not open PDF: {exc}")
            self.raw_text = ""

        # Build a cleaned line list (stripped, empties removed).
        self.lines = [
            ln.strip() for ln in self.raw_text.split("\n") if ln.strip()
        ]

    # ── public API ────────────────────────────────────────────────────────

    def extract_all(self) -> dict:
        """Run every extractor and return a unified result dict.

        The dict always contains every key — missing values are ``None`` or
        empty lists.  ``extraction_warnings`` lists human-readable strings
        for any fields that could not be found.
        """
        result: dict[str, Any] = {
            "first_name": None,
            "last_name": None,
            "dob": None,
            "dob_missing": True,
            "test_date": None,
            # WR scores (list of dicts)
            "wr_scores": [],
            # SRT / MCL / UCL — per ear
            "srt_right_hl": None,
            "srt_right_hl_masking": None,
            "srt_left_hl": None,
            "srt_left_hl_masking": None,
            "mcl_right": None,
            "mcl_right_masking": None,
            "mcl_left": None,
            "mcl_left_masking": None,
            "ucl_right": None,
            "ucl_right_masking": None,
            "ucl_left": None,
            "ucl_left_masking": None,
            # SRT / MCL / UCL — binaural
            "srt_binaural_hl": None,
            "srt_binaural_hl_masking": None,
            "mcl_binaural": None,
            "mcl_binaural_masking": None,
            "ucl_binaural": None,
            "ucl_binaural_masking": None,
            # QuickSIN
            "quicksin_scores": [],
            "extraction_warnings": [],
        }

        if not self.raw_text:
            result["extraction_warnings"] = list(self._warnings) or [
                "No text could be extracted from the PDF.",
            ]
            return result

        # Patient info
        try:
            result.update(self.extract_patient_info())
        except Exception as exc:
            logger.warning("Patient-info extraction failed: %s", exc)
            self._warnings.append(f"Patient info extraction failed: {exc}")

        # WR scores
        try:
            result["wr_scores"] = self.extract_wr_scores()
        except Exception as exc:
            logger.warning("WR extraction failed: %s", exc)
            self._warnings.append(f"WR score extraction failed: {exc}")

        # SRT / MCL / UCL
        try:
            result.update(self.extract_srt_data())
        except Exception as exc:
            logger.warning("SRT extraction failed: %s", exc)
            self._warnings.append(f"SRT extraction failed: {exc}")

        # QuickSIN
        try:
            result["quicksin_scores"] = self.extract_quicksin()
        except Exception as exc:
            logger.warning("QuickSIN extraction failed: %s", exc)
            self._warnings.append(f"QuickSIN extraction failed: {exc}")

        result["extraction_warnings"] = list(self._warnings)
        return result

    # ── helpers ───────────────────────────────────────────────────────────

    def _find_line(self, text: str, start: int = 0) -> int | None:
        """Return the index of the first line containing *text*, or None."""
        for i in range(start, len(self.lines)):
            if text in self.lines[i]:
                return i
        return None

    def _find_line_startswith(self, prefix: str, start: int = 0) -> int | None:
        """Return the index of the first line starting with *prefix*, or None."""
        for i in range(start, len(self.lines)):
            if self.lines[i].startswith(prefix):
                return i
        return None

    def _is_section_boundary(self, val: str, next_section: str) -> bool:
        """Check if *val* is a section header for the next section."""
        if next_section == "SRT":
            return val == "SRT" or (val.startswith("SRT ") and "AC PTA" in val)
        if next_section == "QuickSIN":
            return "QuickSIN" in val
        return False

    # ── patient info ──────────────────────────────────────────────────────

    def extract_patient_info(self) -> dict:
        """Return first name, last name, DOB, DOB-missing flag, test date."""
        info: dict[str, Any] = {
            "first_name": None,
            "last_name": None,
            "dob": None,
            "dob_missing": True,
            "test_date": None,
        }

        for i, line in enumerate(self.lines):
            # ── First name ────────────────────────────────────────────
            if line.startswith("First name") and info["first_name"] is None:
                value = line[len("First name"):].strip()
                if value:
                    info["first_name"] = value
                else:
                    self._warnings.append(
                        "First name label found but value is empty."
                    )

            # ── Last name ─────────────────────────────────────────────
            elif line.startswith("Last name") and info["last_name"] is None:
                value = line[len("Last name"):].strip()
                if value:
                    info["last_name"] = value
                else:
                    self._warnings.append(
                        "Last name label found but value is empty."
                    )

            # ── Birth date ────────────────────────────────────────────
            elif line.startswith("Birth date") and info["dob"] is None:
                value = line[len("Birth date"):].strip()
                if value:
                    info["dob"] = value
                    info["dob_missing"] = (value == "0001-01-01")
                else:
                    self._warnings.append(
                        "Birth date label found but value is empty."
                    )
                    info["dob_missing"] = True

            # ── Test Date ─────────────────────────────────────────────
            # In real PDFs, "AUD 2026-03-05" appears on its own line,
            # with "Test Date" on a separate line nearby.
            elif re.match(r"^AUD\s+\d{4}-\d{2}-\d{2}$", line) and info["test_date"] is None:
                m = re.search(r"(\d{4}-\d{2}-\d{2})", line)
                if m:
                    info["test_date"] = m.group(1)

        # Warn for anything still missing.
        if info["first_name"] is None:
            self._warnings.append("Could not detect First name.")
        if info["last_name"] is None:
            self._warnings.append("Could not detect Last name.")
        if info["dob"] is None:
            self._warnings.append("Could not detect Birth date.")
        if info["test_date"] is None:
            self._warnings.append("Could not detect Test Date.")

        return info

    # ── WR scores ─────────────────────────────────────────────────────────

    def extract_wr_scores(self) -> list[dict]:
        """Extract Word Recognition rows from the WR table.

        Uses positional sequential reading.  Column order after ear + WR-list:
            Intensity → [Masking] → Score

        Masking is **omitted** when empty (no line in text), so:
          - 2 values after WR-list → [intensity, score]
          - 3 values after WR-list → [intensity, masking, score]

        Returns a (possibly empty) list of
        ``{"ear", "list", "intensity", "masking", "score"}`` dicts.
        """
        scores: list[dict] = []

        # 1. Find the WR section header.
        wr_start: int | None = None
        for i, line in enumerate(self.lines):
            if line == "WR" or line.startswith("WR "):
                if line == "WR" or "AC PTA" in line:
                    wr_start = i
                    break

        if wr_start is None:
            self._warnings.append("WR section not found.")
            return scores

        # 2. Find the SRT section (end boundary).
        srt_start: int | None = None
        for i in range(wr_start + 1, len(self.lines)):
            line = self.lines[i]
            if line == "SRT" or line.startswith("SRT "):
                if line == "SRT" or "AC PTA" in line:
                    srt_start = i
                    break
        if srt_start is None:
            srt_start = len(self.lines)

        # 3. Skip column headers.
        data_start = wr_start + 1
        while data_start < srt_start:
            line = self.lines[data_start]
            if line in _WR_COLUMN_HEADERS or "ISF440" in line or "Aided" in line:
                data_start += 1
            else:
                break

        # 4. Parse rows using positional sequential reading.
        i = data_start
        while i < srt_start:
            line = self.lines[i]

            if line in _EAR_VALUES:
                ear = line
                i += 1

                # Read WR-list (e.g. "WR1")
                wr_list: str | None = None
                if i < srt_start and re.match(r"^WR\d$", self.lines[i]):
                    wr_list = self.lines[i]
                    i += 1

                # Collect all data values until next ear or section boundary.
                values: list[str] = []
                while i < srt_start:
                    val = self.lines[i]
                    if val in _EAR_VALUES:
                        break
                    if self._is_section_boundary(val, "SRT"):
                        break
                    if _is_data_value(val):
                        values.append(val)
                    i += 1

                # Assign by count:
                #   2 values → [intensity, score]
                #   3 values → [intensity, masking, score]
                row: dict[str, str | None] = {
                    "ear": ear,
                    "list": wr_list,
                    "intensity": None,
                    "masking": None,
                    "score": None,
                }
                if len(values) == 2:
                    row["intensity"] = values[0]
                    row["score"] = values[1]
                elif len(values) >= 3:
                    row["intensity"] = values[0]
                    row["masking"] = values[1]
                    row["score"] = values[2]
                elif len(values) == 1:
                    row["intensity"] = values[0]

                scores.append(row)
            else:
                i += 1

        return scores

    # ── SRT / MCL / UCL ──────────────────────────────────────────────────

    def extract_srt_data(self) -> dict:
        """Extract SRT (HL), MCL, and UCL intensities and masking per ear.

        Uses positional sequential reading.  Column order after ear:
            Test type → Intensity → Masking

        SRT **always** outputs a masking value (``'--'`` when empty), so
        each row has exactly 3 values: ear, test_type, intensity, masking.

        Returns a dict with intensity and masking fields for right, left,
        and binaural ears.
        """
        result: dict[str, str | None] = {
            "srt_right_hl": None,
            "srt_right_hl_masking": None,
            "srt_left_hl": None,
            "srt_left_hl_masking": None,
            "mcl_right": None,
            "mcl_right_masking": None,
            "mcl_left": None,
            "mcl_left_masking": None,
            "ucl_right": None,
            "ucl_right_masking": None,
            "ucl_left": None,
            "ucl_left_masking": None,
            "srt_binaural_hl": None,
            "srt_binaural_hl_masking": None,
            "mcl_binaural": None,
            "mcl_binaural_masking": None,
            "ucl_binaural": None,
            "ucl_binaural_masking": None,
        }

        # 1. Find the SRT section header.
        srt_start: int | None = None
        for i, line in enumerate(self.lines):
            if line == "SRT" or line.startswith("SRT "):
                if line == "SRT" or "AC PTA" in line:
                    srt_start = i
                    break

        if srt_start is None:
            self._warnings.append("SRT section not found.")
            return result

        # 2. Find the QuickSIN section (end boundary).
        qsin_start: int | None = self._find_line("QuickSIN Results", srt_start + 1)
        if qsin_start is None:
            qsin_start = len(self.lines)

        # 3. Skip column headers.
        data_start = srt_start + 1
        while data_start < qsin_start:
            line = self.lines[data_start]
            if line in _SRT_COLUMN_HEADERS or "ISF440" in line or "Aided" in line:
                data_start += 1
            else:
                break

        # 4. Parse rows using positional sequential reading.
        #    Each row: ear_label → test_type → intensity → masking
        i = data_start
        while i < qsin_start:
            line = self.lines[i]

            if line in _EAR_VALUES:
                ear_label = line
                side = _ear_side(ear_label)
                i += 1

                # Read test_type (next line should be HL, MCL, or UCL).
                test_type: str | None = None
                if i < qsin_start and self.lines[i] in _SRT_TEST_TYPES:
                    test_type = self.lines[i]
                    i += 1

                if test_type is None:
                    # Not a valid data row — skip.
                    continue

                # Read intensity (next value — number or dash pattern).
                intensity: str | None = None
                if i < qsin_start and _is_data_value(self.lines[i]):
                    intensity = self.lines[i]
                    i += 1

                # Read masking (next value — number, negative number, or '--').
                masking: str | None = None
                if i < qsin_start and _is_data_value(self.lines[i]):
                    masking = self.lines[i]
                    i += 1

                # Store results.
                if test_type == "HL":
                    result[f"srt_{side}_hl"] = intensity
                    result[f"srt_{side}_hl_masking"] = masking
                elif test_type == "MCL":
                    result[f"mcl_{side}"] = intensity
                    result[f"mcl_{side}_masking"] = masking
                elif test_type == "UCL":
                    result[f"ucl_{side}"] = intensity
                    result[f"ucl_{side}_masking"] = masking
            else:
                i += 1

        return result

    # ── QuickSIN ──────────────────────────────────────────────────────────

    def extract_quicksin(self) -> list[dict]:
        """Extract QuickSIN result rows.

        pymupdf outputs each cell on its own line, so a row looks like:
            '2026-03-06 9:49 AM'     ← session date/time
            'Binaural'               ← ear
            '3.5 dB (1 Track)'       ← SNR
            '-'                      ← SNR (Aided)

        Returns a (possibly empty) list of
        ``{"session", "ear", "snr", "snr_aided"}`` dicts.
        """
        scores: list[dict] = []

        # 1. Find the "QuickSIN Results" heading.
        start_idx = self._find_line("QuickSIN Results")
        if start_idx is None:
            return scores

        # 2. Find end boundary — the "AUD" test-date line or end of lines.
        end_idx = len(self.lines)
        for i in range(start_idx + 1, len(self.lines)):
            if self.lines[i].startswith("AUD "):
                end_idx = i
                break

        # 3. Skip column headers.
        data_start = start_idx + 1
        while data_start < end_idx:
            if self.lines[data_start] in _QUICKSIN_COLUMN_HEADERS:
                data_start += 1
            else:
                break

        # 4. Parse data rows.  Each row starts with a session date line.
        i = data_start
        while i < end_idx:
            line = self.lines[i]

            if _SESSION_DATE_RE.match(line):
                session = line
                ear: str | None = None
                snr: str = ""
                snr_aided: str = ""

                # Next line should be the ear label.
                if i + 1 < end_idx:
                    ear_line = self.lines[i + 1]
                    for pattern in _QUICKSIN_EAR_PATTERNS:
                        if ear_line == pattern:
                            ear = pattern
                            break

                if ear is None:
                    self._warnings.append(
                        f"QuickSIN: could not identify ear after session {line!r}"
                    )
                    i += 1
                    continue

                # SNR value (line after ear).
                if i + 2 < end_idx:
                    snr = self.lines[i + 2]

                # SNR Aided (line after SNR).
                if i + 3 < end_idx:
                    snr_aided_candidate = self.lines[i + 3]
                    # Make sure it's not the next session date or end marker.
                    if not _SESSION_DATE_RE.match(snr_aided_candidate) and \
                       not snr_aided_candidate.startswith("AUD "):
                        snr_aided = snr_aided_candidate

                scores.append({
                    "session": session,
                    "ear": ear,
                    "snr": snr,
                    "snr_aided": snr_aided,
                })

                # Advance past this row (session + ear + snr + snr_aided).
                i += 4 if snr_aided else 3
            else:
                i += 1

        return scores
