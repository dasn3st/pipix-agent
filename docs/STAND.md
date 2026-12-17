# Stand und Fahrplan

Stand: 17. Dezember 2026

## Mindmap-Werkzeug, Lernkurve, Zeigen, nächtliche Ordnung (17. Dezember 2026, auf dem Haupt-Pi eingespielt)

- Gesamte Testsuite grün, dazu 23 neue Prüfungen; diese liefen bis auf eine auch auf dem Pi. Mit echtem Modell geprüft: Mindmap anlegen und ändern (je rund 5 s), `sed -n` lesend.
- Nächtliche Ordnung an echten Daten: 160 Nachrichten; der erste Lauf wurde vollständig zurückgenommen, alle 771 Einträge danach unverändert.
- Lernkurve, Bestätigungskasten, Ergebnisse und „Zeigen“ im Browser mit Testserver angesehen. „Zeigen“ nur mit nachgestelltem Fensterbild, noch nicht mit echter Bildschirmfreigabe; Handy ungeprüft.
- Berichtsprüfung vor dem Versand und Fortsetzen abgebrochener Recherchen: nur in Tests, noch nicht mit echtem Auftrag.

## Canvas-Editor (13. Dezember 2026, auf dem Haupt-Pi eingespielt)

- Freie Mindmaps im aufklappbaren Board: Karten, Gruppen, beschriftete Pfeile, Farben, Schriftgröße, Bilder und Links, Zwischenablage, Zoom und Rückgängig/Wiederholen. Das bisherige Kanban bleibt unter „Aufträge“ erreichbar.
- Satzzeile mit dauerhaft gespeicherter Modellauswahl aus aktiven Maschinenraum-Anbietern; Ollama Cloud bietet Modelle aus dem lokalen Modellkatalog, andere Anbieter ihr konfiguriertes Modell; alternativ direkte Karten aus Anzahl und Liste; Mikrofon über die bestehende Spracherkennung. Live erfolgreich: 17 Karten mit 16 Verbindungen aus einem Satz; ein kleinerer Entwurf mit 10 Karten in rund 4 s. Unlesbare KI-Antworten werden einmal neu angefordert. Automatisches Speichern, Bibliothek, `#Projekt`-Zuordnung, `.canvas`-Import und Export mit Bildern als ZIP. Gleichzeitige Änderungen werden erkannt; der vorherige Speicherstand bleibt erhalten.
- Auch als freie Notizfläche ohne Projektzuordnung: Checklisten mit Häkchen, komplettes Board als PNG in die Zwischenablage, Bild per Einfügen als Chat-Anhang. Im Browser geprüft, Rechtsklick-Bildeinfügen von Marcel selbst bestätigt.
- Ohne zusätzliche Pakete und ohne laufende Canvas-Animation; DOM-Karten und SVG-Verbindungen. Auf dem Mac nachgemessen: 200 Karten + 400 Verbindungen in rund 20 ms gespeichert, rund 772 KiB zusätzlicher Python-Spitzenbedarf. Noch keine Messung auf dem Pi.
- Auf dem Haupt-Pi per `pipix update` eingespielt: beide Dienste aktiv, sechs Programmdateien stimmen bytegenau mit dem öffentlichen Commit `48a03ae` überein, Canvas im echten Browser geöffnet. Gesamte Testsuite grün, darunter 90 Canvas- und 51 KI-Prüfungen. Auch der Wechsel der Mindmap während einer laufenden KI-Antwort wurde im Browser geprüft: Das Ergebnis landet als eigene Mindmap in der Bibliothek. Mikrofon noch nicht live geprüft; direkte Agentenaufträge aus der Mindmap folgen später.

## Browser, Display, Board (13. Dezember 2026)

