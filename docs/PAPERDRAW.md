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
