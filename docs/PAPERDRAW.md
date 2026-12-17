# Print-size paper plots

VeriLoop includes the [PaperDraw](https://github.com/xzx34/PaperDraw/tree/5de7daa9ecdf3330607050f0fb92587243514d58) plotting kit, PDF checker, contact sheets and Lexend fonts. The [vendored files and licenses](../third_party/paperdraw/) support local rendering. No model calls, remote downloads during plotting or agent installation are needed.

![Dots and bars for the same metrics](../examples/paperdraw/compare.png)

## Plot and check

Use Python 3.10+ in a virtual environment. Run the CLI with the interpreter used to install the optional dependencies.

```sh
python -m pip install -r tools/requirements-paperdraw.txt
python veriloop paperdraw plot examples/paperdraw/metrics.csv --out figures-round-1
python veriloop paperdraw check figures-round-1/dots.pdf --width 486
```

Use a new output directory per revision. Compare dots.pdf and bars.pdf in compare.png. Both are deterministic designs derived from the same table. checks.json records the CSV digest and PDF findings. Errors fail the command. Inspect warnings and confirm the caption, labels and comparison direction before choosing a figure.

The [example](../examples/paperdraw/metrics.csv) uses rounded Figure 2 values. Supply UTF-8 CSV with a method label column, one to four numeric percentage columns in [0, 100], and one to thirty rows. Use 82.5 for 82.5%. Labels must fit and be supported by Lexend. Plots use one decimal place, preserve row order and use a zero-based scale. The checker inspects layout and fonts. Verify the source data separately.

## Manuscript

```sh
python paper/build_tables_and_figures.py
python veriloop paperdraw check paper/figures/fig2_main_benchmark.pdf
python third_party/paperdraw/scripts/sheet.py pages paper/main_icml2027.pdf proof.png --find 'Figure 1.' 'Figure 2.' 'Figure 3.' 'Figure 4.'
```

The build replaces the four vector figures using the original frozen trial records. Recompile both LaTeX targets after any changes before checking the final pages. The default slot is 486 PDF points (6.75 inches). For a narrower slot, supply the actual width at generation and check time. A width mismatch is an error. The minimum type size is 7 pt.
