# Bedienung

## Telegram
Einfach schreiben oder eine Sprachnachricht schicken. Befehle:

| Befehl | Wirkung |
|---|---|
| `/hilfe` | Übersicht |
| `/status` | Zustand des Geräts |
| `/puls` | letzter Kontrollgang |
| `/skills` | gelernte Skills |
| `/memos` | gespeicherte Memos |
| `/dienste`, `/wlan` | Dienste und WLAN |
| `/foto` | Bildschirmfoto des Displays |
| `/kompakt` | Gespräch zusammenfassen |
| `/auto an\|aus` | seltener nachfragen (Standard: aus) |
| `/team an\|aus` | Haupt-Pi darf lesende Teilaufträge an den Partner-Pi abgeben (Standard: an) |
| `/sprache an\|aus` | Meldungen zwischendurch (Wächter, Puls, Nachrichten) zusätzlich über den Echo vorlesen, 7 bis 23 Uhr (Standard: aus) |
| `/stopp` | Aufgabe abbrechen |

**Automodus:** PIpix führt Befehle dann selbst aus. Er fragt trotzdem beim Löschen, Neustarten,
bei System- und PIpix-Dateien, nach dem Lesen fremder Webseiten oder Videos und ab dem neunten Befehl.

Eingaben aus Terminal oder Echo werden lautlos in den Chat gespiegelt.

## Terminal
Per SSH anmelden, dann `pipix`. Ein `/` öffnet das Menü mit Befehlen und Skills: `↑` `↓` wählen, `Enter` nehmen, `Tab` ergänzen, `Esc` schließen. Skills startest du mit `/skillname dein Auftrag`. Neue Modell-Anbieter holst du mit `/anbieter neu` dazu (der API-Schlüssel wird verdeckt eingegeben). Die SSH-Adresse steht auf dem Display unter **Maschinenraum → SSH**.
`Shift+Tab` wechselt zwischen normal, Automodus und Planmodus. `pipix "frage"` stellt eine Einzelfrage.

**Mehrere Geräte, ein Wort pro Gerät.** Trag auf deinem Rechner in `~/.ssh/config` für jeden Pi einen Kurznamen ein:
```
Host pipix
  HostName 192.168.1.20        # Adresse des Pi (steht auf dem Display unter Maschinenraum → SSH)
  User kali
  ControlMaster auto           # Passwort nur beim ersten Fenster, danach 8 Stunden ohne
  ControlPath ~/.ssh/cm-%C
  ControlPersist 8h
```
Dann öffnet `ssh -t pipix pipix` das Terminal-Programm auf diesem Pi (der erste Name ist der Pi, der zweite das Programm). Für den zweiten Pi
einen zweiten `Host`-Block, zum Beispiel `pipix2`.

| Befehl | Wirkung |
|---|---|
| `/modus`, `/auto`, `/plan` | Arbeitsweise |
| `/hintergrund <Auftrag>` | Der zweite Pi erledigt den Auftrag, du redest weiter; das Ergebnis kommt von selbst. Geht auch als Satz: „Lass pipix2 das im Hintergrund erledigen: …“ |
| `/modell`, `/stufe`, `/sub` | Modell, Denkstufe (niedrig bis max), Subagenten |
| `/kontext`, `/kompakt`, `/neu` | Gespräch verwalten |
| `/verlauf [n]` | gemeinsames Gespräch aus allen Quellen |
| `/skill`, `/gelernt` | Skills ansehen, installieren, Gelerntes |
| `/mcp` | MCP-Server verwalten |
| `/anbieter` | Modellanbieter |
| `/puls` | Kontrollgang: jetzt, Takt, Ruhezeit, Checkliste |
| `/status`, `/log`, `/token` | Zustand und Verbrauch |
| `/berichte`, `/befunde`, `/ziele` | Ergebnisse und bekannte Geräte |
| `/plaene` | zeitgesteuerte Aufträge |
| `/telegram an\|aus` | Antworten auch ans Handy |

## Browser

Am Handy oder Laptop im selben WLAN: `http://<Adresse-des-Pi>:8793`. Adresse und QR-Code stehen am Display unter
Maschinenraum → Seite 4 → „Web-Seite (QR)“. Vorher einmal am Pi ein Passwort setzen:

```sh
python3 ~/pipix/web_ui.py --passwort
```

