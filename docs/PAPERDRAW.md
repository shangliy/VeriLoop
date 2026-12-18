# Print-size paper plots

VeriLoop includes the [PaperDraw](https://github.com/xzx34/PaperDraw/tree/5de7daa9ecdf3330607050f0fb92587243514d58) plotting kit, PDF checker, contact sheets and Lexend fonts. The [vendored files and licenses](../third_party/paperdraw/) support local rendering. No model calls, remote downloads during plotting or agent installation are needed.

![Dots, bars and matrix for the same metrics](../examples/paperdraw/compare.png)

## Plot and check

Use Python 3.10+ in a virtual environment. Run the CLI with the interpreter used to install the optional dependencies.

```sh
python -m pip install -r tools/requirements-paperdraw.txt
python veriloop paperdraw plot examples/paperdraw/metrics.csv --out figures-round-1
python veriloop paperdraw check figures-round-1/dots.pdf --width 486
```

Use a new output directory per revision. Compare dots.pdf, bars.pdf and matrix.pdf in compare.png. All three use the same table. selected.pdf is a byte-for-byte copy of the recommended candidate. checks.json records the CSV digest, PDF findings, selection and selected file digest. Errors fail the command. Inspect warnings and confirm the caption, labels and comparison direction before choosing a figure.

The [example](../examples/paperdraw/metrics.csv) uses rounded Figure 2 values. Supply UTF-8 CSV with a method label column, one to four numeric percentage columns in [0, 100], and one to thirty rows. Use 82.5 for 82.5%. Labels must fit and be supported by Lexend. Plots use one decimal place, preserve row order and use a zero-based scale. The checker inspects layout and fonts. Verify the source data separately.

## Rates with denominators

```sh
python veriloop paperdraw plot examples/paperdraw/counts.csv --out rates
```

The reserved header `Method,Successes,Total` selects interval.pdf automatically. Use unsigned integers up to 15 digits with a positive total and successes no greater than the total. The plot shows the raw fraction, point estimate and two-sided 95% Wilson interval. You can also request `--pick interval` explicitly. Ordinary percentage tables cannot recover denominators.

![Workspace referrals among seven defective cases](../examples/paperdraw/interval.png)

The [example](../examples/paperdraw/counts.csv) uses [archived path-only majority referrals](../eval/phase8/recheck.json) among seven defective workspaces including five constructed twins. The intervals illustrate the binomial calculation. Case selection and shared inputs limit interpretation. They do not estimate deployment performance or test paired differences between methods.

## Replay the companion paper

Run `python paper/verify_figures.py` before regenerating the plots. This command reads the frozen Route A labels, Layer 1 decisions, reviewer trials and C05 counterfactual record. It checks each workspace hash against the label table and requires one record per scheduled trial. The incomplete Codex summary arm is checked separately and excluded from plots. All other votes must resolve.

Figure 2 and metrics.csv count individual decisions. For example, Haiku flags 21 of 21 defective trials. The interval example counts majority votes across workspaces, giving 7 of 7. The [replay receipt](../eval/phase8/figure-data.json) records both results and file hashes.

The verifier recomputes metrics independently of the paper build script, renders all four figures in a temporary directory with the shared plotting code, and compares their labels and vector paths to the committed PDFs. The PaperDraw test job checks the receipt before rebuilding. A shared rendering bug, incorrect reference labels or a misleading caption can still pass. Review these separately.

## Manuscript

```sh
python paper/build_tables_and_figures.py
python veriloop paperdraw check paper/figures/fig2_main_benchmark.pdf
python third_party/paperdraw/scripts/sheet.py pages paper/main_icml2027.pdf proof.png --find 'Figure 1.' 'Figure 2.' 'Figure 3.' 'Figure 4.'
```

The build replaces the four vector figures using the original frozen trial records. Recompile both LaTeX targets after any changes before checking the final pages. The default slot is 486 PDF points (6.75 inches). For a narrower slot, supply the actual width at generation and check time. A width mismatch is an error. The minimum type size is 7 pt.

## Choose a candidate and check placement

Automatic selection excludes errors and prefers fewer warnings. With equal warning counts it favors bars for a single metric, a compact matrix for at least ten methods with multiple metrics, and dots otherwise. These preferences are layout heuristics. Use `--pick bars`, `--pick dots` or `--pick matrix` to select a passing design explicitly. An error in any candidate still makes the command exit nonzero. Review the files before installing the selected design.

```sh
python veriloop paperdraw plot examples/paperdraw/metrics.csv --pick matrix --out round-2
python veriloop paperdraw manuscript paper/main_icml2027.pdf --out proof-1 --expect-pages 3 5 6 7
```

The manuscript command scans all pages for extractable text matching the font name (default Lexend, configurable with `--font`). It reports the smallest size after placement, saves PNG previews of matching pages and records the manuscript SHA-256 in checks.json. It fails below the 7 pt floor with the PaperDraw 0.05 pt tolerance, when no text matches, or when a required page has no matching text. Supply expected pages to detect omitted figures. Outlined or raster text cannot be measured. Other text in the same font can also match. Inspect the previews for caption alignment, contrast and clipping.

## Check for stale figure labels

Use the original vector figure as a reference after compiling the paper. Run the following command from the repository root.

```sh
python veriloop paperdraw manuscript paper/main_icml2027.pdf --out proof-2 \
  --figure 3=paper/figures/fig1_architecture.pdf \
  --figure 5=paper/figures/fig2_main_benchmark.pdf \
  --figure 6=paper/figures/fig3_complementarity.pdf \
  --figure 7=paper/figures/fig4_decoupling_and_framing.pdf
```

Each reference must be a single page. Use one reference per manuscript page where only the target figure uses the chosen font. The checker records source hashes and compares all matching text spans, including numbers, font names, sizes and positions. It allows translation and uniform scaling, with tolerances of 0.25 pt for origins and 0.05 pt for sizes. Missing text, a changed label or a different layout requires review. A re-export that splits text spans may also need review.

For each reference, the checker uses the label transform to compare vector paths overlapping the figure in paint order. It checks line, rectangle, quadrilateral and cubic curve coordinates within 0.1 pt, stroke width within 0.01 pt, and paint properties including fill and stroke colors. Extra paths, raster images and unsupported commands require review. Unrelated marks crossing the figure can also trigger review. Without references the command only checks text coverage and size.

Inspect clipping, overlays and captions visually and verify underlying data separately. Standalone `paperdraw check` also reports a coverage error for blank PDFs and PDFs without extractable text.

## Compiler diagnostics

After the final TeX pass, keep the compiler log with the matching PDF and run

```sh
python veriloop audit-pdf paper/main_icml2027.pdf --compile-log paper/main_icml2027.log --max-main-pages 8
```

Use the actual build paths. The repository PDFs may have no local logs. Explicit log checking requires Poppler pdfinfo, a readable log, and a single supported output footer matching the PDF basename, page count and byte length. Missing or incompatible evidence and recognized undefined citation or reference warnings fail the audit. The JSON report includes the log digest. Metadata compatibility cannot prove that two files came from the same build.

Without this option, the existing PDF text check still runs and a sibling log can supply overflow warnings. Use `--logs` for numerical evidence. The [archive comparison](../eval/phase9/README.md) illustrates when text alone misses unresolved references.

## Read the paper through its figures

```sh
python veriloop paperdraw review paper/main_icml2027.tex --out reader-pass
```

Open reader-pass/index.html offline. The [companion example](../paper/out/guide-review/index.html) includes the abstract, main-text figures and captions, table captions and conclusion. The JSON report maps each float to its source file and line and records inspected PDF files, fonts and hashes. Preview images inside the page are raster thumbnails. Submit the original vector PDFs.

This optional reading pass draws on the [Zhuang Liu Lab writing guide](https://github.com/zlab-princeton-internal/writing-guide/tree/bcdf2aa627551475868064df11443c7564502ce4) and [figure guide](https://github.com/zlab-princeton-internal/figure-guide/tree/26efd48245f8265dc2e8fe7f25e5e66acdbf0ffd). The implementation and examples are local. Use the target venue's formatting rules. The companion figures retain their embedded Lexend fonts.

1. Read the abstract and state the central finding in one sentence. Point to the comparison that supports it. Check that the experimental unit, denominator and scope agree between the text and visual.
2. Read the captions without the surrounding paragraphs. Identify the comparison, the encoded quantities and at least one important limitation. Short captions under 12 whitespace tokens get an editorial prompt. This local heuristic is a reminder, especially for English prose.
3. Inspect each compiled page at final size. Check ticks, symbols, alignment and legend distinction in grayscale. Use the manuscript command for placement and size checks.
4. Read the conclusion. Identify the decision a reader can make and the test that could change it. Check evidence behind citations separately.

The command accepts trusted TeX projects. It follows local includes without running TeX. It handles common literal figure and table environments and PDF paths relative to the root manuscript directory. Macros, verbatim environments, subfigures, complex tables and custom layouts can be misread. It leaves unfamiliar macros visible. It stops before the bibliography or appendix, omits table bodies and previews only the first page of a PDF asset. It flags possible citation spacing issues, isolated subsections, missing labels, raster content and other review prompts. Notes are advisory. A clean report cannot certify scientific support or page layout.
