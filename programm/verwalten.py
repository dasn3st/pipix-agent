"""Projekte und Chats verwalten: umbenennen, beschreiben, verschieben, loeschen.
Dieselben Funktionen nutzen das Menue in der Web-Oberflaeche und der Agent. Geloeschtes wandert in den Papierkorb."""
import json
import os
import re
import shutil
import time

import abschottung
import bericht
import gespraech
import kanban
import projekt

WERKZEUG = 'ordnung'
AKTIONEN = ('liste', 'projekt_umbenennen', 'projekt_beschreiben', 'projekt_loeschen', 'chat_neu', 'chat_umbenennen',
            'chat_verschieben', 'chat_loeschen', 'ergebnis_verschieben', 'karte_zuordnen', 'nachricht_verschieben')
ABSCHNITTE = ('Ziel', 'Regeln', 'Stand')


def schema():
    text = ('Projekte, Chats, Ergebnisse und Board-Karten verwalten, wenn der Mensch das sagt (auch gesprochen). '
            'Neues Projekt anlegen: projekt_starten. Immer DIREKT dieses Werkzeug nehmen, nicht erst Dateien, Post oder '
            'Listen ansehen: „loesch Projekt X“ = projekt_loeschen (das Ja holt es selbst), „schieb die (wartende) Post/Karte '
            'ins Projekt X“ = karte_zuordnen (ziel = Stichwort der Karte oder „Post“, neu = X), „verschieb den Chat …“ = '
            'chat_verschieben (ziel = Chat-Titel, auch ungefaehr), „schieb die letzte Nachricht / das Briefing nach X“ = '
            'nachricht_verschieben (ziel = „letzte“ oder ein Stueck Text). '
            'aktion: ' + ', '.join(AKTIONEN))
    f = lambda d: {'type': 'string', 'description': d}
    return {'type': 'function', 'function': {'name': WERKZEUG, 'description': text, 'parameters': {
        'type': 'object', 'required': ['aktion'], 'properties': {
            'aktion': {'type': 'string', 'enum': list(AKTIONEN)},
            'ziel': f('Was: Projektname, Chat-Titel, Ergebnis-Titel oder Text der Karte'),
            'neu': f('Neuer Name/Titel, Ziel-Projekt (oder "Allgemein") oder neuer Text'),
            'abschnitt': f('Nur projekt_beschreiben: Ziel, Regeln oder Stand')}}}}


def glatt(x):
    x = re.sub(r'^\s*(#|hashtag\s+|(das\s+|den\s+)?(projekt|chat)\s+)', '', str(x or ''), flags=re.I)
    return re.sub(r'[^a-z0-9äöüß]+', '', x.lower())


def _eins(wort, paare, genau=False):
    """paare = [(Suchtext, Wert)]. Nur ein eindeutiger Treffer zaehlt."""
    w = glatt(wort)
    if not w:
        return None
    for passt in ((lambda n: n == w),) + (() if genau else ((lambda n: w in n),)):
        t = list(dict.fromkeys(v for n, v in paare if passt(glatt(n))))
        if t:
            return t[0] if len(t) == 1 else None
    return None


def projekt_finde(name, genau=False, allgemein=False):
    if allgemein and glatt(name) in ('allgemein', 'ohne', 'keins'):
        return ''
    return _eins(name, [(n, n) for n in projekt.liste()], genau)


def chat_finde(wort, genau=False):
    alle = [(c, n) for n in [''] + projekt.liste() for c in projekt.chats(n)]
    if any(c['id'] == wort for c, _ in alle):
        return wort
    return _eins(wort, [(c['titel'], c['id']) for c, _ in alle] + [(c['tag'], c['id']) for c, _ in alle], genau)


def _karte_datei():
    return os.path.join(abschottung.CONF, 'berichte_projekt.json')


