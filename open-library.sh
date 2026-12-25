#!/bin/sh
# Opens the literature library app in your browser (macOS and Linux).
# Keep this terminal open while you use the app; it stops by itself when you close the page.
# Usage: ./open-library.sh [library folder]   (default: the remembered library, else this folder)
# To make a library elsewhere the default:  ./open-library.sh ~/OneDrive/Papers --remember
# a folder is meant as seen from where you are
case "${1:-}" in
  ""|/*|-*) ;;
  *) if [ -d "$1" ]; then folder="$(cd "$1" && pwd)"; shift; set -- "$folder" "$@"; fi ;;
esac
cd "$(dirname "$0")" || exit 1
PY=""
# 1. conda's own list of environments (the newest "literature" environment wins)
if [ -f "$HOME/.conda/environments.txt" ]; then
  while IFS= read -r env; do
    [ "$(basename "$env")" = "literature" ] && [ -x "$env/bin/python" ] && PY="$env/bin/python"
  done < "$HOME/.conda/environments.txt"
fi
# 2. the usual install folders
if [ -z "$PY" ]; then
  for base in "$HOME/miniforge3" "$HOME/miniconda3" "$HOME/anaconda3" "$HOME/opt/anaconda3" \
              "$HOME/opt/miniconda3" "/opt/homebrew/Caskroom/miniforge/base" "/opt/miniconda3"; do
    if [ -x "$base/envs/literature/bin/python" ]; then PY="$base/envs/literature/bin/python"; break; fi
  done
fi
# 3. any Python 3 (works if pypdf and pypdfium2 are installed for it)
if [ -z "$PY" ]; then
  PY="$(command -v python3)"
  [ -n "$PY" ] && echo "Using $PY (no conda environment called 'literature' was found)."
fi
if [ -z "$PY" ]; then
  echo "Python 3 was not found. See README.md, section 'Getting started'."
  exit 1
fi
exec "$PY" library_tools/build_library.py "$@" --serve