| Bereich | Inhalt |
|---|---|
| Chat | Schreiben, Dateien anhängen (Text, PDF, Bilder bis 5 MB), Spracheingabe, anklickbare Links; eigene Nachrichten rosa, Agententext ohne Sprechblase |
| Kopfzeile | Geräte-Anzeige, ganz rechts das rote Stopp-Symbol; der Griff „Board“ auf der Trennlinie darunter klappt das Board auf |
| Unten links | „Maschinenraum“, daneben das Display-Symbol (Bildschirm) und Live-Symbol (Pulslinie); öffnen als Fenster darüber und bleiben beim Scrollen der Projektliste sichtbar |
| Live | Welche Subagenten auf welchem Pi gerade arbeiten |
| Board | Canvas für freie Mindmaps; im Reiter „Aufträge“ bleibt das bisherige Kanban-Board erreichbar |
| Ergebnisse | Alle Berichte durchsuchen, filtern, sortieren und direkt daneben lesen |
| Maschinenraum | Zweiter Pi, Subagenten, Stärke, Modell, Telegram, neuer Chat, Systemwerte, Befehlsprotokoll, Dienste, Wecker, Pläne, Memos, Skills, Neustart |
| Plugins | Plugin-Katalog mit Logos und ehrlichem Status. Gmail, Google Drive, Google Sheets und GitHub haben bereits PIpix-Anbindungen; Slack, Netlify, Supabase, Cloudflare, Notion, Jira/Confluence und Microsoft 365 sind als nächste Plugins vorgemerkt. Der Katalog verbindet keine Konten. |

Die Trennung zwischen Chat und rechtem Bereich lässt sich ziehen. Für das Mikrofon verlangt der Browser
Verschlüsselung: `https://<Adresse-des-Pi>:8794` öffnen und die Warnung zum selbst erzeugten Zertifikat einmal
bestätigen. Die Abschrift macht Deepgram (eigener Schlüssel nötig).

Zugriff haben nur Geräte im Heimnetz oder über Tailscale (dort auf beiden Seiten installiert), immer mit Passwort.

Grenzen: keine Portfreigabe ins Internet einrichten. Befehle mit `/`, das Bestätigen riskanter Befehle,
Terminal und Pentest-Werkzeuge gibt es im Browser bewusst nicht. Über `http` geht das Passwort unverschlüsselt
durchs eigene WLAN, über `https` nicht.

Unter „Modelle & Schlüssel“ lassen sich weitere Anbieter anbinden (OpenRouter, OpenAI, Anthropic, Gemini, Groq,
DeepSeek, Mistral oder ein eigener Server im OpenAI-Format). Jeder wird vor dem Speichern getestet, als Ersatz oder
als Hauptmodell. Schlüssel nimmt die Seite nur über die https-Adresse an und zeigt sie nie wieder an.

## Den Browser auf dem Pi selbst bedienen

In der Weboberfläche rechts oben bei „Ergebnisse“ auf **🌐 Browser** tippen und das Web-Passwort eingeben (nur über https). Du siehst den Chromium des Pi, klickst ins Bild, tippst und rollst mit Mausrad oder Finger. Jeder Schritt braucht auf dem Pi einen Moment.

- Anmeldungen bleiben in einem eigenen Profil auf dem Pi (`~/.config/pipix/browser-profil`). Beim Anmelden „angemeldet bleiben“ anhaken.
- PIpix benutzt diese Anmeldungen nur, wenn du den Schalter **„PIpix darf meine Anmeldungen benutzen“** setzt. Er steht zuerst auf aus. Auch dann fragt PIpix vor Kaufen, Senden oder Löschen, aber nicht vor jedem Klick.
- **Alle Anmeldungen löschen** leert das Profil.
- Das Profil ist nicht stark verschlüsselt: Wer die SD-Karte hat, kommt an die Anmeldungen.
- Nur öffentliche Adressen, nichts aus dem Heimnetz. Manche Seiten (etwa Google) lehnen die Anmeldung in einem ferngesteuerten Browser ab.

## Der Desktop im Browser (Notfallzugriff)

Bei „Ergebnisse“ auf **🖥 Desktop** tippen, Web-Passwort eingeben (nur über https). Es startet ein eigener XFCE-Bildschirm auf dem Pi; der kleine Bildschirm am Gerät bleibt, wie er ist. Getippt wird mit deiner Tastatur, am Handy über den Knopf **Tastatur**.

- Einmal nötig: `sudo apt install --no-install-recommends novnc`. Außerdem braucht es XFCE und TightVNC (bei Kali meist schon da).
- **Beenden** schließt ihn sofort. Ohne Zuschauer beendet er sich nach gut zwei Minuten selbst.
- Der VNC-Server hört nur auf dem Pi selbst, mit Zufallspasswort je Start. Von außen geht es nur durch die angemeldete Weboberfläche.
- Er braucht spürbar Speicher, und jeder Klick dauert auf dem Pi etwas. Für Befehle ist das Terminal unter dem Chat schneller.

## Gedächtnis-Universum

Bei „Ergebnisse“ im Ansichtsmenü **Universum** wählen: Notizen, deine Fragen, Aufgaben, Memos, Recherchen und Kurier als Sternenkarte. Antippen zeigt den Eintrag, die Suche filtert, „Liste“ schaltet zurück. Die persönlichen Auszüge gibt es nur angemeldet und über https. Gezeichnet wird in deinem Browser, nicht auf dem Pi.

## Browser-Steuerung

