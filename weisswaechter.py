#!/usr/bin/env python3
"""weisswaechter.py — faengt den Moment ein, in dem der Bildschirm hell wird.

Laeuft im Hintergrund, fotografiert den Bildschirm alle zwei Sekunden und
schreibt eine Momentaufnahme weg, sobald mehr als 60 % der Flaeche hell sind.
Dabei wird festgehalten, welche Fenster offen sind und was im Journal steht.

Aufruf:  nohup python3 werkzeuge/weisswaechter.py >/dev/null 2>&1 &
Log:     /tmp/weisswaechter.log · Bilder: /tmp/weiss/
"""
import os
import subprocess
import time

ZIEL = '/tmp/weiss'
LOG = '/tmp/weisswaechter.log'
UMGEBUNG = dict(os.environ, DISPLAY=':0',
                XAUTHORITY=os.path.expanduser('~/.Xauthority'))
SCHWELLE = 0.60
PAUSE = 2.0


def hell_anteil(pfad):
    try:
        from PIL import Image
        with Image.open(pfad) as im:
            im = im.convert('L').resize((80, 120))
            px = list(im.getdata())
        return sum(1 for p in px if p > 200) / float(len(px))
    except Exception:
        return -1.0


def notiere(text):
    with open(LOG, 'a') as f:
        f.write('%s  %s\n' % (time.strftime('%d.%m. %H:%M:%S'), text))


def main():
    os.makedirs(ZIEL, exist_ok=True)
    notiere('Waechter gestartet (Schwelle %.0f %%)' % (SCHWELLE * 100))
    vorher_hell = False
    while True:
        bild = os.path.join(ZIEL, 'aktuell.png')
        try:
            subprocess.run(['import', '-window', 'root', bild], timeout=10,
                           env=UMGEBUNG, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
            anteil = hell_anteil(bild)
        except Exception:
            anteil = -1.0
        hell = anteil > SCHWELLE
        if hell and not vorher_hell:
            stempel = time.strftime('%Y%m%d-%H%M%S')
            ziel = os.path.join(ZIEL, 'hell-%s.png' % stempel)
            try:
                os.replace(bild, ziel)
            except Exception:
                ziel = bild
            notiere('HELL: %.0f %% Flaeche · %s' % (anteil * 100, ziel))
            try:
                fenster = subprocess.run(['wmctrl', '-l'], timeout=5, env=UMGEBUNG,
                                         capture_output=True, text=True).stdout.strip()
                notiere('  Fenster: %s' % (fenster.replace('\n', ' | ') or 'keine'))
            except Exception:
                pass
            try:
                journal = subprocess.run(['journalctl', '-u', 'pipix-display', '-n', '12',
                                          '--no-pager', '-o', 'cat'], timeout=8,
                                         capture_output=True, text=True).stdout.strip()
                notiere('  Journal: %s' % journal.replace('\n', ' | ')[-600:])
            except Exception:
                pass
        elif not hell and vorher_hell:
            notiere('wieder dunkel (%.0f %%)' % (anteil * 100))
        vorher_hell = hell
        time.sleep(PAUSE)


if __name__ == '__main__':
    main()
