"""Compare printed plots and inspect figures inside the compiled manuscript."""

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import sys

VENDOR = Path(__file__).resolve().parents[1] / "third_party/paperdraw/scripts"
sys.path.insert(0, str(VENDOR))
try:
    import figkit as fk
    from matplotlib.patches import Rectangle
    from matplotlib.lines import Line2D
except ImportError as exc:
    raise SystemExit(
        f"{exc}. Install with python -m pip install -r tools/requirements-paperdraw.txt"
    ) from exc

INK = "#162e45"
MUTED = "#40576c"
GRID = "#d6e0e7"
COLORS = ("#2166ac", "#008469", "#c37910", "#77529b")
WIDTH = 486


def rect(c, x, y, w, h, color):
    c.fig.add_artist(
        Rectangle(
            (x / c.W, 1 - (y + h) / c.H),
            w / c.W,
            h / c.H,
            transform=c.fig.transFigure,
            facecolor=color,
            edgecolor="none",
            zorder=0,
        )
    )


def dot(c, x, y, color, marker="o"):
    c.fig.add_artist(
        Line2D(
            [x / c.W],
            [1 - y / c.H],
            marker=marker,
            markersize=5.6,
            markeredgecolor="white",
            markeredgewidth=0.5,
            markerfacecolor=color,
            transform=c.fig.transFigure,
        )
    )


def write(c, path):
    path = Path(path)
    c.fig.savefig(path, metadata={"CreationDate": None, "ModDate": None})
    fk.plt.close(c.fig)


def table(labels, headings, values, path, style="dots", width=WIDTH, colors=COLORS):
    """One common zero-based percentage scale in every column."""
    fk.use(width=width)
    # Use literal input labels. Do not silently substitute missing glyphs.
    fk.plt.rcParams.update({"text.parse_math": False, "text.usetex": False})
    from matplotlib.ft2font import FT2Font

    cmap = FT2Font(str(fk.FONTS / "Lexend-Regular.ttf")).get_charmap()
    if any(ord(ch) not in cmap for label in labels + headings for ch in label):
        raise ValueError("label contains characters unavailable in Lexend")
    if style == "interval":
        return interval_plot(labels, values, path, width)
    label_width = max(46, max(fk.text_width(s, 8) for s in labels) + 15)
    step = (width - label_width) / len(headings)
    if step < 76 or any(fk.text_width(h, 8, "bold") > step - 6 for h in headings):
        raise ValueError(
            "labels do not fit at printed size; shorten names or increase width"
        )
    if style == "matrix":
        return compact_table(labels, headings, values, path, step, label_width)
    c = fk.Canvas(37 + len(labels) * 20)
    c.text(3, 13, "Method", 8, "bold", color=INK)
    c.text(3, 26, "Percent", 7.4, color=MUTED)
    c.rule(0, width, 31, color=GRID)
    for i, label in enumerate(labels):
        y = 42 + 20 * i
        if i % 2 == 0:
            rect(c, 0, y - 10, width, 20, "#f2f6f9")
        c.text(3, y + 2.7, label, 8, color=INK)
    for j, heading in enumerate(headings):
        x = label_width + step * j
        span = step - 39
        color = colors[j % len(colors)]
        c.text(x - 2, 13, heading, 8, "bold", color=fk.shade(color, 0.24))
        for tick in (0, 50, 100) if span >= 55 else (0, 100):
            c.text(x + span * tick / 100, 26, str(tick), 7.4, ha="center", color=MUTED)
        for i, row in enumerate(values):
            value = row[j]
            if not 0 <= value <= 100:
                raise ValueError("expected percentage in [0,100]")
            y = 42 + 20 * i
            end = x + span * value / 100
            if style == "dots":
                c.rule(x, x + span, y, 1.1, color=GRID)
                c.rule(x, end, y, 1.4, color=fk.tint(color, 0.25))
                dot(c, end, y, color, ("o", "s", "D", "^")[j % 4])
            else:
                rect(c, x, y - 3.2, span, 6.4, "#e3ebf1")
                rect(c, x, y - 3.2, end - x, 6.4, color)
            c.text(
                x + step - 6,
                y + 2.7,
                f"{value:.1f}",
                7.8,
                "bold",
                ha="right",
                color=INK,
            )
    write(c, path)


