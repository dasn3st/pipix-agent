<img src="docs/bilder/terminal.png" alt="PIpix Agent im Terminal" width="100%">

# PIpix Agent

<img src="docs/bilder/seite-start.jpg" alt="PIpix Agent: Maskottchen und Startseite" width="100%">

### Kein Claw. Ein PIpix.
Zu alt für Hermes, zu schade für die Tonne.

**Ein persönlicher KI-Agent für Rechner, die eigentlich schon fast in der Mülltonne liegen.**

Ein alter Raspberry Pi, ein billiger Bildschirm, ein ausrangierter Echo Dot — daraus wird ein Agent,
der immer erreichbar ist, dazulernt und dir selbst gehört.

> **Status: in Arbeit.** Läuft täglich auf einem Raspberry Pi 3B+ mit Kali.
> Die Einrichtung von einer leeren SD-Karte ist vorbereitet, aber noch **nicht** durchgespielt. Siehe [Stand](docs/STAND.md).

**Läuft:** Telegram, Terminal, Display und Echo Dot mit gemeinsamem Gespräch, Anbieter-Kette, Lernschleife, Puls und der eigene MCP-Client.
**Noch nicht ausreichend getestet:** Installation auf einer frischen SD-Karte, Automodus in Telegram mit echten Befehlen, Sprachnachrichten nach der letzten Fehlerbehebung.
**Bekannte Grenzen:** Sprache nur Deutsch, das Display zeigt nur die letzte Antwort, die Touch-Kalibrierung machst du am Gerät, gelegentlich bleibt der Bildschirm weiß (Verdacht: schwaches Netzteil).

<img src="docs/bilder/geraet.jpg" alt="PIpix Agent auf dem Echo Dot: Pi, Touch-Display und gedruckter Halter" width="100%">

## So sieht er aus
Auf dem 3,5-Zoll-Display am Pi:

<img src="docs/bilder/seite-display.jpg" alt="Der Pi zeigt, was er gerade tut" width="100%">

Kurze Clips: [Terminal](docs/video/terminal.mp4) · [Display mit bewegtem Kopf](docs/video/display.mp4)
(nachgestellt aus echten Antworten und Animationsdaten, keine Bildschirmaufnahme)

**Was das Display zeigt:** Uhrzeit, Werkzeuge, Level, Erfahrung, Temperatur, Speicher- und Plattenauslastung, dazu das aktuelle Modell und die verbundenen Kanäle. Der Avatar zeigt die letzte Antwort, der untere Block öffnet den **Maschinenraum** mit Sprache, Memos, Wecker, WLAN, Diensten und Schaltern. Einen Verlauf zeigt das Display nicht, nur die letzte Antwort.

## Der Halter zum Drucken
Der Pi sitzt mit Display schräg auf dem Echo Dot 2, ohne Schrauben (Version 3, Prototyp).

<img src="docs/bilder/seite-aufbau.jpg" alt="Der Aufbau: Display, Pi und Halter" width="100%">

Druckdatei: [STL](hardware/halter/exports/EchoPi_Schale_5mm_v3_ohne_Noppen.stl) ·
[Druckanleitung](hardware/halter/DRUCKANLEITUNG.md) (erst den Testring drucken)

**Die drei Teile:**
- **Echo Dot (2016):** Ohr und Stimme. Nötig ist ein Echo Dot mit ESPHome-Firmware, das Umflashen ist nicht Teil dieses Projekts. Die Sprache ist auf Deutsch ausgelegt.
- **Raspberry Pi 3B+ (2018):** das Gehirn, mit kleinem Touch-Display. Im Test liefen 10 bis 11 Subagenten gleichzeitig flüssig, bei rund 52 °C mit Kühlkörper und ohne Lüfter.
- **Gedruckte Schale:** sitzt als Ring auf dem Echo Dot und neigt Pi und Display leicht nach hinten. Mit Druckanleitung sowie 3MF-, STL- und SCAD-Datei.

Alles gebraucht zusammen: oft für etwa 30–40 €.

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

<img src="docs/bilder/seite-faehigkeiten.jpg" alt="Fähigkeiten von PIpix" width="100%">

