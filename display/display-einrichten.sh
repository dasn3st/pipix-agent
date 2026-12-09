#!/bin/sh
# PIpix: 3,5"-SPI-Touchdisplay (ILI9486 + ADS7846) hochkant einrichten.
#
#   sh display/display-einrichten.sh            # einrichten (braucht sudo), danach neu starten
#   sh display/display-einrichten.sh --pruefen  # nur pruefen, aendert nichts
#   sh display/display-einrichten.sh --probe DIR   # alles nur nach DIR schreiben (Test, ohne sudo)
#
# Jeder Schritt ist wiederholbar: laeuft er zweimal, bleibt alles wie es ist.
# Geaenderte Systemdateien werden vorher als *.pipix-alt gesichert.
set -e
HIER=$(cd "$(dirname "$0")" && pwd)
BENUTZER=${PIPIX_BENUTZER:-$(id -un)}
MODUS=einrichten
WURZEL=
case "$1" in
    --pruefen) MODUS=pruefen ;;
    --probe)   MODUS=probe; WURZEL=$2; [ -n "$WURZEL" ] || { echo "--probe braucht einen Ordner" >&2; exit 1; } ;;
esac

if [ -n "$WURZEL" ]; then
    BOOT=$WURZEL/boot; XCONF=$WURZEL/etc/X11/xorg.conf.d; LDM=$WURZEL/etc/lightdm/lightdm.conf.d
    mkdir -p "$BOOT" "$XCONF" "$LDM"; [ -f "$BOOT/config.txt" ] || : > "$BOOT/config.txt"
else
    BOOT=/boot/firmware; [ -d "$BOOT" ] || BOOT=/boot
    XCONF=/etc/X11/xorg.conf.d; LDM=/etc/lightdm/lightdm.conf.d
fi
CONFIG=$BOOT/config.txt
OVERLAY=${PIPIX_OVERLAY:-tft35a:rotate=0}   # rotate=0: hochkant 320x480. 90 = quer, dann Touch neu kalibrieren

sudo_() { if [ -n "$WURZEL" ]; then "$@"; elif sudo -n true 2>/dev/null; then sudo -n "$@"; else sudo "$@"; fi; }
ok()   { printf '  [ok]    %s\n' "$1"; }
fehlt(){ printf '  [FEHLT] %s\n' "$1"; FEHLER=1; }
FEHLER=0

# ---------------------------------------------------------------- pruefen
pruefen() {
    echo "== Display pruefen =="
    grep -qs '^dtparam=spi=on' "$CONFIG" && ok "SPI an (config.txt)" || fehlt "dtparam=spi=on fehlt in $CONFIG"
    grep -qs "^dtoverlay=${OVERLAY%%:*}" "$CONFIG" && ok "Overlay ${OVERLAY%%:*} in config.txt" || fehlt "dtoverlay=$OVERLAY fehlt in $CONFIG"
    [ -n "$WURZEL" ] && return 0
    lsmod | grep -q fb_ili9486 && ok "Treiber fb_ili9486 geladen" || fehlt "Treiber fb_ili9486 nicht geladen (nach dem Neustart? dmesg | grep -i ili9486)"
    [ -e /dev/fb0 ] && ok "/dev/fb0 da: $(cat /sys/class/graphics/fb0/name 2>/dev/null) $(cat /sys/class/graphics/fb0/virtual_size 2>/dev/null)" || fehlt "/dev/fb0 fehlt"
    [ "$(cat /sys/class/graphics/fb0/virtual_size 2>/dev/null)" = "320,480" ] && ok "hochkant 320x480" || fehlt "fb0 ist nicht 320,480 (Overlay-Drehung pruefen)"
    grep -q 'ADS7846' /proc/bus/input/devices && ok "Touch ADS7846 erkannt" || fehlt "Touch ADS7846 nicht erkannt (Kabel/SPI, dmesg | grep -i ads7846)"
    pgrep -x Xorg >/dev/null && ok "X laeuft" || fehlt "X laeuft nicht (systemctl status lightdm)"
    grep -qs 'FBDEV(0): using /dev/fb0' /var/log/Xorg.0.log && ok "X nutzt fbdev auf /dev/fb0" || fehlt "X nutzt nicht fbdev (Xorg.0.log lesen)"
    DISPLAY=:0 xinput list-props 'ADS7846 Touchscreen' 2>/dev/null | grep -q 'Calibration Matrix' && ok "Touch-Matrix gesetzt" || fehlt "Touch-Matrix nicht lesbar (xinput noetig, X laeuft?)"
    [ -f "$XCONF/99-pipix-touch.conf" ] && ok "Kalibrierdatei vorhanden" || fehlt "keine Kalibrierung: python3 ~/pipix/kalibrieren.py (am Display)"
    return 0
}

