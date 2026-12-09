# Installation

Ein Agent fuer alte Raspberry Pis: Telegram, Terminal, Display, Sprache. Er lernt aus seinen Aufgaben.

## Was du brauchst
- Raspberry Pi (getestet: 3B+ mit Kali 2026.3, 32 Bit). Raspberry Pi OS (Trixie, 32 Bit): Display- und Touch-Treiber laufen (Pi 2 B), die Desktop-Anzeige ist noch in Prüfung. Armbian ungetestet.
- **Ein ordentliches Netzteil:** mindestens 2,5 A, kurzes dickes Kabel. Bei Unterspannung bricht das WLAN ab und der Pi drosselt. Prüfen mit `vcgencmd get_throttled` (soll `0x0` sein).
- Internet, ein Benutzer mit `sudo`
- Telegram-Bot-Token von @BotFather
- Schluessel fuer ein Sprachmodell (Ollama Cloud; weitere Anbieter in `~/.config/pipix/anbieter.json`)
- Optional: Deepgram-Schluessel (bessere Spracherkennung und Stimme), Echo Dot mit ESPHome, Touchdisplay

## Installieren
Paket auf den Pi kopieren (oder Repo klonen), dann:

```sh
tar -xzf pipix-*.tar.gz
cd pipix-*/
sh install.sh
```

Am Ende erscheint eine Adresse. Oeffne sie im Handy oder Rechner im selben Netz und trage die Schluessel ein.
Mit Desktop-Autostart fuer ein Display: `sh install.sh --desktop`.

Mit 3,5-Zoll-SPI-Touchdisplay: am einfachsten gleich nach dem Flashen die Karte mit `sh display/sd-karte-vorbereiten.sh /Volumes/BOOT` vorbereiten (bestätigt auf Kali 2026.3). Alternativ auf dem laufenden Pi `sh display/display-einrichten.sh` und neu starten, danach `python3 ~/pipix/kalibrieren.py`. Details: [Display einrichten](display/DISPLAY.md). Andere Displaymodelle brauchen ein anderes Overlay.

## Benutzen
- **Telegram:** deinem Bot schreiben. `/hilfe` zeigt die Befehle, `/auto an` fragt seltener nach.
- **Terminal:** per SSH anmelden und `pipix` eingeben. Die Adresse steht auf dem Display unter Maschinenraum → SSH.
- **Echo:** Adresse bei der Einrichtung eintragen.

## Entfernen
`sh install.sh --entfernen` — Dienste weg, deine Daten bleiben.