def _zettel(alt, neu):
    """Projektfeld in Chats, Auswahl, Berichten, Verlauf und Board mitziehen. neu None = Projekt ist weg."""
    chats = projekt._lies(projekt.CHATS)
    weg = {k: v for k, v in chats.items() if v.get('projekt') == alt}
    for k in weg:
        if neu is None:
            del chats[k]
        else:
            chats[k]['projekt'] = neu
    projekt._schreib(projekt.CHATS, chats)
    m = projekt._lies(projekt.MERKER)
    for kanal, n in (m.get('kanal') or {}).items():
        if n == alt:
            m['kanal'][kanal] = neu or ''
            if neu is None:
                m.setdefault('chat', {})[kanal] = ''
    projekt._schreib(projekt.MERKER, m)
    zu = projekt._lies(_karte_datei())
    berichte = [k for k, v in zu.items() if v == alt]
    for k in berichte:
        if neu is None:
            del zu[k]
        else:
            zu[k] = neu
    projekt._schreib(_karte_datei(), zu)
    with kanban.aendern() as karten:
        for k in karten:
            if k.get('projekt') == alt:
                if neu is None:
                    del k['projekt']
                    k.update(geprueft=k['text'], ergebnis='Das Projekt wurde gelöscht. Wähl ein neues.')
                else:
                    k['projekt'] = neu
    if neu is not None and os.path.exists(gespraech.DATEI):
        zeilen = []
        with open(gespraech.DATEI, encoding='utf-8', errors='replace') as f:
            for z in f:
                try:
                    e = json.loads(z)
                    if e.get('projekt') == alt:
                        e['projekt'] = neu
                        z = json.dumps(e, ensure_ascii=False) + '\n'
                except ValueError:
                    pass
                zeilen.append(z)
        with open(gespraech.DATEI + '.neu', 'w', encoding='utf-8') as f:
            f.writelines(zeilen)
        os.chmod(gespraech.DATEI + '.neu', 0o600)
        os.replace(gespraech.DATEI + '.neu', gespraech.DATEI)
    for modul, feld in ((projekt, 'AKTUELL'), (gespraech, 'PROJEKT'), (bericht, 'PROJEKT')):
        if getattr(modul, feld, '') == alt:
            setattr(modul, feld, neu or '')
    return weg, berichte


def umbenennen(alt, neu):
    a, n = projekt_finde(alt), projekt.sauber(neu)
    if not a:
        return 'Fehler: Dieses Projekt gibt es nicht. Vorhanden: ' + ', '.join(projekt.liste())
    if not n or glatt(n) == 'allgemein':
        return 'Fehler: Diesen Namen kann ich nicht verwenden.'
    if n != a and (projekt.finde(n) or os.path.lexists(os.path.join(projekt.ORT, n))) and n.lower() != a.lower():
        return 'Fehler: #%s gibt es schon.' % n
    os.rename(os.path.join(projekt.ORT, a), os.path.join(projekt.ORT, n))
    md = os.path.join(projekt.ORT, n, 'PROJEKT.md')
    if os.path.isfile(md) and not os.path.islink(md):
        with open(md, encoding='utf-8') as f:
            t = f.read()
        with open(md, 'w', encoding='utf-8') as f:
            f.write(t.replace('# %s\n' % a, '# %s\n' % n, 1))
    _zettel(a, n)
    return '#%s heißt jetzt #%s.' % (a, n)


def loeschen(name):
    a = projekt_finde(name, genau=True)
    if not a:
        return 'Fehler: Dieses Projekt gibt es nicht.'
    korb = os.path.join(projekt.ORT + '-papierkorb', '%s-%d' % (a, time.time()))
    os.makedirs(os.path.dirname(korb), exist_ok=True)
    shutil.move(os.path.join(projekt.ORT, a), korb)
    chats, berichte = _zettel(a, None)
    with open(korb + '.json', 'w', encoding='utf-8') as f:
        json.dump({'projekt': a, 'chats': chats, 'berichte': berichte}, f, ensure_ascii=False)
    return '#%s liegt im Papierkorb. Seine Ergebnisse findest du unter Allgemein.' % a


def beschreibung(name):
    a = projekt_finde(name, genau=True)
    if not a:
        return None
    try:
        with open(os.path.join(projekt.ORT, a, 'PROJEKT.md'), encoding='utf-8') as f:
            return f.read(60000)
    except OSError:
        return projekt.VORLAGE % a


def beschreibung_schreiben(name, text):
    a = projekt_finde(name, genau=True)
    md = a and os.path.join(projekt.ORT, a, 'PROJEKT.md')
    if not a or os.path.islink(md):
        return 'Fehler: Dieses Projekt gibt es nicht.'
    with open(md, 'w', encoding='utf-8') as f:
        f.write(str(text)[:60000])
    return 'Beschreibung von #%s gespeichert.' % a


