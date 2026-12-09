#!/usr/bin/env python3
"""Google-Plugins fuer PIpix: Gmail, Drive, Tabellen. Nur Standardbibliothek.

Jedes Plugin ist ein eigener kleiner MCP-Server und laesst sich in pipix mit /plugins
einzeln ein- und ausschalten. Was etwas veraendert, fragt immer erst nach.

  python3 google_mcp.py anmelden [client_secret.json]   einmalig einrichten
  python3 google_mcp.py abmelden                         Zugang widerrufen und loeschen
  python3 google_mcp.py gmail|drive|tabellen             (startet PIpix selbst)
"""
import base64
import hashlib
import html
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage

ORDNER = os.path.expanduser('~/.config/pipix')
ZUGANG = os.environ.get('PIPIX_GOOGLE') or os.path.join(ORDNER, 'google.json')
PLUGINS = ('gmail', 'drive', 'tabellen')
UMLEITUNG = 'http://127.0.0.1:8765'
MAIL_MAX = 1500          # so viel passt in die Rueckfrage: nichts geht ungesehen raus
_token = ['', 0.0]

_G = 'https://www.googleapis.com/auth/'
RECHTE_LESEN = [_G + 'gmail.readonly', _G + 'drive.readonly', _G + 'spreadsheets.readonly']
RECHTE_ALLES = [_G + 'gmail.readonly', _G + 'gmail.compose', _G + 'drive.readonly', _G + 'drive.file',
                _G + 'spreadsheets']


def zugang():
    try:
        with open(ZUGANG, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _adresse(url):
    """Nur fuer Tests: Anfragen auf einen Schein-Google auf diesem Rechner umbiegen."""
    test = os.environ.get('PIPIX_GOOGLE_TEST', '')
    if test.startswith('http://127.0.0.1:'):
        return re.sub(r'^https://[^/]+', test, url)
    return url


def _http(url, daten=None, kopf=None, methode=None, roh=False):
    req = urllib.request.Request(_adresse(url), data=daten, headers=kopf or {}, method=methode)
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            inhalt = r.read(2_000_000)
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read())
            grund = d.get('error_description') or (d.get('error') or {}).get('message') or d.get('error')
        except Exception:
            grund = ''
        raise RuntimeError('Google %s: %s' % (e.code, str(grund)[:200]))
    if roh:
        return inhalt
    return json.loads(inhalt) if inhalt.strip() else {}


def _zugriff():
    if time.time() < _token[1]:
        return _token[0]
    z = zugang()
    if not z.get('refresh_token'):
        raise RuntimeError('Noch nicht angemeldet. Auf dem Pi: python3 ~/pipix/google_mcp.py anmelden')
    try:
        d = _http('https://oauth2.googleapis.com/token', urllib.parse.urlencode({
            'client_id': z['client_id'], 'client_secret': z['client_secret'],
            'refresh_token': z['refresh_token'], 'grant_type': 'refresh_token'}).encode())
    except RuntimeError as e:
        raise RuntimeError('%s. Neu anmelden: python3 ~/pipix/google_mcp.py anmelden' % e)
    _token[0], _token[1] = d['access_token'], time.time() + int(d.get('expires_in', 3600)) - 60
    return _token[0]


def api(url, params=None, koerper=None, methode=None, roh=False):
    if params:
        url += '?' + urllib.parse.urlencode(params, doseq=True)
    kopf = {'Authorization': 'Bearer ' + _zugriff()}
    daten = None
    if koerper is not None:
        daten = koerper if isinstance(koerper, bytes) else json.dumps(koerper).encode()
        kopf['Content-Type'] = 'application/json'
    return _http(url, daten, kopf, methode, roh)


def _teil(wert):
    return urllib.parse.quote(str(wert), safe='')


# --- Gmail ------------------------------------------------------------------
GMAIL = 'https://gmail.googleapis.com/gmail/v1/users/me'


def _kopfzeilen(m):
    return {h['name'].lower(): h['value'] for h in (m.get('payload') or {}).get('headers', [])}


def _mailtext(teil, art):
    if teil.get('mimeType') == art and (teil.get('body') or {}).get('data'):
        d = teil['body']['data']
        return base64.urlsafe_b64decode(d + '=' * (-len(d) % 4)).decode('utf-8', 'replace')
    for t in teil.get('parts') or []:
        x = _mailtext(t, art)
        if x:
            return x
    return ''


