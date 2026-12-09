# Einrichtung: drei Schlüssel, fertig

Nach der Installation richtest du PIpix einmal über dein Handy ein. Tastatur am Pi brauchst du dafür nicht.

## Was du brauchst
| Schlüssel | Pflicht | Woher |
|---|---|---|
| **Telegram-Bot-Token** | ja | In Telegram mit `@BotFather` einen Bot anlegen (`/newbot`), er schickt dir den Token |
| **Ollama-Schlüssel** | ja | Konto bei ollama.com, dort unter den Schlüsseln einen anlegen |
| **Deepgram-Schlüssel** | nein | Konto bei deepgram.com; nur für bessere Sprache über Mikrofon oder Echo |

Mehr nicht. Ein Modell musst du nicht auswählen (es gibt einen Standard, später änderbar), und deine Chat-ID trägst du nicht ein.

## Ablauf
1. Nach `sh install.sh` zeigt das Display einen **QR-Code** (und das Terminal die Adresse). Auf einem Pi ohne Display steht die Adresse im Terminal.
2. Handy oder Rechner im **selben Netz** öffnen die Adresse. Der Link enthält ein Einmal-Token und gilt **15 Minuten**.
3. Die Seite hat drei Felder. Wo ein Schlüssel schon gesetzt ist, steht ein ✔; du musst ihn nicht nochmal eingeben.
4. **Speichern** prüft jeden Schlüssel sofort:
   - Der Telegram-Token wird bei Telegram abgefragt. Falsche Token werden mit einem Hinweis abgelehnt.
   - Der Ollama-Schlüssel wird mit einer Modellabfrage bei ollama.com geprüft.
   - Der Token wird sofort gemerkt, auch wenn ein anderes Feld noch hakt.
5. **Chat-ID:** Schick deinem Bot in Telegram eine Nachricht (z. B. `/start`). Die Seite erkennt deinen Chat daran und merkt ihn sich. Kommt noch keine Nachricht an, bittet dich die Seite darum und du drückst nochmal Speichern.
6. Die Abschlussseite listet, was gesetzt ist (✔) und was fehlt (–). Der Agent startet neu und meldet sich in Telegram.

Am Display verschwindet der Einrichtungsbildschirm von selbst, sobald alles da ist. Mit dem Kreuz oben rechts legst du ihn weg;
er kommt nach 15 Minuten wieder, solange etwas fehlt. Später öffnest du ihn unter Maschinenraum → **Einrichten (QR)** neu.

## Sicherheit der Einrichtungsseite
- Nur Adressen aus dem eigenen Netz werden bedient.
- Einmal-Token, 15 Minuten gültig, **drei Fehlversuche**, danach ist der Link tot.
- Der Server beendet sich nach dem Speichern.
- Schlüssel werden **nie zurückgezeigt**, nur als „gesetzt“ gemeldet, und liegen nur in `~/.config/pipix/` (Rechte 600).
- Ein Agent, der dir beim Einrichten hilft, fragt Schlüssel nie im Chat ab. Die trägst du selbst ein.

## Wenn etwas hakt
| Problem | Lösung |
|---|---|
| „Seite funktioniert nicht“ | Handy im selben WLAN wie der Pi? Link älter als 15 Minuten? Dann neuen QR über Maschinenraum → Einrichten (QR) holen |
| Token abgelehnt | Beim Kopieren Leerzeichen am Rand? Bot bei `@BotFather` neu erzeugen |
| „Fast fertig: schreib deinem Bot…“ | Bot in Telegram öffnen, `/start` senden, nochmal Speichern |
| Agent antwortet nicht | `systemctl status pipix-telegram`; ohne Schlüssel wartet er auf die Einrichtung, das ist normal |
