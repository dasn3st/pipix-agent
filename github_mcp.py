#!/usr/bin/env python3
"""GitHub-Plugin fuer PIpix. Nur Standardbibliothek.

  python3 github_mcp.py anmelden     eigenen Zugangsschluessel (Token) hinterlegen
  python3 github_mcp.py abmelden     Token vom Pi loeschen
  python3 github_mcp.py github       (startet PIpix selbst)

Token am besten "fine-grained", nur fuer die Repos, die PIpix sehen soll:
Contents: read · Issues: read (and write) · Pull requests: read · Metadata: read
"""
import base64
import getpass
import json
import os
import re
import sys
import urllib.parse

import google_mcp as basis      # gemeinsames Geruest: HTTP, MCP-Server, Speichern

DATEI = os.environ.get('PIPIX_GITHUB') or os.path.join(basis.ORDNER, 'github.json')
API = 'https://api.github.com'
TEXT_MAX = basis.MAIL_MAX


def zugang():
    try:
        with open(DATEI, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def api(pfad, params=None, koerper=None, token=None):
    token = token or zugang().get('token')
    if not token:
        raise RuntimeError('Noch nicht angemeldet. Auf dem Pi: python3 ~/pipix/github_mcp.py anmelden')
    url = API + pfad + ('?' + urllib.parse.urlencode(params) if params else '')
    kopf = {'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
            'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'pipix'}
    daten = None
    if koerper is not None:
        daten, kopf['Content-Type'] = json.dumps(koerper).encode(), 'application/json'
    return basis._http(url, daten, kopf)


def _repo(a):
    r = str(a.get('repo', '')).strip()
    if not re.match(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$', r) or '..' in r:
        raise RuntimeError('repo bitte als besitzer/name angeben')
    return r


def repos(a):
    r = api('/user/repos', {'sort': 'pushed', 'per_page': 20})
    return '\n'.join('%s%s | %s | %s' % (x['full_name'], ' (privat)' if x.get('private') else '',
                                        (x.get('pushed_at') or '')[:10], (x.get('description') or '')[:100])
                     for x in r) or 'Keine Repos sichtbar.'


def dateien(a):
    pfad = str(a.get('pfad') or '').strip('/')
    if '..' in pfad.split('/'):
        raise RuntimeError('ungueltiger Pfad')
    r = api('/repos/%s/contents/%s' % (_repo(a), urllib.parse.quote(pfad)))
    if isinstance(r, list):
        return '\n'.join('%s%s' % (x['name'], '/' if x['type'] == 'dir' else '') for x in r)[:4000]
    if r.get('encoding') != 'base64':
        return 'Datei zu gross oder nicht lesbar.'
    return base64.b64decode(r['content']).decode('utf-8', 'replace')[:4500]


def commits(a):
    r = api('/repos/%s/commits' % _repo(a), {'per_page': 12})
    return '\n'.join('%s | %s | %s | %s' % (x['sha'][:7], x['commit']['author']['date'][:10],
                                           x['commit']['author']['name'], x['commit']['message'].split('\n')[0][:100])
                     for x in r) or 'Keine Commits.'


def issues(a):
    r = api('/repos/%s/issues' % _repo(a), {'state': 'open', 'per_page': 20})
    return '\n'.join('#%d %s | %s | %s' % (x['number'], 'PR' if x.get('pull_request') else 'Issue',
                                          x['user']['login'], x['title'][:120]) for x in r) or 'Nichts offen.'


def issue_lesen(a):
    basispfad = '/repos/%s/issues/%d' % (_repo(a), int(a['nummer']))
    x = api(basispfad)
    k = api(basispfad + '/comments', {'per_page': 15})
    aus = '#%d %s (%s, von %s)\n\n%s' % (x['number'], x['title'], x['state'], x['user']['login'],
                                        (x.get('body') or '')[:2000])
    for c in k:
        aus += '\n\n--- %s:\n%s' % (c['user']['login'], (c.get('body') or '')[:500])
    return aus[:5000]


def _text(a):
    t = str(a.get('text') or '')
    if len(t) > TEXT_MAX:
        raise RuntimeError('Text zu lang (hoechstens %d Zeichen).' % TEXT_MAX)
    return t


def issue_anlegen(a):
    r = api('/repos/%s/issues' % _repo(a), koerper={'title': a['titel'], 'body': _text(a)})
    return 'Issue #%s angelegt: %s' % (r.get('number'), r.get('html_url', ''))


def kommentieren(a):
    r = api('/repos/%s/issues/%d/comments' % (_repo(a), int(a['nummer'])), koerper={'body': _text(a)})
    return 'Kommentar gespeichert: %s' % r.get('html_url', '')


_s = basis._s
_REPO = {'repo': _s('besitzer/name')}
_NR = {'type': 'integer', 'description': 'Nummer'}

# (name, funktion, nur_lesend, beschreibung, felder, pflicht)
WERKZEUGE = [
    ('repos', repos, True, 'Eigene GitHub-Repos, zuletzt geaenderte zuerst', {}, []),
    ('dateien', dateien, True, 'Ordner auflisten oder Datei aus einem Repo lesen',
     dict(_REPO, pfad=_s('leer = Wurzel')), ['repo']),
    ('commits', commits, True, 'Letzte Commits eines Repos', _REPO, ['repo']),
    ('issues', issues, True, 'Offene Issues und Pull Requests', _REPO, ['repo']),
    ('issue_lesen', issue_lesen, True, 'Ein Issue oder PR mit Kommentaren lesen',
     dict(_REPO, nummer=_NR), ['repo', 'nummer']),
    ('issue_anlegen', issue_anlegen, False, 'Neues Issue anlegen',
     dict(_REPO, titel=_s('Titel'), text=_s('Beschreibung')), ['repo', 'titel']),
    ('kommentieren', kommentieren, False, 'Issue oder PR kommentieren',
     dict(_REPO, nummer=_NR, text=_s('Kommentar')), ['repo', 'nummer', 'text']),
]


def werkzeugliste():
    nur_lesen = zugang().get('nur_lesen', True)
    return [{'name': n, 'description': b, 'annotations': {'readOnlyHint': lesend},
             'inputSchema': {'type': 'object', 'properties': felder, 'required': pflicht}}
            for n, _f, lesend, b, felder, pflicht in WERKZEUGE if lesend or not nur_lesen]


def aufrufen(name, args):
    for n, funktion, lesend, *_ in WERKZEUGE:
        if n == name:
            if not lesend and zugang().get('nur_lesen', True):
                raise RuntimeError('PIpix darf bei GitHub nur lesen.')
            return funktion(args)
    raise RuntimeError('unbekanntes Werkzeug: %s' % name)


def anmelden():
    token = getpass.getpass('GitHub-Token (bleibt unsichtbar): ').strip()
    if not token:
        sys.exit('Kein Token eingegeben.')
    try:
        ich = api('/user', token=token)
    except RuntimeError as e:
        sys.exit('Anmeldung abgelehnt: %s' % e)
    nur_lesen = input('Soll PIpix nur LESEN duerfen? [J/n] ').strip().lower() not in ('n', 'nein')
    basis._speichere({'token': token, 'nur_lesen': nur_lesen}, DATEI)
    print('Angemeldet als %s (%s).' % (ich.get('login'), 'nur lesen' if nur_lesen else
                                      'lesen, Aendern nur mit Rueckfrage'))
    basis.eintragen(('github',), os.path.abspath(__file__))
    print('Fertig. In pipix: /plugins')


def abmelden():
    if os.path.exists(DATEI):
        os.remove(DATEI)
    basis.eintragen(('github',), os.path.abspath(__file__), False)
    print('Entfernt. Den Token auch auf github.com unter Settings > Developer settings loeschen.')


if __name__ == '__main__':
    arg = sys.argv[1:] or ['']
    if arg[0] == 'github':
        basis.server('github', werkzeugliste, aufrufen)
    elif arg[0] == 'anmelden':
        anmelden()
    elif arg[0] == 'abmelden':
        abmelden()
    else:
        print(__doc__)
