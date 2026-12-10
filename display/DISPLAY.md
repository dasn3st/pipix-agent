# Das Touchdisplay einrichten (hochkant, mit Touch)

Das ist der Teil, an dem die meisten scheitern. Den Pi aufsetzen geht schnell, aber ein kleines
SPI-Display hochkant, scharf und mit funktionierendem Touch braucht fünf Dinge, die zusammenpassen.
Alles hier ist von laufenden PIpix-Geräten abgelesen: **Pi 3 B+** und **Pi 2 B v1.1**, jeweils Kali (32 Bit).

## Kurzfassung
Kali Linux als Grundlage, dann zwei Befehle. Das Skript erkennt selbst, welches Overlay es gibt und welcher
Framebuffer das Display ist, und prüft am Ende alles.
```sh
sh display/display-einrichten.sh     # einrichten
sudo reboot
sh display/display-einrichten.sh     # nochmal: setzt die richtige Framebuffer-Nummer (Rest bleibt)
sh display/display-einrichten.sh --pruefen
python3 ~/pipix/kalibrieren.py       # Touch: vier Kreuze antippen (oder am Display: Maschinenraum, Seite 4, Touch kalibrieren)
```
Genau diese Zusammenstellung findest du kaum irgendwo vollständig beschrieben: die gängigen Anleitungen für
solche Displays sind für Raspberry Pi OS mit alten Treibern geschrieben und lassen unter Kali und mit
neuem Kernel genau die Teile weg, die hier die Stolpersteine sind (siehe „Was dich sonst Stunden kostet“).

## Das Display
- 3,5 Zoll, SPI (kein HDMI), **320 × 480 Pixel hochkant**
- Bildchip **ILI9486**, Touchchip **ADS7846** (widerstandsfähig: mit Finger oder Stift drücken, nicht wischen)
- Läuft mit dem Overlay **`tft35a`** (Pi 3 B+) oder **`piscreen`** (Pi 2 B). Die Platine ist dieselbe; welches
  Overlay dein Kali mitbringt, ist verschieden. Auf dem Kali des Pi 2 fehlt `tft35a` ganz. Das Skript nimmt, was da ist.
- Andere 3,5-Zoll-Nachbauten brauchen unter Umständen ein anderes Overlay. In `/boot/firmware/overlays/` liegen
  zum Beispiel `piscreen`, `pitft35-resistive` und `ads7846`.

## Die fünf Bausteine

| # | Was | Wo | Wert |
|---|-----|----|------|
| 1 | SPI einschalten | `/boot/firmware/config.txt` | `dtparam=spi=on` |
| 2 | Treiber für Bild **und** Touch laden | `/boot/firmware/config.txt` | `dtoverlay=tft35a:rotate=0` (Pi 3 B+) oder `dtoverlay=piscreen,speed=16000000,rotate=0` (Pi 2) |
| 3 | X soll aufs SPI-Display zeichnen | `/etc/X11/xorg.conf.d/99-pipix-fbdev.conf` | Treiber `fbdev`, Gerät `/dev/fb0` **oder `/dev/fb1`** (siehe unten) |
| 4 | Touch an die Bildfläche anpassen | `/etc/X11/xorg.conf.d/99-pipix-touch.conf` | `CalibrationMatrix` (aus der Kalibrierung) |
| 5 | Ohne Tastatur anmelden | `/etc/lightdm/lightdm.conf.d/50-pipix.conf` | `autologin-user=<name>` |

**Warum hochkant?** `rotate=0` heißt: so, wie der Bildchip das Bild liefert, also 320 breit, 480 hoch.
Das ist die Stellung, in der PIpix das Display zeichnet. Für Querformat: `rotate=90` und den Touch
neu kalibrieren. Das habe ich nicht getestet.

**Was dabei im Kernel passiert** (so steht es im Log, `dmesg`):
`ads7846 … touchscreen` meldet den Touch, `fb_ili9486 … frame buffer, 320x480` meldet das Bild als `/dev/fb0` oder `/dev/fb1`.
Der Kernel hat dabei den Treiber `fbtft`. Der ist offiziell "staging", das ist normal.

**Warum `fbdev` und nicht der moderne HDMI-Treiber?** Das SPI-Display ist ein einfacher Framebuffer.
Der Treiber `modesetting` (für HDMI) kennt ihn nicht. `fbdev` kennt ihn. Im Xorg-Log steht dann
`FBDEV(0): using /dev/fb0`, `Virtual size is 320x480`.

