"""Terminal in der Weboberflaeche: eine echte Shell auf diesem Pi, oder per ssh auf dem Partner-Pi.

Das ist die staerkste Tuer im ganzen System, deshalb: nur ueber https/Tailscale, nur angemeldet, beim
Oeffnen nochmal das Passwort (prueft web_ui), an die Anmeldung gebunden, hoechstens drei Fenster,
und wer nicht mehr zuhoert oder lange nichts tippt, fliegt raus."""
import base64
import fcntl
import os
import pty
import secrets
import signal
import struct
import termios
import threading
import time

HOECHSTENS = 3
PUFFER = 200000
OHNE_ZUHOERER = 90          # Sekunden: Reiter zu, Handy weg
OHNE_TASTE = 30 * 60        # Sekunden: vergessen und offen gelassen

_sitzungen = {}
_sperre = threading.Lock()


def _lies(s):
    while True:
        try:
            stueck = os.read(s['fd'], 4096)
        except OSError:
            stueck = b''
        with s['neu']:
            if not stueck:
                s['vorbei'] = True
                s['neu'].notify_all()
                return
            s['puffer'] += stueck
            weg = len(s['puffer']) - PUFFER
            if weg > 0:
                del s['puffer'][:weg]
                s['anfang'] += weg
            s['neu'].notify_all()


def groesse(kennung, wem, spalten, zeilen):
    s = _finde(kennung, wem)
    if s:
        try:
            fcntl.ioctl(s['fd'], termios.TIOCSWINSZ,
                        struct.pack('HHHH', max(5, min(200, int(zeilen))), max(20, min(400, int(spalten))), 0, 0))
        except (OSError, ValueError, TypeError):
            pass


def start(wem, befehl, spalten=80, zeilen=24):
    """Neue Shell. wem = Merkmal der Anmeldung. Gibt die Kennung zurueck, '' wenn schon zu viele offen sind."""
    aufraeumen()
    with _sperre:
        if len(_sitzungen) >= HOECHSTENS:
            return ''
        pid, fd = pty.fork()
        if pid == 0:                                    # Kind: nur noch die Shell
            try:
                os.chdir(os.path.expanduser('~'))
                os.closerange(3, 1024)                  # keine Sockets des Webservers erben
                os.execvpe(befehl[0], befehl, dict(os.environ, TERM='xterm-256color', LANG=os.environ.get('LANG') or 'C.UTF-8'))
            finally:
                os._exit(127)
        jetzt = time.time()
        s = {'pid': pid, 'fd': fd, 'wem': wem, 'puffer': bytearray(), 'anfang': 0, 'vorbei': False,
             'gehoert': jetzt, 'getippt': jetzt, 'neu': threading.Condition()}
        kennung = secrets.token_hex(24)
        _sitzungen[kennung] = s
    threading.Thread(target=_lies, args=(s,), daemon=True).start()
    groesse(kennung, wem, spalten, zeilen)
    return kennung


def _finde(kennung, wem):
    s = _sitzungen.get(str(kennung))
    return s if s and s['wem'] == wem else None


def lesen(kennung, wem, ab, warten=15):
    """Alles ab Stelle 'ab'. Wartet bis zu 'warten' Sekunden auf Neues. None, wenn es das Fenster nicht gibt."""
    s = _finde(kennung, wem)
    if not s:
        return None
    s['gehoert'] = time.time()
    with s['neu']:
        s['neu'].wait_for(lambda: s['vorbei'] or s['anfang'] + len(s['puffer']) > ab, timeout=warten)
        ab = max(ab, s['anfang'])
        daten = bytes(s['puffer'][ab - s['anfang']:])
        return {'b64': base64.b64encode(daten).decode(), 'bis': ab + len(daten), 'vorbei': s['vorbei']}


def tippen(kennung, wem, b64):
    s = _finde(kennung, wem)
    if not s or s['vorbei']:
        return False
    try:
        daten = base64.b64decode(str(b64))
        s['getippt'] = time.time()
        while daten:
            daten = daten[os.write(s['fd'], daten):]
        return True
    except (OSError, ValueError):
        return False


def _zu(s):
    for sig in (signal.SIGHUP, signal.SIGKILL):
        try:
            os.killpg(s['pid'], sig)
        except OSError:
            pass
        for _ in range(20):
            try:
                if os.waitpid(s['pid'], os.WNOHANG)[0]:
                    break
            except OSError:
                break
            time.sleep(0.05)
        else:
            continue
        break
    try:
        os.close(s['fd'])
    except OSError:
        pass


def ende(kennung, wem):
    with _sperre:
        s = _finde(kennung, wem)
        if s:
            _sitzungen.pop(str(kennung), None)
    if s:
        _zu(s)


def aufraeumen(jetzt=None):
    jetzt = jetzt or time.time()
    with _sperre:
        alt = [k for k, s in _sitzungen.items()
               if jetzt - s['gehoert'] > OHNE_ZUHOERER or jetzt - s['getippt'] > OHNE_TASTE
               or (s['vorbei'] and jetzt - s['gehoert'] > 5)]
        weg = [_sitzungen.pop(k) for k in alt]
    for s in weg:
        _zu(s)


def waechter():
    while True:
        time.sleep(15)
        aufraeumen()
