"""
Interactive Extractor Test Tool — GUI for testing and debugging PDF data
extraction from audiogram PDFs.

Features:
  - Load any audiogram PDF and browse pages
  - Run extraction and view all extracted data in organized sections
  - View raw extracted text with line numbers for debugging
  - Copy full extraction result as JSON to clipboard
  - Drag-and-drop PDF files

Usage:
    python test_extractor_gui.py
"""

import sys
import json
import time
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QFileDialog,
    QGraphicsView,
    QGraphicsScene,
    QGraphicsPixmapItem,
    QGroupBox,
    QSplitter,
    QStatusBar,
    QMessageBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QScrollArea,
    QHeaderView,
    QAbstractItemView,
)
from PyQt6.QtCore import Qt, QRectF, QUrl
from PyQt6.QtGui import QPixmap, QImage, QPainter, QColor, QFont

from core.pdf_snapper import render_page, get_page_count
from core.pdf_extractor import PDFExtractor


# ---------------------------------------------------------------------------
# Simplified PDF preview (display + zoom only, no rectangle selection)
# ---------------------------------------------------------------------------

class PDFPreviewView(QGraphicsView):
    """QGraphicsView that displays a PDF page with zoom support."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self._pixmap_item: QGraphicsPixmapItem | None = None

    def load_page(self, pdf_path: str, page: int, preview_dpi: int = 100):
        png_bytes = render_page(pdf_path, page, dpi=preview_dpi)
        if not png_bytes:
            return
        img = QImage()
        img.loadFromData(png_bytes)
        pix = QPixmap.fromImage(img)

        self._scene.clear()
        self._pixmap_item = self._scene.addPixmap(pix)
        self.setSceneRect(QRectF(pix.rect().toRectF()))
        self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._pixmap_item:
            self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
            self.scale(factor, factor)
        else:
            super().wheelEvent(event)


# ---------------------------------------------------------------------------
# Helper: create a read-only table with consistent styling
# ---------------------------------------------------------------------------

def _make_table(columns: list[str], stretch: bool = True) -> QTableWidget:
    table = QTableWidget()
    table.setColumnCount(len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(24)
    if stretch:
        table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
    return table


def _gray_item(text: str = "--") -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    item.setForeground(QColor("#999"))
    return item


def _value_item(value: str | None) -> QTableWidgetItem:
    if value is None:
        return _gray_item("--")
    return QTableWidgetItem(value)


def _masking_item(value: str | None) -> QTableWidgetItem:
    """Create a table item for masking — orange highlight when it's a real value."""
    if value is None:
        return _gray_item("--")
    if value == "--":
        return _gray_item("--")
    # Real masking value — highlight in orange
    item = QTableWidgetItem(value)
    item.setForeground(QColor("#E65100"))
    item.setBackground(QColor("#FFF3E0"))
    return item


# ---------------------------------------------------------------------------
# Main Tool Window
# ---------------------------------------------------------------------------

