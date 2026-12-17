#!/usr/bin/env python3
"""Board fuer Auftraege aus dem Browser: offen -> arbeit -> fertig. Web und Bot schreiben beide, darum mit Sperre."""
import contextlib
import fcntl
import json
import os
import re
import secrets
import time

ORDNER = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
SPALTEN = ('offen', 'arbeit', 'fertig')


def _datei():
    return os.path.join(ORDNER, 'kanban.json')


def lesen():
    try:
        with open(_datei(), encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except Exception:
        return []


@contextlib.contextmanager
def aendern():
    """Liste holen, veraendern lassen, am Stueck zurueckschreiben."""
    os.makedirs(ORDNER, exist_ok=True)
    with open(_datei() + '.lock', 'w') as sperre:
        fcntl.flock(sperre, fcntl.LOCK_EX)
        karten = lesen()
        yield karten
        with open(_datei() + '.neu', 'w', encoding='utf-8') as f:
            json.dump(karten[-200:], f, ensure_ascii=False)
        os.chmod(_datei() + '.neu', 0o600)
        os.replace(_datei() + '.neu', _datei())


def _finde(karten, kennung):
    return next((k for k in karten if k.get('id') == kennung), None)


def merke(kennung, **felder):
    """Zusatzfelder einer Karte setzen; laeuft sie gerade, bleibt sie wie sie ist."""
    with aendern() as karten:
        k = _finde(karten, kennung)
        if not k or k['spalte'] == 'arbeit':
            return False
        k.update(felder)
    return True


# Der Planmodus haengt seinen Stand an jede Antwort: auf einer Karte hat der nichts verloren
FUSSTEXT = re.compile(r'\n\s*(?:[-*_]{3,}\s*\n\s*)?(?:[#*_>\s]|📋|📌)*Stand des Plans\s*:.*\Z', re.S | re.I)


def neu(text, **mehr):
    text = FUSSTEXT.sub('', str(text or '').strip()).strip()[:2000]
    while text.lower().startswith('[voice]'):
        text = text[7:].strip()
    if not text or text.startswith('/'):
        return None
    karte = {'id': secrets.token_hex(6), 'text': text, 'spalte': 'offen', 'ts': time.time(), 'ergebnis': '', **mehr}
    with aendern() as karten:
        karten.append(karte)
    return karte


def setze(kennung, spalte=None, ergebnis=None):
    with aendern() as karten:
        k = _finde(karten, kennung)
        if not k:
            return False
        if spalte in SPALTEN:
            k['spalte'] = spalte
        if ergebnis is not None:
            k['ergebnis'] = str(ergebnis)[:4000]
        k['ts'] = time.time()
    return True


def loesche(kennung):
    with aendern() as karten:
        k = _finde(karten, kennung)
        if k:
            karten.remove(k)
    return bool(k)


def starte(kennung):
    """Karte an PIpix geben: Datei in die Inbox, Karte nach 'arbeit'. Laeuft sie schon, passiert nichts."""
    with aendern() as karten:
        k = _finde(karten, kennung)
        if not k or k['spalte'] == 'arbeit':
            return False
        k.update(spalte='arbeit', ergebnis='', ts=time.time())
        inbox = os.path.join(ORDNER, 'inbox')
        os.makedirs(inbox, exist_ok=True)
        pfad = os.path.join(inbox, '%d-auftrag-%s' % (time.time_ns(), kennung))
        with open(pfad + '.neu', 'w', encoding='utf-8') as f:
            f.write(k['text'])
        os.replace(pfad + '.neu', pfad + '.txt')
    return True
