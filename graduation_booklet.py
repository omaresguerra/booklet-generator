#!/usr/bin/env python3
"""
Graduation Souvenir Booklet Generator
======================================
Generates a print-ready PDF (23 cm × 31 cm) with optional PNG page exports.

Usage:
    python graduation_booklet.py students.csv -o output/
    python graduation_booklet.py students.csv -b background.jpg -o output/
    python graduation_booklet.py --help
"""

from __future__ import annotations
import argparse
import io
import os
import sys
import textwrap
from dataclasses import dataclass, field
from typing import List, Optional

import pandas as pd
from PIL import Image as PILImage, ImageDraw
import requests
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as rl_canvas

# ═══════════════════════════════════════════════════════════════════════════════
# CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

PAGE_W: float = 23.0 * cm
PAGE_H: float = 31.0 * cm

MARGIN_TOP:    float = 1.00 * cm
MARGIN_BOTTOM: float = 0.70 * cm
MARGIN_LEFT:   float = 0.75 * cm
MARGIN_RIGHT:  float = 0.75 * cm

COLS: int = 3
ROWS: int = 3

HONOR_RANK = {
    "summa cum laude": 0,
    "magna cum laude": 1,
    "cum laude":       2,
}

PT_COLLEGE = 11.0
PT_PROGRAM = 8.5
PT_NAME    = 7.0
PT_ADDRESS = 6.0
PT_HONOR   = 5.8

H_COLLEGE_STRIP = 0.95 * cm
H_PROGRAM_STRIP = 0.60 * cm
H_PROGRAM_GAP   = 0.08 * cm

C_COLLEGE_BG   = colors.HexColor("#1a1a2e")
C_COLLEGE_FG   = colors.HexColor("#f0d080")
C_PROGRAM_BG   = colors.HexColor("#2c3e50")
C_PROGRAM_FG   = colors.HexColor("#e8d5a3")
C_NAME         = colors.HexColor("#1a1a2e")
C_ADDRESS      = colors.HexColor("#444444")
C_HONOR        = colors.HexColor("#8b0000")
C_PHOTO_BORDER = colors.HexColor("#c8c8c8")


# ═══════════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class Student:
    name:    str
    address: str
    honor:   str
    image:   str

@dataclass
class Program:
    name:     str
    students: List[Student] = field(default_factory=list)

@dataclass
class College:
    name:     str
    programs: List[Program] = field(default_factory=list)


# ═══════════════════════════════════════════════════════════════════════════════
# IMAGE HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

_cache: dict = {}

def load_pil_image(src: str) -> Optional[PILImage.Image]:
    if not src or str(src).strip() in ("", "nan"):
        return None
    src = str(src).strip()
    if src in _cache:
        return _cache[src]
    try:
        if src.startswith(("http://", "https://")):
            r = requests.get(src, timeout=8, stream=True)
            r.raise_for_status()
            img = PILImage.open(io.BytesIO(r.content))
        else:
            img = PILImage.open(src)
        img = img.convert("RGB")
        _cache[src] = img
        return img
    except Exception as exc:
        print(f"  [WARN] Cannot load image '{src}': {exc}")
        _cache[src] = None
        return None


