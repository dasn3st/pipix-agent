#!/usr/bin/env python3
"""Laeuft auf deinem Rechner (Linux mit Wayland, z. B. Hyprland) und laesst PIpix Bildschirm und Maus benutzen.

Er hoert nur auf 127.0.0.1; der Pi erreicht ihn allein ueber den SSH-Tunnel aus laptop-zugang.sh. Der Pi klickt
nur, solange im Web-Chat das Auge an ist. Jede Aktion zeigt hier eine kurze Meldung (notify-send), damit du siehst,
was passiert. Strg-C oder das Ende von laptop-zugang.sh beendet ihn.

Braucht: grim (Bild), wtype (Tippen, Tasten), ydotool mit laufendem ydotoold (Klicken, Scrollen).
Unter Hyprland setzt hyprctl die Maus genau auf die Stelle."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get('PIPIX_HELFER_PORT', '9230'))
SKALA = float(os.environ.get('PIPIX_HELFER_SKALA', '0.6'))     # Bild kleiner als der Bildschirm: schneller, billiger
TASTEN = {'enter': 'Return', 'return': 'Return', 'tab': 'Tab', 'esc': 'Escape', 'escape': 'Escape',
          'backspace': 'BackSpace', 'entf': 'Delete', 'delete': 'Delete', 'hoch': 'Up', 'up': 'Up', 'runter': 'Down',
          'down': 'Down', 'links': 'Left', 'left': 'Left', 'rechts': 'Right', 'right': 'Right', 'pos1': 'Home',
          'home': 'Home', 'ende': 'End', 'end': 'End', 'bildauf': 'Prior', 'pageup': 'Prior', 'bildab': 'Next',
          'pagedown': 'Next', 'leertaste': 'space', 'space': 'space', 'super': 'Super_L'}
MODIFIKATOREN = {'strg': 'ctrl', 'ctrl': 'ctrl', 'alt': 'alt', 'shift': 'shift', 'umschalt': 'shift',
                 'super': 'logo', 'win': 'logo', 'cmd': 'logo'}
_gemeldet = [0.0]


def werkzeuge():
    return {w: bool(shutil.which(w)) for w in ('grim', 'wtype', 'ydotool', 'hyprctl', 'notify-send')}


def _lauf(*befehl, eingabe=None):
    r = subprocess.run(befehl, input=eingabe, capture_output=True, timeout=20)
    if r.returncode:
        raise RuntimeError('%s: %s' % (befehl[0], (r.stderr or r.stdout).decode(errors='replace').strip()[:200]))
    return r.stdout


def _melden(text):
    if time.time() - _gemeldet[0] > 4 and shutil.which('notify-send'):     # nicht bei jedem Tastendruck
        _gemeldet[0] = time.time()
        subprocess.Popen(['notify-send', '-t', '2500', 'PIpix', text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def bild():
    return _lauf('grim', '-s', str(SKALA), '-t', 'jpeg', '-q', '70', '-')


def _zahl(wert, unten, oben):
    return max(unten, min(oben, int(float(wert))))


def _maus(x, y):
    """x, y in Bildpunkten des Bildes; der Bildschirm ist um 1/SKALA groesser."""
    gx, gy = int(_zahl(x, 0, 20000) / SKALA), int(_zahl(y, 0, 20000) / SKALA)
    if shutil.which('ydotool'):
        _lauf('ydotool', 'mousemove', '--absolute', '-x', str(gx), '-y', str(gy))
    elif shutil.which('hyprctl'):
        _lauf('hyprctl', 'dispatch', 'movecursor', str(gx), str(gy))
    return gx, gy


def tun(d):
    art = str(d.get('art') or '')
    if art == 'klick':
        gx, gy = _maus(d.get('x', 0), d.get('y', 0))
        knopf = '0xC1' if d.get('taste') == 'rechts' else '0xC0'
        _lauf('ydotool', 'click', *([knopf] * (2 if d.get('doppel') else 1)))
        _melden('klickt bei %d, %d' % (gx, gy))
        return 'Geklickt bei %d, %d.' % (gx, gy)
    if art == 'tippe':
        text = str(d.get('text') or '')[:2000]
        _lauf('wtype', '--', text)
        _melden('tippt')
        return 'Getippt: %d Zeichen.' % len(text)
    if art == 'taste':
        teile = [t for t in re.split(r'\s*\+\s*', str(d.get('name') or '').strip().lower()) if t]
        if not teile:
            raise ValueError('Welche Taste?')
        mods, haupt = [MODIFIKATOREN[t] for t in teile[:-1] if t in MODIFIKATOREN], teile[-1]
        if len(mods) != len(teile) - 1:
            raise ValueError('Unbekannte Zusatztaste in %s.' % '+'.join(teile))
        taste = TASTEN.get(haupt) or (haupt if re.fullmatch(r'[a-z0-9]|f[1-9]|f1[0-2]', haupt) else '')
        if not taste:
            raise ValueError('Unbekannte Taste: %s' % haupt)
        befehl = ['wtype']
        for m in mods:
            befehl += ['-M', m]
        befehl += ['-k', taste]
        for m in reversed(mods):
            befehl += ['-m', m]
        _lauf(*befehl)
        _melden('drueckt %s' % '+'.join(teile))
        return 'Taste %s.' % '+'.join(teile)
    if art == 'scrolle':
        menge = _zahl(d.get('menge') or 3, 1, 20)
        if d.get('x') is not None:
            _maus(d.get('x'), d.get('y', 0))
        _lauf('ydotool', 'mousemove', '--wheel', '-x', '0', '-y', str(menge if d.get('richtung') == 'runter' else -menge))
        _melden('scrollt')
        return 'Gescrollt.'
    raise ValueError('Unbekannte Aktion: %s' % art)


class Seite(BaseHTTPRequestHandler):
    def _raus(self, code, roh, art='application/json'):
        if isinstance(roh, (dict, list)):
            roh = json.dumps(roh, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', art)
        self.send_header('Content-Length', str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)

    def _fremd(self):
        # Nur der Tunnel: Anfragen kommen von 127.0.0.1 und nennen 127.0.0.1 als Ziel (keine Webseite im Browser)
        return self.client_address[0] != '127.0.0.1' or not self.headers.get('Host', '').startswith('127.0.0.1:')

    def do_GET(self):
        if self._fremd():
            return self._raus(403, {'fehler': 'nein'})
        if self.path == '/stand':
            return self._raus(200, {'werkzeuge': werkzeuge(), 'skala': SKALA})
        if self.path == '/bild':
            try:
                return self._raus(200, bild(), 'image/jpeg')
            except (RuntimeError, OSError, subprocess.SubprocessError) as e:
                return self._raus(500, {'fehler': str(e)})
        self._raus(404, {'fehler': 'nicht gefunden'})

    def do_POST(self):
        if self._fremd() or self.headers.get('Content-Type') != 'application/json':
            return self._raus(403, {'fehler': 'nein'})
        try:
            d = json.loads(self.rfile.read(min(int(self.headers.get('Content-Length') or 0), 20000)))
            return self._raus(200, {'ok': tun(d)})
        except (ValueError, TypeError, RuntimeError, OSError, subprocess.SubprocessError) as e:
            return self._raus(400, {'fehler': str(e)})

    def log_message(self, *a):
        pass


if __name__ == '__main__':
    fehlt = [w for w, da in werkzeuge().items() if not da and w in ('grim', 'wtype', 'ydotool')]
    if fehlt:
        print('Es fehlt: %s. Unter Arch: sudo pacman -S grim wtype ydotool, dann systemctl --user enable --now ydotool'
              % ' '.join(fehlt), file=sys.stderr)
    ThreadingHTTPServer(('127.0.0.1', PORT), Seite).serve_forever()
