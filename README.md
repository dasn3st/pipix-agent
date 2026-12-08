# PIpix Agent

<img src="docs/bilder/terminal.png" alt="PIpix Agent im Terminal" width="100%">

### Kein Claw. Ein PIpix.
Zu alt für Hermes, zu schade für die Tonne.

**Ein persönlicher KI-Agent für Rechner, die eigentlich schon fast in der Mülltonne liegen.**

Ein alter Raspberry Pi, ein billiger Bildschirm, ein ausrangierter Echo Dot — daraus wird ein Agent,
der immer erreichbar ist, dazulernt und dir selbst gehört.

> **Status: in Arbeit.** Läuft täglich auf einem Raspberry Pi 3B+ mit Kali.
> Die Installation auf einem frischen Gerät ist noch **nicht** getestet. Siehe [Stand](docs/STAND.md).

## So sieht er aus
Oben der Kopf im Terminal, hier das 3,5-Zoll-Display am Pi:

<img src="docs/bilder/display.png" alt="PIpix auf dem 3,5-Zoll-Display" width="320">

## Der Halter zum Drucken
Der Pi sitzt mit Display schräg auf dem Echo Dot 2, ohne Schrauben (Version 3, Prototyp).

<img src="hardware/halter/review/EchoPi_Vorschau.png" alt="3D-Vorschau des Halters auf dem Echo Dot" width="100%">

Druckdatei: [STL](hardware/halter/exports/EchoPi_Schale_5mm_v3_ohne_Noppen.stl) ·
[Druckanleitung](hardware/halter/DRUCKANLEITUNG.md) (erst den Testring drucken)

## Warum
Agenten-Frameworks setzen meist moderne Hardware oder einen Server voraus. PIpix geht den anderen Weg:
Das Denken passiert beim Modellanbieter, auf dem Gerät läuft nur schlankes Python.
Gebrauchte Teile gibt es für wenig Geld. Mehr in der [Geschichte](docs/STORY.md).

## Was er kann
| | |
|---|---|
| **Überall derselbe** | Telegram, Terminal, Touchdisplay und Echo Dot teilen ein Gespräch |
| **Dazulernen** | Aus Aufgaben entstehen Skills im `SKILL.md`-Format, die er wiederverwendet und verbessert |
| **MCP** | Werkzeug-Server im Standardformat `mcp.json`, lokal oder über HTTP |
| **Modelle** | Mehrere Anbieter mit Ersatz bei Ausfall |
| **Puls** | Schaut regelmäßig nach dem Gerät und meldet sich nur, wenn etwas ist |
| **Recherche** | Web, Wikipedia, GitHub, YouTube, mit Subagenten und Berichten |
| **Sicherheit prüfen** | Netz- und Web-Checks im eigenen Heimnetz |
| **Vorsicht** | Verändernde Befehle fragen nach, Gefährliches auch im Automodus |

## Schnellstart
```sh
git clone <dieses-repo> pipix-quelle
cd pipix-quelle
sh install.sh
```
Voraussetzungen und Einrichtung: [Installation](INSTALLATION.md)

## Dokumentation
- [Installation](INSTALLATION.md)
- [Bedienung](docs/BEDIENUNG.md)
- [So funktioniert es](docs/ARCHITEKTUR.md)
- [Stand und Fahrplan](docs/STAND.md)
- [Die Geschichte](docs/STORY.md)
- [Halter drucken](hardware/halter/DRUCKANLEITUNG.md)

## Hinweis
PIpix kann Befehle auf deinem Gerät ausführen und enthält Werkzeuge zur Sicherheitsprüfung.
Nur an eigenen Geräten und im eigenen Netz verwenden.
Die eingebaute Gefahrenliste fängt nicht jeden denkbaren Befehl ab.
