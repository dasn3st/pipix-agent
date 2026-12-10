# Geräte: was getestet ist, was du wissen musst

## Übersicht
| Gerät | Zustand | Bemerkung |
|---|---|---|
| Raspberry Pi 3 B+ (Kali, 32 Bit) | läuft täglich | internes WLAN, Display, Echo Dot, Subagenten-Dauertest |
| Raspberry Pi 2 B v1.1 (Kali, 32 Bit) | Installationstest (10.12.2026) | **kein WLAN eingebaut**: USB-Stick nötig; Display, Touch, Team laufen |
| Raspberry Pi OS, Armbian | ungetestet | sollte gehen, nichts versprochen |
| 3,5″-SPI-Display 320×480 (ILI9486, Touch ADS7846) | getestet auf beiden Pis | [Display einrichten](../display/DISPLAY.md) |
| Echo Dot (2016) mit ESPHome | auf dem Pi 3 B+ | Umflashen ist nicht Teil des Projekts |

## Ältere Geräte ohne WLAN oder Bluetooth: USB-Stick, mit Geduld
Alte Pis (Pi 1, Pi 2, Zero ohne W) haben kein WLAN und kein Bluetooth. Ein USB-Stick löst das, **kann aber der zähste Teil der ganzen Einrichtung sein**:
Der Stick muss erkannt werden, sein Treiber und seine Firmware müssen da sein, das WLAN muss er überhaupt sehen, und dann muss das Passwort stimmen.
Beim Pi-2-Test hat genau das am längsten gedauert. Kurz: Das ist normal, nicht dein Fehler, und es lässt sich Schritt für Schritt eingrenzen.

**Das Henne-Ei-Problem.** Für Treiber und Firmware braucht der Pi Internet, für Internet braucht er WLAN. Lösung: **erst per Kabel online gehen**
(Netzwerkkabel an den Router oder direkt an den Rechner, der seine Verbindung teilt: am Mac „Internetfreigabe“, unter Windows „Gemeinsame Nutzung“),
dort Pakete nachladen, danach WLAN einrichten und das Kabel abziehen. Auf dem Pi 2 lief der Test so: Kabel zum Mac mit Internetfreigabe, dann WLAN.

**Der Reihe nach prüfen** (jede Stufe hat eine Frage und einen Befehl; erst weiter, wenn sie „ja“ sagt):
| # | Frage | Befehl | Erwartet |
|---|---|---|---|
| 1 | Sieht der Pi den Stick am USB? | `lsusb` | eine Zeile mit Hersteller und Typ (Beispiel: `0bda:0179 Realtek … RTL8188ETV`) |
| 2 | Wurde ein Treiber geladen? | `lsmod \| grep -E "rtl\|8188\|mt76\|ath"` und `dmesg \| tail -30` | Treibername (Beispiel: `rtl8xxxu`), keine Zeilen „firmware … failed“ |
| 3 | Gibt es ein WLAN-Gerät? | `nmcli device` | eine Zeile `wlan0 … wifi` (nicht „unavailable“/„unmanaged“) |
| 4 | Ist es nicht gesperrt? | `rfkill list` | „Soft blocked: no“. Sonst `sudo rfkill unblock wifi` |
| 5 | Sieht er dein WLAN? | `nmcli device wifi list` | dein Netz steht in der Liste |
| 6 | Klappt das Verbinden? | `sudo nmcli device wifi connect "NAME" --ask` | „successfully activated“ |
| 7 | Geht es nach dem Neustart von selbst? | `nmcli -t -f NAME,TYPE,AUTOCONNECT con show` | `AUTOCONNECT` = `yes` |

**Was bei Stufe 2 fehlt, ist meist die Firmware.** Bei Realtek-Sticks heißt das Paket `firmware-realtek`, bei anderen Herstellern `firmware-atheros`,
`firmware-misc-nonfree` und ähnlich (per Kabel installieren, dann den Stick einmal ab- und anstecken oder neu starten). Auf dem Pi 2 war `firmware-realtek` installiert;
ob der Stick ohne es gelaufen wäre, wurde nicht einzeln geprüft.

**Kauf-Tipp:** Vor dem Kauf nach dem Chipsatz schauen, nicht nach dem Namen auf der Packung. Gut mit Linux bekannt sind viele Realtek-Chips (RTL8188/RTL8192) und
Mediatek (MT7601/MT76xx); getestet ist hier nur der **RTL8188ETV**. Billige Sticks wechseln gern den Chip, ohne den Namen zu ändern.

**Typische Fallen, die wir selbst hatten:**
- **Verbinden hängt in einer Schleife** und im Log steht Status 15 / „4-Way-Handshake failed“: **das WLAN-Passwort war falsch.** Das ist die häufigste Ursache, auch wenn
  alles andere nach Treiberproblem aussieht. Passwort noch einmal sorgfältig tippen (Tastaturlayout: im Englischen liegen `z`/`y` und Sonderzeichen anders, bevor das Layout
  auf Deutsch steht).
