# PIpix auf einem Raspberry Pi installieren (Anleitung für KI-Agenten)

Du bist ein Agent mit Shell-Zugriff auf den Raspberry Pi des Nutzers (direkt oder per SSH). Installiere PIpix nach dieser Anleitung. Erfinde keine Schlüssel und rate keine Adressen: alles, was fehlt, fragst du den Nutzer.

## Vorher prüfen
1. `uname -m` und `cat /etc/os-release`: Debian-Derivat (Raspberry Pi OS, Kali, Armbian), 32-Bit (armhf) oder 64-Bit (arm64). Getestet ist ein Raspberry Pi 3B+ mit Kali.
2. Du bist **nicht** root, `sudo` funktioniert (`sudo -n true` oder Passwort vom Nutzer).
3. Internet ist da (`ping -c1 1.1.1.1`).

## Vom Nutzer brauchst du
- Die Adresse des Pakets `pipix-*.tar.gz` (oder des Repos). Hat der Nutzer sie nicht genannt: frag danach.
- Einen Telegram-Bot-Token (vom Nutzer bei @BotFather erstellt).
- Einen Schlüssel für ein Sprachmodell (Ollama Cloud; weitere Anbieter siehe `~/.config/pipix/anbieter.json`).
- Optional: Deepgram-Schlüssel, Echo Dot mit ESPHome, Touchdisplay. Das Display muss vorher selbst laufen.

Schlüssel schreibst du nie in Logs, Chatverläufe oder Dateien außerhalb von `~/.config/pipix/`.

## Installieren
```sh
cd ~
# Paket laden bzw. kopieren (Adresse vom Nutzer), dann:
tar -xzf pipix-*.tar.gz
cd pipix-*/
sh install.sh            # mit Desktop-Autostart für ein Display: sh install.sh --desktop
```
Ohne Änderungen am System vorab testen: `sh install.sh --probe /tmp/pipix-probe`.

## Danach
1. Am Ende gibt `install.sh` eine Adresse aus. Gib sie dem Nutzer: Er öffnet sie im selben Netz und trägt die Schlüssel ein.
2. Prüfen: `systemctl status pipix-telegram pipix-display pipix-echo --no-pager` (Dienste laufen) und dem Bot in Telegram schreiben.
3. Per Terminal startet man ihn mit `pipix`.

## Entfernen
`sh install.sh --entfernen` (Dienste weg, Daten bleiben).

## Erfolg melden
Sag dem Nutzer kurz: welche Dienste laufen, welche Adresse er öffnen soll, und was er noch selbst tun muss (Schlüssel eintragen, Telegram-Bot anschreiben).
