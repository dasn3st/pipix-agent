# Aufgabe für den Agenten: PIpix auf einem frischen Raspberry Pi einrichten

Du richtest einen Raspberry Pi (getestet: 3B+ und 2 B; Kali oder Raspberry Pi OS, frisch von SD-Karte) komplett ein:
Display hochkant mit Touch, PIpix, Dienste. Arbeite Schritt für Schritt. **Nach jedem Schritt prüfst du den
Erfolg mit dem genannten Befehl, bevor du weitermachst.** Bei einem Fehler: Ursache suchen, beheben, nochmal prüfen.
Nicht raten, nicht überspringen.

## Regeln
- Keine Schlüssel, Tokens oder Passwörter im Chat abfragen oder ausgeben. Die trägt der Mensch selbst auf der Einrichtungsseite ein (Schritt 6).
- Änderungen an Systemdateien nur über die Skripte aus diesem Paket (die sichern vorher).
- Nichts löschen, was du nicht selbst angelegt hast.
- Wenn du den Menschen brauchst (Touch antippen, Schlüssel eintragen), sag klar, was er tun soll, und warte.

## Voraussetzungen (vom Menschen)
SD-Karte geflasht, Pi im Netzwerk (der Pi 2 hat kein WLAN: Kabel oder USB-Stick, siehe `docs/GERAETE.md`), SSH-Zugang mit einem Benutzer mit `sudo`, 3,5"-SPI-Display aufgesteckt.
Frage nach: Adresse des Pi, Benutzername. Mehr nicht. WLAN-Passwörter tippt der Mensch selbst.

## Schritte
1. **System ansehen.** `cat /etc/os-release; uname -m; ls /boot/firmware/config.txt /boot/config.txt`.
   Erwartet: Debian-artig, `armv7l` oder `aarch64`, eine der beiden `config.txt`.
2. **Paket auf den Pi.** `scp pipix-paket.zip <benutzer>@<adresse>:` , dann `unzip pipix-paket.zip && cd pipix-paket`.
3. **Display einrichten.** Lies zuerst `display/DISPLAY.md`. Dann `sh display/display-einrichten.sh`, danach `sudo reboot`,
   warten, wieder per SSH verbinden und das Skript **ein zweites Mal** ausführen (es erkennt jetzt, welcher `/dev/fbN` das SPI-Display ist,
   und trägt ihn für X ein; ein weiterer Neustart ist nur nötig, wenn es die Nummer geändert hat).
4. **Display prüfen.** `sh display/display-einrichten.sh --pruefen`. Ziel: alle Zeilen `[ok]`, außer der Kalibrierung (kommt in Schritt 7).
   Bei `[FEHLT]`: Tabelle "Wenn etwas nicht geht" in `display/DISPLAY.md`. Danach nochmal prüfen.
   Erst weiter, wenn das SPI-Display (`fb_ili9486`, `320,480`, je nach System `fb0` oder `fb1`) und `ADS7846` erkannt sind.
5. **PIpix installieren.** `sh install.sh --desktop`. Ziel: am Ende "Fertig installiert" und
   `systemctl is-active pipix-telegram pipix-display` gibt zweimal `active`.
6. **Schlüssel eintragen (der Mensch).** Das Installationsskript zeigt eine Adresse. Der Mensch öffnet sie auf Handy oder
   Rechner im selben Netz und trägt Telegram-Token und Ollama-Schlüssel (Deepgram optional) selbst ein; Chat-ID und Modell sind nicht nötig. Ablauf: docs/EINRICHTUNG.md. Du fragst sie nicht ab. Danach:
   `sudo systemctl restart pipix-telegram`.
7. **Touch kalibrieren (der Mensch).** Am Display: Maschinenraum → Seite 4 → **Touch kalibrieren** (oder `DISPLAY=:0 python3 ~/pipix/kalibrieren.py`). Der Mensch tippt vier rote Kreuze an und dann `OK`. Du klickst nicht selbst (simulierte Klicks gehen an der Touch-Matrix vorbei und würden eine falsche Kalibrierung speichern).
   Danach `sh display/display-einrichten.sh --pruefen`: die Matrix steht nicht mehr auf `1 0 0 0 1 0 0 0 1` (bei manchen Displays vertauscht sie die Achsen, das ist richtig).
8. **Endtest.**
   - `pipix "Sag in einem Satz, wer du bist."` antwortet.
   - Telegram: dem Bot schreiben, er antwortet.
   - Das Display zeigt den Avatar, Antippen reagiert (auch ganz oben und unten; am äußersten Rand ist ein resistiver Touch ungenauer, das ist normal).
   - Nach `sudo reboot` kommt alles ohne Eingriff wieder (Display, Telegram).

## Fertig, wenn
Alle Prüfungen grün sind und der Neustart-Test klappt. Schreibe dem Menschen am Ende drei Zeilen:
was läuft, was du geprüft hast, was nicht prüfbar war.

## Ehrlicher Stand
Dieses Paket ist von einem laufenden System abgeleitet. Eine komplette Neuinstallation von einer leeren SD-Karte wurde
noch nicht durchgespielt. Das ist genau dieser Test. Merke dir jede Stelle, an der du abweichen musstest, und melde sie,
damit die Anleitung danach stimmt.