def make_placeholder(w_px: int, h_px: int) -> PILImage.Image:
    img  = PILImage.new("RGB", (w_px, h_px), (215, 215, 215))
    draw = ImageDraw.Draw(img)
    cx, cy = w_px // 2, h_px // 2
    r = min(w_px, h_px) // 5
    draw.ellipse([cx-r, cy-h_px//4-r, cx+r, cy-h_px//4+r], fill=(170, 170, 170))
    bw = w_px * 0.50
    draw.ellipse([cx-bw/2, cy, cx+bw/2, h_px*0.88], fill=(170, 170, 170))
    return img


def center_crop(img: PILImage.Image, tw: int, th: int) -> PILImage.Image:
    iw, ih = img.size
    if iw/ih > tw/th:
        nw = int(ih * tw/th); l = (iw-nw)//2; img = img.crop((l,0,l+nw,ih))
    else:
        nh = int(iw * th/tw); t = (ih-nh)//2; img = img.crop((0,t,iw,t+nh))
    return img.resize((tw, th), PILImage.LANCZOS)


def pil_to_rl(img: PILImage.Image) -> ImageReader:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=88)
    buf.seek(0)
    return ImageReader(buf)


# ═══════════════════════════════════════════════════════════════════════════════
# DATA LOADING
# ═══════════════════════════════════════════════════════════════════════════════

def load_data(csv_path: str) -> List[College]:
    df = pd.read_csv(csv_path)
    df.columns = [c.strip().lower() for c in df.columns]

    for req in ("college", "program", "name"):
        if req not in df.columns:
            raise ValueError(f"CSV is missing required column: '{req}'")

    for opt in ("address", "honor", "image"):
        if opt not in df.columns:
            df[opt] = ""

    df = df.fillna("").astype(str)
    for col in df.columns:
        df[col] = df[col].str.strip()

    df["_rank"] = df["honor"].str.lower().map(lambda h: HONOR_RANK.get(h, 3))
    df = df.sort_values(["college", "program", "_rank", "name"])

    colleges: List[College] = []
    for col_name, col_df in df.groupby("college", sort=False):
        programs: List[Program] = []
        for prog_name, prog_df in col_df.groupby("program", sort=False):
            students = [
                Student(r["name"], r["address"], r["honor"], r["image"])
                for _, r in prog_df.iterrows()
            ]
            programs.append(Program(name=prog_name, students=students))
        colleges.append(College(name=col_name, programs=programs))
    return colleges


# ═══════════════════════════════════════════════════════════════════════════════
# BOOKLET GENERATOR
# ═══════════════════════════════════════════════════════════════════════════════

class BookletGenerator:
    """
    Layout model
    ────────────
    • Each college occupies one or more pages.
    • The page grid area = PAGE_H - MARGIN_TOP - H_COLLEGE_STRIP - MARGIN_BOTTOM
    • Grid is ROWS × COLS.  Each row_slot_h = grid_area / ROWS.
    • A program bar (H_PROGRAM_STRIP) is drawn at the TOP of the first row slot
      where a new program starts.  It reduces the available cell height for that row.
    • Small programs (≤ COLS students) do NOT force a new row; the next program
      can start in the remaining columns of the same row.
    """

    def __init__(
        self,
        output_pdf:    str,
        bg_image_path: Optional[str] = None,
        font_name:     str = "Helvetica",
    ):
        self.font_name  = font_name
        self.output_pdf = output_pdf

        self.cv = rl_canvas.Canvas(output_pdf, pagesize=(PAGE_W, PAGE_H))
        self.cv.setTitle("Graduation Souvenir Booklet")

        self.bg_rl: Optional[ImageReader] = None
        if bg_image_path:
            bg = load_pil_image(bg_image_path)
            if bg:
                bg = bg.resize((int(PAGE_W*4), int(PAGE_H*4)), PILImage.LANCZOS)
                self.bg_rl = pil_to_rl(bg)

        # Layout constants
        self.content_w   = PAGE_W - MARGIN_LEFT - MARGIN_RIGHT
        self.grid_top    = PAGE_H - MARGIN_TOP - 0.10*cm
        self.grid_bottom = MARGIN_BOTTOM
        self.grid_h      = self.grid_top - self.grid_bottom
        self.row_slot_h  = self.grid_h / ROWS
        self.cell_w      = self.content_w / COLS

        # Photo sizing (portrait 4:5)
        self.photo_w = self.cell_w * 0.80
        self.photo_h = self.photo_w * 1.20
        self.text_h  = 1.30 * cm    # reserved below photo for name/addr/honor

        self._page_count = 0

    # ── Font helpers ──────────────────────────────────────────────────────────

    def _font(self, style: str = "") -> str:
        b = self.font_name
        if b == "Helvetica":
            if style == "bold":   return "Helvetica-Bold"
            if style == "italic": return "Helvetica-Oblique"
        elif b == "Times-Roman":
            if style == "bold":   return "Times-Bold"
            if style == "italic": return "Times-Italic"
        return b

    def _draw_center(
        self, text: str, cx: float, y: float,
        font: str, size: float, color: colors.Color,
        max_w: Optional[float] = None,
    ):
        if max_w:
            while size > 4.0 and self.cv.stringWidth(text, font, size) > max_w:
                size -= 0.3
        self.cv.setFont(font, size)
        self.cv.setFillColor(color)
        self.cv.drawCentredString(cx, y, text)

    # ── Page primitives ───────────────────────────────────────────────────────

    def _start_page(self, college_name: str):
        """Draw background. Call at the start of every new page."""
        if self.bg_rl:
            self.cv.drawImage(self.bg_rl, 0, 0,
                              width=PAGE_W, height=PAGE_H,
                              preserveAspectRatio=False)
            self.cv.setFillColor(colors.Color(1, 1, 1, alpha=0.58))
            self.cv.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
        else:
            self.cv.setFillColor(colors.Color(1, 1, 1, alpha=0))
            self.cv.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)

    def _end_page(self):
        self._page_count += 1
        self.cv.showPage()

    def _draw_college_title_page(self, college_name: str):
        """Draw a full dedicated title page for a college."""
        if self.bg_rl:
            self.cv.drawImage(self.bg_rl, 0, 0,
                              width=PAGE_W, height=PAGE_H,
                              preserveAspectRatio=False)
            self.cv.setFillColor(colors.Color(1, 1, 1, alpha=0.58))
            self.cv.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
        else:
            self.cv.setFillColor(colors.Color(1, 1, 1, alpha=0))
            self.cv.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)

        # Decorative full-width banner behind the name
        banner_h = 4.0 * cm
        banner_y = PAGE_H / 2 - banner_h / 2
        self.cv.setFillColor(C_COLLEGE_BG)
        self.cv.roundRect(MARGIN_LEFT, banner_y, self.content_w, banner_h,
                          radius=8, fill=1, stroke=0)

        # Accent line above
        self.cv.setStrokeColor(C_COLLEGE_FG)
        self.cv.setLineWidth(1.5)
        self.cv.line(MARGIN_LEFT + 1.0*cm, banner_y + banner_h + 0.25*cm,
                     PAGE_W - MARGIN_RIGHT - 1.0*cm, banner_y + banner_h + 0.25*cm)
        # Accent line below
        self.cv.line(MARGIN_LEFT + 1.0*cm, banner_y - 0.25*cm,
                     PAGE_W - MARGIN_RIGHT - 1.0*cm, banner_y - 0.25*cm)

        # College name — auto-shrink to fit
        font = self._font("bold")
        size = 28.0
        max_w = self.content_w - 1.2*cm
        while size > 10.0 and self.cv.stringWidth(college_name.upper(), font, size) > max_w:
            size -= 0.5
        self.cv.setFont(font, size)
        self.cv.setFillColor(C_COLLEGE_FG)
        self.cv.drawCentredString(PAGE_W / 2, banner_y + banner_h * 0.36, college_name.upper())

        self._end_page()

    # ── Row-slot geometry ─────────────────────────────────────────────────────

    def _row_y_top(self, row_idx: int) -> float:
        """Top y of a row slot."""
        return self.grid_top - row_idx * self.row_slot_h

    def _draw_program_bar(self, name: str, top_y: float) -> float:
        """Draw program bar; return y just below it (i.e. top of cell content)."""
        bar_y = top_y - H_PROGRAM_STRIP
        self.cv.setFillColor(C_PROGRAM_BG)
        self.cv.roundRect(MARGIN_LEFT, bar_y, self.content_w, H_PROGRAM_STRIP,
                          radius=2, fill=1, stroke=0)
        self._draw_center(
            name, PAGE_W/2, bar_y + H_PROGRAM_STRIP*0.22,
            self._font("italic"), PT_PROGRAM, C_PROGRAM_FG,
            max_w=self.content_w - 0.5*cm,
        )
        return bar_y - H_PROGRAM_GAP

    # ── Student cell ──────────────────────────────────────────────────────────

    def _draw_student_cell(
        self,
        student:  Student,
        col_idx:  int,
        cell_top: float,
        cell_bot: float,
    ):
        cell_h = cell_top - cell_bot
        cx     = MARGIN_LEFT + col_idx * self.cell_w + self.cell_w / 2

        # Photo — scale to fit
        avail_ph = cell_h - self.text_h - 0.12*cm
        ph = min(self.photo_h, avail_ph)
        pw = ph / 1.20
        px = cx - pw/2
        py = cell_top - ph - 0.08*cm

        pil = load_pil_image(student.image)
        if pil is None:
            pil = make_placeholder(int(pw*4), int(ph*4))
        else:
            pil = center_crop(pil, int(pw*4), int(ph*4))

        self.cv.drawImage(pil_to_rl(pil), px, py,
                          width=pw, height=ph,
                          preserveAspectRatio=False)
        self.cv.setStrokeColor(C_PHOTO_BORDER)
        self.cv.setLineWidth(0.4)
        self.cv.rect(px, py, pw, ph, fill=0, stroke=1)

        # Text
        ty = py - 0.10*cm

        def line(txt: str, fstyle: str, fsize: float, fc, sp: float):
            nonlocal ty
            if not txt:
                return
            max_ch = max(int(self.cell_w / (fsize * 0.50)), 14)
            for ln in (textwrap.wrap(txt, max_ch) or [txt])[:2]:
                self.cv.setFont(self._font(fstyle), fsize)
                self.cv.setFillColor(fc)
                self.cv.drawCentredString(cx, ty, ln)
                ty -= sp

        line(student.name,    "bold",   PT_NAME,    C_NAME,    0.29*cm)
        line(student.address, "",       PT_ADDRESS, C_ADDRESS, 0.25*cm)
        line(student.honor,   "italic", PT_HONOR,   C_HONOR,   0.23*cm)

    # ── Main generation ───────────────────────────────────────────────────────

    def generate(self, colleges: List[College]):

        for college in colleges:
            self._draw_college_title_page(college.name)
            self._start_page(college.name)

            row_idx  = 0
            col_idx  = 0
            # Per-row cell bounds (set when col_idx hits 0)
            c_top: Optional[float] = None
            c_bot: Optional[float] = None
            prev_prog_start_col: Optional[int] = None  # for divider

            for prog_idx, program in enumerate(college.programs):
                students = program.students
                n        = len(students)

                # Determine if we can continue in the current partial row
                remaining = COLS - col_idx
                continue_row = (
                    col_idx > 0
                    and n <= remaining
                    and prev_prog_start_col is not None
                )

                if col_idx > 0 and not continue_row:
                    # Flush to next row
                    col_idx  = 0
                    row_idx += 1
                    c_top, c_bot = None, None

                for s_idx, student in enumerate(students):

                    # ── New row setup ──────────────────────────────────────
                    if col_idx == 0 or c_top is None:
                        if row_idx >= ROWS:
                            self._end_page()
                            self._start_page(college.name)
                            row_idx = 0
                            col_idx = 0

                        slot_top = self._row_y_top(row_idx)
                        slot_bot = self._row_y_top(row_idx + 1) + 0.04*cm

                        # Only draw the program bar when we're at col 0
                        # of this row AND it's the first student of the program
                        if col_idx == 0 and s_idx == 0:
                            c_top = self._draw_program_bar(program.name, slot_top)
                        elif col_idx == 0 and s_idx > 0:
                            # Continuation page: repeat program bar
                            c_top = self._draw_program_bar(program.name, slot_top)
                        else:
                            c_top = slot_top if c_top is None else c_top

                        c_bot = slot_bot

                    # When continuing a row from a previous program,
                    # draw a tiny inline program label above the first student
                    if s_idx == 0 and continue_row and col_idx > 0:
                        lx = MARGIN_LEFT + col_idx * self.cell_w
                        lw = min(n, remaining) * self.cell_w
                        bar_y = (c_top or self._row_y_top(row_idx)) - H_PROGRAM_STRIP
                        self.cv.setFillColor(C_PROGRAM_BG)
                        self.cv.roundRect(lx, bar_y, lw, H_PROGRAM_STRIP,
                                          radius=2, fill=1, stroke=0)
                        self._draw_center(
                            program.name,
                            lx + lw/2, bar_y + H_PROGRAM_STRIP*0.22,
                            self._font("italic"), PT_PROGRAM - 1, C_PROGRAM_FG,
                            max_w=lw - 0.2*cm,
                        )

                    # ── Draw the student ──────────────────────────────────
                    self._draw_student_cell(
                        student, col_idx, c_top, c_bot  # type: ignore
                    )

                    col_idx += 1
                    if col_idx >= COLS:
                        col_idx  = 0
                        row_idx += 1
                        c_top, c_bot = None, None

                prev_prog_start_col = col_idx
                continue_row = False  # reset for next iteration

            self._end_page()

        self.cv.save()


