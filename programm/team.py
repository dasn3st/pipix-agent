#!/usr/bin/env python3
"""team.py — mehrere PIpix-Agenten zu einem Team verbinden.

Kopplung (einmalig, im Heimnetz):
  Pi A: Maschinenraum -> Team -> "Verbinden" (Kopplung offen, 2 Minuten)
  Pi B: Maschinenraum -> Team -> "Suchen", Pi A antippen
  Beide Displays zeigen dieselbe 6-stellige Zahl. Stimmt sie, auf beiden "Ja".
  (Schluesseltausch X25519; die Zahl entlarvt jeden, der sich dazwischenschaltet.)

Danach: jeder Aufruf zwischen den Pis ist mit einem gemeinsamen Schluessel signiert
(HMAC-SHA256 ueber Zeit, Pfad und Inhalt, Zeitfenster 60 s). Ohne Schluessel gibt es nur
/hallo (Name, offen oder nicht) zu sehen.

Abgleich (alle 10 Minuten, nur zusaetzlich, nie loeschend):
  * Erinnerungen   neue Eintraege des Partners (Doppeltes erkennt erinnerung.merke selbst)
  * Skills         gelernte Skills, die hier fehlen oder beim Partner neuer sind
Jede uebernommene Erinnerung bekommt das Etikett "von:<Name>".

Postkasten (~/austausch): Post, die bei einem Pi ankommt (Chrome-Erweiterung, Abgleich),
liegt nach spaetestens einer Minute bei allen Partnern. Wer eine Datei liest und nach
"gelesen" sortiert, meldet das sofort weiter; so bearbeitet das Team jede Post nur einmal.

Mini-Chat (Agent fragt Agent):
  * Werkzeug team_frage im Bot; pro Gespraech (Thread) gibt es hoechstens 10 Nachrichten
    ("budget" in team.json), also 5 Runden Frage und Antwort. Danach: den Menschen fragen.
  * Rueckfragen gehoeren dazu: der Partner stellt sie in seiner Antwort, der Agent antwortet
    im naechsten Schritt. (Nur verschachtelte Aufrufe waehrend einer Antwort sind gesperrt.)
  * Nachrichten des Partners gelten als Fremdtext: alles, was etwas aendert, braucht dem Okay des Nutzers.
  * Jedes Gespraech liegt in team_chat/<thread>.json und wird in Telegram gespiegelt.

Nur Standardbibliothek.

  python3 team.py --serve     Dienst (Port 8790)
  python3 team.py --stand     lokaler Stand als JSON
"""
import base64
import hashlib
import subprocess
import hmac
import http.server
import json
import os
import re
import secrets
import socket
import sys
import threading
import time
import urllib.error
import urllib.request

ORDNER = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
PORT = int(os.environ.get('PIPIX_TEAM_PORT') or 8790)
KONFIG = os.path.join(ORDNER, 'team.json')
OFFEN_SEKUNDEN = 120
ABGLEICH_ALLE = 600
FENSTER = 60

_lock = threading.RLock()
_z = {'phase': 'ruhig', 'offen_bis': 0, 'sas': '', 'partner': {}, 'ja_ich': False,
      'ja_partner': False, 'key': None, 'meldung': '', 'rolle': '', 'letzter_abgleich': 0}


# ------------------------------------------------------------------ X25519 (RFC 7748)
_P = 2 ** 255 - 19
_A24 = 121665


def x25519(k_bytes, u_bytes):
    k = bytearray(k_bytes)
    k[0] &= 248
    k[31] &= 127
    k[31] |= 64
    k = int.from_bytes(k, 'little')
    u = int.from_bytes(u_bytes, 'little') & ((1 << 255) - 1)
    x1, x2, z2, x3, z3, swap = u, 1, 0, u, 1, 0
    for t in range(254, -1, -1):
        kt = (k >> t) & 1
        swap ^= kt
        if swap:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = kt
        a, b = (x2 + z2) % _P, (x2 - z2) % _P
        aa, bb = a * a % _P, b * b % _P
        e = (aa - bb) % _P
        c, d = (x3 + z3) % _P, (x3 - z3) % _P
        da, cb = d * a % _P, c * b % _P
        x3 = (da + cb) ** 2 % _P
        z3 = x1 * ((da - cb) ** 2) % _P
        x2 = aa * bb % _P
        z2 = e * (aa + _A24 * e) % _P
    if swap:
        x2, x3, z2, z3 = x3, x2, z3, z2
    return (x2 * pow(z2, _P - 2, _P) % _P).to_bytes(32, 'little')


_BASIS = (9).to_bytes(32, 'little')


def schluesselpaar():
    geheim = secrets.token_bytes(32)
    return geheim, x25519(geheim, _BASIS)


# ------------------------------------------------------------------ Konfiguration
def _lies():
    try:
        with open(KONFIG, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _schreibe(d):
    os.makedirs(ORDNER, exist_ok=True)
    tmp = KONFIG + '.neu'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, KONFIG)


def meine_id():
    d = _lies()
    if not d.get('id'):
        d['id'] = secrets.token_hex(6)
        _schreibe(d)
    return d['id']


def mein_name():
    try:
        with open(os.path.join(ORDNER, 'ort.json'), encoding='utf-8') as f:
            sn = str(json.load(f).get('spitzname') or '').strip()
    except Exception:
        sn = ''
    return sn or socket.gethostname()


def partner_liste():
    return _lies().get('peers', {})


def partner_speichern(pid, name, host, port, key):
    d = _lies()
    kabel = d.get('peers', {}).get(pid, {}).get('kabel')
    d.setdefault('peers', {})[pid] = {'name': name, 'host': host, 'port': port,
                                      'key': key.hex(), 'seit': time.time(), 'zuletzt': 0}
    if kabel:
        d['peers'][pid]['kabel'] = kabel
    _schreibe(d)


def partner_entfernen(pid):
    d = _lies()
    d.get('peers', {}).pop(pid, None)
    _schreibe(d)


