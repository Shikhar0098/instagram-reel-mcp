#!/usr/bin/env bash
# Disposable loopback cloud test only. Pass a permitted speech video, optionally a public Reel URL.
set -euo pipefail
: "${1:?Provide a short speech clip}"
py=${PYTHON:-python}
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
"$py" -m pytest -q tests/test_phase3.py
build=()
run=()
if [[ -n ${CA_FILE:-} ]]; then
  build+=(--secret "id=ca,src=$CA_FILE")
  run+=(-v "$CA_FILE:/etc/ssl/certs/ca-certificates.crt:ro")
fi
if [[ -n ${MODEL_VOLUME:-} ]]; then
  docker volume inspect "$MODEL_VOLUME" >/dev/null
  run+=(-v "$MODEL_VOLUME:/home/app/models:ro" -e HF_HUB_OFFLINE=1)
fi
image=$(docker build -q "${build[@]}" .)
REEL_AUTH_TOKEN=$("$py" -c 'import secrets; print(secrets.token_hex(32))')
export REEL_AUTH_TOKEN
id=$(docker run --rm -d -p 127.0.0.1:17860:7860 -e REEL_JOBS=1 -e REEL_AUTH_TOKEN "${run[@]}" "$image")
trap 'docker stop -t 20 "$id" >/dev/null || true' EXIT
base=http://127.0.0.1:17860
for path in healthz readyz; do
  for i in $(seq 1 330); do
    if curl -fs --max-time 3 "$base/$path"; then break; fi
    if [[ $path == healthz && $i -gt 40 ]] || [[ $i == 330 ]]; then exit 1; fi
    sleep 1
  done
done
docker exec "$id" sh -c 'test "$(id -u)" = 1000 && test "$(stat -c %a /home/app/media)" = 700 && ffprobe -version >/dev/null && ffmpeg -version >/dev/null'
"$py" scripts/check_private.py "$@"
if [[ -n ${BROWSER_PYTHON:-} ]]; then
  "$BROWSER_PYTHON" scripts/check-browser.py "$1"
fi