- `browser.py`: Chromium über `--remote-debugging-pipe`, Netzfilter gegen Heimnetz-Zugriffe, Rückfrage vor heiklen Schritten. `test_browser.py`: 19 Prüfungen auf Mac und Pi 3B+; Wikipedia in 28 s, 358 MB frei.
- Display-Ansicht in der Weboberfläche, Chrome-Post als Kanban-Karte.
- Noch offen: Browser-Steuerung an echten Shops erproben.
- Browser selbst bedienen (13.12.2026): lokal getestet (Klicken, Tippen, Handy, Profil bleibt, Schalter). Anmeldung an einer echten Seite noch nicht erprobt.
- Desktop im Browser (13.12.2026): auf dem Pi 3B+ getestet (Start in etwa 2 s nach Laden der Seite, Klicks und Tasten kommen an, beendet sich ohne Zuschauer). Handy noch ungetestet.
- Ansicht „Universum“ (13.12.2026): im Browser mit Beispieldaten geprüft (Suche, Bericht öffnen, zurück, Liste, Handybreite), auf dem Pi liefert der Datenzugriff in rund 1 s. Aussehen auf dem Gerät von Nutzer bestätigt.
- Web-Terminal (13.12.2026): im Probelauf über https getestet, auf dem Pi Shell und `ssh` zum zweiten Pi geprüft. Die Anmeldung zu `ssh` am eigenen Rechner ist noch nicht durchgespielt. Auf dem Handy ungetestet.

### Auf dem Raspberry Pi 2 B nachgemessen (13. Dezember 2026)

| | Pi 2 B | Pi 3B+ |
|---|---|---|
| Wikipedia-Artikel offen nach | 37 s | 28 s |
| Freier Speicher bei offenem Browser | rund 400 MB | 358 MB |
| Foto der Seite | 2 s | 5 s |

Einzelne Messung, der Pi 2 meldete dabei Unterspannung und Drosselung. Echter Lauf: Haupt-Pi delegiert, beide bedienen gleichzeitig je einen Browser (nie unter 418 MB frei auf dem Pi 2). Der Helfer darf nur nachsehen; Kaufen, Senden und Anmelden werden abgewiesen.

## Kalender und Vorlesen (13. Dezember 2026)

- `kalender.py`: eigene Termine mit Erinnerung per Telegram, abonnierte iCal-Kalender (nur lesend). Werkzeuge `kalender_termine/eintragen/loeschen`, `/termine`, Abschnitt im Maschinenraum. Getestet mit `test_kalender.py` (Wiederholungen, Ausnahmen, Zeitzonen, Abo).
- `vorlesen.py`: Antworten als Telegram-Sprachnachricht (`/vorlesen an`); im Browser Vorlese-Knopf.
- Noch offen: mit einem echten Google- oder iCloud-Kalender am Gerät prüfen, Vorlesen am Handy anhören.

## Installation in einer Zeile und Update (13. Dezember 2026)
Auf dem Pi 3B+ gemessen: Update eingespielt, Dienste neu gestartet, zurückgenommen, erneut eingespielt, Daten gesichert.
`holen.sh` lief dort als Probe mit echtem Download. **Ungetestet:** die eine Zeile auf einer frischen SD-Karte, die
automatische Rücknahme mit einem wirklich abstürzenden Dienst (nur an der Attrappe), Daten zurückspielen am Gerät.

## Landingpage und Zugang (13. Dezember 2026)
Board klappt über einen Griff unter der Kopfzeile auf, Schwarm-Schalter stecken im Maschinenraum. Die Landingpage hat
einen eigenen Bereich zur Weboberfläche (live, am PC und in Handygröße geprüft, Bilder mit Beispieldaten). SSH auf dem
Haupt-Pi nimmt nur noch Schlüssel an (getestet). **Offen:** Tailscale ist installiert, aber nicht angemeldet; keine Firewall.

## Abschottung (13. Dezember 2026)
Auf dem Pi 3B+ eingespielt. Gemessen am Gerät: System und Autostart schreibgeschützt, Schlüssel, SSH-Ordner und
WLAN-Passwörter nicht lesbar, Ausbruch über `systemd-run` und fremde Prozesse abgewiesen; Status, Temperatur,
Netz, Journal und `arp-scan` laufen weiter. **Offen:** Automodus mit echten Alltagsaufträgen, Pi 2.

