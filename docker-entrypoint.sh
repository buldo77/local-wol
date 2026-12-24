#!/bin/sh
# Starts as root only to hand /data over to an unprivileged user, then drops to it.
set -e
if [ "$(id -u)" = 0 ]; then
  mkdir -p "$DATA_DIR"
  chown -R "${PUID:-1000}:${PGID:-1000}" "$DATA_DIR" 2>/dev/null || true
  # The folder of the backups may hold other files: only the folder itself changes owner, and only if needed.
  if [ -d /backup ] && ! setpriv --reuid "${PUID:-1000}" --regid "${PGID:-1000}" --clear-groups test -w /backup; then
    chown "${PUID:-1000}:${PGID:-1000}" /backup 2>/dev/null || true
  fi
  if ! setpriv --reuid "${PUID:-1000}" --regid "${PGID:-1000}" --clear-groups test -w "$DATA_DIR"; then
    echo "User ${PUID:-1000} cannot write to the data folder: check its permissions, or set PUID and PGID." >&2
    exit 1
  fi
  exec setpriv --reuid "${PUID:-1000}" --regid "${PGID:-1000}" --clear-groups "$@"
fi
exec "$@"
