"""Der Agent arbeitet selbst an den Mindmaps: anlegen, lesen, aendern, loeschen, zurueckholen.

Die Befehls-Abschottung bleibt dafuer zu: Dieses Werkzeug laeuft im Bot und kann nur Mindmaps. Jeder Schritt hebt den
vorigen Stand auf (denkbrett.versionen), Geloeschtes liegt im Papierkorb.
.canvas-Dateien aus Projektordnern landen von allein im Board (einsammeln)."""
import json
import os
import re
import secrets

import denkbrett
import projekt

WERKZEUG = 'mindmap'
AKTIONEN = ('liste', 'lesen', 'anlegen', 'ergaenzen', 'karte_aendern', 'karte_loeschen', 'loeschen', 'zurueckholen')
FARBEN = {'rot': '1', 'orange': '2', 'gelb': '3', 'gruen': '4', 'grün': '4', 'blau': '5', 'violett': '6', 'lila': '6'}
BREITE, LUFT_X, LUFT_Y = 300, 130, 30


def schema():
    f = lambda d: {'type': 'string', 'description': d}
    return {'type': 'function', 'function': {'name': WERKZEUG, 'description': (
        'Mindmaps im Board (Canvas) deines Menschen selbst anlegen und bearbeiten. Sie erscheinen sofort im Board und im '
        'Projekt unter „Ergebnisse“, niemand muss etwas importieren. Schreib dafuer KEINE .canvas-Dateien von Hand. '
        'anlegen/ergaenzen brauchen karten; karte_aendern/karte_loeschen brauchen karte (Anfang ihres Textes). '
        'Frueheres bleibt als Version erhalten, zurueckholen macht den letzten Schritt rueckgaengig.'),
        'parameters': {'type': 'object', 'required': ['aktion'], 'properties': {
            'aktion': {'type': 'string', 'enum': list(AKTIONEN)},
            'titel': f('Name der Mindmap'),
            'projekt': f('Nur anlegen: Projektname. Ohne Angabe das offene Projekt'),
            'karten': {'type': 'array', 'description': 'Reihenfolge von oben nach unten, Hauptkarte zuerst', 'items': {
                'type': 'object', 'required': ['text'], 'properties': {
                    'text': f('Inhalt, Markdown erlaubt, erste Zeile = Ueberschrift'),
                    'unter': f('Haengt an dieser Karte: Anfang ihres Textes (auch schon vorhandene)'),
                    'farbe': {'type': 'string', 'enum': ['rot', 'orange', 'gelb', 'gruen', 'blau', 'violett']}}}},
            'karte': f('Welche Karte: Anfang ihres Textes'),
            'text': f('Nur karte_aendern: der neue, vollstaendige Text')}}}}


def _glatt(t):
    return re.sub(r'[^a-z0-9äöüß]+', '', str(t or '').lower())


def _suche(wort, paare, was):
    """paare = [(Text, Wert)]. Genauer Treffer, sonst Anfang, sonst Teil; nur eindeutig."""
    w = _glatt(wort)
    if not w:
        raise denkbrett.Denkfehler('Welche %s? Der Name fehlt.' % was)
    for passt in (lambda n: n == w, lambda n: n.startswith(w), lambda n: w in n):
        t = [v for n, v in paare if passt(_glatt(n))]
        if len(t) == 1:
            return t[0]
        if t:
            raise denkbrett.Denkfehler('„%s“ passt auf %d %sn. Bitte genauer.' % (wort, len(t), was))
    raise denkbrett.Denkfehler('%s „%s“ finde ich nicht.' % (was, wort))


def _map(titel, liste=None):
    alle = denkbrett.liste() if liste is None else liste
    if projekt.AKTUELL:                      # gleicher Name in zwei Projekten: das offene gewinnt
        eigene = [m for m in alle if m['projekt'] == projekt.AKTUELL]
        try:
            return _suche(titel, [(m['titel'], m['id']) for m in eigene], 'Mindmap')
        except denkbrett.Denkfehler:
            pass
    return _suche(titel, [(m['titel'], m['id']) for m in alle], 'Mindmap')


