#!/bin/sh
# PIpix WLAN-Waechter: stoesst die Verbindung an, wenn der Pi kein Netz hat.
# Nutzt nur die schon gespeicherten WLANs von NetworkManager (kein Passwort noetig).
# Bevorzugt den eingebauten Chip (Treiber brcmfmac), sonst irgendeinen WLAN-Adapter.

log() { logger -t pipix-wlan "$*"; echo "$*"; }

netz_da() {
    # Das Kabel zum anderen Pi (10.55.0.x) zaehlt nicht: sonst bliebe ein totes WLAN unbemerkt
    gw=$(ip -4 route show default | grep -v 'via 10\.55\.0\.' | awk '{print $3; exit}')
    [ -n "$gw" ] && ping -c 1 -W 3 "$gw" >/dev/null 2>&1 && return 0
    # manche Router antworten nicht auf Ping: Nachbareintrag zaehlt auch
    [ -n "$gw" ] && ip neigh show "$gw" | grep -q 'REACHABLE'
}

# Kabel zum zweiten Pi: teilt dieser Pi sein Internet (NetworkManager "shared"), muss die
# Weiterleitungsregel da sein. Fehlt sie, die Verbindung einmal neu aufbauen.
weitergabe_pruefen() {
    nft=$(command -v nft || echo /usr/sbin/nft)
    [ -x "$nft" ] || return 0
    nmcli -t -f UUID,DEVICE connection show --active 2>/dev/null | while IFS=: read -r uuid dev; do
        [ "$(nmcli -g ipv4.method connection show "$uuid" </dev/null 2>/dev/null)" = shared ] || continue
        "$nft" list table ip "nm-shared-$dev" >/dev/null 2>&1 && continue
        # aeltere Systeme legen die Regel mit iptables an
        iptables -t nat -S 2>/dev/null | grep -q "nm-shared-$dev" && continue
        log "Internet-Weitergabe an $dev fehlt - baue die Verbindung neu auf"
        nmcli --wait 30 connection up "$uuid" </dev/null >/dev/null 2>&1
    done
}
weitergabe_pruefen

netz_da && exit 0
sleep 10
netz_da && exit 0

intern='' ersatz=''
for i in /sys/class/net/wl*; do
    [ -e "$i" ] || continue
    n=${i##*/}
    t=$(basename "$(readlink "$i/device/driver" 2>/dev/null)")
    [ "$t" = brcmfmac ] && intern=$n || ersatz=$n
done

log "kein Netz - stosse WLAN an (intern: ${intern:-keins}, sonst: ${ersatz:-keins})"
rfkill unblock wifi 2>/dev/null
nmcli radio wifi on 2>/dev/null

for geraet in $intern $ersatz; do
    nmcli device wifi rescan ifname "$geraet" 2>/dev/null
    sleep 5
    if nmcli --wait 30 device connect "$geraet" >/dev/null 2>&1; then
        sleep 3
        netz_da && { log "verbunden ueber $geraet"; exit 0; }
    fi
done

log "weiterhin kein Netz - naechster Versuch spaeter"
exit 0