## Weboberfläche (13. Dezember 2026)
Auf dem Pi 3B+ eingespielt und geprüft: Seite erreichbar über http (8793) und https (8794), Anhang aus dem Browser
wurde vom Agenten gelesen und richtig beantwortet, Maschinenraum liefert die echten Werte. Oberfläche (Filter,
Anhang, Trennung ziehen, Bericht im selben Fenster, Mikrofon mit Testsignal) in Chrome am PC und in Handygröße geprüft.
Board: eine echte Karte lief vom Start bis zum Ergebnis durch. **Ungetestet:** neue Anbieter mit echtem Schlüssel,
WLAN-, VPN- und Farbwechsel aus dem Browser.
**Noch offen:** Spracheingabe mit echter Stimme (eine Probe mit künstlicher Stimme wurde falsch abgeschrieben),
iPhone/Safari, die Knöpfe Neustart/Ausschalten am echten Gerät.

## Keine Abbrüche mehr und Arbeitsteilung (12. Dezember 2026)
- Sprachfragen haben keine Grenze von 4 Schritten mehr; Zeitplan-Läufe erben sie nicht mehr.
- Die letzte Runde läuft ohne Werkzeuge und liefert ein Ergebnis statt „sag weiter“.
- Dauert eine Sprachfrage länger als der Echo wartet, wird die Antwort nachgereicht (Code und Tests, am Echo noch nicht gehört).
- Recherchen mit mehreren Themen teilen sich beide Geräte; fällt das zweite aus, macht das erste alles selbst. Am echten Paar getestet.

## Netzwerkkabel zwischen zwei Geräten (12. Dezember 2026)
Ein normales Kabel direkt von Pi zu Pi. Haupt-Pi fest auf `10.55.0.1` und gibt sein Internet weiter (`ipv4.method shared`), der zweite fest auf `10.55.0.2` mit dem Kabel als Ersatzweg ins Internet. Das Team nimmt das Kabel (Feld `kabel` in `team.json`) und fällt ohne Kabel aufs WLAN zurück. Getestet: Frage und Abgleich über das Kabel, abgeschalteter Anschluss, wieder angeschaltet. Noch nicht getestet: Neustart beider Geräte.

Unter Kali verwaltet `ifupdown` den Anschluss: erst `/etc/network/interfaces.d/eth0` wegsichern und NetworkManager neu starten, dann
```
# Haupt-Pi
sudo nmcli con add type ethernet ifname eth0 con-name pipix-kabel ipv4.method shared ipv4.addresses 10.55.0.1/24
# zweiter Pi
sudo nmcli con add type ethernet ifname eth0 con-name pipix-kabel ipv4.method manual ipv4.addresses 10.55.0.2/24 ipv4.gateway 10.55.0.1 ipv4.dns 10.55.0.1 ipv4.route-metric 700
```

## Läuft (auf Raspberry Pi 3B+ und, teils, Pi 2 B; Kali)
- Telegram, Terminal, Display, Echo Dot mit gemeinsamem Gespräch
- Anbieter-Kette mit Ersatz
- Lernschleife mit Skills: einmal im Betrieb beobachtet, wie ein Skill geladen und danach verbessert wurde
- MCP-Client: mit eigenem Testserver geprüft, noch kein fremder Server im Einsatz
- Puls, Terminal-Oberfläche, SSH-Seite
- WLAN-Wächter: stößt die Verbindung an, wenn kein Netz da ist (läuft, Ausfall noch nicht erprobt)
- Internes WLAN des Pi 3B+ unter Kali: fehlte nur das Paket `firmware-brcm80211`
- Einrichtung über das Handy mit drei Schlüsseln (auf dem Pi 2 durchgespielt, mit eigenen Schlüsseln)
- Display: Spitzname, Avatar-Farbe, Touch kalibrieren per Knopf, Team-Seiten (am Pi 2 getestet)
- Team: Kopplung und Abgleich mit zwei Instanzen auf einem Rechner getestet, Mini-Chat und Budget am Pi 2, Postkasten-Spiegelung mit zwei Instanzen

