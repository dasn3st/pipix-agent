#!/usr/bin/env python3
"""Das Arsenal: was der Agent kann — und was davon er wirklich benutzt.

Das Display zeigt daraus ein Regal hinter dem Avatar. Dunkel = noch nie benutzt,
Farbe = freigeschaltet, heller Punkt = oft benutzt. So waechst das Bild mit dem
Agenten, ohne dass jemand es pflegen muss.

Datenquellen (alle lokal, alle fehlertolerant):
    lernen.db       -> tool_statistik (echte Aufrufe: erfolge, fehler, dauer)
    lernen.db       -> techniken, reflexionen
    gedaechtnis.db  -> skills (gelernte Ablaeufe)
    erinnerung.db   -> Fakten, Seiten, Erinnerungen

Wichtig fuer den Pi 3B+: `stand()` oeffnet die Datenbanken nur beim Aufruf und
liefert einen hash. Das Display zeichnet nur neu, wenn sich der hash aendert.
"""
import os
import sqlite3

ORDNER = os.path.expanduser('~/.config/pipix')

# Kategorien und ihre Farben — an die Display-Palette angelehnt
KATEGORIEN = {
    'recon':   ('Recon',   '#5096eb'),
    'web':     ('Web',     '#ff8c42'),
    'exploit': ('Exploit', '#cc4040'),
    'wissen':  ('Wissen',  '#1a8a4f'),
    'sprache': ('Stimme',  '#a87ddc'),
    'system':  ('System',  '#dfa032'),
}

# Das Repertoire. Reihenfolge = Reihenfolge im Regal.
WERKZEUGE = [
    ('nmap_scan',         'nmap', 'recon'),
    ('netz_geraete',      'netz', 'recon'),
    ('shell_readonly',    'sh',   'recon'),
    ('searchsploit',      'spl',  'exploit'),
    ('befunde_liste',     'find', 'exploit'),
    ('read_file',         'read', 'system'),
    ('list_dir',          'ls',   'system'),
    ('system_status',     'sys',  'system'),
    ('telegram_senden',   'tg',   'system'),
    ('gedaechtnis_suche', 'such', 'wissen'),
    ('wissen_merken',     'fakt', 'wissen'),
    ('aufgaben',          'aufg', 'wissen'),
    ('briefing',          'brf',  'wissen'),
    ('memos_holen',       'memo', 'sprache'),
    ('wecker_stellen',    'wck',  'sprache'),
    ('wecker_liste',      'wcl',  'sprache'),
    ('wecker_loeschen',   'wcx',  'sprache'),
]


ICON_GRUPPEN = [
    ('nmap', 'recon',   ['nmap_scan']),
    ('netz', 'recon',   ['netz_geraete']),
    ('sh',   'recon',   ['shell_readonly']),
    ('web',  'web',     ['web_suche', 'wikipedia', 'github_suche', 'seite_lesen']),
    ('spl',  'exploit', ['searchsploit']),
    ('find', 'exploit', ['befunde_liste']),
    ('read', 'system',  ['read_file']),
    ('ls',   'system',  ['list_dir']),
    ('sys',  'system',  ['system_status']),
    ('tg',   'system',  ['telegram_senden']),
    ('such', 'wissen',  ['gedaechtnis_suche']),
    ('fakt', 'wissen',  ['wissen_merken']),
    ('aufg', 'wissen',  ['aufgaben']),
    ('brf',  'wissen',  ['briefing']),
    ('memo', 'sprache', ['memos_holen']),
    ('wck',  'sprache', ['wecker_stellen', 'wecker_liste', 'wecker_loeschen']),
    # Das Herz gehoert keinem Werkzeug: es zeigt, dass der Agent lebt.
    ('herz', 'system',  []),
]


def _db(name):
    pfad = os.path.join(ORDNER, name)
    if not os.path.exists(pfad):
        return None
    try:
        c = sqlite3.connect(pfad, timeout=3)
        c.row_factory = sqlite3.Row
        return c
    except Exception:
        return None


def _tool_statistik():
    """{tool: (erfolge, fehler)} aus lernen.db."""
    werte = {}
    c = _db('lernen.db')
    if c is None:
        return werte
    try:
        for r in c.execute('SELECT tool, SUM(erfolge) AS e, SUM(fehler) AS f '
                           'FROM tool_statistik GROUP BY tool'):
            werte[r['tool']] = (int(r['e'] or 0), int(r['f'] or 0))
    except Exception:
        pass
    finally:
        c.close()
    return werte


def _zaehle(name, tabelle):
    c = _db(name)
    if c is None:
        return 0
    try:
        return int(c.execute('SELECT COUNT(*) FROM ' + tabelle).fetchone()[0])
    except Exception:
        return 0
    finally:
        c.close()


def _gedaechtnis():
    """Fakten, Seiten, Erinnerungen — ohne harte Abhaengigkeit zum Modul."""
    werte = {'fakten': 0, 'seiten': 0, 'erinnerungen': 0}
    c = _db('erinnerung.db')
    if c is None:
        return werte
    try:
        werte['fakten'] = int(c.execute(
            'SELECT COUNT(*) FROM fakten WHERE gueltig_bis IS NULL').fetchone()[0])
        werte['seiten'] = int(c.execute('SELECT COUNT(*) FROM seiten').fetchone()[0])
        werte['erinnerungen'] = int(c.execute('SELECT COUNT(*) FROM erinnerungen').fetchone()[0])
    except Exception:
        pass
    finally:
        c.close()
    return werte


def _aufgaben_offen():
    c = _db('erinnerung.db')
    if c is None:
        return 0
    try:
        return int(c.execute('SELECT COUNT(*) FROM aufgaben WHERE erledigt IS NULL').fetchone()[0])
    except Exception:
        return 0
    finally:
        c.close()


