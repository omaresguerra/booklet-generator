# Graduation Souvenir Booklet Generator

Generates a **print-ready PDF (23 cm × 31 cm)** graduation souvenir booklet from a CSV roster,
with optional PNG page exports for digital distribution or proofing.

---

## Features

| Feature | Detail |
|---|---|
| Page size | **Exact** 23 cm × 31 cm |
| Grid layout | 3 columns × 3 rows = 9 students/page |
| Sorting | Summa → Magna → Cum Laude → No honor, then alphabetical |
| Small programs | ≤ 3 students share a row with the next program |
| Program headers | Repeated on every new page/row segment |
| Background image | Stretched to full page, with white overlay for readability |
| Missing photos | Graceful grey silhouette placeholder |
| PNG export | Each page exported as high-resolution PNG |
| Font choice | Helvetica, Times-Roman, or Courier |

---

## Installation

```bash
pip install reportlab pandas Pillow requests

# Optional: for PNG page export
pip install pdf2image
# Also install poppler:
#   macOS:   brew install poppler
#   Ubuntu:  sudo apt install poppler-utils
#   Windows: https://github.com/oschwartz10612/poppler-windows/releases
```

---

## CSV Format

```csv
college,program,name,address,honor,image
College of Engineering,BS Computer Engineering,Juan dela Cruz,Manila City,Summa Cum Laude,
College of Engineering,BS Computer Engineering,Maria Santos,Quezon City,Magna Cum Laude,https://example.com/photo.jpg
College of Arts,BA Communication,Ana Reyes,Quezon City,Cum Laude,/path/to/local/photo.jpg
College of Arts,BA Communication,Pedro Bautista,Makati City,,
```

**Required columns:** `college`, `program`, `name`

**Optional columns:** `address`, `honor`, `image`

**Honor values accepted:**
- `Summa Cum Laude`
- `Magna Cum Laude`
- `Cum Laude`
- *(empty = no honor)*

**Image column:** URL (http/https) or local file path. Leave blank for placeholder.

---

## Usage

### Basic
```bash
python graduation_booklet.py students.csv
```
Output goes to `output/graduation_booklet.pdf`

### With background image
```bash
python graduation_booklet.py students.csv -b background.jpg
```

### Custom output folder and PDF name
```bash
python graduation_booklet.py students.csv -o my_output/ --pdf-name batch2025.pdf
```

### Export pages as PNG (requires pdf2image + poppler)
```bash
python graduation_booklet.py students.csv -o output/
# PNG files: output/page_001.png, page_002.png, ...
```

### High-resolution export at 300 DPI
```bash
python graduation_booklet.py students.csv --dpi 300
```

### Use Times-Roman font
```bash
python graduation_booklet.py students.csv --font Times-Roman
```

### Skip PNG export (PDF only)
```bash
python graduation_booklet.py students.csv --no-images
```

### Full example with all options
```bash
python graduation_booklet.py \
    graduates_2025.csv \
    --background campus_bg.jpg \
    --output booklet_output/ \
    --pdf-name graduation_2025.pdf \
    --font Times-Roman \
    --dpi 200
```

---

## CLI Reference

```
usage: graduation_booklet [-h] [-b IMG] [-o DIR] [--pdf-name FILE]
                          [--font {Helvetica,Times-Roman,Courier}]
                          [--no-images] [--dpi DPI]
                          csv

positional arguments:
  csv                   Path to input CSV file.

options:
  -h, --help            show this help message and exit
  -b IMG, --background IMG
                        Background image (path or URL) applied to every page. (default: None)
  -o DIR, --output DIR  Output folder (created automatically). (default: output)
  --pdf-name FILE       Output PDF filename. (default: graduation_booklet.pdf)
  --font {Helvetica,Times-Roman,Courier}
                        Base font family. (default: Helvetica)
  --no-images           Skip exporting pages as PNG. (default: False)
  --dpi DPI             DPI for PNG page exports. (default: 150)
```

---

## Output Structure

```
output/
├── graduation_booklet.pdf   ← Print-ready PDF
├── page_001.png             ← Page 1 preview (if pdf2image installed)
├── page_002.png
└── ...
```

---

## Layout Diagram

```
┌─────────────────────────────────────────┐  ← 23 cm
│ ███████  COLLEGE OF ENGINEERING  ██████ │  ← College strip (navy/gold)
│ ▓▓▓▓▓▓▓▓  BS Computer Engineering  ▓▓▓ │  ← Program bar (dark blue)
│  [photo]    [photo]    [photo]          │
│   Name       Name       Name           │
│   Address    Address    Address        │  ← Row 1
│   Honor      Honor      Honor          │
│ ▓▓▓▓▓▓▓▓  BS Electrical Engineering ▓▓ │
│  [photo]    [photo]    [photo]          │
│   Name       Name       Name           │  ← Row 2
│   Address    Address    Address        │
│  [photo]    [photo]    [photo]          │
│   Name       Name       Name           │  ← Row 3
└─────────────────────────────────────────┘  ← 31 cm
```

---

## Tips

- **Background image:** Use a campus photo or design at least 2000×2700 px for sharp output.
- **Student photos:** 4:5 (portrait) ratio works best; other ratios are center-cropped automatically.
- **Print resolution:** Use `--dpi 300` for proof images suitable for professional printing.
- **Font:** `Times-Roman` gives a more traditional, formal look for formal booklets.