def beschreiben(name, abschnitt, text):
    a = projekt_finde(name)
    titel = next((x for x in ABSCHNITTE if x.lower() == str(abschnitt or 'Ziel').strip().lower()), None)
    if not a or not titel or not str(text).strip():
        return 'Fehler: Projekt, Abschnitt (Ziel, Regeln, Stand) und Text angeben.'
    md = beschreibung(a)
    teil = '## %s\n%s\n\n' % (titel, str(text).strip()[:4000])
    neu, n = re.subn(r'^## %s[ \t]*\n.*?(?=^## |\Z)' % titel, lambda m: teil, md, count=1, flags=re.M | re.S)
    beschreibung_schreiben(a, neu if n else md.rstrip() + '\n\n' + teil)
    return '%s von #%s ist eingetragen.' % (titel, a)


def chat_aendern(wort, titel=None, ziel=None, weg=False):
    k = chat_finde(wort, genau=weg)
    if not k:
        return 'Fehler: Ich finde diesen Chat nicht eindeutig.'
    chats = projekt._lies(projekt.CHATS)
    c = chats.get(k)
    alt_titel = c.get('titel') or 'Neuer Chat'
    if weg:
        korb = projekt.ORT + '-papierkorb'
        os.makedirs(korb, exist_ok=True)
        with open(os.path.join(korb, 'chat-%s.json' % k), 'w', encoding='utf-8') as f:
            json.dump({k: c}, f, ensure_ascii=False)
        del chats[k]
    if titel:
        c['titel'] = ' '.join(str(titel).split())[:60]
    if ziel is not None:
        p = projekt_finde(ziel, allgemein=True)
        if p is None:
            return 'Fehler: Ziel-Projekt nicht gefunden.'
        c['projekt'] = p
        if os.path.exists(gespraech.DATEI):
            zeilen = []
            with open(gespraech.DATEI, encoding='utf-8', errors='replace') as f:
                for z in f:
                    try:
                        e = json.loads(z)
                        if e.get('chat') == k:
                            e['projekt'] = p
                            z = json.dumps(e, ensure_ascii=False) + '\n'
                    except ValueError:
                        pass
                    zeilen.append(z)
            with open(gespraech.DATEI + '.neu', 'w', encoding='utf-8') as f:
                f.writelines(zeilen)
            os.chmod(gespraech.DATEI + '.neu', 0o600)
            os.replace(gespraech.DATEI + '.neu', gespraech.DATEI)
    projekt._schreib(projekt.CHATS, chats)
    if weg:
        return 'Chat „%s“ liegt im Papierkorb.' % alt_titel
    if ziel is not None:
        return 'Chat „%s“ liegt jetzt in #%s.' % (alt_titel, c['projekt'] or 'Allgemein')
    return 'Chat heißt jetzt „%s“.' % c['titel']


def ergebnis_verschieben(titel, ziel):
    paare = []
    try:
        for n in os.listdir(bericht.ORDNER):
            if n.endswith('.md'):
                with open(os.path.join(bericht.ORDNER, n), encoding='utf-8', errors='replace') as f:
                    paare.append((f.readline().lstrip('# ').strip(), n[:-3]))
    except OSError:
        pass
    stamm, p = _eins(titel, paare), projekt_finde(ziel, allgemein=True)
    if not stamm or p is None:
        return 'Fehler: Ergebnis oder Projekt nicht eindeutig gefunden.'
    zu = projekt._lies(_karte_datei())
    zu[stamm] = p
    projekt._schreib(_karte_datei(), zu)
    return 'Ergebnis liegt jetzt in #%s.' % (p or 'Allgemein')


def karte_zuordnen(wort, ziel):
    karten = [k for k in kanban.lesen() if k.get('spalte') == 'offen']
    wartend = [k for k in karten if k.get('post') and 'projekt' not in k]
    kennung = _eins(wort, [(k['text'], k['id']) for k in karten]) or (wartend[0]['id'] if len(wartend) == 1 else None)
    p = projekt_finde(ziel, allgemein=True)
    if not kennung or p is None:
        return 'Fehler: Karte oder Projekt nicht eindeutig. Wartende Karten: ' + '; '.join(k['text'][-80:] for k in wartend)
    kanban.merke(kennung, projekt=p, chat='', ergebnis='')
    k = next(k for k in karten if k['id'] == kennung)
    if k.get('gleich'):
        kanban.starte(kennung)
    return 'Karte gehört jetzt zu #%s.' % (p or 'Allgemein')


