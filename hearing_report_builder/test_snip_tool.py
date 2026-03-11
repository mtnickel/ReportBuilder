"""
Interactive Snip Zone Test Tool — GUI for visually defining and testing
PDF snip regions.

Features:
  - Load any PDF and browse pages
  - Click-drag on the PDF preview to define a snip rectangle
  - Real-time semi-transparent overlay updates as you drag or edit spinboxes
  - Fine-tune coordinates via spinboxes (PDF points)
  - Adjust output DPI
  - Preview the snipped result at full resolution
  - Save the snipped PNG to a chosen folder
  - Coordinates display updates live as you move the mouse

Usage:
    python test_snip_tool.py
"""

import sys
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
    QGraphicsRectItem,
    QGraphicsPixmapItem,
    QScrollArea,
    QGroupBox,
    QSplitter,
    QStatusBar,
    QMessageBox,
    QSizePolicy,
)
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import (
    QPixmap,
    QImage,
    QPen,
    QBrush,
    QColor,
    QPainter,
    QCursor,
)

from core.pdf_snapper import snip_zone, render_page, get_page_count, get_page_size


# ---------------------------------------------------------------------------
# PDF Preview with interactive rectangle selection
# ---------------------------------------------------------------------------

class PDFGraphicsView(QGraphicsView):
    """QGraphicsView that displays a PDF page and lets the user draw a
    selection rectangle by click-dragging.

    The rectangle coordinates are kept in PDF-point space.  A semi-transparent
    overlay is drawn in real time.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)

        # PDF page pixmap item
        self._pixmap_item: QGraphicsPixmapItem | None = None

        # Selection overlay rectangle
        self._rect_item: QGraphicsRectItem | None = None

        # State
        self._page_pixmap: QPixmap | None = None
        self._pdf_page_width: float = 0.0   # in PDF points
        self._pdf_page_height: float = 0.0
        self._preview_dpi: int = 100         # DPI used for the preview render
        self._scale_factor: float = 1.0      # pixels per PDF point

        # Dragging state
        self._dragging = False
        self._drag_start: QPointF | None = None

        # Current rect in PDF points
        self._rect_x0: float = 0
        self._rect_y0: float = 0
        self._rect_x1: float = 0
        self._rect_y1: float = 0

        # Callbacks
        self.on_rect_changed = None   # callable(x0, y0, x1, y1)
        self.on_mouse_moved = None    # callable(pdf_x, pdf_y)

    def load_page(self, pdf_path: str, page: int, preview_dpi: int = 100):
        """Render *page* of *pdf_path* at *preview_dpi* and display it."""
        self._preview_dpi = preview_dpi
        self._scale_factor = preview_dpi / 72.0

        # Get page size in PDF points
        w, h = get_page_size(pdf_path, page)
        self._pdf_page_width = w
        self._pdf_page_height = h

        # Render full page
        png_bytes = render_page(pdf_path, page, dpi=preview_dpi)
        if not png_bytes:
            return

        img = QImage()
        img.loadFromData(png_bytes)
        self._page_pixmap = QPixmap.fromImage(img)

        # Rebuild scene
        self._scene.clear()
        self._pixmap_item = self._scene.addPixmap(self._page_pixmap)
        self._pixmap_item.setZValue(0)

        # Add the selection rect overlay
        self._rect_item = QGraphicsRectItem()
        self._rect_item.setZValue(10)
        pen = QPen(QColor(255, 80, 0), 2)
        pen.setStyle(Qt.PenStyle.DashLine)
        self._rect_item.setPen(pen)
        self._rect_item.setBrush(QBrush(QColor(255, 120, 0, 50)))
        self._scene.addItem(self._rect_item)

        # Fit the page in the view
        self.setSceneRect(QRectF(self._page_pixmap.rect().toRectF()))
        self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)

        # Re-apply current rect
        self._update_overlay()

    def set_rect_pdf(self, x0: float, y0: float, x1: float, y1: float):
        """Set the selection rectangle in PDF-point coordinates."""
        self._rect_x0 = x0
        self._rect_y0 = y0
        self._rect_x1 = x1
        self._rect_y1 = y1
        self._update_overlay()

    def get_rect_pdf(self) -> tuple[float, float, float, float]:
        """Return the current selection as (x0, y0, x1, y1) in PDF points."""
        return (self._rect_x0, self._rect_y0, self._rect_x1, self._rect_y1)

    def _update_overlay(self):
        """Redraw the overlay rectangle from the current PDF-point coords."""
        if self._rect_item is None:
            return
        s = self._scale_factor
        px0 = self._rect_x0 * s
        py0 = self._rect_y0 * s
        px1 = self._rect_x1 * s
        py1 = self._rect_y1 * s
        self._rect_item.setRect(QRectF(px0, py0, px1 - px0, py1 - py0))

    def _pixel_to_pdf(self, scene_pos: QPointF) -> tuple[float, float]:
        """Convert scene pixel position to PDF point coordinates."""
        if self._scale_factor == 0:
            return (0, 0)
        return (scene_pos.x() / self._scale_factor,
                scene_pos.y() / self._scale_factor)

    # -- Mouse events for click-drag selection ---

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._pixmap_item:
            scene_pos = self.mapToScene(event.pos())
            pdf_x, pdf_y = self._pixel_to_pdf(scene_pos)
            # Clamp to page bounds
            pdf_x = max(0, min(pdf_x, self._pdf_page_width))
            pdf_y = max(0, min(pdf_y, self._pdf_page_height))
            self._dragging = True
            self._drag_start = QPointF(pdf_x, pdf_y)
            self._rect_x0 = pdf_x
            self._rect_y0 = pdf_y
            self._rect_x1 = pdf_x
            self._rect_y1 = pdf_y
            self._update_overlay()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._pixmap_item:
            scene_pos = self.mapToScene(event.pos())
            pdf_x, pdf_y = self._pixel_to_pdf(scene_pos)
            pdf_x = max(0, min(pdf_x, self._pdf_page_width))
            pdf_y = max(0, min(pdf_y, self._pdf_page_height))

            # Report mouse position
            if self.on_mouse_moved:
                self.on_mouse_moved(pdf_x, pdf_y)

            if self._dragging and self._drag_start:
                # Update rect — ensure x0<x1 and y0<y1
                sx, sy = self._drag_start.x(), self._drag_start.y()
                self._rect_x0 = min(sx, pdf_x)
                self._rect_y0 = min(sy, pdf_y)
                self._rect_x1 = max(sx, pdf_x)
                self._rect_y1 = max(sy, pdf_y)
                self._update_overlay()

                if self.on_rect_changed:
                    self.on_rect_changed(
                        self._rect_x0, self._rect_y0,
                        self._rect_x1, self._rect_y1,
                    )
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self._drag_start = None
            if self.on_rect_changed:
                self.on_rect_changed(
                    self._rect_x0, self._rect_y0,
                    self._rect_x1, self._rect_y1,
                )
        else:
            super().mouseReleaseEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._pixmap_item:
            self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)

    def wheelEvent(self, event):
        """Zoom in/out with Ctrl+scroll."""
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
            self.scale(factor, factor)
        else:
            super().wheelEvent(event)


# ---------------------------------------------------------------------------
# Main Tool Window
# ---------------------------------------------------------------------------

class SnipTestTool(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Snip Zone Test Tool")
        self.resize(1200, 800)

        self._pdf_path: str = ""
        self._page_count: int = 0
        self._updating_spinboxes = False  # guard against feedback loops

        self._build_ui()

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(8, 8, 8, 8)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)

        # ── Left panel: PDF preview ──────────────────────────────────────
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
        self._page_spin.setToolTip("0-indexed page number")
        self._page_spin.valueChanged.connect(self._on_page_changed)
        page_row.addWidget(self._page_spin)
        self._page_count_label = QLabel("/ 0")
        page_row.addWidget(self._page_count_label)
        page_row.addStretch()

        self._mouse_pos_label = QLabel("Mouse: —")
        self._mouse_pos_label.setStyleSheet("font-family: Consolas, monospace; color: #888;")
        page_row.addWidget(self._mouse_pos_label)
        left_layout.addLayout(page_row)

        # Graphics view
        self._view = PDFGraphicsView()
        self._view.on_rect_changed = self._on_rect_changed_from_view
        self._view.on_mouse_moved = self._on_mouse_moved
        self._view.setMinimumSize(400, 400)
        left_layout.addWidget(self._view, 1)

        help_label = QLabel(
            "Click and drag on the PDF to select a region.  "
            "Ctrl+scroll to zoom.  Coordinates are in PDF points (72/inch)."
        )
        help_label.setWordWrap(True)
        help_label.setStyleSheet("color: #888; font-size: 11px; padding: 4px;")
        left_layout.addWidget(help_label)

        splitter.addWidget(left)

        # ── Right panel: controls & preview ──────────────────────────────
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)

        # -- Coordinates group --
        coord_group = QGroupBox("Snip Coordinates (PDF points)")
        coord_grid = QGridLayout(coord_group)

        coord_grid.addWidget(QLabel("x0 (left):"), 0, 0)
        self._spin_x0 = QSpinBox()
        self._spin_x0.setRange(0, 2000)
        self._spin_x0.valueChanged.connect(self._on_spinbox_changed)
        coord_grid.addWidget(self._spin_x0, 0, 1)

        coord_grid.addWidget(QLabel("y0 (top):"), 1, 0)
        self._spin_y0 = QSpinBox()
        self._spin_y0.setRange(0, 2000)
        self._spin_y0.valueChanged.connect(self._on_spinbox_changed)
        coord_grid.addWidget(self._spin_y0, 1, 1)

        coord_grid.addWidget(QLabel("x1 (right):"), 2, 0)
        self._spin_x1 = QSpinBox()
        self._spin_x1.setRange(0, 2000)
        self._spin_x1.valueChanged.connect(self._on_spinbox_changed)
        coord_grid.addWidget(self._spin_x1, 2, 1)

        coord_grid.addWidget(QLabel("y1 (bottom):"), 3, 0)
        self._spin_y1 = QSpinBox()
        self._spin_y1.setRange(0, 2000)
        self._spin_y1.valueChanged.connect(self._on_spinbox_changed)
        coord_grid.addWidget(self._spin_y1, 3, 1)

        # Size display
        self._size_label = QLabel("Region: — x — pts")
        self._size_label.setStyleSheet("color: #666; font-size: 11px;")
        coord_grid.addWidget(self._size_label, 4, 0, 1, 2)

        right_layout.addWidget(coord_group)

        # -- DPI group --
        dpi_group = QGroupBox("Output DPI")
        dpi_layout = QHBoxLayout(dpi_group)
        self._spin_dpi = QSpinBox()
        self._spin_dpi.setRange(72, 600)
        self._spin_dpi.setValue(200)
        self._spin_dpi.setSingleStep(10)
        self._spin_dpi.setToolTip("Resolution for the snipped output image")
        dpi_layout.addWidget(self._spin_dpi)
        self._output_size_label = QLabel("")
        self._output_size_label.setStyleSheet("color: #666; font-size: 11px;")
        dpi_layout.addWidget(self._output_size_label)
        self._spin_dpi.valueChanged.connect(self._update_output_size_label)
        right_layout.addWidget(dpi_group)

        # -- Action buttons --
        btn_layout = QHBoxLayout()
        self._btn_preview = QPushButton("Preview Snip")
        self._btn_preview.setStyleSheet(
            "font-weight: bold; padding: 8px 16px; background: #2196F3; color: white;"
        )
        self._btn_preview.clicked.connect(self._preview_snip)
        self._btn_preview.setEnabled(False)
        btn_layout.addWidget(self._btn_preview)

        self._btn_save = QPushButton("Save PNG...")
        self._btn_save.setStyleSheet("padding: 8px 16px;")
        self._btn_save.clicked.connect(self._save_snip)
        self._btn_save.setEnabled(False)
        btn_layout.addWidget(self._btn_save)
        right_layout.addLayout(btn_layout)

        # -- Copy coordinates button --
        self._btn_copy = QPushButton("Copy Coordinates to Clipboard")
        self._btn_copy.setToolTip(
            "Copies the current coordinates as JSON for pasting into snip_zones.json"
        )
        self._btn_copy.clicked.connect(self._copy_coordinates)
        right_layout.addWidget(self._btn_copy)

        # -- Snip preview --
        preview_group = QGroupBox("Snip Preview")
        preview_layout = QVBoxLayout(preview_group)
        self._preview_scroll = QScrollArea()
        self._preview_scroll.setWidgetResizable(True)
        self._preview_label = QLabel("Click 'Preview Snip' to see result")
        self._preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_label.setStyleSheet("color: #999; padding: 20px;")
        self._preview_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored
        )
        self._preview_scroll.setWidget(self._preview_label)
        preview_layout.addWidget(self._preview_scroll)
        self._preview_info = QLabel("")
        self._preview_info.setStyleSheet("color: #666; font-size: 11px;")
        preview_layout.addWidget(self._preview_info)
        right_layout.addWidget(preview_group, 1)

        splitter.addWidget(right)
        splitter.setSizes([700, 500])

        # Status bar
        self._status = QStatusBar()
        self.setStatusBar(self._status)
        self._status.showMessage("Ready — open a PDF to begin.")

    # ── File handling ────────────────────────────────────────────────────

    def _open_pdf(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open PDF", "", "PDF Files (*.pdf);;All Files (*)"
        )
        if not path:
            return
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
        self._btn_preview.setEnabled(True)
        self._btn_save.setEnabled(True)

        # Set spinbox max ranges based on page size
        w, h = get_page_size(path, 0)
        max_dim = int(max(w, h, 2000))
        for sp in (self._spin_x0, self._spin_x1):
            sp.setMaximum(max_dim)
        for sp in (self._spin_y0, self._spin_y1):
            sp.setMaximum(max_dim)

        self._load_current_page()
        self._status.showMessage(
            f"Loaded: {Path(path).name}  —  {self._page_count} page(s), "
            f"page size: {w:.0f} x {h:.0f} pts"
        )

    def _on_page_changed(self, _value):
        if self._pdf_path:
            self._load_current_page()

    def _load_current_page(self):
        page = self._page_spin.value()
        self._view.load_page(self._pdf_path, page, preview_dpi=100)

        # Update spinbox ranges for this page
        w, h = get_page_size(self._pdf_path, page)
        max_dim = int(max(w, h, 2000))
        for sp in (self._spin_x0, self._spin_x1):
            sp.setMaximum(max_dim)
        for sp in (self._spin_y0, self._spin_y1):
            sp.setMaximum(max_dim)

        # Re-apply current spinbox values to the overlay
        self._view.set_rect_pdf(
            self._spin_x0.value(),
            self._spin_y0.value(),
            self._spin_x1.value(),
            self._spin_y1.value(),
        )

    # ── Coordinate sync ──────────────────────────────────────────────────

    def _on_rect_changed_from_view(self, x0, y0, x1, y1):
        """Called when the user drags a rectangle on the PDF preview."""
        self._updating_spinboxes = True
        self._spin_x0.setValue(int(x0))
        self._spin_y0.setValue(int(y0))
        self._spin_x1.setValue(int(x1))
        self._spin_y1.setValue(int(y1))
        self._updating_spinboxes = False
        self._update_size_labels()

    def _on_spinbox_changed(self, _value):
        """Called when any coordinate spinbox changes — update the overlay."""
        if self._updating_spinboxes:
            return
        self._view.set_rect_pdf(
            self._spin_x0.value(),
            self._spin_y0.value(),
            self._spin_x1.value(),
            self._spin_y1.value(),
        )
        self._update_size_labels()

    def _on_mouse_moved(self, pdf_x, pdf_y):
        self._mouse_pos_label.setText(f"Mouse: ({pdf_x:.0f}, {pdf_y:.0f}) pts")

    def _update_size_labels(self):
        w = self._spin_x1.value() - self._spin_x0.value()
        h = self._spin_y1.value() - self._spin_y0.value()
        self._size_label.setText(f"Region: {w} x {h} pts")
        self._update_output_size_label()

    def _update_output_size_label(self):
        w = self._spin_x1.value() - self._spin_x0.value()
        h = self._spin_y1.value() - self._spin_y0.value()
        dpi = self._spin_dpi.value()
        px_w = int(w * dpi / 72)
        px_h = int(h * dpi / 72)
        self._output_size_label.setText(f"Output: {px_w} x {px_h} px")

    # ── Snip actions ─────────────────────────────────────────────────────

    def _get_snip_params(self):
        return {
            "pdf_path": self._pdf_path,
            "page": self._page_spin.value(),
            "x0": self._spin_x0.value(),
            "y0": self._spin_y0.value(),
            "x1": self._spin_x1.value(),
            "y1": self._spin_y1.value(),
            "dpi": self._spin_dpi.value(),
        }

    def _preview_snip(self):
        if not self._pdf_path:
            return
        params = self._get_snip_params()
        if params["x1"] <= params["x0"] or params["y1"] <= params["y0"]:
            QMessageBox.warning(
                self, "Invalid Region",
                "Please select a region first (drag on the PDF or set coordinates)."
            )
            return

        png_bytes = snip_zone(**params)
        if not png_bytes:
            QMessageBox.warning(self, "Error", "Snip failed — check coordinates and PDF.")
            return

        img = QImage()
        img.loadFromData(png_bytes)
        pix = QPixmap.fromImage(img)

        self._preview_label.setPixmap(pix)
        self._preview_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._preview_label.adjustSize()
        self._preview_info.setText(
            f"Snipped: {pix.width()} x {pix.height()} px  |  "
            f"DPI: {params['dpi']}  |  "
            f"Region: ({params['x0']}, {params['y0']}) → ({params['x1']}, {params['y1']})"
        )
        self._status.showMessage("Preview updated.")

    def _save_snip(self):
        if not self._pdf_path:
            return
        params = self._get_snip_params()
        if params["x1"] <= params["x0"] or params["y1"] <= params["y0"]:
            QMessageBox.warning(
                self, "Invalid Region",
                "Please select a region first."
            )
            return

        # Suggest a filename
        pdf_name = Path(self._pdf_path).stem
        suggested = f"{pdf_name}_snip_p{params['page']}_{params['x0']}_{params['y0']}_{params['x1']}_{params['y1']}.png"

        save_path, _ = QFileDialog.getSaveFileName(
            self, "Save Snipped Image", suggested,
            "PNG Images (*.png);;All Files (*)"
        )
        if not save_path:
            return

        png_bytes = snip_zone(**params)
        if not png_bytes:
            QMessageBox.warning(self, "Error", "Snip failed.")
            return

        Path(save_path).write_bytes(png_bytes)
        self._status.showMessage(f"Saved: {save_path}")
        QMessageBox.information(
            self, "Saved",
            f"Image saved to:\n{save_path}\n\n"
            f"Size: {len(png_bytes):,} bytes"
        )

    def _copy_coordinates(self):
        """Copy the current coordinates as a JSON snippet to clipboard."""
        params = self._get_snip_params()
        text = (
            f'"page": {params["page"]},\n'
            f'"x0": {params["x0"]},\n'
            f'"y0": {params["y0"]},\n'
            f'"x1": {params["x1"]},\n'
            f'"y1": {params["y1"]},\n'
            f'"dpi": {params["dpi"]}'
        )
        QApplication.clipboard().setText(text)
        self._status.showMessage("Coordinates copied to clipboard.")


# ---------------------------------------------------------------------------

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = SnipTestTool()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
