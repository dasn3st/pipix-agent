#!/usr/bin/env python3
"""Wo laeuft PIpix und fuer wen? Alles, was auf jedem Pi anders ist, an einer Stelle.

  Pfade      aus dem Installationsordner und $HOME
  Heimnetz   das private /24 der eigenen Adresse (oder "netz" in ort.json)
  Besitzer   "name" in ~/.config/pipix/ort.json
  Geraet     aus /proc/device-tree/model und /etc/os-release

CLI:  ort.py            zeigt die erkannten Werte
      ort.py --name X   Besitzernamen setzen
"""
import getpass
import ipaddress
import json
import os
import re
import socket
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser('~')
ORDNER = os.path.join(HOME, '.config', 'pipix')
DATEI = os.path.join(ORDNER, 'ort.json')


def _konfig():
    try:
        with open(DATEI, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _lies(pfad):
    try:
        with open(pfad, encoding='utf-8', errors='replace') as f:
            return f.read()
    except Exception:
        return ''


def benutzer():
    try:
        return getpass.getuser()
    except Exception:
        return os.path.basename(HOME) or 'pi'


def name():
    return str(_konfig().get('name') or '').strip() or 'Chef'


def spitzname():
    """Name dieses Geraets (z. B. "Kueche"), erscheint oben am Display. Leer = keiner."""
    return str(_konfig().get('spitzname') or '').strip()[:14]


def spitzname_setzen(wert):
    os.makedirs(ORDNER, exist_ok=True)
    d = _konfig()
    d['spitzname'] = str(wert).strip()[:14]
    with open(DATEI, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False)


def avatar_farbe():
    """Farbton 0-359 fuer den Avatar dieses Geraets; None = Standard (Violett-Rosa)."""
    v = _konfig().get('avatar_farbe')
    try:
        return int(v) % 360 if v is not None and str(v) != '' else None
    except (TypeError, ValueError):
        return None


def avatar_farbe_setzen(farbton):
    """Farbton 0-359 speichern; None = zurueck zum Standard."""
    os.makedirs(ORDNER, exist_ok=True)
    d = _konfig()
    if farbton is None:
        d.pop('avatar_farbe', None)
    else:
        d['avatar_farbe'] = int(farbton) % 360
    with open(DATEI, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False)


def dienste():
    """Dienste fuer die Statusanzeige. Eigene in ~/.config/pipix/dienste.json: ["mein-dienst", ...]"""
    liste = ['ssh', 'bluetooth', 'NetworkManager', 'pipix-telegram', 'pipix-display']
    try:
        with open(os.path.join(ORDNER, 'dienste.json'), encoding='utf-8') as f:
            eigene = [d for d in json.load(f) if re.match(r'^[A-Za-z0-9@_.-]+$', str(d))]
        if eigene:
            liste = ['ssh', 'bluetooth', 'NetworkManager'] + eigene
    except Exception:
        pass
    return liste


def eigene_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))       # UDP: waehlt nur die Route, sendet nichts
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return ''


def netz():
    """Heimnetz als ipaddress-Netz oder None. Nur private Bereiche — nie ein oeffentliches Netz."""
    wunsch = _konfig().get('netz')
    for kandidat in (wunsch, (eigene_ip() + '/24') if eigene_ip() else None):
        if not kandidat:
            continue
        try:
            n = ipaddress.ip_network(str(kandidat), strict=False)
        except ValueError:
            continue
        if n.version == 4 and n.is_private and not n.is_loopback and n.prefixlen >= 16:
            return n
    return None


def netz_text():
    n = netz()
    return str(n) if n else '(kein Heimnetz erkannt)'


def im_heimnetz(ziel):
    """Einzelne Adresse oder Teilnetz im eigenen Netz (oder dieser Rechner selbst)."""
    z = str(ziel or '').strip()
    m = re.match(r'^(\d+\.\d+\.\d+\.\d+)-\d{1,3}$', z)    # nmap-Bereich a.b.c.1-50
    if m:
        z = m.group(1)
    if z in ('127.0.0.1', 'localhost'):
        return True
    n = netz()
    if n is None:
        return False
    try:
        if '/' in z:
            teil = ipaddress.ip_network(z, strict=False)
            return teil.version == 4 and teil.subnet_of(n)
        return ipaddress.ip_address(z) in n
    except (ValueError, TypeError, AttributeError):
        return False


def geraet():
    modell = _lies('/proc/device-tree/model').strip('\x00 \n') or 'Rechner'
    modell = modell.split(' Rev ')[0].replace(' Model ', ' ').replace(' Plus', '+')
    system = 'Linux'
    for z in _lies('/etc/os-release').splitlines():
        if z.startswith('NAME='):
            system = z[5:].strip('"').replace(' GNU/Linux', ' Linux')
    return modell, system


def anpassen(text):
    """Platzhalter in Prompts und Werkzeugbeschreibungen durch die echten Werte ersetzen."""
    n = netz()
    basis = str(n.network_address).rsplit('.', 1)[0] if n else '192.168.1'
    modell, system = geraet()
    for alt, neu in (('@NAME@', name()), ('@NETZ@', netz_text()), ('@NETZBASIS@', basis), ('@HOME@', HOME),
                     ('@PIPIX@', HIER), ('@BENUTZER@', benutzer()), ('@GERAET@', modell), ('@SYSTEM@', system)):
        text = text.replace(alt, neu)
    return text


def anpassen_tief(wert):
    if isinstance(wert, str):
        return anpassen(wert) if '@' in wert else wert
    if isinstance(wert, dict):
        return {k: anpassen_tief(v) for k, v in wert.items()}
    if isinstance(wert, list):
        return [anpassen_tief(v) for v in wert]
    return wert


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--name':
        os.makedirs(ORDNER, exist_ok=True)
        d = _konfig()
        d['name'] = sys.argv[2].strip()[:40]
        with open(DATEI, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False)
    if len(sys.argv) == 3 and sys.argv[1] == '--spitzname':
        spitzname_setzen(sys.argv[2])
    print('Benutzer: %s\nName:     %s\nOrdner:   %s\nHeimnetz: %s\nGeraet:   %s, %s'
          % ((benutzer(), name(), HIER, netz_text()) + geraet()))
