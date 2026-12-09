#!/bin/sh
# PIpix Display-Einrichtung beim ersten Start (cloud-init bootcmd, laeuft bis "fertig" existiert).
BOOTDIR=/boot/firmware; [ -d "$BOOTDIR/pipix-display" ] || BOOTDIR=/boot
HIER=$BOOTDIR/pipix-display
LOG=$BOOTDIR/pipix-display-setup.log
exec >>"$LOG" 2>&1
echo "== $(date) pipix display setup (Kali) =="
XCONF=/etc/X11/xorg.conf.d
LDM=/etc/lightdm/lightdm.conf.d

# auf den Benutzer warten (cloud-init legt ihn an)
i=0
while [ "$i" -lt 30 ]; do
  BENUTZER=$(getent passwd 1000 | cut -d: -f1)
  [ -n "$BENUTZER" ] && break
  i=$((i+1)); sleep 10
done
BENUTZER=${BENUTZER:-kali}
echo "Benutzer: $BENUTZER"

diag() {
  echo "-- Diagnose ($1) $(date)"
  echo "Modell: $(tr -d '\0' < /proc/device-tree/model 2>&1)"
  echo "throttled: $(vcgencmd get_throttled 2>&1) | Unterspannung-Meldungen: $(dmesg | grep -ci undervolt)"
  ip -br a 2>&1
  for f in /sys/class/graphics/fb*; do [ -e "$f" ] && echo "$f $(cat $f/name 2>&1) $(cat $f/virtual_size 2>&1)"; done
  dmesg | grep -iE "ili9486|ads7846|fbtft|piscreen" | tail -8
  echo "default target: $(systemctl get-default) | lightdm: $(systemctl is-active lightdm)"
  ps -eo pid,user,args | grep -E "Xorg|labwc|wayfire|xfce|lightdm" | grep -v grep | head -8
  tail -15 /var/log/lightdm/lightdm.log 2>&1
  grep -hE "FBDEV|\(EE\)" /var/log/Xorg.0.log /home/$BENUTZER/.local/share/xorg/Xorg.0.log 2>&1 | head -8
}

pick_session() {
  for s in xfce rpd-x LXDE-pi-x11 lxde openbox; do
    [ -f "/usr/share/xsessions/$s.desktop" ] && { echo "$s"; return; }
  done
  ls /usr/share/xsessions/*.desktop 2>/dev/null | head -1 | sed 's|.*/||; s|\.desktop$||'
}

sleep 30
diag "Start"

echo "-- Einrichten $(date)"
mkdir -p "$XCONF" "$LDM"
FB=fb1
for f in /sys/class/graphics/fb*; do
  grep -qi ili9486 "$f/name" 2>/dev/null && FB=$(basename "$f")
done
echo "SPI-Display ist /dev/$FB"
sed "s|/dev/fb[0-9]*|/dev/$FB|" "$HIER/99-pipix-fbdev.conf" > "$XCONF/99-pipix-fbdev.conf"
# Touch-Grundstellung direkt schreiben (keine Datei von der FAT-Partition noetig)
[ -f "$XCONF/99-pipix-touch.conf" ] || cat > "$XCONF/99-pipix-touch.conf" <<'TEOF'
# PIpix: Touch (ADS7846). Die Matrix ist die Grundstellung "keine Korrektur".
# Echte Werte schreibt kalibrieren.py (vier Kreuze antippen) in diese Datei.
Section "InputClass"
 Identifier "pipix touch"
 MatchProduct "ADS7846 Touchscreen"
 MatchDevicePath "/dev/input/event*"
 Option "CalibrationMatrix" "1 0 0 0 1 0 0 0 1"
EndSection
TEOF
for g in input video spi i2c gpio nopasswdlogin; do getent group "$g" >/dev/null && usermod -aG "$g" "$BENUTZER"; done
SESSION=$(pick_session)
printf '[Seat:*]\nautologin-user=%s\nautologin-user-timeout=0\n' "$BENUTZER" > "$LDM/50-pipix.conf"
[ -n "$SESSION" ] && echo "autologin-session=$SESSION" >> "$LDM/50-pipix.conf"
if [ -f /etc/lightdm/lightdm.conf ]; then
  sed -i "s/^#\?autologin-user=.*/autologin-user=$BENUTZER/" /etc/lightdm/lightdm.conf
  [ -n "$SESSION" ] && sed -i "s/^#\?autologin-session=.*/autologin-session=$SESSION/" /etc/lightdm/lightdm.conf
fi
echo "Session: ${SESSION:-KEINE X-Session gefunden}"
systemctl set-default graphical.target
systemctl enable lightdm 2>&1
timeout 90 systemctl restart lightdm; echo "lightdm restart -> $?"
sleep 40
diag "nach Einrichtung"

echo "-- Pakete (falls noch etwas fehlt) $(date)"
i=0
while [ "$i" -lt 6 ]; do
  if apt-get -q -o Dpkg::Use-Pty=0 update >/dev/null 2>&1 && \
     DEBIAN_FRONTEND=noninteractive apt-get -q -y --no-install-recommends install xserver-xorg-video-fbdev xserver-xorg-input-libinput xinput python3-tk python3-evdev >/dev/null 2>&1; then
    echo "Pakete ok"; break
  fi
  i=$((i+1)); echo "kein Netz/apt ($i/6)"; sleep 20
done
touch "$HIER/fertig"
echo "== fertig $(date) =="
