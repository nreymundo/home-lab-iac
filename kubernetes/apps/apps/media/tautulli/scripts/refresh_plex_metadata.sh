#!/bin/bash

set -eu



usage() {
    echo "Usage: $0 <rating_key>" >&2
}

if [ -z "$${1:-}" ]; then
    usage
    exit 1
fi

if [ -z "$${PLEX_URL:-}" ]; then
    echo "Missing required environment variable: PLEX_URL" >&2
    exit 1
fi

if [ -z "$${PLEX_TOKEN:-}" ]; then
    echo "Missing required environment variable: PLEX_TOKEN" >&2
    exit 1
fi

RATING_KEY="$1"

REFRESH_URL="$$PLEX_URL/library/metadata/$$RATING_KEY/refresh?X-Plex-Token=$$PLEX_TOKEN"

if ! RESPONSE=$(curl -sS -o /dev/null -w "%{http_code}" -X PUT "$$REFRESH_URL"); then
    echo "Failed to send refresh request to Plex." >&2
    exit 1
fi

if [ "$$RESPONSE" -eq 200 ]; then
    echo "Metadata refresh request sent for item with rating key $$RATING_KEY."
else
    echo "Failed to send refresh request. HTTP response code: $$RESPONSE" >&2
    exit 1
fi