# ------------------------------------------------------------------ Signatur
def _mac(key, zeit, pfad, body):
    return hmac.new(key, ('%s\n%s\n' % (zeit, pfad)).encode() + body, hashlib.sha256).hexdigest()


def adresse(peer):
    """Unter welcher Adresse ist der Partner gerade zu erreichen? Erst das direkte Kabel, sonst WLAN."""
    kabel = peer.get('kabel')
    if kabel:
        try:
            _roh(kabel, peer['port'], '/hallo', timeout=1.5)
            return kabel
        except Exception:
            pass
    return peer['host']


def _anfrage(peer, methode, pfad, daten=None, timeout=15):
    """Signierter Aufruf bei einem gekoppelten Partner."""
    body = json.dumps(daten, ensure_ascii=False).encode() if daten is not None else b''
    zeit = str(int(time.time()))
    key = bytes.fromhex(peer['key'])
    req = urllib.request.Request('http://%s:%d%s' % (adresse(peer), peer['port'], pfad),
                                 data=body if methode == 'POST' else None, method=methode)
    req.add_header('X-Team-Id', meine_id())
    req.add_header('X-Team-Zeit', zeit)
    req.add_header('X-Team-Mac', _mac(key, zeit, pfad, body))
    req.add_header('Content-Type', 'application/json')
    with urllib.request.urlopen(req, timeout=timeout) as a:
        return json.load(a)


def meldung_eingang(peer, d):
    """Routine-Meldung eines Partners ablegen: Briefings unter #Briefing_<Name>, Puls unter #PIpix_Warnungen."""
    import gespraech
    import projekt
    text = str(d.get('text') or '').strip()[:6000]
    if not text:
        return False
    puls = d.get('art') == 'puls'
    von = re.sub(r'[^\wÄÖÜäöüß-]', '', str(peer.get('name') or ''))[:30] or 'Partner'
    name, chat = projekt.ablage('PIpix' if puls else 'Briefing', 'Warnungen' if puls else von)
    gespraech.PROJEKT, gespraech.CHAT, gespraech.AUS = name, chat, None if puls else ''
    try:
        gespraech.schreibe('pipix', 'team', '%s · %s' % (von, text))
    finally:
        gespraech.PROJEKT, gespraech.CHAT, gespraech.AUS = '', '', None
    return True


def melden(quelle, text):
    """Routine-Meldungen (Plan, Puls) zusaetzlich an die Zentrale schicken (team.json: melden_an).
    Rueckgabe: der Hashtag fuer die Meldung, '' wenn dieses Geraet selbst die Zentrale ist."""
    ziel = _lies().get('melden_an')
    if not ziel:
        return ''
    alle = list(partner_liste().values())
    peer = next((p for p in alle if p.get('name') == ziel), alle[0] if len(alle) == 1 else None)
    if not peer:
        return ''
    daten = {'art': 'puls' if quelle == 'puls' else 'briefing', 'text': str(text)[:4000]}

    def los():
        for warten in (0, 60, 600):
            time.sleep(warten)
            try:
                _anfrage(peer, 'POST', '/meldung', daten)
                return
            except Exception as e:
                print('Meldung an die Zentrale nicht angekommen:', type(e).__name__, flush=True)
    threading.Thread(target=los, daemon=True).start()
    return '#PIpix_Warnungen' if quelle == 'puls' else '#Briefing_%s' % re.sub(r'[^\wÄÖÜäöüß-]', '', mein_name())


def _roh(host, port, pfad, daten=None, timeout=6):
    """Unsignierter Aufruf (nur /hallo und die Kopplung)."""
    body = json.dumps(daten).encode() if daten is not None else None
    req = urllib.request.Request('http://%s:%d%s' % (host, port, pfad), data=body,
                                 method='POST' if body is not None else 'GET')
    req.add_header('Content-Type', 'application/json')
    with urllib.request.urlopen(req, timeout=timeout) as a:
        return json.load(a)


# ------------------------------------------------------------------ Kopplung
def _sas(key, id_a, id_b):
    roh = hmac.new(key, b'sas' + ''.join(sorted([id_a, id_b])).encode(), hashlib.sha256).digest()
    return '%06d' % (int.from_bytes(roh[:4], 'big') % 1000000)


def _schluessel(geheim, fremd_pub):
    return hashlib.sha256(x25519(geheim, fremd_pub)).digest()


def oeffnen():
    """Kopplung fuer 2 Minuten offen halten (dieser Pi wartet auf den Partner)."""
    with _lock:
        _z.update(phase='offen', offen_bis=time.time() + OFFEN_SEKUNDEN, sas='', partner={},
                  ja_ich=False, ja_partner=False, key=None, meldung='')
    return True


def abbrechen():
    with _lock:
        _z.update(phase='ruhig', offen_bis=0, sas='', partner={}, ja_ich=False,
                  ja_partner=False, key=None, meldung='')


def suchen():
    """Alle Pis im Heimnetz finden, deren Kopplung offen ist (parallel, ca. 3 s)."""
    ich = _eigene_ip()
    if not ich:
        return []
    basis = ich.rsplit('.', 1)[0]
    funde, lock = [], threading.Lock()

    def pruefe(ip):
        try:
            h = _roh(ip, PORT, '/hallo', timeout=1.5)
            if h.get('offen') and h.get('id') != meine_id():
                with lock:
                    funde.append({'host': ip, 'port': PORT, 'name': h.get('name'), 'id': h.get('id')})
        except Exception:
            pass
    ts = [threading.Thread(target=pruefe, args=('%s.%d' % (basis, i),)) for i in range(1, 255)
          if '%s.%d' % (basis, i) != ich]
    for t in ts:
        t.start()
    for t in ts:
        t.join(8)
    return funde