# ═══════════════════════════════════════════════════════════════════════════════
# PDF → PNG EXPORT
# ═══════════════════════════════════════════════════════════════════════════════

def export_pages_as_png(pdf_path: str, out_dir: str, dpi: int = 150) -> List[str]:
    try:
        from pdf2image import convert_from_path  # type: ignore
    except ImportError:
        print("  [INFO] pdf2image not installed; skipping PNG export.")
        print("         Run: pip install pdf2image  (also needs poppler)")
        return []
    try:
        pages = convert_from_path(pdf_path, dpi=dpi)
        out = []
        for i, pg in enumerate(pages, 1):
            p = os.path.join(out_dir, f"page_{i:03d}.png")
            pg.save(p, "PNG")
            out.append(p)
            print(f"  → {p}")
        return out
    except Exception as exc:
        print(f"  [WARN] PNG export error: {exc}")
        return []


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="graduation_booklet",
        description="Generate a print-ready graduation souvenir booklet (23 cm × 31 cm).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("csv",  help="Path to input CSV file.")
    p.add_argument("-b", "--background", default=None, metavar="IMG",
                   help="Background image (path or URL) applied to every page.")
    p.add_argument("-o", "--output", default="output", metavar="DIR",
                   help="Output folder (created automatically).")
    p.add_argument("--pdf-name", default="graduation_booklet.pdf",
                   help="Output PDF filename.")
    p.add_argument("--font", default="Helvetica",
                   choices=["Helvetica", "Times-Roman", "Courier"],
                   help="Base font family.")
    p.add_argument("--no-images", action="store_true",
                   help="Skip exporting pages as PNG.")
    p.add_argument("--dpi", type=int, default=150,
                   help="DPI for PNG page exports.")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    os.makedirs(args.output, exist_ok=True)
    pdf_path = os.path.join(args.output, args.pdf_name)

    print(f"📖  Reading CSV : {args.csv}")
    colleges = load_data(args.csv)
    ts = sum(len(s.students) for c in colleges for s in c.programs)
    tp = sum(len(c.programs)  for c in colleges)
    print(f"    {ts} students · {tp} programs · {len(colleges)} colleges")

    print(f"\n🖨️   Building PDF …")
    BookletGenerator(
        output_pdf    = pdf_path,
        bg_image_path = args.background,
        font_name     = args.font,
    ).generate(colleges)
    print(f"✅  PDF saved  → {pdf_path}")

    if not args.no_images:
        print(f"\n🖼️   Exporting PNG pages (dpi={args.dpi}) …")
        imgs = export_pages_as_png(pdf_path, args.output, dpi=args.dpi)
        if imgs:
            print(f"    {len(imgs)} page image(s) saved.")

    print(f"\n🎓  Done!  Output: {args.output}/")


if __name__ == "__main__":
    main()
