#!/usr/bin/env bash
# Lumbrera Shorts: ./lumbrera.sh <id>   (o sin nada: todos los de entrada/)   ·   ./lumbrera.sh --help
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "Falta el entorno. Créalo con:" >&2
  echo "  uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt" >&2
  exit 1
fi
command -v ffmpeg >/dev/null || { echo "Falta ffmpeg (sudo apt install ffmpeg)" >&2; exit 1; }
exec .venv/bin/python -m lumbrera "$@"
