#!/bin/sh
# PIpix darf deinen Rechner benutzen, solange dieses Skript laeuft:
#   - ein eigenes Chrome-Fenster (eigenes Profil, deine Anmeldungen sieht er nicht)
#   - Bildschirm, Maus und Tastatur, aber nur, solange im Web-Chat das Auge an ist
# Strg-C nimmt alles sofort weg. Kein offener Port im Netz: alles geht durch einen SSH-Tunnel zum Pi.
#
#   sh laptop-zugang.sh kali@ADRESSE-DES-PI              Zugang fuer jetzt, mit Chrome-Fenster
#   sh laptop-zugang.sh kali@ADRESSE-DES-PI --dauerhaft  laeuft ab jetzt im Hintergrund, nur das Auge entscheidet
#   sh laptop-zugang.sh --aus                            Hintergrund-Zugang wieder abschalten
DIENST="$HOME/.config/systemd/user/pipix-zugang.service"
if [ "$1" = "--aus" ]; then
  systemctl --user disable --now pipix-zugang.service 2>/dev/null; rm -f "$DIENST"; systemctl --user daemon-reload 2>/dev/null
  echo "Hintergrund-Zugang ist aus."; exit 0
fi
PI=${1:?Aufruf: sh laptop-zugang.sh kali@ADRESSE-DES-PI [--dauerhaft]}
SCHLUESSEL="$HOME/.ssh/pipix_zugang"
ORDNER="$HOME/.local/share/pipix-zugang"
PORT=9229                                   # Chrome, nur auf diesem Rechner (127.0.0.1)
HELFER_PORT=9230                            # Bildschirm und Maus, nur auf diesem Rechner (127.0.0.1)
PROFIL="$HOME/.config/pipix-zugang-chrome"
HOST=${PI#*@}
if [ ! -f "$SCHLUESSEL" ]; then
  mkdir -p "$HOME/.ssh" && ssh-keygen -q -t ed25519 -N '' -C pipix-zugang -f "$SCHLUESSEL" || exit 1
  echo "Einmalig auf dem Pi freischalten (Web-Terminal oder ssh):"
  echo "  python3 ~/pipix/zugang.py --erlauben '$(cat "$SCHLUESSEL.pub")'"
  echo "Danach dieses Skript nochmal starten."
  exit 0
fi
mkdir -p "$ORDNER"
curl -fsS -o "$ORDNER/rechner_helfer.py.neu" "http://$HOST:8793/rechner-helfer.py" && mv "$ORDNER/rechner_helfer.py.neu" "$ORDNER/rechner_helfer.py"
[ -f "$ORDNER/rechner_helfer.py" ] || { echo "Den Helfer konnte ich nicht vom Pi holen."; exit 1; }

if [ "$2" = "--dauerhaft" ]; then
  mkdir -p "$(dirname "$DIENST")"
  cp "$0" "$ORDNER/laptop-zugang.sh"
  cat > "$DIENST" <<EOF
[Unit]
Description=PIpix darf den Rechner benutzen, solange im Web-Chat das Auge an ist
[Service]
ExecStart=/bin/sh $ORDNER/laptop-zugang.sh $PI --ohne-chrome
Restart=always
RestartSec=20
[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload && systemctl --user enable --now pipix-zugang.service && \
    echo "Laeuft ab jetzt im Hintergrund. Abschalten: sh laptop-zugang.sh --aus"
  exit $?
fi

PIDS=""
trap 'kill $PIDS 2>/dev/null; echo; echo "Zugang beendet."' EXIT
trap 'exit 0' INT TERM
python3 "$ORDNER/rechner_helfer.py" & PIDS="$PIDS $!"
TUNNEL="-R 127.0.0.1:9224:127.0.0.1:$HELFER_PORT"
if [ "$2" != "--ohne-chrome" ]; then
  for c in google-chrome-stable google-chrome chromium chromium-browser "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"; do
    if command -v "$c" >/dev/null 2>&1 || [ -x "$c" ]; then CHROME=$c; break; fi
  done
  if [ -n "$CHROME" ]; then
    "$CHROME" --user-data-dir="$PROFIL" --remote-debugging-port=$PORT --remote-debugging-address=127.0.0.1 \
      --no-first-run --no-default-browser-check about:blank >/dev/null 2>&1 & PIDS="$PIDS $!"
    i=0
    until curl -s -o /dev/null "http://127.0.0.1:$PORT/json/version"; do
      i=$((i+1)); [ $i -gt 20 ] && { echo "Chrome startet nicht."; break; }; sleep 0.5
    done
    TUNNEL="$TUNNEL -R 127.0.0.1:9223:127.0.0.1:$PORT"
  fi
fi
echo "Zugang offen. PIpix klickt nur, solange im Web-Chat das Auge an ist. Strg-C beendet."
ssh -N -i "$SCHLUESSEL" -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 $TUNNEL "$PI"
