#!/usr/bin/env python3
"""Google-Plugins fuer PIpix: Gmail, Drive, Tabellen, Kalender, Dokumente, Folien, Aufgaben, Kontakte. Nur Standardbibliothek.

Jedes Plugin ist ein eigener kleiner MCP-Server und laesst sich in pipix mit /plugins
einzeln ein- und ausschalten. Was etwas veraendert, fragt immer erst nach.

  python3 google_mcp.py anmelden [client_secret.json]   einmalig einrichten
  python3 google_mcp.py abmelden                         Zugang widerrufen und loeschen
  python3 google_mcp.py gmail|drive|tabellen|kalender|dokumente|
                                     praesentationen|aufgaben|kontakte  (startet PIpix selbst)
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
PLUGINS = ('gmail', 'drive', 'tabellen', 'kalender', 'dokumente', 'praesentationen', 'aufgaben', 'kontakte')
STANDARD = ('drive', 'tabellen')
UMLEITUNG = 'http://127.0.0.1:8765'
MAIL_MAX = 1500          # so viel passt in die Rueckfrage: nichts geht ungesehen raus
_token = ['', 0.0]

_G = 'https://www.googleapis.com/auth/'
# plugin -> (Rechte nur lesen, Rechte lesen+aendern)
RECHTE = {
    'gmail': ([_G + 'gmail.readonly'], [_G + 'gmail.readonly', _G + 'gmail.compose']),
    'drive': ([_G + 'drive.readonly'], [_G + 'drive.readonly', _G + 'drive.file']),
    'tabellen': ([_G + 'spreadsheets.readonly'], [_G + 'spreadsheets']),
    'kalender': ([_G + 'calendar.readonly'], [_G + 'calendar']),
    'dokumente': ([_G + 'documents.readonly'], [_G + 'documents']),
    'praesentationen': ([_G + 'presentations.readonly'], [_G + 'presentations']),
    'aufgaben': ([_G + 'tasks.readonly'], [_G + 'tasks']),
    'kontakte': ([_G + 'contacts.readonly'], [_G + 'contacts.readonly']),
}


def rechte(plugins, nur_lesen):
    return sorted({r for p in plugins for r in RECHTE[p][0 if nur_lesen else 1]})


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


ORDNER_ART = 'application/vnd.google-apps.folder'
DRIVE_HOCH = 'https://www.googleapis.com/upload/drive/v3/files'
DATEI_MAX = 1_000_000
# Nur diese Ordner des Pi duerfen nach Drive, nur diese Dateiarten. Schluessel liegen ausserhalb.
FREI = ('~/projekte', '~/austausch', '~/.config/pipix/berichte')
ARTEN = {'.md': 'text/markdown', '.txt': 'text/plain', '.csv': 'text/csv', '.html': 'text/html'}
EMPFANG = '~/austausch/drive'


def _q(wert):
    return str(wert).replace('\\', '\\\\').replace("'", "\\'")


def _ordner_id(name, anlegen=False):
    q = "trashed = false and mimeType = '%s' and name = '%s'" % (ORDNER_ART, _q(name))
    if anlegen:       # schreiben darf PIpix nur in Ordner, die es selbst angelegt hat
        q += " and appProperties has { key='pipix' and value='1' }"
    r = api(DRIVE, {'q': q, 'pageSize': 1, 'fields': 'files(id)'})
    if r.get('files'):
        return r['files'][0]['id']
    if not anlegen:
        raise RuntimeError('Ordner "%s" gibt es in Drive nicht.' % name)
    return api(DRIVE, koerper={'name': name, 'mimeType': ORDNER_ART, 'appProperties': {'pipix': '1'}})['id']


def _freie_datei(pfad):
    echt = os.path.realpath(os.path.expanduser(str(pfad)))
    if not any(echt.startswith(os.path.realpath(os.path.expanduser(o)) + os.sep) for o in FREI):
        raise RuntimeError('Hochladen geht nur aus: ' + ', '.join(FREI))
    if os.path.splitext(echt)[1].lower() not in ARTEN:
        raise RuntimeError('Nur %s.' % ', '.join(sorted(ARTEN)))
    if not os.path.isfile(echt):
        raise RuntimeError('Datei gibt es nicht: %s' % pfad)
    if os.path.getsize(echt) > DATEI_MAX:
        raise RuntimeError('Datei ist zu gross (hoechstens 1 MB).')
    return echt


def drive_hochladen(a):
    datei = _freie_datei(a['pfad'])
    name, ordner = os.path.basename(datei), a.get('ordner') or 'PIpix'
    with open(datei, 'rb') as f:
        inhalt = f.read()
    oid = _ordner_id(ordner, anlegen=True)
    da = api(DRIVE, {'q': "trashed = false and name = '%s' and '%s' in parents "
                          "and appProperties has { key='pipix' and value='1' }" % (_q(name), oid),
                     'pageSize': 1, 'fields': 'files(id)'}).get('files')
    meta = {'name': name} if da else {'name': name, 'parents': [oid], 'appProperties': {'pipix': '1'}}
    grenze = 'pipix' + secrets.token_hex(12)
    koerper = (('--%s\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n%s\r\n'
                '--%s\r\nContent-Type: %s; charset=UTF-8\r\n\r\n'
                % (grenze, json.dumps(meta), grenze, ARTEN[os.path.splitext(datei)[1].lower()])).encode()
               + inhalt + ('\r\n--%s--\r\n' % grenze).encode())
    url = DRIVE_HOCH + ('/' + _teil(da[0]['id']) if da else '') + '?uploadType=multipart'
    _http(url, koerper, {'Authorization': 'Bearer ' + _zugriff(),
                         'Content-Type': 'multipart/related; boundary=' + grenze},
          'PATCH' if da else 'POST')
    return '%s "%s" in Drive-Ordner "%s".' % ('Aktualisiert:' if da else 'Hochgeladen:', name, ordner)


def drive_herunterladen(a):
    f = api(DRIVE + '/' + _teil(a['id']), {'fields': 'name,mimeType,size'})
    name = os.path.basename(f['name']).lstrip('.') or 'datei'
    stamm, endung = os.path.splitext(name)
    if endung.lower() not in ARTEN:
        raise RuntimeError('Herunterladen geht nur fuer %s.' % ', '.join(sorted(ARTEN)))
    if int(f.get('size') or 0) > DATEI_MAX:
        raise RuntimeError('%s ist zu gross (hoechstens 1 MB).' % name)
    roh = api(DRIVE + '/' + _teil(a['id']), {'alt': 'media'}, roh=True)
    ordner = os.path.expanduser(EMPFANG)
    os.makedirs(ordner, exist_ok=True)
    ziel, n = os.path.join(ordner, name), 1
    while os.path.exists(ziel):       # nie etwas ueberschreiben
        n += 1
        ziel = os.path.join(ordner, '%s-%d%s' % (stamm, n, endung))
    with open(ziel, 'xb') as aus:
        aus.write(roh)
    return 'Gespeichert: %s' % ziel


def drive_suchen(a):
    wort = str(a.get('suche', '')).replace('\\', '\\\\').replace("'", "\\'")
    q = 'trashed = false' + (" and fullText contains '%s'" % wort if wort else '')
    if a.get('ordner'):
        q += " and '%s' in parents" % _ordner_id(a['ordner'])
    p = {'q': q, 'pageSize': 50 if a.get('ordner') else 15, 'fields': 'files(id,name,mimeType,modifiedTime)'}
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


ZEILEN_MAX = 1000


def _zeilen(a):
    zeilen = a.get('zeilen')
    if not zeilen and a.get('werte'):
        zeilen = [a['werte']]
    if not isinstance(zeilen, list) or not zeilen or not all(isinstance(z, list) and z for z in zeilen):
        raise RuntimeError('zeilen muss eine Liste von Zeilen sein, z. B. [["Strom", 42], ["Gas", 17]]')
    if len(zeilen) > ZEILEN_MAX:
        raise RuntimeError('Hoechstens %d Zeilen auf einmal.' % ZEILEN_MAX)
    return zeilen


def _schreiben(tid, bereich, zeilen):
    # RAW: Text bleibt Text, auch wenn er mit = beginnt (keine eingeschleusten Formeln)
    api(SHEETS + _teil(tid) + '/values/' + _teil(bereich) + ':append?valueInputOption=RAW',
        koerper={'values': zeilen})


def tabellen_anhaengen(a):
    zeilen = _zeilen(a)
    _schreiben(a['id'], a.get('bereich') or 'A1', zeilen)
    return '%d Zeile(n) angehaengt.' % len(zeilen)


def tabellen_anlegen(a):
    zeilen, spalten = _zeilen(a), a.get('spalten')
    if not isinstance(spalten, list) or not spalten:
        raise RuntimeError('spalten fehlt: die Ueberschriften als Liste.')
    d = api(SHEETS.rstrip('/'), koerper={
        'properties': {'title': a['name']},
        'sheets': [{'properties': {'title': 'Liste', 'gridProperties': {'frozenRowCount': 1}}}]})
    _schreiben(d['spreadsheetId'], 'Liste', [spalten] + zeilen)
    return 'Tabelle "%s" mit %d Zeilen angelegt (id %s)\n%s' % (
        a['name'], len(zeilen), d['spreadsheetId'], d.get('spreadsheetUrl', ''))


# --- Kalender ---------------------------------------------------------------
KAL = 'https://www.googleapis.com/calendar/v3/calendars/primary/events'
ZEITZONE = 'Europe/Berlin'


def _zeit(wert):
    w = str(wert).strip()
    if re.fullmatch(r'\d{4}-\d\d-\d\d', w):
        return {'date': w}
    if not re.fullmatch(r'\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:\d\d)?', w):
        raise RuntimeError('Zeit als 2026-12-24T18:00 oder 2026-12-24 angeben.')
    return {'dateTime': w.replace(' ', 'T') + ('' if w.count(':') > 1 else ':00'), 'timeZone': ZEITZONE}


def kalender_termine(a):
    p = {'singleEvents': 'true', 'orderBy': 'startTime', 'maxResults': min(int(a.get('anzahl') or 10), 25),
         'timeMin': a.get('ab') or time.strftime('%Y-%m-%dT00:00:00Z', time.gmtime())}
    if a.get('bis'):
        p['timeMax'] = a['bis'] if 'T' in a['bis'] else a['bis'] + 'T23:59:59Z'
    if a.get('ab') and 'T' not in a['ab']:
        p['timeMin'] = a['ab'] + 'T00:00:00Z'
    if a.get('suche'):
        p['q'] = a['suche']
    aus = []
    for e in api(KAL, p).get('items') or []:
        b = e.get('start', {})
        aus.append('id %s | %s | %s%s' % (e['id'], (b.get('dateTime') or b.get('date', ''))[:16].replace('T', ' '),
                                           e.get('summary', '(ohne Titel)'),
                                           ' | ' + e['location'] if e.get('location') else ''))
    return '\n'.join(aus) or 'Keine Termine.'


def kalender_anlegen(a):
    start = _zeit(a['beginn'])
    if a.get('ende'):
        ende = _zeit(a['ende'])
    elif 'date' in start:
        ende = start
    else:
        t = time.strptime(start['dateTime'][:16], '%Y-%m-%dT%H:%M')
        ende = {'dateTime': time.strftime('%Y-%m-%dT%H:%M:00', time.localtime(time.mktime(t) + 3600)),
                'timeZone': ZEITZONE}
    k = {'summary': a['titel'], 'start': start, 'end': ende}
    for feld, ziel in (('ort', 'location'), ('beschreibung', 'description')):
        if a.get(feld):
            k[ziel] = a[feld]
    d = api(KAL, koerper=k)
    return 'Termin "%s" angelegt (id %s).' % (a['titel'], d.get('id', '?'))


def kalender_loeschen(a):
    api(KAL + '/' + _teil(a['id']), methode='DELETE')
    return 'Termin geloescht.'


# --- Dokumente --------------------------------------------------------------
DOCS = 'https://docs.googleapis.com/v1/documents'


def _doktext(inhalt):
    aus = []
    for el in inhalt or []:
        for t in (el.get('paragraph') or {}).get('elements', []):
            aus.append((t.get('textRun') or {}).get('content', ''))
        for z in (el.get('table') or {}).get('tableRows', []):
            for c in z.get('tableCells', []):
                aus.append(_doktext(c.get('content')).strip() + ' | ')
            aus.append('\n')
    return ''.join(aus)


def dokumente_lesen(a):
    d = api(DOCS + '/' + _teil(a['id']))
    return '%s\n\n%s' % (d.get('title', ''), _doktext((d.get('body') or {}).get('content'))[:4000])


def _einfuegen(did, text):
    api(DOCS + '/' + _teil(did) + ':batchUpdate',
        koerper={'requests': [{'insertText': {'endOfSegmentLocation': {}, 'text': text}}]})


def dokumente_anlegen(a):
    if len(a.get('text', '')) > DOK_MAX:
        raise RuntimeError('Text zu lang (hoechstens %d Zeichen).' % DOK_MAX)
    d = api(DOCS, koerper={'title': a['name']})
    if a.get('text'):
        _einfuegen(d['documentId'], a['text'])
    return 'Dokument "%s" angelegt: https://docs.google.com/document/d/%s/edit' % (a['name'], d['documentId'])


def dokumente_anhaengen(a):
    if len(a['text']) > DOK_MAX:
        raise RuntimeError('Text zu lang (hoechstens %d Zeichen).' % DOK_MAX)
    _einfuegen(a['id'], '\n' + a['text'])
    return 'Text angehaengt.'


DOK_MAX = 20000


# --- Praesentationen --------------------------------------------------------
FOLIEN = 'https://slides.googleapis.com/v1/presentations'
FOLIEN_MAX = 30


def praesentationen_lesen(a):
    d = api(FOLIEN + '/' + _teil(a['id']))
    aus = []
    for n, f in enumerate(d.get('slides') or [], 1):
        text = []
        for el in f.get('pageElements') or []:
            for t in ((el.get('shape') or {}).get('text') or {}).get('textElements', []):
                text.append((t.get('textRun') or {}).get('content', ''))
        aus.append('Folie %d: %s' % (n, ' '.join(x.strip() for x in text if x.strip())))
    return '%s\n\n%s' % (d.get('title', ''), '\n'.join(aus))[:4000]


def praesentationen_anlegen(a):
    folien = a.get('folien')
    if not isinstance(folien, list) or not folien or len(folien) > FOLIEN_MAX or \
            not all(isinstance(f, dict) and f.get('titel') for f in folien):
        raise RuntimeError('folien: Liste von {"titel","text"}, hoechstens %d.' % FOLIEN_MAX)
    d = api(FOLIEN, koerper={'title': a['name']})
    anf, erste = [], (d.get('slides') or [{}])[0].get('objectId')
    for i, f in enumerate(folien):
        t, b = 'pt%d' % i, 'pb%d' % i
        anf.append({'createSlide': {'objectId': 'f%d' % i, 'slideLayoutReference': {'predefinedLayout': 'TITLE_AND_BODY'},
                                    'placeholderIdMappings': [
                                        {'layoutPlaceholder': {'type': 'TITLE', 'index': 0}, 'objectId': t},
                                        {'layoutPlaceholder': {'type': 'BODY', 'index': 0}, 'objectId': b}]}})
        anf.append({'insertText': {'objectId': t, 'text': str(f['titel'])[:200]}})
        if f.get('text'):
            anf.append({'insertText': {'objectId': b, 'text': str(f['text'])[:1500]}})
    if erste:
        anf.append({'deleteObject': {'objectId': erste}})
    api(FOLIEN + '/' + _teil(d['presentationId']) + ':batchUpdate', koerper={'requests': anf})
    return 'Praesentation "%s" mit %d Folien angelegt: https://docs.google.com/presentation/d/%s/edit' % (
        a['name'], len(folien), d['presentationId'])


# --- Aufgaben ---------------------------------------------------------------
AUFG = 'https://tasks.googleapis.com/tasks/v1/lists/@default/tasks'


def aufgaben_liste(a):
    r = api(AUFG, {'showCompleted': 'true' if a.get('erledigte') else 'false', 'maxResults': 50})
    return '\n'.join('id %s | %s%s%s' % (t['id'], '[x] ' if t.get('status') == 'completed' else '', t.get('title', ''),
                                          ' | faellig ' + t['due'][:10] if t.get('due') else '')
                     for t in r.get('items') or []) or 'Keine offenen Aufgaben.'


def aufgaben_anlegen(a):
    t = {'title': a['titel']}
    if a.get('notiz'):
        t['notes'] = a['notiz']
    if a.get('faellig'):
        if not re.fullmatch(r'\d{4}-\d\d-\d\d', str(a['faellig'])):
            raise RuntimeError('faellig als 2026-12-24 angeben.')
        t['due'] = a['faellig'] + 'T00:00:00.000Z'
    d = api(AUFG, koerper=t)
    return 'Aufgabe "%s" angelegt (id %s).' % (a['titel'], d.get('id', '?'))


def aufgaben_erledigen(a):
    api(AUFG + '/' + _teil(a['id']), koerper={'status': 'completed'}, methode='PATCH')
    return 'Aufgabe erledigt.'


# --- Kontakte ---------------------------------------------------------------
LEUTE = 'https://people.googleapis.com/v1/people/me/connections'


def kontakte_suchen(a):
    r = api(LEUTE, {'personFields': 'names,emailAddresses,phoneNumbers', 'pageSize': 1000})
    wort, aus = str(a.get('suche', '')).lower(), []
    for p in r.get('connections') or []:
        n = ((p.get('names') or [{}])[0]).get('displayName', '')
        mails = ', '.join(e.get('value', '') for e in p.get('emailAddresses') or [])
        tel = ', '.join(e.get('value', '') for e in p.get('phoneNumbers') or [])
        zeile = '%s | %s | %s' % (n, mails, tel)
        if not wort or wort in zeile.lower():
            aus.append(zeile)
    return '\n'.join(aus[:20]) or 'Niemand gefunden.'


# --- Werkzeuge --------------------------------------------------------------
def _s(beschreibung):
    return {'type': 'string', 'description': beschreibung}


_MAIL_FELDER = {'an': _s('Empfaenger'), 'betreff': _s('Betreff'), 'text': _s('Text, hoechstens %d Zeichen' % MAIL_MAX)}

_ZEILEN = {'type': 'array', 'items': {'type': 'array', 'items': {}}, 'description': 'Liste von Zeilen'}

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
         {'suche': _s('Suchwort'), 'ordner': _s('nur in diesem Ordner, z. B. PIpix')}, []),
        ('lesen', drive_lesen, True, 'Datei, Dokument oder Tabelle als Text lesen', {'id': _s('Datei-id')}, ['id']),
        ('anlegen', drive_anlegen, False, 'Neue Textdatei in Drive anlegen',
         {'name': _s('Dateiname'), 'text': _s('Inhalt')}, ['name', 'text']),
        ('hochladen', drive_hochladen, False,
         'Datei vom Pi (Markdown, Text, CSV, HTML) nach Drive laden, damit die anderen Rechner sie haben. '
         'Gleicher Name im Ordner wird aktualisiert.',
         {'pfad': _s('Pfad unter ~/projekte, ~/austausch oder ~/.config/pipix/berichte'),
          'ordner': _s('Drive-Ordner, Voreinstellung PIpix')}, ['pfad']),
        ('herunterladen', drive_herunterladen, True, 'Markdown-/Textdatei aus Drive nach ~/austausch/drive holen',
         {'id': _s('Datei-id aus suchen')}, ['id']),
    ],
    'tabellen': [
        ('lesen', tabellen_lesen, True, 'Werte aus einer Google-Tabelle lesen (id ueber drive suchen)',
         {'id': _s('Tabellen-id'), 'bereich': _s('z. B. Blatt1!A1:D50')}, ['id']),
        ('anhaengen', tabellen_anhaengen, False, 'Eine oder viele Zeilen an eine Google-Tabelle anhaengen',
         {'id': _s('Tabellen-id'), 'bereich': _s('Blattname'), 'zeilen': _ZEILEN}, ['id', 'zeilen']),
        ('anlegen', tabellen_anlegen, False,
         'Neue Google-Tabelle anlegen und fuellen. Fuer Suchergebnisse, Listen, Vergleiche: alle Zeilen in einem Aufruf.',
         {'name': _s('Titel der Tabelle'), 'spalten': {'type': 'array', 'items': {'type': 'string'}},
          'zeilen': _ZEILEN}, ['name', 'spalten', 'zeilen']),
    ],
    'kalender': [
        ('termine', kalender_termine, True, 'Termine im Google-Kalender auflisten (ab heute, oder ab/bis als 2026-12-24)',
         {'ab': _s('Beginn, z. B. 2026-12-24'), 'bis': _s('Ende'), 'suche': _s('Suchwort'), 'anzahl': {'type': 'integer'}}, []),
        ('anlegen', kalender_anlegen, False, 'Termin im Google-Kalender anlegen (ohne ende = 1 Stunde)',
         {'titel': _s('Titel'), 'beginn': _s('2026-12-24T18:00 oder 2026-12-24 ganztaegig'), 'ende': _s('optional'),
          'ort': _s('optional'), 'beschreibung': _s('optional')}, ['titel', 'beginn']),
        ('loeschen', kalender_loeschen, False, 'Termin loeschen', {'id': _s('id aus termine')}, ['id']),
    ],
    'dokumente': [
        ('lesen', dokumente_lesen, True, 'Google-Dokument als Text lesen', {'id': _s('Dokument-id')}, ['id']),
        ('anlegen', dokumente_anlegen, False, 'Neues Google-Dokument anlegen und fuellen',
         {'name': _s('Titel'), 'text': _s('Inhalt, hoechstens %d Zeichen' % DOK_MAX)}, ['name']),
        ('anhaengen', dokumente_anhaengen, False, 'Text ans Ende eines Google-Dokuments haengen',
         {'id': _s('Dokument-id'), 'text': _s('Text')}, ['id', 'text']),
    ],
    'praesentationen': [
        ('lesen', praesentationen_lesen, True, 'Google-Praesentation als Text lesen', {'id': _s('Praesentations-id')}, ['id']),
        ('anlegen', praesentationen_anlegen, False, 'Neue Google-Praesentation mit Folien (Titel + Text) anlegen',
         {'name': _s('Titel'), 'folien': {'type': 'array', 'items': {'type': 'object', 'properties': {
             'titel': _s('Folientitel'), 'text': _s('Folientext')}}, 'description': 'Folien'}}, ['name', 'folien']),
    ],
    'aufgaben': [
        ('liste', aufgaben_liste, True, 'Google-Aufgaben auflisten', {'erledigte': {'type': 'boolean'}}, []),
        ('anlegen', aufgaben_anlegen, False, 'Aufgabe anlegen',
         {'titel': _s('Titel'), 'notiz': _s('optional'), 'faellig': _s('2026-12-24, optional')}, ['titel']),
        ('erledigen', aufgaben_erledigen, False, 'Aufgabe abhaken', {'id': _s('id aus liste')}, ['id']),
    ],
    'kontakte': [
        ('suchen', kontakte_suchen, True, 'Google-Kontakte durchsuchen (Name, Mail, Nummer)', {'suche': _s('Suchwort')}, []),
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
    if plugin == 'drive' and werkzeug == 'hochladen':
        return '⬆️ Datei nach Drive laden?\nDatei: %s\nOrdner: %s' % (a.get('pfad'), a.get('ordner') or 'PIpix')
    if plugin == 'tabellen' and werkzeug in ('anhaengen', 'anlegen'):
        args = args or {}
        zeilen = args.get('zeilen') or ([args['werte']] if args.get('werte') else [])
        kopf = ('➕ Neue Tabelle anlegen?\nName: %s\nSpalten: %s' % (a.get('name'), args.get('spalten'))
                if werkzeug == 'anlegen' else
                '➕ An Tabelle anhaengen?\nTabelle: %s %s' % (a.get('id'), a.get('bereich', '')))
        probe = '\n'.join(str(z)[:200] for z in zeilen[:10])
        rest = '\n… und %d weitere' % (len(zeilen) - 10) if len(zeilen) > 10 else ''
        return '%s\nZeilen: %d\n\n%s%s' % (kopf, len(zeilen), probe, rest)
    if plugin == 'kalender' and werkzeug == 'anlegen':
        return '📅 Termin anlegen?\n%s\nBeginn: %s  Ende: %s\nOrt: %s\n%s' % (
            a.get('titel'), a.get('beginn'), a.get('ende') or '+1 Stunde', a.get('ort', ''), a.get('beschreibung', ''))
    if plugin == 'kalender' and werkzeug == 'loeschen':
        return '🗑️ Termin LOESCHEN?\nid: %s' % a.get('id')
    if plugin == 'dokumente' and werkzeug in ('anlegen', 'anhaengen'):
        return '📄 %s\n%s\n\n%s' % ('Dokument anlegen?' if werkzeug == 'anlegen' else 'Text an Dokument haengen?',
                                      a.get('name') or a.get('id'), a.get('text', '')[:MAIL_MAX])
    if plugin == 'praesentationen' and werkzeug == 'anlegen':
        folien = (args or {}).get('folien') or []
        return '📊 Praesentation anlegen?\nName: %s\nFolien: %d\n\n%s' % (
            a.get('name'), len(folien), '\n'.join('- %s' % (f.get('titel') if isinstance(f, dict) else f) for f in folien[:15]))
    if plugin == 'aufgaben' and werkzeug in ('anlegen', 'erledigen'):
        return '✅ Aufgabe %s?\n%s' % ('anlegen' if werkzeug == 'anlegen' else 'abhaken', a.get('titel') or a.get('id'))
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
    alle = input('ALLE Google-Dienste anbinden (Gmail, Kalender, Dokumente, Folien, Aufgaben, Kontakte)? [j/N] ').strip().lower() in ('j', 'ja')
    mail = alle or input('Auch Gmail anbinden? [j/N] ').strip().lower() in ('j', 'ja')
    plugins = PLUGINS if alle else (PLUGINS[:3] if mail else STANDARD)
    scopes = rechte(plugins, nur_lesen)
    pruef, stand = secrets.token_urlsafe(48), secrets.token_urlsafe(16)
    url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode({
        'client_id': c['client_id'], 'redirect_uri': UMLEITUNG, 'response_type': 'code',
        'scope': ' '.join(scopes), 'access_type': 'offline',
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
    eintragen(plugins)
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
