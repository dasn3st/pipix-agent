# So funktioniert es

```
Telegram ─┐
Terminal ─┼─► Eingang ─► Agent (bot.py) ─► Modellanbieter
Display  ─┤                 │   ▲
Echo Dot ─┘                 ▼   │
                    Werkzeuge · MCP · Skills · Gedächtnis
```

Es gibt **eine** Agent-Instanz. Alle Eingänge landen bei ihr, deshalb ist das Gespräch überall dasselbe.

## Bausteine
| Datei | Aufgabe |
|---|---|
| `bot.py` | Agent: Gespräch, Werkzeuge, Bestätigungen, Telegram |
| `pipix_cli.py` | Terminal-Oberfläche |
| `pipix.py` | Display mit Avatar |
| `echo-bridge.py`, `voice.py`, `sprechen.py` | Sprache |
| `gespraech.py` | gemeinsames Protokoll aller Quellen |
| `anbieter.py` | Modellanbieter mit Ersatzkette |
| `skills.py`, `lernschleife.py` | Skills und Lernen |
| `mcp.py` | MCP-Client |
| `puls.py` | Kontrollgang |
| `erinnerung.py`, `gedaechtnis.py` | Langzeitgedächtnis |
| `subagent.py`, `web.py` | Recherche |
| `gefahr.py` | was immer nachfragt |
| `ort.py` | alles, was auf jedem Gerät anders ist (Name, Spitzname, Avatar-Farbe) |
| `team.py` | Kopplung, Abgleich, Postkasten-Spiegelung und Mini-Chat mit anderen Geräten, siehe [Team](TEAM.md) |
| `setup.py` | Einrichtungsseite im Browser (Port 8787, Link 15 Minuten gültig) |

## Mehrere Geräte
Jedes Gerät hat seine eigene Agent-Instanz. Gekoppelte Geräte ([Team](TEAM.md)) gleichen Gedächtnis, Skills und Postkasten ab und können sich
über das Werkzeug `team_frage` etwas fragen. Die Abstimmung läuft über den eigenen Dienst `pipix-team` (Port 8790), signiert mit einem gemeinsamen Schlüssel;
technische Beschreibung: [Team-Protokoll](TEAM-PROTOKOLL.md).

## Dienste
| Dienst | Aufgabe |
|---|---|
| `pipix-telegram` | der Agent (`bot.py`): Telegram, Gespräch, Werkzeuge |
| `pipix-display` | das Touchdisplay (`pipix.py`) |
| `pipix-team` | Kopplung und Abgleich mit anderen Geräten (`team.py`) |
| `pipix-echo` | Brücke zum Echo Dot (nur wenn eingerichtet) |

## Lernschleife
1. Nach einer Aufgabe prüft PIpix, ob sich Lernen lohnt: mehrere Schritte, ein überwundener Fehler,
   eine Korrektur oder „merk dir, wie das geht“.
2. Ein Modellaufruf im Hintergrund legt einen Skill an, verbessert einen vorhandenen oder verwirft.
3. Beim nächsten passenden Auftrag wird der Skill geladen; Erfolg und Misserfolg werden gezählt.

Installierte Fremd-Skills werden nie verändert, ihre Skripte nie ungefragt ausgeführt.

## Puls
Messwerte sammelt er lokal. Hat sich nichts Wesentliches geändert, wird kein Modell gefragt.
Die Checkliste steht in `PULS.md` in normaler Sprache.

## Wo deine Daten liegen
Alles Persönliche liegt in `~/.config/pipix/`, nicht im Programmordner:
Schlüssel, Gespräch, Gedächtnis, Skills, Einstellungen.

Anfragen gehen an die Dienste, die du einrichtest: Modellanbieter, Telegram und optional Deepgram.
Gespräche und Teile des Gedächtnisses verlassen das Gerät dabei.

## Wichtige Dateien
| Datei in `~/.config/pipix/` | Inhalt |
|---|---|
| `geheim.json`, `deepgram.key` | Schlüssel |
| `anbieter.json` | Anbieter-Kette |
| `mcp.json` | MCP-Server |
| `ort.json` | dein Name, Spitzname, Avatar-Farbe, optional dein Netz |
| `team.json`, `team_chat/` | gekoppelte Geräte, Schlüssel, Gesprächsverläufe |
| `puls.json`, `PULS.md` | Kontrollgang |
| `echo.json` | Adresse des Echo |
| `dienste.json` | eigene Dienste für die Statusanzeige |
