# Das Touchdisplay einrichten (hochkant, mit Touch)

Das ist der Teil, an dem die meisten scheitern. Den Pi aufsetzen geht schnell, aber ein kleines
SPI-Display hochkant, scharf und mit funktionierendem Touch braucht fünf Dinge, die zusammenpassen.
Alles hier ist so von einem laufenden PIpix-Pi abgelesen (Pi 3 B+, Kali, Kernel 6.12, 32 Bit).

## Das Display
- 3,5 Zoll, SPI (kein HDMI), **320 × 480 Pixel hochkant**
- Bildchip **ILI9486**, Touchchip **ADS7846** (widerstandsfähig: mit Finger oder Stift drücken, nicht wischen)
- Läuft mit dem Overlay **`tft35a`** (die gängigen "3.5 inch RPi Display"-Platinen mit Aufsteckleiste)
- Andere 3,5-Zoll-Nachbauten brauchen unter Umständen ein anderes Overlay. In `/boot/firmware/overlays/` liegen
  zum Beispiel `piscreen`, `pitft35-resistive` und `ads7846`.

## Die fünf Bausteine

| # | Was | Wo | Wert |
|---|-----|----|------|
| 1 | SPI einschalten | `/boot/firmware/config.txt` | `dtparam=spi=on` |
| 2 | Treiber für Bild **und** Touch laden | `/boot/firmware/config.txt` | `dtoverlay=tft35a:rotate=0` |
| 3 | X soll aufs SPI-Display zeichnen | `/etc/X11/xorg.conf.d/99-pipix-fbdev.conf` | Treiber `fbdev`, Gerät `/dev/fb0` |
| 4 | Touch an die Bildfläche anpassen | `/etc/X11/xorg.conf.d/99-pipix-touch.conf` | `CalibrationMatrix` (aus der Kalibrierung) |
| 5 | Ohne Tastatur anmelden | `/etc/lightdm/lightdm.conf.d/50-pipix.conf` | `autologin-user=<name>` |

**Warum hochkant?** `rotate=0` heißt: so, wie der Bildchip das Bild liefert, also 320 breit, 480 hoch.
Das ist die Stellung, in der PIpix das Display zeichnet. Für Querformat: `rotate=90` und den Touch
neu kalibrieren. Das habe ich nicht getestet.

**Was dabei im Kernel passiert** (so steht es im Log, `dmesg`):
`ads7846 … touchscreen` meldet den Touch, `fb_ili9486 … frame buffer, 320x480` meldet das Bild als `/dev/fb0`.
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
| Bild da | `cat /sys/class/graphics/fb0/name /sys/class/graphics/fb0/virtual_size` | `fb_ili9486` und `320,480` |
| Touch da | `grep -A3 ADS7846 /proc/bus/input/devices` | Eintrag `ADS7846 Touchscreen` |
| X auf fb0 | `grep FBDEV /var/log/Xorg.0.log` | `using /dev/fb0` |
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

## Wie weit das geprüft ist
- Verglichen mit dem laufenden Referenz-Pi: Werte, Dateien, Dienste, Treiber.
- Das Skript ist im Probelauf (in einem leeren Ordner, zweimal hintereinander) geprüft: schreibt die richtigen Zeilen, ändert beim zweiten Lauf nichts.
- **Nicht auf einer frischen SD-Karte getestet.** Das ist der eigentliche Test. Die Paketliste und die
  Reihenfolge stammen vom laufenden System, nicht von einer Neuinstallation.
