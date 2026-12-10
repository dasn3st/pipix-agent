# PIpix auf einem Raspberry Pi installieren (Anleitung für KI-Agenten)

Du bist ein Agent mit Shell-Zugriff auf den Raspberry Pi des Nutzers (direkt oder per SSH). Installiere PIpix nach dieser Anleitung. Rate nichts: Was fehlt, fragst du den Nutzer. Schlüssel, Tokens und Passwörter fragst du **nicht** im Chat ab, die trägt der Nutzer selbst auf der Einrichtungsseite ein.

Quelle (öffentlich, MIT-Lizenz): https://github.com/dasn3st/pipix-agent

## Vorher prüfen
1. `uname -m` und `cat /etc/os-release`: Debian-Derivat, 32-Bit (`armv7l`) oder 64-Bit (`aarch64`). Getestet sind Raspberry Pi 3B+ und Pi 2 B, jeweils mit Kali. Raspberry Pi OS und Armbian sollten gehen, sind aber ungetestet.
2. Du bist **nicht** root, `sudo` funktioniert (`sudo -n true` oder Passwort vom Nutzer).
3. Internet ist da (`ping -c1 1.1.1.1`). Der Pi 2 hat kein WLAN: Kabel oder USB-WLAN-Stick, Hinweise in `docs/GERAETE.md`. WLAN-Passwörter tippt der Nutzer selbst.

## Der Nutzer braucht (er trägt es selbst ein, später)
- Einen Telegram-Bot-Token (bei @BotFather erstellt).
- Einen Schlüssel für ein Sprachmodell (Ollama Cloud).
- Optional: Deepgram-Schlüssel, Echo Dot mit ESPHome, 3,5-Zoll-Touchdisplay.

## Installieren
```sh
cd ~
git clone https://github.com/dasn3st/pipix-agent.git pipix-quelle
cd pipix-quelle
sh install.sh            # mit Display-Autostart: sh install.sh --desktop
```
Ohne Änderungen am System vorab testen: `sh install.sh --probe /tmp/pipix-probe`.

**Mit Touchdisplay** zuerst die Display-Einrichtung. Lies dafür `ANLEITUNG-FUER-AGENTEN.md` im Repo und folge ihr Schritt für Schritt (Display einrichten, neu starten, **nochmal** ausführen, prüfen, Touch kalibrieren). Das ist der vollständige Ablauf mit Prüfung nach jedem Schritt.

## Danach
1. Am Ende gibt `install.sh` eine Adresse aus (am Display als QR-Code). Gib sie dem Nutzer: Er öffnet sie im selben Netz und trägt die drei Schlüssel ein. Der Link gilt 15 Minuten. Ablauf: `docs/EINRICHTUNG.md`.
2. Prüfen: `systemctl status pipix-telegram pipix-display pipix-team --no-pager` (die Dienste laufen) und dem Bot in Telegram schreiben.
3. Im Terminal startet man ihn mit `pipix`.
4. Mehrere Geräte lassen sich als Team koppeln: `docs/TEAM.md`.

## Entfernen
`sh install.sh --entfernen` (Dienste weg, Daten bleiben).

## Erfolg melden
Sag dem Nutzer kurz: welche Dienste laufen, welche Adresse er öffnen soll und was er noch selbst tun muss (Schlüssel eintragen, Touch kalibrieren, dem Bot in Telegram schreiben). Nenne jede Stelle, an der du von dieser Anleitung abweichen musstest.
