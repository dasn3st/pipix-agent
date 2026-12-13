#!/usr/bin/env python3
"""Eingang-Automatik: Post im ~/austausch/eingang wird von allein verarbeitet, ohne Notiz, ohne Auftrag.
Dazu zwei Briefings am Tag, die das gesammelte Material noch einmal durchgehen.

Einstellungen: ~/.config/pipix/eingang_auto.json
  {"aktiv": true, "ruhe": "23-7", "briefings": ["08:00", "18:00"], "ruhe_sekunden": 25}
Nur Standardbibliothek. Der Bot ruft faellige_post() und faelliges_briefing() im Leerlauf.
"""
import json
import os
import time

import post

ORDNER = os.path.expanduser('~/.config/pipix')
DATEI = os.path.join(ORDNER, 'eingang_auto.json')
STAND = os.path.join(ORDNER, 'eingang_auto_stand.json')
STANDARD = {'aktiv': True, 'ruhe': '23-7', 'briefings': ['08:00', '18:00'], 'ruhe_sekunden': 25}

AUFTRAG_POST = (
    'NEUE POST im Eingang (der Nutzer hat sie per Chrome-Erweiterung oder Abgleich geschickt, ohne Notiz). '
    'Leg sofort los, ohne Rueckfrage: 1) post(aktion="liste"), dann jede Datei VOLLSTAENDIG lesen '
    '(lange Dateien in allen Teilen, bis nichts mehr "NICHT FERTIG GELESEN" meldet). '
    '2) Pro Datei: Art, Kernthemen als Ueberschriften mit je 2-5 Stichpunkten aus dem Inhalt, Offenes. '
    'Gleiche oder fast gleiche Dateien zusammenfassen und das sagen. '
    '3) Wichtiges mit wissen_merken ablegen. '
    '4) Ende: was daraus fuer ihn folgt (1-3 Punkte, was du als Naechstes tun wuerdest). '
    'Nichts senden, nichts loeschen. Kurz, kein Drama.')

AUFTRAG_BRIEFING = (
    'BRIEFING (%s). Geh das Material seit dem letzten Briefing noch einmal durch: neue Post und Gelesenes '
    '(~/austausch/gelesen, letzte 12 Stunden), neues Wissen, offene Aufgaben. Verbinde Zusammenhaenge, '
    'nenne die 3 wichtigsten Punkte, was liegen geblieben ist und was du ihm vorschlaegst. '
    'Max. 15 Zeilen, direkt, ohne Quellenbloecke.')


def _json(pfad, std):
    try:
        with open(pfad, encoding='utf-8') as f:
            d = dict(std)
            d.update(json.load(f))
            return d
    except Exception:
        return dict(std)


def einstellungen():
    return _json(DATEI, STANDARD)


