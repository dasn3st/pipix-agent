"""Was der Mensch gerade sieht: Im Web-Chat teilt er ein Fenster („Zeigen“), der Agent holt sich bei Bedarf ein Bild.

Es wird nichts dauerhaft uebertragen: Die Seite schickt genau dann ein Einzelbild, wenn der Agent eines anfordert,
und nur, solange geteilt wird. Das Bild wird nach dem Ansehen geloescht."""
import base64
import json
import os
import secrets
import time

CONF = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
STAND = os.path.join(CONF, 'blick.json')             # schreibt nur die Weboberflaeche
WUNSCH = os.path.join(CONF, 'blick-wunsch.json')     # schreibt nur der Agent
BILD = os.path.join(CONF, 'blick.jpg')
MAX = 4 * 1024 * 1024
LEBT = 40            # Sekunden ohne Lebenszeichen der Seite = es wird nicht mehr geteilt


class KeinBlick(Exception):
    pass


def _lies(pfad):
    try:
        with open(pfad, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _schreib(pfad, roh):
    neu = pfad + '.neu'
    with open(neu, 'wb', opener=lambda p, f: os.open(p, f, 0o600)) as f:
        f.write(roh)
    os.replace(neu, pfad)


def teilt():
    d = _lies(STAND)
    return bool(d.get('an')) and time.time() - float(d.get('ts') or 0) < LEBT


def melden(an, kennung=''):
    """Lebenszeichen der Seite. Wird nicht mehr geteilt, ist auch das letzte Bild weg."""
    _schreib(STAND, json.dumps({'an': bool(an), 'ts': time.time(), 'bild': kennung}).encode())
    if not an:
        weg()


def weg():
    try:
        os.unlink(BILD)
    except OSError:
        pass


def wunsch():
    """Kennung eines offenen Bildwunsches, sonst ''."""
    d = _lies(WUNSCH)
    return str(d.get('id') or '') if time.time() - float(d.get('ts') or 0) < 30 and _lies(STAND).get('bild') != d.get('id') else ''


def annehmen(kennung, b64):
    if not kennung or kennung != wunsch():
        return 'Dieses Bild hat niemand angefordert.'
    try:
        roh = base64.b64decode(str(b64), validate=True)
    except ValueError:
        return 'Kein Bild.'
    if not roh.startswith(b'\xff\xd8\xff') or len(roh) > MAX:
        return 'Nur JPEG bis 4 MB.'
    _schreib(BILD, roh)
    melden(True, kennung)
    return ''


def holen(frist=25):
    """Ein frisches Einzelbild anfordern. Rueckgabe: Pfad."""
    if not teilt():
        raise KeinBlick('Es wird gerade kein Fenster geteilt. Bitte deinen Menschen, im Web-Chat (https-Adresse) auf '
                        '„Zeigen“ zu tippen und das Fenster auszuwaehlen. Danach rufst du das Werkzeug erneut auf.')
    weg()
    kennung = secrets.token_hex(8)
    _schreib(WUNSCH, json.dumps({'id': kennung, 'ts': time.time()}).encode())
    ende = time.time() + frist
    while time.time() < ende:
        if _lies(STAND).get('bild') == kennung and os.path.exists(BILD):
            return BILD
        time.sleep(0.4)
    raise KeinBlick('Die Seite hat kein Bild geliefert (Tab im Hintergrund oder geschlossen?).')
