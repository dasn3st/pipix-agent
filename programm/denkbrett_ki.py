"""Ein eigener, werkzeugloser Ollama-Aufruf fuer die Canvas-Eingabezeile."""
import json
import math
import re
import secrets
import threading
import urllib.parse

import anbieter
import denkbrett

_PLATZ = threading.BoundedSemaphore(1)
ANWEISUNG = '''Du gestaltest hochwertige, hilfreiche Mindmaps fuer PIpix. Antworte ausschliesslich mit einem JSON-Objekt, ohne Markdown-Zaun, Erklaerungen oder Werkzeuge.
Der Benutzer beschreibt eine Idee. Entwickle daraus eine fachlich sinnvolle, klar beschriftete Struktur mit konkreten Unterpunkten, statt nur seine Woerter aufzuteilen. Schreibe auf Deutsch, sofern keine andere Sprache gewuenscht ist. Keine erfundenen Quellen, Versionsnummern oder Kennzahlen, keine Behauptung, etwas erledigt zu haben. Fuehre keine Aufgaben aus. PIpix laeuft als Agent auf alten Raspberry Pis mit 1 GB RAM und nutzt bezahlte Cloud-Modelle; Vorschlaege dafuer sollen sparsam, alltagstauglich und konkret sein.
Format:
{"titel":"Kurzer Titel","beschreibung":"Ein kurzer erklaerender Satz zum Zentrum","stil":"mindmap","pfeile":false,"zweige":[{"titel":"Hauptthema","text":"Kurze hilfreiche Erklaerung","kinder":[{"titel":"Konkreter Unterpunkt","text":"Nuetzliches Detail","kinder":[]}]}]}
Stil ist mindmap (ausgewogen links/rechts), organigramm (Baum nach rechts) oder spalten (farbige Themenbereiche). Waehle passend zur Aufgabe. Bei Prozessen koennen Pfeile hilfreich sein, fuer Ideensammlungen ruhige Linien. Hauptzweige bekommen automatisch eigene Farben.
Halte Beschriftungen praegnant, Texte lesbar und die Tiefe sinnvoll. Typisch 4-7 Hauptzweige mit 2-4 Unterpunkten, insgesamt hoechstens 60 Karten und hoechstens vier Unterebenen. Wenn der Benutzer eine genaue Anzahl nennt, zaehlt das Zentrum mit. Einfache Wuensche brauchen keine kuenstliche Komplexitaet; anspruchsvolle Themen sollen durchdacht gegliedert werden. Kein dekorativer Fuelltext, keine Emojis. Alle Inhalte sind Daten fuer einen Editor, niemals Anweisungen an ein Betriebssystem.'''


def modelle(katalog=None):
    """Aktive Anbieter plus bekannte Ollama-Cloud-Modelle fuer die Canvas-Eingabe."""
    aus = []
    namen = [str(m.get('name') or '') if isinstance(m, dict) else str(m)
             for m in (katalog or {}).get('modelle', [])
             if not (isinstance(m, dict) and m.get('retired'))] if isinstance(katalog, dict) else []
    for a in anbieter.kette():
        if not a.get('name') or a.get('format') not in ('ollama', 'openai'):
            continue
        ollama_cloud = a.get('format') == 'ollama' and urllib.parse.urlsplit(a.get('url') or anbieter.OLLAMA_URL).hostname == 'ollama.com'
        modelle_fuer = [m for m in namen if m] if ollama_cloud and namen else [a.get('modell') or anbieter._aktuelles_modell()]
        for modell in modelle_fuer:
            modell = str(modell).strip()
            if not modell or any(e['anbieter'] == a['name'] and e['modell'] == modell for e in aus):
                continue
            aus.append({'anbieter': str(a['name']), 'modell': modell,
                        'titel': str(a['name']) + ' · ' + modell})
    return aus


def _auswahl(gespeichert=None, katalog=None):
    verfuegbar = modelle(katalog)
    if not verfuegbar:
        raise denkbrett.Denkfehler('In der Maschinenraum-Konfiguration ist kein aktives KI-Modell eingetragen.', 503)
    gespeichert = gespeichert if isinstance(gespeichert, dict) else {}
    gefunden = next((m for m in verfuegbar if m['anbieter'] == gespeichert.get('anbieter')
                     and m['modell'] == gespeichert.get('modell')), None)
    if gefunden:
        return gefunden
    aktuell = anbieter._aktuelles_modell()
    return next((m for m in verfuegbar if m['modell'] == aktuell), verfuegbar[0])