def wilson(k, n):
    """Two-sided 95% Wilson score interval for one binomial proportion."""
    if not 0 <= k <= n or n == 0:
        raise ValueError("expected 0 <= successes <= total with positive total")
    z = 1.959963984540054
    rate = k / n
    center = (k + z * z / 2) / (n + z * z)
    half = z * math.sqrt(k * (1 - rate) + z * z / 4) / (n + z * z)
    return rate, max(0, center - half), min(1, center + half)


def interval_plot(labels, values, path, width):
    rows = []
    for k, n in values:
        rate, lo, hi = wilson(k, n)
        rows.append((rate, lo, hi, f"{k}/{n}", f"{rate:.1%}  [{lo:.1%}, {hi:.1%}]"))
    left = max(46, max(fk.text_width(label, 8) for label in labels) + 18)
    counts = left + max(32, max(fk.text_width(r[3], 8) for r in rows))
    start = counts + 18
    end = width - max(114, max(fk.text_width(r[4], 8) for r in rows) + 18)
    if end - start < 76:
        raise ValueError("counts and intervals do not fit at printed size")
    c = fk.Canvas(27 + 20 * len(rows))
    c.text(3, 13, "Method", 8, "bold", color=INK)
    c.text(counts, 13, "k/n", 8, "bold", ha="right", color=INK)
    c.text(width - 3, 13, "Rate  [95% Wilson CI]", 8, "bold", ha="right", color=INK)

    def x(p):
        return start + p * (end - start)

    for t in (0, 0.5, 1):
        c.text(x(t), 13, f"{t:.0%}", 7.4, ha="center", color=MUTED)
        rect(c, x(t) - 0.25, 18, 0.5, len(rows) * 20, GRID)
    c.rule(0, width, 18, color=GRID)
    for i, (rate, lo, hi, count, ci) in enumerate(rows):
        y = 29 + 20 * i
        c.text(3, y + 2.6, labels[i], 8, color=INK)
        c.text(counts, y + 2.6, count, 8, ha="right", color=MUTED)
        rect(c, x(lo), y - 0.65, x(hi) - x(lo), 1.3, COLORS[0])
        for t in (lo, hi):
            rect(c, x(t) - 0.5, y - 3, 1, 6, COLORS[0])
        dot(c, x(rate), y, INK)
        c.text(width - 3, y + 2.6, ci, 8, ha="right", color=INK)
    write(c, path)


def review(pdf, width):
    import figcheck

    import pymupdf

    try:
        page, facts, findings = figcheck.check(pdf, width)
    except pymupdf.FileDataError as exc:
        raise ValueError(f"Expected a readable figure PDF, got {pdf}") from exc
    if not text_spans(page):
        findings.append(
            ("ERROR", "coverage", "no extractable text to verify in this figure")
        )
    page.parent.close()
    return dict(file=Path(pdf).name, facts=facts, findings=findings)


def preview(items, out, columns=2):
    import sheet
    import pymupdf
    from PIL import Image

    images = []
    for title, pdf in items:
        with pymupdf.open(pdf) as doc:
            pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(3, 3), alpha=False)
            images.append(
                (title, Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
            )
    from contextlib import redirect_stdout

    with redirect_stdout(sys.stderr):
        sheet.grid(images, str(out), width=1120, per_row=columns)


def parse(raw):
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True))
    if not rows or not 2 <= len(rows[0]) <= 5 or not 2 <= len(rows) <= 31:
        raise ValueError("expected a header, 1-30 methods and 1-4 metrics")
    header, *body = rows
    if any(
        len(r) != len(header) or any(not c.strip() or not c.isprintable() for c in r)
        for r in rows
    ):
        raise ValueError("empty, multiline or ragged CSV cells")
    labels = [r[0].strip() for r in body]
    headings = [s.strip() for s in header[1:]]
    if len(set(labels)) != len(labels) or len(set(headings)) != len(headings):
        raise ValueError("method and metric names must be unique")
    if headings == ["Successes", "Total"]:
        if header[0].strip() != "Method":
            raise ValueError("expected Method,Successes,Total")
        if any(
            not v.strip().isascii() or not v.strip().isdecimal() or len(v.strip()) > 15
            for r in body
            for v in r[1:]
        ):
            raise ValueError("expected unsigned integer counts up to 15 digits")
        counts = [[int(v) for v in r[1:]] for r in body]
        for k, n in counts:
            wilson(k, n)
        return labels, headings, counts
    values = [[float(s) for s in r[1:]] for r in body]
    if any(not math.isfinite(v) or not 0 <= v <= 100 for r in values for v in r):
        raise ValueError("expected finite percentages in [0,100]")
    return labels, headings, values