class ExtractorTestTool(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Extractor Test Tool")
        self.resize(1200, 800)
        self.setAcceptDrops(True)

        self._pdf_path: str = ""
        self._page_count: int = 0
        self._extractor: PDFExtractor | None = None
        self._last_result: dict | None = None

        self._build_ui()

    # ── UI construction ──────────────────────────────────────────────────

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(8, 8, 8, 8)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)

        # ── Left panel: PDF preview ──────────────────────────────────
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)

        # File picker row
        file_row = QHBoxLayout()
        self._file_label = QLabel("No PDF loaded")
        self._file_label.setStyleSheet("color: #666;")
        file_row.addWidget(self._file_label, 1)
        btn_open = QPushButton("Open PDF...")
        btn_open.clicked.connect(self._open_pdf)
        file_row.addWidget(btn_open)
        left_layout.addLayout(file_row)

        # Page selector row
        page_row = QHBoxLayout()
        page_row.addWidget(QLabel("Page:"))
        self._page_spin = QSpinBox()
        self._page_spin.setMinimum(0)
        self._page_spin.setMaximum(0)
        self._page_spin.valueChanged.connect(self._on_page_changed)
        page_row.addWidget(self._page_spin)
        self._page_count_label = QLabel("/ 0")
        page_row.addWidget(self._page_count_label)
        page_row.addStretch()
        left_layout.addLayout(page_row)

        # PDF preview
        self._view = PDFPreviewView()
        self._view.setMinimumSize(400, 400)
        left_layout.addWidget(self._view, 1)

        help_label = QLabel(
            "Open a PDF or drag-and-drop one onto this window.  "
            "Ctrl+scroll to zoom."
        )
        help_label.setWordWrap(True)
        help_label.setStyleSheet("color: #888; font-size: 11px; padding: 4px;")
        left_layout.addWidget(help_label)

        splitter.addWidget(left)

        # ── Right panel: results ─────────────────────────────────────
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)

        # Action buttons
        btn_row = QHBoxLayout()
        self._btn_extract = QPushButton("Extract")
        self._btn_extract.setStyleSheet(
            "font-weight: bold; padding: 8px 16px; "
            "background: #4CAF50; color: white;"
        )
        self._btn_extract.clicked.connect(self._run_extraction)
        self._btn_extract.setEnabled(False)
        btn_row.addWidget(self._btn_extract)

        btn_copy = QPushButton("Copy JSON")
        btn_copy.setStyleSheet("padding: 8px 16px;")
        btn_copy.clicked.connect(self._copy_json)
        btn_row.addWidget(btn_copy)
        right_layout.addLayout(btn_row)

        # Tabs
        self._tabs = QTabWidget()
        right_layout.addWidget(self._tabs, 1)

        # -- Tab 0: Extracted Data --
        self._data_tab = QWidget()
        data_scroll = QScrollArea()
        data_scroll.setWidgetResizable(True)
        data_scroll.setWidget(self._data_tab)
        data_layout = QVBoxLayout(self._data_tab)

        # Patient Info
        patient_group = QGroupBox("Patient Info")
        patient_grid = QGridLayout(patient_group)
        patient_grid.addWidget(QLabel("First Name:"), 0, 0)
        self._lbl_first = QLabel("--")
        self._lbl_first.setStyleSheet("font-family: Consolas, monospace;")
        patient_grid.addWidget(self._lbl_first, 0, 1)
        patient_grid.addWidget(QLabel("Last Name:"), 1, 0)
        self._lbl_last = QLabel("--")
        self._lbl_last.setStyleSheet("font-family: Consolas, monospace;")
        patient_grid.addWidget(self._lbl_last, 1, 1)
        patient_grid.addWidget(QLabel("Date of Birth:"), 2, 0)
        self._lbl_dob = QLabel("--")
        self._lbl_dob.setStyleSheet("font-family: Consolas, monospace;")
        patient_grid.addWidget(self._lbl_dob, 2, 1)
        patient_grid.addWidget(QLabel("Test Date:"), 3, 0)
        self._lbl_test_date = QLabel("--")
        self._lbl_test_date.setStyleSheet("font-family: Consolas, monospace;")
        patient_grid.addWidget(self._lbl_test_date, 3, 1)
        patient_grid.setColumnStretch(1, 1)
        data_layout.addWidget(patient_group)

        # WR Scores
        wr_group = QGroupBox("WR Scores")
        wr_layout = QVBoxLayout(wr_group)
        self._wr_table = _make_table(
            ["Ear", "List", "Intensity", "Masking", "Score"]
        )
        self._wr_table.setMaximumHeight(140)
        wr_layout.addWidget(self._wr_table)
        data_layout.addWidget(wr_group)

        # SRT / MCL / UCL
        srt_group = QGroupBox("SRT / MCL / UCL")
        srt_layout = QVBoxLayout(srt_group)
        self._srt_table = _make_table(
            ["Test", "Right", "R Mask", "Left", "L Mask", "Binaural", "B Mask"]
        )
        self._srt_table.setRowCount(3)
        self._srt_table.setMaximumHeight(110)
        for r, label in enumerate(["SRT (HL)", "MCL", "UCL"]):
            self._srt_table.setItem(r, 0, QTableWidgetItem(label))
            for c in range(1, 7):
                self._srt_table.setItem(r, c, _gray_item())
        srt_layout.addWidget(self._srt_table)
        data_layout.addWidget(srt_group)

        # QuickSIN
        qsin_group = QGroupBox("QuickSIN")
        qsin_layout = QVBoxLayout(qsin_group)
        self._qsin_table = _make_table(
            ["Session", "Ear", "SNR", "SNR (Aided)"]
        )
        self._qsin_table.setMaximumHeight(140)
        qsin_layout.addWidget(self._qsin_table)
        data_layout.addWidget(qsin_group)

        # Warnings
        self._warn_group = QGroupBox("Warnings")
        self._warn_group.setStyleSheet(
            "QGroupBox { background-color: #FFF8E1; "
            "border: 1px solid #FFB74D; border-radius: 4px; }"
        )
        warn_layout = QVBoxLayout(self._warn_group)
        self._warn_text = QTextEdit()
        self._warn_text.setReadOnly(True)
        self._warn_text.setMaximumHeight(100)
        warn_layout.addWidget(self._warn_text)
        self._warn_group.setVisible(False)
        data_layout.addWidget(self._warn_group)

        data_layout.addStretch()
        self._tabs.addTab(data_scroll, "Extracted Data")

        # -- Tab 1: Raw Text --
        self._raw_text = QTextEdit()
        self._raw_text.setReadOnly(True)
        self._raw_text.setFont(QFont("Consolas", 10))
        self._raw_text.setPlaceholderText(
            "Raw PDF text will appear here after extraction."
        )
        self._tabs.addTab(self._raw_text, "Raw Text")

        splitter.addWidget(right)
        splitter.setSizes([550, 550])

        # Status bar
        self._status = QStatusBar()
        self.setStatusBar(self._status)
        self._status.showMessage("Ready -- open a PDF to begin.")

    # ── File handling ────────────────────────────────────────────────────

    def _open_pdf(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open PDF", "", "PDF Files (*.pdf);;All Files (*)"
        )
        if path:
            self._load_pdf(path)

    def _load_pdf(self, path: str):
        self._pdf_path = path
        self._page_count = get_page_count(path)
        if self._page_count == 0:
            QMessageBox.warning(self, "Error", f"Could not open PDF:\n{path}")
            return

        self._file_label.setText(Path(path).name)
        self._file_label.setToolTip(path)
        self._file_label.setStyleSheet("")
        self._page_spin.setMaximum(self._page_count - 1)
        self._page_count_label.setText(f"/ {self._page_count - 1}")
        self._page_spin.setValue(0)
        self._btn_extract.setEnabled(True)

        self._view.load_page(self._pdf_path, 0)
        self._status.showMessage(f"Loaded: {Path(path).name} -- {self._page_count} page(s)")

        # Auto-extract
        self._run_extraction()

    def _on_page_changed(self, _value):
        if self._pdf_path:
            self._view.load_page(self._pdf_path, self._page_spin.value())

    # ── Drag and drop ────────────────────────────────────────────────────

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.toLocalFile().lower().endswith(".pdf"):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.lower().endswith(".pdf"):
                self._load_pdf(path)
                return

    # ── Extraction ───────────────────────────────────────────────────────

    def _run_extraction(self):
        if not self._pdf_path:
            return

        t0 = time.perf_counter()
        self._extractor = PDFExtractor(self._pdf_path)
        result = self._extractor.extract_all()
        elapsed_ms = (time.perf_counter() - t0) * 1000
        self._last_result = result

        self._populate_results(result)
        self._populate_raw_text()

        n_warn = len(result.get("extraction_warnings", []))
        self._status.showMessage(
            f"Extracted in {elapsed_ms:.0f} ms -- "
            f"{n_warn} warning(s)"
        )

    def _populate_results(self, r: dict):
        # ── Patient Info ─────────────────────────────────────────────
        self._lbl_first.setText(r.get("first_name") or "--")
        self._lbl_last.setText(r.get("last_name") or "--")

        dob = r.get("dob")
        if dob is None:
            self._lbl_dob.setText("-- (MISSING)")
            self._lbl_dob.setStyleSheet(
                "font-family: Consolas, monospace; "
                "background: #FFF3E0; color: #E65100; "
                "padding: 2px 6px; border-radius: 3px;"
            )
        elif r.get("dob_missing"):
            self._lbl_dob.setText(f"{dob}  (PLACEHOLDER)")
            self._lbl_dob.setStyleSheet(
                "font-family: Consolas, monospace; "
                "background: #FFF3E0; color: #E65100; "
                "padding: 2px 6px; border-radius: 3px;"
            )
        else:
            self._lbl_dob.setText(dob)
            self._lbl_dob.setStyleSheet("font-family: Consolas, monospace;")

        self._lbl_test_date.setText(r.get("test_date") or "--")

        # ── WR Scores ────────────────────────────────────────────────
        wr = r.get("wr_scores", [])
        self._wr_table.setRowCount(max(len(wr), 1))
        if not wr:
            item = _gray_item("(No WR scores found)")
            item.setFont(QFont("", -1, -1, True))  # italic
            self._wr_table.setItem(0, 0, item)
            self._wr_table.setSpan(0, 0, 1, 5)
        else:
            for row_idx, row in enumerate(wr):
                self._wr_table.setItem(row_idx, 0, QTableWidgetItem(row.get("ear", "")))
                self._wr_table.setItem(row_idx, 1, _value_item(row.get("list")))
                # Highlight dash intensities
                intensity = row.get("intensity")
                if intensity and "--" in str(intensity):
                    item = QTableWidgetItem(intensity)
                    item.setForeground(QColor("#E65100"))
                    item.setBackground(QColor("#FFF3E0"))
                    self._wr_table.setItem(row_idx, 2, item)
                else:
                    self._wr_table.setItem(row_idx, 2, _value_item(intensity))
                # Masking — highlight in orange when it's a real value
                masking = row.get("masking")
                self._wr_table.setItem(row_idx, 3, _masking_item(masking))
                self._wr_table.setItem(row_idx, 4, _value_item(row.get("score")))

        # ── SRT / MCL / UCL ──────────────────────────────────────────
        # Columns: Test | Right | R Mask | Left | L Mask | Binaural | B Mask
        srt_data = [
            ("SRT (HL)", "srt", "_hl"),
            ("MCL", "mcl", ""),
            ("UCL", "ucl", ""),
        ]
        for row_idx, (label, prefix, suffix) in enumerate(srt_data):
            self._srt_table.setItem(row_idx, 0, QTableWidgetItem(label))
            if prefix == "srt":
                r_val = r.get(f"srt_right{suffix}")
                r_mask = r.get(f"srt_right{suffix}_masking")
                l_val = r.get(f"srt_left{suffix}")
                l_mask = r.get(f"srt_left{suffix}_masking")
                b_val = r.get(f"srt_binaural{suffix}")
                b_mask = r.get(f"srt_binaural{suffix}_masking")
            else:
                r_val = r.get(f"{prefix}_right")
                r_mask = r.get(f"{prefix}_right_masking")
                l_val = r.get(f"{prefix}_left")
                l_mask = r.get(f"{prefix}_left_masking")
                b_val = r.get(f"{prefix}_binaural")
                b_mask = r.get(f"{prefix}_binaural_masking")
            self._srt_table.setItem(row_idx, 1, _value_item(r_val))
            self._srt_table.setItem(row_idx, 2, _masking_item(r_mask))
            self._srt_table.setItem(row_idx, 3, _value_item(l_val))
            self._srt_table.setItem(row_idx, 4, _masking_item(l_mask))
            self._srt_table.setItem(row_idx, 5, _value_item(b_val))
            self._srt_table.setItem(row_idx, 6, _masking_item(b_mask))

        # ── QuickSIN ─────────────────────────────────────────────────
        qsin = r.get("quicksin_scores", [])
        self._qsin_table.setRowCount(max(len(qsin), 1))
        if not qsin:
            item = _gray_item("(No QuickSIN results found)")
            item.setFont(QFont("", -1, -1, True))
            self._qsin_table.setItem(0, 0, item)
            self._qsin_table.setSpan(0, 0, 1, 4)
        else:
            for row_idx, row in enumerate(qsin):
                self._qsin_table.setItem(row_idx, 0, QTableWidgetItem(row.get("session", "")))
                self._qsin_table.setItem(row_idx, 1, QTableWidgetItem(row.get("ear", "")))
                self._qsin_table.setItem(row_idx, 2, QTableWidgetItem(row.get("snr", "")))
                self._qsin_table.setItem(row_idx, 3, QTableWidgetItem(row.get("snr_aided", "")))

        # ── Warnings ─────────────────────────────────────────────────
        warnings = r.get("extraction_warnings", [])
        if warnings:
            self._warn_group.setTitle(f"Warnings ({len(warnings)})")
            self._warn_text.setPlainText(
                "\n".join(f"  * {w}" for w in warnings)
            )
            self._warn_group.setVisible(True)
        else:
            self._warn_group.setVisible(False)

    def _populate_raw_text(self):
        if self._extractor is None:
            return
        lines = self._extractor.lines
        numbered = "\n".join(
            f"{i:3d}: {line}" for i, line in enumerate(lines)
        )
        self._raw_text.setPlainText(numbered)

    # ── Actions ──────────────────────────────────────────────────────────

    def _copy_json(self):
        if self._last_result is None:
            self._status.showMessage("No extraction result to copy.")
            return
        text = json.dumps(self._last_result, indent=2, ensure_ascii=False)
        QApplication.clipboard().setText(text)
        self._status.showMessage("JSON copied to clipboard.")


# ---------------------------------------------------------------------------

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = ExtractorTestTool()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