def _speichere(stand):
    try:
        os.makedirs(ORDNER, exist_ok=True)
        with open(STAND + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(stand, f)
        os.replace(STAND + '.tmp', STAND)
    except OSError:
        pass


def in_ruhe(ruhe, jetzt=None):
    try:
        a, b = [int(x) % 24 for x in str(ruhe).split('-')]
    except Exception:
        return False
    h = time.localtime(jetzt or time.time()).tm_hour
    if a == b:
        return False
    return a <= h < b if a < b else (h >= a or h < b)


def _board_art(kopf):
    """'gleich'/'merken' fuer alles, was aus der Chrome-Erweiterung kommt, sonst ''."""
    zeilen = kopf.split('\n')[1:]
    art = next((z[7:].strip() for z in zeilen if z.startswith('Board: ')), '')
    if art in ('gleich', 'merken'):
        return art
    return 'gleich' if any(z.startswith('Geschickt: ') and z.endswith('aus Chrome') for z in zeilen) else ''


def _fuers_board(name, pfad):
    """Gehoert die Datei zu einer Board-Post? Dann fasst die alte Automatik sie nicht an."""
    md = pfad.rsplit('.', 1)[0] + '.md'
    try:
        with open(md, encoding='utf-8', errors='replace') as f:
            return bool(_board_art(f.read(6000).split('\n## ')[0]))
    except OSError:
        return False


def board_posts(jetzt=None):
    """Post mit 'Board: ...' im Kopf wird zur Karte (auch in der Ruhezeit, das kostet noch nichts).
    Gibt [(kartentext, gleich_bearbeiten, notiz)] zurueck und merkt sich die Dateien, damit die Automatik sie laesst.
    Gezaehlt wird nur der Kopf vor dem ersten '## ': dahinter steht fremder Text."""
    jetzt = jetzt or time.time()
    stand = _json(STAND, {'versucht': [], 'briefing': ''})
    versucht = set(stand.get('versucht') or [])
    neu = []
    for n, p in post._neu():
        try:
            neu.append((n, p, int(os.path.getmtime(p))))
        except OSError:
            continue
    aus, erledigt = [], []
    for n, p, m in neu:
        if not n.endswith('.md') or '%s@%d' % (n, m) in versucht or jetzt - m < 8:
            continue
        try:
            with open(p, encoding='utf-8', errors='replace') as f:
                kopf = f.read(6000).split('\n## ')[0]
                f.seek(0)
                ganz = f.read(6000)
        except OSError:
            continue
        art = _board_art(kopf)
        if art not in ('gleich', 'merken'):
            continue
        notiz = ''
        if '\n## Notiz des Nutzers\n' in ganz:
            notiz = ' '.join(ganz.split('\n## Notiz des Nutzers\n', 1)[1].split('\n## ')[0].split('\n\nScreenshot (ganze Seite):')[0].split())[:600]
        stamm = n[:-3]
        dazu = [(x, t) for x, _, t in neu if x.rsplit('.', 1)[0] == stamm]
        text = 'Post aus Chrome: lies %s mit post und bearbeite sie.' % ', '.join(x for x, _ in dazu)
        aus.append((text + (' Meine Notiz: ' + notiz if notiz else ''), art == 'gleich', notiz))
        erledigt += dazu
    if erledigt:
        versucht_merken(erledigt)
    return aus


def faellige_post(jetzt=None):
    """Liste der Dateinamen, die neu, fertig kopiert (still seit ruhe_sekunden) und noch nicht versucht sind.
    Jede Datei (Name+Aenderungszeit) wird hoechstens einmal angegangen: keine Endlosschleife."""
    jetzt = jetzt or time.time()
    d = einstellungen()
    if not d.get('aktiv') or in_ruhe(d.get('ruhe'), jetzt):
        return []
    stand = _json(STAND, {'versucht': [], 'briefing': ''})
    versucht = set(stand.get('versucht') or [])
    reif = []
    for n, p in post._neu():
        try:
            m = os.path.getmtime(p)
        except OSError:
            continue
        if jetzt - m < int(d.get('ruhe_sekunden') or 25):
            continue            # wird eventuell noch kopiert
        if '%s@%d' % (n, m) in versucht or _fuers_board(n, p):
            continue
        reif.append((n, m))
    return reif


def versucht_merken(dateien):
    stand = _json(STAND, {'versucht': [], 'briefing': ''})
    v = list(stand.get('versucht') or [])
    v += ['%s@%d' % (n, m) for n, m in dateien]
    stand['versucht'] = v[-200:]
    _speichere(stand)


def faelliges_briefing(jetzt=None):
    """Uhrzeit-Text (z. B. '08:00'), wenn ein Briefing-Zeitpunkt erreicht und noch nicht gelaufen ist, sonst ''."""
    jetzt = jetzt or time.time()
    d = einstellungen()
    if not d.get('aktiv'):
        return ''
    lt = time.localtime(jetzt)
    heute = time.strftime('%Y-%m-%d', lt)
    stand = _json(STAND, {'versucht': [], 'briefing': ''})
    for zeit in sorted(d.get('briefings') or []):
        try:
            h, m = [int(x) for x in zeit.split(':')]
        except Exception:
            continue
        marke = '%s %s' % (heute, zeit)
        # nur das zuletzt erreichte, noch nicht erledigte; nicht nachholen, wenn es schon > 3 h her ist
        if (lt.tm_hour, lt.tm_min) >= (h, m) and (lt.tm_hour * 60 + lt.tm_min) - (h * 60 + m) <= 180 \
                and marke > str(stand.get('briefing') or ''):
            return zeit
    return ''


def briefing_erledigt(zeit, jetzt=None):
    stand = _json(STAND, {'versucht': [], 'briefing': ''})
    stand['briefing'] = '%s %s' % (time.strftime('%Y-%m-%d', time.localtime(jetzt or time.time())), zeit)
    _speichere(stand)
