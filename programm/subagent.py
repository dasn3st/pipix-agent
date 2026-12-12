#!/usr/bin/env python3
"""Subagent: erledigt EINE Teilrecherche in einem eigenen Prozess.

Bewusst kein zweiter vollwertiger Agent — das waere eine zweite Quelle fuer
Haenger und doppelte Kosten. Stattdessen eine feste, kurze Kette:

    Websuche -> die zwei besten Seiten lesen -> Wikipedia -> GitHub
              -> ein Modellaufruf, der daraus eine belegte Zusammenfassung macht

Ergebnis geht als JSON auf stdout. Kein Telegram, kein Gedaechtnis, kein Display:
der Subagent liest nur und gibt Text zurueck. Schreiben tut der Hauptagent.

Schalter: ~/.config/pipix/subagenten.json  {"an": true}
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)

ORDNER = os.path.expanduser('~/.config/pipix')
SCHALTER = os.path.join(ORDNER, 'subagenten.json')
SCHWARM = os.path.join(ORDNER, 'schwarm.json')     # gelernte Wellengroesse
FRIST = float(os.environ.get('PIPIX_SUBAGENT_FRIST', '300'))
MAX_SEITEN = 3            # so viele Seiten muessen WIRKLICH Text liefern (Fehlschlaege zaehlen nicht)
MAX_ZEICHEN_SEITE = 3000  # je Seite: die passendsten Absaetze, nicht der Seitenanfang
MAX_MATERIAL = 16000
MAX_ZEICHEN_VIDEO = 14000
SUCH_JE_WELLE = 20        # freie Websuchen gleichzeitig (gemessen 12.12.: 5, 10, 20 treffen gleich gut)
SEITE_JE_WELLE = 5        # Themen auf derselben Website gleichzeitig
QUELLEN = os.path.join(ORDNER, 'quellen.json')     # welche Adresse zu welcher Frage geliefert hat
QUELLEN_TAGE = 14
DATEI_ORDNER = tuple(os.path.expanduser(p) for p in (
    '~/austausch', '~/.config/pipix/transkripte', '~/.config/pipix/uebergaben', '~/.config/pipix/berichte'))
_FUELLWOERTER = set(("aktuelle aktuellste aktuell stabile stable version versionsnummer release latest datum date "
                     "stand laut offiziell offizielle offiziellen official seite quelle nenne welche welches ist die "
                     "der das und oder mit von vom fuer für des den dem ein eine neueste neuesten neuestes wichtigste "
                     "neuerungen dezember january 2025 2026").split())


# --------------------------------------------------------------------------
# Quellen merken: was einmal geliefert hat, muss nicht neu gesucht werden
# --------------------------------------------------------------------------
def schluessel(thema):
    woerter = re.findall(r'[a-zäöüß0-9][a-zäöüß0-9.+]*', re.sub(r'https?://\S+', ' ', str(thema).lower()))
    return ' '.join(sorted({w.strip('.-') for w in woerter if len(w) > 1 and w not in _FUELLWOERTER}))


def _quellen():
    try:
        with open(QUELLEN) as f:
            return json.load(f)
    except Exception:
        return {}


def _quellen_schreiben(d):
    try:
        os.makedirs(os.path.dirname(QUELLEN), exist_ok=True)
        tmp = '%s.%d' % (QUELLEN, os.getpid())
        with open(tmp, 'w') as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, QUELLEN)
    except Exception:
        pass


def gemerkt(thema):
    e = _quellen().get(schluessel(thema))
    if e and time.time() - e.get('ts', 0) < QUELLEN_TAGE * 86400:
        return e.get('url', '')
    return ''


def quelle_merken(thema, text, quellen):
    """Nur eine Adresse merken, die die Zusammenfassung wirklich als Beleg nennt."""
    zeile = re.findall(r'Quellen:(.*)', str(text))
    if not zeile or not schluessel(thema):
        return
    belegt = [u for u in re.findall(r'https?://[^\s,;<>\]]+', zeile[-1]) if u.rstrip('.)') in quellen]
    if belegt:
        d = _quellen()
        d[schluessel(thema)] = {'url': belegt[0].rstrip('.)'), 'ts': time.time()}
        _quellen_schreiben(dict(sorted(d.items(), key=lambda x: x[1].get('ts', 0))[-400:]))


def quelle_vergessen(thema):
    d = _quellen()
    if d.pop(schluessel(thema), None):
        _quellen_schreiben(d)


# --------------------------------------------------------------------------
# Datei-Subagenten: eigenes Material lesen statt im Netz suchen
# --------------------------------------------------------------------------
def kurzbegriff(thema, terme):
    """Aus einem langen Suchsatz ein knapper Begriff. Vor dem Doppelpunkt steht meist der Name."""
    text = re.sub(r'https?://\S+', ' ', str(thema))
    kopf = text.split(':')[0].strip() if ':' in text else ''
    worte = [w for w in terme if w.lower().strip(':,.') not in _FUELLWOERTER]
    name = kopf if 0 < len(kopf) <= 40 else ' '.join(worte[:2])
    if re.search(r'version|release|update', text, re.I):
        return '%s neueste Version' % name
    return ' '.join([name] + [w for w in worte if w not in name][:2]).strip()


def datei_auftrag(thema):
    """'datei:<Pfad> :: <Frage>' zerlegen. Sonst None."""
    if not str(thema).startswith('datei:'):
        return None
    rest = str(thema)[6:].strip()
    pfad, _, frage = rest.partition('::') if '::' in rest else rest.partition(' ')
    return os.path.expanduser(pfad.strip()), frage.strip() or 'Fasse das Wichtigste zusammen.'


def datei_lesen(pfad):
    """Nur eigene Arbeitsordner, nie Schluessel oder Zugangsdaten."""
    echt = os.path.realpath(pfad)
    if (not any(echt.startswith(os.path.realpath(o) + os.sep) for o in DATEI_ORDNER)
            or re.search(r'geheim|token|anbieter|\.key$|\.env$|passw', os.path.basename(echt), re.I)):
        raise ValueError('Datei nicht erlaubt: nur Post, Transkripte, Uebergaben und Berichte')
    with open(echt, encoding='utf-8', errors='replace') as f:
        roh = f.read(MAX_MATERIAL + 1)
    return roh[:MAX_MATERIAL] + ('\n[Datei gekuerzt]' if len(roh) > MAX_MATERIAL else '')


# --------------------------------------------------------------------------
# Schalter
# --------------------------------------------------------------------------
def ist_an():
    try:
        with open(SCHALTER) as f:
            return bool(json.load(f).get('an'))
    except Exception:
        return False


def setze(an):
    try:
        os.makedirs(ORDNER, exist_ok=True)
        tmp = SCHALTER + '.neu'
        with open(tmp, 'w') as f:
            json.dump({'an': bool(an), 'ts': time.time()}, f)
        os.replace(tmp, SCHALTER)
    except Exception:
        pass
    return ist_an()


STUFEN = {'niedrig': 2, 'mittel': 3, 'hoch': 6, 'extrem': 20}


def frei_mb():
    """Verfuegbarer Arbeitsspeicher in MB."""
    try:
        with open('/proc/meminfo') as f:
            for zeile in f:
                if zeile.startswith('MemAvailable'):
                    return int(zeile.split()[1]) // 1024
    except Exception:
        pass
    return 0


# --------------------------------------------------------------------------
# Selbstregelung: wie gross darf eine Welle sein, ohne dass die Suche sperrt?
# --------------------------------------------------------------------------
BODEN, SCHRITT, PAUSE = 4, 2, 10        # kleinste Welle, Zuwachs je sauberer Welle, Pause nach Sperre (s)
ERHOLUNG_JE_STUNDE = 6                  # Sperren verfallen: nach ein paar Stunden wieder gross


def _schwarm():
    try:
        with open(SCHWARM) as f:
            return json.load(f)
    except Exception:
        return {}


def grenze():
    d = _schwarm()
    if not d.get('grenze'):
        return STUFEN['extrem']
    stunden = max(0.0, time.time() - float(d.get('ts', 0))) / 3600
    return min(STUFEN['extrem'], int(d['grenze']) + int(stunden * ERHOLUNG_JE_STUNDE))


def lernen(gestartet, gesperrt, leer):
    """Nach jeder Welle: viele Sperren -> halbieren, sauber -> langsam wieder hoch."""
    if gestartet < BODEN:
        return grenze()
    jetzt = grenze()
    if gesperrt >= 0.25 * gestartet or leer > 0.5 * gestartet:
        neu = max(BODEN, min(jetzt, gestartet) // 2)
    elif gesperrt == 0 and gestartet >= jetzt:
        neu = min(STUFEN['extrem'], jetzt + SCHRITT)
    else:
        return jetzt
    try:
        verlauf = _schwarm().get('verlauf', [])[-19:]
        verlauf.append({'ts': round(time.time()), 'welle': gestartet, 'gesperrt': gesperrt, 'leer': leer, 'neu': neu})
        os.makedirs(os.path.dirname(SCHWARM), exist_ok=True)
        with open(SCHWARM + '.neu', 'w') as f:
            json.dump({'grenze': neu, 'ts': time.time(), 'verlauf': verlauf}, f)
        os.replace(SCHWARM + '.neu', SCHWARM)
    except Exception:
        pass
    return neu


def parallel():
    """So viele Subagenten laufen gleichzeitig: Stufe, Speicher und Erfahrung mit Sperren."""
    return max(1, min(plaetze(), grenze()))


def plaetze():
    """So viele Themen nimmt dieser Pi in einem Auftrag an.

    Die Stufe sagt, was gewuenscht ist; der Speicher sagt, was geht.
    Gemessen (12.12.2026): rund 9 MB je Subagent, wir rechnen mit 12; 120 MB bleiben fuer das System.
    Ueber 20 staut sich die CPU (4 Kerne), mehr bringt dann keine Ergebnisse je Sekunde.
    """
    try:
        with open(SCHALTER) as f:
            stufe_ = str(json.load(f).get('parallel') or 'niedrig')
        gewuenscht = STUFEN.get(stufe_, 2)
    except Exception:
        gewuenscht = 2
    frei = frei_mb()
    if not frei:
        return gewuenscht
    moeglich = max(1, (frei - 120) // 12)
    return max(1, min(gewuenscht, moeglich))


def stufe():
    """Name der eingestellten Stufe."""
    try:
        with open(SCHALTER) as f:
            stufe_ = str(json.load(f).get('parallel') or 'niedrig')
        return stufe_ if stufe_ in STUFEN else 'niedrig'
    except Exception:
        return 'niedrig'


def stufe_setzen(name):
    """niedrig / mittel / hoch — wie viele Subagenten gleichzeitig."""
    name = str(name).lower()
    if name not in STUFEN:
        return stufe()
    daten = {}
    try:
        with open(SCHALTER) as f:
            daten = json.load(f)
    except Exception:
        daten = {'an': True}
    daten['parallel'] = name
    daten['ts'] = time.time()
    os.makedirs(ORDNER, exist_ok=True)
    tmp = SCHALTER + '.neu'
    with open(tmp, 'w') as f:
        json.dump(daten, f)
    os.replace(tmp, SCHALTER)
    return name


def umschalten():
    return setze(not ist_an())


# --------------------------------------------------------------------------
# Modell
# --------------------------------------------------------------------------
def _key():
    try:
        with open(os.path.join(ORDNER, 'geheim.json')) as f:
            return json.load(f).get('ollama_key', '')
    except Exception:
        return ''


def _modell():
    try:
        with open(os.path.join(ORDNER, 'model.json')) as f:
            return json.load(f).get('name') or 'deepseek-v4.1-flash'
    except Exception:
        return 'deepseek-v4.1-flash'


def frage_modell(prompt, frist=120):
    """Ein Modellaufruf ueber die Anbieter-Kette (mit Ersatz bei Ausfall)."""
    import anbieter
    body = {'model': _modell(), 'stream': False, 'messages': [{'role': 'user', 'content': prompt}]}
    antwort = anbieter.anfrage(body, frist=frist, standard_key=_key())
    return ((antwort.get('message') or {}).get('content') or '').strip()


# --------------------------------------------------------------------------
# Die Kette
# --------------------------------------------------------------------------
LAUF_DIR = os.path.join(ORDNER, 'lauf')
SCHRITTE_GESAMT = 6


def _fortschritt(thema, nr, text):
    """Fortschritt fuer das Display ablegen (eine Datei je Arbeiter)."""
    try:
        os.makedirs(LAUF_DIR, exist_ok=True)
        daten = {'pid': os.getpid(), 'thema': thema[:60], 'nr': nr,
                 'gesamt': SCHRITTE_GESAMT, 'text': (text or '')[:70], 'ts': time.time()}
        pfad = os.path.join(LAUF_DIR, '%d.json' % os.getpid())
        tmp = pfad + '.neu'
        with open(tmp, 'w') as f:
            json.dump(daten, f, ensure_ascii=False)
        os.replace(tmp, pfad)
    except Exception:
        pass


def _fortschritt_weg():
    try:
        os.unlink(os.path.join(LAUF_DIR, '%d.json' % os.getpid()))
    except Exception:
        pass


CODE_HOSTS = {'github.com', 'api.github.com', 'gitlab.com', 'huggingface.co', 'pypi.org',
              'npmjs.com', 'codeberg.org'}

# Saetze mit solchen Woertern sind Arbeitsanweisungen an den Zusammenfasser,
# keine Suchbegriffe ("Antworte STRENG in hoechstens 500 Zeichen." -> Bing liefert Gebete).
_ANWEISUNG = re.compile(
    r'\b(antworte\w*|zeichen|w(oe|ö)rter\w*|s(ae|ä)tze?n?|streng|stichpunkt\w*|tabelle|'
    r'format\w*|aufz(ae|ä)hlung\w*|zusammenfassung)\b', re.I)


def saeubern(thema):
    """Thema des Orchestrators -> (Suchbegriff, Adressen zum Direktlesen).

    Adressen werden direkt gelesen; ihre Pfadteile (z. B. NousResearch/hermes-agent)
    sind oft der beste Suchbegriff. Anweisungssaetze fliegen aus der Suche raus —
    sie gehen weiter vollstaendig an den Zusammenfasser."""
    import web
    urls = [u.rstrip('.,;)') for u in re.findall(r'https?://[^\s"\'<>]+', thema or '')]
    rest = re.sub(r'https?://[^\s"\'<>]+', ' ', thema or '')
    saetze = [s for s in re.split(r'(?<=[.!?;:])\s+|\n+', rest) if s.strip()]
    behalten = [s for s in saetze if not _ANWEISUNG.search(s)] or saetze
    terme = web.begriffe(' '.join(behalten))
    for u in urls[:1]:   # Code-Hosts: Pfadteile (Besitzer/Projekt) als Eigennamen voranstellen
        teile_url = urllib.parse.urlsplit(u)
        if (teile_url.hostname or '').replace('www.', '') not in CODE_HOSTS:
            continue
        teile = [p for p in teile_url.path.split('/')
                 if p and len(p) > 2 and p.lower() not in ('repos', 'tree', 'blob', 'main', 'master')]
        terme = [p for p in teile[:2] if p.lower() not in [t.lower() for t in terme]] + terme
    return ' '.join(terme[:8]), urls[:2]


def recherchiere(thema, frist=FRIST):
    """Ein Thema recherchieren; meldet mit, ob die Suche dabei gedrosselt hat."""
    import web
    web.SPERREN.clear()
    r = _recherchiere(thema, frist)
    r['gesperrt'] = bool(web.SPERREN) or any('429' in s for s in r.get('schritte', []))
    return r


def _recherchiere(thema, frist=FRIST):
    """Eine Teilrecherche. Rueckgabe: dict mit thema, text, quellen, dauer, schritte.

    quellen = nur Seiten, die wirklich gelesen und ins Material genommen wurden."""
    import web
    start = time.time()
    schritte, quellen, stuecke = [], [], []
    datei = datei_auftrag(thema)
    if datei:
        try:
            inhalt = datei_lesen(datei[0])
        except Exception as e:
            return {'thema': thema, 'quellen': [], 'dauer': 0, 'fehler': str(e)[:120], 'schritte': schritte}
        quellen.append(datei[0])
        stuecke.append('[1] %s\n%s' % (datei[0], inhalt))
        schritte.append('datei gelesen')
    such, direkt = ('', []) if datei else saeubern(thema)
    merk = '' if datei or direkt else gemerkt(thema)
    if merk:
        direkt = [merk]
        schritte.append('gemerkte Quelle: %s' % merk[:60])
    terme = web.begriffe(such)
    schritte.append('suchbegriff: %s' % such[:80])

    def zeit_ok():
        return time.time() - start < frist - 60       # Rest fuer den Modellaufruf

    def lies(url, zusatz=''):
        roh = web.seite_lesen(url, 20000)
        kompakt = web.json_kompakt(roh) if roh.lstrip()[:1] in ('{', '[') else None
        text = kompakt or web.fokus(roh, terme, MAX_ZEICHEN_SEITE)
        if len(text) < 200 or 'liefert kaum Text' in text:
            return False
        quellen.append(url)
        stuecke.append('[%d] %s%s\n%s' % (len(quellen), url, zusatz, text))
        return True

    def links(url):
        """Verweise innerhalb derselben Seite, damit Unterseiten nicht geraten werden muessen."""
        roh, _ = web._hole(url, browser_ua=True)
        if isinstance(roh, bytes):
            roh = roh.decode('utf-8', 'replace')
        host, aus = urllib.parse.urlsplit(url).netloc, []
        for h in re.findall(r'href=["\']([^"\'#]+)', roh):
            ziel = urllib.parse.urljoin(url, h)
            t = urllib.parse.urlsplit(ziel)
            if (t.scheme in ('http', 'https') and t.netloc == host and ziel != url and ziel not in aus
                    and not re.search(r'\.(css|js|png|jpe?g|svg|ico|webp|woff2?|json)$', t.path)):
                aus.append(ziel)
        return aus[:25]

    def video(url):
        """YouTube: Transkript statt (leerer) Webseite."""
        import youtube
        text = youtube.transkript_text(url, MAX_ZEICHEN_VIDEO)
        quellen.append(url)
        stuecke.append('[%d] %s (Video-Transkript, vom Auftrag vorgegeben)\n%s' % (len(quellen), url, text))

    videos = [] if datei else [u for u in re.findall(r'https?://(?:www\.|m\.)?(?:youtube\.com|youtu\.be)/[^\s"\'<>)\]]+', thema or '')]
    videos = list(dict.fromkeys(u.rstrip('.,;') for u in videos))[:2]
    grund = ''
    for u in videos:
        if not zeit_ok():
            break
        _fortschritt(thema, 1, 'Holt das Transkript')
        try:
            video(u)
            schritte.append('transkript: %s' % u[:60])
        except Exception as e:
            grund = str(e)
            schritte.append('transkript fehlgeschlagen: %s' % grund[:80])
    if videos:
        if not quellen:                      # nichts zu lesen: ehrlich melden statt drumherum zu raten
            _fortschritt_weg()
            return {'thema': thema, 'quellen': [], 'dauer': round(time.time() - start, 1),
                    'fehler': grund or 'kein Transkript erhalten', 'schritte': schritte}
        direkt = [u for u in direkt if not re.search(r'youtube\.com|youtu\.be', u)]
        such, terme = '', []                 # das Video IST die Quelle

    # 0) Adressen aus dem Auftrag zuerst
    for u in direkt:
        if not zeit_ok():
            break
        _fortschritt(thema, 1, 'Liest vorgegebene Seite')
        try:
            schritte.append(('direkt gelesen: %s' if lies(u, ' (vom Auftrag vorgegeben)')
                             else 'direkt zu wenig Text: %s') % u[:60])
            weiter = links(u)
            if weiter:
                stuecke.append('[Unterseiten, verlinkt auf %s]\n%s' % (u, '\n'.join(weiter)))
        except Exception as e:
            schritte.append('direkt fehlgeschlagen: %s' % str(e)[:40])

    if merk and not quellen:
        quelle_vergessen(thema)                          # hat nicht mehr geliefert: neu suchen
    elif direkt and quellen:
        such = ''                                        # die Adresse hat geliefert: keine Suche noetig
    # 1) Suche: Web + News, nur Treffer, die die Begriffe wirklich enthalten
    treffer = []
    if such and zeit_ok():
        _fortschritt(thema, 1, 'Sucht im Netz')
        try:
            treffer = web.suche_relevant(such, 8)
            kurz = kurzbegriff(thema, terme)
            if not treffer and kurz and kurz != such:       # lange Saetze finden nichts: knapp nachfragen
                schritte.append('nachgesucht: %s' % kurz)
                treffer = web.suche_relevant(kurz, 8)
            schritte.append('suche: %d passende Treffer' % len(treffer))
        except Exception as e:
            schritte.append('suche fehlgeschlagen: %s' % str(e)[:50])

    # 2) Lesen, bis MAX_SEITEN Seiten wirklich Text geliefert haben
    gelesen = 0
    for t in treffer:
        if gelesen >= MAX_SEITEN or not zeit_ok():
            break
        if t['url'] in quellen:
            continue
        _fortschritt(thema, 2 + gelesen, 'Liest Seite %d' % (gelesen + 1))
        try:
            zusatz = (' (Stand %s)' % t['datum']) if t.get('datum') else ''
            if t.get('schwach'):
                zusatz += ' (Treffer passt nur teilweise zum Thema)'
            if lies(t['url'], zusatz):
                gelesen += 1
                schritte.append('gelesen: %s' % t['url'][:60])
            else:
                schritte.append('zu wenig Text: %s' % t['url'][:50])
        except Exception as e:
            schritte.append('Seite fehlgeschlagen: %s' % str(e)[:40])
    # Auszuege der uebrigen passenden Treffer — billig, oft mit Zahl und Datum
    auszuege = ['- %s%s: %s (%s)' % (t['titel'][:90], (' [%s]' % t['datum']) if t.get('datum') else '',
                                     t.get('auszug', '')[:260], t['url'])
                for t in treffer if t['url'] not in quellen and t.get('auszug')]
    if auszuege:
        stuecke.append('[Suchtreffer-Auszuege, Seiten nicht gelesen]\n' + '\n'.join(auszuege[:6]))

    # 3) Wikipedia nur, wenn der Artikel wirklich zum Thema passt
    if terme and zeit_ok():
        _fortschritt(thema, 5, 'Prueft Wikipedia')
        try:
            w = web.wikipedia(such)
            r = web.relevanz(w, terme)
            if r >= 0.4 and w.get('auszug'):
                quellen.append(w.get('url') or 'Wikipedia')
                stuecke.append('[%d] Wikipedia: %s\n%s' % (len(quellen), w.get('url', ''), w['auszug']))
                schritte.append('wikipedia: %s' % (w.get('titel') or '')[:40])
            else:
                schritte.append('wikipedia unpassend: %s (%d%%)' % ((w.get('titel') or '')[:30], r * 100))
        except Exception as e:
            schritte.append('wikipedia ohne Treffer: %s' % str(e)[:40])

    # 4) GitHub nur mit passenden Repos
    if terme and zeit_ok():
        _fortschritt(thema, 5, 'Prueft GitHub')
        try:
            repos = [r for r in web.github('repos', ' '.join(terme[:3]), 5)
                     if web.relevanz(r, terme[:3]) >= 0.5][:3]
            if repos:
                quellen.extend(r['url'] for r in repos if r.get('url'))
                stuecke.append('[GitHub]\n' + '\n'.join(
                    '%s - %s (%s)' % (r['titel'], r['auszug'][:140], r['url']) for r in repos))
                schritte.append('github: %d passende Repos' % len(repos))
        except Exception as e:
            schritte.append('github ohne Treffer: %s' % str(e)[:40])

    if not stuecke:
        _fortschritt_weg()
        return {'thema': thema, 'quellen': [], 'dauer': round(time.time() - start, 1),
                'fehler': 'keine passenden Quellen fuer "%s" — Thema mit Eigennamen zuerst, '
                          'englisch oder mit bekannter Adresse neu stellen' % such,
                'schritte': schritte}

    if os.environ.get('PIPIX_TROCKEN'):         # Messlauf: nur suchen und lesen, keine Tokens
        _fortschritt_weg()
        return {'thema': thema, 'text': 'trocken', 'quellen': quellen[:8], 'suchbegriff': such,
                'dauer': round(time.time() - start, 1), 'schritte': schritte}

    # 5) Ein Modellaufruf: belegte Zusammenfassung mit Quellennummern und Luecken
    _fortschritt(thema, 6, 'Fasst zusammen')
    prompt = (
        'Heute ist der %s. Du fasst Recherche-Material zu EINEM Auftrag zusammen. '
        'Antworte auf Deutsch.\n\n'
        'AUFTRAG: %s\n\nMATERIAL (nummerierte Quellen):\n%s\n\n'
        'Regeln:\n'
        '- Stehen verlinkte Unterseiten im Material und gehoeren sie zum Auftrag, nenne sie mit Adresse.\n'
        '- Beantworte den Auftrag. Laengen- oder Formatvorgaben aus dem Auftrag gelten; '
        'sonst 6 bis 12 Saetze, sachlich, keine Fuellsaetze.\n'
        '- Jede Tatsache bekommt ihre Quellennummer, z. B. "... 1.200 Sterne [2]".\n'
        '- Zahlen, Preise, Versionen und Daten nur, wenn sie im Material stehen — mit Stand-Datum, '
        'wenn eines dabei ist.\n'
        '- Material zu einer anderen Sache mit aehnlichem Namen ignorierst du.\n'
        '- Widersprueche zwischen Quellen ausdruecklich benennen.\n'
        '- Schliesse GENAU mit diesen zwei Zeilen:\n'
        'Offen: <was der Auftrag wissen wollte, im Material aber fehlt — oder "nichts">\n'
        'Quellen: [1] <adresse>, [2] <adresse> ... (nur die benutzten)\n'
        % (time.strftime('%d.%m.%Y'), thema, '\n\n'.join(stuecke)[:MAX_MATERIAL]))
    try:
        text = frage_modell(prompt, frist=max(60, int(frist - (time.time() - start) - 10)))
        schritte.append('modell: %d Zeichen' % len(text))
        if not datei:
            quelle_merken(thema, text, quellen)
    except Exception as e:
        text = 'Zusammenfassung fehlgeschlagen (%s). Rohmaterial:\n%s' % (
            str(e)[:60], '\n\n'.join(stuecke)[:1500])
        schritte.append('modell fehlgeschlagen')

    _fortschritt_weg()
    return {'thema': thema, 'text': text, 'quellen': quellen[:8], 'suchbegriff': such,
            'dauer': round(time.time() - start, 1), 'schritte': schritte}


# --------------------------------------------------------------------------
# Mehrere parallel starten (vom Hauptagenten benutzt)
# --------------------------------------------------------------------------
def _art(thema):
    """Woher kommt das Material? Davon haengt ab, wie viele davon gleichzeitig laufen duerfen."""
    if str(thema).startswith('datei:'):
        return 'datei', None
    m = re.search(r'https?://([^/\s]+)', thema) or re.search(r'https?://([^/\s]+)', gemerkt(thema))
    return ('seite:' + m.group(1), SEITE_JE_WELLE) if m else ('suche', SUCH_JE_WELLE)


def packe(rest, groesse):
    """Naechste Welle aus [(nr, thema)]: hoechstens `groesse`, je Art begrenzt. Rueckgabe (welle, rest)."""
    welle, spaeter, zahl = [], [], {}
    for nr, thema in rest:
        art, limit = _art(thema)
        if len(welle) < groesse and (limit is None or zahl.get(art, 0) < limit):
            zahl[art] = zahl.get(art, 0) + 1
            welle.append((nr, thema))
        else:
            spaeter.append((nr, thema))
    return welle, spaeter


def starte(themen, max_parallel=None, frist=FRIST):
    """Alle Themen recherchieren, in Wellen passend zur Art der Aufgabe und zur gelernten Groesse.

    Rueckgabe: Liste von dicts (thema, text, quellen, dauer) oder fehler, in Reihenfolge der Themen."""
    groesse = max_parallel or parallel()
    themen = [str(t).strip() for t in (themen or []) if str(t).strip()][:max(plaetze(), groesse)]
    rest, ergebnisse = list(enumerate(themen)), {}
    while rest:
        welle, rest = packe(rest, groesse)
        teil = _welle([t for _, t in welle], frist)
        ergebnisse.update({nr: e for (nr, _), e in zip(welle, teil)})
        gesperrt = sum(bool(e.get('gesperrt')) for e in teil)
        leer = sum(str(e.get('fehler', '')).startswith('keine passenden') for e in teil)
        groesse = max(1, min(groesse, lernen(len(welle), gesperrt, leer)))
        if rest and gesperrt:
            time.sleep(PAUSE)
    return [ergebnisse[i] for i in range(len(themen))]


def _welle(themen, frist):
    """Eine Welle Subagenten gleichzeitig starten und einsammeln."""
    if len(themen) == 1:
        return [recherchiere(themen[0], frist)]

    procs = []
    for thema in themen:
        try:
            p = subprocess.Popen([sys.executable, os.path.abspath(__file__), '--einmal', thema],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 stdin=subprocess.DEVNULL, start_new_session=True)
            procs.append((thema, p))
        except Exception as e:
            procs.append((thema, None))
    ergebnisse = []
    for thema, p in procs:
        if p is None:
            ergebnisse.append({'thema': thema, 'fehler': 'Start fehlgeschlagen'})
            continue
        try:
            roh, _ = p.communicate(timeout=frist)
            ergebnisse.append(json.loads((roh or b'{}').decode('utf-8', 'replace') or '{}'))
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(p.pid), 9)
            except Exception:
                pass
            p.communicate()
            ergebnisse.append({'thema': thema, 'fehler': 'Zeitlimit ueberschritten'})
        except Exception as e:
            ergebnisse.append({'thema': thema, 'fehler': str(e)[:60]})
    return ergebnisse


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--einmal':
        print(json.dumps(recherchiere(sys.argv[2]), ensure_ascii=False))
    elif len(sys.argv) > 1 and sys.argv[1] == '--an':
        print('Subagenten:', 'AN' if setze(True) else 'AUS')
    elif len(sys.argv) > 1 and sys.argv[1] == '--aus':
        print('Subagenten:', 'AN' if setze(False) else 'AUS')
    elif len(sys.argv) > 1 and sys.argv[1] == '--status':
        print('Subagenten:', 'AN' if ist_an() else 'AUS')
    else:
        print(__doc__)
