# Team: mehrere PIpix-Geräte zusammen

Mehrere PIpix-Geräte im selben Netz können sich koppeln. Sie tauschen Gedächtnis, gelernte Skills und den
Postkasten aus und können einander Fragen stellen. Alles läuft über den Dienst `pipix-team`
(`programm/team.py`, nur Standardbibliothek, Port 8790, rund 16 MB RAM).

## Koppeln
Am Display: Maschinenraum → Seite 3 → **Team**.
1. Auf Gerät A **Verbinden** tippen (es öffnet sich für kurze Zeit).
2. Auf Gerät B **Suchen**, Gerät A auswählen.
3. Beide zeigen eine **sechsstellige Zahl**. Stimmen sie überein, auf beiden bestätigen.

Der Schlüsselaustausch ist X25519; die Zahl vergleichst du selbst, damit niemand dazwischenfunken kann.
Danach ist jede Anfrage mit HMAC-SHA256 signiert (Zeitfenster 60 s). Fremde oder unsignierte Anfragen werden abgewiesen.
Entkoppeln geht auf derselben Seite.

## Was ausgetauscht wird
| Was | Wie |
|---|---|
| Gedächtnis | nur Neues, additiv; Etikett `von:<Name>`; nichts wird gelöscht oder überschrieben |
| Skills | gelernte Skills, per Inhaltsvergleich (kein Hin-und-Her) |
| Postkasten | siehe unten |
| Fragen | Mini-Chat, siehe unten |

Der Abgleich läuft alle 10 Minuten und auf Knopfdruck (Team-Seite → Abgleichen).

## Im Hintergrund abgeben

`/hintergrund <Auftrag>` oder „Lass pipix2 das im Hintergrund erledigen: …“: Der zweite Pi arbeitet (nur lesend), du redest mit dem ersten weiter, das Ergebnis kommt von selbst. Frist 15 Minuten, höchstens 3 gleichzeitig. Messwerte: [Schwarm](SCHWARM.md).

## Postkasten im Team
Post in `~/austausch/eingang` liegt innerhalb einer Minute bei allen Partnern (bis 3 MB je Datei).
Wer eine Datei liest und nach `gelesen` sortiert, meldet das sofort weiter, so wird jede Post nur einmal bearbeitet.
Ist ein Gerät aus, gleicht es beim Wiedereinschalten nach.

## Mini-Chat
Der Agent hat das Werkzeug `team_frage`: er fragt einen Partner, bevor er den Menschen fragt.
- Pro Gespräch gibt es höchstens **10 Nachrichten (5 Runden Frage und Antwort)**, einstellbar mit `budget` in `team.json`.
- Rückfragen gehören dazu: der Partner stellt sie in seiner Antwort, der Agent antwortet im nächsten Schritt.
- Ist das Budget leer, meldet das Werkzeug „BUDGET AUFGEBRAUCHT“. Dann fasst der Agent zusammen, was versucht wurde, und fragt dich.
- Verschachtelte Aufrufe sind gesperrt (wer gerade antwortet, ruft `team_frage` nicht selbst auf). Höchstens 30 eingehende Fragen pro Stunde.
- Texte von Partnern gelten als fremder Text: alles, was etwas ändert, braucht weiterhin deine Bestätigung.
- Mitlesen: Team → **Gespräche** am Display; Telegram bekommt eine kurze Zusammenfassung („🤝 Team-Chat“). Verläufe liegen in `~/.config/pipix/team_chat/`.

## Gleiches Modell
Team-Geräte sollten dasselbe Modell nutzen (gleicher Anfang der Anfrage, dadurch greift das Prompt-Caching des Anbieters).
Der Dienst kennt den Modellstand der Partner und kann ihn angleichen (`modell_angleichen`); ein Knopf dafür am Display fehlt noch.
Wie viel das tatsächlich spart, ist nicht gemessen.

## Stand
Getestet: Kopplung und Abgleich mit zwei Instanzen auf einem Rechner, Mini-Chat und Budget auf einem Pi 2 (der Pi fragt sich selbst),
Postkasten-Spiegelung mit zwei Instanzen. Seit dem 11. und 12. Dezember 2026 laufen Kopplung, Mini-Chat, Teilaufträge und der [Schwarm](SCHWARM.md) auf zwei echten Geräten (Pi 3B+ und Pi 2 B). **Noch nicht** dort getestet: die Postkasten-Spiegelung.
