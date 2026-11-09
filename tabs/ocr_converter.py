"""TIFF ➔ searchable PDF + editable Word, for scanned Japanese warehouse orders (General Tools tab).

Flow: TIFF page -> DPI fix, deskew, orientation, clean-up -> PP-OCR -> page model
      -> searchable PDF + Word + report.json

Output, per TIFF:
  <name>.searchable.pdf  Original scan, unresampled, with an invisible text layer. Rotation and skew
                         are a page transform, so the pixels stay identical to the TIFF.
  <name>.docx            Real text and tables. "fixed" keeps positions but does not reflow; "flow" is
                         a normal document, less exact.
  <name>.report.json     Per page: rotation, skew, confidence, tables, doubtful words, warnings.

Setup:
  pip install numpy opencv-python-headless onnxruntime reportlab python-docx
  Models go in driver/ocr_models/ (or OCR_MODELS): PP-OCRv6_rec_small.onnx and PP-OCRv6_det_small.onnx,
  Apache-2.0, taken from the rapidocr package's models folder. rapidocr itself is not needed. On hard
  Japanese scans these clearly beat every Tesseract model. PyMuPDF is deliberately not used: Smart App
  Control blocks its DLL on this machine.

Review: on hard test scans about 80% of the wrong fields were flagged, so an empty review list does not
prove the numbers are right. Check quantities against the scan or the order's arithmetic.

Known limits: only tables with printed rules become Word tables; a borderless table comes out as
positioned text. Vertical Japanese and handwriting are not handled. Rare kanji missing from the
model's dictionary, such as 鯵 or 凧, cannot be read correctly. Bold, italics and exact typefaces are not
recovered: all text uses Arial and MS Gothic. Text overlapping a seal may be misread, and the seal may
be partly lost in Word; the PDF is unaffected.
"""
from __future__ import annotations

import io
import json
import logging
import math
import os
import queue
import re
import sys
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from tkinter import filedialog, messagebox
from xml.sax.saxutils import escape

import customtkinter as ctk
from PIL import Image, ImageFont, ImageSequence

log = logging.getLogger(__name__)


def load_backend() -> None:
    """Import the heavy libraries on first use, off the UI thread.

    Every tool is created when the app starts. Importing these at the top would add over a second
    to each launch, and one missing or blocked DLL would stop the whole app from opening.
    """
    global cv2, np, ImageReader, pdfmetrics, TTFont, canvas
    global Document, WD_SECTION, parse_xml, nsdecls, qn, Pt, Twips
    global ort
    import cv2
    import numpy as np
    import onnxruntime as ort
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls, qn
    from docx.shared import Pt, Twips
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas


# --- Page model. Every coordinate is in work pixels: the upright, deskewed, square-DPI image
# held by PreparedPage (origin top-left, y down).


BBox = tuple[float, float, float, float]  # x0, y0, x1, y1


def is_cjk(ch: str) -> bool:
    o = ord(ch)
    return (
        0x2E80 <= o <= 0x9FFF  # radicals, kana, CJK symbols, ideographs
        or 0x2460 <= o <= 0x24FF  # circled digits
        or 0xF900 <= o <= 0xFAFF
        or 0xFF00 <= o <= 0xFFEF  # full/half-width forms
        or 0x20000 <= o <= 0x2FFFF
    )


def union_bbox(boxes) -> BBox:
    boxes = list(boxes)
    return (
        min(b[0] for b in boxes), min(b[1] for b in boxes),
        max(b[2] for b in boxes), max(b[3] for b in boxes),
    )


@dataclass
class Word:
    text: str
    bbox: BBox
    conf: float = 100.0


def needs_space(left: Word, right: Word) -> bool:
    """A space only where the scan shows one. OCR also splits "4,200" and CJK runs into words."""
    if is_cjk(left.text[-1]) and is_cjk(right.text[0]):
        return False
    gap = right.bbox[0] - left.bbox[2]
    height = max(left.bbox[3] - left.bbox[1], right.bbox[3] - right.bbox[1], 1.0)
    return gap >= 0.22 * height


@dataclass
class Line:
    words: list[Word]

    @property
    def text(self) -> str:
        """Join words, without the spurious spaces OCR puts between CJK characters."""
        out = ""
        previous: Word | None = None
        for word in self.words:
            if previous is not None and needs_space(previous, word):
                out += " "
            out += word.text
            previous = word
        return out

    @property
    def bbox(self) -> BBox:
        return union_bbox(w.bbox for w in self.words)


@dataclass
class Cell:
    row: int
    col: int
    row_span: int
    col_span: int
    bbox: BBox
    lines: list[Line] = field(default_factory=list)
    borders: tuple[bool, bool, bool, bool] = (True, True, True, True)  # top right bottom left
    shade: str | None = None  # hex fill such as "D9D9D9"

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


@dataclass
class Table:
    bbox: BBox
    col_edges: list[float]  # len == columns + 1
    row_edges: list[float]  # len == rows + 1
    cells: list[Cell] = field(default_factory=list)


@dataclass
class Figure:
    """Non-text ink kept as a picture: seals, logos, signatures."""
    bbox: BBox
    png: bytes


@dataclass
class PreparedPage:
    index: int
    original: Image.Image  # the untouched TIFF frame: this is what the PDF embeds
    dpi_x: float
    dpi_y: float
    work_dpi: int
    gray: np.ndarray  # upright, deskewed, square DPI
    ink: np.ndarray  # cleaned binary mask of the same size, 255 = ink
    transform: np.ndarray  # 3x3: original pixel -> work pixel
    rotation: int = 0  # clockwise correction applied, in degrees
    skew: float = 0.0  # counter-clockwise correction applied, in degrees
    warnings: list[str] = field(default_factory=list)

    @property
    def size(self) -> tuple[int, int]:
        return self.gray.shape[1], self.gray.shape[0]

    @property
    def scale_pt(self) -> float:
        """PDF points per work pixel."""
        return 72.0 / self.work_dpi


@dataclass
class PageResult:
    page: PreparedPage
    lines: list[Line] = field(default_factory=list)  # text outside tables
    tables: list[Table] = field(default_factory=list)
    figures: list[Figure] = field(default_factory=list)
    error: str | None = None

    def all_lines(self):
        yield from self.lines
        for table in self.tables:
            for cell in table.cells:
                yield from cell.lines

    def all_words(self):
        for line in self.all_lines():
            yield from line.words


# --- Preprocessing: TIFF frame -> upright, deskewed, square-DPI image plus a cleaned ink mask.
# The original frame is never modified. Each step is recorded in ``transform``, so the PDF can
# apply the correction as a page transform and keep the scanned pixels bit-identical.


WORK_DPI = 300
MIN_USABLE_DPI = 150  # below this, recognition accuracy drops sharply: warn the user


def resolve_dpi(frame: Image.Image) -> tuple[float, float, str | None]:
    """Return (x_dpi, y_dpi, warning). Missing or absurd tags are common on fax/MFP output."""
    x, y = (frame.info.get("dpi") or (0, 0))[:2]
    x, y = float(x or 0), float(y or 0)
    if x >= 50 and y >= 50:
        return x, y, None
    w, h = frame.size
    if 1600 <= w <= 1800 and h < 1400:  # G3 "standard" fax: 204x98 with non-square pixels
        return 204.0, 98.0, "Thiếu thông tin DPI: giả định fax chuẩn 204x98"
    guess = max(w, h) / 11.69  # assume A4
    return guess, guess, f"Thiếu thông tin DPI: giả định khổ A4, khoảng {guess:.0f} dpi"


def iter_frames(path: str | Path) -> Iterator[Image.Image]:
    with Image.open(path) as tif:
        for frame in ImageSequence.Iterator(tif):
            copy = frame.copy()
            copy.info = dict(frame.info)
            yield copy


def to_gray(frame: Image.Image) -> np.ndarray:
    if frame.mode in ("I;16", "I;16B", "I;16L", "I"):
        arr = np.asarray(frame, dtype=np.float32)
        peak = float(arr.max()) or 1.0
        return (arr * 255.0 / peak).astype(np.uint8)
    return np.asarray(frame.convert("L"), dtype=np.uint8).copy()


