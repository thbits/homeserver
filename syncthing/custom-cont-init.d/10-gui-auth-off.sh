#!/bin/bash
# Managed in git (syncthing/custom-cont-init.d, mounted read-only).
# linuxserver runs this at every container start, before Syncthing.
#
# GUI login is off on purpose: the GUI port is not published on the host and
# the container sits alone on the app-syncthing network with Traefik, so every
# request comes through Traefik -> Authelia (SSO). Removes the GUI user and
# password from config.xml; idempotent (no-op when they are absent).
set -euo pipefail
conf=/config/config.xml
if [ ! -f "$conf" ]; then echo "[gui-auth-off] $conf not found yet, skipping"; exit 0; fi
if grep -qE '<(user|password)>' "$conf"; then
  sed -E '/<gui[ >]/,/<\/gui>/{/^[[:space:]]*<(user|password)>.*<\/(user|password)>[[:space:]]*$/d}' "$conf" > "$conf.tmp"
  cat "$conf.tmp" > "$conf"   # keep owner/inode
  rm -f "$conf.tmp"
  echo "[gui-auth-off] removed GUI user/password (Authelia is the gate)"
else
  echo "[gui-auth-off] GUI auth already off"
fi