### Genauer
- **Webseiten & YouTube:** liest Seiten und Transkripte, recherchiert mit Subagenten und fasst zusammen.
- **Gedächtnis:** Langzeitgedächtnis in lesbaren Markdown-Dateien. Ein neuer Chat (`/neu`) beginnt nicht bei null, das alte Gespräch wird vorher zu einer Übergabe verdichtet.
- **Lernschleife:** Nach einer Aufgabe prüft er, ob sich Lernen lohnt (überwundener Fehler, Korrektur, „merk dir, wie das geht“), legt einen Skill an oder verbessert einen und zählt, ob er hilft.
- **Puls:** geht lokal eine Checkliste in normaler Sprache durch. Hat sich nichts geändert, wird kein Modell gefragt.
- **Wecker und Pläne:** Erinnerungen und zeitgesteuerte Aufträge, auch in Telegram.
- **MCP:** bisher mit einem eigenen Testserver geprüft, ein fremder Server ist noch nicht im Einsatz.
- **Post-Ordner und Chrome-Erweiterung:** schickt Seite, Screenshot, Link oder YouTube-Transkript in den Postkasten des Pi. Jede Post wird genau einmal abgearbeitet.
- **Nachfragen, wenn es zählt:** Löschen, Neustarten, System- und PIpix-Dateien und fremde Webinhalte bestätigst du. Im Automodus fragt er seltener, aber nie bei diesen Dingen.
- **Modellanbieter-Kette:** Fällt einer aus, springt der nächste ein. Auch Hermes Agent lässt sich als Modell anbinden.
- **Dateien und Fotos:** Text, PDF und Bilder in den Chat schicken, er liest sie. „Über mich“ macht den Text zu deinem Profil. „Schick mir die Datei“ geht auch zurück, Zugangsdaten nie.

## So bedienst du ihn
- **Telegram:** einfach schreiben oder eine Sprachnachricht schicken. `/status`, `/puls`, `/skills` und `/foto` (Bildschirmfoto des Displays) geben Auskunft, `/stopp` bricht ab.
- **Terminal:** per SSH anmelden und `pipix` tippen. Ein `/` öffnet das Menü mit Befehlen und Skills, `Shift+Tab` wechselt zwischen normal, Automodus und Planmodus.
- **Display und Echo:** am Display auf Avatar und Maschinenraum tippen, am Echo Dot einfach ansprechen. Alles landet im selben Chat.

Alle Befehle: [Bedienung](docs/BEDIENUNG.md)

