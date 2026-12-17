"""Den Rechner des Menschen benutzen: Bildschirm ansehen, klicken, tippen, Tasten, scrollen.

Auf dem Rechner laeuft rechner_helfer.py, erreichbar nur ueber den SSH-Tunnel aus laptop-zugang.sh auf
127.0.0.1:PORT. Hier gilt zusaetzlich: nur solange im Web-Chat das Auge an ist (blick.teilt()). Auge aus = nichts."""
import json
import os
import socket
import struct

import blick

PORT = int(os.environ.get('PIPIX_RECHNER_PORT', '9224'))
AUS = ('Gesperrt: Das Auge im Web-Chat ist aus. Dein Mensch gibt dir den Rechner, indem er auf das Auge tippt. '
       'Sag ihm das kurz.')
KEIN_HELFER = ('Der Rechner ist nicht verbunden: dort laeuft laptop-zugang.sh nicht. Dein Mensch startet es mit '
               '„sh laptop-zugang.sh kali@<Pi>“ (oder einmalig mit --dauerhaft).')


class RechnerFehler(Exception):
    pass


def _http(methode, pfad, daten=None, frist=25):
    koerper = json.dumps(daten).encode() if daten is not None else b''
    kopf = ('%s %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nConnection: close\r\nContent-Length: %d\r\n%s\r\n'
            % (methode, pfad, PORT, len(koerper), 'Content-Type: application/json\r\n' if daten is not None else ''))
    try:
        with socket.create_connection(('127.0.0.1', PORT), timeout=frist) as s:
            s.sendall(kopf.encode() + koerper)
            roh = b''
            while True:
                teil = s.recv(65536)
                if not teil:
                    break
                roh += teil
                if len(roh) > 12 * 1024 * 1024:
                    raise RechnerFehler('Antwort zu gross.')
    except OSError:
        raise RechnerFehler(KEIN_HELFER)
    kopf, _, rumpf = roh.partition(b'\r\n\r\n')
    try:
        code = int(kopf.split(b' ', 2)[1])
    except (IndexError, ValueError):
        raise RechnerFehler(KEIN_HELFER)
    return code, rumpf


def verbunden():
    try:
        return _http('GET', '/stand', frist=4)[0] == 200
    except RechnerFehler:
        return False


def freigegeben():
    return blick.teilt()


def _pruefen():
    if not freigegeben():
        raise RechnerFehler(AUS)


def groesse(jpeg):
    """Breite und Hoehe aus dem JPEG-Kopf."""
    i = 2
    while i + 9 < len(jpeg):
        if jpeg[i] != 0xFF:
            i += 1
            continue
        art = jpeg[i + 1]
        laenge = struct.unpack('>H', jpeg[i + 2:i + 4])[0]
        if art in (0xC0, 0xC1, 0xC2):
            h, b = struct.unpack('>HH', jpeg[i + 5:i + 9])
            return b, h
        i += 2 + laenge
    return 0, 0


def bild():
    _pruefen()
    code, rumpf = _http('GET', '/bild', frist=30)
    if code != 200 or not rumpf.startswith(b'\xff\xd8'):
        try:
            raise RechnerFehler('Kein Bild vom Rechner: %s' % json.loads(rumpf).get('fehler', code))
        except ValueError:
            raise RechnerFehler('Kein Bild vom Rechner (%s).' % code)
    return rumpf


def tun(daten):
    _pruefen()
    code, rumpf = _http('POST', '/tun', daten)
    try:
        d = json.loads(rumpf)
    except ValueError:
        raise RechnerFehler('Der Rechner hat unverstaendlich geantwortet (%s).' % code)
    if code != 200:
        raise RechnerFehler(str(d.get('fehler') or code))
    return str(d.get('ok') or 'Erledigt.')