def compact_table(labels, headings, values, path, step, label_width):
    """A compact alternative with redundant value labels and linear colour intensity."""
    c = fk.Canvas(26 + 15 * len(labels))
    c.text(3, 13, "Method", 8, "bold", color=INK)
    for j, h in enumerate(headings):
        c.text(label_width + (j + 0.5) * step, 13, h, 8, "bold", ha="center", color=INK)
    c.rule(0, c.W, 18, color=GRID)
    for i, (label, row) in enumerate(zip(labels, values)):
        y = 27 + 15 * i
        c.text(3, y + 2.6, label, 8, color=INK)
        for j, v in enumerate(row):
            x = label_width + j * step
            rect(
                c, x + 1, y - 7, step - 2, 14, fk.tint(COLORS[0], 0.97 - 0.48 * v / 100)
            )
            c.text(
                x + step / 2, y + 2.6, f"{v:.1f}%", 7.7, "bold", ha="center", color=INK
            )
    write(c, path)


def recommend(plots, n, m, choice):
    # Never let a layout preference override a failed check.
    preference = "matrix" if n >= 10 and m >= 2 else "bars" if m == 1 else "dots"
    eligible = [r for r in plots if not any(f[0] == "ERROR" for f in r["findings"])]
    if choice != "auto":
        eligible = [r for r in eligible if r["file"] == choice + ".pdf"]
    if not eligible:
        return None
    best = min(
        eligible, key=lambda r: (len(r["findings"]), r["file"] != preference + ".pdf")
    )
    return best["file"]


def text_spans(page, font=""):
    import pymupdf

    return [
        s
        for block in page.get_text(
            "dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
        )["blocks"]
        for line in block.get("lines", [])
        for s in line["spans"]
        if font.casefold() in s["font"].casefold() and s["text"].strip()
    ]


def placement_transform(reference, placed):
    """Match a complete set of labels after translation and uniform scaling."""
    if not reference or len(reference) != len(placed):
        return None
    a = reference[0]
    if a["size"] <= 0:
        return None
    for b in placed:
        if b["text"] != a["text"] or b["size"] <= 0:
            continue
        scale = b["size"] / a["size"]
        dx, dy = (v - u * scale for u, v in zip(a["origin"], b["origin"]))
        remaining = placed.copy()
        for src in reference:
            x, y = src["origin"]
            for index, dest in enumerate(remaining):
                if (
                    src["text"] == dest["text"]
                    and src["font"] == dest["font"]
                    and abs(src["size"] * scale - dest["size"]) <= 0.05
                    and abs(x * scale + dx - dest["origin"][0]) <= 0.25
                    and abs(y * scale + dy - dest["origin"][1]) <= 0.25
                ):
                    remaining.pop(index)
                    break
            else:
                break
        if not remaining:
            return scale, dx, dy
    return None


def vector_match(src, dst, transform):
    """Compare PyMuPDF path commands in paint order under the label transform."""
    scale, dx, dy = transform
    for key in (
        "type",
        "fill",
        "color",
        "stroke_opacity",
        "fill_opacity",
        "closePath",
        "lineJoin",
        "lineCap",
        "dashes",
        "even_odd",
    ):
        if src[key] != dst[key]:
            return False
    if abs((src["width"] or 0) * scale - (dst["width"] or 0)) > 0.01:
        return False
    if len(src["items"]) != len(dst["items"]):
        return False
    for a, b in zip(src["items"], dst["items"]):
        if a[0] != b[0] or a[0] not in ("re", "l", "c", "qu"):
            return False
        if a[0] == "re":
            if a[2] != b[2]:
                return False
            left, right = (a[1].tl, a[1].br), (b[1].tl, b[1].br)
        elif a[0] == "qu":
            left, right = a[1], b[1]
        else:
            left, right = a[1:], b[1:]
        for u, v in zip(left, right, strict=True):
            if abs(u.x * scale + dx - v.x) > 0.1 or abs(u.y * scale + dy - v.y) > 0.1:
                return False
    return True


