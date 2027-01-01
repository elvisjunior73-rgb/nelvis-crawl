#!/bin/sh
# Runs every test against a local fake site. No internet needed.
set -eu
cd "$(dirname "$0")"
D=$(mktemp -d)
python fake_site.py & S=$!
export NCRAWL_ESSAI=1
NCRAWL_DATA=$D/web NCRAWL_CODE=code-essai-123 NCRAWL_SECRET=ssssssssssssssssssssssssssssssssssssssss NCRAWL_JETON=jjjjjjjjjjjjjjjjjjjjjjjjjjjjjjjjjjjjjjjj python ../app/server.py & W=$!
trap 'kill $S $W 2>/dev/null; rm -rf "$D"' EXIT
sleep 3
NCRAWL_DATA=$D/engine python engine.py
python web.py "$D"
