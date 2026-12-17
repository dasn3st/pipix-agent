"""Projekte: ein Ordner unter ~/projekte, darin Dateien schreiben, aendern und ausfuehren.

Geschrieben wird nur im Projektordner. Befehle laufen abgeschottet (bwrap): ohne Netz, das
Benutzerverzeichnis ist leer bis auf das Projekt, Schluessel sind ausgeblendet."""
import json
import os
import re
import signal
import subprocess
import tempfile
import time
import unicodedata

import abschottung

ORT = os.environ.get('PIPIX_PROJEKTE') or os.path.expanduser('~/projekte')
MERKER = os.path.join(abschottung.CONF, 'projekt.json')
AKTUELL = ''      # Projekt, in dem gerade gearbeitet wird ('' = Allgemein); setzt der Bot je Nachricht
VORLAGE = '# %s\n\n## Ziel\n\n## Regeln\n\n## Stand\n\n## Verlauf\n'
CHATS = os.path.join(abschottung.CONF, 'chats.json')
FRAGE = os.path.join(abschottung.CONF, 'projekt_frage.json')
NAMEN = ('projekt_starten', 'datei_schreiben', 'datei_anhaengen', 'datei_aendern', 'datei_lesen', 'projekt_befehl')
VERSIONEN = os.path.join(abschottung.CONF, 'projekt-versionen')      # jede ueberschriebene Datei, die letzten 20
ERGEBNIS_ENDUNGEN = ('.html', '.md', '.canvas', '.pdf', '.png', '.jpg', '.jpeg', '.webp', '.csv', '.xlsx', '.docx', '.pptx', '.zip', '.txt')
# Lern- und Wachstumsdaten gehoeren in die Lernkurve, nicht in die Ergebnisse eines Projekts
LERNDATEN = re.compile(r'lernkurve|lernlog|wachstum|reflexion|selbstkontroll', re.I)


def schemas():
    def t(werkzeugname, zweck, pflicht, /, **felder):
        return {'type': 'function', 'function': {'name': werkzeugname, 'description': zweck, 'parameters': {
            'type': 'object', 'required': pflicht,
            'properties': {k: {'type': 'string', 'description': v} for k, v in felder.items()}}}}
    return [
        t('projekt_starten', 'Projektordner unter ~/projekte anlegen oder ein vorhandenes Projekt oeffnen. Immer zuerst, '
          'wenn etwas gebaut, programmiert oder in Dateien abgelegt werden soll.', ['name'], name='Kurzer Ordnername'),
        t('datei_schreiben', 'Datei im offenen Projekt neu schreiben (ganzer Inhalt).', ['pfad', 'inhalt'],
          pfad='Pfad relativ zum Projekt', inhalt='Vollstaendiger Dateiinhalt'),
        t('datei_anhaengen', 'Text ans Ende einer Projektdatei setzen; der vorhandene Inhalt bleibt unberuehrt. Immer so, '
          'wenn nur etwas dazukommt (Notizen, Listen, Protokolle).', ['pfad', 'text'], pfad='Pfad relativ zum Projekt', text='Neuer Text'),
        t('datei_aendern', 'Eine Stelle in einer Projektdatei ersetzen. "alt" muss genau einmal vorkommen. ALLES aus "alt", was '
          'nicht auch in "neu" steht, ist danach weg. Nur etwas dazu? Dann datei_anhaengen.',
          ['pfad', 'alt', 'neu'], pfad='Pfad relativ zum Projekt', alt='Vorhandener Text', neu='Neuer Text'),
        t('datei_lesen', 'Projektdatei lesen.', ['pfad'], pfad='Pfad relativ zum Projekt', ab_zeile='Ab welcher Zeile'),
        t('projekt_befehl', ('Befehl im Projektordner ausfuehren (bauen, testen, ansehen). Ohne Netz, ohne sudo, '
                             if abschottung.eingeschaltet() else
                             'Befehl auf dem Pi ausfuehren, Start im Projektordner, mit Netz und vollem Zugriff; sudo und Heikles bestaetigt dein Mensch per Knopf, ') +
          'hoechstens 120 s, keine dauerhaft laufenden Server.', ['befehl'], befehl='Shell-Befehl')]