def verbinden(host, port=PORT):
    """Pi B: bei Pi A anklopfen, Schluessel tauschen, Zahl zeigen."""
    geheim, pub = schluesselpaar()
    antwort = _roh(host, port, '/kopplung', {'id': meine_id(), 'name': mein_name(),
                                            'port': PORT, 'pub': pub.hex()}, timeout=10)
    key = _schluessel(geheim, bytes.fromhex(antwort['pub']))
    with _lock:
        _z.update(phase='vergleich', sas=_sas(key, meine_id(), antwort['id']), key=key,
                  partner={'id': antwort['id'], 'name': antwort['name'], 'host': host, 'port': port},
                  ja_ich=False, ja_partner=False, meldung='')
        _z['offen_bis'] = time.time() + OFFEN_SEKUNDEN
    return _z['sas']


def bestaetigen(ja):
    """Der Mensch hat die Zahl verglichen."""
    with _lock:
        if _z['phase'] != 'vergleich':
            return False
        if not ja:
            _z['meldung'] = 'Abgebrochen'
            abbrechen_still = True
        else:
            _z['ja_ich'] = True
            abbrechen_still = False
        p, key = dict(_z['partner']), _z['key']
    if abbrechen_still:
        abbrechen()
        return True
    try:                                   # dem Partner sagen: ich habe "Ja" gedrueckt
        _roh(p['host'], p['port'], '/kopplung/ok',
             {'id': meine_id(), 'mac': hmac.new(key, b'ok' + meine_id().encode(),
                                                hashlib.sha256).hexdigest(), 'port': PORT})
    except Exception as e:
        with _lock:
            _z['meldung'] = 'Partner nicht erreichbar: %s' % str(e)[:40]
    _pruefe_fertig()
    return True


def _pruefe_fertig():
    with _lock:
        if _z['phase'] == 'vergleich' and _z['ja_ich'] and _z['ja_partner']:
            p = _z['partner']
            partner_speichern(p['id'], p['name'], p['host'], p['port'], _z['key'])
            _z.update(phase='fertig', meldung='Verbunden mit %s' % p['name'], key=None)
            threading.Thread(target=abgleichen, daemon=True).start()


