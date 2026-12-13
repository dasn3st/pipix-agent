#!/bin/sh
# PIpix in einer Zeile: laedt den neuesten Stand und startet install.sh.
#
#   curl -fsSL https://pipix-agent.d4sn3st.dev/holen.sh | sh
#   curl -fsSL https://pipix-agent.d4sn3st.dev/holen.sh | sh -s -- --desktop     # mit Display-Autostart
#
# Ist PIpix schon da, wird nur aktualisiert (mit Sicherung). Alles liegt danach in ~/pipix-quelle.
set -e

REPO=dasn3st/pipix-agent

main() {
    [ "$(id -u)" != "0" ] || { echo "Bitte als normaler Benutzer ausfuehren, nicht als root." >&2; exit 1; }
    for w in curl tar python3; do
        command -v "$w" >/dev/null 2>&1 || { echo "Es fehlt: $w (sudo apt-get install $w)" >&2; exit 1; }
    done
    ZIEL=${PIPIX_ZIEL:-$HOME/pipix}
    QUELLE=${PIPIX_QUELLE:-$HOME/pipix-quelle}
    if [ -f "$ZIEL/update.py" ] && [ "$1" != "--probe" ]; then
        echo "PIpix ist schon installiert, ich aktualisiere."
        exec python3 "$ZIEL/update.py"
    fi
    SHA=$(curl -fsSL -H 'Accept: application/vnd.github.sha' "https://api.github.com/repos/$REPO/commits/main")
    TMP=$(mktemp -d)
    trap 'rm -rf "$TMP"' EXIT
    echo "Lade PIpix ($(printf '%.7s' "$SHA")) ..."
    curl -fsSL "https://codeload.github.com/$REPO/tar.gz/$SHA" -o "$TMP/pipix.tar.gz"
    mkdir -p "$QUELLE"
    tar -xzf "$TMP/pipix.tar.gz" -C "$QUELLE" --strip-components=1
    # aeltere Installation ohne update.py: erst den Stand sichern
    if [ -f "$ZIEL/bot.py" ] && [ "$1" != "--probe" ]; then
        B=$HOME/.pipix-backups/$(date +%Y%m%d-%H%M%S)-vor-holen
        mkdir -p "$B" && cp -f "$ZIEL"/*.py "$ZIEL"/*.json "$B"/ 2>/dev/null || true
        echo "Alter Stand gesichert in $B"
    fi
    # Fragen von install.sh muessen auch bei "curl | sh" die Tastatur erreichen
    if [ "$1" != "--probe" ] && [ -r /dev/tty ] && (: </dev/tty) 2>/dev/null; then
        sh "$QUELLE/install.sh" "$@" </dev/tty
    else
        sh "$QUELLE/install.sh" "$@"
    fi
    if [ "$1" != "--probe" ]; then
        mkdir -p "$HOME/.config/pipix"
        printf '{"commit": "%s"}\n' "$SHA" > "$HOME/.config/pipix/version.json"
        echo "Quelle liegt in $QUELLE (mit Touchdisplay: sh $QUELLE/display/display-einrichten.sh)"
    fi
}

main "$@"