def _verlauf_aendern(fn):
    """fn(liste) aendert die Eintraege; Rueckgabe wird durchgereicht."""
    eintraege = []
    if os.path.exists(gespraech.DATEI):
        with open(gespraech.DATEI, encoding='utf-8', errors='replace') as f:
            for z in f:
                try:
                    eintraege.append(json.loads(z))
                except ValueError:
                    pass
    aus = fn(eintraege)
    with open(gespraech.DATEI + '.neu', 'w', encoding='utf-8') as f:
        f.writelines(json.dumps(e, ensure_ascii=False) + '\n' for e in eintraege)
    os.chmod(gespraech.DATEI + '.neu', 0o600)
    os.replace(gespraech.DATEI + '.neu', gespraech.DATEI)
    return aus


def _umhaengen(e, p, chat=''):
    herkunft = e.get('aus', e.get('chat', '') if not e.get('projekt') else None)
    e.pop('projekt', None); e.pop('chat', None); e.pop('aus', None)
    if p:
        e['projekt'] = p
        if chat:
            e['chat'] = chat
        if herkunft is not None:
            e['aus'] = herkunft
    elif herkunft:
        e['chat'] = herkunft


def nachricht_verschieben(wahl, ziel, mit_antwort=True):
    """wahl = Zeitstempel, ein Stueck Text oder 'letzte'. Die Antwort darauf zieht mit."""
    tag = projekt.aus_tag('#' + str(ziel).lstrip('#'))
    p, chat = tag if tag else (projekt_finde(ziel, allgemein=True), '')
    if p is None:
        p = projekt.neuer_tag('#' + str(ziel).lstrip('#'))
        if not p:
            return 'Fehler: Projekt nicht gefunden.'
    def tun(l):
        i = None
        if isinstance(wahl, (int, float)):
            i = next((n for n, e in enumerate(l) if abs(e.get('ts', 0) - wahl) < 1e-4), None)
        else:
            du = [n for n, e in enumerate(l) if e.get('rolle') == 'du']
            if str(wahl).strip().lower() in ('letzte', 'die letzte', 'letzte nachricht', ''):
                i = du[-2] if len(du) > 1 else None      # die letzte ist der Befehl selbst
            else:
                w = glatt(wahl)
                i = next((n for n in reversed(du[:-1]) if w and w in glatt(l[n].get('text'))), None)
        if i is None:
            return None
        gruppe = [l[i]]
        if mit_antwort and l[i].get('rolle') == 'du':
            for e in l[i + 1:]:
                if e.get('rolle') == 'du':
                    break
                gruppe.append(e)
        for e in gruppe:
            _umhaengen(e, p, chat)
        return l[i]
    e = _verlauf_aendern(tun)
    if not e:
        return 'Fehler: Diese Nachricht finde ich nicht.'
    if p and len(str(e.get('text'))) > 600:
        projekt.ablegen(p, e['text'])
    titel = next((c['tag'] for c in projekt.chats(p) if c['id'] == chat), '') if chat else ''
    return 'Nachricht liegt jetzt in #%s%s.' % (p or 'Allgemein', '_' + titel if titel else '')


def nachricht_bearbeiten(ts, text):
    """Text aendern; steht danach ein #Projekt drin, wird die Nachricht dorthin sortiert."""
    text = str(text or '').strip()[:6000]
    if not text:
        return 'Fehler: Text fehlt.'
    def tun(l):
        e = next((e for e in l if abs(e.get('ts', 0) - ts) < 1e-4), None)
        if e is None:
            return None
        alt, e['text'] = e.get('text', ''), text
        return alt, e.get('projekt', '')
    r = _verlauf_aendern(tun)
    if not r:
        return 'Fehler: Diese Nachricht finde ich nicht.'
    alt = r[0]
    erste = text.split('\n', 1)[0]
    vorher = projekt.aus_tag(alt, anlegen=False)
    tag = projekt.aus_tag(text)
    ziel = None
    if tag and tag != vorher:
        titel = next((c['tag'] for c in projekt.chats(tag[0]) if c['id'] == tag[1]), '') if tag[1] else ''
        ziel = (tag[0] or 'Allgemein') + ('_' + titel if titel and tag[0] else '')
    elif not tag:
        ziel = projekt.neuer_tag(erste) or None
    if ziel:
        return nachricht_verschieben(ts, ziel, mit_antwort=False)
    return 'Gespeichert.'