def verify_vectors(ref, page, transform):
    scale, dx, dy = transform

    def overlaps(rect):
        x0, y0, x1, y1 = rect
        return (
            x1 >= dx - 0.1
            and y1 >= dy - 0.1
            and x0 <= dx + scale * ref.rect.width + 0.1
            and y0 <= dy + scale * ref.rect.height + 0.1
        )

    source = ref.get_drawings()
    placed = [d for d in page.get_drawings() if overlaps(d["rect"])]
    raster = bool(ref.get_image_info()) or any(
        overlaps(i["bbox"]) for i in page.get_image_info()
    )
    matched = (
        not raster
        and len(source) == len(placed)
        and all(vector_match(a, b, transform) for a, b in zip(source, placed))
    )
    return dict(
        source_paths=len(source),
        placed_paths=len(placed),
        raster=raster,
        matched=matched,
    )


def figure_map(items):
    figures = {}
    for item in items:
        number, _, path = item.partition("=")
        if (
            not number.isdecimal()
            or int(number) < 1
            or not path
            or int(number) in figures
        ):
            raise ValueError("use one --figure PAGE=PDF per positive page number")
        figures[int(number)] = Path(path)
    return figures


def verify_placements(doc, figures, report):
    import pymupdf

    report["figures"] = []
    for num, src in figures.items():
        raw = src.read_bytes()
        with pymupdf.open(stream=raw, filetype="pdf") as ref:
            if len(ref) != 1:
                raise ValueError(f"{src.name}: expected a single figure page")
            labels = text_spans(ref[0], report["font"])
            page = doc[num - 1] if 1 <= num <= len(doc) else None
            placed = text_spans(page, report["font"]) if page is not None else []
            transform = placement_transform(labels, placed)
            vectors = verify_vectors(ref[0], page, transform) if transform else None
        matched = vectors is not None and vectors["matched"]
        report["figures"].append(
            dict(
                page=num,
                file=src.name,
                sha256=hashlib.sha256(raw).hexdigest(),
                source_spans=len(labels),
                placed_spans=len(placed),
                vectors=vectors,
                matched=matched,
            )
        )
        if vectors is not None and not matched:
            report["findings"].append(
                [
                    "ERROR",
                    "graphics",
                    f"page {num}: vector mismatch or unsupported image in {src.name}",
                ]
            )
        elif not matched:
            report["findings"].append(
                [
                    "ERROR",
                    "placement",
                    f"page {num}: text or position mismatch for {src.name}",
                ]
            )


