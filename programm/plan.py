#!/usr/bin/env python3
"""Plaene: damit der Agent von allein arbeitet.

Bisher begann jede Arbeit mit einer Frage. Ein Plan ist ein Auftrag mit Zeitpunkt:
taeglich um 07:00 ein Briefing, jede Stunde eine Seite pruefen, einmalig in 20 Minuten.

Gespeichert in ~/.config/pipix/plan.json:
[{'id','text','art','auftrag','zeit','minuten','taeglich','naechste','aktiv','zuletzt'}]

  art='briefing'  -> der Bot baut sein Briefing und meldet es
  art='auftrag'   -> der Text geht durch den normalen Agenten-Ablauf

Faellige Plaene werden vom Bot in seiner Hauptschleife abgearbeitet — also nur,
wenn er gerade nichts anderes tut. Damit gibt es keine zwei Aufgaben gleichzeitig.
"""
import json
import os
import time
import uuid

ORDNER = os.path.expanduser('~/.config/pipix')
DATEI = os.path.join(ORDNER, 'plan.json')
ARTEN = ('briefing', 'auftrag')


def lesen():
    try:
        with open(DATEI) as f:
            daten = json.load(f)
        return daten if isinstance(daten, list) else []
    except Exception:
        return []


def speichern(liste):
    try:
        os.makedirs(ORDNER, exist_ok=True)
        tmp = DATEI + '.neu'
        with open(tmp, 'w') as f:
            json.dump(liste, f, ensure_ascii=False, indent=1)
        os.replace(tmp, DATEI)
    except Exception:
        pass


def _naechster_zeitpunkt(jetzt, zeit=None, minuten=None):
    """Naechster Faelligkeitszeitpunkt aus Uhrzeit oder Abstand."""
    if minuten:
        return jetzt + float(minuten) * 60
    if zeit:
        s = str(zeit).strip().replace('.', ':')
        if ':' not in s:
            s += ':00'
        try:
            stunde, minute = [int(x) for x in s.split(':')[:2]]
        except Exception:
            return jetzt + 3600
        lt = time.localtime(jetzt)
        ts = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, stunde, minute, 0, 0, 0, -1))
        if ts <= jetzt + 30:
            ts += 86400
        return ts
    return jetzt + 3600


def anlegen(text, art='auftrag', zeit=None, minuten=None, auftrag=None):
    """Plan anlegen. Rueckgabe: (eintrag, meldung)."""
    text = (text or '').strip()
    if not text:
        return None, 'Der Plan braucht einen Namen.'
    art = art if art in ARTEN else 'auftrag'
    if art == 'auftrag' and not (auftrag or text):
        return None, 'Ein Auftrag braucht einen Text.'
    jetzt = time.time()
    eintrag = {
        'id': uuid.uuid4().hex[:8],
        'text': text[:120],
        'art': art,
        'auftrag': (auftrag or text)[:400],
        'zeit': zeit or '',
        'minuten': float(minuten) if minuten else 0,
        'taeglich': bool(zeit),
        'naechste': _naechster_zeitpunkt(jetzt, zeit, minuten),
        'aktiv': True,
        'zuletzt': 0,
        'erstellt': jetzt,
    }
    liste = lesen()
    liste.append(eintrag)
    speichern(liste)
    return eintrag, 'ok'


def faellige(jetzt=None):
    jetzt = jetzt or time.time()
    return [p for p in lesen() if p.get('aktiv') and float(p.get('naechste', 0)) <= jetzt]


def erledigt(kennung, ergebnis=''):
    """Nach dem Lauf: naechsten Zeitpunkt setzen oder abschalten."""
    jetzt = time.time()
    liste = lesen()
    for p in liste:
        if p.get('id') != kennung:
            continue
        p['zuletzt'] = jetzt
        p['letztes_ergebnis'] = str(ergebnis)[:300]
        if p.get('taeglich') or p.get('minuten'):
            p['naechste'] = _naechster_zeitpunkt(jetzt, p.get('zeit'), p.get('minuten'))
        else:
            p['aktiv'] = False
    speichern(liste)


def loeschen(kennung=None, alle=False):
    liste = lesen()
    if alle:
        rest = []
    elif kennung:
        rest = [p for p in liste if p.get('id') != kennung]
    else:
        return 0
    anzahl = len(liste) - len(rest)
    speichern(rest)
    return anzahl


def beschreiben(p):
    art = 'Briefing' if p.get('art') == 'briefing' else 'Auftrag'
    if p.get('taeglich'):
        wann = 'taeglich %s' % p.get('zeit')
    elif p.get('minuten'):
        wann = 'alle %.0f min' % float(p.get('minuten'))
    else:
        wann = 'einmalig'
    try:
        naechste = time.strftime('%d.%m. %H:%M', time.localtime(float(p.get('naechste', 0))))
    except Exception:
        naechste = '?'
    return '%s %s — %s (naechste: %s)' % (art, p.get('id'), p.get('text'), naechste) \
        if p.get('aktiv') else '[inaktiv] %s %s — %s' % (art, p.get('id'), p.get('text'))


def liste_text():
    liste = lesen()
    if not liste:
        return 'Keine Plaene angelegt.'
    liste.sort(key=lambda p: (not p.get('aktiv'), float(p.get('naechste', 0))))
    return '\n'.join('- ' + beschreiben(p) for p in liste)


def anzahl():
    return sum(1 for p in lesen() if p.get('aktiv'))


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == '--liste':
        print(liste_text())
    elif len(sys.argv) > 1 and sys.argv[1] == '--test':
        e, m = anlegen('Test-Briefing', 'briefing', minuten=1)
        print(m, beschreiben(e) if e else '')
    elif len(sys.argv) > 1 and sys.argv[1] == '--leeren':
        print(loeschen(alle=True), 'geloescht')
    else:
        print(__doc__)