- Im Chat sagen, was er auf einer Seite tun soll („Geh auf …, such nach …, filtere nach …“). Zum reinen Lesen nimmt er weiter die sparsamen Werkzeuge.
- Bei Kaufen, Bezahlen, Senden, Anmelden, Löschen, Abonnieren, Zustimmen kommt erst eine Rückfrage mit dem, was mitgeschickt würde.
- Grenzen: keine Anmeldungen (Wegwerf-Profil, keine Passwörter), keine Datei-Uploads, keine CAPTCHAs. Auf dem Pi 3B+ dauert eine größere Seite rund 30 Sekunden. Nach 10 Minuten Ruhe schließt der Browser.
- Die Erkennung heikler Knöpfe geht nach Beschriftung und Formular. Ein Knopf mit nichtssagendem Namen auf einer fremden Seite kann durchrutschen: nichts darauf loslassen, wo ein Fehlklick teuer wäre.

**Modell je Pi:** Maschinenraum → „Schnell“: Ist ein zweiter Pi gekoppelt, hat jeder seine eigene Modell-Auswahl. Gleiches Modell auf beiden nutzt den gemeinsamen Cache, verschiedene Modelle sparen ihn nicht.

**Ergebnisse:** Ansicht rechts oben wählbar: Liste, Kacheln oder große Kacheln mit Vorschau. Farbstreifen nach Alter (heute violett, gestern rosa, letzte 7 Tage blau, älter grau). Schildchen „Neu“ und „Aktualisiert“, bis du den Bericht geöffnet hast; ältere Fassungen desselben Themas sind blass. Unter „Unfertig“ stehen Aufträge, die abgebrochen sind, mit den Knöpfen „Fertigstellen“ und „Verwerfen“.

**Terminal:** Unter dem Chat „⌨ Terminal“. Den Strich dazwischen kannst du ziehen (Doppelklick: wieder halbe-halbe). Oben der Chat, unten eine echte Shell auf dem Pi; beim zweiten Pi wird `ssh` geöffnet und du tippst dort dein Passwort. Mit „Mein Rechner (ssh)“ bekommst du das Terminal deines eigenen Rechners samt seinen Werkzeugen (dort muss der SSH-Zugang an sein, auf dem Mac: „Entfernte Anmeldung“). Nur über die https-Adresse (oder Tailscale), das Web-Passwort wird jedes Mal neu verlangt, ohne Eingabe schließt es nach 30 Minuten.

**Zweiter Pi:** Er kann mitsurfen („lass pipix2 nebenbei auf … nachsehen“), aber nur ansehen, suchen und filtern. Auf einem Pi 2 geht das, ist aber langsamer; am besten wenige Seiten.

**Zuschauen:** Sobald PIpix im Browser ist, blinkt unten links das Live-Symbol (Pulslinie). Im Live-Fenster siehst du dann, welche Seite er gerade offen hat (nur ansehen, nicht mitklicken). Nach dem Ende bleibt das letzte Bild drei Minuten stehen.

## Display ansehen

Display-Symbol (Bildschirm) unten links neben „Maschinenraum“ in der Weboberfläche. Ist ein zweiter Pi gekoppelt, stehen beide Bildschirme nebeneinander (beide brauchen denselben Programmstand). Solange das Fenster offen ist, bleibt der Bildschirmschoner am Pi aus.

## Ideen als Mindmap (Canvas)

Oben „Board“ aufklappen. Der Reiter **Canvas** ist eine freie Zeichenfläche; **Aufträge** zeigt das bisherige Board.

