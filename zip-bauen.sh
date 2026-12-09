#!/bin/sh
# Ein einziges ZIP fuer die komplette Einrichtung bauen (ohne Schluessel, Logs, Notizen).
#   sh zip-bauen.sh [zielordner]
set -e
cd "$(dirname "$0")"
ZIEL=${1:-$HOME}
NAME=pipix-paket
TMP=$(mktemp -d); P="$TMP/$NAME"; mkdir -p "$P"
cp install.sh wlan-waechter.sh avatar.json ANLEITUNG-FUER-AGENTEN.md INSTALLATION.md "$P/"
[ -f hermes-anbinden.sh ] && cp hermes-anbinden.sh "$P/"
for f in *.py; do
    case "$f" in test_*|stress*|benchmark.py|dreimal.py|zwei_laeufe.py|rauchtest.py|pruefung.py|sprachtest.py) continue;; esac
    cp "$f" "$P/"
done
for d in icons icons_tk systemd display; do cp -R "$d" "$P/"; done
mkdir -p "$P/docs"; cp docs/BEDIENUNG.md docs/ARCHITEKTUR.md "$P/docs/" 2>/dev/null || true
chmod +x "$P/install.sh" "$P/display/display-einrichten.sh"
rm -f "${ZIEL:?}/${NAME:?}.zip"
(cd "$TMP" && zip -qr "$ZIEL/$NAME.zip" "$NAME" -x "*.DS_Store")
echo "$ZIEL/$NAME.zip"
