#!/usr/bin/env python3
"""Schaufenster: das Gedaechtnis in zwei Formaten.

Markdown fuer den Agenten, HTML zum Stoebern — als Paar im Vault, mit festen Namen,
damit nichts zumuellt:

  gedaechtnis-wissen     Wissensseiten und Fakten
  gedaechtnis-aufgaben   offene und erledigte Aufgaben
  gedaechtnis-memos      ausgewertete Sprachmemos

(Uebergaben und Wochenbuendel legt uebergabe.py selbst als Paar ab.)
Gebaut wird nur, wenn sich am Inhalt etwas geaendert hat. Kein Modell, kein Netz.
"""
import hashlib
import json
import os
import re
import time

import bericht
import erinnerung
import struktur

STAND = os.path.expanduser('~/.config/pipix/schaufenster.json')
VAULT = bericht.ORDNER


def _datum(ts, form='%d.%m.%Y'):
    return time.strftime(form, time.localtime(ts)) if ts else ''


def _eine_zeile(text):
    return ' '.join(str(text or '').split())


# Innenleben der Automatik: bleibt im Gedaechtnis, gehoert aber nicht auf deine Seiten
INTERN = re.compile(r'w(ä|ae)chter|\bAnker\b', re.I)


def wissen_md():
    teile = []
    for s in erinnerung.seiten_liste(limit=30):
        seite = erinnerung.seite_holen(s['name']) or {}
        inhalt = str(seite.get('inhalt') or '').strip()
        if inhalt and not INTERN.search(str(s.get('titel') or s['name'])):
            inhalt = '\n'.join(z for z in inhalt.split('\n') if not INTERN.search(z))
            # Ueberschriften in der Seite eine Ebene tiefer, damit jede Seite ein Abschnitt bleibt
            inhalt = '\n'.join('##' + z if z.startswith('#') else z for z in inhalt.split('\n'))
            teile.append('## %s\n\n%s' % (_eine_zeile(s.get('titel') or s['name']), inhalt))
    fakten = [f for f in erinnerung.fakten_holen(limit=60) if not INTERN.search(f['aussage'])]
    if fakten:
        teile.append('## Fakten\n\n' + '\n'.join('- ' + _eine_zeile(f['aussage']) for f in fakten))
    return '\n\n'.join(teile)


def aufgaben_md():
    alle = [a for a in erinnerung.aufgaben_liste(nur_offene=False, limit=500) if not INTERN.search(a['text'])]
    offen = [a for a in alle if not a.get('erledigt')]
    fertig = sorted((a for a in alle if a.get('erledigt')), key=lambda a: a['erledigt'], reverse=True)[:30]

    def zeile(a, zusatz=''):
        return '- %s%s' % (_eine_zeile(a['text']), zusatz)

    teile = []
    termine = [a for a in offen if a['text'].startswith('TERMIN: ')]
    rest = [a for a in offen if not a['text'].startswith('TERMIN: ')]
    if rest:
        teile.append('## Offen\n\n' + '\n'.join(
            zeile(a, ' (bis %s)' % _datum(a['faellig']) if a.get('faellig') else '') for a in rest))
    if termine:
        teile.append('## Termine\n\n' + '\n'.join(
            zeile(dict(a, text=a['text'][8:]), ' (%s)' % _datum(a['faellig']) if a.get('faellig') else '')
            for a in termine))
    if fertig:
        teile.append('## Erledigt\n\n' + '\n'.join(zeile(a, ' (%s)' % _datum(a['erledigt'])) for a in fertig))
    return '\n\n'.join(teile)


def memos_md(anzahl=20):
    try:
        with open(struktur.CACHE_DATEI, encoding='utf-8') as f:
            cache = json.load(f)
    except Exception:
        return ''
    teile = []
    for schluessel in sorted(cache, reverse=True)[:anzahl]:      # "JJJJ-MM-TT.md HH:MM:SS"
        e = cache[schluessel]
        tag, zeit = schluessel.split('.md ', 1) if '.md ' in schluessel else (schluessel, '')
        punkte = ['**%s**' % _eine_zeile(e.get('zusammenfassung'))] if e.get('zusammenfassung') else []
        for art, titel in (('aufgaben', 'Aufgabe'), ('termine', 'Termin'), ('notizen', 'Notiz')):
            for p in e.get(art) or []:
                text = p if isinstance(p, str) else p.get('text', '')
                wann = '' if isinstance(p, str) else p.get('wann', '')
                punkte.append('- %s: %s%s' % (titel, _eine_zeile(text), ' (%s)' % wann if wann else ''))
        if punkte:
            teile.append('## %s, %s Uhr\n\n%s' % ('.'.join(reversed(tag.split('-'))), zeit[:5], '\n'.join(punkte)))
    return '\n\n'.join(teile)


SEITEN = (
    ('gedaechtnis-wissen', 'Was ich weiß', 'Wissensseiten und Fakten', 'Wissen', wissen_md),
    ('gedaechtnis-aufgaben', 'Was ansteht', 'Aufgaben, Termine, Erledigtes', 'Aufgaben', aufgaben_md),
    ('gedaechtnis-memos', 'Deine Memos', 'Gesprochen, sortiert, nachlesbar', 'Memos', memos_md),
)


def aktualisieren(saeubern=lambda t: t):
    """Geaenderte Seitenpaare neu bauen. Rueckgabe: Namen der gebauten Seiten."""
    try:
        with open(STAND) as f:
            stand = json.load(f)
    except Exception:
        stand = {}
    gebaut = []
    for name, titel, unter, rubrik, inhalt_fn in SEITEN:
        inhalt = saeubern(inhalt_fn())
        if not inhalt:
            continue
        marke = hashlib.sha256(inhalt.encode()).hexdigest()
        if stand.get(name) == marke and os.path.exists(os.path.join(VAULT, name + '.html')):
            continue
        e = bericht.bauen(titel, inhalt, untertitel=unter, ordner=VAULT, mit_bildern=False,
                          rubrik=rubrik, name=name)
        for pfad in (e['md'], e['html']):
            os.chmod(pfad, 0o600)
        stand[name] = marke
        gebaut.append(name)
    if gebaut:
        os.makedirs(os.path.dirname(STAND), exist_ok=True)
        with open(STAND + '.neu', 'w') as f:
            json.dump(stand, f)
        os.replace(STAND + '.neu', STAND)
    return gebaut


if __name__ == '__main__':
    print('gebaut:', ', '.join(aktualisieren()) or 'nichts Neues')