- **Freie Notizfläche:** Eine Projektzuordnung ist optional. Du kannst das Board einfach für schnelle Gedanken und To-do-Blöcke verwenden. Das Checklisten-Symbol legt eine Liste mit abhakbaren Aufgaben an; im Kartentext wird dafür `- [ ] Aufgabe` bzw. `- [x] Erledigt` verwendet.
- **Notizen:** Doppelklick auf eine freie Stelle oder unten auf das Notiz-Symbol. Doppelklick auf die Karte zum Schreiben; `# Überschrift` ergibt eine Überschrift. Karten ziehen, an der Ecke vergrößern, rechts Farbe und Schriftgröße wählen.
- **Verbindungen:** Einen Punkt am Kartenrand auf eine andere Karte ziehen. Oder links „Karten verbinden“, dann Start und Ziel anklicken. Eine ausgewählte Verbindung lässt sich rechts beschriften und mit oder ohne Pfeil anzeigen.
- **Einfügen:** Text, Links und Bilder kopieren und auf der Fläche mit `⌘ V` / `Strg V` einfügen. Rechtsklick → „Einfügen“ geht ebenfalls; dafür kann der Browser eine Freigabe verlangen. Bilder können auch hineingezogen oder über das Bild-Symbol ausgewählt werden (PNG, JPEG, WebP).
- **Ordnen:** Mit Umschalt mehrere Karten auswählen oder einen Auswahlrahmen ziehen; anschließend gruppieren. Leertaste halten und ziehen verschiebt die Fläche, die Hand links geht auch. Zoom unten rechts, „Alles zeigen“ passt die Ansicht an. Rückgängig und Wiederholen sind links.
- **Mit KI anlegen:** In der unteren Zeile ist „KI“ voreingestellt. Neben „KI“ kannst du ein aktives Modell aus den Anbietern im Maschinenraum auswählen. Die Auswahl wird auf diesem PIpix gespeichert und bleibt für die nächsten Canvas-Sitzungen erhalten. Beschreibe deine Idee; das gewählte Modell gliedert sie in Haupt- und Unterthemen. Die Zeichenfläche setzt daraus eine geordnete Mindmap zusammen. Ein nicht lesbarer Entwurf wird einmal neu angefordert; vorhandene Karten bleiben bei einem Fehler erhalten. Wechselst du währenddessen zu einer anderen Mindmap, findest du das Ergebnis als eigene Mindmap in der Bibliothek. Das Chat-Modell wird dadurch nicht umgeschaltet. Ist kein aktives Modell konfiguriert, kannst du weiterhin den Direkt-Modus verwenden.
- **Direkt anlegen:** Über „KI“ auf „Direkt“ umschalten. Unten etwa `Erstelle zehn Karten: Recherche, Technik, Budget, Zeitplan, Display, Sprache, Browser, Notizen, Tests, Nächste Schritte in violett mit Schriftgröße 18`. Einfache Sätze können Anzahl, Beschriftungen, Farben, Schriftgröße und Verbindungen vorgeben. `Eine Mindmap zum Thema Urlaub mit Flüge, Hotel und Packliste` legt das Thema mit verbundenen Unterpunkten an. „Anlegen“ oder Enter übernimmt den Satz als einen rückgängig machbaren Schritt.
- **Diktieren:** Mikrofon neben der Satzzeile, sprechen, nochmals tippen. PIpix schreibt den Satz über die bestehende Spracherkennung ab; danach „Anlegen“. Dafür ist die HTTPS-Adresse und die eingerichtete Spracherkennung nötig.
- **Speichern:** Oben Namen und optional `#Projekt` eingeben; neue Projektnamen werden beim Übernehmen angelegt, ohne den Chat umzuschalten. Änderungen werden automatisch gespeichert. „Gespeichert“ bestätigt den Stand. Das Raster-Symbol oben links öffnet die Mindmap-Bibliothek.
- **Als Bild in einen Chat:** Das Kamera-Symbol „Board als Bild kopieren“ erfasst alle Karten, Verbindungen und Bilder, auch außerhalb des gerade sichtbaren Ausschnitts. Danach im gewünschten Projektchat `⌘ V` / `Strg V`: Das PNG hängt an der Nachricht; deinen Auftrag dazuschreiben und senden. Die Mindmap selbst braucht dazu kein `#Projekt`. Unter „…“ gibt es auch „Als PNG speichern“.
- **Mitnehmen:** Unter „…“ als `.canvas` exportieren oder als ZIP mit Bildern. `.canvas` lässt sich auch importieren; fremde Bilddateien bitte separat einfügen. Bei einem Konflikt mit einem anderen Fenster bleibt der Entwurf erhalten und kann exportiert oder als Kopie gespeichert werden.

Die Canvas-KI erstellt Vorschläge im Editor. Aus der Mindmap werden noch keine Agentenaufträge automatisch gestartet. Ein kopiertes Board-Bild kannst du mit deinem Auftrag an einen Projektchat schicken. Karten, Verbindungen und Beschriftungen werden als lesbare Daten gespeichert; die direkte Agenten-Anbindung folgt gesondert.

## Lernkurve, Zeigen, Bestätigen und nächtliche Ordnung

- **Lernkurve:** Das Diagramm-Symbol unten links öffnet ein Vollbild: Gedächtnis je Tag, geklappte und gescheiterte Aufträge, Werkzeuge, Berichtsqualität, gelernte Skills. Jedes Diagramm lässt sich als Tabelle zeigen. Der XP-Verlauf beginnt mit diesem Stand, ältere Werte gibt es nicht.
- **Zeigen:** Das Auge neben dem Textfeld gibt ein Fenster deines Rechners frei. Fragst du dann „Was siehst du?“, holt sich PIpix genau ein Bild und löscht es danach. Nochmal tippen beendet die Freigabe. Braucht die https-Adresse und einen Rechner-Browser.
- **Bestätigen:** Freigabefragen erscheinen im Web-Chat mit dem ganzen Befehl und den Knöpfen „Ausführen“ und „Nein“. Ein getipptes „ja“ oder „nein“ gilt auch, wenn genau eine Frage offen ist und kein fremder Text im Spiel war. Nach 15 Minuten verfällt die Frage.
- **Mindmaps vom Agenten:** „Leg mir eine Mindmap an“ genügt; er kann sie auch ändern und löschen. Ältere Stände bleiben erhalten, Gelöschtes liegt im Papierkorb und kommt auf Zuruf zurück. `.canvas`-Dateien in Projektordnern erscheinen nach höchstens einer Minute im Board.
- **Ergebnisse:** Neben Berichten stehen dort auch Mindmaps und Dateien aus den Projekten. Programmcode und Lerndaten bleiben draußen.
- **Nächtliche Ordnung:** Um 3 Uhr bekommen neue Nachrichten feinere Hashtags, eindeutige Gespräche ohne Projekt wandern dorthin, dauerhafte Regeln kommen wörtlich in `wissen/absprachen.md`. Gelöscht oder umformuliert wird nichts, das Protokoll steht unter `#PIpix_Tagpflege`. `/tagpflege jetzt` startet sofort, `/tagpflege zurück` hebt den letzten Lauf auf.

