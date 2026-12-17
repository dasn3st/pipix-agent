# Plugins: GitHub, Gmail, Drive, Tabellen

Alle Befehle auf dem Pi ausführen. Passwörter und Schlüssel tippst du selbst ein.

## GitHub

1. github.com → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate.
2. Nur die Repos auswählen, die PIpix sehen soll. Rechte: Contents *read*, Pull requests *read*, Issues *read* (oder *read and write*), Metadata *read*.
3. `python3 ~/pipix/github_mcp.py anmelden`

## Google (Gmail, Drive, Tabellen)

1. console.cloud.google.com → neues Projekt.
2. APIs aktivieren: **Gmail API**, **Google Drive API**, **Google Sheets API**.
3. Google Auth Platform einrichten (Zielgruppe *Extern*) und danach **veröffentlichen** (*In Produktion*). Im Status *Test* läuft der Zugang nach 7 Tagen ab.
4. Clients → Client erstellen → Typ **Desktop-App** → JSON herunterladen und auf den Pi kopieren.
5. `python3 ~/pipix/google_mcp.py anmelden /pfad/zur/client_secret.json` (Frage „nur LESEN?“ mit `n` beantworten, sonst kann PIpix keine Tabellen anlegen und nichts hochladen; Gmail wird nur auf Wunsch mit angebunden)
6. Die angezeigte Adresse im Browser öffnen, erlauben (die Warnung „nicht verifiziert“ betrifft deine eigene App), die Adresse der Fehlerseite zurückkopieren.

## Bedienen

In `pipix`: `/plugins` zeigt alle, `/plugins gmail` schaltet um. Dann einfach fragen: „Was ist neu in meinen Mails?“, „Welche Issues sind in besitzer/repo offen?“

## Tabellen und Markdown-Austausch

- „Leg die Ergebnisse als Tabelle an“: neue Google-Tabelle mit Überschriften und allen Zeilen in einem Schritt.
- „Lade <Datei> nach Drive“: Markdown, Text, CSV oder HTML aus `~/projekte`, `~/austausch` oder den Berichten in den Drive-Ordner **PIpix**. Gleicher Name wird aktualisiert.
- „Hol die Datei X aus Drive“: landet in `~/austausch/drive`, es wird nichts überschrieben.
- Andere Rechner: Ordner **PIpix** mit „Google Drive für Desktop“ (Mac, Windows) synchronisieren, unter Linux z. B. mit `rclone`.

## Sicherheit

- Voreinstellung ist **nur lesen**.
- Senden, Anlegen, Anhängen und Kommentieren fragt **immer**, auch im Automodus, und zeigt den vollen Inhalt.
- Nach dem Lesen von Mails, Dateien oder GitHub sind in diesem Auftrag Web-Werkzeuge gesperrt, damit untergeschobene Anweisungen nichts hinaustragen können. Neue Frage, neuer Auftrag.
- Gelesene Inhalte gehen an dein Sprachmodell.
- Abmelden: `python3 ~/pipix/google_mcp.py abmelden` bzw. `github_mcp.py abmelden`.
