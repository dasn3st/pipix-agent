"""Der Desktop des Pi im Browser: ein eigener virtueller Bildschirm (XFCE), den noVNC anzeigt.

Der VNC-Server hoert nur auf dem Pi selbst und verlangt ein Zufallspasswort je Sitzung. Nach aussen geht es
ausschliesslich durch die Weboberflaeche (Anmeldung, https): sie reicht den WebSocket an den VNC-Server durch.
Der kleine Bildschirm am Pi bleibt davon unberuehrt. Ohne Zuschauer wird der Desktop wieder beendet."""
import base64
import hashlib
import os
import secrets
import select
import shutil
import socket
import ssl
import subprocess
import threading
import time

import web

ORDNER = os.path.join(os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix'), 'desktop')
NOVNC = os.environ.get('PIPIX_NOVNC') or '/usr/share/novnc'
ALLEIN = 120                 # Sekunden ohne Zuschauer, dann wird beendet
MIN_MB = int(os.environ.get('PIPIX_DESKTOP_MIN_MB', '220'))

_sperre = threading.RLock()
_lauf = None                 # {'vnc':, 'sitzung':, 'port':, 'passwort':, 'zuschauer':, 'zuletzt':}


class DesktopFehler(Exception):
    pass


def laeuft():
    return bool(_lauf) and _lauf['vnc'].poll() is None


def _reste_weg(n):
    """Sperrdatei eines Bildschirms entfernen, dessen Prozess nicht mehr lebt (sonst waeren die Plaetze bald belegt)."""
    try:
        with open('/tmp/.X%d-lock' % n) as f:
            os.kill(int(f.read().strip()), 0)
    except (FileNotFoundError, PermissionError, ValueError):
        return
    except ProcessLookupError:
        for rest in ('/tmp/.X%d-lock' % n, '/tmp/.X11-unix/X%d' % n):
            try:
                os.remove(rest)
            except OSError:
                pass


def _freie_nummer():
    for n in range(7, 30):
        _reste_weg(n)
        if os.path.exists('/tmp/.X11-unix/X%d' % n) or os.path.exists('/tmp/.X%d-lock' % n):
            continue
        s = socket.socket()
        try:
            s.bind(('127.0.0.1', 5900 + n))
            return n
        except OSError:
            continue
        finally:
            s.close()
    raise DesktopFehler('Kein freier Bildschirmplatz.')


def starten(breite=1280, hoehe=720):
    """Desktop hochfahren (oder den laufenden nehmen). Gibt das VNC-Passwort dieser Sitzung zurueck."""
    global _lauf
    breite = max(640, min(1600, int(breite))) // 8 * 8
    hoehe = max(480, min(1000, int(hoehe))) // 8 * 8
    with _sperre:
        if laeuft():
            _lauf['zuletzt'] = time.time()
            return _lauf['passwort']
        stoppen()
        for programm in ('Xtightvnc', 'vncpasswd', 'startxfce4', 'dbus-run-session', 'xauth'):
            if not shutil.which(programm):
                raise DesktopFehler('Fuer den Desktop fehlt %s.' % programm)
        if not os.path.exists(os.path.join(NOVNC, 'core', 'rfb.js')):
            raise DesktopFehler('noVNC fehlt: sudo apt install novnc')
        if not web._speicher_abwarten(MIN_MB):
            raise DesktopFehler('Zu wenig Arbeitsspeicher (%d MB frei). Schliesse erst den Browser.' % web.frei_mb())
        os.makedirs(ORDNER, mode=0o700, exist_ok=True)
        os.chmod(ORDNER, 0o700)
        n, passwort = _freie_nummer(), secrets.token_urlsafe(6)[:8]
        pwdatei, auth = os.path.join(ORDNER, 'vncpasswd'), os.path.join(ORDNER, 'xauth')
        for datei in (pwdatei, auth):
            if os.path.exists(datei):
                os.remove(datei)
        roh = subprocess.run(['vncpasswd', '-f'], input=passwort.encode() + b'\n', capture_output=True, check=True, timeout=20).stdout
        with open(os.open(pwdatei, os.O_WRONLY | os.O_CREAT, 0o600), 'wb') as f:
            f.write(roh)
        os.close(os.open(auth, os.O_WRONLY | os.O_CREAT, 0o600))
        subprocess.run(['xauth', '-f', auth, 'add', ':%d' % n, '.', secrets.token_hex(16)], check=True, capture_output=True, timeout=20)
        vnc = subprocess.Popen(['Xtightvnc', ':%d' % n, '-geometry', '%dx%d' % (breite, hoehe), '-depth', '16', '-localhost',
                                '-rfbport', str(5900 + n), '-rfbauth', pwdatei, '-auth', auth, '-nolisten', 'tcp',
                                '-alwaysshared', '-desktop', 'pipix'],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(100):
            if vnc.poll() is not None:
                raise DesktopFehler('Der Bildschirm ist nicht gestartet.')
            try:
                socket.create_connection(('127.0.0.1', 5900 + n), timeout=1).close()
                break
            except OSError:
                time.sleep(0.3)
        else:
            web._toete(vnc)
            raise DesktopFehler('Der Bildschirm antwortet nicht.')
        umgebung = {k: v for k, v in os.environ.items() if k not in ('SESSION_MANAGER', 'DBUS_SESSION_BUS_ADDRESS', 'XDG_RUNTIME_DIR')}
        umgebung.update(DISPLAY=':%d' % n, XAUTHORITY=auth)
        umgebung.setdefault('LANG', 'C.UTF-8')
        if shutil.which('xsetroot'):               # statt des grauen Rasters, bis XFCE selbst malt
            subprocess.run(['xsetroot', '-solid', '#1c1c24'], env=umgebung, capture_output=True, timeout=20)
        sitzung = subprocess.Popen(['dbus-run-session', '--', 'startxfce4'], env=umgebung, cwd=os.path.expanduser('~'),
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        _lauf = {'vnc': vnc, 'sitzung': sitzung, 'port': 5900 + n, 'passwort': passwort, 'zuschauer': 0, 'zuletzt': time.time()}
        return passwort


def stoppen():
    global _lauf
    with _sperre:
        if not _lauf:
            return
        web._toete(_lauf['sitzung'])
        try:                                       # erst bitten: dann raeumt der Server seine Sperrdatei selbst weg
            _lauf['vnc'].terminate()
            _lauf['vnc'].wait(5)
        except (OSError, subprocess.TimeoutExpired):
            pass
        web._toete(_lauf['vnc'])
        _lauf = None


def waechter():
    while True:
        time.sleep(10)
        with _sperre:
            if _lauf and (_lauf['vnc'].poll() is not None or
                          (_lauf['zuschauer'] == 0 and time.time() - _lauf['zuletzt'] > ALLEIN)):
                stoppen()


# ---------------------------------------------------------------- WebSocket <-> VNC
def annahme(schluessel):
    return base64.b64encode(hashlib.sha1((schluessel + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()


def rahmen(daten, art=2):
    """Ein WebSocket-Rahmen vom Server (unmaskiert)."""
    n = len(daten)
    kopf = bytes([0x80 | art])
    if n < 126:
        kopf += bytes([n])
    elif n < 65536:
        kopf += bytes([126]) + n.to_bytes(2, 'big')
    else:
        kopf += bytes([127]) + n.to_bytes(8, 'big')
    return kopf + daten


def zerlegen(puffer):
    """(art, daten, rest) oder None, wenn noch nicht alles da ist. Rahmen des Browsers sind maskiert."""
    if len(puffer) < 2:
        return None
    art, n, ab = puffer[0] & 0x0F, puffer[1] & 0x7F, 2
    if not puffer[1] & 0x80:
        raise ValueError('unmaskiert')
    if n == 126:
        n, ab = int.from_bytes(puffer[2:4], 'big'), 4
    elif n == 127:
        n, ab = int.from_bytes(puffer[2:10], 'big'), 10
    if n > 1 << 20:
        raise ValueError('zu gross')
    if len(puffer) < ab + 4 + n:
        return None
    maske, daten = puffer[ab:ab + 4], puffer[ab + 4:ab + 4 + n]
    voll = (maske * (n // 4 + 1))[:n]
    klar = (int.from_bytes(daten, 'big') ^ int.from_bytes(voll, 'big')).to_bytes(n, 'big')
    return art, klar, puffer[ab + 4 + n:]


def bruecke(browser):
    """Reicht Daten zwischen dem Browser (schon als WebSocket angenommen) und dem VNC-Server durch.

    Ein einziger Faden: ein TLS-Socket darf nicht gleichzeitig aus zweien benutzt werden."""
    with _sperre:
        if not laeuft():
            return
        lauf = _lauf
        lauf['zuschauer'] += 1
    vnc = None
    try:
        vnc = socket.create_connection(('127.0.0.1', lauf['port']), timeout=10)
        browser.settimeout(30)
        puffer = b''
        while _lauf is lauf:
            wartend = isinstance(browser, ssl.SSLSocket) and browser.pending()
            bereit = select.select([browser, vnc], [], [], 0 if wartend else 2)[0]
            if vnc in bereit:
                daten = vnc.recv(32768)
                if not daten:
                    break
                browser.sendall(rahmen(daten))
            if wartend or browser in bereit:
                daten = browser.recv(65536)
                if not daten:
                    break
                puffer += daten
                while True:
                    teil = zerlegen(puffer)
                    if not teil:
                        break
                    art, klar, puffer = teil
                    if art == 8:                       # Browser macht zu
                        return
                    if art == 9:
                        browser.sendall(rahmen(klar, 10))
                    elif art in (0, 1, 2):
                        vnc.sendall(klar)
    except (OSError, ValueError):
        pass
    finally:
        if vnc:
            vnc.close()
        with _sperre:
            lauf['zuschauer'] -= 1
            lauf['zuletzt'] = time.time()