## PIpix benutzt deinen Rechner

**Das Auge ist der Schalter:** Ist es im Web-Chat an, darf PIpix den Bildschirm ansehen, klicken, tippen und scrollen. Ist es aus, darf er nichts. Auf dem Rechner (Linux mit Wayland, z. B. Hyprland) braucht es einmalig `grim`, `wtype` und `ydotool` (unter Arch: `sudo pacman -S grim wtype ydotool`, dann `systemctl --user enable --now ydotool`) und das Skript unten mit `--dauerhaft`. Jede Aktion zeigt dort kurz eine Meldung. `sh laptop-zugang.sh --aus` schaltet den Hintergrund-Zugang ab.


Auf dem Rechner (Linux oder Mac): `curl -o laptop-zugang.sh http://ADRESSE-DES-PI:8793/laptop-zugang.sh`, dann `sh laptop-zugang.sh kali@ADRESSE-DES-PI`. Beim ersten Mal entsteht ein Schlüssel, den du einmal auf dem Pi freischaltest (`python3 ~/pipix/zugang.py --erlauben '…'`). Dieser Schlüssel darf nur den Tunnel aufbauen, sonst nichts. Danach öffnet jeder Start ein eigenes Chrome-Fenster mit eigenem Profil, und PIpix bedient es („mach das auf meinem Rechner“). Kaufen, Senden und Anmelden fragt er wie gewohnt nach. Strg-C nimmt den Zugang weg; `zugang.py --entziehen` sperrt den Schlüssel.

## Von Chrome aufs Board

Im Fenster der Erweiterung oben wählen: gleich bearbeiten, nur merken, oder nur Postkasten. Damit das ohne offene SSH-Verbindung geht, kann in der `config.json` des Mac-Helfers `"schluessel": "~/.ssh/<dein Schlüssel>"` stehen.

## Kalender

- Im Chat: „Was steht diese Woche an?“, „Trag morgen 9 Uhr Werkstatt ein“. `/termine` (oder `/termine 30`) listet ohne Modellaufruf.
- Im Browser: Maschinenraum → Kalender: eintragen, löschen, Erinnerung wählen.
- Fremde Kalender dazuholen (nur lesen), über die **https**-Seite: Maschinenraum → Kalender → Name und iCal-Adresse einfügen.
  - Google: calendar.google.com → Einstellungen → links der Kalender → „Privatadresse im iCal-Format“.
  - iCloud: Kalender-App → Kalender teilen → „Öffentlicher Kalender“ → Link kopieren (dann kann jeder mit dem Link lesen).
  - Outlook: Einstellungen → Kalender → Freigegebene Kalender → Veröffentlichen → ICS-Link.
- Die Adresse ist so geheim wie ein Passwort. Sie liegt mit Rechten 600 in `~/.config/pipix/kalender-quellen.json` und wird nie wieder angezeigt.

## Vorlesen

- Browser: Lautsprecher-Knopf neben dem Mikrofon. Liest neue Antworten mit der Stimme des Geräts, solange die Seite offen ist.
- Telegram: `/vorlesen an` / `/vorlesen aus`, auch im Maschinenraum unter „Schnell“. Lange Antworten werden nach 1500 Zeichen abgeschnitten.

## Aktualisieren und sichern
| Befehl | Was passiert |
|---|---|
| `pipix update --pruefen` | nachsehen, ob es etwas Neues gibt |
| `pipix update` | holen, sichern, einspielen, Dienste neu starten; fällt einer um, kommt der alte Stand zurück |
| `pipix update --zurueck` | das letzte Update zurücknehmen |
| `pipix update --sichern` | Gedächtnis, Skills, Einstellungen und Schlüssel in eine Datei unter `~/.pipix-backups` |
| `pipix update --daten-zurueck DATEI` | diese Datei zurückspielen (der Stand davor wird zuerst gesichert) |

Dasselbe gibt es im Browser unter Maschinenraum → „Update & Sicherung“. Aktualisiert wird nur, wenn du es anstößt.
Die Sicherung enthält deine Schlüssel und liegt auf derselben SD-Karte: für den Ernstfall auf einen anderen Rechner kopieren.
Ändern sich Systempakete oder Dienste, sagt das Update dazu, dass `install.sh` noch einmal laufen soll.

