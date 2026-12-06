#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(dirname "$(realpath "$0")")")"

if [[ ! -x .venv/bin/python || ! -f frontend/dist/index.html ]]; then
  echo "Configurarea ClipRo lipsește. Rulează: bash .devcontainer/setup.sh"
  exit 1
fi

export CLIPRO_HOST=0.0.0.0
export CLIPRO_PORT=7777
export CLIPRO_DATA="${CLIPRO_DATA:-$HOME/.clipro/data}"
export CLIPRO_WHISPER_THREADS="${CLIPRO_WHISPER_THREADS:-2}"
mkdir -p "$CLIPRO_DATA"

if curl --fail --silent http://127.0.0.1:7777/api/health >/dev/null; then
  echo "ClipRo rulează deja pe portul 7777. Deschide portul privat ClipRo din Codespaces."
  exit 0
fi

nohup .venv/bin/python -m uvicorn backend.main:app --host "$CLIPRO_HOST" --port "$CLIPRO_PORT" \
  > /tmp/clipro-codespaces.log 2>&1 < /dev/null &
for attempt in $(seq 1 30); do
  if curl --fail --silent http://127.0.0.1:7777/api/health >/dev/null; then
    echo "ClipRo este pornit. Portul 7777 este configurat privat pentru contul tău GitHub."
    exit 0
  fi
  sleep 1
done

echo "ClipRo nu a pornit. Jurnal: /tmp/clipro-codespaces.log"
tail -n 40 /tmp/clipro-codespaces.log
exit 1
