"""
PDFSnapper — render a rectangular region of a PDF page as a PNG image.

Uses pymupdf (fitz) for all rendering.  Coordinates are in PDF points
(72 points per inch).  The output resolution is controlled by the *dpi*
parameter.
"""

from __future__ import annotations

import logging
from pathlib import Path

import fitz  # pymupdf

logger = logging.getLogger(__name__)


def snip_zone(
    pdf_path: str,
    page: int,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    dpi: int = 200,
) -> bytes:
    """Render a rectangular clip of *pdf_path* page *page* as PNG bytes.

    Parameters
    ----------
    pdf_path : str
        Path to the source PDF.
    page : int
        0-indexed page number.
    x0, y0 : float
        Top-left corner of the clip rectangle (PDF points).
    x1, y1 : float
        Bottom-right corner of the clip rectangle (PDF points).
    dpi : int
        Output resolution (default 200).

    Returns
    -------
    bytes
        PNG image data, or empty bytes on error.
    """
    try:
        doc = fitz.open(str(pdf_path))
        if page < 0 or page >= len(doc):
            logger.error("Page %d out of range (PDF has %d pages)", page, len(doc))
            doc.close()
            return b""
        page_obj = doc[page]
        rect = fitz.Rect(x0, y0, x1, y1)
        mat = fitz.Matrix(dpi / 72, dpi / 72)
        pix = page_obj.get_pixmap(matrix=mat, clip=rect)
        png_bytes = pix.tobytes("png")
        doc.close()
        return png_bytes
    except Exception as exc:
        logger.error("snip_zone failed for %s: %s", pdf_path, exc)
        return b""


def render_page(pdf_path: str, page: int, dpi: int = 72) -> bytes:
    """Render an entire PDF page as PNG bytes at the given DPI.

    Useful for generating preview thumbnails.
    """
    try:
        doc = fitz.open(str(pdf_path))
        if page < 0 or page >= len(doc):
            doc.close()
            return b""
        page_obj = doc[page]
        mat = fitz.Matrix(dpi / 72, dpi / 72)
        pix = page_obj.get_pixmap(matrix=mat)
        png_bytes = pix.tobytes("png")
        doc.close()
        return png_bytes
    except Exception as exc:
        logger.error("render_page failed for %s: %s", pdf_path, exc)
        return b""


def get_page_count(pdf_path: str) -> int:
    """Return the number of pages in *pdf_path*, or 0 on error."""
    try:
        doc = fitz.open(str(pdf_path))
        count = len(doc)
        doc.close()
        return count
    except Exception:
        return 0


def get_page_size(pdf_path: str, page: int = 0) -> tuple[float, float]:
    """Return (width, height) of *page* in PDF points, or (0, 0) on error."""
    try:
        doc = fitz.open(str(pdf_path))
        if page < 0 or page >= len(doc):
            doc.close()
            return (0.0, 0.0)
        rect = doc[page].rect
        doc.close()
        return (rect.width, rect.height)
    except Exception:
        return (0.0, 0.0)
