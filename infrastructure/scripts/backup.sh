#!/bin/sh
set -eu

OUT="${1:-kineframe-mongodb-backup.archive.gz}"
MONGO_ROOT_USERNAME="${MONGO_ROOT_USERNAME:-admin}"
MONGO_ROOT_PASSWORD="${MONGO_ROOT_PASSWORD:?set MONGO_ROOT_PASSWORD}"
MONGO_INITDB_DATABASE="${MONGO_INITDB_DATABASE:-kineframe}"

docker compose exec -T mongodb mongodump \
    --uri "mongodb://${MONGO_ROOT_USERNAME}:${MONGO_ROOT_PASSWORD}@localhost:27017/${MONGO_INITDB_DATABASE}?authSource=admin" \
    --archive \
    | gzip > "$OUT"

echo "wrote $OUT"
