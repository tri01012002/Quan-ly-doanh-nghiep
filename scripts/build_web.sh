#!/bin/sh
# Dựng lại web/dist từ web/src bằng Docker, cho máy không cài Node.js:  sh scripts/build_web.sh
set -eu
cd "$(dirname "$0")/.."
docker build -q -f deploy/web.Dockerfile --target build -t danama-web-build . >/dev/null
box=$(docker create danama-web-build)
trap 'docker rm "$box" >/dev/null' EXIT
new=$(mktemp -d)
docker cp -q "$box:/web/dist" "$new/dist"
[ -f "$new/dist/index.html" ] || { echo "Dựng không ra index.html"; exit 1; }
rm -rf web/dist
mv "$new/dist" web/dist
rmdir "$new"
ls web/dist web/dist/assets
