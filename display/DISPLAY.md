# Das Touchdisplay einrichten (hochkant, mit Touch)

Das ist der Teil, an dem die meisten scheitern. Den Pi aufsetzen geht schnell, aber ein kleines
SPI-Display hochkant, scharf und mit funktionierendem Touch braucht fünf Dinge, die zusammenpassen.
Alles hier ist so von einem laufenden PIpix-Pi abgelesen (Pi 3 B+, Kali, Kernel 6.12, 32 Bit).

## Der schnelle Weg: Kali flashen, Karte vorbereiten, starten
**Bestätigt:** Kali 2026.3 (32 Bit, Kernel 6.12) auf einem Raspberry Pi 2 B mit 3,5-Zoll-SPI-Display. Frisch geflasht, nichts von Hand
installiert: Das Display zeigt hochkant den Desktop. *Touch-Kalibrierung: siehe unten, noch offen.*

1. Kali-Image schreiben (Link und Prüfsumme in der [README](../README.md)). Karte **im Rechner lassen**.
2. Boot-Partition vorbereiten, am Mac zum Beispiel:
   ```sh
   sh display/sd-karte-vorbereiten.sh /Volumes/BOOT
   ```
   Das Skript trägt in `config.txt` SPI und das Overlay `piscreen` ein, schaltet den HDMI-Treiber ab und legt ein
   Einrichtungsskript samt `bootcmd`-Eintrag in `user-data` ab. Sicherungen: `config.txt.bak`, `user-data.bak`.
3. Karte auswerfen, in den Pi stecken, Strom an. Der erste Start dauert mehrere Minuten (Kali richtet sich ein, startet eventuell neu).
4. Das Einrichtungsskript erkennt das SPI-Display (`fb_ili9486`), richtet X mit `fbdev` darauf ein, stellt Autologin ein und startet den Desktop.
   Es braucht dafür kein Internet. Was dabei passiert, steht im `pipix-display-setup.log` auf der Boot-Partition.
5. Touch kalibrieren: `python3 ~/pipix/kalibrieren.py` (nach der PIpix-Installation).

Ohne Mac/Linux-Rechner geht dasselbe von Hand: die Zeilen aus `sd-karte-vorbereiten.sh` in `config.txt` eintragen, den Ordner
`display/sd-karte/` als `pipix-display` auf die Boot-Partition kopieren und in `user-data` den `bootcmd`-Block ergänzen.

**Wichtig bei jedem Weg:** ein Netzteil mit mindestens 2,5 A und ein kurzes, dickes Kabel (siehe Fehlersuche unten).

## Kali oder Raspberry Pi OS?
Die Skripte erkennen den Unterschied selbst. Von Hand sieht er so aus:

| | Kali (getestet: 2026.3, 32 Bit, Kernel 6.12.34) | Raspberry Pi OS (Trixie, 32 Bit, Kernel 6.12) |
|---|---|---|
| Overlay | `piscreen,speed=16000000,rotate=0` (das frische Image bringt `tft35a` **nicht** mit; `tft35a:rotate=0` nur, wenn das Overlay vorhanden ist) | `piscreen,speed=16000000,rotate=0` |
| SPI-Display ist | `/dev/fb1`, wenn HDMI-KMS aus ist (`fb0` ist dann das HDMI-Bild); mit `tft35a` ohne KMS oft `fb0` | **`/dev/fb1`** (`fb0` ist das HDMI-Bild) |
| HDMI-Treiber | `dtoverlay=vc4-kms-v3d` in `config.txt` **auskommentieren**, sonst bleibt das Display schwarz | genauso |
| Desktop | X11 (Xfce), nichts umzustellen | **X11 statt Wayland**: `sudo raspi-config nonint do_wayland W1` |

Beides nutzt denselben Treiber (`fb_ili9486`, Touch `ADS7846`). Pi OS ist noch nicht so lange getestet wie Kali: Treiber und Touch laufen, der Desktop auf dem Display ist noch in Prüfung.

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
| 2 | Treiber für Bild **und** Touch laden | `/boot/firmware/config.txt` | `dtoverlay=piscreen,speed=16000000,rotate=0` (oder `tft35a:rotate=0`, falls vorhanden) |
| 3 | X soll aufs SPI-Display zeichnen | `/etc/X11/xorg.conf.d/99-pipix-fbdev.conf` | Treiber `fbdev`, Gerät: das Framebuffer von `fb_ili9486` (meist `/dev/fb1`) |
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
- **Display schwarz, `dmesg` zeigt aber `fb_ili9486 … frame buffer, 320x480`:** X zeichnet aufs falsche Framebuffer.
  `cat /sys/class/graphics/fb*/name` zeigt, welche Nummer `fb_ili9486` hat. Dann `sh display/display-einrichten.sh`
  noch einmal ausführen (nach dem Neustart erkennt es die Nummer selbst). Unter Pi OS außerdem prüfen, dass
  `vc4-kms-v3d` in `config.txt` auskommentiert ist und der Desktop auf X11 steht (nicht Wayland).
- **`tft35a.dtbo` nicht gefunden / kein Treffer in `dmesg`:** Das Overlay gibt es auf frischem Kali und auf Pi OS nicht. Nimm `piscreen` (siehe Tabelle oben).
- **WLAN geht ständig an und aus, `dmesg` meldet „Undervoltage detected":** Das Netzteil reicht nicht.
  `vcgencmd get_throttled` sollte `0x0` zeigen. Nimm mindestens 2,5 A und ein kurzes, dickes Kabel. Ein USB-WLAN-Stick
  und das Display ziehen zusätzlich Strom.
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