def gmail_suchen(a):
    r = api(GMAIL + '/messages', {'q': a.get('suche', ''), 'maxResults': min(int(a.get('anzahl') or 8), 15)})
    aus = []
    for m in r.get('messages') or []:
        d = api(GMAIL + '/messages/' + _teil(m['id']),
                {'format': 'metadata', 'metadataHeaders': ['From', 'Subject', 'Date']})
        k = _kopfzeilen(d)
        aus.append('id %s | %s | %s | %s\n  %s' % (m['id'], k.get('date', ''), k.get('from', ''),
                                                  k.get('subject', ''), html.unescape(d.get('snippet', ''))[:160]))
    return '\n'.join(aus) or 'Keine Mails gefunden.'


def gmail_lesen(a):
    d = api(GMAIL + '/messages/' + _teil(a['id']), {'format': 'full'})
    k = _kopfzeilen(d)
    text = _mailtext(d.get('payload') or {}, 'text/plain')
    if not text:
        roh = _mailtext(d.get('payload') or {}, 'text/html')
        roh = re.sub(r'(?is)<(style|script)[^>]*>.*?</\1>', ' ', roh)
        text = html.unescape(re.sub(r'<[^>]+>', ' ', roh))
    return 'Von: %s\nAn: %s\nDatum: %s\nBetreff: %s\n\n%s' % (
        k.get('from', ''), k.get('to', ''), k.get('date', ''), k.get('subject', ''),
        re.sub(r'[ \t]+', ' ', text).strip()[:4000])


def _mail(a):
    if len(a.get('text', '')) > MAIL_MAX:
        raise RuntimeError('Text zu lang (hoechstens %d Zeichen).' % MAIL_MAX)
    m = EmailMessage()
    m['To'], m['Subject'] = a['an'], a['betreff']      # Zeilenumbrueche lehnt EmailMessage ab
    m.set_content(a['text'])
    return base64.urlsafe_b64encode(m.as_bytes()).decode()


def gmail_entwurf(a):
    api(GMAIL + '/drafts', koerper={'message': {'raw': _mail(a)}})
    return 'Entwurf an %s liegt in Gmail (nicht gesendet).' % a['an']


def gmail_senden(a):
    api(GMAIL + '/messages/send', koerper={'raw': _mail(a)})
    return 'Mail an %s gesendet.' % a['an']


# --- Drive ------------------------------------------------------------------
DRIVE = 'https://www.googleapis.com/drive/v3/files'


def drive_suchen(a):
    wort = str(a.get('suche', '')).replace('\\', '\\\\').replace("'", "\\'")
    q = 'trashed = false' + (" and fullText contains '%s'" % wort if wort else '')
    p = {'q': q, 'pageSize': 15, 'fields': 'files(id,name,mimeType,modifiedTime)'}
    if not wort:
        p['orderBy'] = 'modifiedTime desc'
    r = api(DRIVE, p)
    return '\n'.join('id %s | %s | %s | %s' % (f['id'], f['name'], f.get('mimeType', '').split('.')[-1],
                                              f.get('modifiedTime', '')[:10])
                     for f in r.get('files') or []) or 'Nichts gefunden.'


def drive_lesen(a):
    f = api(DRIVE + '/' + _teil(a['id']), {'fields': 'name,mimeType,size'})
    art = f.get('mimeType', '')
    if art.startswith('application/vnd.google-apps.'):
        ziel = 'text/csv' if art.endswith('spreadsheet') else 'text/plain'
        roh = api(DRIVE + '/' + _teil(a['id']) + '/export', {'mimeType': ziel}, roh=True)
    elif art.startswith('text/') or art in ('application/json', 'application/xml'):
        if int(f.get('size') or 0) > 1_000_000:
            return '%s ist zu gross zum Lesen.' % f['name']
        roh = api(DRIVE + '/' + _teil(a['id']), {'alt': 'media'}, roh=True)
    else:
        return '%s (%s) kann ich nicht als Text lesen.' % (f['name'], art)
    return '%s\n\n%s' % (f['name'], roh.decode('utf-8-sig', 'replace')[:4000])


