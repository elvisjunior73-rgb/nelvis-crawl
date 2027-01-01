#!/bin/sh
# Creates .env with random secrets, then starts NELVIS CRAWL. Usage: ./install.sh [https://crawl.example.com]
set -eu
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  alea() { od -An -N"$1" -tx1 /dev/urandom | tr -d ' \n'; }
  code=$(alea 6)
  umask 077
  sed -e "s|^NCRAWL_URL=.*|NCRAWL_URL=${1:-http://127.0.0.1:8280}|" -e "s|^NCRAWL_CODE=.*|NCRAWL_CODE=$code|" -e "s|^NCRAWL_SECRET=.*|NCRAWL_SECRET=$(alea 32)|" \
      -e "s|^NCRAWL_JETON=.*|NCRAWL_JETON=$(alea 32)|" -e "s|^SEARXNG_SECRET=.*|SEARXNG_SECRET=$(alea 32)|" .env.example > .env
  echo "Access code: $code (kept in .env)"
fi
docker compose up -d --build
echo "Ready: $(sed -n 's/^NCRAWL_URL=//p' .env)"
