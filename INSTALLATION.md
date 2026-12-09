# Installation

Ein Agent fuer alte Raspberry Pis: Telegram, Terminal, Display, Sprache. Er lernt aus seinen Aufgaben.

## Was du brauchst
- Raspberry Pi (getestet: 3B+ und 2 B v1.1, jeweils mit Kali). Raspberry Pi OS und Armbian sollten gehen, sind aber noch ungetestet.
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

Mit 3,5-Zoll-SPI-Touchdisplay zuerst `sh display/display-einrichten.sh` und neu starten, danach `python3 ~/pipix/kalibrieren.py`. Details: [Display einrichten](display/DISPLAY.md). Andere Displaymodelle brauchen ein anderes Overlay.

## Benutzen
- **Telegram:** deinem Bot schreiben. `/hilfe` zeigt die Befehle, `/auto an` fragt seltener nach.
- **Terminal:** per SSH anmelden und `pipix` eingeben. Die Adresse steht auf dem Display unter Maschinenraum → SSH.
- **Echo:** Adresse bei der Einrichtung eintragen.

## Entfernen
`sh install.sh --entfernen` — Dienste weg, deine Daten bleiben.
