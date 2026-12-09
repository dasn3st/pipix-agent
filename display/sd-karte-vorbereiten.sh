#!/bin/sh
# PIpix: frisch geflashte Kali-SD-Karte fuers 3,5"-Touchdisplay vorbereiten.
# Laeuft am Mac/Linux-Rechner, waehrend die Karte dort steckt. Beim ersten Start am Pi richtet sich das Display selbst ein.
#
#   sh display/sd-karte-vorbereiten.sh /Volumes/BOOT                 # nur Display
#   sh display/sd-karte-vorbereiten.sh /Volumes/BOOT "Netzname" "Passwort"   # Display + WLAN
#
# Aendert nur die Boot-Partition (config.txt, user-data), Sicherungen: config.txt.bak und user-data.bak.
# Mehrfaches Ausfuehren ist harmlos.
set -e
HIER=$(cd "$(dirname "$0")" && pwd)
BOOT=$1
WLAN_SSID=$2
WLAN_PSK=$3
if [ -z "$BOOT" ] || [ ! -f "$BOOT/config.txt" ] || [ ! -f "$BOOT/user-data" ]; then
    echo "Aufruf: sh display/sd-karte-vorbereiten.sh /Volumes/BOOT" >&2
    echo "Gemeint ist die Boot-Partition der frisch geflashten Karte (dort liegen config.txt und user-data)." >&2
    exit 1
fi
if grep -q '^bootcmd:' "$BOOT/user-data" && ! grep -q 'pipix-display' "$BOOT/user-data"; then
    echo "In user-data steht schon ein eigener bootcmd-Block. Bitte von Hand zusammenfuehren (siehe display/DISPLAY.md)." >&2
    exit 1
fi
[ -f "$BOOT/config.txt.bak" ] || cp "$BOOT/config.txt" "$BOOT/config.txt.bak"
[ -f "$BOOT/user-data.bak" ] || cp "$BOOT/user-data" "$BOOT/user-data.bak"

C=$BOOT/config.txt
echo "== config.txt =="
if grep -q '^dtparam=spi=on' "$C"; then :
elif grep -q '^#dtparam=spi=on' "$C"; then sed -i.tmp 's/^#dtparam=spi=on/dtparam=spi=on/' "$C" && rm -f "$C.tmp"
else printf '\n[all]\ndtparam=spi=on\n' >> "$C"; fi
echo "  SPI an"
if ! grep -q '^dtoverlay=piscreen' "$C"; then
    printf '\n[all]\n# PIpix: SPI-Touchdisplay 3.5" (ILI9486 + ADS7846), hochkant 320x480\ndtoverlay=piscreen,speed=16000000,rotate=0\n' >> "$C"
fi
echo "  Overlay piscreen (hochkant)"
if grep -q '^dtoverlay=vc4-kms-v3d' "$C"; then
    sed -i.tmp 's|^dtoverlay=vc4-kms-v3d.*|#dtoverlay=vc4-kms-v3d   # aus: sonst belegt HDMI das Framebuffer und das SPI-Display bleibt schwarz|' "$C" && rm -f "$C.tmp"
    echo "  HDMI-Treiber vc4-kms-v3d ausgeschaltet"
fi

echo "== Einrichtungsskript =="
mkdir -p "$BOOT/pipix-display"
cp -f "$HIER/sd-karte/setup.sh" "$HIER/sd-karte/wlan.sh" "$HIER/sd-karte/99-pipix-fbdev.conf" "$BOOT/pipix-display/"
rm -f "$BOOT/pipix-display/fertig"
if ! grep -q 'pipix-display/setup.sh' "$BOOT/user-data"; then
    printf '\nbootcmd:\n- [ sh, -c, "B=/boot/firmware; [ -d $B/pipix-display ] || B=/boot; [ -f $B/pipix-display/fertig ] || nohup sh $B/pipix-display/setup.sh >/dev/null 2>&1 &" ]\n' >> "$BOOT/user-data"
fi
if ! grep -q 'pipix-display/wlan.sh' "$BOOT/user-data"; then
    printf -- '- [ sh, -c, "B=/boot/firmware; [ -d $B/pipix-display ] || B=/boot; [ -f $B/pipix-display/wlan-fertig ] || nohup sh $B/pipix-display/wlan.sh >/dev/null 2>&1 &" ]\n' >> "$BOOT/user-data"
fi
echo "  in user-data eingetragen"
# WLAN-Land: ohne Laenderkennung bleiben manche Kanaele gesperrt
if [ -f "$BOOT/cmdline.txt" ] && ! grep -q 'cfg80211.ieee80211_regdom' "$BOOT/cmdline.txt"; then
    sed -i.tmp 's|$| cfg80211.ieee80211_regdom=DE|' "$BOOT/cmdline.txt" && rm -f "$BOOT/cmdline.txt.tmp"
fi
rm -f "$BOOT/pipix-display/wlan-fertig" "$BOOT/pipix-display/wlan-versuche"
if [ -n "$WLAN_SSID" ] && [ -n "$WLAN_PSK" ]; then
    printf 'SSID=%s\nPSK=%s\n' "$WLAN_SSID" "$WLAN_PSK" > "$BOOT/pipix-display/wlan.conf"
    echo "  WLAN-Zugang geschrieben (nur auf der Karte, nicht im Repo)"
fi
echo
echo "Fertig. Karte jetzt auswerfen (Finder: Auswerfen-Symbol), in den Pi stecken, starten."
echo "Der erste Start dauert mehrere Minuten. Was passiert ist, steht danach in pipix-display-setup.log auf der Boot-Partition."