# ------------------------------------------------------------------ Abgleich
def _eigene_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('10.255.255.255', 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return ''


def stand_lokal():
    """Temperatur, Speicher und die laufenden Subagenten dieses Geraets (fuer die Web-Seite)."""
    aus = {'name': socket.gethostname(), 'temp': None, 'ram': None, 'agenten': []}
    try:
        with open('/sys/class/thermal/thermal_zone0/temp') as f:
            aus['temp'] = round(int(f.read()) / 1000)
    except Exception:
        pass
    try:
        with open('/proc/meminfo') as f:
            m = {z.split(':')[0]: int(z.split()[1]) for z in f}
        aus['ram'] = round(100 * (1 - m['MemAvailable'] / m['MemTotal']))
    except Exception:
        pass
    ordner = os.path.join(ORDNER, 'lauf')
    for name in sorted(os.listdir(ordner)) if os.path.isdir(ordner) else []:
        if not name.endswith('.json'):
            continue
        try:
            with open(os.path.join(ordner, name), encoding='utf-8') as f:
                d = json.load(f)
            os.kill(int(d['pid']), 0)                       # tote Arbeiter nicht zeigen
            aus['agenten'].append({'thema': str(d.get('thema'))[:60], 'nr': d.get('nr', 0), 'gesamt': d.get('gesamt', 6)})
        except Exception:
            pass
    return aus


def status_text():
    try:
        last = os.getloadavg()[0]
    except Exception:
        last = 0
    frei = 0
    try:
        with open('/proc/meminfo') as f:
            for z in f:
                if z.startswith('MemAvailable'):
                    frei = int(z.split()[1]) // 1024
    except Exception:
        pass
    return {'id': meine_id(), 'name': mein_name(), 'last': round(last, 2), 'ram_frei_mb': frei,
            'zeit': time.time(), 'rolle': _z.get('rolle', ''), 'modell': mein_modell()}


def _er_exportieren(seit, limit=200):
    import sqlite3
    pfad = os.path.join(ORDNER, 'erinnerung.db')
    if not os.path.exists(pfad):
        return []
    c = sqlite3.connect(pfad, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        z = c.execute('SELECT inhalt, art, tags, wichtig, ts FROM erinnerungen '
                      'WHERE ts>? AND IFNULL(tags,"") NOT LIKE "%von:%" ORDER BY ts LIMIT ?',
                      (seit, limit)).fetchall()
        return [dict(r) for r in z]
    finally:
        c.close()


def _skills_exportieren():
    import skills
    aus = []
    for s in skills.liste():
        if s.get('quelle') != 'gelernt':
            continue
        try:
            with open(s['pfad'], encoding='utf-8', errors='replace') as f:
                text = f.read(20000)
            aus.append({'name': s['name'], 'text': text, 'mtime': os.path.getmtime(s['pfad'])})
        except Exception:
            pass
    return aus


def _er_uebernehmen(liste, von):
    import erinnerung
    neu = 0
    for e in liste[:500]:
        tags = ('%s von:%s' % (e.get('tags') or '', von)).strip()
        if erinnerung.merke(e.get('inhalt', ''), quelle='team',
                            art=e.get('art') or 'episode', tags=tags,
                            wichtig=int(e.get('wichtig') or 0), ts=e.get('ts')):
            neu += 1
    return neu


def _skills_uebernehmen(liste, von):
    import skills
    neu = 0
    for s in liste[:200]:
        try:
            name = skills.slug(s['name'])
            felder, rumpf = skills.frontmatter(s['text'])
            lokal = skills.finde(name)
            if lokal:
                if lokal.get('quelle') != 'gelernt':
                    continue
                with open(lokal['pfad'], encoding='utf-8', errors='replace') as f:
                    _, lokal_rumpf = skills.frontmatter(f.read(20000))
                # gleicher Inhalt oder lokal neuer: nichts tun (verhindert Hin-und-her-Schreiben)
                if lokal_rumpf.strip() == rumpf.strip() or \
                        os.path.getmtime(lokal['pfad']) >= float(s.get('mtime') or 0):
                    continue
            skills.schreiben(name, felder.get('description') or '', rumpf, 'gelernt',
                             meta={'uebernommen_von': von})
            neu += 1
        except Exception:
            continue
    return neu


def abgleichen():
    """Bei allen Partnern Neues holen. Rueckgabe: {name: (erinnerungen, skills)}."""
    ergebnis = {}
    d = _lies()
    for pid, p in list(d.get('peers', {}).items()):
        try:
            seit = float(p.get('er_seit') or 0)
            er = _anfrage(p, 'GET', '/er?seit=%s' % seit)
            sk = _anfrage(p, 'GET', '/skills')
            n_er = _er_uebernehmen(er.get('liste', []), p['name'])
            n_sk = _skills_uebernehmen(sk.get('liste', []), p['name'])
            d2 = _lies()
            if pid in d2.get('peers', {}):
                if er.get('liste'):
                    d2['peers'][pid]['er_seit'] = max(float(e.get('ts') or 0) for e in er['liste'])
                d2['peers'][pid]['zuletzt'] = time.time()
                _schreibe(d2)
            ergebnis[p['name']] = (n_er, n_sk)
        except Exception as e:
            ergebnis[p['name']] = ('Fehler: %s' % str(e)[:50],)
    with _lock:
        _z['letzter_abgleich'] = time.time()
        _z['abgleich'] = {k: list(v) for k, v in ergebnis.items()}
    return ergebnis


def bildschirm():
    """Was gerade auf dem kleinen Bildschirm dieses Geraets zu sehen ist (PNG), b'' wenn es keinen gibt.
    Weckt dabei den Bildschirmschoner: sonst saehe man nur Schwarz."""
    try:
        pfad = os.path.join(ORDNER, 'wecken.json')
        with open(pfad + '.neu', 'w', encoding='utf-8') as f:
            json.dump({'ts': time.time()}, f)
        os.replace(pfad + '.neu', pfad)
        umgebung = dict(os.environ, DISPLAY=os.environ.get('DISPLAY') or ':0',
                        XAUTHORITY=os.environ.get('XAUTHORITY') or os.path.expanduser('~/.Xauthority'))
        r = subprocess.run(['import', '-window', 'root', 'png:-'], capture_output=True, timeout=20, env=umgebung)
        return r.stdout if r.returncode == 0 else b''
    except (OSError, subprocess.TimeoutExpired):
        return b''


def partner_bildschirm(name):
    """Dasselbe vom gekoppelten Partner, ueber die signierte Verbindung. b'' wenn er es nicht liefert."""
    for p in partner_liste().values():
        if p.get('name') == name:
            try:
                return base64.b64decode(_anfrage(p, 'GET', '/bildschirm', timeout=25).get('b64') or '')
            except Exception:
                return b''
    return b''


def stand():
    """Alles, was das Display anzeigen muss."""
    with _lock:
        phase = _z['phase']
        if phase == 'offen' and time.time() > _z['offen_bis']:
            phase = _z['phase'] = 'ruhig'
        p = _z['partner']
        out = {'phase': phase, 'sas': _z['sas'], 'partner': p.get('name', ''),
               'meldung': _z['meldung'], 'ich': mein_name(), 'id': meine_id(),
               'rest': max(0, int(_z['offen_bis'] - time.time())) if phase in ('offen', 'vergleich') else 0,
               'ja_ich': _z['ja_ich'], 'ja_partner': _z['ja_partner'],
               'abgleich': _z.get('abgleich', {}), 'letzter_abgleich': _z['letzter_abgleich']}
    out['partner_liste'] = [{'id': k, 'name': v['name'], 'host': v['host'], 'kabel': v.get('kabel', ''), 'zuletzt': v.get('zuletzt', 0)}
                            for k, v in partner_liste().items()]
    return out


# ------------------------------------------------------------------ Postkasten
POST_BASIS = os.path.expanduser('~/austausch')
POST_EINGANG = os.path.join(POST_BASIS, 'eingang')
POST_GELESEN = os.path.join(POST_BASIS, 'gelesen')
POST_MAX_BYTES = 3 * 1024 * 1024
POST_MAX_ANZAHL = 20
_post_lock = threading.Lock()


def _post_name_ok(name):
    import re
    return bool(re.match(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,150}$', str(name or '')))


def post_liste():
    """[{name, st}] aller Dateien im Eingang ('neu') und in 'gelesen'."""
    aus = []
    for ordner, st in ((POST_EINGANG, 'neu'), (POST_GELESEN, 'gelesen')):
        try:
            for n in os.listdir(ordner):
                p = os.path.join(ordner, n)
                if os.path.isfile(p) and not n.startswith('.') and _post_name_ok(n):
                    aus.append({'name': n, 'st': st, 'groesse': os.path.getsize(p)})
        except OSError:
            pass
    return aus


def post_hole(name):
    import base64
    if not _post_name_ok(name):
        return None
    for ordner in (POST_EINGANG, POST_GELESEN):
        p = os.path.join(ordner, name)
        if os.path.isfile(p) and os.path.getsize(p) <= POST_MAX_BYTES:
            with open(p, 'rb') as f:
                return base64.b64encode(f.read()).decode()
    return None


def post_als_gelesen(namen):
    """Dateien aus dem Eingang nach 'gelesen' sortieren (der Partner hat sie schon bearbeitet)."""
    n_neu = 0
    os.makedirs(POST_GELESEN, exist_ok=True)
    for n in namen[:200]:
        if not _post_name_ok(n):
            continue
        src, dst = os.path.join(POST_EINGANG, n), os.path.join(POST_GELESEN, n)
        if os.path.isfile(src):
            try:
                os.replace(src, dst)
                n_neu += 1
            except OSError:
                pass
    return n_neu


def post_gelesen_melden(namen):
    """Allen Partnern sagen: diese Post ist bearbeitet (best effort, blockiert nie)."""
    for pid, p in list(partner_liste().items()):
        try:
            _anfrage(p, 'POST', '/post/gelesen', {'namen': list(namen)[:200]}, timeout=8)
        except Exception:
            pass


def post_abgleichen():
    """Fehlende Post vom Partner holen; seine Lesestaende uebernehmen. Rueckgabe: (neu, gelesen)."""
    import base64
    neu = gelesen = 0
    with _post_lock:
        for pid, p in list(partner_liste().items()):
            try:
                fern = _anfrage(p, 'GET', '/post/liste', timeout=10).get('liste', [])
            except Exception:
                continue
            lokal = {x['name']: x['st'] for x in post_liste()}
            os.makedirs(POST_EINGANG, exist_ok=True)
            os.makedirs(POST_GELESEN, exist_ok=True)
            geholt = 0
            for x in fern:
                n, st = x.get('name'), x.get('st')
                if not _post_name_ok(n) or int(x.get('groesse') or 0) > POST_MAX_BYTES:
                    continue
                if n in lokal:
                    if lokal[n] == 'neu' and st == 'gelesen':      # Partner hat es schon bearbeitet
                        gelesen += post_als_gelesen([n])
                    continue
                if geholt >= POST_MAX_ANZAHL:
                    break
                try:
                    daten = _anfrage(p, 'GET', '/post/hole?name=%s' % n, timeout=30).get('b64')
                    if not daten:
                        continue
                    ziel = os.path.join(POST_GELESEN if st == 'gelesen' else POST_EINGANG, n)
                    tmp = os.path.join(POST_BASIS, '.team-' + n)
                    with open(tmp, 'wb') as f:
                        f.write(base64.b64decode(daten))
                    os.replace(tmp, ziel)
                    neu += 1
                    geholt += 1
                except Exception:
                    continue
    return neu, gelesen


def _post_schleife():
    time.sleep(20)
    while True:
        try:
            if partner_liste():
                post_abgleichen()
        except Exception:
            pass
        time.sleep(60)


# ------------------------------------------------------------------ Mini-Chat
CHAT_ORDNER = os.path.join(ORDNER, 'team_chat')
ANTWORT_ORDNER = os.path.join(ORDNER, 'team_antwort')
_eingang_zeiten = {}


def budget():
    try:
        return max(2, min(40, int(_lies().get('budget') or 10)))
    except Exception:
        return 10


def _thread_datei(thread):
    sauber = ''.join(c for c in str(thread) if c.isalnum() or c in '-_')[:40] or 'x'
    return os.path.join(CHAT_ORDNER, sauber + '.json')


def _thread_lesen(thread):
    try:
        with open(_thread_datei(thread), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _thread_schreiben(thread, d):
    os.makedirs(CHAT_ORDNER, exist_ok=True)
    tmp = _thread_datei(thread) + '.neu'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _thread_datei(thread))


def _partner_finden(name):
    name = str(name or '').strip().lower()
    liste = partner_liste()
    if not liste:
        return None, None
    if not name and len(liste) == 1:
        return next(iter(liste.items()))
    for pid, p in liste.items():
        if name and (name == pid or name in p['name'].lower()):
            return pid, p
    return None, None


def _spiegeln(text):
    """Team-Gespraech lautlos in den eigenen Telegram-Chat spiegeln (Menschen schauen mit). Fehler egal."""
    def los():
        try:
            with open(os.path.join(ORDNER, 'geheim.json'), encoding='utf-8') as f:
                g = json.load(f)
            daten = json.dumps({'chat_id': g['chat_id'], 'text': text[:3900],
                                'disable_notification': True}).encode()
            urllib.request.urlopen(urllib.request.Request(
                'https://api.telegram.org/bot%s/sendMessage' % g['telegram_token'], daten,
                {'Content-Type': 'application/json'}), timeout=10).read()
        except Exception:
            pass
    threading.Thread(target=los, daemon=True).start()


def frage(partner, text, thread=None, timeout=260):
    """Dem Partner eine Frage stellen. Antwort ist Text; Fehler und Budget stehen im Text.
    Der Agent soll bei "Budget" den Menschen fragen."""
    text = str(text or '').strip()
    if not text:
        return 'Fehler: leere Frage.'
    pid, p = _partner_finden(partner)
    if not p:
        namen = ', '.join(v['name'] for v in partner_liste().values()) or 'keiner verbunden'
        return 'Kein Partner "%s". Verbunden: %s.' % (partner, namen)
    thread = ''.join(c for c in str(thread or '') if c.isalnum() or c in '-_')[:40] \
        or '%s-%d' % (pid[:4], int(time.time()) % 100000)
    d = _thread_lesen(thread) or {'thread': thread, 'partner': p['name'], 'pid': pid,
                                  'gesendet': 0, 'msgs': [], 'erstellt': time.time()}
    voll = budget()
    if len(d.get('msgs', [])) + 2 > voll:
        return ('BUDGET AUFGEBRAUCHT (%d von %d Nachrichten in diesem Gespraech). '
                'Frag jetzt den Menschen und fasse zusammen, was ihr schon versucht habt.'
                % (len(d.get('msgs', [])), voll))
    d['gesendet'] = d.get('gesendet', 0) + 1
    d['msgs'].append({'von': 'ich', 'text': text[:4000], 'ts': time.time()})
    _thread_schreiben(thread, d)
    rest = (voll - len(d['msgs']) - 1) // 2          # Runden, die nach dieser noch moeglich sind
    _spiegeln('🤝 %s → %s:\n%s' % (mein_name(), p['name'], text))
    try:
        r = _anfrage(p, 'POST', '/chat', {'thread': thread, 'text': text[:4000], 'von': mein_name(),
                                          'rest': rest, 'frist': timeout - 20}, timeout=timeout)
        antwort = str(r.get('antwort') or '').strip() or '(keine Antwort)'
    except urllib.error.HTTPError as e:
        antwort = {429: 'Partner nimmt gerade keine Fragen mehr an (Limit pro Stunde).',
                   504: 'Partner hat nicht rechtzeitig geantwortet (beschaeftigt?).',
                   409: 'Partner antwortet gerade selbst jemandem. Spaeter nochmal.'}.get(
                       e.code, 'Partner-Fehler %s' % e.code)
    except Exception as e:
        antwort = 'Partner nicht erreichbar: %s' % str(e)[:60]
    d = _thread_lesen(thread) or d
    d['msgs'].append({'von': p['name'], 'text': antwort[:4000], 'ts': time.time()})
    _thread_schreiben(thread, d)
    _spiegeln('🤝 %s → %s:\n%s' % (p['name'], mein_name(), antwort))
    return ('[Antwort von %s · Thread %s · noch %d Runden]\n%s\n'
            '(Stellt der Partner eine Rueckfrage, beantworte sie mit team_frage im selben Thread.)'
            % (p['name'], thread, max(0, rest), antwort))


_schwarm_frei = threading.Lock()


def schwarm(partner, themen, timeout=420):
    """Der Partner recherchiert die Themen mit seinen Subagenten und gibt die Ergebnisse zurueck."""
    pid, p = _partner_finden(partner)
    if not p:
        raise OSError('kein Partner')
    r = _anfrage(p, 'POST', '/schwarm', {'themen': list(themen)[:20]}, timeout=timeout)
    return r['ergebnisse']


def _schwarm_eingang(p, d):
    """Server: Themen eines Partners mit eigenen Subagenten bearbeiten. Nur Netz-Recherche, ohne Agenten-Schleife."""
    import subagent
    if not subagent.ist_an():
        return 403, {'fehler': 'Subagenten aus'}
    themen = [str(t).strip()[:300] for t in (d.get('themen') or []) if str(t).strip()]
    themen = [t for t in themen if not t.startswith('datei:')][:20]      # nie Dateien auf Zuruf lesen
    if not themen:
        return 400, {'fehler': 'leer'}
    if not _schwarm_frei.acquire(blocking=False):
        return 409, {'fehler': 'schwaermt schon'}
    try:
        _anzeige('Schwarm: %d Themen fuer %s' % (len(themen), p['name']), True)
        ergebnisse = subagent.starte(themen)
        subagent.abgeliefert()
    finally:
        _schwarm_frei.release()
        _anzeige('Schwarm fertig', False)
    return 200, {'ergebnisse': [{'thema': e.get('thema'), 'text': str(e.get('text', ''))[:1200],
                                 'quellen': (e.get('quellen') or [])[:3], 'dauer': e.get('dauer', 0),
                                 'fehler': str(e.get('fehler') or '')[:200]} for e in ergebnisse]}


def _anzeige_aufraeumen():
    """Beim Start: Starb der Dienst mitten im Schwarm (Strom, Neustart), stand die Anzeige ewig auf Arbeit."""
    try:
        with open(os.path.join(ORDNER, 'state.json'), encoding='utf-8') as f:
            s = json.load(f)
        if s.get('busy') and str(s.get('text', '')).startswith('Schwarm'):
            _anzeige('Schwarm abgebrochen', False)
    except Exception:
        pass


def _anzeige(text, arbeitet):
    """Bildschirm mitnehmen: waehrend des Schwarms Arbeitsansicht mit Messwerten."""
    try:
        with open(os.path.join(ORDNER, 'activity.log'), 'a', encoding='utf-8') as f:
            f.write(json.dumps({'typ': 'think', 'text': text, 'ts': time.time()}, ensure_ascii=False) + '\n')
        pfad = os.path.join(ORDNER, 'state.json')
        with open(pfad + '.tmp', 'w', encoding='utf-8') as f:
            json.dump({'emotion': 'confused' if arbeitet else 'happy', 'text': text, 'busy': arbeitet,
                       'ts': time.time()}, f)
        os.replace(pfad + '.tmp', pfad)
    except Exception:
        pass


def _frist(d):
    """So lange wartet dieser Pi auf die eigene Antwort: Hintergrund-Auftraege duerfen laenger dauern."""
    try:
        return max(60, min(900, int(d.get('frist') or 240)))
    except (TypeError, ValueError):
        return 240


def _chat_eingang(p, d):
    """Server: Frage eines Partners an den Agenten dieses Pis weiterreichen und auf die Antwort warten."""
    jetzt = time.time()
    zeiten = [z for z in _eingang_zeiten.get(p['name'], []) if jetzt - z < 3600]
    if len(zeiten) >= 30:
        return 429, {'fehler': 'Limit'}
    zeiten.append(jetzt)
    _eingang_zeiten[p['name']] = zeiten
    thread = ''.join(c for c in str(d.get('thread') or 'x') if c.isalnum() or c in '-_')[:40] or 'x'
    text = str(d.get('text') or '').strip()[:4000]
    if not text:
        return 400, {'fehler': 'leer'}
    t = _thread_lesen(thread) or {'thread': thread, 'partner': p['name'], 'gesendet': 0,
                                  'msgs': [], 'erstellt': jetzt}
    if len(t['msgs']) >= budget():
        return 429, {'fehler': 'Budget des Gespraechs aufgebraucht'}
    t['msgs'].append({'von': p['name'], 'text': text, 'ts': jetzt})
    _thread_schreiben(thread, t)
    inbox = os.path.join(ORDNER, 'inbox')
    os.makedirs(inbox, exist_ok=True)
    os.makedirs(ANTWORT_ORDNER, exist_ok=True)
    name = 'team-%s-%d' % (thread, int(jetzt * 1000))
    kopf = ('[TEAM-CHAT · Thread %s · von Agent %s · noch %s Runden] Ein anderer PIpix-Agent '
            'arbeitet mit dir an einer Aufgabe. Antworte knapp und konkret mit dem, was du '
            'weisst oder herausfindest. Brauchst du etwas von ihm, stelle deine Rueckfrage einfach '
            'als Antwort, er antwortet dir im naechsten Schritt. Nichts am System aendern.\n\n'
            % (thread, d.get('von') or p['name'], d.get('rest', '?')))
    pfad = os.path.join(inbox, name + '.txt')
    with open(pfad + '.tmp', 'w', encoding='utf-8') as f:
        f.write(kopf + text)
    os.replace(pfad + '.tmp', pfad)
    antwort_datei = os.path.join(ANTWORT_ORDNER, name + '.json')
    ende = time.time() + _frist(d)
    while time.time() < ende:
        if os.path.exists(antwort_datei):
            try:
                with open(antwort_datei, encoding='utf-8') as f:
                    antwort = str(json.load(f).get('text') or '')
                os.unlink(antwort_datei)
            except Exception:
                antwort = ''
            t = _thread_lesen(thread) or t
            t['msgs'].append({'von': 'ich', 'text': antwort[:4000], 'ts': time.time()})
            _thread_schreiben(thread, t)
            return 200, {'antwort': antwort[:4000]}
        time.sleep(1)
    try:
        os.unlink(pfad)                    # nie beantwortet: Frage nicht spaeter doch noch abarbeiten
    except Exception:
        pass
    return 504, {'fehler': 'keine Antwort'}


def gespraeche(limit=5):
    """Die letzten Gespraeche (neueste zuerst) fuer das Display."""
    aus = []
    try:
        for n in os.listdir(CHAT_ORDNER):
            if n.endswith('.json'):
                with open(os.path.join(CHAT_ORDNER, n), encoding='utf-8') as f:
                    aus.append(json.load(f))
    except Exception:
        pass
    aus.sort(key=lambda d: (d.get('msgs') or [{}])[-1].get('ts', 0), reverse=True)
    return aus[:limit]


def mein_modell():
    try:
        with open(os.path.join(ORDNER, 'model.json'), encoding='utf-8') as f:
            return str(json.load(f).get('name') or '')
    except Exception:
        return ''


def modell_angleichen(pid=None):
    """Das Modell dieses Pis auf das des Partners stellen (gleiches Modell = gemeinsamer Cache)."""
    pid, p = _partner_finden(pid or '')
    if not p:
        return ''
    m = str(_anfrage(p, 'GET', '/status').get('modell') or '')
    if m:
        tmp = os.path.join(ORDNER, 'model.json.neu')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'name': m, 'ts': time.time()}, f)
        os.replace(tmp, os.path.join(ORDNER, 'model.json'))
    return m


def modell_setzen(name):
    """Modell dieses Pis wechseln (Auftrag vom gekoppelten Partner). Nur Namen, die dieser Pi kennt."""
    name = str(name or '').strip()
    if not re.fullmatch(r'[\w.:/-]{2,100}', name):
        return False
    try:
        with open(os.path.join(ORDNER, 'modelle.json'), encoding='utf-8') as f:
            bekannt = [e.get('name') if isinstance(e, dict) else e for e in json.load(f).get('modelle', [])]
    except Exception:
        bekannt = []
    if bekannt and name not in bekannt:
        return False
    tmp = os.path.join(ORDNER, 'model.json.neu')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'name': name, 'ts': time.time()}, f)
    os.replace(tmp, os.path.join(ORDNER, 'model.json'))
    return True


