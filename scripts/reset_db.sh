#!/usr/bin/env bash
# WARNING: drops all data. Use only in development.
set -euo pipefail

docker compose down -v
rm -rf data/postgres
docker compose up -d postgres
sleep 3
docker compose run --rm bot alembic upgrade head
echo "DB reset complete."
