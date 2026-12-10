# Geräte: was getestet ist, was du wissen musst

## Übersicht
| Gerät | Zustand | Bemerkung |
|---|---|---|
| Raspberry Pi 3 B+ (Kali, 32 Bit) | läuft täglich | internes WLAN, Display, Echo Dot, Subagenten-Dauertest |
| Raspberry Pi 2 B v1.1 (Kali, 32 Bit) | Installationstest (10.12.2026) | **kein WLAN eingebaut**: USB-Stick nötig; Display, Touch, Team laufen |
| Raspberry Pi OS, Armbian | ungetestet | sollte gehen, nichts versprochen |
| 3,5″-SPI-Display 320×480 (ILI9486, Touch ADS7846) | getestet auf beiden Pis | [Display einrichten](../display/DISPLAY.md) |
| Echo Dot (2016) mit ESPHome | auf dem Pi 3 B+ | Umflashen ist nicht Teil des Projekts |

## Raspberry Pi 2 B: das war anders
Alles, was hier steht, wurde am Gerät abgelesen (Kali Rolling, Kernel `6.12.34+rpt-rpi-v7`, `armv7l`).

**WLAN.** Der Pi 2 hat keins. Getestet mit einem USB-Stick **RTL8188ETV** (`0bda:0179`): Treiber `rtl8xxxu` ist im Kernel, das Paket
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
