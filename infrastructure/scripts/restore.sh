#!/bin/sh
set -eu

IN="${1:?usage: restore.sh backup.archive.gz}"
MONGO_ROOT_USERNAME="${MONGO_ROOT_USERNAME:-admin}"
MONGO_ROOT_PASSWORD="${MONGO_ROOT_PASSWORD:?set MONGO_ROOT_PASSWORD}"
MONGO_INITDB_DATABASE="${MONGO_INITDB_DATABASE:-kineframe}"

gzip -dc "$IN" | docker compose exec -T mongodb mongorestore \
    --uri "mongodb://${MONGO_ROOT_USERNAME}:${MONGO_ROOT_PASSWORD}@localhost:27017/${MONGO_INITDB_DATABASE}?authSource=admin" \
    --archive \
    --drop

echo "restored $IN"
