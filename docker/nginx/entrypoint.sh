#!/bin/sh
set -eu
# Only safe literal tokens may be interpolated into the Nginx config.
case "${API_KEY:-}" in ''|*[!a-zA-Z0-9._~-]*) echo 'API_KEY must be a nonempty URL-safe token (e.g. generated GUID).' >&2; exit 1;; esac
case "${WEB_AUTO_AUTH:-}" in true|false) ;; *) echo 'WEB_AUTO_AUTH must be true or false.' >&2; exit 1;; esac
exec /docker-entrypoint.sh "$@"
