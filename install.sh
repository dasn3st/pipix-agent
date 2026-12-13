#!/bin/sh
# PIpix installieren — Sprachagent auf Ein-Platinen-Rechnern (Raspberry Pi, armhf/arm64).
#
#   sh install.sh              # installiert nach ~/pipix und startet die Dienste
#   sh install.sh --desktop     # zusaetzlich: Autostart im Desktop und Bildschirmsperre aus
#   sh install.sh --entfernen   # Dienste und Autostart wieder entfernen (Daten bleiben)
#   sh install.sh --probe DIR   # nur nach DIR schreiben (Dateien + Dienste), ohne sudo und ohne Netz
#
# Voraussetzung: Debian-Derivat (Raspberry Pi OS, Kali, Armbian), sudo moeglich,
# nicht als root ausfuehren.
set -e

HIER=$(cd "$(dirname "$0")" && pwd)
SRC=$HIER/programm; [ -d "$SRC" ] || SRC=$HIER   # im Repo liegt alles in programm/, auf dem Pi flach
BENUTZER=${PIPIX_BENUTZER:-$(id -un)}
ZIEL=${PIPIX_ZIEL:-$HOME/pipix}
CONF=$HOME/.config/pipix

if [ "$(id -u)" = "0" ]; then
    echo "Bitte als normaler Benutzer ausfuehren, nicht als root." >&2
    exit 1
fi

sudo_() { if sudo -n true 2>/dev/null; then sudo -n "$@"; else sudo "$@"; fi; }

DIENSTE="pipix-telegram pipix-berichte pipix-team pipix-web pipix-display pipix-antouch pipix-echo"

vorlage() {   # $1 = Dateiname in systemd/  — Platzhalter fuellen
    sed -e "s|@USER@|$BENUTZER|g" -e "s|@PFAD@|$ZIEL|g" -e "s|@HOME@|$HOME|g" "$SRC/systemd/$1"
}