## Installationstest auf einem Raspberry Pi 2 (10. Dezember 2026)
Frische Kali-Installation (32-Bit), PIpix per `install.sh --desktop`, Display 320×480 per SPI. Beobachtet:
- Der Pi 2 hat kein WLAN. Ein USB-Stick mit RTL8188ETV (`rtl8xxxu`) lief nach dem Verbinden einwandfrei und startet beim Hochfahren mit.
- Tastaturlayout, Sprache und Zeitzone mussten von Hand auf Deutsch gestellt werden.
- PIpix-Dienste zusammen: rund 116 MB RAM, davon der Team-Dienst 16 MB.
- Unterspannung (`throttled=0x50005`), das Netzteil war zu schwach.
- Chromium und Firefox zeichnen auf dem `fbdev`-Bildschirm nicht richtig (grünes Fenster, Absturz); für PIpix unwichtig, weil die Agenten selbst recherchieren.
- Die Einrichtungsseite war zu lang und hatte Fehler (Formatierungsfehler, Deepgram-Schlüssel ging verloren, Modellwahl, Chat-ID-Feld). Das ist behoben: drei Schlüssel, Prüfung beim Speichern, Statusliste am Ende.
- Der Einrichtungsbildschirm blieb stehen und hatte kein Schließen-Kreuz. Er verschwindet jetzt von selbst, und es gibt ein Kreuz.
- Ohne Schlüssel stürzte der Dienst in einer Schleife ab; er wartet jetzt auf die Einrichtung.
- Display-Einrichtung: Auf dem Pi 2 gibt es das Overlay `tft35a` nicht (dort `piscreen`), und das SPI-Display ist `fb1` statt `fb0`. Das Skript erkennt beides jetzt selbst, `--pruefen` am echten Gerät grün. Details: [Display einrichten](../display/DISPLAY.md).
- Touch auf dem Pi 2 mit dem Button im Maschinenraum kalibriert, funktioniert gut. Resistiver Touch: am äußersten Rand ungenauer.
- Neu aus dem Test: Spitzname, Avatar-Farbe, Team (siehe [Team](TEAM.md)).

## Schwarm auf zwei Geräten (12. Dezember 2026)
Der Haupt-Pi teilt viele Teilfragen mit dem zweiten Pi, jeder startet bis zu 20 Subagenten. 40 Paketversionen: 48 und 87 Sekunden, zweimal 40 von 40 richtig. Freie Recherche (Städte, Lizenzen): 2 bis 9 von 40 ohne Treffer, Richtigkeit nicht geprüft. Alle Werte: [Schwarm-Messungen](SCHWARM.md). Zwei Pis statt einem: 1,3 bis 1,6 mal so schnell, gleiche Tokens und Qualität; fällt der zweite aus, übernimmt der erste (am Gerät geprüft). Neu: Hintergrund-Abgabe (`/hintergrund <Auftrag>`), die kurze Antwort kommt nach 2 bis 10 s statt nach rund einer Minute.

## Belastung auf dem Pi 3B+
Beobachtet im Betrieb (8. Dezember 2026):
- 10 bis 11 Subagenten gleichzeitig liefen flüssig, samt Werkzeugaufrufen
- Mit Kühlkörper, Lüfter aus: rund 52 °C unter dieser Last
- Bei 10 Subagenten noch knapp 430 MB Speicher frei
- **Und das mit zu schwacher Stromversorgung:** Seit dem letzten Start meldete der Pi Unterspannung
  und Drosselung (`vcgencmd get_throttled` = `0x50000`; im Moment der Messung nicht aktiv, 49 °C)

Ein ausreichendes Netzteil ist trotzdem empfohlen: Unterspannung kann die SD-Karte beschädigen.

