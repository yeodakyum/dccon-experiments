#!/usr/bin/env bash
# Build the Overleaf upload: docs/submission/read-the-room-overleaf.zip
# (main.tex, appendices.tex, latexmkrc and figures/ at the top level of the zip).
# Overleaf: New Project -> Upload Project -> choose the zip. Nothing else to set.
set -euo pipefail
cd "$(dirname "$0")"
out=../submission/read-the-room-overleaf.zip
work=$(mktemp -d)
mkdir "$work/figures"
cp final-blog-structure.tex "$work/main.tex"
cp appendices.tex "$work/"
# ponytail: Overleaf's menu defaults to pdfLaTeX; this makes that setting run XeLaTeX, which fontspec and xeCJK need.
printf '%s\n' "\$pdflatex = 'xelatex %O %S';" > "$work/latexmkrc"
for name in $(grep -o 'includegraphics\[[^]]*\]{[^}]*}' final-blog-structure.tex | sed 's/.*{//; s/}//'); do
  for dir in figures ../blog/en ../blog; do
    [ -f "$dir/$name" ] && cp "$dir/$name" "$work/figures/" && continue 2
  done
  echo "missing figure: $name" >&2; exit 1
done
rm -f "$out"
(cd "$work" && zip -qr - .) > "$out"
rm -rf "$work"
echo "wrote docs/submission/$(basename "$out") ($(du -h "$out" | cut -f1))"
