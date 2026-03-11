"""
Quick CLI tool to test PDF extraction on a real file.

Usage:
    python test_extractor.py path/to/audiogram.pdf
"""

import json
import sys
import io
from pathlib import Path

# Fix Unicode output on Windows console (avoids cp1252 encoding errors).
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# Ensure project root is on the path.
_PROJECT_ROOT = Path(__file__).resolve().parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.pdf_extractor import PDFExtractor


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python test_extractor.py <path-to-pdf>")
        sys.exit(1)

    pdf_path = sys.argv[1]
    if not Path(pdf_path).exists():
        print(f"ERROR: File not found: {pdf_path}")
        sys.exit(1)

    print(f"Extracting from: {pdf_path}")
    print("=" * 60)

    extractor = PDFExtractor(pdf_path)

    # Show raw line count for sanity check.
    print(f"Raw text: {len(extractor.raw_text)} chars, {len(extractor.lines)} lines")
    print()

    result = extractor.extract_all()

    # ── Patient info ──────────────────────────────────────────────────
    print("PATIENT INFO")
    print("-" * 40)
    print(f"  First name : {result['first_name']}")
    print(f"  Last name  : {result['last_name']}")
    print(f"  DOB        : {result['dob']}", end="")
    if result["dob_missing"]:
        print("  ⚠ MISSING / PLACEHOLDER")
    else:
        print()
    print(f"  Test date  : {result['test_date']}")
    print()

    # ── WR scores ─────────────────────────────────────────────────────
    print("WR SCORES")
    print("-" * 40)
    if result["wr_scores"]:
        print(f"  {'Ear':<16} {'List':<6} {'Intensity':<10} {'Masking':<10} {'Score'}")
        for row in result["wr_scores"]:
            mask = row.get('masking') or ''
            print(
                f"  {row['ear']:<16} {row['list']:<6} "
                f"{str(row['intensity']):<10} {mask:<10} {row['score']}"
            )
    else:
        print("  (none found)")
    print()

    # ── SRT / MCL / UCL ──────────────────────────────────────────────
    def _fmt(val, mask):
        """Format an intensity value with masking annotation."""
        v = str(val or '—')
        if mask and mask != '--':
            return f"{v} (m:{mask})"
        return v

    print("SRT / MCL / UCL")
    print("-" * 40)
    has_binaural = any(
        result.get(f"{p}_binaural{s}") is not None
        for p in ("srt", "mcl", "ucl")
        for s in ("_hl", "")
    )
    header = f"  {'':8} {'Right':>14}  {'Left':>14}"
    if has_binaural:
        header += f"  {'Binaural':>14}"
    print(header)
    for label, prefix in [("SRT (HL)", "srt"), ("MCL", "mcl"), ("UCL", "ucl")]:
        if prefix == "srt":
            r_val, r_mask = result.get('srt_right_hl'), result.get('srt_right_hl_masking')
            l_val, l_mask = result.get('srt_left_hl'), result.get('srt_left_hl_masking')
            b_val, b_mask = result.get('srt_binaural_hl'), result.get('srt_binaural_hl_masking')
        else:
            r_val, r_mask = result.get(f'{prefix}_right'), result.get(f'{prefix}_right_masking')
            l_val, l_mask = result.get(f'{prefix}_left'), result.get(f'{prefix}_left_masking')
            b_val, b_mask = result.get(f'{prefix}_binaural'), result.get(f'{prefix}_binaural_masking')
        line = f"  {label:8} {_fmt(r_val, r_mask):>14}  {_fmt(l_val, l_mask):>14}"
        if has_binaural:
            line += f"  {_fmt(b_val, b_mask):>14}"
        print(line)
    print()

    # ── QuickSIN ─────────────────────────────────────────────────────
    print("QUICKSIN")
    print("-" * 40)
    if result["quicksin_scores"]:
        for row in result["quicksin_scores"]:
            print(f"  {row['session']}  |  {row['ear']:<14} "
                  f"|  SNR: {row['snr']:<22} |  Aided: {row['snr_aided']}")
    else:
        print("  (none found)")
    print()

    # ── Warnings ─────────────────────────────────────────────────────
    warnings = result["extraction_warnings"]
    if warnings:
        print("EXTRACTION WARNINGS")
        print("-" * 40)
        for w in warnings:
            print(f"  ⚠  {w}")
    else:
        print("✓ No extraction warnings.")
    print()

    # ── Full JSON dump ───────────────────────────────────────────────
    print("FULL JSON OUTPUT")
    print("=" * 60)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
