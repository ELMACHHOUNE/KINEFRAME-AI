#!/bin/sh
set -eu

URL="${1:-http://localhost:8080/health/ready}"
TIMEOUT_SECONDS="${2:-120}"
START=$(date +%s)

while :; do
    if wget -q -O /dev/null "$URL"; then
        echo "healthy: $URL"
        exit 0
    fi
    if [ $(( $(date +%s) - START )) -ge "$TIMEOUT_SECONDS" ]; then
        echo "timed out waiting for $URL" >&2
        exit 1
    fi
    sleep 2
done
