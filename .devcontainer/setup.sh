#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(dirname "$(realpath "$0")")")"

if ! command -v python3 >/dev/null 2>&1 || ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "Imaginea Codespaces nu conține Python 3, Node.js și npm."
  exit 1
fi

sudo apt-get update
sudo apt-get install -y --no-install-recommends ffmpeg

python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

cd frontend
npm ci
npm run build