def partner_modelle():
    """[{'name', 'aktiv'}] je gekoppeltem Partner; aktiv ist None, wenn er gerade nicht antwortet."""
    aus = []
    for p in partner_liste().values():
        try:
            m = str(_anfrage(p, 'GET', '/status', timeout=4).get('modell') or '')
        except Exception:
            m = None
        aus.append({'name': p.get('name'), 'aktiv': m})
    return aus


def partner_modell_setzen(partner, name):
    for p in partner_liste().values():
        if p.get('name') == partner:
            try:
                return bool(_anfrage(p, 'POST', '/modell', {'name': name}, timeout=8).get('ok'))
            except Exception:
                return False
    return False


# ------------------------------------------------------------------ Server
class Griff(http.server.BaseHTTPRequestHandler):
    server_version = 'PIpixTeam/1.0'

    def log_message(self, *a):
        pass

    def _senden(self, code, daten):
        roh = json.dumps(daten, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)

    def _body(self):
        n = int(self.headers.get('Content-Length') or 0)
        return self.rfile.read(min(n, 65536)) if n else b''

    def _lokal(self):
        return self.client_address[0] in ('127.0.0.1', '::1')

    def _partner_pruefen(self, body):
        pid = self.headers.get('X-Team-Id', '')
        p = partner_liste().get(pid)
        if not p:
            return None
        zeit = self.headers.get('X-Team-Zeit', '0')
        try:
            if abs(time.time() - int(zeit)) > FENSTER:
                return None
        except ValueError:
            return None
        soll = _mac(bytes.fromhex(p['key']), zeit, self.path, body)
        return p if hmac.compare_digest(soll, self.headers.get('X-Team-Mac', '')) else None

    def do_GET(self):
        self._verarbeite(b'')

    def do_POST(self):
        self._verarbeite(self._body())

    def _verarbeite(self, body):
        pfad = self.path.split('?')[0]
        try:
            if pfad == '/hallo':
                with _lock:
                    offen = _z['phase'] == 'offen' and time.time() < _z['offen_bis']
                return self._senden(200, {'id': meine_id(), 'name': mein_name(), 'offen': offen})

            if pfad.startswith('/lokal/'):
                if not self._lokal():
                    return self._senden(403, {'fehler': 'nur lokal'})
                daten = json.loads(body or b'{}')
                if pfad == '/lokal/stand':
                    return self._senden(200, stand())
                if pfad == '/lokal/oeffnen':
                    return self._senden(200, {'ok': oeffnen()})
                if pfad == '/lokal/abbrechen':
                    abbrechen()
                    return self._senden(200, {'ok': True})
                if pfad == '/lokal/suchen':
                    return self._senden(200, {'funde': suchen()})
                if pfad == '/lokal/verbinden':
                    return self._senden(200, {'sas': verbinden(daten['host'], int(daten.get('port') or PORT))})
                if pfad == '/lokal/bestaetigen':
                    return self._senden(200, {'ok': bestaetigen(bool(daten.get('ja')))})
                if pfad == '/lokal/abgleich':
                    return self._senden(200, {'ergebnis': {k: list(v) for k, v in abgleichen().items()}})
                if pfad == '/lokal/frage':
                    return self._senden(200, {'antwort': frage(daten.get('partner'), daten.get('text'), daten.get('thread'))})
                if pfad == '/lokal/gespraeche':
                    return self._senden(200, {'liste': gespraeche()})
                if pfad == '/lokal/budget':
                    return self._senden(200, {'budget': budget()})
                if pfad == '/lokal/modell_angleichen':
                    return self._senden(200, {'modell': modell_angleichen(daten.get('id'))})
                if pfad == '/lokal/post_abgleich':
                    return self._senden(200, {'neu_gelesen': list(post_abgleichen())})
                if pfad == '/lokal/trennen':
                    partner_entfernen(str(daten.get('id')))
                    return self._senden(200, {'ok': True})
                return self._senden(404, {'fehler': 'unbekannt'})

            if pfad == '/kopplung':                         # Pi A: Anfrage von Pi B
                with _lock:
                    erlaubt = _z['phase'] == 'offen' and time.time() < _z['offen_bis']
                if not erlaubt:
                    return self._senden(403, {'fehler': 'Kopplung nicht offen'})
                d = json.loads(body)
                geheim, pub = schluesselpaar()
                key = _schluessel(geheim, bytes.fromhex(d['pub']))
                with _lock:
                    _z.update(phase='vergleich', key=key, sas=_sas(key, meine_id(), d['id']),
                              partner={'id': d['id'], 'name': str(d.get('name'))[:40],
                                       'host': self.client_address[0], 'port': int(d.get('port') or PORT)},
                              ja_ich=False, ja_partner=False, meldung='',
                              offen_bis=time.time() + OFFEN_SEKUNDEN)
                return self._senden(200, {'id': meine_id(), 'name': mein_name(), 'pub': pub.hex()})

            if pfad == '/kopplung/ok':                      # Partner hat "Ja" gedrueckt
                d = json.loads(body)
                with _lock:
                    ok = (_z['phase'] == 'vergleich' and _z['key'] and d.get('id') == _z['partner'].get('id')
                          and hmac.compare_digest(
                              hmac.new(_z['key'], b'ok' + d['id'].encode(), hashlib.sha256).hexdigest(),
                              str(d.get('mac'))))
                    if ok:
                        _z['ja_partner'] = True
                _pruefe_fertig()
                return self._senden(200 if ok else 403, {'ok': bool(ok)})

            # ---- ab hier nur gekoppelte Partner
            p = self._partner_pruefen(body)
            if not p:
                return self._senden(401, {'fehler': 'nicht gekoppelt oder Signatur falsch'})
            if pfad == '/status':
                return self._senden(200, status_text())
            if pfad == '/lauf':                             # fuer die Web-Seite: was arbeitet hier gerade?
                return self._senden(200, stand_lokal())
            if pfad == '/modell':
                ok = modell_setzen(json.loads(body or b'{}').get('name'))
                return self._senden(200 if ok else 400, {'ok': ok})
            if pfad == '/bildschirm':
                b = bildschirm()
                return self._senden(200 if b else 404, {'b64': base64.b64encode(b).decode()})
            if pfad == '/post/liste':
                return self._senden(200, {'liste': post_liste()})
            if pfad == '/post/hole':
                n = self.path.split('name=')[1] if 'name=' in self.path else ''
                b = post_hole(n)
                return self._senden(200 if b else 404, {'b64': b})
            if pfad == '/post/gelesen':
                return self._senden(200, {'ok': post_als_gelesen(json.loads(body or b'{}').get('namen', []))})
            if pfad == '/meldung':
                return self._senden(200, {'ok': meldung_eingang(p, json.loads(body or b'{}'))})
            if pfad == '/schwarm':
                code, antwort = _schwarm_eingang(p, json.loads(body or b'{}'))
                return self._senden(code, antwort)
            if pfad == '/chat':
                code, antwort = _chat_eingang(p, json.loads(body or b'{}'))
                return self._senden(code, antwort)
            if pfad == '/er':
                seit = float((self.path.split('seit=')[1] if 'seit=' in self.path else '0') or 0)
                return self._senden(200, {'liste': _er_exportieren(seit)})
            if pfad == '/skills':
                return self._senden(200, {'liste': _skills_exportieren()})
            return self._senden(404, {'fehler': 'unbekannt'})
        except Exception as e:
            try:
                self._senden(500, {'fehler': str(e)[:80]})
            except Exception:
                pass


def _abgleich_schleife():
    time.sleep(30)
    while True:
        try:
            if partner_liste():
                abgleichen()
        except Exception:
            pass
        time.sleep(ABGLEICH_ALLE)


def main():
    if '--stand' in sys.argv:
        print(json.dumps(stand(), ensure_ascii=False, indent=1))
        return 0
    meine_id()
    threading.Thread(target=_abgleich_schleife, daemon=True).start()
    threading.Thread(target=_post_schleife, daemon=True).start()
    srv = http.server.ThreadingHTTPServer(('0.0.0.0', PORT), Griff)
    srv.daemon_threads = True
    _anzeige_aufraeumen()
    print('Team-Dienst: %s (%s) auf Port %d' % (mein_name(), meine_id(), PORT), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
