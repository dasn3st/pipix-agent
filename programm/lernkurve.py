"""Zahlen fuer die Seite „Lernkurve“: Gedaechtnis, XP, Werkzeuge, Skills, Fehler, Berichte.

Liest nur. Was es nicht gibt, bleibt leer; nichts wird hochgerechnet."""
import collections
import json
import os
import re
import sqlite3
import time

CONF = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
XP_VERLAUF = os.path.join(CONF, 'xp-verlauf.json')      # {Tag: Stand am Tagesende}; schreibt der Bot
THEMEN = 5                                              # so viele Themen einzeln, der Rest zusammen


def _json(name, standard):
    try:
        with open(os.path.join(CONF, name), encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, type(standard)) else standard
    except (OSError, ValueError):
        return standard


def _zeilen(name):
    aus = []
    try:
        with open(os.path.join(CONF, name), encoding='utf-8', errors='replace') as f:
            for z in f:
                try:
                    aus.append(json.loads(z))
                except ValueError:
                    pass
    except OSError:
        pass
    return aus


def _db(name, frage):
    """Nur lesend oeffnen: die Seite darf das Gedaechtnis nie anfassen."""
    try:
        c = sqlite3.connect('file:%s?mode=ro' % os.path.join(CONF, name), uri=True, timeout=5)
        try:
            return c.execute(frage).fetchall()
        finally:
            c.close()
    except sqlite3.Error:
        return []


def _tag(ts):
    return time.strftime('%Y-%m-%d', time.localtime(float(ts or 0)))


def _spanne(tage):
    """Alle Tage vom ersten bis heute, damit Luecken als Luecken sichtbar sind."""
    if not tage:
        return []
    t, ende, aus = time.mktime(time.strptime(min(tage), '%Y-%m-%d')) + 43200, _tag(time.time()), []
    while not aus or aus[-1] < ende:
        aus.append(_tag(t))
        t += 86400
    return aus[-120:]


def xp_merken(stand):
    """Ein Wert je Tag. Ruft der Bot auf, wenn XP dazukommen."""
    d = _json('xp-verlauf.json', {})
    d[_tag(time.time())] = stand
    with open(XP_VERLAUF + '.neu', 'w', encoding='utf-8') as f:
        json.dump(d, f)
    os.replace(XP_VERLAUF + '.neu', XP_VERLAUF)


def gedaechtnis():
    je, themen = collections.defaultdict(collections.Counter), collections.Counter()
    for ts, tags in _db('erinnerung.db', 'select ts, tags from erinnerungen'):
        m = re.search(r'#([^\s,]+)', tags or '')
        thema = m.group(1).split('_')[0] if m else 'ohne Thema'
        je[_tag(ts)][thema] += 1
        themen[thema] += 1
    oben = [t for t, _ in themen.most_common() if t != 'ohne Thema'][:THEMEN]
    reihen = oben + ['Übrige'] if len(themen) > len(oben) else oben
    tage = _spanne(je)
    werte = [[je[t][r] if r != 'Übrige' else sum(n for k, n in je[t].items() if k not in oben) for t in tage] for r in reihen]
    fakten = _db('erinnerung.db', 'select count(*), sum(gueltig_bis is null) from fakten') or [(0, 0)]
    return {'tage': tage, 'reihen': reihen, 'werte': werte, 'gesamt': sum(themen.values()),
            'fakten': fakten[0][0] or 0, 'fakten_gueltig': fakten[0][1] or 0}


def aufgaben():
    """Auftraege je Tag, geklappt und nicht geklappt, aus den Reflexionen."""
    je = collections.defaultdict(lambda: [0, 0])
    for ts, ok in _db('lernen.db', 'select ts, erfolg from reflexionen'):
        je[_tag(ts)][0 if ok else 1] += 1
    tage = _spanne(je)
    return {'tage': tage, 'reihen': ['geklappt', 'nicht geklappt'],
            'werte': [[je[t][i] if t in je else 0 for t in tage] for i in (0, 1)]}