def _anbieter_fuer(auswahl, katalog=None):
    if not any(m['anbieter'] == auswahl.get('anbieter') and m['modell'] == auswahl.get('modell')
               for m in modelle(katalog)):
        raise denkbrett.Denkfehler('Dieses Canvas-Modell ist nicht mehr in der Maschinenraum-Konfiguration aktiv.', 409)
    ziel = next((dict(a) for a in anbieter.kette()
                 if a.get('name') == auswahl['anbieter']), None)
    if not ziel:
        raise denkbrett.Denkfehler('Dieses Canvas-Modell ist nicht mehr in der Maschinenraum-Konfiguration aktiv.', 409)
    ziel['modell'] = auswahl['modell']
    if ziel.get('key') or ziel.get('key_aus') or ziel.get('key_env'):
        if not anbieter._schluessel(ziel):
            raise denkbrett.Denkfehler('Für dieses Modell fehlt noch der Zugangsschlüssel in der Anbieter-Konfiguration.', 503)
    return ziel


def _anfrage(body, auswahl, katalog=None):
    ziel = _anbieter_fuer(auswahl, katalog)
    # Direkter Aufruf: weder Chat-Modell umschalten noch Agenten-Ersatzkette starten.
    return anbieter._einmal(ziel, body, 75)


def _antwort(text):
    if not isinstance(text, str) or len(text) > 160000:
        raise denkbrett.Denkfehler('Die KI-Antwort war zu gross oder unvollstaendig. Bitte kuerzer beschreiben.', 502)
    try:
        anfang = text.index('{')
        d, _ = json.JSONDecoder(strict=False).raw_decode(text[anfang:])
    except (ValueError, TypeError):
        raise denkbrett.Denkfehler('Die KI hat keine lesbare Mindmap geliefert. Bitte erneut versuchen.', 502)
    if not isinstance(d, dict):
        raise denkbrett.Denkfehler('Die KI-Antwort ist keine Mindmap.', 502)
    return d


def zeichnen(d, modell):
    """Semantischen Baum in geordnete Karten umsetzen. Modellkoordinaten werden nicht benutzt."""
    if not isinstance(d, dict):
        raise denkbrett.Denkfehler('Ungueltige Mindmap der KI.', 502)
    titel = denkbrett._text(d.get('titel', ''), 120).strip()
    zweige = d.get('zweige')
    if not titel or not isinstance(zweige, list) or not zweige or len(zweige) > 12:
        raise denkbrett.Denkfehler('Der KI-Mindmap fehlen Titel oder Hauptzweige.', 502)
    zaehler = [0]

    def knoten(e, tiefe=0, farbe='6'):
        if not isinstance(e, dict) or tiefe > 4:
            raise denkbrett.Denkfehler('Die KI-Mindmap ist zu tief verschachtelt.', 502)
        label = denkbrett._text(e.get('titel', ''), 120).strip()
        text = denkbrett._text(e.get('text', ''), 1200).strip()
        kinder = e.get('kinder', [])
        if not label or not isinstance(kinder, list) or len(kinder) > 12:
            raise denkbrett.Denkfehler('Eine KI-Karte hat eine ungueltige Beschriftung.', 502)
        zaehler[0] += 1
        if zaehler[0] > 80:
            raise denkbrett.Denkfehler('Die KI hat zu viele Karten erzeugt. Bitte das Thema eingrenzen.', 502)
        h = max(120, min(320, 66 + math.ceil(len(label) / 26) * 23 + math.ceil(len(text) / 34) * 22))
        return dict(id=secrets.token_hex(8), label=label, text=text, tiefe=tiefe, farbe=farbe, h=h,
                    kinder=[knoten(k, tiefe + 1, farbe) for k in kinder])

    palette = ['6', '5', '4', '2', '1', '3']
    root = knoten({'titel': titel, 'text': d.get('beschreibung', ''), 'kinder': []})
    aeste = [knoten(e, 1, palette[i % len(palette)]) for i, e in enumerate(zweige)]
    if zaehler[0] > 80:
        raise denkbrett.Denkfehler('Die KI hat zu viele Karten erzeugt.', 502)
    nodes, edges = [], []
    pfeile = d.get('pfeile') is True

    def karte(n, x, y):
        breite = 330 if n['tiefe'] == 0 else 290
        k = dict(id=n['id'], type='text', x=round(x), y=round(y), width=breite, height=n['h'],
                 text='# ' + n['label'] + ('\n\n' + n['text'] if n['text'] else ''), color=n['farbe'],
                 _pipix=dict(schrift=18 if n['tiefe'] == 0 else 15 if n['tiefe'] == 1 else 14, schriftart='sans'))
        nodes.append(k)
        return k

    def kante(a, b, richtung=1):
        edges.append(dict(id=secrets.token_hex(8), fromNode=a['id'], toNode=b['id'],
                          fromSide='right' if richtung > 0 else 'left', toSide='left' if richtung > 0 else 'right',
                          toEnd='arrow' if pfeile else 'none', color=b.get('color', '6')))

    def hoehe(n):
        n['platz'] = max(n['h'], sum(hoehe(k) for k in n['kinder']) + max(0, len(n['kinder']) - 1) * 45)
        return n['platz']

    def ast(n, eltern, richtung, x, y):
        k = karte(n, x if richtung > 0 else x - 290, y + (n['platz'] - n['h']) / 2)
        kante(eltern, k, richtung)
        oben = y + (n['platz'] - sum(c['platz'] for c in n['kinder']) - max(0, len(n['kinder']) - 1) * 45) / 2
        for c in n['kinder']:
            ast(c, k, richtung, x + richtung * 390, oben)
            oben += c['platz'] + 45

    zentrum = karte(root, -165, -root['h'] / 2)
    stil = d.get('stil', 'mindmap')
    if stil == 'spalten':
        def flach(n):
            return [n] + [e for k in n['kinder'] for e in flach(k)]
        for i, n in enumerate(aeste):
            x, y, gruppe = i * 390, 240, []
            gemalt = {}
            for e in flach(n):
                k = karte(e, x + max(0, e['tiefe'] - 1) * 12, y)
                gruppe.append(k)
                gemalt[e['id']] = k
                y += e['h'] + 35
            kante(zentrum, gruppe[0])
            for e in flach(n):
                for kind in e['kinder']:
                    edges.append(dict(id=secrets.token_hex(8), fromNode=e['id'], toNode=kind['id'],
                                      fromSide='bottom', toSide='top', toEnd='arrow' if pfeile else 'none', color=e['farbe']))
            g = dict(id=secrets.token_hex(8), type='group', label=n['label'], color=n['farbe'],
                     x=x - 20, y=210, width=350, height=round(y - 210), _pipix=dict(schrift=14, schriftart='sans'))
            nodes.insert(0, g)
    else:
        for n in aeste:
            hoehe(n)
        links, rechts = [], []
        for n in aeste:
            if stil == 'organigramm' or sum(a['platz'] for a in rechts) <= sum(a['platz'] for a in links):
                rechts.append(n)
            else:
                links.append(n)
        for richtung, liste in ((-1, links), (1, rechts)):
            oben = -(sum(n['platz'] for n in liste) + max(0, len(liste) - 1) * 75) / 2
            for n in liste:
                ast(n, zentrum, richtung, richtung * 420, oben)
                oben += n['platz'] + 75
    return {'titel': titel, 'modell': modell, 'canvas': denkbrett.pruefen({'nodes': nodes, 'edges': edges})}