## Bekannt zäh
- **Geräte ohne eingebautes WLAN:** Der USB-Stick wurde erst nach mehreren Anläufen erkannt und verbunden (Treiber, Firmware, falsches Passwort, Befehl am falschen Rechner). Gelöst und in [Geräte](GERAETE.md) mit Prüfreihenfolge beschrieben. Nur ein Stick-Typ (RTL8188ETV) getestet.

## Gebaut, aber noch nicht ausreichend getestet
- Team: Postkasten-Spiegelung mit der Chrome-Erweiterung, Knopf zum Angleichen des Modells
- Spracheingabe auf dem Pi 2 (dort ist kein Mikrofon angeschlossen)
- Installation mit dem ZIP-Paket auf einem frischen Gerät. Der Weg über `install.sh --desktop` ist auf einer frischen Karte am Pi 2 durchgespielt (siehe oben); die dabei gefundenen Fehler sind behoben, ein zweiter Durchlauf von vorn steht noch aus
- Automodus in Telegram mit echten Befehlen
- Telegram-Sprachnachrichten nach der Fehlerbehebung

## Bekannte Einschränkungen
- Spracheingabe und -ausgabe sind auf Deutsch ausgelegt
- Touchdisplay: `display/display-einrichten.sh` richtet Treiber und X ein, die Touch-Kalibrierung machst du am Gerät (`kalibrieren.py`). Erprobt auf dem Pi 3B+ und auf einer frischen Karte am Pi 2
- Das Display zeigt nur die letzte Antwort, keinen Verlauf
- Gelegentlich weißer Bildschirm (Ursache offen; Verdacht: schwaches Netzteil)
- Manche Hinweise im System-Prompt gehen von `sudo` ohne Passwort aus

## Als Nächstes
1. Komplettdurchlauf von leerer SD-Karte: ein Agent richtet mit `ANLEITUNG-FUER-AGENTEN.md` alles ein, Abweichungen werden notiert (Pi 2 ist von Hand durchgelaufen, siehe oben)
2. ~~Team mit zwei echten Geräten erproben~~ — am 11.12.2026 geschafft: Pi 3B+ (Haupt-Pi) und Pi 2 B (Arbeitsdrohne) gekoppelt, Mini-Chat und Teilaufträge laufen (`team_delegiere` / `team_ergebnis`, Gespräche spiegeln lautlos nach Telegram, Kettensymbol neben der Uhr zeigt die Verbindung). Dauertest mit echten Aufgaben steht noch aus
3. Landingpage mit Geschichte und Screenshots
4. Öffentlich stellen (Lizenz ist festgelegt: MIT für Code, Anleitungen und Halter; Landingpage, Fotos und Videos vorbehalten)

## Ideen für danach (noch nichts davon gebaut)
- **Docker-Container:** PIpix ohne Pi ausprobieren, auf Mac, PC oder Server
- **Android-App (APK):** PIpix auf einem alten Handy betreiben
- **Kleines Programm für den Computer:** mit Gesicht, Chat und Editor für Skills und Einstellungen

## 13.12.2026: Ordnung in den Ergebnissen
- Automatik-Läufe (Pläne, Briefing, Puls) laufen getrennt vom Gespräch; ihre Berichte stehen unter „Automatik“, nicht unter „Alle“.
- Gleicher Titel innerhalb von 24 Stunden überschreibt dieselbe Datei; ältere Fassungen stehen unter „Ältere Fassungen“.
- Fragen, Beschwerden und Besprechen starten keine große Recherche und keinen Bericht; das passiert erst auf Ansage.
- Verlangt ein Auftrag einen Bericht, wird er gebaut, statt nur angekündigt.

- Projekte, drei Spalten, `#`-Tags, `/`-Befehle, Planmodus, Universum mit Projektebene, Verwaltung per Menü und Zuruf. Mit echtem Modell geprüft: Planmodus, Notiz-Zuordnung, Werkzeugwahl bei gesprochenen Sätzen. Noch nicht erprobt: echte Chrome-Post, Sprachbefehl über das Mikrofon.