## Zugang absichern
Nach der Einrichtung zwei Dinge tun: Die Passwörter aus dem Kartenabbild ändern (`passwd`), und SSH auf Schlüssel
umstellen. Erst den eigenen Schlüssel hinterlegen und in einem zweiten Fenster prüfen (`ssh-copy-id benutzer@pi`), dann auf dem Pi:

```sh
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\n' | sudo tee /etc/ssh/sshd_config.d/00-nur-schluessel.conf
sudo sshd -t && sudo systemctl reload ssh
```

Zurück geht es, indem man die Datei löscht und SSH neu lädt. `ssh -t pipix pipix` funktioniert danach wie vorher.

## Abschottung

**Abschalten:** `{"an": false}` in `~/.config/pipix/abschottung.json`, dann `sudo systemctl restart pipix-telegram pipix-web`. Danach laufen Projektbefehle direkt auf dem System, mit Netz und überall beschreibbar, und können auch Schlüssel lesen. `sudo`, erkennbar Gefährliches und alles nach fremdem Text (Webseite, Mail, Datei) fragt weiter per Knopf. Geplante Aufgaben, Puls und der Partner-Pi bleiben im Projektordner eingesperrt.

Befehle, die PIpix ohne deine Bestätigung ausführt, laufen in einer Abschottung (`bubblewrap`):

| Art | Darf |
|---|---|
| Nur lesend | Nichts ändern, keine Schlüssel oder Passwörter lesen |
| Nur lesend mit `sudo` | Nur einzelne Nachseh-Werkzeuge wie `arp-scan` oder `dmesg`, ohne Ketten und ohne Pipes, keine Dienste steuern |
| Automodus | Nur im eigenen Ordner schreiben; Programm, Einstellungen und Autostart bleiben fest; `sudo` fragt immer |

Befehle, die du bestätigst, laufen wie bisher. Alle stehen im Maschinenraum unter „Befehlsprotokoll“.
Grenzen: das Netz bleibt offen, und was über D-Bus erreichbar ist, erreicht man auch von innen. Ausschalten lässt
es sich nur am Gerät (`~/.config/pipix/abschottung.json` mit `{"an": false}`).

## Display
Der Avatar zeigt die letzte Antwort. Der untere Block öffnet den **Maschinenraum** (4 Seiten) mit Sprache, Memos,
Wecker, WLAN, Diensten, Schaltern und der SSH-Seite.
- **Spitzname** (Seite 3): steht oben neben der Uhr, damit du mehrere Geräte auseinanderhältst.
- **Avatar-Farbe** (Seite 4): Farbbalken antippen oder ziehen, die Vorschau ändert sich sofort. „Standard“ bringt den Violett-Rosa-Verlauf zurück. So erkennst du mehrere Geräte auf einen Blick.
- **Touch kalibrieren** (Seite 4): vier Kreuze in den Ecken antippen, dann „OK“. Brauchst du, wenn der Finger daneben trifft; „Abbrechen“ lässt alles wie es war.
- **Team** (Seite 3): Geräte koppeln (**Verbinden** / **Suchen**), abgleichen, **Gespräche** der Agenten mitlesen, siehe [Team](TEAM.md). Hat ein Agent den Partner etwas gefragt, schickt er dir in Telegram eine kurze Zusammenfassung („🤝 Team-Chat“).
- **Einrichten (QR)**: öffnet die Einrichtungsseite erneut. Die Einrichtung schließt sich von selbst, sobald alles eingetragen ist; das Kreuz legt sie 15 Minuten weg.

**Maschinenraum auf einen Blick**
| Seite | Inhalt |
|---|---|
| 1 Schnellzugriff | Sprechen, Memo, Memos heute, Wecker, WLAN, Bluetooth, Terminal, Dateien, Skills, Modelle |
| 2 System | Dienste, System, Pentest, Befunde, Bericht, Neustart, Aus, Telegram an/aus, Tag/Nacht, Denkstufe |
| 3 Schalter | VPN, Spitzname, Subagenten, Kontext, Pläne, Team, Einrichten (QR), Fernbedienung, Vault, SSH |
| 4 Aussehen | Avatar-Farbe, Touch kalibrieren |

## Echo Dot
Ansprechen wie gewohnt. Benötigt einen Echo Dot mit ESPHome-Firmware; das Umflashen ist nicht Teil
dieses Projekts.

## Neuer Chat ohne Wissensverlust

`/neu` oder `/clear` (CLI und Telegram) verdichtet das Gespräch erst zu einer Markdown-Übergabe. Der neue Chat kann darin nachschlagen. Im Vault liegt sie als Paar: eine gestaltete Seite (SEITEN) und die Markdown (MARKDOWN). Nach Wochenende werden die Übergaben einer Woche automatisch zu einem Wochenbündel gestaucht; die Originale bleiben im Archiv. `/uebergabe` zeigt die letzte, `/uebergabe woche` das letzte Bündel, `/neu leer` fängt ohne Übergabe an.