def _hoehe(text):
    zeilen = sum(1 + len(z) // 36 for z in str(text).split('\n'))
    return max(90, min(900, 50 + 22 * zeilen))


def _anbauen(nodes, edges, karten):
    """Neue Karten als Baum nach rechts; vorhandene bleiben, wo sie sind."""
    if not isinstance(karten, list) or not karten:
        raise denkbrett.Denkfehler('Es fehlen Karten: karten = [{"text": "...", "unter": "..."}].')
    neu, eltern, alt = [], {}, {n['id']: n for n in nodes}
    for k in karten:
        k = k if isinstance(k, dict) else {'text': k}
        text = str(k.get('text') or '').strip()
        if not text:
            raise denkbrett.Denkfehler('Eine Karte hat keinen Text.')
        n = dict(id=secrets.token_hex(8), type='text', x=0, y=0, width=BREITE, height=_hoehe(text), text=text)
        farbe = FARBEN.get(str(k.get('farbe') or '').lower())
        if farbe:
            n['color'] = farbe
        if k.get('unter'):
            eltern[n['id']] = _suche(k['unter'], [(x.get('text') or x.get('label') or '', x['id']) for x in nodes + neu], 'Karte')
        neu.append(n)
    kinder = {}
    for n in neu:
        kinder.setdefault(eltern.get(n['id']), []).append(n)

    def platz(n):
        unten = kinder.get(n['id'], [])
        return max(n['height'] + LUFT_Y, sum(platz(u) for u in unten))

    def setze(n, x, y):
        hoch = platz(n)
        n['x'], n['y'] = round(x), round(y + (hoch - LUFT_Y - n['height']) / 2)
        for u in kinder.get(n['id'], []):
            setze(u, x + BREITE + LUFT_X, y)
            y += platz(u)

    frei = max([n['y'] + n['height'] + LUFT_Y * 2 for n in nodes], default=70)
    for n in kinder.get(None, []):
        setze(n, min([o['x'] for o in alt.values()], default=110), frei)   # links und oben liegt die Werkzeugleiste
        frei += platz(n)
    for e, unten in kinder.items():
        if e in alt:                         # an eine vorhandene Karte: rechts daneben, unter allem, was dort schon steht
            o = alt[e]
            x = o['x'] + o['width'] + LUFT_X
            y = max([n['y'] + n['height'] + LUFT_Y for n in nodes if n['x'] < x + BREITE and n['x'] + n['width'] > x], default=o['y'])
            for n in unten:
                setze(n, x, y)
                y += platz(n)
    nodes = nodes + neu
    for kind, oben in eltern.items():
        edges = edges + [dict(id=secrets.token_hex(8), fromNode=oben, toNode=kind, fromSide='right', toSide='left', toEnd='arrow')]
    return nodes, edges


def _text(m):
    namen = {n['id']: (n.get('text') or n.get('label') or n.get('url') or 'Bild') for n in m['canvas']['nodes']}
    oben = {e['toNode']: e['fromNode'] for e in m['canvas']['edges']}
    zeilen = ['Mindmap „%s“ (#%s, %d Karten):' % (m['titel'], m['projekt'] or 'Allgemein', m['karten'])]
    for k, t in namen.items():
        zeilen.append('- %s%s' % (t.replace('\n', ' / ')[:400],
                                  '   [unter: %s]' % namen[oben[k]].split('\n')[0][:60] if k in oben else ''))
    return '\n'.join(zeilen)


def _sichern(m, nodes, edges):
    return denkbrett.speichern({'id': m['id'], 'titel': m['titel'], 'projekt': m['projekt'], 'version': m['version'],
                                'ansicht': m['ansicht'], 'canvas': {'nodes': nodes, 'edges': edges}}, sichern=True)


def werkzeug(a):
    was, titel = a.get('aktion'), str(a.get('titel') or '').strip()
    try:
        if was == 'liste':
            return '\n'.join('- %s (#%s, %d Karten)' % (m['titel'], m['projekt'] or 'Allgemein', m['karten'])
                             for m in denkbrett.liste()) or 'Noch keine Mindmaps.'
        if was == 'anlegen':
            if not titel:
                return 'Fehler: titel fehlt.'
            p = projekt.finde(a.get('projekt')) if a.get('projekt') else projekt.AKTUELL
            if a.get('projekt') and not p:
                return 'Fehler: Projekt „%s“ gibt es nicht.' % a['projekt']
            if any(m['titel'].lower() == titel.lower() and m['projekt'] == p for m in denkbrett.liste()):
                return 'Fehler: „%s“ gibt es dort schon. Nimm ergaenzen oder einen anderen Titel.' % titel
            nodes, edges = _anbauen([], [], a.get('karten'))
            m = denkbrett.speichern({'titel': titel, 'projekt': p, 'canvas': {'nodes': nodes, 'edges': edges}})
            return 'Angelegt und im Board sichtbar: „%s“ (#%s), %d Karten, %d Verbindungen.' % (
                m['titel'], p or 'Allgemein', m['karten'], len(edges))
        if was == 'zurueckholen':
            try:
                k = _map(titel)
            except denkbrett.Denkfehler:
                k = _map(titel, denkbrett.papierkorb())
            m = denkbrett.wiederherstellen(k)
            return 'Zurueckgeholt: „%s“, %d Karten.' % (m['titel'], m['karten'])
        if was not in AKTIONEN:
            return 'Fehler: unbekannte Aktion. Moeglich: ' + ', '.join(AKTIONEN)
        m = denkbrett.laden(_map(titel))
        nodes, edges = m['canvas']['nodes'], m['canvas']['edges']
        if was == 'lesen':
            return _text(m)
        if was == 'loeschen':
            denkbrett.loeschen(m['id'])
            return 'Geloescht (Papierkorb): „%s“. zurueckholen macht es rueckgaengig.' % m['titel']
        if was == 'ergaenzen':
            vorher = len(nodes)
            nodes, edges = _anbauen(nodes, edges, a.get('karten'))
            _sichern(m, nodes, edges)
            return 'Ergaenzt: „%s“ hat jetzt %d Karten (%d neu).' % (m['titel'], len(nodes), len(nodes) - vorher)
        k = _suche(a.get('karte'), [(n.get('text') or n.get('label') or n.get('url') or '', n['id']) for n in nodes], 'Karte')
        if was == 'karte_loeschen':
            _sichern(m, [n for n in nodes if n['id'] != k], [e for e in edges if k not in (e['fromNode'], e['toNode'])])
            return 'Karte entfernt aus „%s“.' % m['titel']
        text = str(a.get('text') or '').strip()
        if not text:
            return 'Fehler: text fehlt.'
        n = next(n for n in nodes if n['id'] == k)
        feld = {'text': 'text', 'link': 'url'}.get(n['type'], 'label')
        n[feld] = text
        if feld == 'text':
            n['height'] = max(n['height'], _hoehe(text))
        _sichern(m, nodes, edges)
        return 'Karte geaendert in „%s“.' % m['titel']
    except (denkbrett.Denkfehler, OSError, ValueError, TypeError) as e:
        return 'Fehler: %s' % e


# ---------------------------------------------------------------- .canvas aus Projektordnern
def _merkliste():
    return os.path.join(denkbrett.ORDNER, 'denkbrett', 'importe.json')


def _lesen():
    try:
        with open(_merkliste(), encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _tauglich(d):
    """Karten, die das Board nicht kennt (Dateiverweise), werden zu Text; Kennungen werden passend gemacht."""
    ids, nodes = {}, []
    for n in d.get('nodes') or []:
        n = dict(n)
        ids[n.get('id')] = n['id'] = secrets.token_hex(8)
        if n.get('type') == 'file' and not denkbrett.bild_pfad(n.get('file')):
            n = {k: n[k] for k in ('id', 'x', 'y', 'width', 'height', 'color') if k in n} | {
                'type': 'text', 'text': '📎 ' + str(n.get('file') or 'Datei')}
        nodes.append(n)
    edges = [dict(e, id=secrets.token_hex(8), fromNode=ids.get(e.get('fromNode')), toNode=ids.get(e.get('toNode')))
             for e in d.get('edges') or []]
    return {'nodes': nodes, 'edges': edges}


def einsammeln():
    """Neue oder geaenderte .canvas-Dateien aus Projekten ins Board holen.

    Hast du die Mindmap im Board selbst veraendert, gewinnt deine Fassung; die neue Datei kommt als eigene Mindmap dazu.
    Rueckgabe: Meldungen fuer den Agenten."""
    merk, aus, anders = _lesen(), [], False
    for e in projekt.ergebnisse():
        if not e['pfad'].lower().endswith('.canvas'):
            continue
        schluessel, alt = e['projekt'] + '/' + e['pfad'], merk.get(e['projekt'] + '/' + e['pfad']) or {}
        if alt.get('ts') == e['ts']:
            continue
        anders, neu = True, dict(alt, ts=e['ts'])
        titel = os.path.splitext(os.path.basename(e['pfad']))[0][:110]
        try:
            pfad = os.path.join(projekt.ORT, e['projekt'], e['pfad'])
            if os.path.getsize(pfad) > denkbrett.MAX_JSON:
                raise ValueError('zu gross')
            with open(pfad, encoding='utf-8') as f:
                canvas = denkbrett.pruefen(_tauglich(json.load(f)))
            d = {'titel': titel, 'projekt': e['projekt'], 'canvas': canvas}
            if alt.get('id'):
                try:
                    m = denkbrett.laden(alt['id'])
                    if m['version'] == alt.get('version'):
                        d.update(id=m['id'], version=m['version'], titel=m['titel'], projekt=m['projekt'], ansicht=m['ansicht'])
                    else:
                        d['titel'] += ' (neue Fassung)'
                except denkbrett.Denkfehler:
                    pass                                    # im Board geloescht, Datei danach geaendert: neu anlegen
            m = denkbrett.speichern(d, sichern=True)
            neu.update(id=m['id'], version=m['version'])
            aus.append('Im Board: „%s“ (#%s), %d Karten.' % (m['titel'], m['projekt'], m['karten']))
        except (denkbrett.Denkfehler, OSError, ValueError, TypeError, AttributeError, KeyError) as f:
            aus.append('„%s“ konnte nicht ins Board: %s' % (titel, f))
        merk[schluessel] = neu
    if anders:
        os.makedirs(os.path.dirname(_merkliste()), mode=0o700, exist_ok=True)
        with open(_merkliste() + '.neu', 'w', encoding='utf-8') as f:
            json.dump(merk, f, ensure_ascii=False)
        os.replace(_merkliste() + '.neu', _merkliste())
    return aus