def manuscript(pdf, out, font, expected, figures=None):
    """Check figure text and referenced vectors after placement, including TeX scaling."""
    import pymupdf

    raw = pdf.read_bytes()
    report = dict(
        pdf_sha256=hashlib.sha256(raw).hexdigest(), font=font, pages=[], findings=[]
    )
    if not font.strip():
        raise ValueError("font filter must be nonempty")
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        report["total_pages"] = len(doc)
        if figures:
            verify_placements(doc, figures, report)
        out.mkdir(parents=True, exist_ok=False)
        for page in doc:
            spans = text_spans(page, font)
            if not spans:
                continue
            num = page.number + 1
            size = min(s["size"] for s in spans)
            if size < fk.MIN_TYPE - 0.05:
                report["findings"].append(
                    [
                        "ERROR",
                        "type",
                        f"page {num}: {size:.2f} pt below {fk.MIN_TYPE:g} pt",
                    ]
                )
            filename = f"page-{num:03d}.png"
            page.get_pixmap(
                matrix=pymupdf.Matrix(
                    1400 / max(page.rect.width, page.rect.height),
                    1400 / max(page.rect.width, page.rect.height),
                )
            ).save(out / filename)
            report["pages"].append(
                dict(
                    page=num, spans=len(spans), min_pt=round(size, 3), preview=filename
                )
            )
    seen = {p["page"] for p in report["pages"]}
    if not seen:
        report["findings"].append(["ERROR", "coverage", "no matching text spans"])
    if expected and (set(expected) - seen):
        report["findings"].append(
            [
                "ERROR",
                "coverage",
                f"missing expected pages {sorted(set(expected) - seen)}",
            ]
        )
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="mode", required=True)
    for mode in ("plot", "check"):
        arg = sub.add_parser(mode)
        arg.add_argument("input", type=Path)
        arg.add_argument(
            "--width", type=float, default=WIDTH, help="printed width in PDF points"
        )
        if mode == "plot":
            arg.add_argument("--out", type=Path, required=True)
            arg.add_argument(
                "--pick",
                choices=("auto", "dots", "bars", "matrix", "interval"),
                default="auto",
            )
    reader = sub.add_parser(
        "review", help="Build a local reading page for a trusted TeX manuscript"
    )
    reader.add_argument("input", type=Path)
    reader.add_argument("--out", type=Path, required=True)
    proof = sub.add_parser("manuscript")
    proof.add_argument("input", type=Path)
    proof.add_argument("--font", default="Lexend")
    proof.add_argument("--expect-pages", type=int, nargs="+")
    proof.add_argument(
        "--figure",
        action="append",
        default=[],
        metavar="PAGE=PDF",
        help="compare embedded labels and vectors to one original PDF per page",
    )
    proof.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    if a.mode in ("plot", "check") and not 100 <= a.width <= 1000:
        p.error("width must be between 100 and 1000 pt")
    try:
        if a.mode == "review":
            sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
            from tools.guide_review import review as reader_review

            result = reader_review(a.input, a.out)
            print(
                json.dumps(
                    dict(
                        page=str(a.out / "index.html"),
                        floats=len(result["floats"]),
                        notes=len(result["notes"])
                        + sum(len(f["notes"]) for f in result["floats"]),
                    )
                )
            )
            return 0
        if a.mode == "manuscript":
            report = manuscript(
                a.input, a.out, a.font, a.expect_pages, figure_map(a.figure)
            )
            (a.out / "checks.json").write_text(json.dumps(report, indent=2) + "\n")
            print(json.dumps(report, indent=2))
            return int(bool(report["findings"]))
        if a.mode == "plot":
            raw = a.input.read_bytes()
            data = parse(raw)
            counts = data[1] == ["Successes", "Total"]
            styles = ("interval",) if counts else ("dots", "bars", "matrix")
            if a.pick != "auto" and a.pick not in styles:
                raise ValueError(
                    "interval plots require Method,Successes,Total and vice versa"
                )
            a.out.mkdir(parents=True, exist_ok=False)
            items = []
            for style in styles:
                pdf = a.out / (style + ".pdf")
                table(*data, pdf, style, a.width)
                items.append((style.title(), pdf))
            preview(items, a.out / "compare.png", columns=len(styles))
            report = dict(
                csv_sha256=hashlib.sha256(raw).hexdigest(),
                width=a.width,
                plots=[review(pdf, a.width) for _, pdf in items],
            )
            report["pick"] = a.pick
            winner = recommend(report["plots"], len(data[0]), len(data[1]), a.pick)
            report["selected"] = winner
            if winner:
                selected = (a.out / winner).read_bytes()
                report["selected_sha256"] = hashlib.sha256(selected).hexdigest()
                (a.out / "selected.pdf").write_bytes(selected)
            (a.out / "checks.json").write_text(json.dumps(report, indent=2) + "\n")
        else:
            report = dict(plots=[review(a.input, a.width)])
    except ImportError as e:
        p.error(f"{e}. Install tools/requirements-paperdraw.txt in this interpreter.")
    except (ValueError, OSError, csv.Error) as e:
        p.error(str(e))
    print(json.dumps(report, indent=2))
    return int(any(f[0] == "ERROR" for r in report["plots"] for f in r["findings"]))


if __name__ == "__main__":
    sys.exit(main())
