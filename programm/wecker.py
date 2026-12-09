#!/usr/bin/env python3
"""Wecker, Timer und Erinnerungen fuer PIpix.

Eine gemeinsame Datei, zwei Zustaendigkeiten:
  • bot.py        — versteht den Auftrag (Sprache/Telegram) und legt Eintraege an
  • echo-bridge   — hat den Lautsprecher und klingelt zur richtigen Zeit

Daten: ~/.config/pipix/wecker.json
[{'id': 'a1b2c3d4', 'art': 'wecker'|'erinnerung', 'faellig': <unix>,
  'text': '...', 'wiederholen': bool, 'aktiv': bool, 'erstellt': <unix>,
  'geklingelt': <unix, optional>}]

Alles hier ist absichtlich ohne Abhaengigkeiten — laeuft auf dem Pi 3B+.
"""
import json
import os
import time
import uuid

ORDNER = os.path.expanduser('~/.config/pipix')
DATEI = os.path.join(ORDNER, 'wecker.json')

# Wecker wiederholen sich, bis jemand reagiert — aber nicht endlos.
MAX_WIEDERHOLUNGEN = 3
PAUSE_WIEDERHOLUNG = 12.0

ARTEN = {'wecker': 'Wecker', 'erinnerung': 'Erinnerung'}


def lesen():
    """Alle Eintraege. Kaputte/fehlende Datei = leere Liste, nie eine Ausnahme."""
    try:
        with open(DATEI) as f:
            daten = json.load(f)
        return daten if isinstance(daten, list) else []
    except Exception:
        return []


def speichern(liste):
    """Atomar schreiben, damit ein Stromausfall keine halbe Datei hinterlaesst."""
    os.makedirs(ORDNER, exist_ok=True)
    tmp = DATEI + '.neu'
    with open(tmp, 'w') as f:
        json.dump(liste, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATEI)


def neu(art, faellig, text, wiederholen=False):
    return {
        'id': uuid.uuid4().hex[:8],
        'art': art if art in ARTEN else 'wecker',
        'faellig': float(faellig),
        'text': (text or '').strip() or ARTEN.get(art, 'Wecker'),
        'wiederholen': bool(wiederholen),
        'aktiv': True,
        'erstellt': time.time(),
    }


def faellige(jetzt=None):
    """Eintraege, deren Zeit gekommen ist."""
    jetzt = jetzt or time.time()
    return [w for w in lesen() if w.get('aktiv') and float(w.get('faellig', 0)) <= jetzt]


def stelle(art, text, in_minuten=None, uhrzeit=None, wiederholen=False):
    """Legt einen Eintrag an. Rueckgabe: (eintrag, meldung) — eintrag None bei Fehler."""
    jetzt = time.time()
    art = art if art in ARTEN else 'wecker'

    if in_minuten is not None and str(in_minuten).strip() != '':
        try:
            minuten = float(str(in_minuten).replace(',', '.'))
        except (TypeError, ValueError):
            return None, 'Die Minutenangabe ist keine Zahl.'
        if minuten <= 0 or minuten > 1440:
            return None, 'Die Zeit muss zwischen 1 und 1440 Minuten liegen.'
        faellig = jetzt + minuten * 60

    elif uhrzeit:
        s = str(uhrzeit).strip().replace('.', ':').replace(' uhr', '').replace(' Uhr', '')
        if ':' not in s:
            s = s + ':00'
        try:
            stunde, minute = [int(x) for x in s.split(':')[:2]]
        except (TypeError, ValueError):
            return None, 'Die Uhrzeit habe ich nicht verstanden.'
        if not (0 <= stunde <= 23 and 0 <= minute <= 59):
            return None, 'Die Uhrzeit ist ungueltig.'
        lt = time.localtime(jetzt)
        faellig = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday,
                               stunde, minute, 0, 0, 0, -1))
        if faellig <= jetzt + 30:
            faellig += 86400.0   # Uhrzeit heute vorbei -> morgen

    else:
        return None, 'Gib entweder "in_minuten" oder "uhrzeit" an.'

    eintrag = neu(art, faellig, text, wiederholen)
    liste = lesen()
    liste.append(eintrag)
    speichern(liste)
    return eintrag, 'ok'


def loeschen(kennung=None, alle=False):
    """Loescht einen Eintrag (per id) oder alle. Rueckgabe: Anzahl."""
    liste = lesen()
    if alle:
        rest = []
    elif kennung:
        rest = [w for w in liste if w.get('id') != kennung]
    else:
        return 0
    anzahl = len(liste) - len(rest)
    speichern(rest)
    return anzahl


def beschreiben(w):
    art = ARTEN.get(w.get('art'), 'Wecker')
    try:
        wann = time.strftime('%d.%m. um %H:%M', time.localtime(float(w.get('faellig', 0))))
    except Exception:
        wann = '?'
    return f"{art} {wann}: {w.get('text', '')}".strip()


def liste_text():
    """Sprech- und lesbare Uebersicht der aktiven Eintraege."""
    liste = [w for w in lesen() if w.get('aktiv')]
    if not liste:
        return 'Keine Wecker oder Erinnerungen aktiv.'
    liste.sort(key=lambda w: float(w.get('faellig', 0)))
    return '\n'.join(f"- {beschreiben(w)} (id {w['id']})" for w in liste)


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == '--liste':
        print(liste_text())
    elif len(sys.argv) > 1 and sys.argv[1] == '--test':
        e, m = stelle('wecker', 'Testwecker', in_minuten=1, wiederholen=True)
        print(m, beschreiben(e) if e else '')
    else:
        print(__doc__)
