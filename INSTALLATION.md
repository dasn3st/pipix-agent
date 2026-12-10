# Installation

Ein Agent fuer alte Raspberry Pis: Telegram, Terminal, Display, Sprache. Er lernt aus seinen Aufgaben.

## Was du brauchst
- Raspberry Pi (getestet: 3B+ und 2 B v1.1, jeweils mit Kali; der Pi 2 hat kein WLAN und braucht einen USB-Stick, siehe [Geräte](docs/GERAETE.md)). Raspberry Pi OS und Armbian sollten gehen, sind aber noch ungetestet.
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

Am Ende erscheint eine Adresse (auf dem Display als QR-Code). Oeffne sie im Handy oder Rechner im selben Netz.
Die Einrichtungsseite fragt nur **drei Schluessel** ab: Telegram-Bot-Token, Ollama-Schluessel und optional Deepgram.
Ein Modell musst du nicht waehlen, die Chat-ID erkennt PIpix, sobald du deinem Bot die erste Nachricht schickst.
Der Link gilt 15 Minuten; der Einrichtungsbildschirm am Display verschwindet von selbst, sobald alles eingetragen ist.
Alles Weitere: [Einrichtung](docs/EINRICHTUNG.md). Mehrere Geraete: [Team](docs/TEAM.md).
Mit Desktop-Autostart fuer ein Display: `sh install.sh --desktop`.

Mit 3,5-Zoll-SPI-Touchdisplay zuerst `sh display/display-einrichten.sh`, neu starten, das Skript **nochmal** ausführen (es setzt dann die richtige Framebuffer-Nummer) und mit `--pruefen` kontrollieren. Den Touch kalibrierst du am Display: Maschinenraum → Seite 4 → **Touch kalibrieren**. Details: [Display einrichten](display/DISPLAY.md). Andere Displaymodelle brauchen ein anderes Overlay.

## Reihenfolge auf einen Blick
1. SD-Karte flashen, Pi starten, Netz und SSH einrichten (Geräte ohne WLAN, wie der Pi 2: erst Kabel, dann USB-Stick; das kann zäh sein, siehe [Geräte](docs/GERAETE.md#ältere-geräte-ohne-wlan-oder-bluetooth-usb-stick-mit-geduld)). Tastatur, Sprache und Zeitzone auf Deutsch stellen, wenn du magst.
2. `sh display/display-einrichten.sh` → `sudo reboot` → `sh display/display-einrichten.sh` → `--pruefen` (nur mit Display).
3. `sh install.sh --desktop` (ohne Display: `sh install.sh`).
4. Am Handy die Adresse öffnen, drei Schlüssel eintragen, dem Bot in Telegram `/start` schreiben ([Einrichtung](docs/EINRICHTUNG.md)).
5. Touch kalibrieren (am Display).
6. Optional: Spitzname und Avatar-Farbe wählen, weitere Geräte als [Team](docs/TEAM.md) koppeln.

## Wenn etwas nicht klappt
| Wo | Nachsehen |
|---|---|
| Display bleibt weiß | [Display einrichten → Wenn etwas nicht geht](display/DISPLAY.md) |
| Einrichtungsseite lädt nicht | [Einrichtung → Wenn etwas hakt](docs/EINRICHTUNG.md) |
| Dienste | `systemctl status pipix-telegram pipix-display pipix-team` |
| Logs | `journalctl -u pipix-telegram -n 50 --no-pager` |
| USB-WLAN-Stick wird nicht erkannt oder verbindet nicht | [Geräte → Ältere Geräte ohne WLAN](docs/GERAETE.md#ältere-geräte-ohne-wlan-oder-bluetooth-usb-stick-mit-geduld) |
| Pi zickt, Bild flackert | `vcgencmd get_throttled` (Unterspannung: Netzteil tauschen) |

## Benutzen
- **Telegram:** deinem Bot schreiben. `/hilfe` zeigt die Befehle, `/auto an` fragt seltener nach.
- **Terminal:** per SSH anmelden und `pipix` eingeben. Die Adresse steht auf dem Display unter Maschinenraum → SSH.
- **Echo:** Adresse bei der Einrichtung eintragen.

## Entfernen
`sh install.sh --entfernen` — Dienste weg, deine Daten bleiben.
