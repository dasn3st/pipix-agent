#!/bin/sh
# Verteilbares Paket bauen: nur Programmdateien, NIE Schluessel, Logs, Backups oder Notizen.
#   sh paket.sh [zielordner]
set -e
cd "$(dirname "$0")"
ZIEL=${1:-$HOME}
NAME=pipix-$(date +%Y%m%d)
TMP=$(mktemp -d)
mkdir -p "$TMP/$NAME"
cp install.sh paket.sh wlan-waechter.sh hermes-anbinden.sh avatar.json "$TMP/$NAME/"
for f in *.py; do
    case "$f" in test_*|stress*|benchmark.py|dreimal.py|zwei_laeufe.py|rauchtest.py|pruefung.py|sprachtest.py) continue;; esac
    cp "$f" "$TMP/$NAME/"
done
for d in icons icons_tk systemd; do [ -d "$d" ] && cp -R "$d" "$TMP/$NAME/"; done
[ -f INSTALLATION.md ] && cp INSTALLATION.md "$TMP/$NAME/"
tar -czf "$ZIEL/$NAME.tar.gz" -C "$TMP" "$NAME"
rm -rf "$TMP"
echo "$ZIEL/$NAME.tar.gz"