**Zum Touch:** X bekommt die Touch-Daten über `libinput`. Dessen einzige Stellschraube ist die
`CalibrationMatrix` (neun Zahlen). Die Optionen `Calibration` und `SwapAxes` aus alten Anleitungen
gehören zum Treiber `evdev` und werden von libinput nicht gelesen. Auf dem Referenz-Pi liegt noch so
eine alte Datei herum, sie bewirkt nichts. Nimm sie nicht mit.
Die Matrix kommt aus **`kalibrieren.py`**: vier rote Kreuze antippen, dann `OK`. Das Programm rechnet
die Matrix aus und schreibt sie selbst in `99-pipix-touch.conf`.
**Am Display ohne Tastatur:** Maschinenraum → Seite 4 → **Touch kalibrieren**. Vier rote Kreuze, eines je Ecke, nacheinander antippen,
dann „OK“. Ist der Fehler größer als 40 Pixel, beginnt es von vorn. „Abbrechen“ (unten in der Mitte) oder 2 Minuten ohne Eingabe
stellen die alte Kalibrierung wieder her. Die Kalibrierung gilt sofort, ein Neustart ist nicht nötig.

## Was dich sonst Stunden kostet
1. **Welcher Framebuffer?** Hat das System den HDMI-Grafiktreiber (vc4) geladen, belegt der HDMI-Puffer `fb0`, und
   das SPI-Display ist **`fb1`**. Ohne ihn ist es `fb0`. Trägst du das Falsche ein, zeichnet X auf den falschen Puffer. Erkennen: `cat /sys/class/graphics/fb*/name`, das SPI-Display heißt `fb_ili9486` (`fb_…`).
   Das Skript macht das selbst; vor dem ersten Neustart gibt es den Treiber noch nicht, deshalb der zweite Lauf danach.
2. **Welches Overlay?** `ls /boot/firmware/overlays | grep -E "tft35a|piscreen"`. Gibt es das Overlay nicht, kommt kein Display-Treiber:
   `dmesg | grep -i ili9486` bleibt leer und es gibt kein `fb_ili9486`.
3. **SPI-Takt:** Beim Pi 2 läuft `speed=16000000` (16 MHz) im Dauerbetrieb ohne sichtbare Fehler. Andere Werte sind nicht getestet.
4. **`vc4` und `fbdev` gleichzeitig:** Auf dem Pi 2 liegt `99-vc4.conf` (`PrimaryGPU`). Mit dem ausdrücklich eingetragenen `fbdev`-Gerät
   klappt es trotzdem (auf dem Pi 2 ohne HDMI-Monitor getestet).
5. **Touch ist `libinput`:** nur die `CalibrationMatrix` zählt, alte `Calibration`-Optionen werden ignoriert (siehe oben).
6. **Netzteil:** Ein zu schwaches Netzteil (Unterspannung) lässt den Pi drosseln und kann die SD-Karte beschädigen. Prüfen: `vcgencmd get_throttled` (`0x0` ist gut). Der Pi 2 im Test meldete `0x50005`.
7. **Browser:** Chromium und Firefox zeichnen auf diesem `fbdev`-Bildschirm nicht brauchbar (grünes Fenster, Absturz). Für PIpix egal:
   die Agenten recherchieren selbst; das Display zeigt Avatar, Maschinenraum und Chat.

## Pakete
`xserver-xorg-video-fbdev xserver-xorg-input-libinput xinput x11-xserver-utils python3-tk python3-evdev lightdm xfce4`

## Einrichten (ein Befehl)
```sh
sh display/display-einrichten.sh     # setzt 1 bis 5, sichert config.txt als config.txt.pipix-alt
sudo reboot
sh display/display-einrichten.sh --pruefen
python3 ~/pipix/kalibrieren.py       # am Display: vier Kreuze
```
Das Skript lässt sich beliebig oft wiederholen. Eine schon vorhandene Kalibrierung bleibt.

## Prüfen: so sieht "läuft" aus
`sh display/display-einrichten.sh --pruefen` zeigt das gesammelt. Von Hand:

