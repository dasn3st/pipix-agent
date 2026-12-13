"""Auftraege, die nicht zu Ende gekommen sind, damit man sie in der Weboberflaeche fertigstellen kann.
Ein Auftrag wird beim Start vorgemerkt und bei Erfolg wieder gestrichen. So fallen auch Abstuerze
und Neustarts auf: der vormerkende Prozess lebt dann nicht mehr."""
import json
import os
import secrets
import time

ORDNER = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
DATEI = os.path.join(ORDNER, 'unfertig.json')
WEITER = 'Bring diesen Auftrag zu Ende (nutze, was du dazu schon hast): '


def kern(text):
    text = str(text or '').strip()
    while text.startswith(WEITER):
        text = text[len(WEITER):].strip()
    return text[:2000]


def _lade():
    try:
        with open(DATEI, encoding='utf-8') as f:
            return [e for e in json.load(f) if isinstance(e, dict) and e.get('text')]
    except (OSError, ValueError, TypeError):
        return []


def _sichere(liste):
    os.makedirs(ORDNER, exist_ok=True)
    with open(DATEI + '.neu', 'w', encoding='utf-8') as f:
        json.dump(liste[-20:], f, ensure_ascii=False)
    os.replace(DATEI + '.neu', DATEI)


def _laeuft(pid):
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def beginn(auftrag):
    t = kern(auftrag)
    if len(t) < 30:                     # "hallo", "weiter", "ja": nichts, was man nachholen muesste
        return
    liste = [e for e in _lade() if e['text'] != t]
    _sichere(liste + [{'id': secrets.token_hex(6), 'text': t, 'ts': time.time(), 'laeuft': os.getpid()}])


def ende(auftrag, fertig):
    t, liste = kern(auftrag), _lade()
    if not any(e['text'] == t for e in liste):
        return
    if fertig:
        liste = [e for e in liste if e['text'] != t]
    else:
        for e in liste:
            if e['text'] == t:
                e.update(laeuft=0, ts=time.time())
    _sichere(liste)


def liste():
    return sorted(({'id': e['id'], 'text': e['text'], 'ts': e['ts']} for e in _lade()
                   if not _laeuft(e.get('laeuft'))), key=lambda e: -e['ts'])


def finde(kennung):
    return next((e for e in _lade() if e.get('id') == kennung), None)


def loesche(kennung):
    _sichere([e for e in _lade() if e.get('id') != kennung])