## SD-Karte flashen
1. **Betriebssystem holen:** getestet ist Kali Linux für den Raspberry Pi (kali.org/get-kali, Bereich „ARM“, „Raspberry Pi 2, 3, 4 and 400 (32-bit)“, Version 2026.3). Raspberry Pi OS (32 Bit): Display- und Touch-Treiber laufen, die Desktop-Anzeige ist noch in Prüfung. Armbian ist ungetestet.
   **Direkter Download (getestete Version):** [kali-linux-2026.3-raspberry-pi-armhf.img.xz](https://kali.download/arm-images/kali-2026.3/kali-linux-2026.3-raspberry-pi-armhf.img.xz)
   Prüfsumme der `.img.xz`-Datei (SHA-256): `07142c515a9181666ecf64dab628bd72483cd3293fa111eec66782c0e8e97983`
   Prüfen auf Mac/Linux: `shasum -a 256 kali-linux-2026.3-raspberry-pi-armhf.img.xz`. Das Image ist für Pi 2, 3, 4 und 400. Den Imager kannst du die `.img.xz` direkt schreiben lassen, ohne sie zu entpacken. Neuere Versionen findest du unter kali.org/get-kali. Das Image selbst liegt nicht in diesem Repo (zu groß), du bekommst es von Kali.
2. **Flash-Programm:** der kostenlose „Raspberry Pi Imager“ (raspberrypi.com/software) für Mac, Windows und Linux.
3. Karte einlegen, Imager starten, Pi-Modell und Betriebssystem wählen. Ein heruntergeladenes Image wählst du über „Eigenes Image“.
4. **Die richtige Speicherkarte wählen.** Beim Schreiben wird alles auf ihr gelöscht.
5. Wenn der Imager sie anbietet: Rechnername, Benutzer mit Passwort, WLAN und SSH einschalten.
6. Schreiben lassen, Karte auswerfen, in den Pi stecken, Strom dran, beim ersten Start Geduld haben.
7. Per SSH anmelden und PIpix installieren (siehe unten).

**Netzteil nicht sparen:** mindestens 2,5 A und ein kurzes, dickes Kabel. Unterspannung lässt den Pi drosseln, das WLAN ständig abbrechen und kann die SD-Karte beschädigen. Prüfen mit `vcgencmd get_throttled` (soll `0x0` sein).

## Einrichten
Du brauchst: Raspberry Pi (getestet 3B+), microSD-Karte (am besten 16 GB oder mehr) mit Kartenleser, ordentliches Netzteil, ein 3,5-Zoll-SPI-Touchdisplay (optional), Internet,
Telegram-Bot-Token und einen Modell-Schlüssel.

**Weg 1: ein Agent richtet alles ein (empfohlen zum Ausprobieren)**
1. SD-Karte normal flashen, Pi ins Netz, SSH an.
2. [`pipix-paket.zip`](zip-bauen.sh) bauen (`sh zip-bauen.sh`) und auf den Pi kopieren.
3. Deinem Agenten sagen: *„Lies `ANLEITUNG-FUER-AGENTEN.md` und richte den Pi ein, bis alles läuft.“*
   Schlüssel und Touch-Kreuze machst du selbst, der Agent fragt sie nicht im Chat ab.

**Weg 2: von Hand**
```sh
git clone <dieses-repo> pipix-quelle
cd pipix-quelle
sh display/display-einrichten.sh   # nur mit Touchdisplay; danach: sudo reboot
sh install.sh --desktop
python3 ~/pipix/kalibrieren.py     # Touch: vier Kreuze antippen
```
Voraussetzungen im Detail: [Installation](INSTALLATION.md)

## Das Touchdisplay
Der schwierigste Teil: 3,5-Zoll-SPI-Display (ILI9486, Touch ADS7846) hochkant, 320×480, mit Touch.
Fünf Bausteine müssen zusammenpassen: SPI an, Overlay `piscreen`, X mit `fbdev` auf dem richtigen Framebuffer (meist `fb1`),
Touch-Kalibrierung, automatische Anmeldung.

**Der schnelle Weg (bestätigt auf Kali 2026.3, Pi 2 B):** Kali auf die Karte schreiben, dann am Rechner
`sh display/sd-karte-vorbereiten.sh /Volumes/BOOT`, Karte in den Pi, starten. Das Display zeigt hochkant den Desktop, ohne dass du am Pi etwas tippen musst.
Die Touch-Kalibrierung folgt danach.
Erklärung, Prüfliste und Fehlersuche: [Display einrichten](display/DISPLAY.md)

## Dokumentation
- [Installation](INSTALLATION.md)
- [Display einrichten (hochkant, mit Touch)](display/DISPLAY.md)
- [Aufgabe für den einrichtenden Agenten](ANLEITUNG-FUER-AGENTEN.md)
- [Bedienung](docs/BEDIENUNG.md)
- [So funktioniert es](docs/ARCHITEKTUR.md)
- [Stand und Fahrplan](docs/STAND.md)
- [Die Geschichte](docs/STORY.md)
- [Halter drucken](hardware/halter/DRUCKANLEITUNG.md)

## Deine Daten
Schlüssel, Gespräch, Gedächtnis, Skills und Einstellungen liegen auf deinem Pi in `~/.config/pipix/`. Nur Modellanbieter, Telegram und optional die Spracherkennung bekommen Anfragen, und damit auch Teile des Gesprächs.

## Hinweis
PIpix kann Befehle auf deinem Gerät ausführen und enthält Werkzeuge zur Sicherheitsprüfung.
Nur an eigenen Geräten und im eigenen Netz verwenden.
Die eingebaute Gefahrenliste fängt nicht jeden denkbaren Befehl ab.


<img src="docs/bilder/halter-seite.jpg" alt="Der Halter von der Seite: Pi mit Display schräg auf dem Echo Dot" width="100%">

<img src="docs/bilder/terminal-start.jpg" alt="PIpix im Terminal direkt nach dem Start" width="100%">