**Grundregel fürs Gedächtnis:** Markdown für den Agenten, HTML zum Lesen, immer als Paar im Vault. Wissen, Aufgaben und Memos werden dort automatisch nachgezogen (`gedaechtnis-*`).

## PIpix Kurier

Deine Zeitung zum Gedächtnis: Aufmacher, Zahlenkacheln, Bilanz-Ring, Wochenbalken, Fahrplan, Recherchen und Videos. Sie wird automatisch neu gedruckt, wenn sich etwas ändert, und liegt im Vault (`kurier.html` + `kurier.md`). `/kurier` in `pipix` zeigt den Link fürs Handy.

## Hermes Agent als Modell

Auf dem Hermes-Rechner: SSH-Server an, in `~/.hermes/.env` `API_SERVER_ENABLED=true` und `API_SERVER_KEY=…`, dann `hermes gateway`. Auf dem Pi: `sh ~/pipix/hermes-anbinden.sh`. Danach in `pipix` mit `/modell` den Namen `hermes-agent` wählen.

Zu wissen: Hermes arbeitet mit **seinen eigenen Werkzeugen auf seinem Rechner**, die Rückfragen von PIpix gelten dort nicht. Nur Getipptes (CLI, Telegram, Display) geht an Hermes; Sprache, Puls, Pläne und Hintergrundarbeit nutzen weiter das normale Modell.

## Dateien und Texte schicken

- **Telegram:** Datei ins Chatfenster ziehen oder anhängen (Text, PDF und Bilder werden gelesen, alles bis 5 MB liegt in `~/.config/pipix/eingang/`).
- **CLI:** Text einfach einfügen. Er bleibt eine Nachricht und erscheint als `⟦Text 1: 42 Zeilen⟧`; Frage dahinter schreiben, Enter.
- **Über mich:** Steht „über mich“ dabei (Überschrift, Dateiname oder dein Satz dazu), wird der Text dein Profil und begleitet jedes Gespräch. `/profil` zeigt es, `/profil weg` legt es ab.
- **Fotos:** einfach schicken, gern mit Frage dazu.
- **Zurück:** „Schick mir die Datei …“ und PIpix schickt sie dir in den Chat. Zugangsdaten und versteckte Dateien verschickt er nicht.

## Was du im Terminal siehst

Werkzeugschritte erscheinen als `⏺ Befehl …` mit eingerücktem Ergebnis, die Antwort läuft beim Entstehen mit und wird gesetzt (Tabellen, Listen, Code). Der Gedankengang läuft unten in der Statuszeile durch; `/denken an` zeigt ihn ausführlich. Esc bricht ab.

## Charakter

`~/.config/pipix/charakter.md` beschreibt, wer PIpix ist und wie er redet. `/charakter` zeigt sie; ändern mit einem Editor, gilt ab der nächsten Frage. Sie wird nie überschrieben.

## Grundausstattung

PIpix bringt vom ersten Start eine feste Arbeitsweise und fünf Start-Skills mit (Fehler lösen, Website erkunden, Inhalte verstehen, große Aufgaben planen, Texte schreiben). Geänderte oder gelöschte Skills bleiben so.

## Anzeige und Skills

Beim Arbeiten zeigt die Statuszeile ein Gesicht passend zur Tätigkeit. Die Denkstufe ist farbig gestaffelt, der Kontext wird ab 70 % orange und ab 80 % rot. Skills sind kurz; gelernt wird nur, was wiederkommt (Korrektur, überwundener Fehler, längerer Weg oder "merk dir, wie das geht"). In Herdr: in einer Pane `ssh -t <benutzer>@<pi-adresse> pipix`.

## Chrome-Erweiterung „PIpix Post"

