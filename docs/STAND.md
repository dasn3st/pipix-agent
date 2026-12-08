# Stand und Fahrplan

Stand: 8. Dezember 2026

## Läuft (auf Raspberry Pi 3B+, Kali)
- Telegram, Terminal, Display, Echo Dot mit gemeinsamem Gespräch
- Anbieter-Kette mit Ersatz
- Lernschleife mit Skills: einmal im Betrieb beobachtet, wie ein Skill geladen und danach verbessert wurde
- MCP-Client: mit eigenem Testserver geprüft, noch kein fremder Server im Einsatz
- Puls, Terminal-Oberfläche, SSH-Seite

## Gebaut, aber noch nicht ausreichend getestet
- Installation auf einem frischen Gerät (bisher nur Probelauf ohne Paket-Downloads und Einrichtungsseite)
- Automodus in Telegram mit echten Befehlen
- Telegram-Sprachnachrichten nach der Fehlerbehebung

## Bekannte Einschränkungen
- Spracheingabe und -ausgabe sind auf Deutsch ausgelegt
- Touchdisplay: Treiber und Kalibrierung richtet der Installer nicht ein
- Das Display zeigt nur die letzte Antwort, keinen Verlauf
- Gelegentlich weißer Bildschirm (Ursache offen; Verdacht: schwaches Netzteil)
- Manche Hinweise im System-Prompt gehen von `sudo` ohne Passwort aus

## Als Nächstes
1. Installationstest auf einem Raspberry Pi 2 (32-Bit)
2. Fehler aus dem Test beheben
3. Landingpage mit Geschichte und Screenshots
4. Lizenz festlegen, dann öffentlich

## Ideen für danach (noch nichts davon gebaut)
- **Docker-Container:** PIpix ohne Pi ausprobieren, auf Mac, PC oder Server
- **Android-App (APK):** PIpix auf einem alten Handy betreiben
- **Kleines Programm für den Computer:** mit Gesicht, Chat und Editor für Skills und Einstellungen