def _flatten_and_binarize(gray: np.ndarray, dpi: int) -> np.ndarray:
    """Return a 255=ink mask, after removing uneven lighting and scanner shadows."""
    k = max(9, (dpi // 16) | 1)
    small = cv2.resize(gray, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    background = cv2.morphologyEx(small, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    background = cv2.resize(background, (gray.shape[1], gray.shape[0]), interpolation=cv2.INTER_LINEAR)
    flat = np.clip(gray.astype(np.float32) * 255.0 / np.maximum(background, 1), 0, 255).astype(np.uint8)
    # A 3px median removes salt-and-pepper noise that would otherwise skew the Otsu threshold.
    _, ink = cv2.threshold(cv2.medianBlur(flat, 3), 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    return ink


def _clean_ink(ink: np.ndarray, dpi: int) -> np.ndarray:
    """Drop speckle and the black strips scanners leave along the paper edge."""
    h, w = ink.shape
    n, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    speck_area = max(2, int((dpi / 150) ** 2))
    keep = np.ones(n, dtype=bool)
    keep[0] = False
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        touches_edge = x == 0 or y == 0 or x + bw == w or y + bh == h
        if area <= speck_area or (touches_edge and (bw >= 0.3 * w or bh >= 0.3 * h)):
            keep[i] = False
    return (keep[labels] * 255).astype(np.uint8)


def estimate_skew(ink: np.ndarray, dpi: int, limit: float = 8.0) -> float:
    """Return the counter-clockwise rotation (degrees) that best straightens the page.

    Scores row *and* column projections, so it works before the page's 90-degree
    orientation is known.
    """
    scale = min(1.0, 100.0 / dpi)
    small = cv2.resize(ink, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    h, w = small.shape
    if cv2.countNonZero(small) < 50:
        return 0.0
    centre = (w / 2, h / 2)

    def score(angle: float) -> float:
        m = cv2.getRotationMatrix2D(centre, float(angle), 1.0)
        turned = cv2.warpAffine(small, m, (w, h), flags=cv2.INTER_NEAREST).astype(np.float64)
        return float(
            (np.diff(turned.sum(axis=1)) ** 2).sum() + (np.diff(turned.sum(axis=0)) ** 2).sum()
        )

    best = max(np.arange(-limit, limit + 0.01, 0.5), key=score)
    return float(max(np.arange(best - 0.5, best + 0.5, 0.05), key=score))


def _rotation_matrix(size: tuple[int, int], angle: float) -> tuple[np.ndarray, tuple[int, int]]:
    """Rotation about the centre with the canvas expanded, so no corner is clipped."""
    w, h = size
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    c, s = abs(m[0, 0]), abs(m[0, 1])
    new_w, new_h = int(round(w * c + h * s)), int(round(w * s + h * c))
    m[0, 2] += new_w / 2 - w / 2
    m[1, 2] += new_h / 2 - h / 2
    return m, (new_w, new_h)


def _fit_to_scan_size(m, size, ink, scan_size):
    """Keep the scan's own page size unless content would fall outside it.

    Expanding is only needed when ink reaches the corners. Otherwise a slightly skewed A4
    page would come out wider than A4 and print badly from Word.
    """
    w, h = size
    sw, sh = scan_size
    left, top = (w - sw) // 2, (h - sh) // 2
    outside = cv2.countNonZero(ink) - cv2.countNonZero(ink[top:top + sh, left:left + sw])
    if outside > 50:
        return m, size, ink
    m = m.copy()
    m[0, 2] -= left
    m[1, 2] -= top
    return m, scan_size, ink[top:top + sh, left:left + sw]


def rotate_quarter(page: PreparedPage, clockwise_turns: int) -> None:
    """Rotate a prepared page in place by a multiple of 90 degrees."""
    k = clockwise_turns % 4
    if not k:
        return
    code = {1: cv2.ROTATE_90_CLOCKWISE, 2: cv2.ROTATE_180, 3: cv2.ROTATE_90_COUNTERCLOCKWISE}[k]
    w, h = page.size
    q = {
        1: [[0, -1, h], [1, 0, 0], [0, 0, 1]],
        2: [[-1, 0, w], [0, -1, h], [0, 0, 1]],
        3: [[0, 1, 0], [-1, 0, w], [0, 0, 1]],
    }[k]
    page.gray = cv2.rotate(page.gray, code)
    page.ink = cv2.rotate(page.ink, code)
    page.transform = np.array(q, dtype=np.float64) @ page.transform
    page.rotation = (page.rotation + 90 * k) % 360


def prepare_frame(
    frame: Image.Image,
    index: int,
    orienter: Callable[[PreparedPage], int] | None = None,
    work_dpi: int = WORK_DPI,
) -> PreparedPage:
    dpi_x, dpi_y, warning = resolve_dpi(frame)
    warnings = [warning] if warning else []
    if min(dpi_x, dpi_y) < MIN_USABLE_DPI:
        warnings.append(f"Độ phân giải thấp ({dpi_x:.0f}x{dpi_y:.0f} dpi): hãy kiểm tra kỹ nội dung OCR")

    gray = to_gray(frame)
    sx, sy = work_dpi / dpi_x, work_dpi / dpi_y
    interp = cv2.INTER_CUBIC if max(sx, sy) > 1 else cv2.INTER_AREA
    gray = cv2.resize(gray, None, fx=sx, fy=sy, interpolation=interp)
    transform = np.diag([sx, sy, 1.0])

    ink = _clean_ink(_flatten_and_binarize(gray, work_dpi), work_dpi)
    skew = estimate_skew(ink, work_dpi)
    if abs(skew) >= 0.05:
        m, size = _rotation_matrix((gray.shape[1], gray.shape[0]), skew)
        turned_ink = cv2.warpAffine(ink, m, size, flags=cv2.INTER_NEAREST, borderValue=0)
        m, size, turned_ink = _fit_to_scan_size(m, size, turned_ink, (gray.shape[1], gray.shape[0]))
        gray = cv2.warpAffine(gray, m, size, flags=cv2.INTER_CUBIC, borderValue=255)
        ink = turned_ink
        transform = np.vstack([m, [0, 0, 1]]) @ transform
    else:
        skew = 0.0

    page = PreparedPage(
        index=index, original=frame, dpi_x=dpi_x, dpi_y=dpi_y, work_dpi=work_dpi,
        gray=gray, ink=ink, transform=transform, skew=skew, warnings=warnings,
    )
    if orienter is not None:
        rotate_quarter(page, orienter(page))
    return page


def render_color(page: PreparedPage) -> np.ndarray:
    """The original frame warped into work coordinates in RGB, for cropping seals in colour."""
    rgb = np.asarray(page.original.convert("RGB"))
    w, h = page.size
    return cv2.warpAffine(rgb, page.transform[:2], (w, h), flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255))


# --- Fonts and text measurement, shared by the PDF text layer and the Word builder.


_FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"

# Arial covers Latin and Vietnamese, MS Gothic covers Japanese. Both ship with Windows.
FONT_LATIN = ("Arial", os.environ.get("OCR_FONT_LATIN", str(_FONT_DIR / "arial.ttf")))
FONT_CJK = ("MS Gothic", os.environ.get("OCR_FONT_CJK", str(_FONT_DIR / "msgothic.ttc")))


@lru_cache(maxsize=2)
def _measuring_font(path: str) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, 100)


def split_runs(text: str) -> list[tuple[bool, str]]:
    """Split text into (is_cjk, run) pieces so each piece can use a font that has its glyphs."""
    runs: list[tuple[bool, str]] = []
    for ch in text:
        cjk = is_cjk(ch)
        if ch == " " and runs:
            cjk = runs[-1][0]
        if runs and runs[-1][0] == cjk:
            runs[-1] = (cjk, runs[-1][1] + ch)
        else:
            runs.append((cjk, ch))
    return runs


def text_width_pt(text: str, size_pt: float) -> float:
    """Width of ``text`` when set at ``size_pt`` in the Word/PDF font pair."""
    total = 0.0
    for cjk, run in split_runs(text):
        total += _measuring_font(FONT_CJK[1] if cjk else FONT_LATIN[1]).getlength(run) * size_pt / 100.0
    return total


def estimate_font_pt(text: str, height_pt: float) -> float:
    """Convert an ink height into an em size. Digits and capitals have no descenders."""
    has_lower = any(c.islower() or c in "gjpqy" for c in text)
    has_cjk = any(is_cjk(c) for c in text)
    ratio = 0.92 if has_cjk else (0.95 if has_lower else 0.72)
    return height_pt / ratio


# --- Layout analysis: ruled-table detection, cell styling, figure capture.


def _cluster(values: list[float], tol: float) -> list[float]:
    groups: list[list[float]] = []
    for value in sorted(values):
        if groups and value - groups[-1][-1] <= tol:
            groups[-1].append(value)
        else:
            groups.append([value])
    return [float(np.mean(g)) for g in groups]


def line_masks(ink: np.ndarray, dpi: int) -> tuple[np.ndarray, np.ndarray]:
    """Long straight strokes only; ordinary character strokes are shorter than the kernel."""
    length = max(25, int(dpi * 0.3))
    bridge = max(3, dpi // 40)  # closes fax dropouts, so a broken rule still reads as one line
    horiz = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((1, bridge), np.uint8))
    horiz = cv2.morphologyEx(horiz, cv2.MORPH_OPEN, np.ones((1, length), np.uint8))
    vert = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((bridge, 1), np.uint8))
    vert = cv2.morphologyEx(vert, cv2.MORPH_OPEN, np.ones((length, 1), np.uint8))
    return horiz, vert


def _coverage(mask: np.ndarray, x0: int, y0: int, x1: int, y1: int, pad: int) -> float:
    """Fraction of the segment (x0,y0)-(x1,y1) with line ink within +-pad pixels."""
    if y0 == y1:  # horizontal segment
        band = mask[max(0, y0 - pad):y0 + pad + 1, x0:x1]
        return float(band.any(axis=0).mean()) if band.size else 0.0
    band = mask[y0:y1, max(0, x0 - pad):x0 + pad + 1]
    return float(band.any(axis=1).mean()) if band.size else 0.0


def _segment_centres(mask: np.ndarray, axis: int) -> list[float]:
    """Centre coordinate of each straight segment, across the direction it runs in."""
    n, _, _, centroids = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    return [float(centroids[i][axis]) for i in range(1, n)]


def _merge_close_edges(edges: list[float], gap: float) -> list[float]:
    """Collapse double rules: two edges too close together to hold any text."""
    kept = [edges[0]]
    for edge in edges[1:]:
        if edge - kept[-1] >= gap:
            kept.append(edge)
        elif edge == edges[-1]:
            kept[-1] = edge  # keep the table's true outer edge
    return kept


def detect_tables(ink: np.ndarray, dpi: int) -> list[Table]:
    """Find ruled tables, including merged cells, from the page's line structure."""
    horiz, vert = line_masks(ink, dpi)
    tol = max(3, dpi // 40)
    grid = cv2.dilate(cv2.bitwise_or(horiz, vert), np.ones((tol, tol), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(grid, connectivity=8)
    tables: list[Table] = []
    min_gap = dpi * 0.07

    for i in range(1, n):
        x, y, w, h, _ = stats[i]
        if w < dpi * 0.5 or h < dpi * 0.15:
            continue
        region = labels[y:y + h, x:x + w] == i
        col_edges = [x + v for v in _cluster(_segment_centres((vert[y:y + h, x:x + w] > 0) & region, 0), tol)]
        row_edges = [y + v for v in _cluster(_segment_centres((horiz[y:y + h, x:x + w] > 0) & region, 1), tol)]
        if len(col_edges) < 2 or len(row_edges) < 2:
            continue  # a lone rule or underline is not a table
        table = _build_table(
            horiz, vert, _merge_close_edges(col_edges, min_gap), _merge_close_edges(row_edges, min_gap), tol,
        )
        if table:
            tables.append(table)
    return sorted(tables, key=lambda t: (t.bbox[1], t.bbox[0]))


def _build_table(horiz, vert, col_edges, row_edges, tol) -> Table | None:
    rows, cols = len(row_edges) - 1, len(col_edges) - 1
    if rows < 1 or cols < 1:
        return None

    parent = list(range(rows * cols))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    # Two neighbouring grid squares with no rule between them belong to one merged cell.
    ix = [int(round(v)) for v in col_edges]
    iy = [int(round(v)) for v in row_edges]
    for r in range(rows):
        for c in range(cols):
            if c + 1 < cols and _coverage(vert, ix[c + 1], iy[r], ix[c + 1], iy[r + 1], tol) < 0.5:
                parent[find(r * cols + c)] = find(r * cols + c + 1)
            if r + 1 < rows and _coverage(horiz, ix[c], iy[r + 1], ix[c + 1], iy[r + 1], tol) < 0.5:
                parent[find(r * cols + c)] = find((r + 1) * cols + c)

    groups: dict[int, list[tuple[int, int]]] = {}
    for r in range(rows):
        for c in range(cols):
            groups.setdefault(find(r * cols + c), []).append((r, c))

    cells: list[Cell] = []
    for members in groups.values():
        r0, c0 = min(m[0] for m in members), min(m[1] for m in members)
        r1, c1 = max(m[0] for m in members), max(m[1] for m in members)
        if len(members) != (r1 - r0 + 1) * (c1 - c0 + 1):
            # An L-shaped merge cannot exist in a Word table, so keep the squares separate.
            for r, c in members:
                cells.append(Cell(r, c, 1, 1, (col_edges[c], row_edges[r], col_edges[c + 1], row_edges[r + 1])))
            continue
        cells.append(Cell(
            r0, c0, r1 - r0 + 1, c1 - c0 + 1,
            (col_edges[c0], row_edges[r0], col_edges[c1 + 1], row_edges[r1 + 1]),
        ))
    cells.sort(key=lambda cell: (cell.row, cell.col))
    bbox = (col_edges[0], row_edges[0], col_edges[-1], row_edges[-1])
    return Table(bbox, list(col_edges), list(row_edges), cells)


def style_cells(page: PreparedPage, tables: list[Table]) -> None:
    """Read each cell's visible borders and background shade from the scan."""
    horiz, vert = line_masks(page.ink, page.work_dpi)
    tol = max(3, page.work_dpi // 40)
    for table in tables:
        for cell in table.cells:
            x0, y0, x1, y1 = (int(round(v)) for v in cell.bbox)
            cell.borders = (
                _coverage(horiz, x0, y0, x1, y0, tol) >= 0.5,
                _coverage(vert, x1, y0, x1, y1, tol) >= 0.5,
                _coverage(horiz, x0, y1, x1, y1, tol) >= 0.5,
                _coverage(vert, x0, y0, x0, y1, tol) >= 0.5,
            )
            inset = max(tol * 2, 4)
            patch = page.gray[y0 + inset:y1 - inset, x0 + inset:x1 - inset]
            if patch.size:
                level = int(np.median(patch))
                if 150 <= level < 238:  # lighter is paper; darker is usually noise or a solid block
                    cell.shade = f"{level:02X}{level:02X}{level:02X}"


def extract_figures(result: PageResult) -> list[Figure]:
    """Ink that is neither recognised text nor table rules is a seal, logo or signature."""
    page = result.page
    dpi = page.work_dpi
    residual = page.ink.copy()
    pad = max(2, dpi // 100)
    for word in result.all_words():
        x0, y0, x1, y1 = (int(round(v)) for v in word.bbox)
        residual[max(0, y0 - pad):y1 + pad, max(0, x0 - pad):x1 + pad] = 0

    horiz, vert = line_masks(page.ink, dpi)
    rules = cv2.dilate(cv2.bitwise_or(horiz, vert), np.ones((pad * 2 + 1, pad * 2 + 1), np.uint8))
    residual[rules > 0] = 0

    joined = cv2.dilate(residual, np.ones((dpi // 15, dpi // 15), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(joined, connectivity=8)
    figures: list[Figure] = []
    color: np.ndarray | None = None
    min_side = dpi * 0.2
    min_ink = (dpi * 0.08) ** 2  # ignores the leftover strokes of characters OCR missed
    for i in range(1, n):
        x, y, w, h, _ = stats[i]
        if w < min_side or h < min_side:
            continue
        member = labels[y:y + h, x:x + w] == i
        if int(np.count_nonzero(residual[y:y + h, x:x + w][member])) < min_ink:
            continue
        if color is None:
            color = render_color(page)
        ok, png = cv2.imencode(".png", cv2.cvtColor(color[y:y + h, x:x + w], cv2.COLOR_RGB2BGR))
        if ok:
            figures.append(Figure((float(x), float(y), float(x + w), float(y + h)), png.tobytes()))
    return figures


# --- Searchable PDF: the original scan, unresampled, with an invisible selectable text layer.


_PDF_LATIN, _PDF_CJK = "OcrLatin", "OcrCjk"
_registered = False


def _register_fonts() -> None:
    global _registered
    if not _registered:
        pdfmetrics.registerFont(TTFont(_PDF_LATIN, FONT_LATIN[1]))
        pdfmetrics.registerFont(TTFont(_PDF_CJK, FONT_CJK[1], subfontIndex=0))
        _registered = True


def _embeddable(frame: Image.Image) -> Image.Image:
    """A mode ReportLab stores without any colour conversion. Every mapping here is lossless."""
    if frame.mode in ("L", "RGB", "CMYK"):
        return frame
    if frame.mode == "1":
        return frame.convert("L")  # 0/255 grey is the same picture as 1-bit
    if frame.mode.startswith("I"):
        return Image.fromarray(to_gray(frame), "L")
    if frame.mode in ("RGBA", "LA", "PA"):
        rgba = frame.convert("RGBA")
        flat = Image.new("RGB", rgba.size, "white")
        flat.paste(rgba, mask=rgba.getchannel("A"))
        return flat
    return frame.convert("RGB")


def _image_matrix(page: PreparedPage, page_height_pt: float) -> list[float]:
    """Map PDF's unit image square to the page: unit -> original pixels -> work -> points."""
    w, h = page.original.size
    unit_to_pixels = np.array([[w, 0, 0], [0, -h, h], [0, 0, 1]], dtype=np.float64)
    k = page.scale_pt
    work_to_points = np.array([[k, 0, 0], [0, -k, page_height_pt], [0, 0, 1]], dtype=np.float64)
    m = work_to_points @ page.transform @ unit_to_pixels
    return [m[0, 0], m[1, 0], m[0, 1], m[1, 1], m[0, 2], m[1, 2]]


def _draw_word(c: canvas.Canvas, word: Word, trailing: str, k: float, page_h: float) -> None:
    x0, y0, x1, y1 = word.bbox
    box_w, box_h = (x1 - x0) * k, (y1 - y0) * k
    size = max(1.0, estimate_font_pt(word.text, box_h))
    natural = max(text_width_pt(word.text, size), 0.1)
    stretch = min(max(box_w / natural, 0.2), 5.0) * 100.0  # match the scan so selection lines up

    text = c.beginText()
    text.setTextRenderMode(3)  # invisible: selectable and searchable, never painted
    text.setHorizScale(stretch)
    text.setTextOrigin(x0 * k, page_h - y1 * k + box_h * 0.1)
    for cjk, run in split_runs(word.text + trailing):
        text.setFont(_PDF_CJK if cjk else _PDF_LATIN, size)
        text.textOut(run)
    c.drawText(text)


def _draw_line(c: canvas.Canvas, line: Line, k: float, page_h: float) -> None:
    chunks: list[list[Word]] = []
    for word in line.words:
        if chunks and not needs_space(chunks[-1][-1], word):
            chunks[-1].append(word)
        else:
            chunks.append([word])
    for i, chunk in enumerate(chunks):
        merged = Word("".join(w.text for w in chunk), union_bbox(w.bbox for w in chunk))
        _draw_word(c, merged, " " if i + 1 < len(chunks) else "", k, page_h)


class SearchablePdfWriter:
    """Pages are written as they finish, so long TIFFs do not hold every image in memory."""

    def __init__(self, path: str | Path, title: str = ""):
        _register_fonts()
        self.path = Path(path)
        self.canvas = canvas.Canvas(str(self.path), pageCompression=1)
        self.canvas.setTitle(title or self.path.stem)
        self.canvas.setCreator("DATA DAITO")
        self.pages = 0

    def add_page(self, result: PageResult) -> None:
        page = result.page
        c = self.canvas
        k = page.scale_pt
        page_w, page_h = page.size[0] * k, page.size[1] * k
        c.setPageSize((page_w, page_h))

        c.saveState()
        c.transform(*_image_matrix(page, page_h))
        c.drawImage(ImageReader(_embeddable(page.original)), 0, 0, 1, 1)
        c.restoreState()

        for line in result.all_lines():
            _draw_line(c, line, k, page_h)
        c.showPage()
        self.pages += 1

    def save(self) -> None:
        self.canvas.save()


# --- Editable Word output. Real text and tables in both modes; the scan is never a background.
# fixed: each text line is a positioned frame and each table a floating table at its scanned place.
# flow:  ordinary paragraphs with tab stops and in-line tables, top to bottom.


W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
TWIPS_PER_PT = 20
MIN_FONT_PT, MAX_FONT_PT = 5.0, 48.0
CELL_MARGIN_TWIPS = 20
BORDER_TWIPS = 12  # net height Word adds per row with a w:sz="6" (0.75pt) rule


def _twips(pixels: float, k: float) -> int:
    return int(round(pixels * k * TWIPS_PER_PT))


def _line_font(line: Line, k: float) -> float:
    heights = sorted((w.bbox[3] - w.bbox[1]) * k for w in line.words)
    size = estimate_font_pt(line.text, heights[len(heights) // 2])
    return min(MAX_FONT_PT, max(MIN_FONT_PT, round(size * 2) / 2))


def _page_font_sizes(result: PageResult, k: float) -> dict[int, float]:
    """Ink height varies line by line, but documents use few sizes. Snap each line to the
    page's dominant size unless it is clearly different, such as a title."""
    sizes = {id(line): _line_font(line, k) for line in result.all_lines()}
    weights: dict[float, int] = {}
    for line in result.all_lines():
        weights[sizes[id(line)]] = weights.get(sizes[id(line)], 0) + len(line.text)
    if not weights:
        return sizes
    body = max(weights, key=lambda size: sum(n for s, n in weights.items() if abs(s - size) <= 1.0))
    snapped = {key: (body if abs(size - body) / body <= 0.3 else size) for key, size in sizes.items()}
    # Table text is nearly always uniform, so only a very large heading keeps its own size there.
    for table in result.tables:
        for cell in table.cells:
            for line in cell.lines:
                if abs(sizes[id(line)] - body) / body <= 0.7:
                    snapped[id(line)] = body
    return snapped


def _run_xml(text: str, size_pt: float, scale_pct: int = 100) -> str:
    props = (
        f'<w:rFonts w:ascii="{FONT_LATIN[0]}" w:hAnsi="{FONT_LATIN[0]}" w:cs="{FONT_LATIN[0]}" '
        f'w:eastAsia="{FONT_CJK[0]}"/>'
    )
    if any(is_cjk(c) for c in text):
        props = props.replace("<w:rFonts ", '<w:rFonts w:hint="eastAsia" ')
    if scale_pct != 100:
        props += f'<w:w w:val="{scale_pct}"/>'
    half_points = int(round(size_pt * 2))
    props += f'<w:sz w:val="{half_points}"/><w:szCs w:val="{half_points}"/>'
    return f'<w:r><w:rPr>{props}</w:rPr><w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def _width_scale(text: str, size_pt: float, target_pt: float) -> int:
    """Character scaling that makes the text occupy the same width as in the scan."""
    natural = text_width_pt(text, size_pt)
    if natural <= 0:
        return 100
    return int(max(60, min(160, round(target_pt / natural * 100))))


def _paragraph_xml(
    line: Line, size: float, k: float, ppr_extra: str = "", jc: str = "", indent: str = "",
) -> str:
    target = (line.bbox[2] - line.bbox[0]) * k
    scale = _width_scale(line.text, size, target)
    spacing = f'<w:spacing w:before="0" w:after="0" w:line="{int(size * 1.15 * TWIPS_PER_PT)}" w:lineRule="exact"/>'
    alignment = f'<w:jc w:val="{jc}"/>' if jc else ""
    no_auto_space = '<w:autoSpaceDE w:val="0"/><w:autoSpaceDN w:val="0"/>'
    return (
        f"<w:p {W_NS}><w:pPr>{ppr_extra}{no_auto_space}{spacing}{indent}{alignment}</w:pPr>"
        f"{_run_xml(line.text, size, scale)}</w:p>"
    )


def _frame_xml(line: Line, k: float, size: float) -> str:
    x0, y0, x1, y1 = line.bbox
    height_pt = size * 1.15
    centre_pt = (y0 + y1) / 2 * k
    # The frame must fit the text as set, with spare room in case a substitute font runs wider.
    scale = _width_scale(line.text, size, (x1 - x0) * k)
    natural = text_width_pt(line.text, size) * scale / 100
    width = int((max((x1 - x0) * k, natural) * 1.15 + 6) * TWIPS_PER_PT)
    frame = (
        f'<w:framePr w:w="{width}" w:hSpace="0" w:wrap="around" w:vAnchor="page" w:hAnchor="page" '
        f'w:x="{max(1, _twips(x0, k))}" w:y="{max(1, int((centre_pt - height_pt / 2) * TWIPS_PER_PT))}"/>'
    )
    return _paragraph_xml(line, size, k, ppr_extra=frame)


def _cell_alignment(cell: Cell, line: Line) -> str:
    x0, _, x1, _ = cell.bbox
    left, right = line.bbox[0] - x0, x1 - line.bbox[2]
    if abs(left - right) <= max(0.06 * (x1 - x0), 6):
        return "center"
    return "right" if right < left else "left"


def _cell_indent(cell: Cell, line: Line, jc: str, k: float) -> str:
    """Keep the scanned distance between text and the cell's border."""
    if jc == "center":
        return ""
    distance = (line.bbox[0] - cell.bbox[0]) if jc == "left" else (cell.bbox[2] - line.bbox[2])
    twips = max(0, int(distance * k * TWIPS_PER_PT) - CELL_MARGIN_TWIPS)
    return f'<w:ind w:{jc}="{twips}"/>'


def _cell_xml(cell: Cell, table: Table, k: float, sizes: dict[int, float], vmerge: str = "") -> str:
    width = _twips(table.col_edges[cell.col + cell.col_span] - table.col_edges[cell.col], k)
    props = f'<w:tcW w:w="{width}" w:type="dxa"/>'
    if cell.col_span > 1:
        props += f'<w:gridSpan w:val="{cell.col_span}"/>'
    if vmerge:
        props += vmerge
    borders = "".join(
        f'<w:{side} w:val="{"single" if shown else "nil"}" w:sz="6" w:space="0" w:color="000000"/>'
        for side, shown in zip(("top", "left", "bottom", "right"),
                               (cell.borders[0], cell.borders[3], cell.borders[2], cell.borders[1]))
    )
    props += f"<w:tcBorders>{borders}</w:tcBorders>"
    if cell.shade:
        props += f'<w:shd w:val="clear" w:color="auto" w:fill="{cell.shade}"/>'
    props += '<w:vAlign w:val="center"/>'

    paragraphs = ""
    if vmerge != '<w:vMerge/>':
        height_pt = (cell.bbox[3] - cell.bbox[1]) * k
        for line in cell.lines:
            size = min(sizes[id(line)], max(MIN_FONT_PT, height_pt * 0.8 / (1.15 * len(cell.lines))))
            jc = _cell_alignment(cell, line)
            paragraphs += _paragraph_xml(line, size, k, jc=jc, indent=_cell_indent(cell, line, jc, k))
    if not paragraphs:
        # Word requires a paragraph in every cell; keep it small so it cannot grow the row.
        paragraphs = (
            f'<w:p {W_NS}><w:pPr><w:spacing w:before="0" w:after="0" w:line="120" w:lineRule="exact"/>'
            '<w:rPr><w:sz w:val="8"/></w:rPr></w:pPr></w:p>'
        )
    return f"<w:tc><w:tcPr>{props}</w:tcPr>{paragraphs}</w:tc>"


def _table_xml(table: Table, k: float, sizes: dict[int, float], floating: bool) -> str:
    x0, y0, x1, _ = table.bbox
    position = ""
    if floating:
        position = (
            '<w:tblpPr w:leftFromText="0" w:rightFromText="0" w:vertAnchor="page" w:horzAnchor="page" '
            f'w:tblpX="{max(1, _twips(x0, k))}" w:tblpY="{max(1, _twips(y0, k))}"/>'
            '<w:tblOverlap w:val="overlap"/>'
        )
    properties = (
        f'<w:tblPr>{position}<w:tblW w:w="{_twips(x1 - x0, k)}" w:type="dxa"/><w:tblLayout w:type="fixed"/>'
        f'<w:tblCellMar><w:left w:w="{CELL_MARGIN_TWIPS}" w:type="dxa"/><w:right w:w="{CELL_MARGIN_TWIPS}" w:type="dxa"/>'
        "</w:tblCellMar></w:tblPr>"
    )
    grid = "".join(
        f'<w:gridCol w:w="{_twips(b - a, k)}"/>' for a, b in zip(table.col_edges, table.col_edges[1:])
    )
    rows_xml = ""
    for r in range(len(table.row_edges) - 1):
        # Word adds the rule's thickness to each row; without this, long tables creep down the page.
        height = max(40, _twips(table.row_edges[r + 1] - table.row_edges[r], k) - BORDER_TWIPS)
        cells_xml = ""
        for cell in sorted(table.cells, key=lambda c: c.col):
            if cell.row == r:
                merge = '<w:vMerge w:val="restart"/>' if cell.row_span > 1 else ""
                cells_xml += _cell_xml(cell, table, k, sizes, merge)
            elif cell.row < r < cell.row + cell.row_span:
                cells_xml += _cell_xml(cell, table, k, sizes, '<w:vMerge/>')
        rows_xml += f'<w:tr><w:trPr><w:trHeight w:val="{height}" w:hRule="atLeast"/></w:trPr>{cells_xml}</w:tr>'
    return f"<w:tbl {W_NS}>{properties}<w:tblGrid>{grid}</w:tblGrid>{rows_xml}</w:tbl>"


TINY_PARAGRAPH = (
    f'<w:p {W_NS}><w:pPr><w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/>'
    '<w:rPr><w:sz w:val="2"/></w:rPr></w:pPr></w:p>'
)


def _anchor_picture(run, figure: Figure, k: float) -> None:
    """Add a picture, then convert it from in-line to page-anchored behind the text."""
    x0, y0, x1, y1 = figure.bbox
    run.add_picture(io.BytesIO(figure.png), width=Pt((x1 - x0) * k), height=Pt((y1 - y0) * k))
    inline = run._r.find(".//" + qn("wp:inline"))
    cx, cy = inline.find(qn("wp:extent")).get("cx"), inline.find(qn("wp:extent")).get("cy")
    anchor = parse_xml(
        f'<wp:anchor {nsdecls("wp", "a", "pic", "r")} distT="0" distB="0" distL="0" distR="0" simplePos="0" '
        'relativeHeight="1" behindDoc="1" locked="0" layoutInCell="1" allowOverlap="1">'
        '<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="page"><wp:posOffset>{int(Pt(x0 * k))}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="page"><wp:posOffset>{int(Pt(y0 * k))}</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{cx}" cy="{cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
        "</wp:anchor>"
    )
    for tag in ("wp:docPr", "wp:cNvGraphicFramePr", "a:graphic"):
        element = inline.find(qn(tag))
        if element is not None:
            anchor.append(element)
    inline.getparent().replace(inline, anchor)


class WordWriter:
    def __init__(self, path: str | Path, mode: str = "fixed"):
        if mode not in ("fixed", "flow"):
            raise ValueError(f"Unknown Word mode: {mode}")
        self.path = Path(path)
        self.mode = mode
        self.doc = Document()
        self.pages = 0
        self._modern_compatibility()

    def _modern_compatibility(self) -> None:
        """Without this, Word opens the file in Compatibility Mode and lays it out differently."""
        settings = self.doc.settings.element
        compat = settings.find(qn("w:compat"))
        if compat is None:
            compat = parse_xml(f"<w:compat {W_NS}/>")
            settings.append(compat)
        compat.append(parse_xml(
            f'<w:compatSetting {W_NS} w:name="compatibilityMode" '
            'w:uri="http://schemas.microsoft.com/office/word" w:val="15"/>'
        ))

    def _body_add(self, xml: str):
        element = parse_xml(xml)
        self.doc.element.body.insert(self._insert_index(), element)
        return element

    def _insert_index(self) -> int:
        # Everything goes before the body's final sectPr, which describes the last section.
        return len(self.doc.element.body) - 1

    def add_page(self, result: PageResult) -> None:
        page = result.page
        section = self.doc.sections[-1] if self.pages == 0 else self.doc.add_section(WD_SECTION.NEW_PAGE)
        k = page.scale_pt
        section.page_width = Twips(int(page.size[0] * k * TWIPS_PER_PT))
        section.page_height = Twips(int(page.size[1] * k * TWIPS_PER_PT))
        margin = Pt(0) if self.mode == "fixed" else Pt(36)
        section.left_margin = section.right_margin = section.top_margin = margin
        section.bottom_margin = Pt(0)  # small drift must not spill a scanned page onto a second one
        section.header_distance = section.footer_distance = Pt(0)

        if self.mode == "fixed":
            self._add_fixed(result, k)
        else:
            self._add_flow(result, k)
        self.pages += 1

    def _add_picture(self, figure: Figure, k: float) -> None:
        paragraph = self.doc.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.line_spacing = Pt(1)
        _anchor_picture(paragraph.add_run(), figure, k)

    def _add_fixed(self, result: PageResult, k: float) -> None:
        sizes = _page_font_sizes(result, k)
        for figure in result.figures:
            self._add_picture(figure, k)
        for line in sorted(result.lines, key=lambda l: (l.bbox[1], l.bbox[0])):
            self._body_add(_frame_xml(line, k, sizes[id(line)]))
        for table in result.tables:
            self._body_add(_table_xml(table, k, sizes, floating=True))
            self._body_add(TINY_PARAGRAPH)  # Word merges adjacent tables without a paragraph between
        self._body_add(TINY_PARAGRAPH)

    def _add_flow(self, result: PageResult, k: float) -> None:
        sizes = _page_font_sizes(result, k)
        page_w = result.page.size[0] * k
        margin_pt = 36.0
        blocks: list[tuple[float, object]] = [(t.bbox[1], t) for t in result.tables]
        for row in _group_into_rows(result.lines):
            blocks.append((min(l.bbox[1] for l in row), row))
        for figure in result.figures:
            self._add_picture(figure, k)
        cursor = margin_pt
        for top, block in sorted(blocks, key=lambda item: item[0]):
            if isinstance(block, Table):
                self._add_spacer(top * k - cursor)
                self._body_add(_table_xml(block, k, sizes, floating=False))
                self._body_add(TINY_PARAGRAPH)
                cursor = block.bbox[3] * k
            else:
                self._add_spacer(top * k - cursor)
                self._add_row_paragraph(block, sizes, k, margin_pt, page_w)
                cursor = top * k + max(sizes[id(line)] for line in block) * 1.2
        self._body_add(TINY_PARAGRAPH)

    def _add_spacer(self, height_pt: float) -> None:
        """Blank space as a paragraph of exact height: visible and easy to delete when editing."""
        if height_pt >= 1:
            twips = int(min(height_pt, 1500) * TWIPS_PER_PT)
            self._body_add(
                f'<w:p {W_NS}><w:pPr><w:spacing w:before="0" w:after="0" w:line="{twips}" w:lineRule="exact"/>'
                '<w:rPr><w:sz w:val="2"/></w:rPr></w:pPr></w:p>'
            )

    def _add_row_paragraph(
        self, row: list[Line], sizes: dict[int, float], k: float, margin_pt: float, page_w: float,
    ) -> None:
        """Several items on one visual row become one paragraph with tab stops at their x positions."""
        size = max(sizes[id(line)] for line in row)
        paragraph = self.doc.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.line_spacing = Pt(size * 1.2)
        first_x = max(0.0, row[0].bbox[0] * k - margin_pt)
        centred = len(row) == 1 and abs((row[0].bbox[0] + row[0].bbox[2]) / 2 * k - page_w / 2) < 12
        if centred:
            paragraph.alignment = 1
        else:
            paragraph.paragraph_format.left_indent = Pt(first_x)
        tabs = paragraph.paragraph_format.tab_stops
        for line in row[1:]:
            tabs.add_tab_stop(Pt(max(0.0, line.bbox[0] * k - margin_pt)))
        for i, line in enumerate(row):
            if i:
                paragraph.add_run("\t")
            paragraph._p.append(parse_xml(_run_xml(line.text, size).replace("<w:r>", f"<w:r {W_NS}>", 1)))

    def save(self) -> None:
        self.doc.save(str(self.path))


def _group_into_rows(lines: list[Line]) -> list[list[Line]]:
    rows: list[list[Line]] = []
    for line in sorted(lines, key=lambda l: (l.bbox[1] + l.bbox[3]) / 2):
        centre = (line.bbox[1] + line.bbox[3]) / 2
        height = line.bbox[3] - line.bbox[1]
        if rows and abs(centre - sum((l.bbox[1] + l.bbox[3]) / 2 for l in rows[-1]) / len(rows[-1])) < height * 0.5:
            rows[-1].append(line)
        else:
            rows.append([line])
    return [sorted(row, key=lambda l: l.bbox[0]) for row in rows]


# --- OCR engine: PP-OCRv6 through onnxruntime, with OpenCV line analysis for tables. Free and offline.
# It reads the greyscale scan, because binarizing destroys the thin strokes of kanji on poor scans, and
# may only answer with characters used in Japanese, so a doubtful kanji cannot turn into Latin or Chinese.


_APP_ROOT = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
DEFAULT_MODELS = _APP_ROOT / "driver" / "ocr_models"
REC_MODEL, DET_MODEL = "PP-OCRv6_rec_small.onnx", "PP-OCRv6_det_small.onnx"
RETRY_BELOW = 0.90  # mean confidence under which a line is read again from enhanced images
_NOISE_ONLY = set("|_-—~.,:;'`\"!/\\[](){}")
_NUMERIC = set("0123456789,.-/:()%+")
# Outside JIS X 0208, but common on Japanese business documents.
_EXTRA_JAPANESE = (
    "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ"
    "㈱㈲㈹㎜㎝㎞㎎㎏㏄№℡㍉㌔㌢㍍㌘㌧㌃㌶㍑㍗㌍㌦㌣㌫㍊㌻"
    "﨑髙"
)


def find_models(explicit: str | None = None) -> Path:
    folder = Path(explicit or os.environ.get("OCR_MODELS") or DEFAULT_MODELS)
    missing = [name for name in (REC_MODEL, DET_MODEL) if not (folder / name).exists()]
    if missing:
        raise FileNotFoundError(f"Thiếu model OCR ({', '.join(missing)}) trong {folder}. Chạy git pull để lấy driver/ocr_models.")
    return folder


def _is_japanese_char(ch: str) -> bool:
    if ch == " " or ch in _EXTRA_JAPANESE or 0xFF61 <= ord(ch) <= 0xFF9F:  # includes half-width katakana
        return True
    try:
        ch.encode("iso2022_jp")
        return True
    except UnicodeEncodeError:
        return False


def _jan_is_valid(code: str) -> bool:
    if len(code) != 13 or not code.isdigit():
        return False
    digits = [int(c) for c in code]
    return (sum(digits[0::2]) + 3 * sum(digits[1::2])) % 10 == 0


def _fix_lookalikes(text: str) -> str:
    """Corrections that follow from how Japanese is written. Each keeps the text's length."""
    text = re.sub(r"(?<![A-Za-z0-9])([PSDN])0(?=[-.:])", r"\1O", text)  # order prefixes such as PO-2026
    # A long-vowel mark only follows kana, so between katakana a dash or 一 is really ー ...
    text = re.sub(r"(?<=[ァ-ヶ])[一\-－―‐](?=[ァ-ヶ]|$)", "ー", text)
    # ... and straight after a kanji, ー is really 一, as in 第一.
    return re.sub(r"(?<=[\u4E00-\u9FFF])ー", "一", text)


def _rule_mask(ink: np.ndarray, tables: list[Table], dpi: int) -> np.ndarray:
    """Rule lines to remove before reading: those on a table's grid, and any over an inch long.
    A row of text such as コード also forms a long straight run, and must not be erased."""
    horiz, vert = line_masks(ink, dpi)
    mask = np.zeros(ink.shape, np.uint8)
    for lines, axis in ((horiz, 2), (vert, 3)):
        n, labels, stats, _ = cv2.connectedComponentsWithStats(lines, connectivity=8)
        long_enough = stats[:, axis] >= dpi
        long_enough[0] = False
        mask[long_enough[labels]] = 255
    tol = max(3, dpi // 40)
    for table in tables:
        x0, y0, x1, y1 = (int(round(v)) for v in table.bbox)
        for x in table.col_edges:
            left, right = max(0, int(x) - tol), int(x) + tol + 1
            mask[y0:y1, left:right] |= vert[y0:y1, left:right]
        for y in table.row_edges:
            top, bottom = max(0, int(y) - tol), int(y) + tol + 1
            mask[top:bottom, x0:x1] |= horiz[top:bottom, x0:x1]
    grow = 2 * (dpi // 100) + 1
    return cv2.dilate(mask, np.ones((grow, grow), np.uint8)) > 0


def _without_specks(band: np.ndarray) -> np.ndarray:
    """A speck far from the text would stretch the text's box. Only the box is affected:
    the model still sees everything inside it, including small marks such as commas."""
    n, labels, stats, _ = cv2.connectedComponentsWithStats(band, connectivity=8)
    if n <= 2:
        return band
    largest = stats[1:, cv2.CC_STAT_AREA].max()
    tiny = 0.3 * stats[1:, cv2.CC_STAT_HEIGHT].max()  # small in both directions: ー is wide, 1 is tall
    keep = (stats[:, cv2.CC_STAT_AREA] >= max(4, 0.03 * largest)) & (
        (stats[:, cv2.CC_STAT_WIDTH] >= tiny) | (stats[:, cv2.CC_STAT_HEIGHT] >= tiny)
    )
    keep[0] = False
    return (keep[labels] * 255).astype(np.uint8)


@dataclass
class _Reading:
    text: str
    confs: list[float]
    frames: list[int]  # model time step of each character
    probs: np.ndarray
    frame_px: float  # crop pixels per time step

    @property
    def mean_conf(self) -> float:
        return sum(self.confs) / len(self.confs) if self.confs else 0.0


class OcrEngine:
    def __init__(self, models: str | None = None):
        folder = find_models(models)
        options = ort.SessionOptions()
        options.log_severity_level = 3
        providers = ["CPUExecutionProvider"]
        self.rec = ort.InferenceSession(str(folder / REC_MODEL), options, providers=providers)
        self.det = ort.InferenceSession(str(folder / DET_MODEL), options, providers=providers)
        chars = self.rec.get_modelmeta().custom_metadata_map["character"].splitlines()
        self.chars = ["", *chars, " "]  # time-step classes: blank, the dictionary, space
        self.japanese = np.array([i == 0 or _is_japanese_char(c) for i, c in enumerate(self.chars)])
        self.numeric = np.array([i == 0 or c in _NUMERIC for i, c in enumerate(self.chars)])
        self.digit_index = {c: i for i, c in enumerate(self.chars) if c in "0123456789"}

    def close(self) -> None:
        pass  # sessions are released with the engine

    # --- recognition -----------------------------------------------------------------------

    def _decode(self, probs: np.ndarray, allowed: np.ndarray) -> tuple[str, list[float], list[int]]:
        masked = probs * allowed
        best = masked.argmax(axis=1)
        text, confs, frames, last = [], [], [], 0
        for i, index in enumerate(best):
            if index != 0 and index != last:
                text.append(self.chars[index])
                confs.append(float(masked[i, index]))
                frames.append(i)
            last = index
        return "".join(text), confs, frames

    def _read_once(self, crop: np.ndarray) -> _Reading:
        h, w = crop.shape
        width = max(8, math.ceil(48 * w / max(h, 1)))
        small = cv2.resize(crop, (width, 48), interpolation=cv2.INTER_AREA if h > 48 else cv2.INTER_CUBIC)
        canvas = np.zeros((1, 3, 48, max(320, width)), np.float32)
        canvas[0, :, :, :width] = small.astype(np.float32) / 127.5 - 1.0
        probs = self.rec.run(None, {self.rec.get_inputs()[0].name: canvas})[0][0]
        text, confs, frames = self._decode(probs, self.japanese)
        return _Reading(text, confs, frames, probs, canvas.shape[3] / probs.shape[0] * h / 48)

    def _read_crop(self, crop: np.ndarray) -> _Reading:
        """Poor scans get further tries: thicker strokes for faded print, thinner for clogged
        kanji, softer edges for jagged fax text. The image the model is surest about wins."""
        best = self._read_once(crop)
        if best.mean_conf < RETRY_BELOW:
            k2, k3 = np.ones((2, 2), np.uint8), np.ones((3, 3), np.uint8)
            for variant in (
                cv2.erode(crop, k2), cv2.erode(crop, k3), cv2.dilate(crop, k2),
                cv2.GaussianBlur(crop, (0, 0), 1.0), cv2.GaussianBlur(crop, (0, 0), 1.6),
            ):
                reading = self._read_once(variant)
                if reading.mean_conf > best.mean_conf:
                    best = reading
        best = self._refine_number(best)
        best.text = _fix_lookalikes(best.text)
        return best

    def _refine_number(self, reading: _Reading) -> _Reading:
        """Codes, quantities and amounts: decode again allowing only digits and separators."""
        text = reading.text.replace(" ", "")
        if not text or any(is_cjk(c) for c in text) or sum(c.isdigit() for c in text) / len(text) < 0.8:
            return reading
        letters = [i for i, c in enumerate(text) if c.isalpha()]
        if len(letters) > 1 or (letters and letters[0] in (0, len(text) - 1)):
            return reading  # a real code such as A12345, not a misread digit
        new_text, confs, frames = self._decode(reading.probs, self.numeric)
        if not new_text:
            return reading
        reading = _Reading(new_text, confs, frames, reading.probs, reading.frame_px)
        self._repair_jan(reading)
        # 1.280 on an order is almost always a misread 1,280, but a real decimal is possible: flag it.
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", reading.text):
            reading.text = reading.text.replace(".", ",")
            reading.confs = [min(c, 0.5) for c in reading.confs]
        return reading

    def _repair_jan(self, reading: _Reading) -> None:
        """A wrong JAN sends the wrong goods, and its check digit tells us. Change one doubtful
        digit if that makes it valid, and flag the code for review either way."""
        code = reading.text
        if len(code) != 13 or not code.isdigit() or _jan_is_valid(code):
            return
        options = []
        for position, frame in enumerate(reading.frames):
            for digit, index in self.digit_index.items():
                candidate = code[:position] + digit + code[position + 1:]
                probability = float(reading.probs[frame, index])
                if digit != code[position] and probability >= 0.005 and _jan_is_valid(candidate):
                    options.append((probability, candidate))
        if options:
            reading.text = max(options)[1]
        reading.confs = [min(c, 0.5) for c in reading.confs]

    def _lines_from_region(self, gray, ink, box, paper: int, keep_doubtful: bool) -> list[Line]:
        """Read everything inside a box. Ink decides the exact position and splits stacked lines."""
        x0, y0, x1, y1 = box
        region = ink[y0:y1, x0:x1]
        if not region.size or cv2.countNonZero(region) < 6:
            return []
        rows = np.count_nonzero(region, axis=1) > 0
        runs, start = [], None
        for y, has_ink in enumerate(rows):
            if has_ink and start is None:
                start = y
            elif not has_ink and start is not None:
                runs.append([start, y])
                start = None
        if start is not None:
            runs.append([start, len(rows)])
        tallest = max(b - a for a, b in runs)
        merged: list[list[int]] = []
        for a, b in runs:
            # The strokes of 二 or 三 and small specks are not lines of their own.
            small = b - a < 0.5 * tallest
            if merged and (small or a - merged[-1][1] < 0.15 * tallest or merged[-1][1] - merged[-1][0] < 0.5 * tallest):
                merged[-1][1] = b
            else:
                merged.append([a, b])

        lines = []
        for a, b in merged:
            band = _without_specks(region[a:b])
            points = cv2.findNonZero(band)
            if points is None or len(points) < 6:
                continue
            ix, iy, iw, ih = cv2.boundingRect(points)
            left, top = x0 + ix, y0 + a + iy
            pad = max(4, ih // 3)
            crop = cv2.copyMakeBorder(
                gray[top:top + ih, left:left + iw], pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=paper,
            )
            reading = self._read_crop(crop)
            line = self._to_line(reading, left, top, iw, ih, pad)
            if line and (keep_doubtful or self._looks_like_text(reading)):
                lines.append(line)
        return lines

    @staticmethod
    def _looks_like_text(reading: _Reading) -> bool:
        """Seals and marks read as low-confidence garbage. A doubtful real word stays and is flagged."""
        text = reading.text.replace(" ", "")
        if not text or reading.mean_conf < 0.45:
            return False
        return not (set(text) <= _NOISE_ONLY and reading.mean_conf < 0.7)

    @staticmethod
    def _to_line(reading: _Reading, left: int, top: int, width: int, height: int, pad: int) -> Line | None:
        """One Word per space-separated token. Confidence is the weakest character's, since one
        wrong digit makes a whole code wrong."""
        tokens: list[list[int]] = [[]]
        for i, ch in enumerate(reading.text):
            if ch == " ":
                tokens.append([])
            else:
                tokens[-1].append(i)
        tokens = [t for t in tokens if t]
        if not tokens:
            return None
        words = []
        for number, token in enumerate(tokens):
            x_start = left - pad + reading.frames[token[0]] * reading.frame_px
            x_end = left - pad + (reading.frames[token[-1]] + 1) * reading.frame_px
            if number == 0:
                x_start = left
            if number == len(tokens) - 1:
                x_end = left + width
            x_end = max(x_end, x_start + 1)
            text = "".join(reading.text[i] for i in token)
            conf = 100.0 * min(reading.confs[i] for i in token)
            words.append(Word(text, (float(x_start), float(top), float(x_end), float(top + height)), conf))
        return Line(words)

    # --- text-line detection ---------------------------------------------------------------

    def _detect(self, gray: np.ndarray, long_side: int = 1920) -> list[tuple[int, int, int, int]]:
        """Boxes of text lines, axis-aligned because the page is already upright and deskewed."""
        h, w = gray.shape
        scale = min(1.0, long_side / max(h, w))
        new_w, new_h = max(32, round(w * scale / 32) * 32), max(32, round(h * scale / 32) * 32)
        small = cv2.resize(gray, (new_w, new_h), interpolation=cv2.INTER_AREA)
        x = (small.astype(np.float32) / 127.5 - 1.0)[None, None]
        prob = self.det.run(None, {self.det.get_inputs()[0].name: np.repeat(x, 3, axis=1)})[0][0, 0]
        mask = (prob > 0.3).astype(np.uint8)
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        sx, sy = w / new_w, h / new_h
        boxes = []
        for contour in contours:
            bx, by, bw, bh = cv2.boundingRect(contour)
            if bh < 3 or bw < 3 or prob[by:by + bh, bx:bx + bw][mask[by:by + bh, bx:bx + bw] > 0].mean() < 0.5:
                continue
            grow = bw * bh * 1.6 / (2 * (bw + bh))  # the detector marks a shrunken core of each line
            boxes.append((
                max(0, int((bx - grow) * sx)), max(0, int((by - grow) * sy)),
                min(w, int((bx + bw + grow) * sx)), min(h, int((by + bh + grow) * sy)),
            ))
        return boxes

    # --- orientation -----------------------------------------------------------------------

    def _orientation_score(self, small: np.ndarray) -> tuple[float, float]:
        """Trial read of the longest lines. Upside-down or sideways text reads as doubtful garbage."""
        boxes = sorted(self._detect(small, 1280), key=lambda b: (b[0] - b[2]) * (b[3] - b[1]))[:12]
        total = chars = conf = 0.0
        for x0, y0, x1, y1 in boxes:
            reading = self._read_once(small[y0:y1, x0:x1])
            for c in reading.confs:
                chars += 1
                conf += c
                total += c * c if c >= 0.5 else 0.0
        return total, conf / chars if chars else 0.0

    def orient(self, page: PreparedPage) -> int:
        """Clockwise quarter turns that make the text upright: whichever reads best."""
        small = cv2.resize(page.gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        scores = {}
        for k in (0, 2, 1, 3):
            scores[k], mean_conf = self._orientation_score(np.rot90(small, -k).copy())
            if k == 0 and scores[k] >= 25 and mean_conf >= 0.92:
                return 0  # the usual case: no need to try the other three
        best = max(scores, key=scores.get)
        if scores[best] < 5:
            page.warnings.append("Không chắc hướng trang: quá ít chữ đọc được")
        return best

    # --- page ------------------------------------------------------------------------------

    def analyze(self, page: PreparedPage) -> PageResult:
        tables = detect_tables(page.ink, page.work_dpi)
        paper = int(np.median(page.gray))

        # Without this, a rule inside a crop stretches the text's box across the whole cell.
        rules = _rule_mask(page.ink, tables, page.work_dpi)
        gray = page.gray.copy()
        gray[rules] = paper
        ink = page.ink.copy()
        ink[rules] = 0

        outside = gray.copy()
        outside_ink = ink.copy()
        margin = page.work_dpi // 60
        for table in tables:
            x0, y0, x1, y1 = (int(round(v)) for v in table.bbox)
            outside[max(0, y0 - margin):y1 + margin, max(0, x0 - margin):x1 + margin] = paper
            outside_ink[max(0, y0 - margin):y1 + margin, max(0, x0 - margin):x1 + margin] = 0
        lines = []
        for box in sorted(self._detect(outside), key=lambda b: (b[1], b[0])):
            lines += self._lines_from_region(outside, outside_ink, box, paper, keep_doubtful=False)

        inset = max(3, page.work_dpi // 60)
        for table in tables:
            for cell in table.cells:
                x0, y0, x1, y1 = (int(round(v)) for v in cell.bbox)
                box = (x0 + inset, y0 + inset, x1 - inset, y1 - inset)
                if box[2] - box[0] < 4 or box[3] - box[1] < 4:
                    continue
                # Rules are excluded from the crop, so anything read here is real content.
                cell.lines = self._lines_from_region(gray, ink, box, paper, keep_doubtful=True)
                if not cell.lines and np.count_nonzero(ink[box[1]:box[3], box[0]:box[2]]) >= 40:
                    page.warnings.append(f"Ô chưa đọc được ở hàng {cell.row + 1}, cột {cell.col + 1}: có mực nhưng không ra chữ")
        return PageResult(page=page, lines=lines, tables=tables)


# --- Pipeline: TIFF -> preprocessed pages -> OCR -> searchable PDF + Word + review report.


LOW_CONFIDENCE = 85.0  # applied to a word's weakest character
Progress = Callable[[int, str], None]  # pages finished, message


@dataclass
class Options:
    word_mode: str = "fixed"  # "fixed" or "flow"
    models: str | None = None


@dataclass
class ConversionOutput:
    pdf: Path
    docx: Path
    report: Path
    pages: list[dict] = field(default_factory=list)


class Cancelled(Exception):
    pass


def _page_summary(result: PageResult) -> dict:
    page = result.page
    words = list(result.all_words())
    low = [w for w in words if w.conf < LOW_CONFIDENCE]
    return {
        "page": page.index + 1,
        "rotation_applied": page.rotation,
        "skew_corrected": round(page.skew, 2),
        "source_dpi": [round(page.dpi_x), round(page.dpi_y)],
        "words": len(words),
        "mean_confidence": round(sum(w.conf for w in words) / len(words), 1) if words else None,
        "tables": [
            {"rows": len(t.row_edges) - 1, "columns": len(t.col_edges) - 1, "cells": len(t.cells)}
            for t in result.tables
        ],
        "figures": len(result.figures),
        # Digits on an order matter: these are what a person should check first.
        "low_confidence_words": [
            {"text": w.text, "confidence": round(w.conf, 1), "bbox_px": [round(v) for v in w.bbox]}
            for w in low[:200]
        ],
        "warnings": page.warnings,
        "error": result.error,
    }


def convert(
    tif_path: str | Path,
    out_dir: str | Path,
    options: Options | None = None,
    progress: Progress | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> ConversionOutput:
    load_backend()
    options = options or Options()
    tif_path = Path(tif_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"{tif_path.stem}.searchable.pdf"
    docx_path = out_dir / f"{tif_path.stem}.docx"
    report_path = out_dir / f"{tif_path.stem}.report.json"

    engine = OcrEngine(options.models)
    summaries: list[dict] = []
    try:
        pdf = SearchablePdfWriter(pdf_path, tif_path.stem)
        word = WordWriter(docx_path, options.word_mode)
        for index, frame in enumerate(iter_frames(tif_path)):
            if should_cancel and should_cancel():
                raise Cancelled()
            if progress:
                progress(index, f"{tif_path.name}: đang xử lý trang {index + 1}")
            result = process_frame(frame, index, engine, engine.orient)
            pdf.add_page(result)
            word.add_page(result)
            summaries.append(_page_summary(result))
            # Pages are finished: release the images so long TIFFs stay within memory.
            result.page.gray = result.page.ink = None
            result.page.original = None
            if progress:
                progress(index + 1, f"{tif_path.name}: xong trang {index + 1}")
        pdf.save()
        word.save()
    finally:
        engine.close()
    report_path.write_text(
        json.dumps({"source": tif_path.name, "pages": summaries},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return ConversionOutput(pdf_path, docx_path, report_path, summaries)


def process_frame(frame, index, engine, orienter) -> PageResult:
    """A page that fails to OCR still appears in the PDF as its image, and is reported."""
    page = prepare_frame(frame, index, orienter)
    try:
        result = engine.analyze(page)
        style_cells(result.page, result.tables)
        result.figures = extract_figures(result)
        return result
    except Exception as exc:  # one bad page must not lose the rest of a long file
        log.exception("Page %d failed", index + 1)
        return PageResult(page=page, error=f"{type(exc).__name__}: {exc}")


# --- Background batch and the tab itself.
# The worker never touches a widget: it posts events to a queue that the UI thread polls, so OCR can
# run for minutes with the window responsive.


def run_batch(files: list[str], out_dir: str, options: Options, events: queue.Queue, cancel: threading.Event) -> None:
    """Convert files in order. One bad file is reported and the rest still run."""
    try:
        try:
            load_backend()
        except Exception as exc:  # ImportError, or OSError when Windows blocks a DLL
            events.put(("error", f"Không tải được thư viện OCR: {type(exc).__name__}: {exc}\nChạy setup.bat trong thư mục Data_DAITO để cài thư viện."))
            return

        counts = {}
        for file in files:
            try:
                with Image.open(file) as tif:
                    counts[file] = getattr(tif, "n_frames", 1)
            except Exception:
                counts[file] = 1  # convert() below reports what is wrong with it
        events.put(("total", sum(counts.values())))

        done_before = 0
        for file in files:
            if cancel.is_set():
                break
            name = Path(file).name
            try:
                output = convert(
                    file, out_dir, options,
                    progress=lambda n, message, base=done_before: events.put(("progress", base + n, message)),
                    should_cancel=cancel.is_set,
                )
                events.put(("file_done", name, output.pages))
            except Cancelled:
                break
            except Exception as exc:  # also covers a Word file left open, which blocks saving
                log.exception("Conversion failed: %s", file)
                events.put(("file_failed", name, f"{type(exc).__name__}: {exc}"))
            done_before += counts[file]
    finally:
        events.put(("finished",))


class OcrConverterTab(ctk.CTkFrame):
    WORD_MODES = {"Giữ đúng vị trí": "fixed", "Dễ chỉnh sửa": "flow"}

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.files: list[str] = []
        self.running = False
        self._events: queue.Queue = queue.Queue()
        self._cancel = threading.Event()
        self._poll_job = None
        self._done = self._failed = 0
        self._total = 1

        self.header_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.header_frame.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 10))

        ctk.CTkLabel(
            self.header_frame, text="TIFF ➔ PDF & Word (OCR)",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold")
        ).pack(anchor="w")

        ctk.CTkLabel(
            self.header_frame, text="Tự xoay, chỉnh thẳng trang scan tiếng Nhật rồi tạo PDF tìm kiếm được và file Word chỉnh sửa được.",
            font=ctk.CTkFont(family="Segoe UI", size=13), text_color="gray60"
        ).pack(anchor="w", pady=(2, 0))

        self.card_frame = ctk.CTkFrame(self, corner_radius=12)
        self.card_frame.grid(row=1, column=0, sticky="ew", padx=24, pady=10)
        self.card_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            self.card_frame, text="File TIFF:", font=ctk.CTkFont(size=13, weight="bold")
        ).grid(row=0, column=0, padx=(20, 10), pady=(20, 10), sticky="nw")

        self.file_box = ctk.CTkTextbox(self.card_frame, height=104, corner_radius=8, state="disabled", wrap="none")
        self.file_box.grid(row=0, column=1, padx=10, pady=(20, 10), sticky="ew")

        self.file_buttons = ctk.CTkFrame(self.card_frame, fg_color="transparent")
        self.file_buttons.grid(row=0, column=2, padx=(10, 20), pady=(20, 10), sticky="n")
        for row, (text, command) in enumerate((
            ("Thêm file...", self.browse_files),
            ("Thêm thư mục...", self.browse_folder),
            ("Xóa danh sách", self.clear_files),
        )):
            ctk.CTkButton(
                self.file_buttons, text=text, width=120, height=30, corner_radius=8, command=command
            ).grid(row=row, column=0, pady=(0 if row == 0 else 7, 0))

        ctk.CTkLabel(
            self.card_frame, text="Thư mục đích:", font=ctk.CTkFont(size=13, weight="bold")
        ).grid(row=1, column=0, padx=(20, 10), pady=10, sticky="w")

        self.output_entry = ctk.CTkEntry(self.card_frame, height=38, corner_radius=8)
        self.output_entry.insert(0, str(Path.home() / "DATA_DAITO" / "ocr_output"))
        self.output_entry.grid(row=1, column=1, padx=10, pady=10, sticky="ew")

        ctk.CTkButton(
            self.card_frame, text="Duyệt...", width=120, height=38, corner_radius=8, command=self.browse_output
        ).grid(row=1, column=2, padx=(10, 20), pady=10)

        ctk.CTkLabel(
            self.card_frame, text="Bố cục Word:", font=ctk.CTkFont(size=13, weight="bold")
        ).grid(row=2, column=0, padx=(20, 10), pady=10, sticky="w")

        self.word_menu = ctk.CTkOptionMenu(
            self.card_frame, values=list(self.WORD_MODES), width=180, height=32, corner_radius=8
        )
        self.word_menu.grid(row=2, column=1, padx=10, pady=10, sticky="w")

        self.action_frame = ctk.CTkFrame(self.card_frame, fg_color="transparent")
        self.action_frame.grid(row=3, column=0, columnspan=3, sticky="ew", padx=20, pady=(10, 20))
        self.action_frame.grid_columnconfigure(0, weight=1)

        self.progress_bar = ctk.CTkProgressBar(self.action_frame, height=10, corner_radius=5)
        self.progress_bar.set(0)
        self.progress_bar.grid(row=0, column=0, sticky="ew", padx=(0, 15))

        self.btn_run = ctk.CTkButton(
            self.action_frame, text="Bắt đầu chuyển đổi",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            height=42, width=180, corner_radius=8,
            fg_color="#10b981", hover_color="#059669",
            command=self.start_conversion
        )
        self.btn_run.grid(row=0, column=1)

        self.btn_stop = ctk.CTkButton(
            self.action_frame, text="Dừng", height=42, width=80, corner_radius=8,
            fg_color="#ef4444", hover_color="#dc2626", state="disabled",
            command=self.request_cancel
        )
        self.btn_stop.grid(row=0, column=2, padx=(10, 0))

        self.log_frame = ctk.CTkFrame(self, corner_radius=12)
        self.log_frame.grid(row=2, column=0, sticky="nsew", padx=24, pady=(10, 20))
        self.log_frame.grid_rowconfigure(1, weight=1)
        self.log_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self.log_frame, text="Nhật ký xử lý (Console Log)", font=ctk.CTkFont(size=12, weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=15, pady=(10, 5))

        self.log_box = ctk.CTkTextbox(self.log_frame, font=ctk.CTkFont(family="Consolas", size=12), corner_radius=8)
        self.log_box.grid(row=1, column=0, sticky="nsew", padx=15, pady=(0, 15))

    def log_message(self, message):
        self.log_box.insert("end", f"> {message}\n")
        self.log_box.see("end")

    def add_paths(self, paths):
        present = {os.path.normcase(os.path.abspath(path)) for path in self.files}
        for path in paths:
            key = os.path.normcase(os.path.abspath(path))
            if path.lower().endswith((".tif", ".tiff")) and key not in present:
                self.files.append(path)
                present.add(key)
        self._show_files()

    def _show_files(self):
        self.file_box.configure(state="normal")
        self.file_box.delete("1.0", "end")
        self.file_box.insert("1.0", "\n".join(self.files))
        self.file_box.configure(state="disabled")

    def clear_files(self):
        self.files.clear()
        self._show_files()

    def browse_files(self):
        paths = filedialog.askopenfilenames(filetypes=[("TIFF", "*.tif *.tiff")])
        if paths:
            self.add_paths(list(paths))

    def browse_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            found = sorted(entry.path for entry in os.scandir(folder) if entry.is_file())
            before = len(self.files)
            self.add_paths(found)
            self.log_message(f"Đã thêm {len(self.files) - before} file TIFF từ: {folder}")

    def browse_output(self):
        folder = filedialog.askdirectory()
        if folder:
            self.output_entry.delete(0, "end")
            self.output_entry.insert(0, folder)

    def _start_problem(self, out_dir):
        """What stops the job from starting, as a message for the user; None when all is ready."""
        if not self.files:
            return "Hãy thêm ít nhất một file TIFF."
        if not out_dir:
            return "Hãy chọn thư mục đích."
        # Results are named after the TIFF, so two files with one name would overwrite each other.
        names: dict[str, str] = {}
        for path in self.files:
            stem = Path(path).stem.lower()
            if stem in names:
                return f"Hai file sẽ ghi đè kết quả của nhau vì trùng tên:\n{names[stem]}\n{path}"
            names[stem] = path
        try:
            find_models()
        except FileNotFoundError as exc:
            return str(exc)
        return None

    def start_conversion(self):
        if self.running:
            return
        out_dir = self.output_entry.get().strip()
        problem = self._start_problem(out_dir)
        if problem:
            messagebox.showerror("Không thể bắt đầu", problem)
            return

        options = Options(self.WORD_MODES[self.word_menu.get()])
        self.running = True
        self._done = self._failed = 0
        self._events = queue.Queue()
        self._cancel = threading.Event()
        self.progress_bar.set(0)
        self.btn_run.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.log_message(f"Bắt đầu {len(self.files)} file...")
        threading.Thread(
            target=run_batch, args=(list(self.files), out_dir, options, self._events, self._cancel), daemon=True
        ).start()
        self._poll_job = self.after(100, self._poll_events)

    def request_cancel(self):
        self._cancel.set()
        self.btn_stop.configure(state="disabled")
        self.log_message("Đang dừng sau khi xong trang hiện tại...")

    def _poll_events(self):
        finished = False
        try:
            while True:
                event, *args = self._events.get_nowait()
                if event == "finished":
                    finished = True
                else:
                    getattr(self, f"_on_{event}")(*args)
        except queue.Empty:
            pass
        if finished:
            self._on_finished()
        else:
            self._poll_job = self.after(100, self._poll_events)

    def _on_total(self, total):
        self._total = max(total, 1)

    def _on_progress(self, value, message):
        self.progress_bar.set(value / self._total)
        self.log_message(message)

    def _on_file_done(self, name, pages):
        self._done += 1
        flagged = sum(len(page["low_confidence_words"]) for page in pages)
        self.log_message(f"XONG {name}: {flagged} từ cần kiểm tra lại")
        for page in pages:
            if page["error"]:
                self.log_message(f"LỖI {name} trang {page['page']}: chỉ có ảnh, không có chữ ({page['error']})")
            for warning in page["warnings"]:
                self.log_message(f"Cảnh báo {name} trang {page['page']}: {warning}")

    def _on_file_failed(self, name, error):
        self._failed += 1
        self.log_message(f"LỖI {name}: {error}")

    def _on_error(self, message):
        self._failed = len(self.files)
        self.log_message(f"LỖI {message}")

    def _on_finished(self):
        self.running = False
        self._poll_job = None
        self.btn_run.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        output = self.output_entry.get().strip()
        if self._cancel.is_set():
            self.log_message(f"Đã dừng. Hoàn tất {self._done} file. Kết quả lưu tại: {output}")
            return
        self.log_message(f"Hoàn tất! Thành công: {self._done}, Lỗi: {self._failed}. Kết quả lưu tại: {output}")
        messagebox.showinfo(
            "Hoàn tất",
            f"Đã chuyển đổi {self._done} file. Lỗi: {self._failed} file.\n\n"
            "Hãy đối chiếu số lượng và đơn giá với bản scan: không phải lỗi OCR nào cũng được đánh dấu.",
        )

    def destroy(self):
        self._cancel.set()
        if self._poll_job is not None:
            self.after_cancel(self._poll_job)
            self._poll_job = None
        super().destroy()
