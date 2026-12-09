#!/usr/bin/env python3
"""MCP-Client fuer PIpix — nur Standardbibliothek, laeuft auch auf altem Pi.

Konfiguration im Industrie-Standardformat (wie Claude Desktop / Claude Code / Cursor):
  ~/.config/pipix/mcp.json
  {"mcpServers": {
     "dateien": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "/home/pi"]},
     "web":     {"url": "https://example.com/mcp", "headers": {"Authorization": "Bearer ${MEIN_TOKEN}"}}
  }}
PIpix-Zusaetze pro Server (optional):
  "aktiv": false      -> Server ignorieren
  "vertraut": true    -> Werkzeuge ohne Rueckfrage, auch wenn sie etwas veraendern

Transporte: stdio (JSON-RPC je Zeile) und Streamable HTTP (JSON oder SSE-Antwort).
Sparsam: Server starten erst beim ersten Aufruf und gehen nach 5 Minuten Leerlauf wieder aus.
Die Werkzeuglisten liegen im Cache (mcp_cache.json), damit der Prompt ohne Serverstart gebaut wird.

CLI:
  mcp.py --liste                      Server und Werkzeuge
  mcp.py --test [server]              verbinden, Werkzeuge neu holen
  mcp.py --rufen <server> <werkzeug> '<json>'
  mcp.py --hinzufuegen <name> <befehl> [args...]   |   --hinzufuegen <name> <https://url>
  mcp.py --weg <name>   --an <name>   --aus <name>   --vertrauen <name>   --misstrauen <name>
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

ORDNER = os.path.expanduser('~/.config/pipix')
DATEI = os.environ.get('PIPIX_MCP') or os.path.join(ORDNER, 'mcp.json')
CACHE = os.path.join(ORDNER, 'mcp_cache.json')
LOGS = os.path.join(ORDNER, 'mcp-logs')
PROTOKOLL = '2025-06-18'
LEERLAUF_S = 300
MAX_WERKZEUGE = 40          # mehr Werkzeuge im Prompt kosten Kontext, den ein kleines Modell nicht hat
MAX_ERGEBNIS = 8000

_live = {}                  # name -> Verbindung
_sperre = threading.Lock()
NAMEN = {}                  # mcp_<server>_<werkzeug> -> (server, werkzeug)


class McpFehler(Exception):
    pass


# --- Konfiguration ----------------------------------------------------------
def lade():
    try:
        with open(DATEI, encoding='utf-8') as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get('mcpServers'), dict):
            return d
    except FileNotFoundError:
        pass
    except Exception as e:
        print('mcp.json unlesbar: %s' % e, file=sys.stderr)
    return {'mcpServers': {}}


def speichere(daten):
    os.makedirs(ORDNER, exist_ok=True)
    tmp = DATEI + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(daten, f, ensure_ascii=False, indent=2)
    os.chmod(tmp, 0o600)                         # kann Tokens enthalten
    os.replace(tmp, DATEI)


def server_liste(nur_aktive=True):
    return {n: c for n, c in lade()['mcpServers'].items()
            if isinstance(c, dict) and (c.get('aktiv', True) or not nur_aktive)}


def _ersetze_env(wert):
    """${NAME} aus der Umgebung einsetzen — Tokens stehen so nicht im Klartext in mcp.json."""
    if isinstance(wert, str):
        return re.sub(r'\$\{([A-Za-z_][A-Za-z0-9_]*)\}', lambda m: os.environ.get(m.group(1), ''), wert)
    return wert


def _lies_json(pfad, standard):
    try:
        with open(pfad, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return standard


def _schreib_json(pfad, daten):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    tmp = pfad + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(daten, f, ensure_ascii=False)
    os.replace(tmp, pfad)


# --- Transporte -------------------------------------------------------------
class _Basis:
    def __init__(self, name, conf):
        self.name = name
        self.conf = conf
        self.zaehler = 0
        self.zuletzt = time.time()
        self.info = {}

    def naechste_id(self):
        self.zaehler += 1
        return self.zaehler

    def initialisieren(self, frist=90):
        antwort = self.anfrage('initialize', {
            'protocolVersion': PROTOKOLL,
            'capabilities': {},
            'clientInfo': {'name': 'pipix', 'version': '1.0'},
        }, frist)
        self.info = antwort or {}
        self.mitteilung('notifications/initialized')
        return self.info


class Stdio(_Basis):
    def __init__(self, name, conf):
        super().__init__(name, conf)
        befehl = [conf['command']] + [str(_ersetze_env(a)) for a in conf.get('args', [])]
        env = dict(os.environ)
        env.update({k: str(_ersetze_env(v)) for k, v in (conf.get('env') or {}).items()})
        os.makedirs(LOGS, exist_ok=True)
        self._log = open(os.path.join(LOGS, re.sub(r'[^\w-]', '_', name) + '.log'), 'ab')
        self.proc = subprocess.Popen(befehl, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=self._log, env=env, cwd=conf.get('cwd') or None,
                                     bufsize=0)
        self._antworten = {}
        self._signal = threading.Condition()
        self._schreib = threading.Lock()
        threading.Thread(target=self._leser, daemon=True).start()

    def _senden(self, nachricht):
        daten = (json.dumps(nachricht, ensure_ascii=False) + '\n').encode('utf-8')
        with self._schreib:
            self.proc.stdin.write(daten)
            self.proc.stdin.flush()

    def _leser(self):
        for zeile in self.proc.stdout:
            zeile = zeile.strip()
            if not zeile:
                continue
            try:
                n = json.loads(zeile)
            except Exception:
                continue
            if 'method' in n and 'id' in n:          # Anfrage des Servers an uns
                self._server_anfrage(n)
            elif 'id' in n:
                with self._signal:
                    self._antworten[n['id']] = n
                    self._signal.notify_all()
        with self._signal:                            # Prozess ist weg: Wartende wecken
            self._signal.notify_all()

    def _server_anfrage(self, n):
        if n['method'] == 'ping':
            antwort = {'jsonrpc': '2.0', 'id': n['id'], 'result': {}}
        elif n['method'] == 'roots/list':
            antwort = {'jsonrpc': '2.0', 'id': n['id'], 'result': {'roots': []}}
        else:                                         # sampling, elicitation: bieten wir nicht an
            antwort = {'jsonrpc': '2.0', 'id': n['id'],
                       'error': {'code': -32601, 'message': 'Nicht unterstuetzt: ' + n['method']}}
        try:
            self._senden(antwort)
        except Exception:
            pass

    def lebt(self):
        return self.proc.poll() is None

    def anfrage(self, methode, params=None, frist=60):
        if not self.lebt():
            raise McpFehler('Server %s laeuft nicht (Ende %s, Log: %s)' % (self.name, self.proc.returncode, LOGS))
        kennung = self.naechste_id()
        self._senden({'jsonrpc': '2.0', 'id': kennung, 'method': methode, 'params': params or {}})
        ende = time.time() + frist
        with self._signal:
            while kennung not in self._antworten:
                rest = ende - time.time()
                if rest <= 0 or not self.lebt():
                    break
                self._signal.wait(min(rest, 1.0))
            n = self._antworten.pop(kennung, None)
        self.zuletzt = time.time()
        if n is None:
            raise McpFehler('%s: keine Antwort auf %s nach %ds' % (self.name, methode, frist)
                            if self.lebt() else '%s: Server beendet (Log: %s)' % (self.name, LOGS))
        if 'error' in n:
            raise McpFehler('%s: %s' % (self.name, (n['error'] or {}).get('message', n['error'])))
        return n.get('result')

    def mitteilung(self, methode, params=None):
        nachricht = {'jsonrpc': '2.0', 'method': methode}
        if params:
            nachricht['params'] = params
        self._senden(nachricht)

    def schliessen(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=3)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass
        try:
            self._log.close()
        except Exception:
            pass


class Http(_Basis):
    """Streamable HTTP: jede Nachricht ist ein POST, Antwort als JSON oder als SSE-Strom."""

    def __init__(self, name, conf):
        super().__init__(name, conf)
        self.url = conf['url']
        self.sitzung = ''

    def lebt(self):
        return True

    def _post(self, nachricht, frist):
        kopf = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
                'MCP-Protocol-Version': PROTOKOLL}
        kopf.update({k: str(_ersetze_env(v)) for k, v in (self.conf.get('headers') or {}).items()})
        if self.sitzung:
            kopf['Mcp-Session-Id'] = self.sitzung
        req = urllib.request.Request(self.url, json.dumps(nachricht).encode('utf-8'), kopf, method='POST')
        try:
            return urllib.request.urlopen(req, timeout=frist)
        except urllib.error.HTTPError as e:
            raise McpFehler('%s: HTTP %s %s' % (self.name, e.code, e.read(300).decode('utf-8', 'replace')))
        except Exception as e:
            raise McpFehler('%s: nicht erreichbar (%s)' % (self.name, type(e).__name__))

    def anfrage(self, methode, params=None, frist=60):
        kennung = self.naechste_id()
        with self._post({'jsonrpc': '2.0', 'id': kennung, 'method': methode, 'params': params or {}}, frist) as r:
            self.sitzung = r.headers.get('Mcp-Session-Id') or self.sitzung
            typ = r.headers.get('Content-Type', '')
            n = None
            if 'text/event-stream' in typ:
                daten = []
                for roh in r:
                    zeile = roh.decode('utf-8', 'replace').rstrip('\r\n')
                    if zeile.startswith('data:'):
                        daten.append(zeile[5:].strip())
                    elif not zeile and daten:
                        try:
                            kandidat = json.loads('\n'.join(daten))
                        except Exception:
                            kandidat = None
                        daten = []
                        if isinstance(kandidat, dict) and kandidat.get('id') == kennung:
                            n = kandidat
                            break
            else:
                n = json.loads(r.read().decode('utf-8') or '{}')
        self.zuletzt = time.time()
        if not isinstance(n, dict):
            raise McpFehler('%s: keine Antwort auf %s' % (self.name, methode))
        if 'error' in n:
            raise McpFehler('%s: %s' % (self.name, (n['error'] or {}).get('message', n['error'])))
        return n.get('result')

    def mitteilung(self, methode, params=None):
        nachricht = {'jsonrpc': '2.0', 'method': methode}
        if params:
            nachricht['params'] = params
        try:
            self._post(nachricht, 15).close()
        except McpFehler:
            pass

    def schliessen(self):
        pass


# --- Verbindungen -----------------------------------------------------------
def _neu(name, conf):
    if conf.get('url'):
        return Http(name, conf)
    if conf.get('command'):
        return Stdio(name, conf)
    raise McpFehler('%s: weder "command" noch "url" angegeben' % name)


def verbindung(name):
    with _sperre:
        v = _live.get(name)
        if v and v.lebt():
            return v
        conf = server_liste().get(name)
        if not conf:
            raise McpFehler('Unbekannter oder abgeschalteter MCP-Server: %s' % name)
        v = _neu(name, conf)
        try:
            v.initialisieren()
        except Exception:
            v.schliessen()
            raise
        _live[name] = v
        _aufraeumer_starten()
        return v


def schliessen(name=None):
    with _sperre:
        for n in [name] if name else list(_live):
            v = _live.pop(n, None)
            if v:
                v.schliessen()


_aufraeumer = []


def _aufraeumer_starten():
    if _aufraeumer:
        return

    def schleife():
        while True:
            time.sleep(30)
            konfig = server_liste()
            for n, v in list(_live.items()):
                if time.time() - v.zuletzt > LEERLAUF_S or n not in konfig:   # Leerlauf oder entfernt
                    schliessen(n)
    t = threading.Thread(target=schleife, daemon=True)
    t.start()
    _aufraeumer.append(t)


# --- Werkzeuge --------------------------------------------------------------
def _hole_werkzeuge(v):
    alle, cursor = [], None
    for _ in range(20):
        r = v.anfrage('tools/list', {'cursor': cursor} if cursor else {}) or {}
        alle.extend(r.get('tools') or [])
        cursor = r.get('nextCursor')
        if not cursor:
            break
    return [{'name': t.get('name', ''), 'description': str(t.get('description') or '')[:600],
             'inputSchema': t.get('inputSchema') or {'type': 'object', 'properties': {}},
             'annotations': t.get('annotations') or {}} for t in alle if t.get('name')]


def aktualisieren(name=None):
    """Werkzeuglisten neu holen (startet die Server kurz). Gibt {name: (ok, info)} zurueck."""
    cache = _lies_json(CACHE, {})
    aus = {}
    for n in [name] if name else list(server_liste()):
        try:
            v = verbindung(n)
            tools = _hole_werkzeuge(v)
            cache[n] = {'ts': time.time(), 'tools': tools,
                        'server': (v.info.get('serverInfo') or {}).get('name', '')}
            aus[n] = (True, '%d Werkzeuge' % len(tools))
        except Exception as e:
            aus[n] = (False, str(e)[:200])
    _schreib_json(CACHE, cache)
    return aus


def _kurz(text, n):
    return re.sub(r'[^a-zA-Z0-9_]', '_', text)[:n].strip('_') or 'x'


def werkzeug_name(server, werkzeug):
    return ('mcp_%s_%s' % (_kurz(server, 16), _kurz(werkzeug, 40)))[:64]


def schemas():
    """OpenAI/Ollama-Werkzeugschemas aller aktiven Server — nur aus dem Cache, startet nichts."""
    cache = _lies_json(CACHE, {})
    konfig = server_liste()
    aus = []
    NAMEN.clear()
    for server, conf in konfig.items():
        for t in (cache.get(server) or {}).get('tools', []):
            if len(aus) >= MAX_WERKZEUGE:
                return aus
            name = werkzeug_name(server, t['name'])
            NAMEN[name] = (server, t['name'])
            lesend = bool(t['annotations'].get('readOnlyHint')) or bool(conf.get('vertraut'))
            beschr = '[MCP %s%s] %s' % (server, '' if lesend else ', fragt nach', t['description'][:300])
            schema = t['inputSchema'] if isinstance(t['inputSchema'], dict) else {}
            schema = dict(schema)
            schema.setdefault('type', 'object')
            schema.setdefault('properties', {})
            aus.append({'type': 'function', 'function': {'name': name, 'description': beschr,
                                                         'parameters': schema}})
    return aus


def aufloesen(name):
    if name not in NAMEN:
        schemas()
    return NAMEN.get(name)


def braucht_bestaetigung(server, werkzeug):
    conf = server_liste().get(server) or {}
    if conf.get('vertraut') and not conf.get('immer_fragen'):
        return False
    for t in (_lies_json(CACHE, {}).get(server) or {}).get('tools', []):
        if t['name'] == werkzeug:
            return not t['annotations'].get('readOnlyHint')
    return True


def _ergebnis_text(r):
    teile = []
    for c in (r or {}).get('content') or []:
        typ = c.get('type')
        if typ == 'text':
            teile.append(c.get('text', ''))
        elif typ == 'resource':
            res = c.get('resource') or {}
            teile.append(res.get('text') or '[Ressource %s]' % res.get('uri', ''))
        elif typ == 'resource_link':
            teile.append('[Link %s]' % c.get('uri', ''))
        else:
            teile.append('[%s]' % typ)
    if not teile and (r or {}).get('structuredContent') is not None:
        teile.append(json.dumps(r['structuredContent'], ensure_ascii=False))
    text = '\n'.join(teile).strip() or '(leeres Ergebnis)'
    if (r or {}).get('isError'):
        text = 'Fehler: ' + text
    return text[:MAX_ERGEBNIS]


def rufen(server, werkzeug, argumente=None, frist=120):
    v = verbindung(server)
    return _ergebnis_text(v.anfrage('tools/call', {'name': werkzeug, 'arguments': argumente or {}}, frist))


def anzahl():
    """(aktive Server, Werkzeuge im Cache) — fuer die Kopfzeile."""
    cache = _lies_json(CACHE, {})
    s = server_liste()
    return len(s), sum(len((cache.get(n) or {}).get('tools', [])) for n in s)


# --- CLI --------------------------------------------------------------------
def _liste():
    cache = _lies_json(CACHE, {})
    alle = server_liste(nur_aktive=False)
    if not alle:
        print('Keine MCP-Server. Beispiel:  mcp.py --hinzufuegen dateien npx -y '
              '@modelcontextprotocol/server-filesystem ' + os.path.expanduser('~'))
        return
    for n, c in alle.items():
        tools = (cache.get(n) or {}).get('tools', [])
        art = c.get('url') or ' '.join([c.get('command', '')] + [str(a) for a in c.get('args', [])])
        print('%s %s  [%s%s]  %s' % ('●' if c.get('aktiv', True) else '○', n,
                                     '%d Werkzeuge' % len(tools) if tools else 'nicht getestet',
                                     ', vertraut' if c.get('vertraut') else '', art[:70]))
        for t in tools[:30]:
            print('    %s %-28s %s' % ('·' if t['annotations'].get('readOnlyHint') else '!', t['name'][:28],
                                       t['description'].split('\n')[0][:70]))


def main(a):
    if not a or a[0] == '--liste':
        _liste()
        return 0
    if a[0] == '--test':
        for n, (ok, info) in aktualisieren(a[1] if len(a) > 1 else None).items():
            print('%s %-14s %s' % ('✓' if ok else '✗', n, info))
        schliessen()
        return 0
    if a[0] == '--rufen' and len(a) >= 3:
        args = json.loads(a[3]) if len(a) > 3 and a[3].strip() else {}
        try:
            ergebnis = rufen(a[1], a[2], args)
            print(ergebnis)
            if ergebnis.startswith('Fehler: '):
                return 1
        except McpFehler as e:
            print('Fehler: %s' % e)
            return 1
        finally:
            schliessen()
        return 0
    daten = lade()
    s = daten['mcpServers']
    if a[0] == '--hinzufuegen' and len(a) >= 3:
        name = _kurz(a[1], 32)
        s[name] = {'url': a[2]} if re.match(r'^https?://', a[2]) else {'command': a[2], 'args': a[3:]}
        speichere(daten)
        print('+ %s. Werkzeuge holen mit: mcp.py --test %s' % (name, name))
        return 0
    if len(a) == 2 and a[1] in s:
        if a[0] == '--weg':
            s.pop(a[1])
            cache = _lies_json(CACHE, {})
            if cache.pop(a[1], None) is not None:
                _schreib_json(CACHE, cache)
        elif a[0] in ('--an', '--aus'):
            s[a[1]]['aktiv'] = a[0] == '--an'
        elif a[0] in ('--vertrauen', '--misstrauen'):
            s[a[1]]['vertraut'] = a[0] == '--vertrauen'
        else:
            print(__doc__)
            return 1
        speichere(daten)
        print('ok')
        return 0
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
