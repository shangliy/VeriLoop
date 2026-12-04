#!/usr/bin/env python3
"""Figure Compliance, WCAG Palette Contrast & Metadata Hygiene Gate (stdlib-only).

Absorbs core deterministic auditing mechanisms from K-Dense `scientific-visualization`
(`image_metadata.py`, `palette_audit.py`, `publisher_profiles.json`) and AERS
`provenance_scrub.py` with zero third-party dependencies:

  1. Binary Figure Metadata & Integrity Inspection:
     - PNG : IHDR width/height/alpha, pHYs DPI, tEXt/iTXt/zTXt AI/C2PA/author metadata leaks
     - JPEG: SOF dimensions, JFIF DPI, EXIF/COM/C2PA JUMBF metadata leaks
     - PDF : MediaBox/CropBox physical dimensions (mm) with UserUnit, Type-3 bitmap font check,
             double-blind /Author /Creator metadata leak check
     - SVG : width/height/viewBox, inline hex palette extraction, AI/C2PA comment check
  2. Publisher / Venue Profile Screening:
     - Dated planning snapshots for `ml_venue` (SIGIR/NeurIPS/ICML/ACL), `nature`, `science`,
       `cell`, `plos`, and `ssci_aer`.
  3. WCAG 2.2 sRGB Contrast & CIE L* Grayscale Separation Audit:
     - Exact sRGB relative luminance contrast (`>= 3.0:1` graphical, `>= 4.5:1` text)
       and pairwise grayscale L* separation screening on palettes or SVG colors.

Exit codes:
  0  Figure audit PASSED
  2  Figure audit BLOCKED (hard compliance or hygiene violation)
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import math
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from typing import Any

PUBLISHER_PROFILES: dict[str, dict[str, Any]] = {
    "ml_venue": {
        "label": "ML/CS Top Venues (SIGIR / NeurIPS / ICML / ACL)",
        "preferred_formats": ["pdf", "eps", "svg", "png"],
        "min_raster_dpi": 300.0,
        "max_width_mm": 185.0,
        "max_file_bytes": 15_000_000,
        "forbid_alpha": False,
        "forbid_type3_fonts": True,
    },
    "nature": {
        "label": "Nature (flagship final snapshot, 2026-10-01)",
        "preferred_formats": ["pdf", "eps", "ai", "ps", "tiff", "jpeg", "jpg"],
        "min_raster_dpi": 300.0,
        "max_width_mm": 183.0,
        "max_height_mm": 247.0,
        "max_file_bytes": 20_000_000,
        "forbid_alpha": True,
        "forbid_type3_fonts": True,
    },
    "science": {
        "label": "Science / AAAS (revised snapshot)",
        "preferred_formats": ["pdf", "eps", "ai", "tiff"],
        "min_raster_dpi": 300.0,
        "max_width_mm": 184.0,
        "max_file_bytes": 20_000_000,
        "forbid_alpha": True,
        "forbid_type3_fonts": True,
    },
    "cell": {
        "label": "Cell Press (final snapshot, 2026-10-01)",
        "preferred_formats": ["pdf", "tiff", "eps", "jpeg", "jpg"],
        "min_raster_dpi": 300.0,
        "max_width_mm": 174.0,
        "max_file_bytes": 20_000_000,
        "forbid_alpha": True,
        "forbid_type3_fonts": True,
    },
    "plos": {
        "label": "PLOS Research Journals",
        "preferred_formats": ["tiff", "eps", "pdf"],
        "min_raster_dpi": 300.0,
        "max_width_mm": 190.5,
        "max_file_bytes": 10_000_000,
        "forbid_alpha": True,
        "forbid_type3_fonts": True,
    },
    "ssci_aer": {
        "label": "SSCI / AER / Applied Economics Journals",
        "preferred_formats": ["pdf", "eps", "svg", "png", "tiff"],
        "min_raster_dpi": 300.0,
        "max_width_mm": 180.0,
        "max_file_bytes": 15_000_000,
        "forbid_alpha": False,
        "forbid_type3_fonts": True,
    },
}

# Okabe-Ito colorblind-safe default reference palette (matches VeriLoop paper_bind.py)
OKABE_ITO_ON_WHITE = ["#0072B2", "#009E73", "#D55E00", "#CC79A7", "#1F2937", "#E69F00", "#56B4E9"]

AI_METADATA_MARKERS = re.compile(
    r"(?:c2pa|jumbf|midjourney|dall-?e|stable\s*diffusion|comfyui|automatic1111|openai\s*image|imagen|firefly|ai_generated)",
    re.I,
)
HEX_COLOR_RE = re.compile(r"#([0-9a-fA-F]{6})\b")


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"Invalid hex color: {hex_color!r}")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _srgb_channel_linear(c_255: int) -> float:
    c = c_255 / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    r, g, b = _hex_to_rgb(hex_color)
    return 0.2126 * _srgb_channel_linear(r) + 0.7152 * _srgb_channel_linear(g) + 0.0722 * _srgb_channel_linear(b)


def wcag_contrast_ratio(fg_hex: str, bg_hex: str = "#FFFFFF") -> float:
    l1 = relative_luminance(fg_hex)
    l2 = relative_luminance(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def cie_lstar(hex_color: str) -> float:
    """Compute perceptual lightness CIE L* (0..100) from sRGB relative luminance Y."""
    y = relative_luminance(hex_color)
    if y <= 216.0 / 24389.0:
        return y * (24389.0 / 27.0)
    return 116.0 * (y ** (1.0 / 3.0)) - 16.0


def audit_palette(
    colors: list[str],
    *,
    background: str = "#FFFFFF",
    role: str = "graphical",
    min_grayscale_delta_l: float = 8.0,
) -> dict[str, Any]:
    """Audit hex colors for WCAG 2.2 contrast and pairwise CIE L* grayscale separation."""
    min_ratio = 4.5 if role == "text" else 3.0
    normalized: list[str] = []
    for c in colors:
        c_clean = "#" + c.strip().lstrip("#").upper()
        if re.fullmatch(r"#[0-9A-F]{6}", c_clean) and c_clean != ("#" + background.strip().lstrip("#").upper()):
            if c_clean not in normalized:
                normalized.append(c_clean)

    low_contrast: list[dict[str, Any]] = []
    ratios: dict[str, float] = {}
    for c in normalized:
        cr = round(wcag_contrast_ratio(c, background), 2)
        ratios[c] = cr
        if cr < min_ratio:
            low_contrast.append({"color": c, "contrast_ratio": cr, "required": min_ratio})

    l_vals = {c: round(cie_lstar(c), 2) for c in normalized}
    grayscale_collisions: list[dict[str, Any]] = []
    for i in range(len(normalized)):
        for j in range(i + 1, len(normalized)):
            c1, c2 = normalized[i], normalized[j]
            dl = abs(l_vals[c1] - l_vals[c2])
            if dl < min_grayscale_delta_l:
                grayscale_collisions.append({"pair": [c1, c2], "delta_L": round(dl, 2)})

    return {
        "background": background,
        "role": role,
        "min_contrast_required": min_ratio,
        "colors_checked": normalized,
        "contrast_ratios": ratios,
        "cie_lstar": l_vals,
        "low_contrast": low_contrast,
        "grayscale_collisions": grayscale_collisions,
        "passed": len(low_contrast) == 0,
    }


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _compute_png_border_ink(
    idat_bytes: bytes, width: int, height: int, bit_depth: int, color_type: int
) -> dict[str, Any] | None:
    """Pure-stdlib PNG scanline unfilter + 4-border ink ratio detector (inspired by topconf-paper-figure-gallery).

    Detects edge-clipped figures by measuring the fraction of dark/ink pixels touching
    the outermost top, bottom, left, and right border edges (2px band).
    """
    if bit_depth != 8 or color_type not in (0, 2, 4, 6) or width <= 0 or height <= 0:
        return None
    if width * height > 25_000_000:  # guard memory on huge images
        return None
    bpp = {0: 1, 2: 3, 4: 2, 6: 4}[color_type]
    stride = width * bpp
    try:
        raw = zlib.decompress(idat_bytes)
    except Exception:
        return None
    if len(raw) < height * (stride + 1):
        return None

    # Reconstruct unfiltered scanlines (only need top/bottom rows + left/right columns!)
    prev = bytearray(stride)
    pos = 0
    band = min(2, max(1, min(width, height) // 50))

    edge_ink = {"top": 0, "bottom": 0, "left": 0, "right": 0}
    edge_tot = {"top": 0, "bottom": 0, "left": 0, "right": 0}

    def _is_ink(row_buf: bytearray, col: int) -> bool:
        off = col * bpp
        if color_type == 0:
            return row_buf[off] < 235
        if color_type == 4:
            return row_buf[off + 1] > 20 and row_buf[off] < 235
        r, g, b = row_buf[off], row_buf[off + 1], row_buf[off + 2]
        if color_type == 6 and row_buf[off + 3] <= 20:
            return False
        return (r < 235) or (g < 235) or (b < 235)

    for y in range(height):
        ftype = raw[pos]
        pos += 1
        cur = bytearray(raw[pos : pos + stride])
        pos += stride
        if ftype == 1:  # Sub
            for i in range(bpp, stride):
                cur[i] = (cur[i] + cur[i - bpp]) & 0xFF
        elif ftype == 2:  # Up
            for i in range(stride):
                cur[i] = (cur[i] + prev[i]) & 0xFF
        elif ftype == 3:  # Average
            for i in range(stride):
                left = cur[i - bpp] if i >= bpp else 0
                cur[i] = (cur[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:  # Paeth
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                cur[i] = (cur[i] + _paeth(a, b, c)) & 0xFF

        if y < band:
            edge_tot["top"] += width
            for x in range(width):
                if _is_ink(cur, x):
                    edge_ink["top"] += 1
        if y >= height - band:
            edge_tot["bottom"] += width
            for x in range(width):
                if _is_ink(cur, x):
                    edge_ink["bottom"] += 1
        for x in range(band):
            edge_tot["left"] += 1
            if _is_ink(cur, x):
                edge_ink["left"] += 1
        for x in range(width - band, width):
            edge_tot["right"] += 1
            if _is_ink(cur, x):
                edge_ink["right"] += 1
        prev = cur

    ratios = {side: round(edge_ink[side] / max(1, edge_tot[side]), 4) for side in edge_ink}
    clipped_sides = [side for side, r in ratios.items() if r > 0.15]
    return {"ratios": ratios, "clipped_sides": clipped_sides}


def _inspect_png(data: bytes) -> dict[str, Any]:
    info: dict[str, Any] = {
        "format": "png",
        "width_px": None,
        "height_px": None,
        "dpi_x": None,
        "dpi_y": None,
        "has_alpha": False,
        "border_ink": None,
        "ai_metadata_hits": [],
        "author_metadata": [],
    }
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        info["parse_error"] = "Invalid PNG signature"
        return info
    pos = 8
    n = len(data)
    bit_depth = 8
    color_type = 2
    idat_parts: list[bytes] = []
    while pos + 8 <= n:
        length, ctype = struct.unpack(">I4s", data[pos : pos + 8])
        pos += 8
        chunk = data[pos : pos + length]
        pos += length + 4  # skip CRC
        if ctype == b"IHDR" and len(chunk) >= 13:
            w, h, bit_depth, color_type = struct.unpack(">IIBB", chunk[:10])
            info["width_px"] = w
            info["height_px"] = h
            info["has_alpha"] = color_type in (4, 6)
        elif ctype == b"pHYs" and len(chunk) >= 9:
            ppu_x, ppu_y, unit = struct.unpack(">IIB", chunk[:9])
            if unit == 1:  # pixels per meter
                info["dpi_x"] = round(ppu_x * 0.0254, 1)
                info["dpi_y"] = round(ppu_y * 0.0254, 1)
        elif ctype == b"IDAT":
            idat_parts.append(chunk)
        elif ctype in (b"tEXt", b"iTXt", b"zTXt"):
            txt = chunk.decode("latin-1", errors="ignore")
            if AI_METADATA_MARKERS.search(txt):
                info["ai_metadata_hits"].append(ctype.decode("ascii"))
            if re.search(r"(?:^|\x00)(?:Author|Creator|Artist)\x00(.+)", txt, re.I):
                info["author_metadata"].append(txt[:80])
        elif ctype == b"IEND":
            break
    if idat_parts and info["width_px"] and info["height_px"]:
        info["border_ink"] = _compute_png_border_ink(
            b"".join(idat_parts), info["width_px"], info["height_px"], bit_depth, color_type
        )
    return info


def _inspect_jpeg(data: bytes) -> dict[str, Any]:
    info: dict[str, Any] = {
        "format": "jpeg",
        "width_px": None,
        "height_px": None,
        "dpi_x": None,
        "dpi_y": None,
        "has_alpha": False,
        "ai_metadata_hits": [],
        "author_metadata": [],
    }
    if not data.startswith(b"\xff\xd8"):
        info["parse_error"] = "Invalid JPEG signature"
        return info
    pos = 2
    n = len(data)
    while pos + 4 <= n:
        if data[pos] != 0xFF:
            break
        while pos < n and data[pos] == 0xFF:
            pos += 1
        if pos >= n:
            break
        marker = data[pos]
        pos += 1
        if marker in (0xD9, 0xDA):  # EOI or SOS
            break
        if pos + 2 > n:
            break
        seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
        seg = data[pos + 2 : pos + seg_len]
        pos += seg_len
        if marker == 0xE0 and seg.startswith(b"JFIF\x00") and len(seg) >= 12:
            units, xd, yd = struct.unpack(">BHH", seg[7:12])
            if units == 1:
                info["dpi_x"], info["dpi_y"] = float(xd), float(yd)
            elif units == 2:
                info["dpi_x"], info["dpi_y"] = round(xd * 2.54, 1), round(yd * 2.54, 1)
        elif marker in (0xC0, 0xC1, 0xC2) and len(seg) >= 5:
            h, w = struct.unpack(">HH", seg[1:5])
            info["height_px"], info["width_px"] = h, w
        elif marker in (0xE1, 0xEB, 0xFE):  # APP1 EXIF/XMP, APP11 JUMBF/C2PA, COM
            txt = seg.decode("latin-1", errors="ignore")
            if AI_METADATA_MARKERS.search(txt):
                info["ai_metadata_hits"].append(f"0x{marker:02x}")
            if re.search(r"(?:dc:creator|Artist|Author)", txt, re.I):
                info["author_metadata"].append(f"0x{marker:02x}")
    return info


def _inspect_pdf(data: bytes) -> dict[str, Any]:
    info: dict[str, Any] = {
        "format": "pdf",
        "width_mm": None,
        "height_mm": None,
        "has_type3_font": False,
        "ai_metadata_hits": [],
        "author_metadata": [],
    }
    if not data.startswith(b"%PDF-"):
        info["parse_error"] = "Invalid PDF header"
        return info
    txt = data.decode("latin-1", errors="ignore")
    user_unit = 1.0
    uu_m = re.search(r"/UserUnit\s+(\d+(?:\.\d+)?)", txt)
    if uu_m:
        user_unit = float(uu_m.group(1))
    box_m = re.search(
        r"/(?:CropBox|MediaBox)\s*\[\s*([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s*\]",
        txt,
    )
    if box_m:
        x0, y0, x1, y1 = (float(box_m.group(i)) for i in range(1, 5))
        pt_to_mm = (25.4 / 72.0) * user_unit
        info["width_mm"] = round(abs(x1 - x0) * pt_to_mm, 2)
        info["height_mm"] = round(abs(y1 - y0) * pt_to_mm, 2)
    if re.search(r"/Subtype\s*/Type3\b", txt):
        info["has_type3_font"] = True
    if AI_METADATA_MARKERS.search(txt):
        info["ai_metadata_hits"].append("pdf_metadata")
    author_m = re.search(r"/Author\s*\(([^)]{2,120})\)", txt)
    if author_m:
        val = author_m.group(1).strip()
        if val and val.lower() not in ("anonymous", "anonymous authors"):
            info["author_metadata"].append(val)
    return info


def _inspect_svg(data: bytes) -> dict[str, Any]:
    info: dict[str, Any] = {
        "format": "svg",
        "width_mm": None,
        "height_mm": None,
        "colors": [],
        "ai_metadata_hits": [],
        "author_metadata": [],
    }
    txt = data.decode("utf-8", errors="ignore")
    if AI_METADATA_MARKERS.search(txt):
        info["ai_metadata_hits"].append("svg_xml")
    info["colors"] = sorted({f"#{m.group(1).upper()}" for m in HEX_COLOR_RE.finditer(txt)})
    try:
        root = ET.fromstring(txt)
        vb = root.attrib.get("viewBox")
        w_attr = root.attrib.get("width", "")
        h_attr = root.attrib.get("height", "")
        if w_attr.endswith("mm"):
            info["width_mm"] = float(w_attr[:-2])
        elif w_attr.endswith("pt"):
            info["width_mm"] = round(float(w_attr[:-2]) * 25.4 / 72.0, 2)
        elif vb:
            parts = [float(x) for x in re.split(r"[\s,]+", vb.strip()) if x]
            if len(parts) == 4:
                info["width_mm"] = round(parts[2] * 25.4 / 96.0, 2)
                info["height_mm"] = round(parts[3] * 25.4 / 96.0, 2)
        if h_attr.endswith("mm"):
            info["height_mm"] = float(h_attr[:-2])
    except Exception as exc:
        info["parse_error"] = str(exc)
    return info


def audit_figure_file(
    figure_path: str | Path,
    *,
    profile: str = "ml_venue",
    check_anonymity: bool = False,
    check_svg_palette: bool = True,
) -> dict[str, Any]:
    """Audit a single figure file against publisher profile & metadata hygiene rules."""
    fp = Path(figure_path)
    prof = PUBLISHER_PROFILES.get(profile, PUBLISHER_PROFILES["ml_venue"])
    violations: list[dict[str, Any]] = []

    if not fp.is_file():
        return {
            "figure": str(fp),
            "profile": profile,
            "passed": False,
            "metadata": {},
            "violations": [
                {
                    "gate": "G10_FIGURE",
                    "code": "FIGURE_FILE_MISSING",
                    "severity": "ERROR",
                    "offending": str(fp),
                    "message": f"Declared figure artifact not found on disk: {fp}.",
                    "fix_hint": "Generate or copy the figure file into the workspace before submission.",
                }
            ],
        }

    data = fp.read_bytes()
    size_bytes = len(data)
    ext = fp.suffix.lower().lstrip(".")
    if ext == "png":
        meta = _inspect_png(data)
    elif ext in ("jpg", "jpeg"):
        meta = _inspect_jpeg(data)
    elif ext == "pdf":
        meta = _inspect_pdf(data)
    elif ext == "svg":
        meta = _inspect_svg(data)
    else:
        meta = {"format": ext, "ai_metadata_hits": [], "author_metadata": []}
    meta["size_bytes"] = size_bytes

    if meta.get("parse_error"):
        violations.append(
            {
                "gate": "G10_FIGURE",
                "code": "FIGURE_CORRUPT_HEADER",
                "severity": "ERROR",
                "offending": meta["parse_error"],
                "message": f"Figure {fp.name} has invalid/corrupt header: {meta['parse_error']}.",
                "fix_hint": "Re-export figure cleanly from plotting code.",
            }
        )

    # 1. Preferred format screening
    if prof.get("preferred_formats") and meta.get("format") not in prof["preferred_formats"]:
        violations.append(
            {
                "gate": "G10_FIGURE",
                "code": "FIGURE_FORMAT_NONCOMPLIANT",
                "severity": "ERROR",
                "offending": meta.get("format"),
                "message": f"Figure {fp.name} format {meta.get('format')!r} not in {profile} preferred formats {prof['preferred_formats']}.",
                "fix_hint": f"Re-export {fp.name} as one of {prof['preferred_formats']} (vector PDF/EPS preferred for line-art).",
            }
        )

    # 2. File size ceiling
    max_bytes = prof.get("max_file_bytes")
    if max_bytes and size_bytes > max_bytes:
        violations.append(
            {
                "gate": "G10_FIGURE",
                "code": "FIGURE_FILE_TOO_LARGE",
                "severity": "ERROR",
                "offending": size_bytes,
                "message": f"Figure {fp.name} size ({size_bytes} B) exceeds {profile} limit ({max_bytes} B).",
                "fix_hint": "Reduce embedded raster bloat or use clean vector paths.",
            }
        )

    # 3. Raster DPI check (for PNG/JPEG)
    min_dpi = prof.get("min_raster_dpi")
    if min_dpi and meta.get("format") in ("png", "jpeg"):
        dpi_x = meta.get("dpi_x")
        dpi_y = meta.get("dpi_y")
        if dpi_x is not None and dpi_y is not None and min(dpi_x, dpi_y) < min_dpi:
            violations.append(
                {
                    "gate": "G10_FIGURE",
                    "code": "FIGURE_LOW_DPI",
                    "severity": "ERROR",
                    "offending": {"dpi_x": dpi_x, "dpi_y": dpi_y, "min_dpi": min_dpi},
                    "message": f"Raster figure {fp.name} DPI ({dpi_x}x{dpi_y}) is below {profile} minimum ({min_dpi} DPI).",
                    "fix_hint": f"Re-render from raw data at >= {int(min_dpi)} DPI or export vector PDF (never upsample).",
                }
            )

    # 4. Alpha transparency policy (for strict print publishers like Nature/Cell/PLOS)
    if prof.get("forbid_alpha") and meta.get("has_alpha"):
        violations.append(
            {
                "gate": "G10_FIGURE",
                "code": "FIGURE_FORBIDDEN_ALPHA",
                "severity": "ERROR",
                "offending": True,
                "message": f"Figure {fp.name} contains an alpha channel, which is disallowed by {profile} print rules.",
                "fix_hint": "Flatten onto an opaque white RGB background during export.",
            }
        )

    # 5. Physical width check (PDF/SVG)
    max_w = prof.get("max_width_mm")
    if max_w and meta.get("width_mm") is not None and meta["width_mm"] > max_w * 1.05:
        violations.append(
            {
                "gate": "G10_FIGURE",
                "code": "FIGURE_WIDTH_EXCEEDS_COLUMN",
                "severity": "ERROR",
                "offending": meta["width_mm"],
                "message": f"Figure {fp.name} physical width ({meta['width_mm']} mm) exceeds {profile} full width ({max_w} mm).",
                "fix_hint": f"Set figure figsize width <= {max_w} mm so text renders at true 6-8 pt without scaling distortion.",
            }
        )

    # 6. Type-3 bitmap font check (PDF)
    if prof.get("forbid_type3_fonts") and meta.get("has_type3_font"):
        violations.append(
            {
                "gate": "G10_FIGURE",
                "code": "FIGURE_TYPE3_FONT",
                "severity": "ERROR",
                "offending": "Type3",
                "message": f"PDF figure {fp.name} embeds Type-3 bitmap fonts (rejected by IEEE/ACM/Nature production).",
                "fix_hint": "Set matplotlib `pdf.fonttype = 42` and `ps.fonttype = 42` before exporting.",
            }
        )

    # 7. C2PA / AI-generator metadata hygiene
    if meta.get("ai_metadata_hits"):
        violations.append(
            {
                "gate": "G10_FIGURE",
                "code": "FIGURE_AI_OR_C2PA_METADATA",
                "severity": "ERROR",
                "offending": meta["ai_metadata_hits"],
                "message": f"Figure {fp.name} contains C2PA or AI-generator metadata markers ({meta['ai_metadata_hits']}).",
                "fix_hint": "Generate scientific charts from raw data via code, or disclose/strip extraneous metadata per venue policy.",
            }
        )

    # 8. Optional double-blind author metadata leak check
    if check_anonymity and meta.get("author_metadata"):
        violations.append(
            {
                "gate": "G10_FIGURE",
                "code": "FIGURE_ANONYMITY_METADATA_LEAK",
                "severity": "ERROR",
                "offending": meta["author_metadata"],
                "message": f"Figure {fp.name} embeds non-anonymous author metadata ({meta['author_metadata']}).",
                "fix_hint": "Strip /Author and EXIF Creator fields prior to double-blind submission.",
            }
        )

    # 9. SVG inline palette WCAG contrast screening
    palette_report = None
    if check_svg_palette and meta.get("format") == "svg" and meta.get("colors"):
        palette_report = audit_palette(meta["colors"], background="#FFFFFF", role="graphical")
        if not palette_report["passed"]:
            violations.append(
                {
                    "gate": "G10_FIGURE",
                    "code": "FIGURE_LOW_WCAG_CONTRAST",
                    "severity": "ERROR",
                    "offending": palette_report["low_contrast"],
                    "message": f"SVG figure {fp.name} uses low-contrast graphical color(s) (<3.0:1 on white): {palette_report['low_contrast']}.",
                    "fix_hint": "Switch to Okabe-Ito or Paul Tol high-contrast accessible colors with redundant marker/dash encoding.",
                }
            )

    # 10. Border-ink edge clipping & aspect-ratio / minimum-size checks (inspired by topconf-paper-figure-gallery)
    b_ink = meta.get("border_ink")
    if isinstance(b_ink, dict) and b_ink.get("clipped_sides"):
        violations.append(
            {
                "gate": "G10_FIGURE",
                "code": "FIGURE_BORDER_CLIPPED",
                "severity": "ERROR",
                "offending": b_ink,
                "message": (
                    f"Figure {fp.name} has heavy ink touching edge(s) {b_ink['clipped_sides']} "
                    f"(ratios={b_ink['ratios']}), indicating likely border clipping."
                ),
                "fix_hint": "Add clean white padding/margins around the figure canvas (`bbox_inches='tight', pad_inches=0.1`).",
            }
        )

    w_dim = meta.get("width_px") or meta.get("width_mm")
    h_dim = meta.get("height_px") or meta.get("height_mm")
    if w_dim and h_dim and h_dim > 0:
        aspect = float(w_dim) / float(h_dim)
        if aspect > 5.0 or aspect < 0.2:
            violations.append(
                {
                    "gate": "G10_FIGURE",
                    "code": "FIGURE_BAD_ASPECT_RATIO",
                    "severity": "ERROR",
                    "offending": round(aspect, 2),
                    "message": f"Figure {fp.name} has extreme aspect ratio ({aspect:.2f}; expected 0.2..5.0).",
                    "fix_hint": "Rebalance panel layout to a clean single-column or two-column aspect ratio.",
                }
            )
    if meta.get("width_px") is not None and meta.get("height_px") is not None:
        if min(meta["width_px"], meta["height_px"]) < 200:
            violations.append(
                {
                    "gate": "G10_FIGURE",
                    "code": "FIGURE_TOO_SMALL",
                    "severity": "ERROR",
                    "offending": {"width_px": meta["width_px"], "height_px": meta["height_px"]},
                    "message": f"Raster figure {fp.name} ({meta['width_px']}x{meta['height_px']} px) is too small (<200 px).",
                    "fix_hint": "Export at publication size (>= 300 DPI, >= 1000 px wide for single column).",
                }
            )

    return {
        "figure": str(fp),
        "profile": profile,
        "passed": len(violations) == 0,
        "metadata": meta,
        "palette_audit": palette_report,
        "violations": violations,
    }


def render_figure_qa_sheet(fig_reports: list[dict[str, Any]], out_html: str | Path) -> Path:
    """Render a zero-build static HTML figure QA contact sheet (inspired by topconf-paper-figure-gallery)."""
    cards: list[str] = []
    for fr in fig_reports:
        fp = Path(fr["figure"])
        meta = fr.get("metadata") or {}
        fmt = meta.get("format", "")
        passed = bool(fr.get("passed"))
        badge_cls = "pass" if passed else "fail"
        badge_txt = "PASS" if passed else f"BLOCKED ({len(fr.get('violations') or [])})"

        preview = "<div class='no-preview'>Vector / Binary Preview Unavailable</div>"
        if fp.is_file() and fmt == "svg":
            preview = f"<div class='svg-wrap'>{fp.read_text(encoding='utf-8', errors='ignore')}</div>"
        elif fp.is_file() and fmt in ("png", "jpeg"):
            b64 = base64.b64encode(fp.read_bytes()).decode("ascii")
            mime = "image/png" if fmt == "png" else "image/jpeg"
            preview = f"<img src='data:{mime};base64,{b64}' alt='{html.escape(fp.name)}'/>"
        elif fp.is_file() and fmt == "pdf":
            preview = f"<div class='no-preview'>PDF Vector Artifact ({meta.get('width_mm')} × {meta.get('height_mm')} mm)</div>"

        dims = (
            f"{meta.get('width_px')}×{meta.get('height_px')} px (DPI: {meta.get('dpi_x')})"
            if meta.get("width_px")
            else f"{meta.get('width_mm')}×{meta.get('height_mm')} mm"
        )
        v_list = "".join(
            f"<li><code>{html.escape(v['code'])}</code>: {html.escape(v['message'])}</li>"
            for v in (fr.get("violations") or [])
        )
        cards.append(
            f"<article class='card'>"
            f"<header><strong>{html.escape(fp.name)}</strong><span class='badge {badge_cls}'>{badge_txt}</span></header>"
            f"<div class='preview'>{preview}</div>"
            f"<div class='meta'>Profile: <code>{html.escape(str(fr.get('profile')))}</code> · Format: <code>{html.escape(fmt)}</code> · {html.escape(dims)}</div>"
            f"{('<ul class=\"viols\">' + v_list + '</ul>') if v_list else ''}"
            f"</article>"
        )

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>VeriLoop Figure QA Contact Sheet</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f8f6f1; color: #1f2937; margin: 24px; }}
  h1 {{ font-size: 20px; margin-bottom: 6px; }}
  p.sub {{ color: #4b5563; margin-top: 0; font-size: 13px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: 18px; margin-top: 18px; }}
  .card {{ background: #fff; border: 1px solid #d6d3cb; border-radius: 8px; padding: 14px; box-shadow: 0 1px 2px rgba(0,0,0,0.04); }}
  .card header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }}
  .badge {{ font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 999px; }}
  .badge.pass {{ background: #e6f5f0; color: #006b54; }}
  .badge.fail {{ background: #fdf1e8; color: #d55e00; }}
  .preview {{ background: #fafafa; border: 1px dashed #d6d3cb; border-radius: 6px; padding: 10px; min-height: 120px; display: flex; align-items: center; justify-content: center; overflow: hidden; }}
  .preview img, .svg-wrap svg {{ max-width: 100%; height: auto; display: block; }}
  .no-preview {{ font-size: 12px; color: #6b7280; }}
  .meta {{ font-size: 12px; color: #4b5563; margin-top: 10px; }}
  .viols {{ margin: 8px 0 0; padding-left: 18px; font-size: 12px; color: #9a3412; }}
</style>
</head>
<body>
  <h1>VeriLoop Figure Compliance &amp; QA Contact Sheet</h1>
  <p class="sub">Static zero-build inspection sheet — verify visual clarity, margins, typography, and WCAG contrast before submission.</p>
  <section class="grid">{''.join(cards)}</section>
</body>
</html>
"""
    op = Path(out_html)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(doc, encoding="utf-8")
    return op


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Figure Compliance, WCAG Palette & Metadata Hygiene Gate")
    ap.add_argument("figures", nargs="*", help="Figure file path(s) (.pdf/.png/.jpg/.svg)")
    ap.add_argument("--profile", choices=sorted(PUBLISHER_PROFILES.keys()), default="ml_venue")
    ap.add_argument("--check-anonymity", action="store_true", help="Flag embedded non-anonymous author metadata")
    ap.add_argument("--palette", nargs="*", default=[], help="Optional hex color list to audit for WCAG contrast")
    ap.add_argument("--background", default="#FFFFFF", help="Background hex color for palette audit")
    ap.add_argument("--role", choices=["graphical", "text"], default="graphical")
    ap.add_argument("--qa-html", default=None, help="Optional static figure_qa_sheet.html output path")
    ap.add_argument("--out-json", default=None, help="Optional output JSON report path")
    args = ap.parse_args(argv)

    results: dict[str, Any] = {"profile": args.profile, "figures": [], "palette": None, "passed": True}
    for f in args.figures:
        r = audit_figure_file(f, profile=args.profile, check_anonymity=args.check_anonymity)
        results["figures"].append(r)
        if not r["passed"]:
            results["passed"] = False

    if args.qa_html and results["figures"]:
        render_figure_qa_sheet(results["figures"], args.qa_html)

    if args.palette:
        pr = audit_palette(args.palette, background=args.background, role=args.role)
        results["palette"] = pr
        if not pr["passed"]:
            results["passed"] = False

    if args.out_json:
        op = Path(args.out_json)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    status = "PASSED" if results["passed"] else "BLOCKED"
    print(f"FIGURE_AUDIT: {status} (figures={len(results['figures'])}, profile={args.profile})")
    for fr in results["figures"]:
        for v in fr["violations"]:
            print(f"  - [{v['code']}] {v['message']}")
    return 0 if results["passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
