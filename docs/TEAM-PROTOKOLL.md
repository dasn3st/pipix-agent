# Team-Protokoll (für Neugierige und Entwickler)

Technische Beschreibung zu [Team](TEAM.md). Umsetzung: `programm/team.py`, nur Python-Standardbibliothek.

## Grundlagen
- Dienst `pipix-team` (systemd), HTTP auf **Port 8790** im lokalen Netz. Nicht für das offene Internet gedacht; nicht per Portfreigabe veröffentlichen.
- Konfiguration und Schlüssel: `~/.config/pipix/team.json` (Rechte 600). Verläufe: `team_chat/`.
- Jedes Gerät hat eine zufällige ID und einen Namen (Spitzname).

## Kopplung
1. Gerät A öffnet die Kopplung (2 Minuten). Gerät B findet A über `/hallo` im Heimnetz und sendet seinen öffentlichen X25519-Schlüssel.
2. Beide berechnen das gemeinsame Geheimnis (X25519, in reinem Python umgesetzt und gegen die Testvektoren aus RFC 7748 geprüft).
3. Aus dem Geheimnis und beiden IDs wird eine **sechsstellige Zahl** (SAS) abgeleitet. Beide Displays zeigen sie. Wer sich dazwischenschaltet, würde zwei verschiedene Zahlen erzeugen.
4. Erst nach „Ja“ auf **beiden** Geräten wird der Schlüssel gespeichert (Bestätigung mit HMAC).

## Signierte Anfragen
Jede Anfrage zwischen gekoppelten Geräten trägt `X-Team-Id`, `X-Team-Zeit`, `X-Team-Mac`.
Der MAC ist HMAC-SHA256 über Zeit, Pfad und Inhalt; die Zeit darf höchstens **60 Sekunden** abweichen (Schutz gegen Wiederholung, die Uhren sollten also stimmen).
Ohne gültigen MAC gibt es nur `/hallo` (Name, ob die Kopplung offen ist).

## Pfade zwischen Partnern
| Pfad | Zweck |
|---|---|
| `GET /status` | Name, Modell, Stand |
| `/er` | neue Erinnerungen des Partners |
| `/skills` | gelernte Skills (Inhaltsvergleich) |
| `GET /post/liste`, `/post/hole?name=`, `POST /post/gelesen` | Postkasten spiegeln, Lesestand melden |
| `POST /chat` | Mini-Chat: Frage an den Agenten des Partners |

Dateinamen im Postkasten sind auf `[A-Za-z0-9._-]` beschränkt (kein Pfad-Trick wie `../`), Dateien bis 3 MB, höchstens 20 neue je Durchlauf.

## Lokale Steuerung
`/lokal/*` ist nur von `127.0.0.1` aus erreichbar (Display, Bot): `stand`, `oeffnen`, `suchen`, `verbinden`, `bestaetigen`, `abgleich`, `frage`, `gespraeche`, `budget`, `modell_angleichen`, `post_abgleich`, `trennen`.

## Mini-Chat
- Eine Frage landet als Datei im Eingang des Partner-Agenten (`team-<thread>.txt`) und wird wie eine normale Nachricht bearbeitet, mit der Markierung **Fremdtext**: Befehle, die etwas ändern, brauchen die Bestätigung des Menschen.
- Die Antwort kommt über `team_antwort/<thread>.json` zurück. Wartezeit höchstens 170 s.
- Budget pro Thread: höchstens 10 Nachrichten. Eingehend höchstens 30 Fragen pro Stunde und Partner. Wer gerade antwortet, kann `team_frage` nicht aufrufen.

## Grenzen
- Kein Schutz gegen jemanden, der bereits Zugriff auf eines der Geräte hat (er hat dann auch den Schlüssel).
- Der Verkehr ist signiert, aber **nicht verschlüsselt**. Im eigenen Heimnetz gedacht.
- Getestet nur mit Instanzen auf einem Rechner und einem Pi 2; zwei echte Geräte stehen noch aus.