def werkzeuge():
    aus = [{'name': n, 'aufrufe': a, 'fehler': f, 'quote': round(100 * e / a, 1), 'sekunden': round(ms / a / 1000, 1)}
           for n, e, f, a, ms in _db('lernen.db', 'select tool, sum(erfolge), sum(fehler), sum(aufrufe), sum(summe_ms) '
                                                  'from tool_statistik group by tool having sum(aufrufe) > 0')]
    return sorted(aus, key=lambda w: -w['aufrufe'])


def skills_liste():
    lauf = {}
    for e in _zeilen('lernlog.jsonl'):
        if e.get('name') and e.get('aktion') in ('neu', 'verbessern'):
            s = lauf.setdefault(e['name'], {'verbessert': 0})
            if e['aktion'] == 'neu':
                s.update(ts=e.get('ts'), anlass=e.get('anlass', ''), lehre=str(e.get('lehre') or '')[:400],
                         auftrag=str(e.get('auftrag') or '')[:200])
            else:
                s['verbessert'] += 1
    d, aus = os.path.join(CONF, 'skills', 'gelernt'), []
    for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        try:
            with open(os.path.join(d, n, 'SKILL.md'), encoding='utf-8', errors='replace') as f:
                kopf = f.read(3000)
        except OSError:
            continue
        m = re.search(r'^description:\s*"?(.*?)"?\s*$', kopf, re.M)
        stand = re.search(r'"stand":\s*"(\d{4}-\d\d-\d\d)', kopf)
        s = lauf.get(n, {})
        aus.append({'name': n, 'beschreibung': (m.group(1) if m else '')[:300], 'verbessert': s.get('verbessert', 0),
                    'seit': _tag(s['ts']) if s.get('ts') else '', 'stand': stand.group(1) if stand else '',
                    'anlass': s.get('anlass', ''), 'lehre': s.get('lehre', ''), 'auftrag': s.get('auftrag', '')})
    return sorted(aus, key=lambda s: s['seit'] or s['stand'], reverse=True)


def fehler():
    """Auftraege, die nicht geklappt haben, und was daraus gelernt wurde."""
    return [{'tag': _tag(ts), 'auftrag': ' '.join(str(a or '').split())[:160], 'lehre': str(l or '')[:500]}
            for ts, a, l in _db('lernen.db', 'select ts, auftrag, lehre from reflexionen where erfolg = 0 order by ts desc limit 40')]


def berichte():
    return [{'ts': b.get('ts', 0), 'tag': _tag(b.get('ts')), 'titel': str(b.get('titel') or '')[:120], 'woerter': b.get('woerter') or 0,
             'quellen': b.get('quellen') or 0, 'anlaeufe': b.get('anlaeufe') or 0, 'maengel': len(b.get('maengel') or []),
             'dichte': round((b.get('woerter') or 0) / b['quellen']) if b.get('quellen') else None}
            for b in _json('qualitaet.json', []) if isinstance(b, dict)]


def bewertungen():
    """Sterne, die der Mensch Ergebnissen gegeben hat."""
    l = sorted((b for b in _json('bewertungen.json', {}).values() if isinstance(b, dict) and b.get('sterne')),
               key=lambda b: -b.get('ts', 0))
    return {'anzahl': len(l), 'schnitt': round(sum(b['sterne'] for b in l) / len(l), 1) if l else None,
            'liste': [{'tag': _tag(b.get('ts')), 'titel': str(b.get('titel') or '')[:120], 'sterne': b['sterne']}
                      for b in l[:100]]}


def daten():
    stand, v = _json('xp.json', {}).get('xp', 0), _json('xp-verlauf.json', {})
    tage = _spanne(v)
    level, rest = 1, max(0, int(stand or 0))
    while rest >= level * level * 50 + 50:              # gleiche Formel wie im Bot und auf dem Display
        rest -= level * level * 50 + 50
        level += 1
    return {'stand': time.time(), 'gedaechtnis': gedaechtnis(), 'aufgaben': aufgaben(), 'werkzeuge': werkzeuge(),
            'skills': skills_liste(), 'fehler': fehler(), 'berichte': berichte(), 'bewertungen': bewertungen(),
            'xp': {'stand': stand, 'level': level, 'bis': level * level * 50 + 50 - rest, 'tage': tage,
                   'werte': [v.get(t) for t in tage]}}