if [ "$MODUS" = pruefen ]; then
    pruefen
    [ "$FEHLER" = 0 ] && echo "Alles in Ordnung." || { echo "Es fehlt etwas (siehe oben)."; exit 1; }
    exit 0
fi

# ---------------------------------------------------------------- einrichten
echo "== 1/5  Pakete =="
if [ -z "$WURZEL" ]; then
    sudo_ apt-get update -qq
    sudo_ apt-get install -y --no-install-recommends \
        xserver-xorg-video-fbdev xserver-xorg-input-libinput xinput x11-xserver-utils \
        python3-tk python3-evdev lightdm xfce4 >/dev/null
    echo "  Pakete da"
else
    echo "  (Probe: uebersprungen)"
fi

echo "== 2/5  Boot-Konfiguration ($CONFIG) =="
[ -f "$CONFIG.pipix-alt" ] || sudo_ cp "$CONFIG" "$CONFIG.pipix-alt"
zeile_setzen() {   # $1 = Muster, $2 = ganze Zeile; ersetzt oder haengt an
    if grep -qs "$1" "$CONFIG"; then
        grep -qxF "$2" "$CONFIG" || { sudo_ sed -i.tmp "s|$1.*|$2|" "$CONFIG" && sudo_ rm -f "$CONFIG.tmp"; }
    else
        printf '%s\n' "$2" | sudo_ tee -a "$CONFIG" >/dev/null
    fi
}
zeile_setzen '^dtparam=spi=' 'dtparam=spi=on'
zeile_setzen "^dtoverlay=${OVERLAY%%:*}" "dtoverlay=$OVERLAY"
echo "  SPI an, Overlay $OVERLAY"

echo "== 3/5  X auf das SPI-Display, Touch-Grundstellung =="
sudo_ mkdir -p "$XCONF"
sudo_ cp -f "$HIER/vorlagen/99-pipix-fbdev.conf" "$XCONF/99-pipix-fbdev.conf"
if [ -f "$XCONF/99-pipix-touch.conf" ]; then
    echo "  Kalibrierung bleibt (schon vorhanden)"
else
    sudo_ cp -f "$HIER/vorlagen/99-pipix-touch.conf" "$XCONF/99-pipix-touch.conf"
    echo "  Grundstellung geschrieben — danach kalibrieren (Schritt unten)"
fi
echo "== 4/5  Anmeldung ohne Tastatur =="
sudo_ mkdir -p "$LDM"
printf '[Seat:*]\nautologin-user=%s\nautologin-user-timeout=0\n' "$BENUTZER" | sudo_ tee "$LDM/50-pipix.conf" >/dev/null
[ -z "$WURZEL" ] && sudo_ systemctl enable lightdm >/dev/null 2>&1 && sudo_ systemctl set-default graphical.target >/dev/null 2>&1 || true
echo "  Desktop meldet $BENUTZER automatisch an"

echo "== 5/5  Rechte =="
[ -z "$WURZEL" ] && for g in input video spi i2c gpio; do getent group "$g" >/dev/null && sudo_ usermod -aG "$g" "$BENUTZER" 2>/dev/null || true; done
echo "  $BENUTZER ist in den Gruppen input/video/spi/i2c/gpio"

pruefen || true
echo
echo "Fertig. Jetzt neu starten:   sudo reboot"
echo "Danach pruefen:              sh $HIER/display-einrichten.sh --pruefen"
echo "Touch kalibrieren (am Display, vier Kreuze):   python3 ~/pipix/kalibrieren.py"
