"""The Print sheet window (Photos → 🖨 Print sheet, Shift+S): the selected print copies laid out on 8.5 × 11 in
sheets (print_sheet.arrange), shown as they'll print; per photo ☀ Brighter (its own amount); Print… (straight to
the printer, at the photos' exact size, centred) and Save sheets ("Week 46 - Sheet 1.jpg" in Project Life).
Printing marks the print copies with 🖨 (XMP-photoshop:Instructions, metadata.PRINTED_MARK)."""

from __future__ import annotations

import os
from datetime import date

from PIL import Image
from PySide6.QtCore import QMimeData, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import icons, print_sheet
from .cards import GAP, Card, Cards
from .edit_view import button_row, primary
from .print_sheet import Piece, Placed, Sheet

WAITING_MIME = "application/x-media-manager-waiting"  # a waiting photo dragged onto the sheet (its path)
PIN_COLOUR = "#e8a33d"  # 📌 Must print (the approved mock-up)
PIN_STYLE = ("QToolButton { padding: 1px 6px; } QToolButton:checked { background: #5a4320; color: #f2c27a; "
             f"border: 1px solid {PIN_COLOUR}; border-radius: 3px; }}")
COLOUR_KEYS = ("brightness", "warmth", "tint", "contrast", "saturation")
# (key, name, lowest, highest, the slider's track, the words under its ends)
COLOUR_SLIDERS = (
    ("brightness", "Brightness", -50, 80, "stop:0 #222, stop:1 #fff", ()),
    ("warmth", "Warmth", -50, 50, "stop:0 #4f8fe0, stop:0.5 #ddd, stop:1 #e8b040",
     ("cooler (bluer)", "warmer (yellower)")),
    ("tint", "Tint", -50, 50, "stop:0 #4caf50, stop:0.5 #ddd, stop:1 #c04cc0", ("greener", "pinker")),
    ("contrast", "Contrast", -50, 50, "stop:0 #777, stop:0.5 #999, stop:1 #ddd", ()),
    ("saturation", "Saturation", -50, 50, "stop:0 #8a8a8a, stop:0.5 #b88a8a, stop:1 #e8406a",
     ("less colour", "more colour")),
)
SLIDER_GAP = 12  # between one slider (with its end words) and the next
SLIDER_STYLE = ("QSlider::groove:horizontal { height: 6px; border-radius: 3px;"
                " background: qlineargradient(x1:0, y1:0, x2:1, y2:0, %s); }"
                " QSlider::handle:horizontal { width: 14px; margin: -5px 0; border-radius: 7px;"
                " background: #e6e7ea; border: 1px solid #555; }"
                " QSlider::handle:horizontal:disabled { background: #777; }")
RESET_STYLE = ("QPushButton { background: #4a9e98; color: white; font-weight: bold; padding: 2px 10px;"
               " border-radius: 4px; } QPushButton:disabled { background: #555; color: #999; }")
CHIP_STYLE = "background: rgba(128, 128, 128, 0.22); border-radius: 8px; padding: 1px 7px; font-size: 11px;"
CHIP_CHANGED = "background: #4a3d1f; color: #f2c27a; border-radius: 8px; padding: 1px 7px; font-size: 11px;"
SIDE_WIDTH = 410  # the cards panel (380 + the cards' edges: Windows needed 404, 0.7.126)
DIM_STYLE = "color: palette(placeholder-text);"
SELECTED_NAME = "background: #4a9e98; color: white; font-weight: bold; border-radius: 3px; padding: 1px 4px;"
BRIGHTER_KEPT = 3000  # photos whose ☀ Brighter is remembered (settings.print_brighter)
PREVIEW = 3  # the preview's photos are 1/3 of the real size (200 DPI: sharp on a big or high-DPI screen)


def _qimage(image: Image.Image) -> QImage:
    from photo_manager.ui.grid import pil_to_qimage

    return pil_to_qimage(image)


_PRINTER = None  # the printer used, kept with its Preferences while the app is open (_printer)


def _drop_printer() -> None:
    """The kept printer let go while Qt is still there (left to Python's own shutdown, Windows' print engine
    crashed after the app had gone)."""
    global _PRINTER
    _PRINTER = None


def kept_printer(name: str, media=None):  # type: ignore[no-untyped-def]
    """The printer as Media Manager prints: the whole page, 600 DPI, letter (choose the matte paper and borderless
    settings in the print dialog, as for the editor). One for as long as the app is open, so the printer and its
    Preferences chosen in the print dialog (paper, colour correction off) stay chosen for the next print (a new one
    each time started from Windows' defaults again). At the first print after a start, the printer and Preferences
    chosen last time come back (printer_setup, Bug 39)."""
    global _PRINTER
    import atexit

    from PySide6.QtCore import QCoreApplication
    from PySide6.QtGui import QPageSize
    from PySide6.QtPrintSupport import QPrinter

    if _PRINTER is None:
        _PRINTER = QPrinter(QPrinter.PrinterMode.HighResolution)
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(_drop_printer)
        atexit.register(_drop_printer)
        setup = b""
        if media is not None:
            from . import printer_setup

            setup = printer_setup.unpack(getattr(media, "printer_setup", ""))
            if not printer_setup.restore(_PRINTER, getattr(media, "printer_name", ""), setup):
                setup = b""
        _PRINTER.setResolution(print_sheet.DPI)
        _PRINTER.setFullPage(True)
        if not setup:  # (the saved Preferences carry their own paper)
            _PRINTER.setPageSize(QPageSize(QPageSize.PageSizeId.Letter))
    _PRINTER.setDocName(name)
    return _PRINTER

def ask_printer(printer, parent, media) -> bool:  # type: ignore[no-untyped-def]
    """Windows' print dialog; on OK the printer and its Preferences are saved for next time (Bug 39)."""
    from PySide6.QtPrintSupport import QPrintDialog

    if QPrintDialog(printer, parent).exec() != QDialog.DialogCode.Accepted:
        return False
    if media is not None:
        from . import printer_setup

        printer_setup.remember(printer, media)
    return True