def _wecker_aktiv():
    """Aktive Wecker/Erinnerungen aus der Wecker-Datei (ohne Import des Moduls)."""
    import json
    pfad = os.path.join(ORDNER, 'wecker.json')
    try:
        with open(pfad) as f:
            liste = json.load(f)
        return sum(1 for w in liste if w.get('aktiv'))
    except Exception:
        return 0


def _herzschlag():
    """Sekunden seit dem letzten Lebenszeichen des Bots (-1 = unbekannt)."""
    import json
    import time
    pfad = os.path.join(ORDNER, 'online.json')
    try:
        with open(pfad) as f:
            return max(0.0, time.time() - float(json.load(f).get('zeit', 0)))
    except Exception:
        return -1.0


def _skill_namen(limit=8):
    """Namen der Skills (SKILL.md) — fuer das Buecherregal im Zimmer, meistgenutzte zuerst."""
    try:
        import skills
        bil = skills.bilanz()
        z = sorted(skills.liste(), key=lambda s: -bil.get(s['name'], {}).get('genutzt', 0))
        if z:
            return [s['name'] for s in z[:limit]]
    except Exception:
        pass
    c = _db('gedaechtnis.db')
    if c is None:
        return []
    try:
        rows = c.execute('SELECT name FROM skills ORDER BY genutzt DESC, erstellt DESC LIMIT ?',
                         (limit,)).fetchall()
        return [r['name'] for r in rows]
    except Exception:
        return []
    finally:
        c.close()


def stand():
    """Kompletter Arsenal-Zustand fuer das Display."""
    stats = _tool_statistik()
    werkzeuge = []
    freigeschaltet = 0
    for name, kurz, kat in WERKZEUGE:
        erfolge, fehler = stats.get(name, (0, 0))
        benutzt = erfolge > 0
        if benutzt:
            freigeschaltet += 1
        # Glanzstufen: 1 = benutzt, 2 = geuebt, 3 = oft genutzt
        gluehen = 0 if not benutzt else (3 if erfolge >= 20 else (2 if erfolge >= 5 else 1))
        werkzeuge.append({
            'name': name, 'kurz': kurz, 'kategorie': kat,
            'farbe': KATEGORIEN[kat][1], 'erfolge': erfolge, 'fehler': fehler,
            'benutzt': benutzt, 'gluehen': gluehen,
        })

    ged = _gedaechtnis()
    try:
        import skills as _sk
        skills = len(_sk.liste()) or _zaehle('gedaechtnis.db', 'skills')
    except Exception:
        skills = _zaehle('gedaechtnis.db', 'skills')
    techniken = _zaehle('lernen.db', 'techniken')
    reflexionen = _zaehle('lernen.db', 'reflexionen')

    # Icons fuers Regal: 15 Bilder, teils mehrere Werkzeuge pro Bild
    icons = []
    for name, kat, tools in ICON_GRUPPEN:
        erfolge = sum(stats.get(t, (0, 0))[0] for t in tools)
        aktiv = erfolge > 0
        icons.append({
            'name': name, 'kategorie': kat, 'farbe': KATEGORIEN[kat][1],
            'erfolge': erfolge, 'aktiv': aktiv, 'tools': tools,
            'glanz': 0 if not aktiv else (3 if erfolge >= 20 else (2 if erfolge >= 5 else 1)),
        })

    # Das Herz: rot und glaenzend, solange das Lebenszeichen frisch ist
    herz = _herzschlag()
    lebt = 0 <= herz <= 120
    for ic in icons:
        if ic['name'] == 'herz':
            ic['aktiv'] = lebt
            ic['glanz'] = 3 if lebt else 0
            ic['erfolge'] = 0
            ic['tools'] = []
            ic['herz_sekunden'] = round(herz, 1)
    # Erfahrung: grobe Summe aus allem, was der Agent wirklich getan hat
    xp = (sum(w['erfolge'] for w in werkzeuge) * 2 + skills * 5
          + techniken * 3 + ged['fakten'] * 2 + ged['seiten'] * 4)

    return {
        'werkzeuge': werkzeuge,
        'icons': icons,
        'aktiv': sum(1 for i in icons if i['aktiv']),
        'gesamt_icons': len(icons),
        'freigeschaltet': freigeschaltet,
        'gesamt': len(WERKZEUGE),
        'skills': skills,
        'techniken': techniken,
        'reflexionen': reflexionen,
        'fakten': ged['fakten'],
        'seiten': ged['seiten'],
        'erinnerungen': ged['erinnerungen'],
        'aufgaben': _aufgaben_offen(),
        'wecker': _wecker_aktiv(),
        'herz': _herzschlag(),
        'skill_namen': _skill_namen(),
        'xp': xp,
        'hash': f"{sum(1 for i in icons if i['aktiv'])}/{len(icons)}|{skills}|{techniken}|"
                f"{ged['fakten']}|{ged['seiten']}|{ged['erinnerungen']}|"
                f"{_aufgaben_offen()}|{_wecker_aktiv()}|"
                f"{','.join(_skill_namen())}|"
                f"{sum(w['erfolge'] for w in werkzeuge)}",
    }


if __name__ == '__main__':
    import json
    s = stand()
    print(json.dumps({k: v for k, v in s.items() if k != 'werkzeuge'}, ensure_ascii=False, indent=1))
    print('\nRegal:')
    for w in s['werkzeuge']:
        balken = '█' * w['gluehen'] + '·' * (3 - w['gluehen'])
        print(f"  {w['kurz']:<5} {balken} {KATEGORIEN[w['kategorie']][0]:<8} {w['erfolge']:>3}x")
