# PIpix Agent

Ein persönlicher Agent für Rechner, die eigentlich schon fast in der Mülltonne liegen.
Er läuft auf einem alten Raspberry Pi, lernt aus seinen Aufgaben und ist überall derselbe:
Telegram, Terminal, Touchdisplay und ein umgeflashter Echo Dot teilen ein Gespräch.

> Status: privat, in Arbeit. Getestet auf einem Raspberry Pi 3B+ mit Kali.
> Die Installation auf einem frischen Gerät ist noch **nicht** getestet.

## Was er kann
- **Lernschleife:** Aus gelungenen Aufgaben entstehen Anleitungen im `SKILL.md`-Format, die er wiederverwendet und verbessert.
- **MCP:** Server im Standardformat `mcp.json`, lokal (stdio) oder über HTTP.
- **Mehrere Modellanbieter** mit Ersatz bei Ausfall.
- **Puls:** schaut regelmäßig nach dem Gerät und meldet sich nur, wenn etwas ist.
- **Terminal-Oberfläche** `pipix` mit Plan- und Automodus, Display mit Avatar, Spracheingabe.
- **Vorsicht eingebaut:** Verändernde Befehle fragen nach.

Fast alles läuft mit der Python-Standardbibliothek.

## Installation
Siehe [INSTALLATION.md](INSTALLATION.md).

## Hinweis
PIpix enthält Werkzeuge zur Sicherheitsprüfung. Nur im eigenen Netz und an eigenen Geräten benutzen.