class _WaitingRow(QWidget):
    """A waiting photo's row: dragged onto the sheet, it must print."""

    def __init__(self, path: str):
        super().__init__()
        self.path = path
        self._start: QPointF | None = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self._start = event.position()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if self._start is None or (event.position() - self._start).manhattanLength() < 8:
            return
        self._start = None
        data = QMimeData()
        data.setData(WAITING_MIME, self.path.encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(data)
        drag.setPixmap(self.grab())
        drag.exec(Qt.DropAction.CopyAction)

    def mouseReleaseEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self._start = None


class SheetView(QWidget):
    """One sheet as it'll print: the paper, the photos (small copies), the crop marks; click a photo to select it,
    drag it onto another the same size to swap them."""

    picked = Signal(object)    # the Piece clicked
    dropped = Signal(object, float, float)  # eyedropper: the Placed clicked, and where (fractions of it as shown)
    swapped = Signal(object, object)
    pinned = Signal(str)  # a waiting photo dropped on the sheet: must print (its path)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.sheet: Sheet | None = None
        self.small: dict[str, QImage] = {}
        self.selected: Piece | None = None
        self._drag: Placed | None = None
        self.eyedropper = False
        self.setMinimumSize(400, 320)

    def show_sheet(self, sheet: Sheet | None) -> None:
        self.sheet = sheet
        self.update()

    def _frame(self) -> tuple[QRectF, float]:
        """Where the paper is drawn, and the scale (screen px per sheet px)."""
        if self.sheet is None:
            return QRectF(), 1.0
        w, h = self.sheet.size
        s = min((self.width() - 24) / w, (self.height() - 24) / h)
        return QRectF((self.width() - w * s) / 2, (self.height() - h * s) / 2, w * s, h * s), s

    def _rect(self, p: Placed) -> QRectF:
        frame, s = self._frame()
        return QRectF(frame.left() + p.x * s, frame.top() + p.y * s, p.w * s, p.h * s)

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#2a2b30"))
        if self.sheet is None:
            return
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        frame, s = self._frame()
        painter.fillRect(frame.translated(3, 4), QColor(0, 0, 0, 90))
        painter.fillRect(frame, QColor("white"))
        for p in self.sheet.placed:
            r = self._rect(p)
            image = self.small.get(self._key(p))
            if image is not None:
                painter.drawImage(r, image)
            else:
                painter.fillRect(r, QColor("#cccccc"))
            words = print_sheet.colour_words(p.piece)
            if words:  # (on screen only; white words on a dark pill, so they show on light photos too: 0.7.145)
                painter.save()
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                metrics = painter.fontMetrics()
                pill = QRectF(0, 0, metrics.horizontalAdvance(words) + 10, metrics.height() + 4)
                pill.moveTopRight(QPointF(r.right() - 4, r.top() + 4))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(0, 0, 0, 170))
                painter.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
                painter.setPen(QColor("white"))
                painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, words)
                painter.restore()
            if p.piece.must:  # 📌 Must print: an orange disc with a pin, top left
                painter.save()
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(PIN_COLOUR))
                disc = QRectF(r.left() + 6, r.top() + 6, 22, 22)
                painter.drawEllipse(disc)
                painter.setPen(QColor("#1d1d1d"))
                painter.drawText(disc, Qt.AlignmentFlag.AlignCenter, "📌")
                painter.restore()
            if p.piece is self.selected:
                painter.setPen(QPen(QColor("#4a9e98"), 3))
                painter.drawRect(r.adjusted(1, 1, -1, -1))
        painter.setPen(QPen(QColor(150, 150, 150), 1))
        for x0, y0, x1, y1 in print_sheet.crop_marks(self.sheet):
            painter.drawLine(QPointF(frame.left() + x0 * s, frame.top() + y0 * s),
                             QPointF(frame.left() + x1 * s, frame.top() + y1 * s))
        font = painter.font()
        font.setPixelSize(max(7, round(print_sheet.LABEL * s * 1.2)))
        painter.setFont(font)
        for text, x, y, upright in print_sheet.week_labels(self.sheet):
            painter.save()
            painter.translate(frame.left() + x * s, frame.top() + y * s)
            if not upright:
                painter.rotate(-90)
            painter.drawText(QRectF(-200, -20, 400, 40), Qt.AlignmentFlag.AlignCenter, text)
            painter.restore()

    @staticmethod
    def _key(p: Placed) -> str:
        return f"{p.piece.path}|{p.turned}|{p.piece.colour}"

    def _at(self, pos) -> Placed | None:  # type: ignore[no-untyped-def]
        if self.sheet is None:
            return None
        return next((p for p in self.sheet.placed if self._rect(p).contains(pos)), None)

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        hit = self._at(event.position())
        if self.eyedropper:
            if hit is not None:
                r = self._rect(hit)
                self.dropped.emit(hit, (event.position().x() - r.left()) / r.width(),
                                  (event.position().y() - r.top()) / r.height())
            return
        self._drag = hit
        self.picked.emit(hit.piece if hit else None)

    def dragEnterEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.mimeData().hasFormat(WAITING_MIME):
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.mimeData().hasFormat(WAITING_MIME):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        if event.mimeData().hasFormat(WAITING_MIME):
            event.acceptProposedAction()
            self.pinned.emit(bytes(event.mimeData().data(WAITING_MIME)).decode("utf-8"))

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        target = self._at(event.position())
        if self._drag is not None and target is not None and target is not self._drag:
            self.swapped.emit(self._drag, target)
        self._drag = None