def vormerken(kanal, art, ziel):
    """Loeschen erst nach dem Ja des Menschen."""
    wert = projekt_finde(ziel, genau=True) if art == 'projekt' else chat_finde(ziel, genau=True)
    if not wert:
        return 'Fehler: Ich finde %s nicht eindeutig. Vorhanden: %s' % (ziel, ', '.join(projekt.liste()))
    d = projekt._lies(projekt.MERKER)
    d.setdefault('loeschen', {})[kanal] = {'art': art, 'ziel': wert, 'ts': time.time()}
    projekt._schreib(projekt.MERKER, d)
    name = '#' + wert if art == 'projekt' else '„%s“' % (projekt._lies(projekt.CHATS).get(wert) or {}).get('titel', ziel)
    return ('Noch nicht geloescht. Frag den Menschen: „%s wirklich löschen? Antworte mit: ja, löschen“' % name)


def bestaetigt(kanal, text):
    """Antwort auf die Loeschfrage. None = es war keine Antwort darauf."""
    d = projekt._lies(projekt.MERKER)
    offen = (d.get('loeschen') or {}).pop(kanal, None)
    if not offen:
        return None
    projekt._schreib(projekt.MERKER, d)
    t = ' '.join(str(text).lower().replace(',', ' ').split()).strip(' .!')
    if time.time() - offen['ts'] > 600:
        return None
    if re.match(r'^(ja|jo|jup|ja bitte|bitte)?\s*(bitte\s+)?(lösch(e|en)?( es| ihn| das)?)$|^(ja|jo|jup|ja bitte|ja klar|ja mach)$', t):
        return loeschen(offen['ziel']) if offen['art'] == 'projekt' else chat_aendern(offen['ziel'], weg=True)
    if re.match(r'^(nein|nee|nö|stopp|abbrechen|doch nicht|lieber nicht)\b', t):
        return 'Gut, nichts gelöscht.'
    return None


def werkzeug(a, kanal):
    aktion, ziel, neu = a.get('aktion'), str(a.get('ziel') or ''), str(a.get('neu') or '')
    try:
        if aktion == 'liste':
            return projekt.tagliste()
        if aktion == 'projekt_umbenennen':
            return umbenennen(ziel, neu)
        if aktion == 'projekt_beschreiben':
            return beschreiben(ziel, a.get('abschnitt'), neu)
        if aktion == 'projekt_loeschen':
            return vormerken(kanal, 'projekt', ziel)
        if aktion == 'chat_neu':
            p = projekt_finde(ziel, allgemein=True)
            if p is None:
                return 'Fehler: Projekt nicht gefunden.'
            k = projekt.neuer_chat(p)
            projekt.chat_benennen(k, neu or 'Neuer Chat')
            projekt.waehle(kanal, p, k)
            return 'Neuer Chat „%s“ in #%s.' % (neu or 'Neuer Chat', p or 'Allgemein')
        if aktion == 'chat_umbenennen':
            return chat_aendern(ziel, titel=neu)
        if aktion == 'chat_verschieben':
            return chat_aendern(ziel, ziel=neu)
        if aktion == 'chat_loeschen':
            return vormerken(kanal, 'chat', ziel)
        if aktion == 'ergebnis_verschieben':
            return ergebnis_verschieben(ziel, neu)
        if aktion == 'nachricht_verschieben':
            return nachricht_verschieben(ziel, neu)
        if aktion == 'karte_zuordnen':
            return karte_zuordnen(ziel, neu)
        return 'Fehler: unbekannte Aktion. Moeglich: ' + ', '.join(AKTIONEN)
    except OSError as e:
        return 'Fehler: %s' % e
