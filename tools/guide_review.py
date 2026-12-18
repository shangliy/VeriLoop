"""Generate a local reading pass for trusted TeX projects without executing TeX."""

import base64
import hashlib
from html import escape
import json
from pathlib import Path
import re

from tools.tex_utils import expand_latex_file, _strip_unescaped_comment

FLOAT = re.compile(r"\\begin\{(figure\*?|table\*?)\}(.*?)\\end\{\1\}", re.S)
GRAPHIC = re.compile(r"\\includegraphics\*?\s*(?:\[[^]]*\]\s*)?\{([^{}]+)\}")


def caption(text):
    start = re.search(r"\\caption\*?\s*(?:\[[^]]*\]\s*)?\{", text)
    if not start:
        return ""
    depth = 1
    for m in re.finditer(r"\\.|[{}]", text[start.end() :]):
        if m[0] == "{":
            depth += 1
        if m[0] == "}":
            depth -= 1
        if not depth:
            return text[start.end() : start.end() + m.start()]
    return ""


def plain(text):
    text = re.sub(r"\\(?:clearpage|newpage)\b", "", text)
    text = re.sub(r"\\label\{[^}]*\}", "", text)
    text = re.sub(r"\\(?:textbf|textit|texttt|emph|textsc|mathrm)\{", "{", text)
    text = re.sub(r"\\([%&_$#])", r"\1", text)
    return " ".join(text.replace("~", " ").replace("{", "").replace("}", "").split())


def inspect_asset(root, name):
    import pymupdf

    path = (root / name).resolve()
    if not path.suffix:
        path = path.with_suffix(".pdf").resolve()
    if not path.is_relative_to(root) or not path.is_file():
        return dict(file=name, issues=["Missing graphic or outside project"]), ""
    if path.suffix.lower() != ".pdf":
        return dict(
            file=name, issues=["Check raster resolution or supply a vector plot"]
        ), ""
    raw = path.read_bytes()
    notes = []
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        page = doc[0]
        if len(doc) != 1:
            notes.append("Only the first page is previewed")
        if page.get_image_info():
            notes.append(
                "Contains raster images. Inspect plot lines and text at high zoom"
            )
        spans = [
            s
            for b in page.get_text(
                "dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
            )["blocks"]
            for line in b.get("lines", [])
            for s in line["spans"]
            if s["text"].strip()
        ]
        if not spans:
            notes.append("No searchable labels")
        fonts = sorted({s["font"] for s in spans})
        scale = 1250 / max(page.rect.width, page.rect.height)
        png = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes(
            "png"
        )
    return dict(
        file=name, sha256=hashlib.sha256(raw).hexdigest(), fonts=fonts, issues=notes
    ), base64.b64encode(png).decode()


def review(tex, out):
    tex = Path(tex).resolve()
    _, mapping, _ = expand_latex_file(tex)
    text = "\n".join(_strip_unescaped_comment(line) for _, _, line in mapping)
    main = re.split(r"\\(?:appendix\b|bibliography\s*\{)", text, 1)[0]
    abstract = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", main, re.S)
    conclusion = re.search(
        r"\\section\*?\{Conclusions?\}(.*?)(?=\\section|\\end\{document\}|\Z)",
        main,
        re.S | re.I,
    )
    result = dict(
        source=tex.name,
        abstract=plain(abstract[1]) if abstract else "",
        conclusion=plain(conclusion[1]) if conclusion else "",
        notes=[],
        floats=[],
    )
    for name in ("abstract", "conclusion"):
        if not result[name]:
            result["notes"].append(f"Could not extract {name}")
    for section in re.finditer(
        r"\\section\*?\{([^{}]*)\}(.*?)(?=\\section\*?\{|\Z)", main, re.S
    ):
        if len(re.findall(r"\\subsection\*?\{", section[2])) == 1:
            result["notes"].append("Check the single subsection in " + section[1])
    for m in re.finditer(r"\w\\cite(?:p|t)?\b", main):
        filename, line, _ = mapping[main.count("\n", 0, m.start())]
        result["notes"].append(
            f"{filename} line {line} — check spacing before citation"
        )
    if re.search(r"\\(?:input|include)\s*\{", main):
        result["notes"].append("Unexpanded TeX includes remain")
    cards = []
    for m in FLOAT.finditer(main):
        filename, line, _ = mapping[main.count("\n", 0, m.start())]
        kind = m[1].rstrip("*")
        body = m[2]
        cap = plain(caption(body))
        label = re.search(r"\\label\{([^}]+)\}", body)
        notes = []
        if not cap:
            notes.append("Missing or unparsed caption")
        elif len(cap.split()) < 12:
            notes.append("Short caption. Check comparison, metric and main finding")
        if not label:
            notes.append("Missing label")
        if kind == "table" and re.search(r"\\begin\{tabular\}\{[^}]*\|", body):
            notes.append("Consider replacing vertical table rules with spacing")
        images = []
        assets = []
        for name in GRAPHIC.findall(body):
            asset, png = inspect_asset(tex.parent, name)
            assets.append(asset)
            notes.extend(asset["issues"])
            if png:
                images.append(
                    f'<img alt="{escape(name)}" src="data:image/png;base64,{png}">'
                )
        if kind == "figure" and not images:
            notes.append("No PDF preview. Inspect the compiled figure")
        title = label[1] if label else kind
        result["floats"].append(
            dict(
                kind=kind,
                label=title,
                source=filename,
                line=line,
                caption=cap,
                assets=assets,
                notes=notes,
            )
        )
        cards.append(
            f"<article><small>{escape(title)} · {escape(filename)} line {line}</small>{''.join(images)}<p>{escape(cap)}</p>{notices(notes)}</article>"
        )
    if not cards:
        result["notes"].append("No main-text figures or tables found")
    html = (
        STYLE
        + f"""<header>VERILOOP &nbsp; / &nbsp; {escape(tex.name)}</header>
<h1>Can the figures tell the story?</h1>
<p>Read the captions in order. What did the authors compare, what changed, and where does the claim stop?</p>
{notices(result["notes"])}
<h2>Abstract</h2><p>{escape(result["abstract"])}</p>
<h2>Figures and table captions</h2>{"".join(cards)}
<h2>Conclusion</h2><p>{escape(result["conclusion"])}</p>
<aside>Check the final PDF for scale, clipping, line breaks and caption placement. Confirm each headline result against its source. This preview simplifies TeX and omits table bodies.</aside>"""
    )
    out.mkdir(parents=True, exist_ok=False)
    (out / "index.html").write_text(html, encoding="utf-8")
    (out / "review.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return result


def notices(messages):
    return "".join(f"<aside>{escape(m)}</aside>" for m in messages)


STYLE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>VeriLoop manuscript review</title>
<style>body{max-width:870px;margin:3rem auto;padding:0 5%;color:#152f43;font:18px/1.55 Georgia,serif}
header,small,aside,h2{font:600 14px/1.5 system-ui;color:#166655}h1{font-size:2.1em;line-height:1.12}
h2{font-size:21px;margin-top:2em}article{border-top:1px solid #bacbd4;padding:1em 0;break-inside:avoid}
img{display:block;width:100%;margin:1.4rem 0}aside{background:#fff5dc;color:#67450e;padding:.7em;margin:.6em 0}
small{overflow-wrap:anywhere}p{overflow-wrap:anywhere}</style>"""
