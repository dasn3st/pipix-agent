#!/bin/sh
# PIpix: WLAN beim Start einrichten (NetworkManager). Laeuft per bootcmd, bis eine Verbindung steht.
# Zugangsdaten stehen NUR auf der Karte in pipix-display/wlan.conf (nie ins Repo):
#   SSID=Netzname
#   PSK=Passwort (8 bis 63 Zeichen) oder 64-stelliger Hex-Schluessel
BOOTDIR=/boot/firmware; [ -d "$BOOTDIR/pipix-display" ] || BOOTDIR=/boot
HIER=$BOOTDIR/pipix-display
LOG=$BOOTDIR/pipix-wlan.log
exec >>"$LOG" 2>&1
echo "== $(date) pipix wlan =="
[ -f "$HIER/wlan.conf" ] || { echo "keine wlan.conf, nichts zu tun"; touch "$HIER/wlan-fertig"; exit 0; }
N=0; [ -f "$HIER/wlan-versuche" ] && N=$(cat "$HIER/wlan-versuche"); N=$((N+1)); echo "$N" > "$HIER/wlan-versuche"
[ "$N" -gt 8 ] && { echo "zu viele Versuche, gebe auf"; touch "$HIER/wlan-fertig"; exit 0; }
SSID=$(tr -d '\r' < "$HIER/wlan.conf" | sed -n 's/^SSID=//p' | head -1)
PSK=$(tr -d '\r' < "$HIER/wlan.conf" | sed -n 's/^PSK=//p' | head -1)
echo "Versuch $N, Netz: $SSID"

i=0
while [ "$i" -lt 60 ] && [ ! -d /sys/class/net/wlan0 ]; do i=$((i+1)); sleep 2; done
[ -d /sys/class/net/wlan0 ] || { echo "KEIN wlan0: Adapter/Treiber nicht erkannt"; lsusb 2>&1; dmesg | grep -iE "rtw|rtl|firmware|usb.*wlan|brcm" | tail -15; exit 1; }
echo "wlan0 da: $(cat /sys/class/net/wlan0/address)"
lsusb 2>&1 | grep -iE "wireless|wlan|802|realtek|ralink|atheros|mediatek|tp-link" | head -3
dmesg | grep -iE "rtw|rtl88|firmware.*(fail|load)" | tail -6

rfkill unblock wifi 2>&1
command -v nmcli >/dev/null 2>&1 || { echo "nmcli (NetworkManager) fehlt"; exit 1; }
nmcli radio wifi on 2>&1
nmcli connection delete pipix-wlan >/dev/null 2>&1
nmcli connection add type wifi ifname wlan0 con-name pipix-wlan ssid "$SSID" \
    wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$PSK" 802-11-wireless.powersave 2 connection.autoconnect yes 2>&1
nmcli connection up pipix-wlan 2>&1; echo "connection up -> $?"
sleep 15
ip -br a 2>&1
nmcli -t dev status 2>&1
if ping -c 2 -W 3 1.1.1.1 >/dev/null 2>&1; then echo "Internet ueber WLAN ok"; touch "$HIER/wlan-fertig"; else echo "kein Internet ueber WLAN (Versuch $N)"; fi
echo "throttled: $(vcgencmd get_throttled 2>&1) | Unterspannung: $(dmesg | grep -ci undervolt)"
echo "== fertig $(date) =="
