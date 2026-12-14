#!/bin/bash
# Managed in git (qbittorrent/custom-cont-init.d, mounted read-only).
# linuxserver runs this at every container start, before qBittorrent itself,
# and it enforces the WebUI access settings below. Idempotent: values that
# are already correct are left as they are.
#
# Auth bypass is limited to the `media` network (172.20.2.0/24): Traefik
# (behind Authelia) and the trusted media apps. Everything else must log in.
set -euo pipefail
conf=/config/qBittorrent/qBittorrent.conf
if [ ! -f "$conf" ]; then echo "[webui-access] $conf not found yet, skipping"; exit 0; fi

set_pref() { # set_pref 'WebUI\Key' value   -> [Preferences] section
  K="$1" V="$2" awk '
    BEGIN { k = ENVIRON["K"]; v = ENVIRON["V"]; done = 0; insec = 0 }
    /^\[/ { if (insec && !done) { print k "=" v; done = 1 }; insec = ($0 == "[Preferences]") }
    insec && index($0, k "=") == 1 { if (!done) { print k "=" v; done = 1 }; next }
    { print }
    END { if (!done) { if (!insec) print "[Preferences]"; print k "=" v } }
  ' "$conf" > "$conf.tmp"
  cat "$conf.tmp" > "$conf"   # keep owner/inode
  rm -f "$conf.tmp"
}

set_pref 'WebUI\AuthSubnetWhitelistEnabled' true
set_pref 'WebUI\AuthSubnetWhitelist' '172.20.2.0/24'
set_pref 'WebUI\HostHeaderValidation' true
set_pref 'WebUI\ServerDomains' "qbittorrent.${DOMAIN_NAME:?};qbittorrent"
set_pref 'WebUI\UseUPnP' false
echo "[webui-access] WebUI access settings enforced"