def _lies(pfad):
    try:
        with open(pfad, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _schreib(pfad, daten):
    os.makedirs(abschottung.CONF, exist_ok=True)
    with open(pfad + '.neu', 'w', encoding='utf-8') as f:
        json.dump(daten, f, ensure_ascii=False)
    os.replace(pfad + '.neu', pfad)


def _ordner(name):
    d = os.path.join(ORT, str(name))
    ok = name and name == sauber(name) and os.path.isdir(d) and not os.path.islink(d)
    return d if ok else ''


def sauber(name):
    return re.sub(r'[^A-Za-z0-9ÄÖÜäöüß._-]+', '-', str(name or '').strip()).strip('.-')[:50]


def liste():
    try:
        return sorted((n for n in os.listdir(ORT) if _ordner(n)), key=str.lower)
    except OSError:
        return []


def finde(name):
    s = sauber(name).lower()
    return next((n for n in liste() if n.lower() == s), '')


def wahl(kanal):
    """Welches Projekt ist in diesem Kanal (web, telegram, cli ...) offen?"""
    n = (_lies(MERKER).get('kanal') or {}).get(kanal, '')
    return n if _ordner(n) else ''


def waehle(kanal, name, chat=''):
    d = _lies(MERKER)
    d.setdefault('kanal', {})[kanal] = name if _ordner(name) else ''
    d.setdefault('chat', {})[kanal] = chat
    _schreib(MERKER, d)


def chatwahl(kanal):
    """Welcher Chat ist offen ('' = der Hauptchat des Projekts)?"""
    c = (_lies(MERKER).get('chat') or {}).get(kanal, '')
    return c if (_lies(CHATS).get(c) or {}).get('projekt') == wahl(kanal) else ''


def neuer_chat(name):
    d = _lies(CHATS)
    kennung = 'c%x' % int(time.time() * 1000)
    d[kennung] = {'projekt': name if _ordner(name) else '', 'titel': '', 'ts': time.time()}
    _schreib(CHATS, d)
    return kennung


def chat_benennen(kennung, text):
    """Ein neuer Chat heisst nach der ersten Nachricht darin."""
    d = _lies(CHATS)
    if kennung in d and not d[kennung].get('titel'):
        d[kennung]['titel'] = ' '.join(re.sub(r'(?<![\w/])#\S+', ' ', str(text)).split())[:40]
        _schreib(CHATS, d)


def frisch(kennung):
    """Neuer Chat, in dem noch nichts steht."""
    d = _lies(CHATS)
    return kennung in d and not d[kennung].get('titel')


def neuchat_offen(kanal):
    """Wartet /neu noch auf den Namen? (10 Minuten)"""
    return time.time() - (_lies(MERKER).get('neuchat') or {}).get(kanal, 0) < 600


def neuchat_merken(kanal, an=True):
    d = _lies(MERKER)
    d.setdefault('neuchat', {})[kanal] = time.time() if an else 0
    _schreib(MERKER, d)


def chat_anlegen(name, titel):
    """Benannter Chat unter einem Projekt ('' = Allgemein); gleicher Name oeffnet den vorhandenen."""
    titel = str(titel).strip().lstrip('#').strip()
    if name and titel.lower().startswith(sauber(name).lower() + '_'):
        titel = titel[len(sauber(name)) + 1:]
    if not sauber(titel):
        return ''
    if name:
        return unterchat(name, titel)
    kennung = neuer_chat('')
    chat_benennen(kennung, titel)
    return kennung


def chat_umhaengen(kennung, name):
    d = _lies(CHATS)
    if kennung in d and _ordner(name):
        d[kennung]['projekt'] = name
        _schreib(CHATS, d)


def chats(name):
    d = _lies(CHATS)
    eigene = sorted((k for k, c in d.items() if c.get('projekt') == name), key=lambda k: -d[k].get('ts', 0))[:30]
    return [{'id': k, 'titel': d[k].get('titel') or 'Neuer Chat', 'tag': sauber(d[k].get('titel') or 'Neuer-Chat')}
            for k in eigene]


def baum():
    return [{'name': n, 'chats': chats(n)} for n in [''] + liste()]


def tagliste():
    """Alle Hashtags zum Abschreiben, direkt aus den Ordnern und Chats."""
    zeilen = ['Deine Hashtags:']
    for name in liste() + ['']:
        zeilen.append('#%s' % (name or 'Allgemein'))
        zeilen += ['   #%s  (Chat)' % c['tag'] for c in chats(name)[:8]]
    return '\n'.join(zeilen) + '\n\nEinfach in die Nachricht oder Post-Notiz schreiben. Neu: „neues Projekt Name“.'


def steckbrief():
    """Je Projekt ein paar Stichworte (Chats, Berichte, Ziel), damit die Zuordnung mehr als den Namen kennt."""
    karte = _lies(os.path.join(os.path.dirname(CHATS), 'berichte_projekt.json'))
    zeilen = []
    for name in liste():
        stich = [c['titel'] for c in chats(name)[:4]]
        stich += [re.sub(r'^(auto-)?\d{8}-\d{4}-', '', k).replace('-', ' ') for k, v in sorted(karte.items()) if v == name][-4:]
        try:
            with open(os.path.join(ORT, name, 'PROJEKT.md'), encoding='utf-8') as f:
                ziel = f.read(2000).split('## Ziel', 1)[-1].split('##', 1)[0]
            stich.append(' '.join(ziel.split())[:150])
        except OSError:
            pass
        zeilen.append('- %s: %s' % (name, '; '.join(x for x in stich if x)[:400]))
    return '\n'.join(zeilen)


def fest(kanal):
    """Per /hashtag festgesetztes Projekt ('' = keins)."""
    n = (_lies(MERKER).get('fest') or {}).get(kanal, '')
    return n if n and (_ordner(n) or zerlegen(n)) else ''


def fest_setzen(kanal, name):
    d = _lies(MERKER)
    d.setdefault('fest', {})[kanal] = name
    _schreib(MERKER, d)


def pflicht():
    """Braucht eine Nachricht im allgemeinen Chat ein #? (/hashtag pflicht an|aus)"""
    return _lies(MERKER).get('pflicht', True)


def pflicht_setzen(an):
    d = _lies(MERKER)
    d['pflicht'] = bool(an)
    _schreib(MERKER, d)


def ablegen(name, text):
    """Lange Zusendungen (Briefings usw.) als Datei ins Projektwissen."""
    d = _ordner(name)
    if not d:
        return ''
    os.makedirs(os.path.join(d, 'wissen'), exist_ok=True)
    rel = 'wissen/eingang-%s.md' % time.strftime('%Y%m%d-%H%M%S')
    with open(os.path.join(d, rel), 'w', encoding='utf-8') as f:
        f.write(str(text))
    return rel


def neuer_tag(text):
    """#Unbekannt ganz am Anfang legt das Projekt an. Farbwerte zaehlen nicht."""
    m = re.match(r'^\s*#([A-Za-zÄÖÜäöüß][\wÄÖÜäöüß-]{2,40})(?=$|[\s:,.])', str(text))
    if not m or re.fullmatch(r'[0-9a-fA-F]{3,8}', m.group(1)):
        return ''
    vorher = AKTUELL
    ok = not starten(m.group(1)).startswith('Fehler')
    globals()['AKTUELL'] = vorher
    return finde(sauber(m.group(1))) if ok else ''


def zerlegen(wort):
    """„Sprachmodelle_Claude“ -> ('Sprachmodelle', 'Claude'). Das laengste passende Projekt gewinnt."""
    for name in sorted(liste(), key=len, reverse=True):
        vor = sauber(name).lower() + '_'
        if wort.lower().startswith(vor) and len(wort) > len(vor):
            return name, wort[len(vor):]
    return None


def unterchat(name, titel, offen='', anlegen=True):
    """Kennung der Unterkategorie; fehlt sie, entsteht sie (ein offener leerer Chat wird dafuer genommen)."""
    for c in chats(name):
        if c['tag'].lower() == sauber(titel).lower():
            return c['id']
    if not anlegen:
        return None
    kennung = offen if offen and frisch(offen) else neuer_chat(name)
    chat_umhaengen(kennung, name)
    chat_benennen(kennung, titel)
    return kennung


def ablage(name, unter=''):
    """Projekt (und Unterchat) fuer automatische Meldungen; legt beides bei Bedarf an."""
    p = finde(name) or neuer_tag('#' + name)
    return p, (unterchat(p, unter) if p and unter else '')


def aus_tag(text, offen='', anlegen=True):
    """#Projekt, #Projekt_Unterthema, #Allgemein oder #Chat-Titel -> (Projekt, Chat-Kennung), sonst None."""
    for wort in re.findall(r'(?<![\w/])#([\wÄÖÜäöüß._-]+)', str(text or '')):
        wort = wort.strip('._-')
        if wort.lower() == 'allgemein':
            return '', ''
        if wort and finde(wort):
            return finde(wort), ''
        teile = zerlegen(wort)
        if teile:
            kennung = unterchat(teile[0], teile[1], offen, anlegen)
            if kennung:
                return teile[0], kennung
        for name in [''] + liste():
            for c in chats(name):
                if c['tag'].lower() == wort.lower():
                    return name, c['id']
    return None


def aus_notiz(notiz):
    """Wohin will der Mensch seine Post? (Name, neu_anlegen). Name None = unklar, '' = Allgemein."""
    t = ' '.join(str(notiz or '').split())
    m = re.search(r'(?:neue[sn]?\s+projekt|projekt\s+neu)(?:\s+an\b)?\s*[:,]?\s*(?:(?:namens|mit (?:dem )?namen|und nenne? es)\s+)?'
                  r'(?:[„"\']([^“”"\']{2,50})[“”"\']|((?!an\b)[\wÄÖÜäöüß][\wÄÖÜäöüß-]+(?:\s+(?-i:[A-ZÄÖÜ0-9])[\wäöüß-]*)*))', t, re.I)
    if m:
        name = sauber(m.group(1) or m.group(2))
        return (finde(name), False) if finde(name) else (name or None, bool(name))
    glatt = lambda x: ' '.join(re.sub(r'[^a-z0-9äöüß]+', ' ', str(x).lower()).split())
    g = ' %s ' % glatt(t)
    treffer = []
    for name in liste() + ['Allgemein']:
        n = glatt(name)
        if ' ' in n:                 # mehrteilige Namen sind eindeutig genug
            passt = ' %s ' % n in g
        else:                        # einzelne Woerter nur, wenn klar als Ziel gemeint
            passt = bool(re.search(r' (?:projekt|zu|zum|für|fuer|in|ins|nach|bei) %s ' % re.escape(n), g)
                         or re.match(r'\W*%s\s*(?:[:,–-]|$)' % re.escape(name), t, re.I)
                         or re.search(r'[#@]%s\b' % re.escape(name), t, re.I))
        if passt:
            treffer.append(name)
    if len(treffer) != 1:
        return None, False
    return ('' if treffer[0] == 'Allgemein' else treffer[0]), False


def planen_seit(kanal):
    """0 = kein Planmodus, sonst seit wann geplant wird."""
    return (_lies(MERKER).get('planen') or {}).get(kanal, 0)


def planen(kanal, an):
    d = _lies(MERKER)
    alt = d.setdefault('planen', {})
    alt[kanal] = (alt.get(kanal) or time.time()) if an else 0
    _schreib(MERKER, d)


def aktiv():
    return _ordner(AKTUELL)


def frage_merken(kanal, text=None):
    d = _lies(FRAGE)
    d.pop(kanal, None)
    if text is not None:
        d[kanal] = {'text': text, 'ts': time.time()}
    _schreib(FRAGE, d)


def frage_offen(kanal):
    e = _lies(FRAGE).get(kanal) or {}
    return e.get('text', '') if time.time() - e.get('ts', 0) < 1800 else ''


def frage_text():
    namen = liste()[:9]
    zeilen = ['Bevor ich loslege: Wohin damit?', '0 · nur diese eine Sache (kein Projekt)']
    zeilen += ['%d · %s' % (i + 1, n) for i, n in enumerate(namen)]
    zeilen += ['%d · neues Projekt (oder: „neu Name“)' % (len(namen) + 1), 'Antworte mit der Zahl oder dem Namen.']
    return '\n'.join(zeilen)


def antwort(text, auftrag):
    """Antwort auf frage_text: Projektname, '' fuer keins, None wenn es keine Antwort darauf war."""
    t = str(text or '').strip().rstrip('.!').lower()
    namen = liste()[:9]
    if t in ('0', 'nur so', 'einmal', 'einzeln', 'kein projekt', 'keins', 'nur diese', 'allgemein', 'egal'):
        return ''
    m = re.match(r'^(?:neu|neues projekt)\b[:\s]*(.*)$', t)
    if t.isdigit() and 1 <= int(t) <= len(namen):
        return namen[int(t) - 1]
    if m or t == str(len(namen) + 1):
        name = sauber(str(text).strip()[m.start(1):]) if m and m.group(1) else ''
        name = name or vorschlag(auftrag)
        starten(name)
        return finde(name)
    return finde(t) or None


def vorschlag(auftrag):
    fuell = ('bitte', 'mach', 'mal', 'mir', 'uns', 'einmal', 'alles', 'ueber', 'über', 'den', 'die', 'das', 'der', 'ein', 'eine',
             'einen', 'fuer', 'für', 'mich', 'und', 'mit', 'findet', 'finde', 'recherchiere', 'recherchiert', 'baue', 'bau',
             'erstelle', 'kannst', 'ich', 'du', 'zu', 'projekt', 'bericht', 'starte', 'lege', 'leg', 'an')
    w = [x for x in re.findall(r'[A-Za-z0-9ÄÖÜäöüß]+', str(auftrag)) if x.lower() not in fuell]
    return sauber('-'.join(w[:3])) or time.strftime('projekt-%Y%m%d-%H%M')


def wissen():
    """Was der Agent ueber das offene Projekt wissen muss - und nur darueber."""
    d = aktiv()
    if not d:
        return ''
    try:
        with open(os.path.join(d, 'PROJEKT.md'), encoding='utf-8', errors='replace') as f:
            md = f.read()
    except OSError:
        md = ''
    if len(md) > 4000:
        md = md[:2000] + '\n…\n' + md[-2000:]
    return ('PROJEKT „%s“. Du arbeitest NUR an diesem Projekt; Themen aus anderen Chats gehen dich hier nichts an.\n'
            'Dateien (lesen mit datei_lesen): %s\nWas feststeht (Ziel, Regeln, Stand) haeltst du in PROJEKT.md aktuell.\n\n%s'
            % (AKTUELL, ', '.join(_liste(d)) or '-', md))


def uebersicht():
    """Fuer die Projektebene im Universum: je Projekt seine Chats und Dateien."""
    chatdaten, aus = _lies(CHATS), []
    for name in liste():
        d, dateien = _ordner(name), []
        for rel in _liste(d):
            pfad = os.path.join(d, rel)
            # Kopien von Berichten stehen schon als Bericht da
            if os.path.islink(pfad) or not os.path.isfile(pfad) or re.match(r'^(auto-)?\d{8}-\d{4}-', os.path.basename(rel)):
                continue
            with open(pfad, 'rb') as f:
                kopf = f.read(600)
            dateien.append({'pfad': rel, 'ts': os.path.getmtime(pfad),
                            'text': '' if b'\0' in kopf else kopf.decode('utf-8', 'replace')})
        aus.append({'name': name, 'dateien': dateien[:40], 'chats': [
            dict(c, ts=(chatdaten.get(c['id']) or {}).get('ts', 0)) for c in chats(name)]})
    return aus


def kurzbeschreibung(name):
    """Anfang von Ziel und Regeln fuer die Zeile ueber dem Chat."""
    d = _ordner(name)
    try:
        with open(os.path.join(d, 'PROJEKT.md'), encoding='utf-8', errors='replace') as f:
            md = f.read(6000)
    except OSError:
        return ''
    md = md.split('\n## Stand', 1)[0].split('\n## Verlauf', 1)[0]
    return ' '.join(' '.join(z for z in md.split('\n') if not z.startswith('#')).split())[:160]


def _md_pfad(name):
    d = _ordner(name)
    p = os.path.join(d, 'PROJEKT.md') if d else ''
    return p if p and not os.path.islink(p) else ''


def abschnitte(name):
    """(Beschreibung, Anweisungen) = die Abschnitte „Ziel“ und „Regeln“ der PROJEKT.md."""
    try:
        with open(_md_pfad(name), encoding='utf-8', errors='replace') as f:
            md = f.read()
    except OSError:
        return '', ''
    def teil(titel):
        m = re.search(r'^## %s[ \t]*\n(.*?)(?=^## |\Z)' % titel, md, re.M | re.S)
        return m.group(1).strip() if m else ''
    return teil('Ziel'), teil('Regeln')


def abschnitte_setzen(name, ziel, regeln):
    p = _md_pfad(name)
    if not p:
        return False
    try:
        with open(p, encoding='utf-8', errors='replace') as f:
            md = f.read()
    except OSError:
        md = VORLAGE % name
    for titel, text in (('Ziel', ziel), ('Regeln', regeln)):
        text = re.sub(r'(?m)^##? ', '### ', str(text).replace('\r', '').strip())[:4000]   # eigene Ueberschriften eine Stufe tiefer
        neu = '## %s\n%s\n\n' % (titel, text)
        muster = re.compile(r'^## %s[ \t]*\n.*?(?=^## |\Z)' % titel, re.M | re.S)
        md = muster.sub(lambda m: neu, md, count=1) if muster.search(md) else md.rstrip('\n') + '\n\n' + neu
    with open(p, 'w', encoding='utf-8') as f:
        f.write(md)
    return True


def verlauf_notieren(auftrag, ergebnis):
    d = aktiv()
    if not d:
        return
    def kurz(t):
        return next((z.strip() for z in str(t or '').split('\n') if z.strip()), '')[:160]
    try:
        ziel = os.path.realpath(os.path.join(d, 'PROJEKT.md'))
        if ziel.startswith(os.path.realpath(d) + os.sep):
            with open(ziel, 'a', encoding='utf-8') as f:
                f.write('- %s · %s → %s\n' % (time.strftime('%d.%m. %H:%M'), kurz(auftrag), kurz(ergebnis) or '(ohne Antwort)'))
    except OSError:
        pass


def _liste(d):
    aus = []
    for wurzel, ordner, dateien in os.walk(d):
        ordner[:] = sorted(o for o in ordner if o not in ('.git', '__pycache__', 'node_modules'))
        aus += [os.path.relpath(os.path.join(wurzel, n), d) for n in sorted(dateien)]
        if len(aus) > 80:
            return aus[:80] + ['...']
    return aus


def starten(name, wechsel=True):
    global AKTUELL
    name = finde(name) or sauber(name)
    if not name:
        return 'Fehler: Name fehlt.'
    d = os.path.join(ORT, name)
    if os.path.islink(d):
        return 'Fehler: %s ist eine Verknuepfung.' % name
    neu = not os.path.isdir(d)
    os.makedirs(os.path.join(d, 'wissen'), exist_ok=True)
    md = os.path.join(d, 'PROJEKT.md')
    if not os.path.lexists(md):
        with open(md, 'w', encoding='utf-8') as f:
            f.write(VORLAGE % name)
    if wechsel:
        AKTUELL = name
    return 'Projekt %s: %s\n%s' % ('angelegt' if neu else 'geoeffnet', d, '\n'.join(_liste(d)))


def _pfad(pfad):
    """Voller Pfad, nur wenn er wirklich im offenen Projekt liegt. Versteht auch ~/projekte/X/a.md, projekte/X/a.md und X/a.md."""
    d = aktiv()
    if not d:
        raise ValueError('Kein Projekt offen. Erst projekt_starten.')
    wurzel, ort = os.path.realpath(d), os.path.realpath(ORT)
    roh = unicodedata.normalize('NFC', str(pfad or '').strip().strip('"\'`„“'))
    if roh.startswith('~'):
        roh = os.path.expanduser(roh)
    if not os.path.isabs(roh) and not os.path.exists(os.path.join(d, roh.split('/', 1)[0])):
        teile = roh.split('/')
        if teile[0] == 'projekte' and len(teile) > 2:
            teile = teile[1:]
        if len(teile) > 1 and teile[0].lower() == AKTUELL.lower():
            roh = '/'.join(teile[1:])
    ziel = os.path.realpath(os.path.join(d, roh))
    if not ziel.startswith(wurzel + os.sep):
        anderes = os.path.relpath(ziel, ort).split(os.sep)[0] if ziel.startswith(ort + os.sep) else ''
        if _ordner(anderes) and anderes != AKTUELL:
            raise ValueError('Diese Datei gehoert zum Projekt „%s“, offen ist „%s“. Erst projekt_starten mit „%s“.'
                             % (anderes, AKTUELL, anderes))
        raise ValueError('Pfad liegt ausserhalb des Projekts „%s“ (%s). Pfade bitte relativ zum Projekt angeben.' % (AKTUELL, wurzel))
    return ziel


def _version_sichern(ziel):
    """Den jetzigen Stand einer Datei aufheben, bevor sie ueberschrieben wird."""
    if not os.path.isfile(ziel) or os.path.getsize(ziel) > 5_000_000:
        return
    rel = os.path.relpath(ziel, os.path.realpath(aktiv()))
    ordner = os.path.join(VERSIONEN, AKTUELL, rel.replace(os.sep, '__'))
    os.makedirs(ordner, mode=0o700, exist_ok=True)
    with open(ziel, 'rb') as f:
        roh = f.read()
    name = os.path.join(ordner, '%s-%03d' % (time.strftime('%Y%m%d-%H%M%S'), time.time_ns() // 1_000_000 % 1000))
    with open(os.open(name, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'wb') as f:
        f.write(roh)
    for alt in sorted(os.listdir(ordner))[:-20]:
        os.unlink(os.path.join(ordner, alt))


def _sicher_schreiben(ziel, inhalt):
    """Am Stueck schreiben und zuruecklesen: Erfolg wird nur gemeldet, wenn er auf der Karte steht."""
    _version_sichern(ziel)
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    rechte = os.stat(ziel).st_mode & 0o777 if os.path.exists(ziel) else 0o644
    neu = ziel + '.neu~'
    with open(neu, 'w', encoding='utf-8', newline='') as f:
        f.write(inhalt)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(neu, rechte)
    os.replace(neu, ziel)
    with open(ziel, encoding='utf-8', newline='') as f:
        if f.read() != inhalt:
            raise OSError('Gegenprobe fehlgeschlagen, die Datei ist nicht wie gewuenscht. Frueherer Stand liegt unter %s' % VERSIONEN)


def _bilanz(vorher, nachher):
    """Was ist weggefallen? Das Modell soll verschluckten Text sofort sehen."""
    weg = [z for z in vorher.split('\n') if z.strip() and z not in nachher]
    text = '%d Zeichen (vorher %d), gegengelesen' % (len(nachher), len(vorher))
    if weg:
        text += '\nACHTUNG, diese %d Zeile(n) gibt es so nicht mehr. War das gewollt?\n' % len(weg)
        text += '\n'.join('- ' + z.strip()[:160] for z in weg[:8]) + ('\n- …' if len(weg) > 8 else '')
    return text


def ergebnisse():
    """Alles Vorzeigbare aus den Projektordnern fuer „Ergebnisse“ (ohne wissen/, Code und Lerndaten)."""
    aus = []
    for name in liste():
        d, zahl = _ordner(name), 0
        for wurzel, ordner, dateien in os.walk(d):
            ordner[:] = sorted(o for o in ordner if not o.startswith('.') and o not in ('wissen', '__pycache__', 'node_modules')
                               and not LERNDATEN.search(o))
            for n in sorted(dateien):
                pfad = os.path.join(wurzel, n)
                if (n.startswith('.') or n == 'PROJEKT.md' or os.path.islink(pfad) or LERNDATEN.search(n)
                        or os.path.splitext(n)[1].lower() not in ERGEBNIS_ENDUNGEN or zahl >= 100):
                    continue
                zahl += 1
                aus.append({'projekt': name, 'pfad': os.path.relpath(pfad, d), 'ts': os.path.getmtime(pfad)})
    return aus


def ergebnis_pfad(name, rel):
    """Datei fuer den Browser: nur, was auch in ergebnisse() steht."""
    if any(e['projekt'] == name and e['pfad'] == rel for e in ergebnisse()):
        return os.path.join(_ordner(name), rel)
    return ''


def _befehl(befehl):
    d = aktiv()
    if not d:
        return 'Kein Projekt offen. Erst projekt_starten.'
    if not abschottung.bereit():
        return 'Befehle gehen hier nicht: die Abschottung (bwrap) fehlt.'
    heim = abschottung.HEIM
    a = ['bwrap', '--die-with-parent', '--new-session', '--unshare-net', '--unshare-pid', '--ro-bind', '/', '/',
         '--dev', '/dev', '--proc', '/proc', '--tmpfs', '/tmp', '--tmpfs', '/run', '--tmpfs', heim]
    for p in abschottung.GEHEIM_ORDNER:
        if os.path.isdir(p) and not p.startswith(heim + os.sep):
            a += ['--tmpfs', p]
    for p in abschottung.GEHEIM_DATEIEN:
        if os.path.isfile(p) and not p.startswith(heim + os.sep):
            a += ['--ro-bind', '/dev/null', p]
    a += ['--bind', d, d, '--chdir', d, '--clearenv', '--setenv', 'PATH', '/usr/local/bin:/usr/bin:/bin',
          '--setenv', 'HOME', d, '--setenv', 'LANG', 'C.UTF-8', '--', 'bash', '-c', befehl]
    with tempfile.TemporaryFile('w+b') as aus:
        p = subprocess.Popen(a, stdout=aus, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            code = p.wait(120)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            code = 'Zeitlimit'
        aus.seek(max(0, aus.seek(0, 2) - 4000))
        text = aus.read().decode(errors='replace').strip()
    abschottung.notiere('projekt', befehl[:500], code)
    return 'Ende %s\n%s' % (code, text or '(keine Ausgabe)')


def werkzeug(name, args):
    try:
        if name == 'projekt_starten':
            return starten(args.get('name', ''))
        if name == 'projekt_befehl':
            return _befehl(str(args.get('befehl', '')))
        ziel = _pfad(args.get('pfad'))
        if name == 'datei_lesen':
            with open(ziel, encoding='utf-8', errors='replace') as f:
                zeilen = f.read(400000).split('\n')
            ab = max(1, int(args.get('ab_zeile') or 1))
            text = '\n'.join(zeilen[ab - 1:])
            return text if len(text) <= 4800 else text[:4700] + '\n… weiter ab Zeile %d' % (ab + text[:4700].count('\n'))
        vorher = ''
        if os.path.exists(ziel):
            with open(ziel, encoding='utf-8', newline='') as f:
                vorher = f.read()
        if name == 'datei_schreiben':
            inhalt = str(args.get('inhalt', ''))
        elif name == 'datei_anhaengen':
            if not str(args.get('text') or '').strip():
                return 'Fehler: "text" fehlt. Nichts geschrieben.'
            inhalt = vorher + ('\n' if vorher and not vorher.endswith('\n') else '') + str(args['text']).rstrip('\n') + '\n'
        else:
            alt = str(args.get('alt', ''))
            if 'neu' not in args:
                return 'Fehler: "neu" fehlt. Nichts geaendert.'
            if not alt or vorher.count(alt) != 1:
                return 'Fehler: "alt" kommt %d-mal vor, noetig ist genau einmal. Nichts geaendert.' % (vorher.count(alt) if alt else 0)
            inhalt = vorher.replace(alt, str(args['neu']))
        _sicher_schreiben(ziel, inhalt)
        return 'Geschrieben: %s, %s' % (ziel, _bilanz(vorher, inhalt))
    except (OSError, ValueError) as e:
        return 'Fehler: %s' % e
