#!/usr/bin/env python3
"""PIpix im Netz: suchen, Wikipedia, GitHub, Seiten lesen.

Alles mit der Standardbibliothek — kein zusaetzliches Paket auf dem Pi 3B+.
Kein Browser noetig: HTML wird geparst und zu Text reduziert. Das spart auf
einem Geraet mit 964 MB RAM mehrere hundert MB gegenueber Chromium.

Sicherheit:
  * nur http/https
  * keine lokalen oder privaten Ziele (localhost, 127.*, 10.*, 172.16-31.*, 192.168.*, .local)
    — der Agent soll nicht versehentlich das Heimnetz oder das Panel abgrasen
  * harte Groessen- und Zeitlimits, damit eine Antwort nie haengen bleibt
"""
import html
import ipaddress
import json
import os
import re
import socket
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

BOT_UA = ('PIpix/1.0 (Raspberry Pi Sprachassistent; '
          '+https://example.invalid/pipix) Python-urllib')
BROWSER_UA = ('Mozilla/5.0 (X11; Linux armv7l) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/120.0 Safari/537.36')

_SUCH_CACHE = {}
MAX_BYTES = 400_000          # nie mehr als 400 KB laden
ZEIT_LIMIT = 12              # Sekunden
VERBOTEN = {'localhost', 'localhost.localdomain', 'ip6-localhost'}


SPERREN = []        # Zeichen, dass die Suche uns drosselt (je Prozess, also je Subagent)


class NetzFehler(Exception):
    pass


# --------------------------------------------------------------------------
# Sicherheitsnetz
# --------------------------------------------------------------------------
def _pruefe_ziel(url):
    """Wirft NetzFehler, wenn das Ziel nicht ins offene Netz gehoert."""
    try:
        teile = urllib.parse.urlsplit(url)
    except Exception:
        raise NetzFehler('Die Adresse ist unlesbar.')
    if teile.scheme not in ('http', 'https'):
        raise NetzFehler('Nur http und https sind erlaubt.')
    host = (teile.hostname or '').lower().strip('.')
    if not host:
        raise NetzFehler('Keine Adresse angegeben.')
    if host in VERBOTEN or host.endswith('.local') or host.endswith('.lan'):
        raise NetzFehler('Lokale Ziele sind gesperrt.')
    # IP direkt? Dann Privatbereiche ausschliessen
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise NetzFehler('Private IP-Bereiche sind gesperrt.')
    except ValueError:
        # Name: aufloesen und pruefen, was wirklich dahinter steckt
        try:
            for familie, _, _, _, adresse in socket.getaddrinfo(host, None):
                if familie in (socket.AF_INET, socket.AF_INET6):
                    ip = ipaddress.ip_address(adresse[0])
                    if ip.is_private or ip.is_loopback or ip.is_link_local:
                        raise NetzFehler('Der Name zeigt auf ein privates Ziel.')
        except socket.gaierror:
            raise NetzFehler('Der Name ist nicht aufloesbar.')
    return teile


# Manche Netze (Handy-Hotspot) geben eine IPv6-Adresse, leiten sie aber nicht weiter. Python probiert die
# IPv6-Ziele dann einzeln bis zum Zeitablauf, und alles "haengt". Antwortet IPv6 nicht, zaehlt nur IPv4.
_getaddrinfo = socket.getaddrinfo
_v6 = [0.0, True]                       # (zuletzt geprueft, geht)


def _v6_geht():
    if time.time() - _v6[0] > 120:
        _v6[0] = time.time()
        try:
            with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as s:
                s.settimeout(1.5)
                s.connect(('2606:4700:4700::1111', 443))
            _v6[1] = True
        except OSError:
            _v6[1] = False
    return _v6[1]


def _ohne_totes_v6(*args, **kw):
    treffer = _getaddrinfo(*args, **kw)
    v4 = [t for t in treffer if t[0] == socket.AF_INET]
    return treffer if not v4 or len(v4) == len(treffer) or _v6_geht() else v4


socket.getaddrinfo = _ohne_totes_v6


def _hole(url, timeout=ZEIT_LIMIT, browser_ua=False, max_bytes=MAX_BYTES):
    _pruefe_ziel(url)
    kopf = {
        'User-Agent': BROWSER_UA if browser_ua else BOT_UA,
        'Accept-Language': 'de,en;q=0.8',
        'Accept': 'text/html,application/json;q=0.9,*/*;q=0.8',
    }
    req = urllib.request.Request(url, headers=kopf)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            roh = r.read(max_bytes)
            return roh.decode('utf-8', 'replace'), r.status
    except urllib.error.HTTPError as e:
        raise NetzFehler('HTTP %s von %s' % (e.code, urllib.parse.urlsplit(url).hostname))
    except urllib.error.URLError as e:
        raise NetzFehler('Nicht erreichbar: %s' % getattr(e, 'reason', e))
    except socket.timeout:
        raise NetzFehler('Zeitlimit von %d s ueberschritten.' % timeout)