def drive_anlegen(a):
    grenze = 'pipix' + secrets.token_hex(12)
    koerper = ('--%s\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n%s\r\n'
               '--%s\r\nContent-Type: text/plain; charset=UTF-8\r\n\r\n%s\r\n--%s--\r\n'
               % (grenze, json.dumps({'name': a['name']}), grenze, a['text'][:MAIL_MAX], grenze)).encode()
    if len(a['text']) > MAIL_MAX:
        raise RuntimeError('Text zu lang (hoechstens %d Zeichen).' % MAIL_MAX)
    d = _http('https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart', koerper,
              {'Authorization': 'Bearer ' + _zugriff(),
               'Content-Type': 'multipart/related; boundary=' + grenze})
    return 'Datei "%s" angelegt (id %s).' % (a['name'], d.get('id', '?'))


# --- Tabellen ---------------------------------------------------------------
SHEETS = 'https://sheets.googleapis.com/v4/spreadsheets/'


def tabellen_lesen(a):
    bereich = a.get('bereich') or 'A1:Z100'
    r = api(SHEETS + _teil(a['id']) + '/values/' + _teil(bereich))
    return '\n'.join(' | '.join(str(z) for z in zeile) for zeile in r.get('values') or [])[:4000] or 'Leer.'


def tabellen_anhaengen(a):
    zeile = a.get('werte')
    if not isinstance(zeile, list) or not zeile:
        raise RuntimeError('werte muss eine Liste sein, z. B. ["09.12.", "Strom", 42]')
    # RAW: Text bleibt Text, auch wenn er mit = beginnt (keine eingeschleusten Formeln)
    api(SHEETS + _teil(a['id']) + '/values/' + _teil(a.get('bereich') or 'A1') + ':append?valueInputOption=RAW',
        koerper={'values': [zeile]})
    return 'Zeile angehaengt.'


# --- Werkzeuge --------------------------------------------------------------
def _s(beschreibung):
    return {'type': 'string', 'description': beschreibung}


_MAIL_FELDER = {'an': _s('Empfaenger'), 'betreff': _s('Betreff'), 'text': _s('Text, hoechstens %d Zeichen' % MAIL_MAX)}

# plugin -> (name, funktion, nur_lesend, beschreibung, felder, pflicht)
WERKZEUGE = {
    'gmail': [
        ('suchen', gmail_suchen, True, 'Gmail durchsuchen (Gmail-Suchsyntax, z. B. is:unread newer_than:2d)',
         {'suche': _s('Suchanfrage'), 'anzahl': {'type': 'integer'}}, []),
        ('lesen', gmail_lesen, True, 'Eine Mail lesen', {'id': _s('id aus suchen')}, ['id']),
        ('entwurf', gmail_entwurf, False, 'Mail als Entwurf speichern', _MAIL_FELDER, list(_MAIL_FELDER)),
        ('senden', gmail_senden, False, 'Mail senden', _MAIL_FELDER, list(_MAIL_FELDER)),
    ],
    'drive': [
        ('suchen', drive_suchen, True, 'Dateien in Google Drive suchen (leer = zuletzt geaendert)',
         {'suche': _s('Suchwort')}, []),
        ('lesen', drive_lesen, True, 'Datei, Dokument oder Tabelle als Text lesen', {'id': _s('Datei-id')}, ['id']),
        ('anlegen', drive_anlegen, False, 'Neue Textdatei in Drive anlegen',
         {'name': _s('Dateiname'), 'text': _s('Inhalt')}, ['name', 'text']),
    ],
    'tabellen': [
        ('lesen', tabellen_lesen, True, 'Werte aus einer Google-Tabelle lesen (id ueber drive suchen)',
         {'id': _s('Tabellen-id'), 'bereich': _s('z. B. Blatt1!A1:D50')}, ['id']),
        ('anhaengen', tabellen_anhaengen, False, 'Eine Zeile an eine Google-Tabelle anhaengen',
         {'id': _s('Tabellen-id'), 'bereich': _s('Blattname'), 'werte': {'type': 'array', 'items': {}}},
         ['id', 'werte']),
    ],
}


