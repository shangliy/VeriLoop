#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export MPLBACKEND=Agg
python analyze.py
python report.py
python transitions.py
python ../../veriloop_write/gates/g10_prose_and_tex.py --tex main.tex --strict-anti-defensive
python framework.py
/usr/bin/python3 vector.py
python ../../veriloop paperdraw check framework.pdf --width 468
python plot.py
python ../../veriloop paperdraw check mixture.pdf --width 430
compile_paper() {
  pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode main.tex
}
{
  compile_paper
  bibtex main
  compile_paper
  compile_paper
} > compile.log
if grep -E 'Overfull|undefined|LaTeX Warning|pdfTeX warning' main.log; then exit 1; fi
python ../../veriloop audit-pdf main.pdf --compile-log main.log --max-main-pages 6