Schickt Text und Screenshot der **ganzen Seite** (oben bis unten), nur eines davon oder den Link der offenen Seite nach `~/austausch/eingang`. Der Knopf „Alles: Text + Screenshot" erledigt beides mit einem Klick und legt Text, Bild und deine Notiz in einen Post. Bilder und Aufbau stehen im [README](../README.md#die-chrome-erweiterung-ein-klick-und-pipix-weiß-bescheid). Nach einem Update der Erweiterung in `chrome://extensions` „Neu laden" (sie braucht dafür die Berechtigung „debugger"). Auf dem Mac: `chrome/einrichten-mac.sh benutzer@pi-adresse`, dann in Chrome unter `chrome://extensions` den Entwicklermodus einschalten und den Ordner `~/PIpix-Chrome` als entpackte Erweiterung laden. Übertragen wird per SSH über die bestehende Verbindung (ControlPath `~/.ssh/cm-kali`); ohne Verbindung bleibt die Datei im Ordner `zum-Pi`.

Der Reiter „YouTube" der Erweiterung liest das Transkript unter einem Video (öffnet es selbst) und schickt es in den Postkasten oder kopiert es in die Zwischenablage.
Die Reiter „GitHub" (Steckbrief + README, mit fertiger Prüf-Aufgabe für PIpix) und „Chrome" (eingefügte KI-Gespräche zum Auswerten) ergänzen die Erweiterung.

## Postkasten

Das Werkzeug `post` zeigt nur neue Post aus `~/austausch/eingang` und sortiert Gelesenes nach `~/austausch/gelesen`.
Mit mehreren gekoppelten Geräten liegt die Post bei allen, siehe [Team](TEAM.md).

## Mehrere Nachrichten

Während PIpix arbeitet, schickt Enter eine weitere Nachricht hinterher; sie wird danach bearbeitet. Esc zieht alle wartenden zurück.

## Projekte
Sag PIpix: „Lege ein Projekt wetter an und bau darin …“. Er legt `~/projekte/wetter` an, schreibt und ändert dort Dateien und führt sie aus. Schreiben geht nur im Projektordner; Befehle laufen ohne Netz und ohne sudo, höchstens 120 Sekunden. „Öffne das Projekt wetter“ macht später dort weiter.

### Drei Spalten, Chats und Nachfragen
Links stehen „Allgemein“ und deine Projekte mit ihren Chats, in der Mitte redest du, rechts siehst du Ergebnisse, Universum, Browser und Desktop. Jedes Projekt hat eine `PROJEKT.md` (Ziel, Regeln, Stand, Verlauf) und einen Ordner `wissen/`. Ein Chat im Projekt kennt nur dieses Projekt. Vor größerer Arbeit außerhalb eines Projekts fragt PIpix, wohin sie gehört (0 = nur diese eine Sache). Per Telegram: `/projekt`, `/projekt Name`, `/projekt aus`.

Im Universum gibt es zwei Ebenen: „Gedächtnis“ (nach Art) und „Projekte“ (jedes Projekt eine Galaxie in seiner Farbe mit Chats, Berichten und Dateien; Klick unten auf den Namen zeigt nur dieses Projekt).

### Planen und Befehle
Im Chat `/` tippen: Es klappt eine Befehlsliste auf. `/planen` = PIpix fragt nur und führt nichts aus (Chatfeld bekommt einen violetten Rand), `/planen los` = er legt los, `/planen aus` = beenden.

### Hashtags und Post
`#Projekt` oder `#Chat` im Chat, in der Post-Notiz oder auf einer Board-Karte ordnet zu; nach `#` erscheint eine Auswahlliste (mit „Neues Projekt“). Post aus Chrome ohne erkennbares Projekt wartet im Board, Karten lassen sich bearbeiten.
Hashtag-Liste (auch in Telegram): `/projekte` oder „liste mir alle Projekte mit den Hashtags auf“.

### Projekte verwalten
Links an jeder Zeile `⋯`: umbenennen, Ziel & Regeln bearbeiten, löschen. Oder einfach sagen (Web, Telegram, Sprache): „Benenn das Projekt X um in Y“, „Trag beim Projekt X als Ziel ein …“, „Verschieb den Chat … nach X“, „Lösch das Projekt X“. Gelöscht wird erst nach „ja, löschen“; der Ordner landet in `~/projekte-papierkorb/`.

### Sortieren mit #
Im allgemeinen Chat (Web und Telegram) braucht jede Nachricht ein `#Projekt`, sonst gibt es nur einen Hinweis. `#Neu` am Anfang legt das Projekt an; die Nachricht bleibt in Allgemein mit Etikett sichtbar. `/hashtag Name` setzt ein Projekt fest, `/hashtag aus` löst es, `/hashtag pflicht aus` schaltet die Pflicht ab. Gesprochenes „Hashtag Name“ zählt. In einem Projekt, am Display, Echo und Terminal ist kein `#` nötig. An jeder Nachricht: `✎` bearbeiten, `#` nachsortieren.
Neue Nachrichten: An Projekt und Chat links blinkt eine Zahl, bis du sie gesehen hast (auch im Reiter-Titel).
Unterkategorien: `#Projekt_Thema` legt unter dem Projekt eine eigene Stufe an (`#Projekt_Thema_Detail` eine tiefer), nach dem Unterstrich klappt die Liste auf. „Neuer Chat“ plus `#Projekt` hängt den frischen Chat unter das Projekt; das `+` an der Projektzeile tut dasselbe.
`/neu` in einem Projekt verlangt einen Namen und öffnet damit einen frischen Unterchat (der alte bleibt). Ist ein Projekt offen, steht rechts der Block „Projektbeschreibung“ mit Beschreibung und Anweisungen (in `PROJEKT.md`); der Agent liest sie bei jeder Frage im Projekt mit.
Briefings tragen immer `#Briefing` (vom zweiten Pi `#Briefing_<Name>`), Netzteil- und andere Puls-Warnungen liegen unter `#PIpix_Warnungen`. Jede Nachricht zeigt ihre Uhrzeit.
