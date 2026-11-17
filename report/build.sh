#!/bin/sh
# Build the BCI report with its required bibliography backend.
set -eu
cd "$(dirname "$0")"
command -v pdflatex >/dev/null
command -v biber >/dev/null
mkdir -p ../artifacts/report
pdflatex -interaction=nonstopmode -halt-on-error -output-directory=../artifacts/report main.tex
biber --input-directory ../artifacts/report --output-directory ../artifacts/report main
pdflatex -interaction=nonstopmode -halt-on-error -output-directory=../artifacts/report main.tex
pdflatex -interaction=nonstopmode -halt-on-error -output-directory=../artifacts/report main.tex
cp ../artifacts/report/main.pdf report.pdf