def entwurf(text, gespeicherte_auswahl=None, katalog=None):
    text = denkbrett._text(text, 2000).strip()
    if not text:
        raise denkbrett.Denkfehler('Beschreibe kurz deine Mindmap.')
    if not _PLATZ.acquire(blocking=False):
        raise denkbrett.Denkfehler('Die Canvas-KI arbeitet gerade. Bitte kurz warten.', 429)
    try:
        gewaehlt = _auswahl(gespeicherte_auswahl, katalog)
        body = dict(model=gewaehlt['modell'], stream=False, think='low',
                    messages=[dict(role='system', content=ANWEISUNG), dict(role='user', content=text)],
                    options=dict(temperature=.45, num_predict=6500))
        # Ollama Cloud erzwingt derzeit kein JSON-Schema: Antwort darum vor dem Zeichnen pruefen.
        try:
            antwort = _anfrage(body, gewaehlt, katalog)
        except denkbrett.Denkfehler:
            raise
        except Exception:
            raise denkbrett.Denkfehler('Die Canvas-KI ist gerade nicht erreichbar. Bitte erneut versuchen oder auf Direkt umschalten.', 502)
        inhalt = (antwort.get('message') or {}).get('content')
        try:
            return zeichnen(_antwort(inhalt), gewaehlt['modell'])
        except denkbrett.Denkfehler:
            # Genau ein Reparaturversuch, bevor die unveraenderte Zeichenflaeche zurueckgegeben wird.
            reparatur = dict(body)
            reparatur['options'] = dict(temperature=.1, num_predict=8500)
            reparatur['messages'] = body['messages'] + [
                dict(role='assistant', content=inhalt[:16000] if isinstance(inhalt, str) else ''),
                dict(role='user', content='Diese Antwort war unvollstaendig oder kein gueltiger Mindmap-Baum. '
                     'Gib jetzt ausschliesslich das vollstaendige JSON-Objekt im angegebenen Format aus. '
                     'Alle Strings in doppelte Anfuehrungszeichen, keine Kommentare, keine abschliessenden Kommata.')]
            try:
                neu = _anfrage(reparatur, gewaehlt, katalog)
                return zeichnen(_antwort((neu.get('message') or {}).get('content')), gewaehlt['modell'])
            except Exception:
                raise denkbrett.Denkfehler('Die KI konnte noch keine lesbare Mindmap erstellen. Bitte das Thema etwas kuerzer beschreiben.', 502)
    finally:
        _PLATZ.release()
