#!/bin/sh
# Started as root (no --user): give the data folder to PUID:PGID (Unraid's nobody:users), then drop to them.
set -e
if [ "$(id -u)" = 0 ]; then
  mkdir -p "$STEVEFAX_DATA"
  chown -R "${PUID:-99}:${PGID:-100}" "$STEVEFAX_DATA"
  exec setpriv --reuid="${PUID:-99}" --regid="${PGID:-100}" --clear-groups "$@"
fi
exec "$@"