def hole_bytes(url, timeout=ZEIT_LIMIT, max_bytes=8_000_000, browser_ua=True):
    """Rohbytes holen (fuer Bilder). Gleiche Sicherheitspruefung wie _hole."""
    _pruefe_ziel(url)
    req = urllib.request.Request(url, headers={
        'User-Agent': BROWSER_UA if browser_ua else BOT_UA,
        'Accept-Language': 'de,en;q=0.8'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(max_bytes), r.status
    except urllib.error.HTTPError as e:
        raise NetzFehler('HTTP %s von %s' % (e.code, urllib.parse.urlsplit(url).hostname))
    except urllib.error.URLError as e:
        raise NetzFehler('Nicht erreichbar: %s' % getattr(e, 'reason', e))
    except socket.timeout:
        raise NetzFehler('Zeitlimit von %d s ueberschritten.' % timeout)


def _json(url, timeout=ZEIT_LIMIT):
    text, _ = _hole(url, timeout=timeout)
    try:
        return json.loads(text)
    except Exception:
        raise NetzFehler('Antwort war kein JSON.')


# --------------------------------------------------------------------------
# HTML zu Text
# --------------------------------------------------------------------------
class _TextSammler(HTMLParser):
    """HTML zu lesbarem Text: Skripte, Styles und Navigation fallen weg."""
    WEG = {'script', 'style', 'noscript', 'svg', 'head', 'nav', 'footer', 'form'}
    BLOCK = {'p', 'div', 'br', 'li', 'tr', 'h1', 'h2', 'h3', 'h4', 'section', 'article'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stuecke = []
        self._tiefe_weg = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.WEG:
            self._tiefe_weg += 1
        elif tag in self.BLOCK and not self._tiefe_weg:
            self.stuecke.append('\n')

    def handle_endtag(self, tag):
        if tag in self.WEG and self._tiefe_weg:
            self._tiefe_weg -= 1
        elif tag in self.BLOCK and not self._tiefe_weg:
            self.stuecke.append('\n')

    def handle_data(self, daten):
        if not self._tiefe_weg:
            self.stuecke.append(daten)


def html_zu_text(roh, max_zeichen=6000):
    s = _TextSammler()
    try:
        s.feed(roh)
    except Exception:
        pass
    text = ''.join(s.stuecke)
    text = re.sub(r'[ \t\r\f\v]+', ' ', text)
    text = re.sub(r'\n\s*\n+', '\n', text)
    text = '\n'.join(z.strip() for z in text.split('\n') if z.strip())
    if len(text) > max_zeichen:
        text = text[:max_zeichen].rsplit(' ', 1)[0] + ' …'
    return text.strip()


# --------------------------------------------------------------------------
# Websuche (Bing-HTML, kein Schluessel noetig)
# --------------------------------------------------------------------------
def _bing_ziel(href):
    """Bing verpackt manche Treffer in /ck/a?u=a1<base64>."""
    if 'bing.com/ck/a' not in href:
        return href
    try:
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(href).query)
        u = q.get('u', [''])[0]
        if u.startswith('a1'):
            import base64
            roh = u[2:]
            roh += '=' * (-len(roh) % 4)
            return base64.urlsafe_b64decode(roh).decode('utf-8', 'replace')
    except Exception:
        pass
    return href


def suche(frage, anzahl=5):
    """Websuche ueber Bing. Rueckgabe: Liste von {titel, url, auszug}."""
    frage = (frage or '').strip()
    if not frage:
        return []
    zwischen = _SUCH_CACHE.get(frage.lower())
    if zwischen and time.time() - zwischen[1] < 600:
        return zwischen[0][:anzahl]
    url = 'https://www.bing.com/search?' + urllib.parse.urlencode(
        {'q': frage, 'setlang': 'de', 'cc': 'de', 'count': str(max(5, anzahl))})
    roh = ''
    letzter = None
    # Bing drosselt gern, wenn mehrere Suchen kurz hintereinander kommen:
    # zweimal mit Pause wiederholen, bevor aufgegeben wird.
    for versuch in range(3):
        try:
            roh, _status = _hole(url, browser_ua=True)
            if 'b_algo' in roh:
                break
            letzter = 'keine Trefferliste erhalten'
        except NetzFehler as e:
            letzter = str(e)
        SPERREN.append(letzter)
        time.sleep(2 + 2 * versuch)
    if 'b_algo' not in roh:
        raise NetzFehler('Die Suche ist gerade blockiert (%s). Andere Begriffe versuchen oder '
                         'spaeter nochmal — oder direkt eine bekannte Seite lesen.' % (letzter or '?'))
    treffer = []
    for block in re.findall(r'<li class="b_algo".*?</li>', roh, re.S):
        m = re.search(r'<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not m:
            continue
        ziel = _bing_ziel(html.unescape(m.group(1)))
        titel = html_zu_text(m.group(2), 200).replace('\n', ' ')
        auszug = ''
        a = re.search(r'<p[^>]*>(.*?)</p>', block, re.S)
        if a:
            auszug = html_zu_text(a.group(1), 300).replace('\n', ' ')
        if titel and ziel:
            treffer.append({'titel': titel, 'url': ziel, 'auszug': auszug})
        if len(treffer) >= anzahl:
            break
    if treffer:
        _SUCH_CACHE[frage.lower()] = (treffer, time.time())
    return treffer


# --------------------------------------------------------------------------
# Relevanz: Bing beachtet bei Bot-Anfragen oft nur den ersten Begriff.
# Live gemessen (08.12.2026): "Hermes Agent Nous Research Architektur" -> nur
# Paketversand-Seiten. Darum: zweite Quelle (Bing News), eine Variante, und
# jeder Treffer muss die Suchbegriffe wirklich enthalten.
# --------------------------------------------------------------------------
_STOPP = set('''
der die das den dem des ein eine einer eines einem einen und oder aber auch als am an auf aus bei bis
durch fuer gegen im in ins ist sind war wird werden wie was wer wo wann warum welche welcher welches mit
nach nicht noch nur ob ohne sich so um unter vom von vor zu zum zur ueber zwischen es er sie wir ihr ich
du man mehr sehr bitte kann koennen gibt gibt's alle allem dazu dabei sowie bzw etc
the a an and or of for to in on at by with from is are was what how why which who when about into vs versus
aktuell aktuelle aktuellen aktueller neueste neuesten heute jetzt
antworte antwort nutze nutzen benutze verwende liefere gib nenne schreibe fasse zusammen streng hoechstens
maximal zeichen woerter saetze kurz knapp genau format suche recherchiere finde pruefe
seite_lesen web_suche seite_js youtube_suche github_suche wikipedia_suche recherche_parallel seite_ansehen
'''.split())


def _norm(s):
    s = str(s or '').lower()
    for a, b in (('ä', 'ae'), ('ö', 'oe'), ('ü', 'ue'), ('ß', 'ss')):
        s = s.replace(a, b)
    return s


def begriffe(text, max_anzahl=8):
    """Die tragenden Suchbegriffe eines Satzes (ohne Fuell- und Anweisungswoerter)."""
    terme, gesehen = [], set()
    for t in re.findall(r'[\wÄÖÜäöüß][\w\-.+#ÄÖÜäöüß]*', str(text or '')):
        t = t.strip('.-')
        n = _norm(t)
        if not n or n in _STOPP or n in gesehen:
            continue
        if len(n) < 3 and not re.search(r'[\dA-ZÄÖÜ]', t):   # "kW", "KI", "5G" behalten
            continue
        gesehen.add(n)
        terme.append(t)
        if len(terme) >= max_anzahl:
            break
    return terme


def relevanz(treffer, terme):
    """Anteil der Suchbegriffe, die in Titel, Auszug oder Adresse vorkommen (0..1)."""
    if not terme:
        return 1.0
    heu = _norm('%s %s %s' % (treffer.get('titel', ''), treffer.get('auszug', ''),
                              re.sub(r'[/_.\-?=&]', ' ', treffer.get('url', ''))))
    gequetscht = re.sub(r'[\s\-]', '', heu)
    hits = 0
    for t in terme:
        n = _norm(t)
        if n in heu or n.replace('-', '') in gequetscht:
            hits += 1
    return hits / float(len(terme))


def news_suche(frage, anzahl=8):
    """Bing News als RSS: beachtet alle Begriffe und liefert Datum + Quelle."""
    url = 'https://www.bing.com/news/search?' + urllib.parse.urlencode(
        {'q': frage, 'format': 'rss', 'setlang': 'de', 'cc': 'de'})
    roh, _ = _hole(url, browser_ua=True)
    treffer = []
    for item in re.findall(r'<item>(.*?)</item>', roh, re.S):
        def feld(name):
            m = re.search(r'<%s>(.*?)</%s>' % (name, name), item, re.S)
            return html.unescape(m.group(1)).strip() if m else ''
        link = feld('link')
        if 'url=' in link:
            link = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query).get('url', [link])[0]
        datum = ''
        try:
            from email.utils import parsedate_to_datetime
            datum = parsedate_to_datetime(feld('pubDate')).strftime('%d.%m.%Y')
        except Exception:
            pass
        titel = html_zu_text(feld('title'), 200).replace('\n', ' ')
        if titel and link.startswith('http'):
            treffer.append({'titel': titel, 'url': link, 'datum': datum,
                            'auszug': html_zu_text(feld('description'), 300).replace('\n', ' ')})
        if len(treffer) >= anzahl:
            break
    return treffer


def suche_relevant(frage, anzahl=6, min_relevanz=0.5, mit_news=True):
    """Web + News + eine Variante; nur Treffer, die die Suchbegriffe enthalten.

    Rueckgabe wie suche(), zusaetzlich 'relevanz' (0..1), 'herkunft', ggf. 'datum'.
    Hoechstens zwei Treffer je Domain, damit nicht eine Seite alles bestimmt."""
    frage = (frage or '').strip()
    terme = begriffe(frage)
    if not terme:
        return suche(frage, anzahl)
    alle, fehler = {}, []

    def nimm(liste, herkunft):
        for rang, t in enumerate(liste):
            u = (t.get('url') or '').split('#')[0]
            if not u:
                continue
            r = relevanz(t, terme)
            if u not in alle or r > alle[u]['relevanz']:
                alle[u] = dict(t, url=u, relevanz=round(r, 2), herkunft=herkunft, rang=rang)

    def gute():
        passend = [t for t in alle.values() if t['relevanz'] >= min_relevanz]
        if passend or len(terme) < 3:
            return passend
        # Notnagel bei vielen Begriffen: mindestens zwei muessen drinstehen (als schwach markiert)
        return [dict(t, schwach=True) for t in alle.values()
                if round(t['relevanz'] * len(terme)) >= 2]

    for quelle, holen in (('web', lambda: suche(frage, 10)),
                          ('news', lambda: news_suche(frage, 10) if mit_news else [])):
        try:
            nimm(holen(), quelle)
        except NetzFehler as e:
            fehler.append(str(e))
    # Variante: ersten Begriff nach hinten — Bing klebt sonst am mehrdeutigen Kopfwort
    if len(gute()) < anzahl and len(terme) >= 3:
        try:
            nimm(suche(' '.join(terme[1:] + terme[:1]), 10), 'web')
        except NetzFehler as e:
            fehler.append(str(e))
    if not alle and fehler:
        raise NetzFehler(fehler[0])

    ergebnis, je_domain = [], {}
    for t in sorted(gute(), key=lambda t: (-t['relevanz'], t['rang'])):
        dom = (urllib.parse.urlsplit(t['url']).hostname or '').replace('www.', '')
        if je_domain.get(dom, 0) >= 2:
            continue
        je_domain[dom] = je_domain.get(dom, 0) + 1
        ergebnis.append(t)
        if len(ergebnis) >= anzahl:
            break
    return ergebnis


def json_kompakt(text, max_zeichen=4000):
    """API-Antworten (z. B. api.github.com) als 'feld: wert'-Zeilen ohne URL-Ballast.

    Sonst bestehen die ersten Kilobyte nur aus *_url-Feldern und die eigentlichen
    Werte (stargazers_count, forks_count, license ...) fallen hinten raus."""
    try:
        daten = json.loads(text)
    except Exception:
        return None
    zeilen = []

    def lauf(wert, pfad, tiefe):
        if len(zeilen) > 200 or tiefe > 4:
            return
        if isinstance(wert, dict):
            for k, v in wert.items():
                if not str(k).endswith('_url') and k not in ('url', 'node_id', 'gravatar_id'):
                    lauf(v, '%s.%s' % (pfad, k) if pfad else str(k), tiefe + 1)
        elif isinstance(wert, list):
            for i, v in enumerate(wert[:10]):
                lauf(v, '%s[%d]' % (pfad, i), tiefe + 1)
        elif wert not in (None, '', False) and not (isinstance(wert, str) and wert.startswith('http')):
            zeilen.append('%s: %s' % (pfad, str(wert)[:300]))

    lauf(daten, '', 0)
    return '\n'.join(zeilen)[:max_zeichen] if zeilen else None


def fokus(text, terme, max_zeichen=3000):
    """Aus einem langen Seitentext die Absaetze holen, in denen die Suchbegriffe stehen.

    Vorher wurden nur die ersten Zeichen genommen — das sind meist Menue, Header
    und Cookie-Hinweis. Behalten: Titelzeilen, die passendsten Absaetze (mit
    Folgezeile, dort steht oft die Zahl), in Originalreihenfolge."""
    text = str(text or '')
    if len(text) <= max_zeichen or not terme:
        return text[:max_zeichen]
    zeilen = []
    for z in text.split('\n'):
        z = z.strip()
        if len(z) > 600:   # Fliesstext ohne Absaetze in Saetze zerlegen
            zeilen.extend(s.strip() for s in re.split(r'(?<=[.!?])\s+', z) if s.strip())
        elif z:
            zeilen.append(z)
    tn = [_norm(t) for t in terme]
    bewertet = []
    for i, z in enumerate(zeilen):
        zn = _norm(z)
        hits = sum(1 for t in tn if t in zn)
        if hits:
            punkte = hits * 2 + (1 if re.search(r'\d', z) else 0) + min(len(z), 400) / 400.0
            bewertet.append((punkte, i))
    gewaehlt = set(range(min(2, len(zeilen))))
    laenge = sum(len(zeilen[i]) + 1 for i in gewaehlt)
    for _p, i in sorted(bewertet, reverse=True):
        for j in (i, i + 1):
            if j < len(zeilen) and j not in gewaehlt and laenge + len(zeilen[j]) < max_zeichen:
                gewaehlt.add(j)
                laenge += len(zeilen[j]) + 1
        if laenge >= max_zeichen * 0.95:
            break
    teile, vorher = [], -1
    for i in sorted(gewaehlt):
        if teile and i != vorher + 1:
            teile.append('…')
        teile.append(zeilen[i])
        vorher = i
    return '\n'.join(teile)[:max_zeichen]


def suche_text(frage, anzahl=5):
    """Fuer das Werkzeug web_suche: nur passende Treffer, mit Datum bei News."""
    treffer = suche_relevant(frage, anzahl)
    if not treffer:
        roh = suche(frage, anzahl)
        if not roh:
            return 'Keine Treffer fuer "%s".' % frage
        kopf = ('Kein Treffer enthielt die Suchbegriffe — Rohtreffer, vermutlich themenfremd. '
                'Begriffe aendern (Eigenname zuerst, englisch, oder bekannte Seite direkt lesen):\n')
        return kopf + '\n'.join('%d. %s\n   %s' % (i, t['titel'], t['url'])
                                for i, t in enumerate(roh, 1))
    zeilen = []
    for i, t in enumerate(treffer, 1):
        datum = (' · %s' % t['datum']) if t.get('datum') else ''
        zeilen.append('%d. %s%s\n   %s\n   %s' % (i, t['titel'], datum, t['url'], t['auszug'][:200]))
    return '\n'.join(zeilen)


# --------------------------------------------------------------------------
# Wikipedia
# --------------------------------------------------------------------------
def wikipedia(begriff, sprache='de', zeichen=1200):
    """Zusammenfassung eines Wikipedia-Artikels."""
    begriff = (begriff or '').strip()
    if not begriff:
        raise NetzFehler('Kein Begriff angegeben.')
    titel = urllib.parse.quote(begriff.replace(' ', '_'))
    url = 'https://%s.wikipedia.org/api/rest_v1/page/summary/%s' % (sprache, titel)
    try:
        daten = _json(url)
    except NetzFehler:
        # Zweiter Versuch: Such-API, falls der genaue Titel nicht passt
        such = ('https://%s.wikipedia.org/w/api.php?action=query&list=search'
                '&srsearch=%s&format=json&srlimit=1&utf8=1' % (sprache, urllib.parse.quote(begriff)))
        d = _json(such)
        treffer = (d.get('query') or {}).get('search') or []
        if not treffer:
            raise NetzFehler('Wikipedia kennt "%s" nicht.' % begriff)
        ziel = urllib.parse.quote(treffer[0]['title'].replace(' ', '_'))
        daten = _json('https://%s.wikipedia.org/api/rest_v1/page/summary/%s' % (sprache, ziel))
    auszug = daten.get('extract') or ''
    if len(auszug) > zeichen:
        auszug = auszug[:zeichen].rsplit(' ', 1)[0] + ' …'
    return {'titel': daten.get('title') or begriff,
            'auszug': auszug,
            'url': ((daten.get('content_urls') or {}).get('desktop') or {}).get('page', '')}


def wikipedia_text(begriff, sprache='de', zeichen=1200):
    w = wikipedia(begriff, sprache, zeichen)
    return '%s\n\n%s\n\n%s' % (w['titel'], w['auszug'], w['url'])


# --------------------------------------------------------------------------
# GitHub
# --------------------------------------------------------------------------
def github(art, frage, anzahl=5):
    """GitHub durchsuchen: art = repos | code | issues | user"""
    frage = (frage or '').strip()
    art = (art or 'repos').lower()
    if art == 'user':
        daten = _json('https://api.github.com/users/%s' % urllib.parse.quote(frage))
        return [{'titel': daten.get('login') or frage,
                 'url': daten.get('html_url') or '',
                 'auszug': ' · '.join(x for x in (daten.get('name'),
                                                  daten.get('bio'),
                                                  ('%d Repos' % daten['public_repos'])
                                                  if daten.get('public_repos') is not None else '',
                                                  ('%d Sterne' % daten['stargazers_count'])
                                                  if daten.get('stargazers_count') is not None else '')
                                     if x)}]
    if art == 'code':
        raise NetzFehler('Die GitHub-Code-Suche verlangt einen Token. '
                          'Nach Repositories und Issues kann ich ohne Token suchen.')
    if art not in ('repos', 'issues'):
        art = 'repos'
    endpunkt = {'repos': 'repositories', 'issues': 'issues'}[art]
    url = 'https://api.github.com/search/%s?per_page=%d&q=%s' % (
        endpunkt, max(1, anzahl), urllib.parse.quote_plus(frage))
    daten = _json(url)
    ergebnis = []
    for e in (daten.get('items') or [])[:anzahl]:
        if art == 'repos':
            ergebnis.append({
                'titel': e.get('full_name') or '',
                'url': e.get('html_url') or '',
                'auszug': '%s · ★ %d · %s' % ((e.get('description') or '')[:120],
                                             e.get('stargazers_count') or 0,
                                             e.get('language') or '?'),
            })
        else:
            ergebnis.append({
                'titel': e.get('title') or e.get('name') or '',
                'url': e.get('html_url') or '',
                'auszug': (e.get('body') or '')[:160].replace('\n', ' '),
            })
    return ergebnis


def github_text(art, frage, anzahl=5):
    try:
        treffer = github(art, frage, anzahl)
    except NetzFehler as e:
        # Rate-Limit ist der haeufigste Fall
        if 'HTTP 403' in str(e) or 'HTTP 429' in str(e):
            return ('GitHub begrenzt gerade die Anfragen (ohne Token 60 pro Stunde). '
                    'Spaeter nochmal versuchen.')
        raise
    if not treffer:
        return 'Keine GitHub-Treffer fuer "%s".' % frage
    zeilen = []
    for i, t in enumerate(treffer, 1):
        zeilen.append('%d. %s\n   %s\n   %s' % (i, t['titel'], t['url'], t['auszug']))
    return '\n'.join(zeilen)


# --------------------------------------------------------------------------
# YouTube-Suche (ohne Browser: die Treffer stehen im HTML)
# --------------------------------------------------------------------------
def youtube_suche(frage, anzahl=6):
    """Sucht Videos auf YouTube. Rueckgabe: Liste von dicts mit id, titel, kanal,
    alter, dauer, views."""
    frage = (frage or '').strip()
    if not frage:
        return []
    url = 'https://www.youtube.com/results?' + urllib.parse.urlencode(
        {'search_query': frage, 'hl': 'de'})
    roh, _ = _hole(url, browser_ua=True, max_bytes=3_000_000)
    m = re.search(r'var ytInitialData\s*=\s*(\{.*?\});</script>', roh, re.S)
    if not m:
        raise NetzFehler('YouTube hat keine Trefferliste geliefert.')
    try:
        daten = json.loads(m.group(1))
    except Exception:
        raise NetzFehler('Die Trefferliste war nicht lesbar.')
    treffer = []

    def lauf(knoten):
        if isinstance(knoten, dict):
            v = knoten.get('videoRenderer')
            if isinstance(v, dict):
                runs = (v.get('title') or {}).get('runs') or []
                treffer.append({
                    'id': v.get('videoId') or '',
                    'titel': ''.join(r.get('text', '') for r in runs),
                    'kanal': ((v.get('ownerText') or {}).get('runs') or [{}])[0].get('text', ''),
                    'alter': (v.get('publishedTimeText') or {}).get('simpleText', ''),
                    'dauer': (v.get('lengthText') or {}).get('simpleText', ''),
                    'views': (v.get('viewCountText') or {}).get('simpleText', ''),
                })
            for w in knoten.values():
                lauf(w)
        elif isinstance(knoten, list):
            for w in knoten:
                lauf(w)

    lauf(daten)
    return treffer[:anzahl]


def youtube_suche_text(frage, anzahl=6):
    treffer = youtube_suche(frage, anzahl)
    if not treffer:
        return 'Keine Videos zu "%s" gefunden.' % frage
    zeilen = []
    for i, t in enumerate(treffer, 1):
        zeilen.append('%d. %s\n   %s · %s · %s · %s\n   https://youtu.be/%s'
                      % (i, t['titel'], t['kanal'], t['alter'], t['dauer'],
                         t['views'], t['id']))
    return '\n'.join(zeilen)


# --------------------------------------------------------------------------
# Browser-Laeufe: einer zur Zeit, mit RAM-Pruefung und harter Beendigung
# --------------------------------------------------------------------------
import threading as _threading

_BROWSER_SPERRE = _threading.Lock()
BROWSER_LOG = os.path.expanduser('~/.config/pipix/browser.log')
MIN_FREI_MB = int(os.environ.get('PIPIX_BROWSER_MIN_MB', '220'))
BROWSER_ZEIT = int(os.environ.get('PIPIX_BROWSER_SEK', '40'))


def frei_mb():
    """Verfuegbarer Arbeitsspeicher in MB (MemAvailable)."""
    try:
        with open('/proc/meminfo') as f:
            for zeile in f:
                if zeile.startswith('MemAvailable'):
                    return int(zeile.split()[1]) // 1024
    except Exception:
        pass
    return 9999


def _speicher_abwarten(min_mb=MIN_FREI_MB, max_sek=20):
    """Warten, bis genug RAM frei ist. Gibt False zurueck, wenn nicht."""
    for _ in range(max_sek):
        if frei_mb() >= min_mb:
            return True
        time.sleep(1)
    return False


def _browser_logeintrag(text):
    try:
        with open(BROWSER_LOG, 'a') as f:
            f.write('%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), text))
    except Exception:
        pass


def browser_lauf(url, ziel=None, breite=900, hoehe=1400, art='dom',
                 timeout=None, min_mb=MIN_FREI_MB):
    """Ein einzelner, ueberwachter Chromium-Lauf.

    Regeln, damit der Pi nie in Bedraengnis kommt:
      * nur EIN Browser gleichzeitig — die Sperre hat ein Zeitlimit, damit ein
        haengender Lauf nicht alle weiteren blockiert
      * vor dem Start: mindestens min_mb frei, sonst warten und notfalls abbrechen
      * `communicate()` liest die Ausgabe mit — sonst blockiert Chromium bei viel
        Text auf der vollen Pipe und kommt nie zum Ende
      * bei Zeitueberschreitung: Prozessgruppe toeten und Kind abholen (sonst Zombie)
      * Wegwerf-Profil wird immer geloescht, Sperre immer freigegeben
      * Dauer, Spitze und Speicher werden protokolliert und zurueckgegeben
    """
    _pruefe_ziel(url)
    timeout = BROWSER_ZEIT if timeout is None else timeout
    browser = shutil.which('chromium') or shutil.which('chromium-browser')
    if not browser:
        raise NetzFehler('Kein Chromium installiert.')

    if not _BROWSER_SPERRE.acquire(timeout=60):
        raise NetzFehler('Ein anderer Browser-Lauf haengt seit ueber einer Minute. '
                         'Spaeter nochmal versuchen.')
    profil = None
    p = None
    start = time.time()
    try:
        if not _speicher_abwarten(min_mb):
            raise NetzFehler('Zu wenig Arbeitsspeicher (%d MB frei, %d MB noetig). '
                             'Spaeter nochmal versuchen.' % (frei_mb(), min_mb))
        frei_vorher = frei_mb()
        profil = tempfile.mkdtemp(prefix='chrome-pipix-')
        doko = ziel or os.path.join(tempfile.gettempdir(), 'pipix-browser-%d.out' % os.getpid())
        args = [browser, '--headless=new', '--no-sandbox', '--disable-gpu',
                '--disable-dev-shm-usage', '--single-process', '--no-zygote',
                '--password-store=basic', '--no-first-run', '--no-default-browser-check',
                '--disable-extensions', '--disable-background-networking', '--disable-sync',
                '--disable-translate', '--hide-scrollbars',
                '--virtual-time-budget=6000',
                '--window-size=%d,%d' % (breite, hoehe),
                '--user-data-dir=' + profil]
        if art == 'shot':        # Chromium 150: --single-process haengt bei Screenshots
            args = [x for x in args if x not in ('--single-process', '--no-zygote')]
        else:                    # Bilder aus gilt nur beim Textholen
            args.insert(-1, '--blink-settings=imagesEnabled=false')
        args.append('--screenshot=' + doko if art == 'shot' else '--dump-dom')
        args.append(url)

        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             stdin=subprocess.DEVNULL, start_new_session=True)

        # Speicherspitze nebenher beobachten
        spitze = {'mb': 0}
        fertig = _threading.Event()

        def _messen():
            while not fertig.is_set():
                try:
                    rss = int(subprocess.run(['ps', '-o', 'rss=', '-p', str(p.pid)],
                                             capture_output=True, text=True,
                                             timeout=3).stdout.strip() or 0)
                    spitze['mb'] = max(spitze['mb'], rss // 1024)
                except Exception:
                    pass
                fertig.wait(0.3)

        waechter = _threading.Thread(target=_messen, daemon=True)
        waechter.start()
        try:
            roh, _fehler = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _toete(p)
            p.communicate()
            raise NetzFehler('Browser hat das Zeitlimit von %d s gerissen.' % timeout)
        finally:
            fertig.set()

        dauer = time.time() - start
        frei_nachher = frei_mb()
        info = {'dauer': round(dauer, 1), 'spitze_mb': spitze['mb'],
                'frei_vorher': frei_vorher, 'frei_nachher': frei_nachher,
                'art': art, 'url': url[:120]}
        _browser_logeintrag('%.1fs  %d MB Spitze  frei %d->%d MB  %s'
                            % (dauer, info['spitze_mb'], frei_vorher, frei_nachher, url[:90]))
        if art == 'shot':
            if not os.path.exists(doko):
                raise NetzFehler('Kein Screenshot entstanden.')
            return True, info
        return (roh or b''), info
    finally:
        if p is not None:
            _toete(p)
        if profil:
            shutil.rmtree(profil, ignore_errors=True)
        _BROWSER_SPERRE.release()


def _toete(p):
    """Prozessgruppe hart beenden und das Kind abholen (kein Zombie)."""
    try:
        os.killpg(os.getpgid(p.pid), 9)
    except Exception:
        pass
    try:
        p.kill()
    except Exception:
        pass
    try:
        p.wait(timeout=5)
    except Exception:
        pass


def browser_kosten(info):
    """Kurze Kostenzeile fuer das Modell — damit es den Aufwand einschaetzt."""
    return ('[Browser: %.1f s, %d MB Spitze, Speicher frei %d->%d MB]'
            % (info['dauer'], info['spitze_mb'], info['frei_vorher'], info['frei_nachher']))


# --------------------------------------------------------------------------
# Seite im Browser holen (nur als Notfall fuer JS-Seiten)
# --------------------------------------------------------------------------
def seite_js(url, max_zeichen=6000, timeout=BROWSER_ZEIT):
    """Seite im Browser holen, Text zurueckgeben. Nutzt den ueberwachten Lauf:
    ein Browser zur Zeit, RAM-Pruefung, hartes Ende, Kosten im Rueckgabetext."""
    url = (url or '').strip()
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    roh, info = browser_lauf(url, art='dom', timeout=timeout)
    text = html_zu_text(roh.decode('utf-8', 'replace'), max_zeichen)
    if len(text) < 100:
        text = (text + '\n\n(Die Seite hat auch im Browser kaum Text geliefert.)').strip()
    return text + '\n\n' + browser_kosten(info)


def _os_killpg(pid):
    import os as _os
    import signal as _signal
    try:
        _os.killpg(_os.getpgid(pid), _signal.SIGKILL)
    except Exception:
        pass


# --------------------------------------------------------------------------
# Seite lesen
# --------------------------------------------------------------------------
def seite_lesen(url, max_zeichen=6000):
    """Eine Webseite holen und als lesbaren Text zurueckgeben."""
    url = (url or '').strip()
    if not url:
        raise NetzFehler('Keine Adresse angegeben.')
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    roh, _status = _hole(url, browser_ua=True)
    text = html_zu_text(roh, max_zeichen)
    if len(text) < 200:
        text = (text + '\n\n(Hinweis: die Seite liefert kaum Text — '
                        'vermutlich JavaScript oder eine Sperrseite.)').strip()
    return text


if __name__ == '__main__':
    import sys
    befehl = sys.argv[1] if len(sys.argv) > 1 else ''
    arg = ' '.join(sys.argv[2:])
    try:
        if befehl == 'suche':
            print(suche_text(arg or 'Raspberry Pi'))
        elif befehl == 'news':
            for t in news_suche(arg or 'Raspberry Pi'):
                print('%s · %s\n   %s' % (t['titel'], t['datum'], t['url']))
        elif befehl == 'wiki':
            print(wikipedia_text(arg or 'Raspberry Pi'))
        elif befehl == 'github':
            print(github_text('repos', arg or 'hindsight'))
        elif befehl == 'yt':
            print(youtube_suche_text(arg or 'ai agent news'))
        elif befehl == 'js':
            print(seite_js(arg or 'https://example.com', 800))
        elif befehl == 'seite':
            print(seite_lesen(arg or 'https://example.com'))
        else:
            print(__doc__)
    except NetzFehler as e:
        print('Netzfehler:', e)
