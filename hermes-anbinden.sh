#!/bin/sh
# Hermes Agent (auf einem anderen Rechner) als waehlbares Modell in PIpix.
# Auf dem Pi ausfuehren:      sh ~/pipix/hermes-anbinden.sh
# Wieder entfernen:           sh ~/pipix/hermes-anbinden.sh --entfernen
#
# Vorher auf dem Hermes-Rechner:
#   1. SSH-Server an
#   2. in ~/.hermes/.env:   API_SERVER_ENABLED=true
#                           API_SERVER_KEY=<langes eigenes Geheimnis>
#   3. hermes gateway starten
#
# Hermes bleibt dort nur auf 127.0.0.1 erreichbar. Der Pi kommt durch einen SSH-Tunnel,
# mit eigenem Schluessel, der ausschliesslich diesen einen Port weiterleiten darf.
set -eu
DIENST=pipix-hermes-tunnel
SCHLUESSEL="$HOME/.ssh/pipix_hermes"
PORT=8642
HIER="$(cd "$(dirname "$0")" && pwd)"

if [ "${1:-}" = "--entfernen" ]; then
    sudo systemctl disable --now "$DIENST" 2>/dev/null || true
    sudo rm -f "/etc/systemd/system/$DIENST.service"
    sudo systemctl daemon-reload
    cd "$HIER" && python3 -c 'import anbieter; d = anbieter.lade(); d["kette"] = [a for a in d["kette"] if a.get("name") != "hermes"]; anbieter.speichere(d)'
    echo "Entfernt. Auf dem Hermes-Rechner noch die Zeile mit 'pipix-hermes' aus ~/.ssh/authorized_keys loeschen."
    exit 0
fi

printf 'Hermes-Rechner (benutzer@adresse): '
read -r ZIEL
[ -n "$ZIEL" ] || exit 1

mkdir -p "$HOME/.ssh" && chmod 700 "$HOME/.ssh"
[ -f "$SCHLUESSEL" ] || ssh-keygen -q -t ed25519 -N '' -C pipix-hermes -f "$SCHLUESSEL"

echo
echo "== Schluessel hinterlegen (einmal das Passwort des Hermes-Rechners eingeben) =="
OEFFENTLICH="$(cat "$SCHLUESSEL.pub")"
printf 'restrict,port-forwarding,permitopen="127.0.0.1:%s" %s\n' "$PORT" "$OEFFENTLICH" |
    ssh "$ZIEL" 'umask 077; mkdir -p ~/.ssh; read -r z; k=${z##* ssh-ed25519 }; grep -qF "${k%% *}" ~/.ssh/authorized_keys 2>/dev/null || printf "%s\n" "$z" >> ~/.ssh/authorized_keys'

echo "== Tunnel-Dienst einrichten =="
sudo tee "/etc/systemd/system/$DIENST.service" >/dev/null <<EOF
[Unit]
Description=PIpix: SSH-Tunnel zum Hermes Agent
After=network-online.target
Wants=network-online.target

[Service]
User=$(id -un)
ExecStart=/usr/bin/ssh -N -o BatchMode=yes -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -i $SCHLUESSEL -L 127.0.0.1:$PORT:127.0.0.1:$PORT $ZIEL
Restart=always
RestartSec=15

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now "$DIENST"
sleep 4
systemctl is-active --quiet "$DIENST" || { echo "Tunnel steht nicht: journalctl -u $DIENST -n 20"; exit 1; }
echo "Tunnel steht."

echo
printf 'API_SERVER_KEY von Hermes (bleibt unsichtbar): '
stty -echo
read -r HKEY
stty echo
echo

# Der Schluessel geht ueber die Standardeingabe, nicht ueber die Befehlszeile
printf '%s' "$HKEY" | PYTHONPATH="$HIER" python3 -c '
import sys, json, urllib.request, anbieter
key, url = sys.stdin.read().strip(), "http://127.0.0.1:'"$PORT"'/v1"
try:
    r = urllib.request.urlopen(urllib.request.Request(url + "/models", headers={"Authorization": "Bearer " + key}), timeout=20)
    modell = json.load(r)["data"][0]["id"]
except Exception as e:
    sys.exit("Hermes antwortet nicht (%s). Laeuft \"hermes gateway\", stimmt der Schluessel?" % type(e).__name__)
d = anbieter.lade()
d["kette"] = [a for a in d["kette"] if a.get("name") != "hermes"]
d["kette"].append({"name": "hermes", "format": "openai", "url": url + "/chat/completions", "key": key,
                   "modell": modell, "aktiv": True, "nur_gewaehlt": True, "sonst": anbieter._aktuelles_modell()})
anbieter.speichere(d)
print("Gespeichert. Modellname: " + modell)
'
sudo systemctl restart pipix-telegram
echo
echo "Fertig. In pipix:  /modell  und dort den Hermes-Namen waehlen."