def werkzeugliste(plugin):
    nur_lesen = zugang().get('nur_lesen', True)
    return [{'name': n, 'description': b, 'annotations': {'readOnlyHint': lesend},
             'inputSchema': {'type': 'object', 'properties': felder, 'required': pflicht}}
            for n, _f, lesend, b, felder, pflicht in WERKZEUGE[plugin] if lesend or not nur_lesen]


def aufrufen(plugin, name, args):
    for n, funktion, lesend, *_ in WERKZEUGE[plugin]:
        if n == name:
            if not lesend and zugang().get('nur_lesen', True):
                raise RuntimeError('PIpix darf bei Google nur lesen.')
            return funktion(args)
    raise RuntimeError('unbekanntes Werkzeug: %s' % name)


def beschreibe(plugin, werkzeug, args):
    """Verstaendliche Rueckfrage. Zeigt alles, was rausgeht oder geaendert wird."""
    a = {k: str(v) for k, v in (args or {}).items()}
    if plugin == 'gmail':
        kopf = {'senden': '📤 Mail SENDEN?', 'entwurf': '📝 Mail als Entwurf speichern?'}.get(werkzeug)
        if kopf:
            return '%s\nAn: %s\nBetreff: %s\n\n%s' % (kopf, a.get('an'), a.get('betreff'), a.get('text', '')[:MAIL_MAX])
    if plugin == 'drive' and werkzeug == 'anlegen':
        return '📄 Datei in Drive anlegen?\nName: %s\n\n%s' % (a.get('name'), a.get('text', '')[:MAIL_MAX])
    if plugin == 'tabellen' and werkzeug == 'anhaengen':
        return '➕ Zeile an Tabelle anhaengen?\nTabelle: %s %s\nWerte: %s' % (
            a.get('id'), a.get('bereich', ''), a.get('werte', '')[:600])
    if plugin == 'github':
        if werkzeug == 'issue_anlegen':
            return '🐙 Issue auf GitHub anlegen?\nRepo: %s\nTitel: %s\n\n%s' % (
                a.get('repo'), a.get('titel'), a.get('text', '')[:MAIL_MAX])
        if werkzeug == 'kommentieren':
            return '🐙 Auf GitHub kommentieren?\nRepo: %s  #%s\n\n%s' % (
                a.get('repo'), a.get('nummer'), a.get('text', '')[:MAIL_MAX])
    return None


def server(plugin, liste=None, ruf=None):
    liste = liste or (lambda: werkzeugliste(plugin))
    ruf = ruf or (lambda name, args: aufrufen(plugin, name, args))
    for zeile in sys.stdin:
        try:
            n = json.loads(zeile)
        except ValueError:
            continue
        if 'id' not in n or 'method' not in n:
            continue
        antwort, methode = {'jsonrpc': '2.0', 'id': n['id']}, n['method']
        p = n.get('params') or {}
        if methode == 'initialize':
            antwort['result'] = {'protocolVersion': p.get('protocolVersion', '2025-06-18'),
                                 'capabilities': {'tools': {}},
                                 'serverInfo': {'name': 'pipix-' + plugin, 'version': '1'}}
        elif methode == 'tools/list':
            antwort['result'] = {'tools': liste()}
        elif methode == 'tools/call':
            try:
                text, fehler = ruf(p.get('name'), p.get('arguments') or {}), False
            except KeyError as e:
                text, fehler = 'Angabe fehlt: %s' % e, True
            except Exception as e:
                text, fehler = str(e)[:300], True
            antwort['result'] = {'content': [{'type': 'text', 'text': text}], 'isError': fehler}
        elif methode == 'ping':
            antwort['result'] = {}
        else:
            antwort['error'] = {'code': -32601, 'message': 'unbekannt'}
        sys.stdout.write(json.dumps(antwort) + '\n')
        sys.stdout.flush()