kopiere() {
    mkdir -p "$ZIEL"
    for f in "$SRC"/*.py "$SRC"/*.json "$SRC"/*.html "$HIER"/install.sh "$SRC"/wlan-waechter.sh "$SRC"/hermes-anbinden.sh; do
        [ -e "$f" ] || continue
        [ "$f" -ef "$ZIEL/$(basename "$f")" ] || cp -f "$f" "$ZIEL/"
    done
    for d in icons icons_tk systemd; do
        [ -d "$SRC/$d" ] || continue
        mkdir -p "$ZIEL/$d"
        [ "$SRC/$d" -ef "$ZIEL/$d" ] || cp -Rf "$SRC/$d/." "$ZIEL/$d/"
    done
}

[ -d "$SRC/systemd" ] || { echo "Paket unvollstaendig: Ordner systemd/ fehlt." >&2; exit 1; }

if [ "$1" = "--probe" ]; then
    ZIEL="$2/pipix"
    mkdir -p "$2/units"
    kopiere
    for f in "$SRC"/systemd/*; do vorlage "$(basename "$f")" > "$2/units/$(basename "$f")"; done
    echo "Probe: Dateien in $ZIEL, Dienste in $2/units"
    exit 0
fi

# ---------------------------------------------------------------- entfernen
if [ "$1" = "--entfernen" ]; then
    for d in $DIENSTE; do
        sudo_ systemctl disable --now "$d.service" 2>/dev/null || true
        sudo_ rm -f "/etc/systemd/system/$d.service"
    done
    sudo_ systemctl disable --now pipix-vpn-waechter.timer 2>/dev/null || true
    sudo_ rm -f /etc/systemd/system/pipix-vpn-waechter.service \
                /etc/systemd/system/pipix-vpn-waechter.timer
    sudo_ systemctl disable --now pipix-wlan-waechter.timer 2>/dev/null || true
    sudo_ rm -f /etc/systemd/system/pipix-wlan-waechter.service \
                /etc/systemd/system/pipix-wlan-waechter.timer
    sudo_ rm -f /etc/chromium.d/pipix /usr/local/bin/pipix
    rm -f "$HOME/.config/autostart/pipix.desktop"
    sudo_ systemctl daemon-reload
    echo "Dienste entfernt. Deine Daten in $CONF und $ZIEL sind geblieben."
    exit 0
fi

echo "== 1/6  Systempakete =="
PAKETE="python3 python3-pip python3-tk python3-pil python3-qrcode python3-aiohttp \
ffmpeg espeak-ng nmap curl git unzip alsa-utils openssl poppler-utils bubblewrap"
if command -v apt-get >/dev/null 2>&1; then
    sudo_ apt-get update -qq || true
    sudo_ apt-get install -y --no-install-recommends $PAKETE
else
    echo "  Kein apt-get gefunden — bitte diese Pakete selbst installieren:" >&2
    echo "  $PAKETE" >&2
fi

# Chromium und WireGuard sind optional: ohne sie fehlen Browser-Werkzeug und VPN.
for opt in chromium wireguard-tools; do
    command -v "$opt" >/dev/null 2>&1 || \
        sudo_ apt-get install -y --no-install-recommends "$opt" 2>/dev/null || \
        echo "  optional nicht installiert: $opt"
done

echo "== 2/6  Python-Pakete (nur Benutzer) =="
for p in vosk aioesphomeapi youtube-transcript-api yt-dlp; do
    python3 -m pip install --user --quiet --break-system-packages "$p" 2>/dev/null \
      || python3 -m pip install --user --quiet "$p" 2>/dev/null \
      || echo "  nicht installiert: $p"
done

echo "== 3/6  Dateien nach $ZIEL =="
kopiere
echo "  $(ls "$ZIEL"/*.py 2>/dev/null | wc -l) Module"

# Lokales Sprachmodell (ca. 45 MB): Spracherkennung auch ohne Cloud-Schluessel
MODELL=vosk-model-small-de-0.15
if [ ! -d "$ZIEL/modelle/$MODELL" ]; then
    mkdir -p "$ZIEL/modelle"
    if curl -fsSL "https://alphacephei.com/vosk/models/$MODELL.zip" -o "$ZIEL/modelle/$MODELL.zip"; then
        unzip -q -o "$ZIEL/modelle/$MODELL.zip" -d "$ZIEL/modelle" && rm -f "$ZIEL/modelle/$MODELL.zip"
    else
        echo "  Sprachmodell nicht geladen — lokale Spracherkennung fehlt bis dahin."
    fi
fi

echo "== 4/6  Konfigurationsordner =="
mkdir -p "$CONF/inbox" "$CONF/lauf" "$CONF/backups" "$CONF/transkripte" "$CONF/vpn"
chmod 700 "$CONF"
[ -f "$CONF/geheim.json" ] && chmod 600 "$CONF/geheim.json"
[ -f "$CONF/deepgram.key" ] && chmod 600 "$CONF/deepgram.key"

echo "== 5/6  Dienste =="
# Ohne Desktop kein Display-Dienst, ohne Echo keine Echo-Bridge
AKTIV="pipix-telegram pipix-berichte pipix-team pipix-web"
if systemctl cat display-manager.service >/dev/null 2>&1; then
    AKTIV="$AKTIV pipix-display"
    grep -qi touch /proc/bus/input/devices 2>/dev/null && AKTIV="$AKTIV pipix-antouch"
else
    echo "  Kein Desktop gefunden — PIpix laeuft ohne Display (Telegram + Terminal)."
fi
[ -f "$CONF/echo.json" ] && AKTIV="$AKTIV pipix-echo"
for f in "$SRC"/systemd/*; do
    n=$(basename "$f")
    vorlage "$n" | sudo_ tee "/etc/systemd/system/$n" >/dev/null
done
sudo_ systemctl daemon-reload
for d in $AKTIV; do
    sudo_ systemctl enable --now "$d.service" 2>/dev/null && echo "  $d laeuft" || \
        echo "  $d konnte nicht starten (siehe: journalctl -u $d)"
done
command -v wg >/dev/null 2>&1 && sudo_ systemctl enable --now pipix-vpn-waechter.timer 2>/dev/null || true
# WLAN-Waechter nur, wenn NetworkManager das Netz verwaltet
systemctl is-active --quiet NetworkManager && sudo_ systemctl enable --now pipix-wlan-waechter.timer 2>/dev/null || true
chmod +x "$ZIEL/pipix_cli.py"
sudo_ ln -sf "$ZIEL/pipix_cli.py" /usr/local/bin/pipix
echo "  Terminal-Befehl: pipix"

if [ -t 0 ] && ! grep -qs '"name"' "$CONF/ort.json"; then
    printf 'Wie soll PIpix dich nennen? '
    read -r NAME_ANTWORT || NAME_ANTWORT=
    [ -n "$NAME_ANTWORT" ] && python3 "$ZIEL/ort.py" --name "$NAME_ANTWORT" >/dev/null
fi

echo "== 6/6  Chromium ohne Schluesselbund-Dialog =="
sudo_ mkdir -p /etc/chromium.d
printf 'export CHROMIUM_FLAGS="$CHROMIUM_FLAGS --password-store=basic"\n' \
    | sudo_ tee /etc/chromium.d/pipix >/dev/null

if [ "$1" = "--desktop" ]; then
    echo "== Desktop-Autostart =="
    D=$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")
    mkdir -p "$HOME/.config/autostart" "$D"
    printf '[Desktop Entry]\nType=Application\nName=PIpix\nExec=/usr/bin/python3 %s/pipix.py\nIcon=utilities-system-monitor\nTerminal=false\n' \
        "$ZIEL" > "$HOME/.config/autostart/pipix.desktop"
    printf '[Desktop Entry]\nType=Application\nName=xfce4-screensaver\nHidden=true\n' \
        > "$HOME/.config/autostart/xfce4-screensaver.desktop"
    cp -f "$HOME/.config/autostart/pipix.desktop" "$D/PIpix.desktop"
    sudo_ mkdir -p /etc/lightdm/lightdm.conf.d
    printf '[Seat:*]\nautologin-user=%s\nautologin-user-timeout=0\n' "$BENUTZER" \
        | sudo_ tee /etc/lightdm/lightdm.conf.d/50-pipix.conf >/dev/null
fi

echo
echo "Fertig installiert."
echo "Status:  systemctl status pipix-telegram"
echo "Logs:    journalctl -u pipix-telegram -f"
echo
if python3 "$ZIEL/setup.py" --status >/dev/null 2>&1; then
    echo "Schluessel sind schon eingetragen. Los geht's:  pipix"
else
    echo "Jetzt die Schluessel eintragen: oeffne die Adresse, die gleich erscheint,"
    echo "auf Handy oder Rechner im selben Netz. (Abbrechen mit Strg+C, spaeter: python3 $ZIEL/setup.py)"
    python3 "$ZIEL/setup.py" || true
    if python3 "$ZIEL/setup.py" --status >/dev/null 2>&1; then
        sudo_ systemctl restart pipix-telegram.service
        [ -f "$CONF/echo.json" ] && sudo_ systemctl enable --now pipix-echo.service 2>/dev/null || true
        echo "Eingerichtet. Los geht's:  pipix"
    fi
fi