| Prüfung | Befehl | Erwartet |
|---------|--------|----------|
| Bildtreiber | `lsmod \| grep ili9486` | `fb_ili9486` und `fbtft` |
| Bild da | `cat /sys/class/graphics/fb*/name` (und `virtual_size`) | ein Eintrag `fb_ili9486`, dessen Größe `320,480` ist |
| Touch da | `grep -A3 ADS7846 /proc/bus/input/devices` | Eintrag `ADS7846 Touchscreen` |
| X auf dem SPI-Display | `grep FBDEV /var/log/Xorg.0.log` | `using /dev/fb0` bzw. `/dev/fb1` (die Nummer des SPI-Displays) |
| Touch-Matrix | `DISPLAY=:0 xinput list-props "ADS7846 Touchscreen" \| grep -i matrix` | neun Zahlen, nach Kalibrierung nicht mehr `1 0 0 0 1 0 0 0 1` |
| Anzeige läuft | `systemctl is-active pipix-display` | `active` |

## Wenn etwas nicht geht
- **Weißer Bildschirm, nichts passiert:** `dmesg | grep -iE "ili9486|ads7846"`. Kein Treffer: `config.txt`
  prüfen (Schritt 1 und 2), danach neu starten. Treffer mit Fehler: Kabel und Aufsteckleiste prüfen.
- **Bild ist da, aber liegend oder gespiegelt:** `rotate=` im Overlay ändern (0, 90, 180, 270), neu starten, dann Touch neu kalibrieren.
- **Bild ok, Touch trifft daneben:** `python3 ~/pipix/kalibrieren.py`. Wenn der Fehler größer als 40 Pixel ist,
  fängt das Programm von vorn an. Dann genauer auf die Kreuzmitte drücken.
- **Touch ganz tot:** `grep ADS7846 /proc/bus/input/devices` leer = Treiber hat ihn nicht gefunden (SPI-Verbindung).
  Nicht leer, aber nichts passiert: läuft X? (`pgrep Xorg`). Die Gerätenummer (`event1`) wechselt zwischen Pis,
  PIpix findet sie selbst.
- **X startet nicht oder zeigt HDMI-Bild:** `grep -E "(EE)|FBDEV|modesetting" /var/log/Xorg.0.log`. Wenn
  `modesetting` statt `FBDEV` genommen wird, steht in `/etc/X11/xorg.conf.d/` eine Datei mit
  `PrimaryGPU` (zum Beispiel `99-vc4.conf`). Lege sie testweise beiseite (Endung `.pipix-alt`).
  Auf dem Referenz-Pi liegt sie und es klappt trotzdem, weil dort kein HDMI-Monitor steckt.
- **Nach Neustart kein Desktop:** `systemctl status lightdm`, `systemctl get-default` (soll `graphical.target` sein).

## Zweiter Test: Raspberry Pi 2 B (10. Dezember 2026)
Frisches Kali, `install.sh --desktop`, Display angesteckt. Ergebnis von `--pruefen` am echten Gerät:
Overlay `piscreen`, Treiber `fb_ili9486`, Display `/dev/fb1` mit `320,480`, Touch `ADS7846` erkannt, X läuft auf `fb1`.
Avatar, Maschinenraum, Einrichtungsbildschirm und Team-Seiten wurden am Display angesehen und mit Antippen-Simulation (`xdotool`) bedient.
Touch am Pi 2 mit dem Button im Maschinenraum kalibriert, danach „richtig gut“ (Aussage des Testers). Die Matrix vertauscht dabei x und y
(`0 1.11 -0.06 / 1.11 0 -0.06`): das Touchfeld sitzt gedreht zum Bild, ohne Kalibrierung trifft der Finger daneben.
Grenze der Bauart: Der Touch (ADS7846) ist resistiv, er braucht Druck, und **ganz am Rand** (oberste Leiste) ist die Toleranz größer. Ein kapazitiver Touch,
wie bei Handys, reagiert dort viel besser, das ist Hardware und lässt sich per Software nur begrenzt ausgleichen.

## Wie weit das geprüft ist
- Verglichen mit dem laufenden Referenz-Pi: Werte, Dateien, Dienste, Treiber.
- Das Skript ist im Probelauf (in einem leeren Ordner, zweimal hintereinander) geprüft: schreibt die richtigen Zeilen, ändert beim zweiten Lauf nichts.
- Der Prüfmodus läuft am Pi 2 und am Pi 3 B+ mit denselben Prüfungen (die Framebuffer-Nummer wird erkannt, nicht festgelegt).
- **Das Skript selbst (einrichten) ist noch nicht auf einer leeren SD-Karte von vorn bis hinten gelaufen.** Das ist der eigentliche Test. Die Paketliste und die
  Reihenfolge stammen von laufenden Systemen, nicht von einer Neuinstallation.
