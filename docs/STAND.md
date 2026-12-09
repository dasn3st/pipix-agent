# Stand und Fahrplan

Stand: 9. Dezember 2026

## Läuft (auf Raspberry Pi 3B+, Kali)
- Telegram, Terminal, Display, Echo Dot mit gemeinsamem Gespräch
- Anbieter-Kette mit Ersatz
- Lernschleife mit Skills: einmal im Betrieb beobachtet, wie ein Skill geladen und danach verbessert wurde
- MCP-Client: mit eigenem Testserver geprüft, noch kein fremder Server im Einsatz
- Puls, Terminal-Oberfläche, SSH-Seite
- WLAN-Wächter: stößt die Verbindung an, wenn kein Netz da ist (läuft, Ausfall noch nicht erprobt)
- Internes WLAN des Pi 3B+ unter Kali: fehlte nur das Paket `firmware-brcm80211`

## Belastung auf dem Pi 3B+
Beobachtet im Betrieb (8. Dezember 2026):
- 10 bis 11 Subagenten gleichzeitig liefen flüssig, samt Werkzeugaufrufen
- Mit Kühlkörper, Lüfter aus: rund 52 °C unter dieser Last
- Bei 10 Subagenten noch knapp 430 MB Speicher frei
- **Und das mit zu schwacher Stromversorgung:** Seit dem letzten Start meldete der Pi Unterspannung
  und Drosselung (`vcgencmd get_throttled` = `0x50000`; im Moment der Messung nicht aktiv, 49 °C)

Ein ausreichendes Netzteil ist trotzdem empfohlen: Unterspannung kann die SD-Karte beschädigen.

## Gebaut, aber noch nicht ausreichend getestet
- Installation auf einem frischen Gerät, inklusive Display-Skript und ZIP-Paket (bisher nur Probelauf in leeren Ordnern, ohne Paket-Downloads und Einrichtungsseite)
- Automodus in Telegram mit echten Befehlen
- Telegram-Sprachnachrichten nach der Fehlerbehebung

## Bekannte Einschränkungen
- Spracheingabe und -ausgabe sind auf Deutsch ausgelegt
- Touchdisplay: `display/display-einrichten.sh` richtet Treiber und X ein, die Touch-Kalibrierung machst du am Gerät (`kalibrieren.py`). Nur auf dem Referenz-Pi erprobt, nicht auf einer frischen Karte
- Das Display zeigt nur die letzte Antwort, keinen Verlauf
- Gelegentlich weißer Bildschirm (Ursache offen; Verdacht: schwaches Netzteil)
- Manche Hinweise im System-Prompt gehen von `sudo` ohne Passwort aus

## Als Nächstes
1. Komplettdurchlauf von leerer SD-Karte: ein Agent richtet mit `ANLEITUNG-FUER-AGENTEN.md` alles ein, Abweichungen werden notiert (danach auch Raspberry Pi 2, 32-Bit)
2. Fehler aus dem Test beheben
3. Landingpage mit Geschichte und Screenshots
4. Lizenz festlegen, dann öffentlich

## Ideen für danach (noch nichts davon gebaut)
- **Docker-Container:** PIpix ohne Pi ausprobieren, auf Mac, PC oder Server
- **Android-App (APK):** PIpix auf einem alten Handy betreiben
- **Kleines Programm für den Computer:** mit Gesicht, Chat und Editor für Skills und Einstellungen