# --- Einrichten -------------------------------------------------------------
def _speichere(daten, ziel=None):
    ziel = ziel or ZUGANG
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    fd = os.open(ziel + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(daten, f)
    os.replace(ziel + '.tmp', ziel)


def eintragen(plugins=PLUGINS, skript=None, an=True):
    """Plugins in mcp.json eintragen (oder entfernen) und ihre Werkzeuge holen."""
    import mcp
    d = mcp.lade()
    for p in plugins:
        if an:
            alt = d['mcpServers'].get(p) or {}
            d['mcpServers'][p] = {'command': 'python3', 'args': [skript or os.path.abspath(__file__), p],
                                  'aktiv': alt.get('aktiv', True), 'immer_fragen': True, 'privat': True}
        else:
            d['mcpServers'].pop(p, None)
    mcp.speichere(d)
    if an:
        for p in plugins:
            for n, (ok, info) in mcp.aktualisieren(p).items():
                print('  %s %-9s %s' % ('✓' if ok else '✗', n, info))
        mcp.schliessen()


def anmelden(datei=None):
    datei = datei or input('Pfad zur client_secret-Datei von Google: ').strip()
    with open(os.path.expanduser(datei), encoding='utf-8') as f:
        c = json.load(f)
    c = c.get('installed') or c.get('web') or c
    if not c.get('client_id') or not c.get('client_secret'):
        sys.exit('Das ist keine OAuth-Client-Datei (Typ "Desktop-App").')
    nur_lesen = input('Soll PIpix nur LESEN duerfen? [J/n] ').strip().lower() not in ('n', 'nein')
    pruef, stand = secrets.token_urlsafe(48), secrets.token_urlsafe(16)
    url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode({
        'client_id': c['client_id'], 'redirect_uri': UMLEITUNG, 'response_type': 'code',
        'scope': ' '.join(RECHTE_LESEN if nur_lesen else RECHTE_ALLES), 'access_type': 'offline',
        'prompt': 'consent', 'state': stand, 'code_challenge_method': 'S256',
        'code_challenge': base64.urlsafe_b64encode(hashlib.sha256(pruef.encode()).digest()).decode().rstrip('=')})
    print('\n1. Diese Adresse auf deinem Rechner im Browser oeffnen und erlauben:\n\n%s\n' % url)
    print('2. Danach zeigt der Browser "Seite nicht erreichbar". Das ist richtig so.')
    print('   Kopiere die ganze Adresse aus der Adresszeile (beginnt mit %s).\n' % UMLEITUNG)
    zurueck = input('Adresse hier einfuegen: ').strip()
    q = urllib.parse.parse_qs(urllib.parse.urlparse(zurueck).query)
    if q.get('state', [''])[0] != stand or not q.get('code'):
        sys.exit('Adresse passt nicht zu dieser Anmeldung. Bitte neu starten.')
    d = _http('https://oauth2.googleapis.com/token', urllib.parse.urlencode({
        'client_id': c['client_id'], 'client_secret': c['client_secret'], 'code': q['code'][0],
        'code_verifier': pruef, 'redirect_uri': UMLEITUNG, 'grant_type': 'authorization_code'}).encode())
    if not d.get('refresh_token'):
        sys.exit('Google hat keinen dauerhaften Zugang geliefert.')
    _speichere({'client_id': c['client_id'], 'client_secret': c['client_secret'],
                'refresh_token': d['refresh_token'], 'nur_lesen': nur_lesen})
    print('\nAngemeldet (%s). Plugins:' % ('nur lesen' if nur_lesen else 'lesen, Aendern nur mit Rueckfrage'))
    eintragen()
    print('Fertig. Die client_secret-Datei kannst du jetzt loeschen. In pipix: /plugins')


def abmelden():
    z = zugang()
    if z.get('refresh_token'):
        try:
            _http('https://oauth2.googleapis.com/revoke',
                  urllib.parse.urlencode({'token': z['refresh_token']}).encode())
            print('Zugang bei Google widerrufen.')
        except Exception as e:
            print('Widerruf nicht bestaetigt (%s). Pruefe myaccount.google.com/permissions' % e)
    if os.path.exists(ZUGANG):
        os.remove(ZUGANG)
    eintragen(an=False)
    print('Google-Plugins entfernt.')


if __name__ == '__main__':
    arg = sys.argv[1:] or ['']
    if arg[0] in PLUGINS:
        server(arg[0])
    elif arg[0] == 'anmelden':
        anmelden(arg[1] if len(arg) > 1 else None)
    elif arg[0] == 'abmelden':
        abmelden()
    else:
        print(__doc__)