- **Der Befehl wirkt nicht, weil er am falschen Rechner getippt wurde.** `nmcli` gehört auf den **Pi**, nicht auf den Mac. Die Eingabeaufforderung zeigt, wo du bist (`kali@kali-raspberrypi` = Pi).
- **Hotspot vom Handy:** Stell ihn auf 2,4 GHz, wenn der Stick nur das kann (die meisten billigen Sticks sind reine 2,4-GHz-Sticks), und lass den Bildschirm des Handys an, bis es verbunden ist.
- **Unterspannung:** Ein USB-Stick zieht Strom. Mit einem schwachen Netzteil (`vcgencmd get_throttled` ≠ `0x0`) kann alles unzuverlässiger werden.

**Bluetooth** am alten Pi geht nur mit einem eigenen USB-Stick. Das wurde hier nicht getestet. PIpix braucht Bluetooth nicht; es steht im Maschinenraum nur als Schalter.

**Wenn gar nichts geht:** Bleib beim Kabel. PIpix läuft genauso am Netzwerkkabel, WLAN ist Komfort. Für die Einrichtung über das Handy (QR-Code) müssen Handy und Pi im selben Netz sein,
das geht auch über den Router, an dem das Kabel steckt.

## Raspberry Pi 2 B: das war anders
Alles, was hier steht, wurde am Gerät abgelesen (Kali Rolling, Kernel `6.12.34+rpt-rpi-v7`, `armv7l`).

**WLAN.** Der Pi 2 hat keins (ausführlich: Abschnitt oben). Getestet mit einem USB-Stick **RTL8188ETV** (`0bda:0179`): Treiber `rtl8xxxu` ist im Kernel, das Paket
`firmware-realtek` war installiert. Ob es ohne dieses Paket ginge, wurde nicht einzeln geprüft. Der Stick kam nach dem Verbinden zuverlässig hoch und
verbindet sich beim Start von selbst. Verbinden (Passwort tippst du selbst, es wird nirgends gespeichert außer von NetworkManager):
```sh
sudo nmcli device wifi connect "DEIN-WLAN" --ask
nmcli -t -f NAME,TYPE,AUTOCONNECT con show      # AUTOCONNECT soll "yes" sein
```
Ein Hotspot vom Handy mit WPA2/WPA3 gemischt klappt. Bleibt das Verbinden in der Schleife hängen (Status „4-Way-Handshake“), war das Passwort falsch.

**Tastatur, Sprache, Zeit** kommen unter Kali auf Englisch. Der Pi 2 läuft jetzt mit `XKBLAYOUT="de"`, `LANG=de_DE.UTF-8` und `Europe/Berlin`.
Die üblichen Wege dahin (die genauen Befehle des Tests wurden nicht mitgeschrieben):
```sh
sudo dpkg-reconfigure keyboard-configuration     # Layout Deutsch
sudo dpkg-reconfigure locales                    # de_DE.UTF-8
sudo timedatectl set-timezone Europe/Berlin
```
Danach neu starten. Die Tastatur wirkt auch für die Bildschirmtastatur am Display.

**Display.** Overlay `piscreen,speed=16000000,rotate=0`, das SPI-Display ist `/dev/fb1` (nicht `fb0`). `display-einrichten.sh` erkennt beides selbst.
Der Touch musste kalibriert werden (Achsen vertauscht); am Gerät über Maschinenraum → Seite 4 → **Touch kalibrieren**.

**Netzteil.** Im Test meldete der Pi 2 Unterspannung (`vcgencmd get_throttled` = `0x50005`). Er lief trotzdem, aber: erst ein ordentliches Netzteil, dann Fehler suchen.

**Last.** Mit allen PIpix-Diensten (Agent, Display, Team) zusammen rund 116 MB Arbeitsspeicher; der Pi 2 hat 1 GB. Temperatur im Betrieb um 48 °C.

**Browser.** Chromium und Firefox zeichnen auf diesem `fbdev`-Bildschirm nicht brauchbar (grünes Fenster, Absturz). Für PIpix kein Verlust:
die Agenten recherchieren selbst, das Display zeigt Avatar, Maschinenraum und Chat.

**Mikrofon.** Am Pi 2 im Test nicht angeschlossen (`arecord -l` leer), Spracheingabe dort also nicht geprüft. Telegram, Display und Terminal gehen.

## Mehrere Geräte
Zwei oder mehr Pis lassen sich zu einem [Team](TEAM.md) koppeln. Damit du sie am Display auseinanderhältst: eigenen **Spitzname**
(oben neben der Uhr) und eine eigene **Avatar-Farbe** wählen (Maschinenraum, Seite 3 und 4).