class PrintSheetWindow(QDialog):
    def __init__(self, photos, media, paths: list[str], saved: bool = False):  # type: ignore[no-untyped-def]
        super().__init__(photos)
        self.setWindowTitle("Print sheet")
        self.saved = saved  # saved sheets printed again as they are (0.7.144, the user's request: this window)
        self.photos, self.media = photos, media
        self.pieces: list[Piece] = []
        problems = []
        for path in paths:
            try:
                self.pieces.append(print_sheet.piece_for(path))
            except Exception as exc:  # noqa: BLE001
                problems.append(f"{os.path.basename(path)}: {exc}")
        for piece in self.pieces:  # its scrapbook week (the file's name), and its label (printed instead of the week)
            piece.week = self._week_of(piece.path)
            piece.label = self._label_of(piece.path)
            piece.colour = self._colour_of(piece.path)
        self.sheets: list[Sheet] = []
        self.leftover: list[Piece] = []
        self.names: dict[int, QLabel] = {}
        self.current = 0
        self.thumbs: dict[str, Image.Image] = {}  # a small copy of each photo (for the preview)
        self.chips: dict[int, QLabel] = {}
        self.sliders: dict[str, QSlider] = {}
        self._quiet = False
        self._save_soon = QTimer(self)  # (the settings saved once a slider stops, not at every step)
        self._save_soon.setSingleShot(True)
        self._save_soon.setInterval(500)
        self._save_soon.timeout.connect(self._save_settings)

        bar = QHBoxLayout()
        self.arrange_btn = QPushButton("⟳ Auto-arrange")
        self.arrange_btn.clicked.connect(lambda: self.arrange(reset_turns=True))
        self.turn_btn = QPushButton("↻ Turn selected")
        self.turn_btn.setToolTip("Turn the selected photo sideways on the paper (or back), then arrange again")
        self.turn_btn.clicked.connect(self.turn_selected)
        self.prev_btn, self.next_btn = QPushButton("◀"), QPushButton("▶")
        self.prev_btn.clicked.connect(lambda: self.go(-1))
        self.next_btn.clicked.connect(lambda: self.go(1))
        self.page_label = QLabel("")
        self.used_label = QLabel("")
        self.save_btn = QPushButton("Save sheet")
        icons.put(self.save_btn, "save_on")
        self.save_btn.setToolTip("The sheet as an 8.5 × 11 in picture at 600 DPI, in the Project Life folder")
        self.save_btn.clicked.connect(self.save_sheets)
        self.print_btn = primary(QPushButton("Print…"), "print")
        self.print_btn.setDefault(True)
        self.print_btn.clicked.connect(self.print_sheets)
        # After a sheet printed (or saved) with photos still waiting: the waiting ones on a new sheet.
        self.next_sheet_btn = QPushButton("▶ Next sheet")
        self.next_sheet_btn.setToolTip("The photos still waiting, arranged on a new sheet to print")
        self.next_sheet_btn.clicked.connect(self.next_sheet)
        self.next_sheet_btn.hide()
        # The printer's colour fix: print the colour check, then pick the column that looked right.
        self.check_btn = QPushButton("🎨 Colour check")
        self.check_btn.setToolTip("Print a test page (its own page, not the sheet): every colour to check, in "
                                  "seven versions A–G (pieces of the photos on this sheet), to see which looks right "
                                  "on your paper")
        self.check_btn.clicked.connect(self.print_colour_check)
        # The printer + paper's ICC profile (Canon's Matte Photo Paper one for the iP8720, found by itself).
        self.profile_box = QComboBox()
        self.profile_box.setMinimumContentsLength(22)
        self.profile_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.profile_box.addItem("None", "")
        profiles = print_sheet.printer_profiles()
        for path in profiles:
            self.profile_box.addItem(print_sheet.profile_name(path), str(path))  # (Canon's files: code names)
            self.profile_box.setItemData(self.profile_box.count() - 1, path.name, Qt.ItemDataRole.ToolTipRole)
        if media.printer_profile == "auto":
            found = print_sheet.suggested_profile(profiles)
            media.printer_profile = str(found) if found else ""
        self.profile_box.setCurrentIndex(max(0, self.profile_box.findData(media.printer_profile)))
        self.profile_box.setToolTip("Your printer and paper's colour profile: Media Manager makes the colours right "
                                    "for them. In the Canon print dialog, turn its own colour correction off then "
                                    "(Main → Color/Intensity: Manual → Set… → Matching → Color Correction: None).")
        self.profile_box.currentIndexChanged.connect(self._profile_chosen)
        close = QPushButton("Close")
        icons.put(close, "cancel")
        close.clicked.connect(self.reject)
        self.page_label.hide()  # (its words aren't shown: the user's request, 0.7.126; Waiting says it)
        for w in (self.arrange_btn, self.turn_btn, self.prev_btn, self.next_btn, self.used_label):
            bar.addWidget(w)
        bar.addStretch(1)
        for w in (QLabel("Printer profile:"), self.profile_box):
            bar.addWidget(w)
        # The decision buttons bottom right, like Edit's (0.7.126, the user's approved mock-up).
        self.foot = button_row([close, None, self.save_btn, self.next_sheet_btn, None, self.print_btn])
        for b in (self.save_btn, self.next_sheet_btn, self.print_btn, close):
            b.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.print_btn.setAutoDefault(True)
        self.print_btn.setDefault(True)

        self.view = SheetView()
        self.view.picked.connect(self.select)
        self.view.swapped.connect(self.swap)
        self.view.pinned.connect(self.pin_path)

        self.side = Cards()  # cards like Details' (0.7.126, the user's approved mock-up)
        outer = self.side.box
        # Colours to check (the printer's fixes): greys, browns, and colours picked with the eyedropper; its card
        # goes under Colour for printing (_fill_side).
        self.check_card = Card("Colours to check", QLabel("printer fixes"))
        self.colours = QWidget()
        self.colours_layout = QVBoxLayout(self.colours)
        self.colours_layout.setContentsMargins(0, 0, 0, 0)
        self.check_card.body.addWidget(self.colours)
        buttons = QHBoxLayout()
        self.pick_btn = QPushButton("＋ Pick colour")
        self.pick_btn.setCheckable(True)
        self.pick_btn.setToolTip("Then click a colour your printer gets wrong in a photo on the sheet")
        self.pick_btn.toggled.connect(self._eyedropper)
        buttons.addWidget(self.pick_btn)
        buttons.addWidget(self.check_btn)
        buttons.addStretch(1)
        self.check_card.body.addLayout(buttons)
        self.list_area = QWidget()
        self.side_layout = QVBoxLayout(self.list_area)
        self.side_layout.setContentsMargins(0, 0, 0, 0)
        self.side_layout.setSpacing(GAP)
        outer.addWidget(self.list_area, 1)
        self.picks = [print_sheet.Pick.from_dict(d) for d in media.check_colours]
        self.view.dropped.connect(self._picked_colour)
        self._fill_colours()
        scroll = QScrollArea()
        scroll.setWidget(self.side)
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(SIDE_WIDTH)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # (nothing cut off at the left)

        main = QHBoxLayout()
        main.addWidget(self.view, 1)
        main.addWidget(scroll)
        layout = QVBoxLayout(self)
        layout.addLayout(bar)
        layout.addLayout(main, 1)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: palette(placeholder-text);")
        foot = QHBoxLayout()
        foot.addWidget(self.note, 1)
        foot.addWidget(self.foot)
        layout.addLayout(foot)
        if problems:
            self.note.setText("Not added: " + "; ".join(problems))
        if saved:  # (nothing to arrange or save: the sheets are as they were saved)
            for w in (self.arrange_btn, self.turn_btn, self.save_btn, self.used_label):
                w.hide()
        self._make_thumbs()
        self.arrange()
        if not problems:
            self._profile_note()
        if not self.pieces:
            self.note.setText("No photos selected: the sheet is empty. 🎨 Colour check prints its own test page; to "
                              "print photos, close this, select the print copies and open Print sheet again.")

    # ---------------------------------------------------------------- arranging
    def _make_thumbs(self) -> None:
        for piece in self.pieces:
            try:
                image = print_sheet.load(piece.path)
                image.thumbnail((max(1, piece.width // PREVIEW), max(1, piece.height // PREVIEW)))
                self.thumbs[piece.path] = image
            except Exception:  # noqa: BLE001
                pass

    def arrange(self, reset_turns: bool = False) -> None:
        if reset_turns:
            for piece in self.pieces:
                piece.turn = None
        if self.saved:
            self.sheets = [print_sheet.saved_sheet(piece) for piece in self.pieces]
            self.leftover = []
            self.current = min(self.current, max(0, len(self.sheets) - 1))
            one = len(self.sheets) == 1
            self.note.setText(f"{'This saved sheet prints' if one else 'These saved sheets print'} again as "
                              f"{'it was' if one else 'they were'} saved, with the adjustments set here.")
            self._previews()
            self._show()
            return
        # One sheet, filled as well as it can be (the user never prints a page that isn't full); the photos that
        # don't fit are left over, not printed (and not marked), for the next sheet.
        sheets, too_big = print_sheet.arrange(self.pieces)
        self.sheets = sheets[:1]
        self.leftover = [p.piece for sheet in sheets[1:] for p in sheet.placed]
        if too_big:
            self.note.setText("Too big for 8.5 × 11 paper: " + ", ".join(os.path.basename(p.path) for p in too_big))
        out = [p for p in self.leftover if p.must]
        if out:
            self.note.setText("📌 These must-print photos don't all fit on one sheet; left out: " +
                              ", ".join(os.path.basename(p.path) for p in out))
        elif self.note.text().startswith("📌"):
            self.note.setText("")
        self.current = 0
        self._previews()
        self._show()

    def _previews(self) -> None:
        for sheet in self.sheets:
            for p in sheet.placed:
                key = SheetView._key(p)
                if key in self.view.small or p.piece.path not in self.thumbs:
                    continue
                image = print_sheet.coloured(self.thumbs[p.piece.path], p.piece)
                if p.turned:
                    image = image.transpose(Image.Transpose.ROTATE_90)
                self.view.small[key] = _qimage(image)

    def _show(self) -> None:
        sheet = self.sheets[self.current] if self.sheets else None
        self.view.show_sheet(sheet)
        n = len(self.sheets)
        left = len(self.leftover)
        self.page_label.setText(("One sheet" + (f" · {left} waiting for the next one" if left else ""))
                                if n else "Nothing to print")
        for b in (self.prev_btn, self.next_btn):  # (saved sheets: one at a time on screen)
            b.setVisible(self.saved and n > 1)
        self.prev_btn.setEnabled(self.current > 0)
        self.next_btn.setEnabled(self.current < n - 1)
        self.used_label.setText(f"   Paper used: {round(sheet.used() * 100)}%" if sheet else "")
        self.print_btn.setEnabled(bool(n))
        self.save_btn.setEnabled(bool(n))
        self._fill_side()

    def go(self, delta: int) -> None:
        self.current = max(0, min(len(self.sheets) - 1, self.current + delta))
        self._show()

    def select(self, piece: Piece | None) -> None:
        """A photo picked on the sheet (or its name in the list): outlined there, its name coloured here."""
        self.view.selected = piece
        self.view.update()
        for key, label in self.names.items():
            label.setStyleSheet(SELECTED_NAME if piece is not None and key == id(piece) else "")
        self._show_colour(piece)

    def turn_selected(self) -> None:
        piece = self.view.selected
        if piece is None:
            return
        placed = next((p for s in self.sheets for p in s.placed if p.piece is piece), None)
        piece.turn = not (placed.turned if placed else False)
        self.arrange()

    def swap(self, a: Placed, b: Placed) -> None:
        """Two photos the same size (either way round) change places."""
        slots = [(p, (p.w, p.h)) for p in (a, b)]
        if sorted(slots[0][1]) != sorted(slots[1][1]):
            self.note.setText("Only photos the same size can swap places (Auto-arrange or Turn for the rest).")
            return
        a.piece, b.piece = b.piece, a.piece
        for p, (w, h) in slots:  # each stood the way its new place needs
            p.turned = (p.piece.width, p.piece.height) != (w, h)
        self._previews()
        self.view.update()

    # ---------------------------------------------------------------- the list beside it (Colour for printing)
    def _fill_side(self) -> None:
        while self.side_layout.count():
            item = self.side_layout.takeAt(0)
            old = item.widget()
            if old is self.check_card:  # (kept: it's put back under Colour for printing)
                continue
            if old is not None:  # gone at once (deleteLater alone left it drawn over the new rows a moment)
                old.hide()
                old.setParent(None)
                old.deleteLater()
        self.names: dict[int, QLabel] = {}
        self.chips: dict[int, QLabel] = {}
        self.sliders: dict[str, QSlider] = {}
        for sheet in (self.sheets[self.current:self.current + 1] if self.saved else self.sheets):
            n = len(sheet.placed)
            card = Card("On this sheet", QLabel("saved sheet" if self.saved else f"{n} photo{'' if n == 1 else 's'}"))
            for p in sheet.placed:
                card.body.addWidget(self._row(p.piece))
            self.side_layout.addWidget(card)
            self.side_layout.addWidget(self._colour_box())
        self.side_layout.addWidget(self.check_card)
        self.check_card.show()
        if self.leftover:
            card = Card("Waiting", QLabel(f"{len(self.leftover)} · still in the basket"))
            card.setToolTip("Drag a waiting photo onto the sheet, or click 📌, and the sheet is arranged again "
                            "around the must-print photos")
            for piece in self.leftover:
                card.body.addWidget(self._waiting_row(piece))
            self.side_layout.addWidget(card)
        self.select(self.view.selected)
        self.side_layout.addStretch(1)

    def _row(self, piece: Piece) -> QWidget:
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        name = QLabel()
        # Long names shortened in the middle (they can't wrap, and pushed the panel wider than its space).
        name.setText(name.fontMetrics().elidedText(os.path.basename(piece.path), Qt.TextElideMode.ElideMiddle, 140))
        name.setMinimumWidth(40)
        name.setToolTip(piece.path + "\n(click to pick it on the sheet)")
        name.setCursor(Qt.CursorShape.PointingHandCursor)
        name.mousePressEvent = lambda _e: self.select(piece)  # type: ignore[method-assign]
        self.names[id(piece)] = name
        if not self.saved:  # (📌 is for arranging a new sheet)
            h.addWidget(self._pin_button(piece, "📌"))
        h.addWidget(self._thumb(piece))
        chip = QLabel()
        chip.setToolTip("Its colour for printing (click the photo to change it)")
        self.chips[id(piece)] = chip
        self._chip(piece)
        h.addWidget(name, 1)
        h.addWidget(chip)
        return row

    # ---------------------------------------------------------------- 📌 Must print (the user's request, 0.7.92)
    def _pin_button(self, piece: Piece, text: str) -> QToolButton:
        pin = QToolButton()
        pin.setText(text)
        pin.setCheckable(True)
        pin.setChecked(piece.must)
        pin.setStyleSheet(PIN_STYLE)
        pin.setToolTip("Must print: on this sheet whatever else fits (click again to let it wait)")
        pin.toggled.connect(lambda on: self.pin(piece, on))
        return pin

    def _thumb(self, piece: Piece) -> QLabel:
        box = QLabel()
        box.setFixedSize(30, 22)
        box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image = self.thumbs.get(piece.path)
        if image is not None:
            box.setPixmap(QPixmap.fromImage(_qimage(image)).scaled(
                30, 22, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        return box

    def _waiting_row(self, piece: Piece) -> QWidget:
        row = _WaitingRow(piece.path)
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(self._pin_button(piece, "📌"))  # (no words: like the sheet's pins, the user's request)
        h.addWidget(self._thumb(piece))
        name = QLabel()
        name.setText(name.fontMetrics().elidedText(os.path.basename(piece.path), Qt.TextElideMode.ElideMiddle, 230))
        name.setToolTip(piece.path + "\n(drag it onto the sheet to print it)")
        name.setMinimumWidth(40)
        h.addWidget(name, 1)
        return row

    def pin(self, piece: Piece, on: bool) -> None:
        """📌 on or off: the sheet arranged again, the must-print photos first."""
        if piece.must == on:
            return
        piece.must = on
        self.arrange()

    def pin_path(self, path: str) -> None:
        piece = next((p for p in self.leftover if p.path == path), None) or \
            next((p for p in self.pieces if p.path == path), None)
        if piece is not None:
            self.pin(piece, True)

    # ---------------------------------------------------------------- Colour for printing (approved mock-up, 0.7.97)
    def _chip(self, piece: Piece) -> None:
        chip = self.chips.get(id(piece))
        if chip is None:
            return
        words = print_sheet.colour_words(piece)
        chip.setText(words or "as it is")
        changed = bool(piece.warmth or piece.tint or piece.contrast or piece.saturation)
        chip.setStyleSheet(CHIP_CHANGED if changed else CHIP_STYLE)

    def _colour_box(self) -> QFrame:
        """Under "On this sheet": the selected photo's brightness, warmth, tint and contrast, for the sheet only."""
        head_row = QWidget()
        head = QHBoxLayout(head_row)
        head.setContentsMargins(0, 0, 0, 0)
        box = Card("Adjustments", head_row)  # (was "Colour for printing": the user's request, 0.7.146)
        box.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)  # (never wider than the panel)
        box.top.layout().setStretch(1, 1)
        v = box.body
        v.setSpacing(2)
        first = True
        self.colour_name = QLabel("")
        self.colour_name.setStyleSheet(DIM_STYLE)
        self.colour_name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.colour_name.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.colour_reset = QPushButton("Reset")
        self.colour_reset.setStyleSheet(RESET_STYLE)
        self.colour_reset.setToolTip("Back to the photo as it is (no change on the sheet)")
        self.colour_reset.clicked.connect(lambda: self._set_colour((0, 0, 0, 0, 0)))
        head.addWidget(self.colour_name, 1)
        head.addWidget(self.colour_reset)
        for key, label, low, high, track, ends in COLOUR_SLIDERS:
            if not first:
                v.addSpacing(SLIDER_GAP)  # (each slider apart from the next: the user's request, 0.7.146)
            first = False
            line = QHBoxLayout()
            name = QLabel(label)
            name.setFixedWidth(84)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(low, high)
            slider.setStyleSheet(SLIDER_STYLE % track)
            slider.setToolTip(f"{label}: {ends[0]} ← → {ends[1]}" if ends else label)
            value = QLabel("0")
            value.setFixedWidth(34)
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            slider.valueChanged.connect(lambda n, k=key, lab=value: self._slid(k, n, lab))
            slider.setProperty("value_label", value)
            line.addWidget(name)
            line.addWidget(slider, 1)
            line.addWidget(value)
            v.addLayout(line)
            if ends:
                words = QHBoxLayout()
                words.setContentsMargins(88, 0, 38, 0)
                for n, word in enumerate(ends):
                    w = QLabel(word)
                    w.setStyleSheet(DIM_STYLE + " font-size: 10px;")
                    words.addWidget(w, 1, Qt.AlignmentFlag.AlignRight if n else Qt.AlignmentFlag.AlignLeft)
                v.addLayout(words)
            self.sliders[key] = slider
        v.addSpacing(SLIDER_GAP)
        self.colour_all = QPushButton("Same for every photo on this sheet")
        self.colour_all.clicked.connect(self._colour_for_all)
        v.addWidget(self.colour_all, 0, Qt.AlignmentFlag.AlignLeft)
        return box

    def _colour_piece(self) -> Piece | None:
        """The selected photo, when it's on the sheet."""
        piece = self.view.selected
        on = any(p.piece is piece for s in self.sheets for p in s.placed)
        return piece if on else None

    def _show_colour(self, piece: Piece | None) -> None:
        if not self.sliders:
            return
        piece = self._colour_piece()
        self._quiet = True
        for key, value in zip(COLOUR_KEYS, piece.colour if piece else (0, 0, 0, 0, 0), strict=True):
            slider = self.sliders[key]
            slider.setValue(value)
            slider.setEnabled(piece is not None)
            slider.property("value_label").setText(f"{value:+d}" if value else "0")
        self._quiet = False
        name = os.path.splitext(os.path.basename(piece.path))[0] if piece else ""
        self.colour_name.setText(self.colour_name.fontMetrics().elidedText(
            name, Qt.TextElideMode.ElideMiddle, 105) if piece else "click a photo")
        self.colour_name.setToolTip(piece.path if piece else "Click a photo on the sheet or in the list to change it")
        self.colour_reset.setEnabled(piece is not None)
        self.colour_all.setEnabled(piece is not None)

    def _slid(self, key: str, value: int, label: QLabel) -> None:
        label.setText(f"{value:+d}" if value else "0")
        piece = self._colour_piece()
        if self._quiet or piece is None:
            return
        values = list(piece.colour)
        values[COLOUR_KEYS.index(key)] = value
        piece.colour = tuple(values)  # type: ignore[assignment]
        self._colour_changed([piece])

    def _set_colour(self, values: tuple[int, ...]) -> None:
        piece = self._colour_piece()
        if piece is not None:
            piece.colour = values
            self._colour_changed([piece])
            self._show_colour(piece)

    def _colour_for_all(self) -> None:
        piece = self._colour_piece()
        if piece is None:
            return
        pieces = [p.piece for s in self.sheets for p in s.placed]
        for other in pieces:
            other.colour = piece.colour
        self._colour_changed(pieces)

    def _colour_changed(self, pieces: list[Piece]) -> None:
        for piece in pieces:
            self._chip(piece)
            self._keep_colour(piece)
        self._previews()
        self.view.update()
        self._save_soon.start()

    def _colour_of(self, path: str) -> tuple[int, ...]:
        """This photo's colour for printing: its own, if set; else brightness as before (every photo starts brighter,
        the user's request: the printer prints dark): its own ☀ amount, else the last used (else BRIGHTER)."""
        kept = getattr(self.media, "print_colour", None)
        own = kept.get(os.path.normcase(path)) if isinstance(kept, dict) else None
        if isinstance(own, list) and len(own) in (4, 5) and all(isinstance(v, int) for v in own):
            return (*own, 0)[:5] if len(own) == 4 else tuple(own)  # (four before 0.7.146: no saturation)
        if self.saved:  # (a saved sheet has its photos' colour in it already: as it is, unless changed here)
            return 0, 0, 0, 0, 0
        return self._brighter_of(path), 0, 0, 0, 0

    def _brighter_of(self, path: str) -> int:
        kept = getattr(self.media, "print_brighter", None)  # (before 0.7.97: the ☀ box's amount)
        value = kept.get(os.path.normcase(path), 0) if isinstance(kept, dict) else 0
        if isinstance(value, int) and 1 <= value <= 100:
            return value
        last = getattr(self.media, "print_brighter_last", 0)
        return last if isinstance(last, int) and 1 <= last <= 100 else print_sheet.BRIGHTER

    def _keep_colour(self, piece: Piece) -> None:
        kept = getattr(self.media, "print_colour", None)
        if not isinstance(kept, dict):
            return
        key = os.path.normcase(piece.path)
        kept.pop(key, None)
        kept[key] = list(piece.colour)  # (newest last)
        while len(kept) > BRIGHTER_KEPT:
            kept.pop(next(iter(kept)))
        if piece.brighter > 0:
            self.media.print_brighter_last = piece.brighter

    def _flush(self) -> None:
        if self._save_soon.isActive():  # (closed right after a change: saved now)
            self._save_soon.stop()
            self._save_settings()

    def hideEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self._flush()
        super().hideEvent(event)

    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]  # noqa: N802
        self._flush()
        super().closeEvent(event)

    def _save_settings(self) -> None:
        try:
            self.media.save()
        except (OSError, AttributeError):
            pass

    # ---------------------------------------------------------------- out
    def _label_of(self, path: str) -> str:
        """The photo's label, by the name of a label view for it ("Mini album") if there is one, else as it is."""
        item = self.photos.model.item(path)
        meta = getattr(item, "meta", None)
        label = getattr(meta, "label", "") or ""
        if item is None and getattr(self.photos, "label_of", None) is not None:  # (a basket photo from elsewhere)
            label = self.photos.label_of(path)
        if not label or label == "None":
            return ""
        folder = os.path.normcase(os.path.dirname(path))
        views = [v for v in getattr(self.media, "photo_views", []) if v.get("label") == label and v.get("name")]
        here = [v for v in views if os.path.normcase(os.path.normpath(v.get("folder", ""))) == folder]
        return (here or views or [{"name": label}])[0]["name"]

    def _week_of(self, path: str) -> str:
        from photo_manager.ui.grid import album_week

        from .layouts import date_taken

        item = self.photos.model.item(path)
        meta = getattr(item, "meta", None)
        taken = meta.date_taken if meta is not None and meta.date_taken is not None else date_taken(path)
        if taken is None:
            return ""
        return f"Week {album_week(taken.date(), getattr(self.photos.settings, 'week_start', 'sunday'))[1]}"

    def save_sheets(self) -> list[str]:
        folder = self.media.print_folder
        if not os.path.isdir(folder):
            QMessageBox.warning(self, "Print sheet", f"The Project Life folder isn't there:\n{folder}")
            return []
        saved = []
        self.setCursor(Qt.CursorShape.WaitCursor)
        try:
            for n, sheet in enumerate(self.sheets, start=1):
                # named after every week on it ("Week 33, Week 34 - Sheet 1.jpg"), not just the first photo's
                saved.append(print_sheet.save(sheet, folder, print_sheet.sheet_name(print_sheet.sheet_weeks(sheet), n),
                                              "D", "D", self.picks))
        finally:
            self.unsetCursor()
        self.note.setText("Saved " + ", ".join(os.path.basename(p) for p in saved) + f" in {folder}")
        self._out_of_basket()
        self._offer_next()
        return saved

    def _offer_next(self) -> None:
        """Done with this sheet: Next sheet shows while photos are waiting."""
        left = len(self.leftover)
        self.next_sheet_btn.setText(f"▶ Next sheet ({left} waiting)")
        self.next_sheet_btn.setVisible(bool(left))
        if left:
            self.next_sheet_btn.setDefault(True)

    def next_sheet(self) -> None:
        """The photos on this sheet are done: the waiting ones are arranged on a new sheet."""
        done = {id(p.piece) for s in self.sheets for p in s.placed}
        self.pieces = [p for p in self.pieces if id(p) not in done]
        self.next_sheet_btn.hide()
        self.print_btn.setDefault(True)
        self.note.setText("")
        self.arrange()

    def _out_of_basket(self) -> None:
        """The photos on the sheet leave the Print sheet basket; the ones left over stay for the next sheet."""
        basket = getattr(self.photos, "basket", None)
        if basket is not None:
            basket.printed([p.piece.path for s in self.sheets for p in s.placed])

    def print_sheets(self) -> None:
        printer = self._printer("Print sheet")  # the whole paper: the arrangement centred on it, real size
        if not ask_printer(printer, self, self.media):
            return
        self.print_to(printer)

    def print_to(self, printer) -> bool:  # type: ignore[no-untyped-def]
        from PySide6.QtGui import QPageLayout
        from PySide6.QtPrintSupport import QPrinter

        painter = QPainter()
        self.setCursor(Qt.CursorShape.WaitCursor)
        try:
            for n, sheet in enumerate(self.sheets):
                printer.setPageOrientation(QPageLayout.Orientation.Landscape if sheet.landscape
                                           else QPageLayout.Orientation.Portrait)
                if n == 0:
                    if not painter.begin(printer):
                        raise OSError("The printer couldn't start")
                elif not printer.newPage():
                    raise OSError("The printer couldn't start a new page")
                image = _qimage(print_sheet.to_printer(
                    print_sheet.render(sheet, picks=self.picks),
                    self.media.printer_profile))
                # The whole paper, in the printer's own pixels: the sheet (8.5 × 11 in) fills it exactly, so every
                # photo prints at its real size.
                painter.drawImage(printer.paperRect(QPrinter.Unit.DevicePixel), image)
        except OSError as exc:
            QMessageBox.warning(self, "Print sheet", f"Not printed: {exc}")
            return False
        finally:
            if painter.isActive():
                painter.end()
            self.unsetCursor()
        if self.saved:
            self.note.setText(f"Sent {len(self.sheets)} saved sheet{'s' if len(self.sheets) != 1 else ''} to the "
                              "printer.")
            return True
        self.mark_printed([p.piece.path for s in self.sheets for p in s.placed])
        self._out_of_basket()
        self.note.setText(f"Sent {len(self.sheets)} sheet{'s' if len(self.sheets) != 1 else ''} to the printer; "
                          "the print copies have a 🖨 now."
                          + (" ▶ Next sheet puts the waiting photos on a new one." if self.leftover else ""))
        self._offer_next()
        return True

    def _printer(self, name: str):  # type: ignore[no-untyped-def]
        return kept_printer(name, self.media)

    # ---------------------------------------------------------------- colours to check
    def _fill_colours(self) -> None:
        while self.colours_layout.count():
            item = self.colours_layout.takeAt(0)
            old = item.widget()
            if old is not None:  # gone at once (deleteLater alone left it drawn over the new rows a moment)
                old.hide()
                old.setParent(None)
                old.deleteLater()
        tip = "Used when printing and saving; the screen shows the photos as they are"
        for pick in self.picks:
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            h.addWidget(_swatch("#%02x%02x%02x" % tuple(pick.rgb)))
            source = self.fontMetrics().elidedText(pick.source, Qt.TextElideMode.ElideMiddle, 130)
            label = QLabel(f"{pick.name}" + (f"<br><small>from {source}</small>" if pick.source else ""))
            label.setToolTip(pick.source)
            label.setWordWrap(True)
            label.setMinimumWidth(60)
            h.addWidget(label, 1)
            a, g = pick.sides()
            shade = _letters(pick.shade, f"Shade: A more {a} … G more {g}. {tip}")
            strength = _letters(pick.strength, f"Strength: A duller … G brighter. {tip}")
            shade.currentIndexChanged.connect(lambda _i, p=pick, b=shade: self._set_pick(p, "shade", b.currentData()))
            strength.currentIndexChanged.connect(
                lambda _i, p=pick, b=strength: self._set_pick(p, "strength", b.currentData()))
            for caption, box in (("shade", shade), ("strength", strength)):
                col = QVBoxLayout()
                small = QLabel(caption)
                small.setStyleSheet("color: palette(placeholder-text); font-size: 10px;")
                col.addWidget(small)
                col.addWidget(box)
                h.addLayout(col)
            remove = QToolButton(text="✕")
            remove.setAutoRaise(True)
            remove.setToolTip("Stop checking this colour")
            remove.clicked.connect(lambda _c=False, p=pick: self._remove_pick(p))
            h.addWidget(remove)
            self.colours_layout.addWidget(row)
        self.pick_btn.setEnabled(len(self.picks) < print_sheet.MAX_PICKS)
        self.check_btn.setEnabled(bool(self.picks))
        self.check_btn.setToolTip("Print a test page (its own page, not the sheet): each picked colour in seven "
                                  "versions A–G, to see which looks right on your paper" if self.picks else
                                  "Pick a colour first (＋ Pick colour, then click it in a photo on the sheet)")
        if not self.picks:
            hint = QLabel("Pick colours your printer gets wrong (greys, browns, purples…) with ＋ Pick colour.")
            hint.setWordWrap(True)
            hint.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")
            self.colours_layout.addWidget(hint)

    def _save_picks(self) -> None:
        self.media.check_colours = [p.to_dict() for p in self.picks]

    def _set_pick(self, pick: print_sheet.Pick, field: str, value: str) -> None:
        setattr(pick, field, value)
        self._save_picks()

    def _remove_pick(self, pick: print_sheet.Pick) -> None:
        self.picks = [p for p in self.picks if p is not pick]
        self._save_picks()
        self._fill_colours()

    def _eyedropper(self, on: bool) -> None:
        self.view.eyedropper = on
        self.view.setCursor(Qt.CursorShape.CrossCursor if on else Qt.CursorShape.ArrowCursor)
        if on:
            self.note.setText("Click a colour your printer gets wrong, in a photo on the sheet.")

    def _picked_colour(self, placed: Placed, u: float, v: float) -> None:
        """The eyedropper clicked a photo at (u, v) of it as shown: the colour there (a small spot's average)."""
        fx, fy = (1 - v, u) if placed.turned else (u, v)  # (shown turned: ROTATE_90, back to the photo's own)
        image = self.thumbs.get(placed.piece.path)
        if image is None:
            return
        x, y = round(fx * (image.width - 1)), round(fy * (image.height - 1))
        spot = image.crop((max(0, x - 2), max(0, y - 2), x + 3, y + 3)).resize((1, 1), Image.Resampling.BOX)
        rgb = tuple(spot.convert("RGB").getpixel((0, 0)))
        pick = print_sheet.Pick(rgb, print_sheet.colour_name(rgb), os.path.basename(placed.piece.path),
                                placed.piece.path, fx, fy)
        self.picks.append(pick)
        self._save_picks()
        self.pick_btn.setChecked(False)
        self._fill_colours()
        self.note.setText(f"Added {pick.name.lower()} from {pick.source}: print the 🎨 Colour check to choose its "
                          "letters.")

    def _profile_chosen(self, _index: int) -> None:
        self.media.printer_profile = self.profile_box.currentData() or ""
        self._profile_note()

    def _profile_note(self) -> None:
        if self.media.printer_profile:
            self.note.setText(f"Printing with {os.path.basename(self.media.printer_profile)}: in the Canon print "
                              "dialog turn its colour correction off (Main → Color/Intensity: Manual → Set… → "
                              "Matching → Color Correction: None), and choose Matte Photo Paper.")

    def print_colour_check(self) -> None:
        printer = self._printer("Colour check")
        if not ask_printer(printer, self, self.media):
            return
        # With photos on the sheet: pieces of them (their greyest and brownest parts); else the plain swatches.
        on_sheet = [p.piece.path for sheet in self.sheets for p in sheet.placed]
        self.setCursor(Qt.CursorShape.WaitCursor)
        try:
            check = print_sheet.colour_check(on_sheet, self.picks)
        finally:
            self.unsetCursor()
        page = print_sheet.to_printer(check, self.media.printer_profile)
        if self.print_page(printer, page, landscape=True):
            self.note.setText("Colour check sent. On the paper, find the column whose greys look most like true "
                              "greys, and the one whose browns look right, and choose those letters here.")

    def print_page(self, printer, image: Image.Image, landscape: bool) -> bool:  # type: ignore[no-untyped-def]
        from PySide6.QtGui import QPageLayout
        from PySide6.QtPrintSupport import QPrinter

        printer.setPageOrientation(QPageLayout.Orientation.Landscape if landscape
                                   else QPageLayout.Orientation.Portrait)
        painter = QPainter()
        if not painter.begin(printer):
            QMessageBox.warning(self, "Print sheet", "The printer couldn't start.")
            return False
        try:
            painter.drawImage(printer.paperRect(QPrinter.Unit.DevicePixel), _qimage(image))
        finally:
            painter.end()
        return True

    def mark_printed(self, paths: list[str]) -> None:
        """🖨 on the print copies (written by ExifTool on Photos' file thread, the files' dates kept)."""
        from photo_manager.core.metadata import PRINTED_MARK

        et = getattr(self.photos, "et", None)
        if et is None or not paths:
            return
        value = f"{PRINTED_MARK} {date.today():%Y-%m-%d}"

        def work() -> None:
            for path in paths:
                et.write(path, ["-P", f"-XMP-photoshop:Instructions={value}"])

        self.photos.bg.run(work, lambda _r, _e: self.photos._load_meta(paths))


def open_print_sheet(photos, media) -> None:  # type: ignore[no-untyped-def]
    """Photos' 🖨 Print sheet (Ctrl+P): the selected pictures (print copies). With none selected it opens all the
    same (for the colour check and the printer settings), with nothing on the sheet. Saved sheets selected: shown
    here to print again as they are (with Colour for printing and the printer profile; the user's request)."""
    paths = [p for p in photos.grid.selected_paths() if photos.model.item(p) and photos.model.item(p).kind == "image"]
    sheets = [p for p in paths if print_sheet.looks_like_sheet(p)]
    basket = getattr(photos, "basket", None)
    if basket is not None and not sheets:  # the Print sheet basket's photos, from any folder, then the selected
        waiting = [p for p in basket.paths() if not print_sheet.is_sheet(p)]
        chosen = {os.path.normcase(p) for p in waiting}
        paths = waiting + [p for p in paths if os.path.normcase(p) not in chosen]
    if sheets:
        if len(sheets) < len(paths):
            QMessageBox.information(photos, "Print sheet", "Select either saved sheets (to print them again) or "
                                    "print copies (to make a new sheet), not both.")
            return
        paths = sheets
    window = PrintSheetWindow(photos, media, paths, saved=bool(sheets))
    window.setWindowState(Qt.WindowState.WindowMaximized)
    window.exec()



def _letters(value: str, tip: str) -> QComboBox:
    box = QComboBox()
    for letter in print_sheet.COLOUR_LETTERS:
        box.addItem(letter, letter)
    box.setCurrentIndex(max(0, box.findData(value)))
    box.setToolTip(tip + " (the colour check's column that looked right; D = as it is)")
    return box


def _swatch(colour: str) -> QLabel:
    sw = QLabel()
    sw.setFixedSize(22, 22)
    sw.setStyleSheet(f"background: {colour}; border: 1px solid #555; border-radius: 3px;")
    return sw
