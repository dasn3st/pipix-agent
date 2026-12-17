#!/usr/bin/env python3
"""PIpix Web: Chat, Schwarm live und Schalter im Browser, nur im Heimnetz und nur mit Passwort.

Passwort setzen (am Pi): python3 ~/pipix/web_ui.py --passwort
Fuer das Mikrofon verlangt der Browser https: zweiter Port mit eigenem Zertifikat (Warnung einmal bestaetigen).
Die Seite schreibt nur in die Inbox (wie Display und Terminal). Befehle mit "/" nimmt sie nur aus einer kurzen Liste an.
Riskante Befehle bestaetigt man hier mit einem eigenen Knopf, der zu genau einer offenen Frage gehoert."""
import base64
import blick
import darstellung
import getpass
import hashlib
import hmac
import http.server
import ipaddress
import json
import os
import lernkurve
import projekt
import verwalten
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import abschottung                                 # noqa: E402
import unfertig                                    # noqa: E402
import terminal                                    # noqa: E402
import browser                                     # noqa: E402
import desktop                                     # noqa: E402
import surfen                                      # noqa: E402
import gespraech                                   # noqa: E402
import kanban                                      # noqa: E402
import denkbrett                                   # noqa: E402
import denkbrett_ki                                # noqa: E402
import plugins_web                                 # noqa: E402
import kalender                                    # noqa: E402
import vorlesen                                    # noqa: E402
import subagent                                    # noqa: E402
import team                                        # noqa: E402

ORDNER = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
PASSWORT = os.path.join(ORDNER, 'web.json')
PORT = int(os.environ.get('PIPIX_WEB_PORT') or 8793)
SITZUNG_TAGE = 30
DATEI_MAX = 5_000_000
TLS = {'port': 0}
DESKTOP = ['']         # welche Anmeldung den Desktop gestartet hat
SURFER = ['']          # welche Anmeldung den selbst bedienten Browser geoeffnet hat
RUNDEN = 200000
sitzungen = {}                                     # Hash der Kennung -> Ablaufzeit (ueberlebt Neustarts)
fehlversuche = {}                                  # IP -> [Zeiten]
_sperre = threading.Lock()
_partner = {'zeit': 0.0, 'stand': [], 'holt': False}


def lese(name, standard):
    try:
        with open(os.path.join(ORDNER, name), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return standard


def schreibe(name, daten):
    os.makedirs(ORDNER, exist_ok=True)
    pfad = os.path.join(ORDNER, name)
    with open(pfad + '.neu', 'w', encoding='utf-8') as f:
        json.dump(daten, f)
    os.chmod(pfad + '.neu', 0o600)
    os.replace(pfad + '.neu', pfad)


def _merke(kennung):
    return hashlib.sha256(kennung.encode()).hexdigest()


def sitzungen_laden():
    jetzt = time.time()
    sitzungen.update({k: v for k, v in lese('web-sitzungen.json', {}).items() if v > jetzt})


def _hash(passwort, salz):
    return hashlib.pbkdf2_hmac('sha256', passwort.encode(), bytes.fromhex(salz), RUNDEN).hex()


def passwort_setzen(passwort):
    salz = secrets.token_hex(16)
    schreibe('web.json', {'salz': salz, 'hash': _hash(passwort, salz), 'ts': time.time()})
    sitzungen.clear()
    schreibe('web-sitzungen.json', {})


def passwort_stimmt(passwort):
    d = lese('web.json', {})
    return bool(d.get('hash')) and hmac.compare_digest(_hash(passwort, d['salz']), d['hash'])


def zu_oft(ip):
    jetzt = time.time()
    with _sperre:
        v = fehlversuche[ip] = [t for t in fehlversuche.get(ip, []) if jetzt - t < 300]
        return len(v) >= 5


TAILSCALE = ipaddress.ip_network('100.64.0.0/10')


def adresse_erlaubt(wer, ziel):
    """Heimnetz, oder Tailscale: dann muessen beide Enden im Tailscale-Bereich liegen (verschluesselter Tunnel)."""
    a, z = ipaddress.ip_address(wer), ipaddress.ip_address(ziel)
    return a.is_private or a.is_loopback or (a in TAILSCALE and z in TAILSCALE)


def host_erlaubt(host):
    """Nur eigene Adresse oder eigener Name: schuetzt vor fremden Seiten, die auf den Pi zeigen (DNS-Rebinding)."""
    name = (host or '').rsplit(':', 1)[0].strip('[]').lower()
    try:
        a = ipaddress.ip_address(name)
        return a.is_private or a in TAILSCALE
    except ValueError:
        eigen = socket.gethostname().lower()
        # MagicDNS: nur der eigene Geraetename mit der Tailscale-Endung
        return name in ('localhost', eigen, eigen + '.local') or (name.startswith(eigen + '.') and name.endswith('.ts.net'))


def _partner_holen():
    stand = []
    for p in team.partner_liste().values():
        try:
            d = team._anfrage(p, 'GET', '/lauf', timeout=4)
            stand.append(dict(d, name=p.get('name'), da=True))
        except Exception:
            stand.append({'name': p.get('name'), 'da': False, 'agenten': []})
    _partner.update(zeit=time.time(), stand=stand, holt=False)


def pis():
    if time.time() - _partner['zeit'] > 1.5 and not _partner['holt']:
        _partner['holt'] = True
        threading.Thread(target=_partner_holen, daemon=True).start()
    return [dict(team.stand_lokal(), da=True)] + _partner['stand']


BERICHT_ENDUNGEN = ('.html', '.md')
# Berichte enthalten Text aus dem Netz. Als eigener, fremder Ursprung ("sandbox" ohne allow-same-origin)
# kommen sie weder an die Anmeldung noch an die Schnittstellen dieser Seite.
BERICHT_CSP = ("sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox; default-src 'none'; "
               "script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; "
               "base-uri 'none'; form-action 'none'; frame-ancestors 'self'")


def berichte_ordner():
    return os.path.join(ORDNER, 'berichte')


def bewertungen():
    d = lese('bewertungen.json', {})
    return d if isinstance(d, dict) else {}


def bewerte(name, sterne):
    """1 bis 5 Sterne je Ergebnis, 0 nimmt die Bewertung zurueck."""
    treffer = next((e for e in berichte() if e['name'] == name), None)
    if not treffer or type(sterne) is not int or not 0 <= sterne <= 5:
        return 'Dieses Ergebnis kann ich nicht bewerten.'
    d = bewertungen()
    if sterne:
        d[name] = {'sterne': sterne, 'ts': time.time(), 'titel': treffer['titel']}
    else:
        d.pop(name, None)
    ziel = os.path.join(ORDNER, 'bewertungen.json')
    with open(ziel + '.neu', 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(ziel + '.neu', ziel)
    return ''


def berichte():
    """Die neuesten Berichte, je Thema mit HTML- und Markdown-Fassung."""
    d, aus = berichte_ordner(), {}
    for name in os.listdir(d) if os.path.isdir(d) else []:
        stamm, endung = os.path.splitext(name)
        if endung in BERICHT_ENDUNGEN:
            e = aus.setdefault(stamm, {'name': stamm, 'ts': 0, 'html': False, 'md': False})
            e[endung[1:]] = True
            e['ts'] = max(e['ts'], os.path.getmtime(os.path.join(d, name)))
    liste = sorted(aus.values(), key=lambda e: -e['ts'])[:200]
    noten = bewertungen()
    for e in liste:
        e['sterne'] = (noten.get(e['name']) or {}).get('sterne', 0)
        titel = kurz = ''
        try:
            with open(os.path.join(d, e['name'] + '.md'), encoding='utf-8', errors='replace') as f:
                zeilen = f.read(3000).split('\n')
            titel = next((z.lstrip('# ').strip() for z in zeilen if z.startswith('#')), '')
            # Vorschau fuer die grossen Kacheln: die ersten Zeilen Fliesstext ohne Markdown-Zeichen
            text = ' '.join(z.strip() for z in zeilen if z.strip()[:1] not in ('', '#', '>', '|', '-', '*', '_', '`')
                            or z.strip().startswith('**'))
            kurz = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text).replace('*', '').replace('`', '')[:220]
        except OSError:
            pass
        e['kurz'] = kurz
        e['titel'] = titel[:90] or re.sub(r'^(auto-)?\d{8}-\d{4}-', '', e['name']).replace('-', ' ')
    # Automatik (Plan-Laeufe, Waechter) und aeltere Fassungen gehoeren nicht zwischen die Ergebnisse
    intern, gesehen, zu = set(lese('berichte_intern.json', [])), set(), lese('berichte_projekt.json', {})
    for e in liste:                                          # neueste zuerst
        e['auto'] = e['name'].startswith('auto-') or e['name'] in intern
        e['projekt'] = zu.get(e['name'], '')
        schluessel = (e['auto'], e['projekt'], e['titel'].lower())
        e['alt'] = bool(re.match(r'^(auto-)?\d{8}-', e['name'])) and schluessel in gesehen
        gesehen.add(schluessel)
    return liste


DATEI_TYPEN = {'.html': 'text/html', '.md': 'text/plain', '.txt': 'text/plain', '.csv': 'text/plain', '.png': 'image/png',
               '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp'}


def weitere_ergebnisse():
    """Alles, was sonst in Projekten entstanden ist: Mindmaps und Dateien. Erscheint von allein unter „Ergebnisse“."""
    aus = []
    for m in denkbrett.liste():
        aus.append({'name': 'mindmap-' + m['id'], 'titel': m['titel'], 'ts': m['ts'], 'projekt': m['projekt'], 'mindmap': m['id'],
                    'kurz': '%d Karten' % m['karten']})
    for e in projekt.ergebnisse():
        endung = os.path.splitext(e['pfad'])[1].lower()
        if endung != '.canvas':                 # die liegen schon als Mindmap oben
            aus.append({'name': 'datei-%s/%s' % (e['projekt'], e['pfad']), 'titel': e['pfad'], 'ts': e['ts'], 'projekt': e['projekt'],
                        'datei': e['pfad'], 'zeigen': endung in DATEI_TYPEN, 'kurz': ''})
    return [dict(e, html=False, md=False, auto=False, alt=False) for e in aus]


def offene_frage():
    """Die Rueckfrage, auf die der Agent gerade wartet, vollstaendig, oder None."""
    f = lese('bestaetigung.json', {})
    if not isinstance(f, dict) or not f.get('kennung') or time.time() - float(f.get('ts') or 0) > 900:
        return None
    return {'kennung': str(f['kennung']), 'text': str(f.get('text') or ''), 'befehl': str(f.get('befehl') or ''),
            'anzeige': bool(f.get('anzeige'))}


def bestaetigen(daten):
    f = offene_frage()
    if daten.get('wahl') not in ('ja', 'nein') or not f or not hmac.compare_digest(f['kennung'], str(daten.get('kennung') or '')):
        return 'Diese Frage ist nicht mehr offen.'
    _inbox('web', '/%s %s' % (daten['wahl'], f['kennung']))
    schreibe('bestaetigung.json', {})           # jeder Knopf gilt nur einmal
    return ''


def bericht_pfad(name):
    """Nur Dateien, die wirklich im Berichte-Ordner liegen - kein Pfad aus der Anfrage."""
    d = berichte_ordner()
    if name.endswith(BERICHT_ENDUNGEN) and os.path.isdir(d) and name in os.listdir(d):
        pfad = os.path.join(d, name)
        if os.path.dirname(os.path.realpath(pfad)) == os.path.realpath(d):
            return pfad
    return ''


def wartend():
    """Abgeschickt, aber noch nicht dran: soll sofort im Chat stehen."""
    inbox, aus = os.path.join(ORDNER, 'inbox'), []
    try:
        namen = sorted(os.listdir(inbox))
    except OSError:
        return aus
    for name in namen:
        stamm = name.split('-')[0]
        if not name.endswith('-web.txt') or name != stamm + '-web.txt' or not stamm.isdigit():
            continue
        try:
            with open(os.path.join(inbox, name), encoding='utf-8') as f:
                text = f.read().strip()
        except OSError:
            continue
        if text and not text.startswith('/'):
            aus.append({'ts': int(stamm) / 1e9, 'du': True, 'quelle': 'web', 'text': text,
                        'tags': [], 'projekt': '', 'chat': '', 'wartet': True})
    return aus


def taetigkeit(zustand, offen):
    """Die kleine Figur aus der CLI: was tut PIpix gerade? None = nichts."""
    if not zustand.get('busy'):
        return {'wort': 'kommt gleich', 'bilder': list(darstellung.GESICHTER['idle'])} if offen else None
    typ, text, ts = 'think', '', time.time()
    try:
        with open(os.path.join(ORDNER, 'activity.log'), 'rb') as f:
            f.seek(max(0, f.seek(0, 2) - 8192))
            for z in reversed(f.read().decode('utf-8', 'replace').splitlines()):
                try:
                    e = json.loads(z)
                    if e.get('typ') != 'cloud':
                        typ, text, ts = str(e.get('typ')), str(e.get('text') or ''), float(e.get('ts', 0))
                        break
                except (ValueError, AttributeError):
                    pass
    except OSError:
        pass
    art = darstellung.taetigkeit(typ, text, '', time.time() - ts)
    stimmungen, wort = darstellung.TAETIGKEIT[art]
    return {'wort': wort, 'bilder': [b for s in stimmungen for b in darstellung.GESICHTER[s]]}


def stand():
    zustand = lese('state.json', {})
    frage = offene_frage()
    wo, chat = projekt.wahl('web'), projekt.chatwahl('web')
    offen = wartend()
    return {'tun': taetigkeit(zustand, offen), 'planen': bool(projekt.planen_seit('web')), 'fest': projekt.fest('web'), 'projekt': wo, 'frisch': projekt.frisch(chat),
            'beschreibung': projekt.kurzbeschreibung(wo) if wo else '',
            'abschnitte': projekt.abschnitte(wo) if wo else None,
            'eingang': [[n.get('ts', 0), n.get('projekt', ''), n.get('chat', '')] for n in gespraech.letzte(400)
                        if n.get('rolle') == 'pipix'], 'chat': chat, 'baum': projekt.baum(), 'nachrichten': [{'ts': n.get('ts'), 'du': n.get('rolle') == 'du', 'quelle': n.get('quelle'), 'text': n.get('text'), 'tags': n.get('tags') or [], 'projekt': n.get('projekt', ''), 'chat': n.get('chat', '')}
                            for n in [n for n in gespraech.letzte(400)
                                      if (n.get('projekt', '') == wo and n.get('chat', '') == chat) or (not wo and n.get('aus') == chat)][-(150 if wo else 40):]] + offen,
            'arbeitet': bool(zustand.get('busy')), 'gerade': str(zustand.get('text') or '')[:200],
            'bestaetigung': bool(frage), 'frage': frage, 'blick': blick.wunsch(),
            'pis': pis(),
            'schalter': {'subagenten': subagent.ist_an(), 'stufe': subagent.stufe(),
                         'team': bool(lese('team_auto.json', {}).get('an', True))},
            'stufen': list(subagent.STUFEN)}


OHNE_TAG_MARKE = 'Normalerweise darf ich das nicht bearbeiten'     # wie in bot.py: die Antwort auf eine Nachricht ohne #
# Harmlose Befehle fuer den Web-Chat (Neustart, Ausschalten, WLAN usw. bleiben draussen)
WEB_BEFEHLE = ('/plan', '/hashtag', '/planen', '/projekte', '/projekt', '/neu', '/kompakt', '/stopp', '/status', '/merke', '/suche', '/termine',
               '/skills', '/memos', '/puls', '/tagpflege')


def nachricht(text):
    text = str(text or '').strip()[:12000]
    while text.lower().startswith('[voice]'):
        text = text[7:].strip()
    if not text:
        return 'Leere Nachricht.'
    if text.startswith('/') and text.split()[0].lower() not in WEB_BEFEHLE:
        return 'Diesen Befehl gibt es hier nicht, dafür Telegram oder Terminal.'
    inbox = os.path.join(ORDNER, 'inbox')
    os.makedirs(inbox, exist_ok=True)
    pfad = os.path.join(inbox, '%d-web' % time.time_ns())
    with open(pfad + '.neu', 'w', encoding='utf-8') as f:
        f.write(text)
    os.replace(pfad + '.neu', pfad + '.txt')
    return ''


def _inbox(endung, inhalt):
    inbox = os.path.join(ORDNER, 'inbox')
    os.makedirs(inbox, exist_ok=True)
    pfad = os.path.join(inbox, '%d-%s' % (time.time_ns(), endung))
    with open(pfad + '.neu', 'w', encoding='utf-8') as f:
        f.write(inhalt)
    os.replace(pfad + '.neu', pfad + '.txt')


def _roh(daten):
    try:
        roh = base64.b64decode(str(daten.get('daten') or ''), validate=True)
    except Exception:
        return b''
    return roh if len(roh) <= DATEI_MAX else b''


def anhang(daten):
    """Datei aus dem Browser: ablegen wie eine Telegram-Datei, der Bot liest sie."""
    roh = _roh(daten)
    if not roh:
        return 'Datei leer oder groesser als 5 MB.'
    name = re.sub(r'[^\w.\- ]', '_', os.path.basename(str(daten.get('name') or 'datei'))).lstrip('.')[-80:] or 'datei'
    ordner = os.path.join(ORDNER, 'eingang')
    os.makedirs(ordner, mode=0o700, exist_ok=True)
    ziel = os.path.join(ordner, time.strftime('%Y%m%d-%H%M%S-') + name)
    with open(ziel, 'wb') as f:
        f.write(roh)
    os.chmod(ziel, 0o600)
    _inbox('webdatei', json.dumps({'pfad': ziel, 'name': name, 'frage': str(daten.get('text') or '')[:2000]}))
    return ''


def abschreiben(daten):
    """Sprachaufnahme zu Text (Deepgram). Der Text landet im Eingabefeld, nicht direkt beim Agenten."""
    typ, roh = str(daten.get('typ') or ''), _roh(daten)
    if not roh or not re.fullmatch(r'audio/[\w.+-]+(;\s*codecs=[\w.,+-]+)?', typ):
        return ''
    import voice
    with tempfile.NamedTemporaryFile(suffix='.audio') as f:
        f.write(roh)
        f.flush()
        return voice.transkribiere_deepgram(f.name, typ)


# ---------------------------------------------------------------- Maschinenraum
# Diese Dienste darf der Browser nie anfassen: ohne sie ist der Pi oder diese Seite weg
NIE_STOPPEN = ('ssh', 'NetworkManager', 'pipix-web', 'pipix-telegram')


def _befehl(*teile):
    try:
        return subprocess.run(list(teile), capture_output=True, text=True, timeout=8).stdout.strip()
    except Exception:
        return ''


def _sicher(f, sonst):
    try:
        return f()
    except Exception:
        return sonst


def _system():
    zeilen = [('Name', socket.gethostname())]
    ips = [i for i in _befehl('hostname', '-I').split() if not i.startswith('10.55.0.')]
    zeilen.append(('Adresse', ips[0] if ips else '-'))
    for z in _befehl('nmcli', '-t', '-f', 'IN-USE,SIGNAL,SSID', 'device', 'wifi', 'list', '--rescan', 'no').split('\n'):
        if z.startswith('*:'):
            _, signal, ssid = z.split(':', 2)
            zeilen.append(('WLAN', '%s (%s %%)' % (ssid.replace('\\:', ':'), signal)))
    for name, f in (
            ('Temperatur', lambda: '%.1f °C' % (int(open('/sys/class/thermal/thermal_zone0/temp').read()) / 1000)),
            ('CPU-Last', lambda: '%.2f' % os.getloadavg()[0]),
            ('RAM frei', lambda: '%d %%' % (lambda m: int(m['MemAvailable'].split()[0]) * 100 / int(m['MemTotal'].split()[0]))(
                dict(z.split(':', 1) for z in open('/proc/meminfo')))),
            ('Karte frei', lambda: '%.1f GB' % (shutil.disk_usage('/').free / 1e9)),
            ('Laufzeit', lambda: (lambda u: '%d h %d min' % (u // 3600, u % 3600 // 60))(
                int(float(open('/proc/uptime').read().split()[0]))))):
        wert = _sicher(f, '')
        if wert:
            zeilen.append((name, wert))
    return zeilen


def _dienste():
    import ort
    return [{'name': d, 'an': _befehl('systemctl', 'is-active', d) == 'active', 'fest': d in NIE_STOPPEN}
            for d in ort.dienste()]


def _modelle():
    liste = [e.get('name') if isinstance(e, dict) else e
             for e in lese('modelle.json', {}).get('modelle', []) if not (isinstance(e, dict) and e.get('retired'))]
    aktiv = str(lese('model.json', {}).get('name') or '')
    return {'aktiv': aktiv, 'liste': [m for m in liste if m]}


def _zeit(ts):
    return _sicher(lambda: time.strftime('%d.%m. %H:%M', time.localtime(float(ts))), '')


def _skills():
    import sqlite3
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(ORDNER, 'gedaechtnis.db'), uri=True, timeout=3)
    try:
        return [{'name': n, 'was': (b or '')[:200]} for n, b in c.execute('SELECT name, beschreibung FROM skills ORDER BY name')]
    finally:
        c.close()


# feste Adressen: ein Schluessel geht nur dorthin, wo er hingehoert
ANBIETER = {
    'openrouter': ('OpenRouter', 'https://openrouter.ai/api/v1/chat/completions'),
    'openai': ('OpenAI', 'https://api.openai.com/v1/chat/completions'),
    'anthropic': ('Anthropic', 'https://api.anthropic.com/v1/chat/completions'),
    'gemini': ('Google Gemini', 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'),
    'groq': ('Groq', 'https://api.groq.com/openai/v1/chat/completions'),
    'deepseek': ('DeepSeek', 'https://api.deepseek.com/chat/completions'),
    'mistral': ('Mistral', 'https://api.mistral.ai/v1/chat/completions'),
    'eigener': ('Eigener Server (OpenAI-Format)', ''),
}


def _anbieter_liste():
    import anbieter
    return [{'name': a.get('name'), 'wo': urllib.parse.urlparse(a.get('url') or anbieter.OLLAMA_URL).hostname,
             'modell': a.get('modell') or '', 'schluessel': bool(anbieter._schluessel(a)), 'aktiv': a.get('aktiv', True),
             'fest': a.get('key_aus') == 'ollama_key', 'nur_gewaehlt': bool(a.get('nur_gewaehlt'))}
            for a in anbieter.kette(nur_aktive=False)]


def _adresse_ok(url):
    """https ueberall; unverschluesselt nur zu einem Rechner im eigenen Netz (LM Studio, llama.cpp)."""
    u = urllib.parse.urlparse(url)
    if u.scheme == 'https' and u.hostname:
        return True
    try:
        return u.scheme == 'http' and ipaddress.ip_address(u.hostname or '').is_private
    except ValueError:
        return False


def anbieter_tun(daten):
    import anbieter
    was, cfg = daten.get('was'), anbieter.lade()
    if was == 'entfernen':
        name = daten.get('name')
        rest = [a for a in cfg['kette'] if not (a.get('name') == name and a.get('key_aus') != 'ollama_key')]
        if len(rest) == len(cfg['kette']):
            return 'Diesen Eintrag entferne ich nicht.'
        cfg['kette'] = rest
    elif was == 'neu':
        art = str(daten.get('art') or '')
        if art not in ANBIETER:
            return 'Unbekannter Anbieter.'
        url = ANBIETER[art][1] or str(daten.get('url') or '').strip()
        modell, key = str(daten.get('modell') or '').strip(), str(daten.get('key') or '').strip()
        if not _adresse_ok(url):
            return 'Die Adresse muss mit https:// beginnen (im eigenen Netz auch http://).'
        if not re.fullmatch(r'[\w.:/-]{2,100}', modell):
            return 'Bitte den Modellnamen angeben, so wie der Anbieter ihn nennt.'
        if (not key and art != 'eigener') or not re.fullmatch(r'[\x21-\x7e]{0,300}', key):
            return 'Der Schluessel fehlt oder enthaelt Leerzeichen.'
        eintrag = {'name': art, 'format': 'openai', 'url': url, 'modell': modell}
        if key:
            eintrag['key'] = key
        try:                                            # erst ausprobieren, dann speichern
            anbieter._einmal(eintrag, {'model': modell, 'stream': False,
                                       'messages': [{'role': 'user', 'content': 'Antworte nur mit: ok'}]}, 40)
        except Exception as e:
            fehler = str(e)[:120]
            return 'Test fehlgeschlagen, nichts gespeichert: %s' % (fehler.replace(key, '***') if key else fehler)
        andere = [a for a in cfg['kette'] if a.get('name') != art]
        cfg['kette'] = [eintrag] + andere if daten.get('haupt') else andere + [eintrag]
    else:
        return 'Unbekannte Aktion.'
    anbieter.speichere(cfg)
    abschottung.notiere('anbieter', '%s: %s %s' % (was, daten.get('art') or daten.get('name'), daten.get('modell') or ''), 0)
    return ''


def _befunde():
    import findings
    return {'zahl': findings.diffs_zaehlen(),
            'liste': [{'wo': '%s:%s' % (z[0], z[1]), 'was': ' '.join(str(x) for x in z[3:5] if x), 'schwere': z[5]}
                      for z in findings.befunde(limit=30)]}


def _netze():
    """Nur gespeicherte WLANs: verbinden geht ohne Passwort-Eingabe."""
    aktiv = _befehl('nmcli', '-t', '-f', 'NAME', 'connection', 'show', '--active').split('\n')
    return [{'name': n.replace('\\:', ':'), 'aktiv': n in aktiv}
            for n, t in (z.rsplit(':', 1) for z in _befehl('nmcli', '-t', '-f', 'NAME,TYPE', 'connection', 'show').split('\n') if ':' in z)
            if t == '802-11-wireless']


def _vpn():
    import vpn
    return {'aktiv': bool(vpn._ist_oben()),
            'datei': any(n.endswith('.conf') for n in _sicher(lambda: os.listdir(os.path.join(ORDNER, 'vpn')), []))}


def _geraet():
    import ort
    return {'spitzname': ort.spitzname(), 'farbe': ort.avatar_farbe()}


def board_tun(daten):
    was, kennung = daten.get('was'), str(daten.get('id') or '')
    if was == 'neu':
        karte = kanban.neu(daten.get('text'))
        if not karte:
            return 'Bitte einen Auftrag schreiben (Befehle mit / gehen hier nicht).'
        if daten.get('los'):
            kanban.starte(karte['id'])
        return ''
    if was == 'text':
        text = str(daten.get('text') or '').strip()[:2000]
        k = next((k for k in kanban.lesen() if k['id'] == kennung), None)
        if not text or text.startswith('/') or not k:
            return 'Bitte Text schreiben (Befehle mit / gehen hier nicht).'
        felder = {'text': text, 'ergebnis': ''}
        tag = projekt.aus_tag(text) if k.get('post') else None
        if tag:
            felder.update(projekt=tag[0], chat=tag[1])
        return '' if kanban.merke(kennung, **felder) else 'Laeuft gerade, warte kurz.'
    if was in ('start', 'projekt'):
        k = next((k for k in kanban.lesen() if k['id'] == kennung), None)
        if was == 'projekt':
            name = str(daten.get('projekt') or '')
            if daten.get('neu'):
                if projekt.starten(name).startswith('Fehler'):
                    return 'Diesen Namen kann ich nicht anlegen.'
            if name and not projekt.finde(name):
                return 'Dieses Projekt gibt es nicht.'
            if not kanban.merke(kennung, projekt=projekt.finde(name), chat='', ergebnis=''):
                return 'Laeuft schon oder gibt es nicht mehr.'
        elif k and k.get('post') and 'projekt' not in k:
            return 'Waehl zuerst auf der Karte ein Projekt aus.'
        return '' if kanban.starte(kennung) else 'Laeuft schon oder gibt es nicht mehr.'
    if was == 'spalte' and daten.get('spalte') in ('offen', 'fertig'):     # nach 'arbeit' nur ueber Start
        return '' if kanban.setze(kennung, daten['spalte']) else 'Gibt es nicht mehr.'
    if was == 'weg':
        return '' if kanban.loesche(kennung) else 'Gibt es nicht mehr.'
    return 'Unbekannte Aktion.'


def _kalender():
    liste, fehler = kalender.termine(30)
    return {'termine': [{'id': t['id'], 'wann': kalender.wann(t), 'titel': t['titel'], 'quelle': t['quelle']} for t in liste[:30]],
            'quellen': [{'name': q['name'], 'wo': urllib.parse.urlparse(q['url']).hostname} for q in kalender.quellen()],
            'fehler': fehler}


def kalender_tun(daten):
    was = daten.get('was')
    if was == 'neu':
        t, fehler = kalender.eintragen(daten.get('titel'), daten.get('datum'), daten.get('uhrzeit') or None,
                                       erinnern_min=daten.get('erinnern'))
        return fehler
    if was == 'weg':
        return '' if kalender.loeschen(str(daten.get('id') or '')) else 'Diesen Termin gibt es nicht.'
    if was == 'abo':
        return kalender.abonnieren(daten.get('name'), daten.get('url'))
    if was == 'abo_weg':
        return '' if kalender.abbestellen(daten.get('name')) else 'Diesen Kalender gibt es nicht.'
    return 'Unbekannte Aktion.'


def browser_stand():
    """None, wenn PIpix nicht im Browser ist; kurz nach dem Ende noch mit 'offen': False."""
    d = lese('browser_stand.json', {})
    alter = time.time() - float(d.get('ts') or 0)
    offen = bool(d.get('offen')) and alter < 30
    if not offen and not (alter < 180 and os.path.exists(os.path.join(ORDNER, 'browser.jpg'))):
        return None
    return {'offen': offen, 'host': str(d.get('host') or '')[:80]}


def browser_bild():
    """Das letzte Bild aus dem Browser des Agenten; sagt ihm nebenbei, dass jemand zuschaut."""
    with open(os.path.join(ORDNER, 'browser_schauen.json'), 'w', encoding='utf-8') as f:
        f.write('{}')
    try:
        with open(os.path.join(ORDNER, 'browser.jpg'), 'rb') as f:
            return f.read()
    except OSError:
        return b''


def display_bild(partner=''):
    """Bildschirm dieses Pi oder des gekoppelten Partners als PNG, b'' wenn nicht zu haben."""
    return team.partner_bildschirm(partner) if partner else team.bildschirm()


def maschine():
    def wecker_():
        import wecker
        return [{'was': str(w.get('text') or w.get('art') or ''), 'wann': _zeit(w.get('faellig'))}
                for w in sorted(wecker.lesen(), key=lambda w: float(w.get('faellig', 0))) if w.get('aktiv')]

    def plaene_():
        import plan
        return [{'was': str(p.get('text') or '')[:200], 'wann': _zeit(p.get('naechste'))}
                for p in plan.lesen() if p.get('aktiv')]

    def memos_():
        import memos
        return [{'wann': m['zeit'], 'was': m['text'][:500]} for m in memos.memos()]

    def kontext_():
        import kontext
        return kontext.beschreibung()

    return {'system': _system(), 'dienste': _sicher(_dienste, []), 'modell': _modelle(),
            'ich': _sicher(team.mein_name, 'PIpix'), 'partner_modelle': _sicher(team.partner_modelle, []),
            'telegram': bool(lese('telegram_mode.json', {}).get('enabled', True)),
            'kontext': _sicher(kontext_, ''), 'wecker': _sicher(wecker_, []), 'plaene': _sicher(plaene_, []),
            'memos': _sicher(memos_, []), 'skills': _sicher(_skills, []),
            'abschottung': _sicher(lambda: abschottung.eingeschaltet() and abschottung.bereit(), False),
            'anbieter': _sicher(_anbieter_liste, []), 'arten': {k: v[0] for k, v in ANBIETER.items()},
            'update': _sicher(_update, {}), 'vorlesen': vorlesen.an(),
            'kalender': _sicher(_kalender, {'termine': [], 'quellen': [], 'fehler': []}),
            'befunde': _sicher(_befunde, {'zahl': {}, 'liste': []}), 'netze': _sicher(_netze, []),
            'vpn': _sicher(_vpn, {'aktiv': False, 'datei': False}), 'geraet': _sicher(_geraet, {}),
            'partner': _sicher(lambda: [p.get('name') for p in team.partner_liste().values()], []),
            'befehle': [{'wann': _zeit(b.get('ts')), 'zone': b.get('zone'), 'was': b.get('befehl'), 'code': b.get('code')}
                        for b in abschottung.letzte(40)]}


def terminal_ziele():
    """Erster Eintrag ist dieser Pi (lokale Shell), danach die gekoppelten Partner (ssh)."""
    return [team.mein_name()] + [p.get('name') for p in team.partner_liste().values()]


def terminal_befehl(ziel, rechner=''):
    """Die Shell zum Ziel, None bei unbekanntem Ziel. Nie etwas aus der Anfrage in den Befehl uebernehmen."""
    if not ziel:
        return [os.environ.get('SHELL') or '/bin/bash', '-l']
    if ziel == 'ssh':                                      # der eigene Rechner, z. B. der Mac
        if re.fullmatch(r'[A-Za-z_][\w.-]{0,31}@[A-Za-z0-9][A-Za-z0-9.:-]{0,80}', rechner):
            return ['ssh', rechner]                        # keine Optionen moeglich: beginnt nie mit "-"
        return None
    for p in team.partner_liste().values():
        if p.get('name') == ziel:
            wohin = str(team.adresse(p))
            if re.fullmatch(r'[0-9A-Za-z.:-]+', wohin) and not wohin.startswith('-'):
                return ['ssh', '%s@%s' % (getpass.getuser(), wohin)]   # das Passwort dort tippt der Mensch selbst
    return None


def terminal_tun(daten, wem, ip=''):
    """(Statuscode, Antwort). Anmeldung, https und Passwort prueft der Aufrufer."""
    was, kennung = daten.get('was'), daten.get('id')
    if was == 'ziele':
        return 200, {'ziele': terminal_ziele(), 'du': ip}
    if was == 'start':
        befehl = terminal_befehl(str(daten.get('ziel') or '')[:40], str(daten.get('rechner') or '').strip()[:120])
        if not befehl:
            return 400, {'fehler': 'Bitte als benutzer@adresse angeben.' if daten.get('ziel') == 'ssh' else 'Diesen Pi kenne ich nicht.'}
        neu = terminal.start(wem, befehl, daten.get('spalten') or 80, daten.get('zeilen') or 24)
        if not neu:
            return 429, {'fehler': 'Es sind schon %d Terminals offen.' % terminal.HOECHSTENS}
        abschottung.notiere('terminal', 'geoeffnet: %s' % (daten.get('ziel') or 'dieser Pi'), 0)
        return 200, {'id': neu}
    if was == 'lesen':
        r = terminal.lesen(kennung, wem, max(0, int(daten.get('ab') or 0)))
        return (200, r) if r else (404, {'fehler': 'Kein Terminal.'})
    if was == 'tippen':
        return (200, {'ok': True}) if terminal.tippen(kennung, wem, daten.get('daten')) else (404, {'fehler': 'Kein Terminal.'})
    if was == 'groesse':
        terminal.groesse(kennung, wem, daten.get('spalten'), daten.get('zeilen'))
        return 200, {'ok': True}
    if was == 'ende':
        terminal.ende(kennung, wem)
        return 200, {'ok': True}
    return 400, {'fehler': 'unbekannt'}


def surfen_tun(daten):
    """(Statuscode, Antwort) fuer den selbst bedienten Browser. Anmeldung, https, Passwort prueft der Aufrufer."""
    was = daten.get('was')
    if was == 'stand':
        return 200, {'agent': browser.agent_darf()}
    if was == 'agent':
        browser.agent_darf_setzen(daten.get('an') is True)
        abschottung.notiere('browser', 'PIpix darf Anmeldungen nutzen: %s' % ('ja' if daten.get('an') is True else 'nein'), 0)
        return 200, {'agent': browser.agent_darf()}
    try:
        return 200, surfen.tun(daten)
    except (browser.BrowserFehler, OSError) as e:
        return 409, {'fehler': str(e)[:200]}
    except (ValueError, TypeError, KeyError):
        return 400, {'fehler': 'Das hat nicht geklappt.'}


def update_tun(aktion):
    """Pruefen und Sichern laufen hier; Einspielen als eigener Dienst, weil es diese Seite neu startet."""
    import update
    if aktion == 'update_pruefen':
        update.main(['--pruefen'])
    elif aktion == 'sicherung':
        update.main(['--sichern'])
    else:
        if lese('update.json', {}).get('laeuft') and time.time() - lese('update.json', {}).get('ts', 0) < 300:
            return 'Ein Update laeuft schon.'
        befehl = ['sudo', '-n', 'systemd-run', '--quiet', '--collect', '--unit=pipix-update',
                  '--uid=%d' % os.getuid(), '--setenv=HOME=%s' % os.path.expanduser('~'),
                  sys.executable, os.path.join(HIER, 'update.py')] + (['--zurueck'] if aktion == 'update_zurueck' else [])
        lauf = subprocess.run(befehl, capture_output=True, text=True, timeout=30)
        if lauf.returncode:
            return 'Konnte nicht starten: %s' % lauf.stderr.strip()[:120]
    return ''


def _update():
    import update
    return {'version': str(update.version().get('commit') or '')[:7], 'meldung': lese('update.json', {}).get('meldung', ''),
            'laeuft': bool(lese('update.json', {}).get('laeuft'))}


def tun(daten):
    """Knoepfe des Maschinenraums. Nur diese festen Aktionen, nie ein Befehl aus der Anfrage."""
    aktion, wert = daten.get('aktion'), daten.get('wert')
    if aktion in ('fertigstellen', 'verwerfen'):
        eintrag = unfertig.finde(str(wert))
        if not eintrag:
            return 'Den Auftrag gibt es nicht mehr.'
        if aktion == 'fertigstellen':
            _inbox('knopf-web', unfertig.WEITER + eintrag['text'])
        else:
            unfertig.loesche(eintrag['id'])
        return ''
    if aktion in ('update_pruefen', 'update', 'update_zurueck', 'sicherung'):
        return update_tun(aktion)
    if aktion == 'vorlesen':
        vorlesen.setze(bool(wert))
    elif aktion == 'telegram':
        schreibe('telegram_mode.json', {'enabled': bool(wert), 'ts': time.time()})
    elif aktion == 'modell' and daten.get('pi') and wert in _modelle()['liste']:
        if not team.partner_modell_setzen(str(daten['pi'])[:40], wert):
            return 'Der zweite Pi hat den Wechsel nicht angenommen (erreichbar? gleicher Stand?).'
    elif aktion == 'modell' and wert in _modelle()['liste']:
        schreibe('model.json', {'name': wert, 'ts': time.time()})
    elif aktion == 'kontext':
        import kontext
        kontext.fordere_reset()
    elif aktion == 'bericht':
        _inbox('knopf-web', 'Erstelle den Netzwerk-Bericht mit python3 %s --bericht und fasse die wichtigsten Risiken '
                      'in zwei bis drei Saetzen zusammen.' % os.path.join(HIER, 'findings.py'))
    elif aktion == 'dienst':
        erlaubt = {d['name']: d for d in _dienste()}
        name = daten.get('name')
        if name not in erlaubt or (name in NIE_STOPPEN and not wert):
            return 'Diesen Dienst schalte ich von hier nicht.'
        r = subprocess.run(['sudo', '-n', 'systemctl', 'start' if wert else 'stop', name], capture_output=True, timeout=30)
        if r.returncode:
            return 'Hat nicht geklappt.'
    elif aktion == 'spitzname':
        import ort
        ort.spitzname_setzen(re.sub(r'[\x00-\x1f]', '', str(wert or '')))
    elif aktion == 'farbe':
        import ort
        if not (wert is None or (isinstance(wert, int) and 0 <= wert < 360)):
            return 'Ungueltige Farbe.'
        ort.avatar_farbe_setzen(wert)
        subprocess.run(['sudo', '-n', 'systemctl', 'restart', 'pipix-display'], capture_output=True, timeout=30)
    elif aktion == 'wlan':
        if wert not in [n['name'] for n in _netze()]:
            return 'Dieses WLAN ist nicht gespeichert.'
        subprocess.Popen(['sudo', '-n', 'nmcli', '--wait', '20', 'connection', 'up', 'id', wert])
    elif aktion == 'vpn':
        import vpn
        if not wert:
            vpn.runter()
        else:
            ordner = os.path.join(ORDNER, 'vpn')
            dateien = sorted(n for n in _sicher(lambda: os.listdir(ordner), []) if n.endswith('.conf'))
            if not dateien:
                return 'Keine VPN-Datei in ~/.config/pipix/vpn/.'
            gut, meldung = vpn.hoch(os.path.join(ordner, dateien[0]))
            if not gut:
                return meldung[:120]
    elif aktion in ('neustart', 'aus'):
        subprocess.Popen(['sudo', '-n', 'systemctl', 'reboot' if aktion == 'neustart' else 'poweroff'])
    else:
        return 'Unbekannte Aktion.'
    return ''


def schalten(daten):
    if 'subagenten' in daten:
        subagent.setze(bool(daten['subagenten']))
    if 'stufe' in daten and daten['stufe'] in subagent.STUFEN:
        subagent.stufe_setzen(daten['stufe'])
    if 'team' in daten:
        schreibe('team_auto.json', {'an': bool(daten['team'])})


# PIPIX-UNIVERSUM-1.0
"""Lesefunktion für PIpix. Wird direkt in web_ui.py eingefügt."""
def universum_daten(ordner, anfrage):
    import collections
    import datetime
    import itertools
    import json
    import math
    import re
    import sqlite3
    from pathlib import Path

    basis = Path(ordner).resolve()
    art = str(anfrage.get('art') or '')
    wortfolge = str(anfrage.get('suche') or '')[:96].casefold().split()
    try:
        seite = min(100000, max(0, int(anfrage.get('seite', 0))))
    except (ValueError, TypeError, OverflowError):
        seite = 0
    limit = 96 if art else 24
    start = seite * limit
    ergebnis, hinweise = [], []
    weiter = False
    privat = re.compile(
        r'(?i)(?:\b(?:passwor[dt]|passphrase|api[ _-]?key|secret|zugangsdaten|'
        r'access[ _-]?token|bearer|private[ _-]?key|pin[ -]?code)\b|'
        r'\b(?:sk-[a-zA-Z0-9_-]{16,}|gh[pousr]_[a-zA-Z0-9]{20,}|[0-9]{7,}:[\w-]{25,}))')

    def lokal(p):
        return p.is_file() and not p.is_symlink() and basis in p.resolve().parents

    def ausgabe(typ, ts, s, zusatz=''):
        txt = ' '.join(str(s or '').split())
        if not txt or privat.search(txt) or not all(w in txt.casefold() for w in wortfolge):
            return None
        try:
            zeit = float(ts or 0)
            if not math.isfinite(zeit) or abs(zeit) > 8640000000000:
                zeit = 0
        except (ValueError, OverflowError, TypeError):
            zeit = 0
        return dict(kind=typ, ts=zeit, title=txt[:72] + ('…' if len(txt) > 72 else ''),
                    text=(zusatz + txt[:600] + (' …' if len(txt) > 600 else '')))

    def wissen():
        p = basis / 'gedaechtnis.db'
        if not lokal(p):
            return
        db = sqlite3.connect(p.as_uri() + '?mode=ro', uri=True, timeout=.45)
        try:
            db.execute('PRAGMA query_only=ON')
            # Nach der Einfügereihenfolge lesen, ohne die FTS-Tabelle zu sortieren.
            for ts, txt, quelle in db.execute('SELECT zeit, inhalt, quelle FROM notizen ORDER BY rowid DESC'):
                if str(quelle).casefold() not in ('system-seed', 'system', 'intern', 'secret'):
                    yield ausgabe('wissen', ts, txt)
        finally:
            db.close()

    def fragen():
        p = basis / 'gespraech.jsonl'
        if not lokal(p):
            return
        # PIpix bewahrt höchstens 400 Beiträge für die aktive Unterhaltung auf.
        with p.open('rb') as f:
            if p.stat().st_size > 3200000:
                f.seek(-3200000, 2)
                f.readline()
            letzte = collections.deque(f, maxlen=400)
        for zeile in reversed(letzte):
            try:
                n = json.loads(zeile)
            except (ValueError, UnicodeError):
                continue
            if isinstance(n, dict) and n.get('rolle') == 'du':
                txt = str(n.get('text') or '').strip()
                if not txt.startswith(('/', 'Datei:', 'Foto geschickt')):
                    yield ausgabe('fragen', n.get('ts'), '#%s %s' % (n['projekt'], txt) if n.get('projekt') else txt)

    def aufgaben():
        p = basis / 'kanban.json'
        if not lokal(p):
            return
        if p.stat().st_size > 3200000:
            raise ValueError('Board zu groß')
        status = {'offen': 'Offen', 'arbeit': 'In Arbeit', 'fertig': 'Fertig'}
        karten = json.loads(p.read_text(encoding='utf-8'))
        for k in sorted((e for e in karten if isinstance(e, dict)),
                        key=lambda e: float(e.get('ts') or 0), reverse=True):
            yield ausgabe('aufgaben', k.get('ts'), k.get('text'), status.get(k.get('spalte'), 'Board') + ' · ')

    def memos():
        d = basis / 'transkripte'
        if not d.is_dir() or d.is_symlink():
            return
        kopf = re.compile(r'^## (\d{2}:\d{2}:\d{2}) \(\d+s Audio\)\s*$', re.M)
        for p in sorted(d.glob('????-??-??.md'), reverse=True):
            if not lokal(p) or not re.fullmatch(r'\d{4}-\d\d-\d\d', p.stem):
                continue
            if p.stat().st_size > 2000000:
                hinweise.append('Große Memodatei übersprungen')
                continue
            teile = kopf.split(p.read_text(encoding='utf-8', errors='replace'))
            for i in range(len(teile)-2, 0, -2):
                try:
                    ts = datetime.datetime.fromisoformat(p.stem + 'T' + teile[i]).timestamp()
                except ValueError:
                    continue
                yield ausgabe('memos', ts, teile[i+1])

    for typ, fn, name in [('wissen', wissen, 'Wissen'), ('fragen', fragen, 'Fragen'),
                          ('aufgaben', aufgaben, 'Aufgaben'), ('memos', memos, 'Memos')]:
        if art and typ != art:
            continue
        daten = fn()
        try:
            gruppe = list(itertools.islice(filter(None, daten), start, start + limit + 1))
            weiter |= len(gruppe) > limit
            ergebnis.extend(gruppe[:limit])
        except (OSError, sqlite3.Error, ValueError, TypeError, OverflowError):
            hinweise.append(name + ' nicht verfügbar')
        finally:
            daten.close()
    return {'rows': ergebnis, 'more': weiter, 'warn': '. '.join(dict.fromkeys(hinweise))}


class Anfrage(http.server.BaseHTTPRequestHandler):
    server_version = 'PIpix'
    sys_version = ''
    timeout = 20

    def log_message(self, *a):
        pass

    def _raus(self, code, inhalt, typ='application/json', cookie=None, csp=None, laden=''):
        roh = inhalt if isinstance(inhalt, bytes) else json.dumps(inhalt, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', typ + '; charset=utf-8')
        self.send_header('Content-Length', str(len(roh)))
        self.send_header('Cache-Control', 'no-store')
        if not csp:
            self.send_header('X-Frame-Options', 'DENY')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', csp or "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-src 'self'; base-uri 'none'; form-action 'self'")
        if laden:
            self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + urllib.parse.quote(laden))
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()
        self.wfile.write(roh)

    def _darf(self):
        return (adresse_erlaubt(self.client_address[0], self.connection.getsockname()[0])
                and host_erlaubt(self.headers.get('Host')))

    def _angemeldet(self):
        m = re.search(r'(?:^|;\s*)pipix=([0-9a-f]{64})', self.headers.get('Cookie') or '')
        return bool(m) and sitzungen.get(_merke(m.group(1)), 0) > time.time()

    def _kennung(self):
        m = re.search(r'(?:^|;\s*)pipix=([0-9a-f]{64})', self.headers.get('Cookie') or '')
        return _merke(m.group(1)) if m else ''

    def _verschluesselt(self):
        ip = ipaddress.ip_address(self.client_address[0])
        return isinstance(self.connection, ssl.SSLSocket) or ip in TAILSCALE or ip.is_loopback

    def _desktop_ws(self):
        """Der WebSocket zum Desktop: nur die Anmeldung, die ihn gestartet hat, verschluesselt und von der eigenen Seite."""
        herkunft = self.headers.get('Origin') or ''
        schluessel = self.headers.get('Sec-WebSocket-Key') or ''
        if not (self._angemeldet() and self._verschluesselt() and DESKTOP[0] == self._kennung() and schluessel
                and herkunft.split('://', 1)[-1] == self.headers.get('Host') and desktop.laeuft()):
            return self._raus(403, {'fehler': 'abgelehnt'})
        antwort = ('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                   'Sec-WebSocket-Accept: %s\r\n' % desktop.annahme(schluessel))
        if 'binary' in (self.headers.get('Sec-WebSocket-Protocol') or ''):
            antwort += 'Sec-WebSocket-Protocol: binary\r\n'
        self.close_connection = True
        self.connection.sendall((antwort + '\r\n').encode())
        desktop.bruecke(self.connection)

    def do_GET(self):
        if not self._darf():
            return self._raus(403, {'fehler': 'nur im Heimnetz'})
        pfad = self.path.split('?')[0]
        if pfad == '/':
            with open(os.path.join(HIER, 'web_ui.html'), 'rb') as f:
                return self._raus(200, f.read(), 'text/html')
        if pfad in ('/laptop-zugang.sh', '/rechner-helfer.py'):   # nichts Geheimes: der Rechner holt sie mit curl, ohne Anmeldung
            with open(os.path.join(HIER, 'laptop-zugang.sh' if pfad.endswith('.sh') else 'rechner_helfer.py'), 'rb') as f:
                return self._raus(200, f.read(), 'text/plain; charset=utf-8')
        if pfad == '/stand':
            if not self._angemeldet():
                return self._raus(401, {'eingerichtet': bool(lese('web.json', {}).get('hash'))})
            return self._raus(200, dict(stand(), tls=TLS['port'], browser=browser_stand()))
        if pfad == '/display':
            if not self._angemeldet():
                return self._raus(401, {'fehler': 'bitte anmelden'})
            frage = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            bild = display_bild(frage.get('pi', [''])[0][:40])
            return self._raus(200, bild, 'image/png') if bild else self._raus(503, {'fehler': 'kein Bildschirm'})
        if pfad == '/browserbild':
            if not self._angemeldet():
                return self._raus(401, {'fehler': 'bitte anmelden'})
            bild = browser_bild()
            return self._raus(200, bild, 'image/jpeg') if bild else self._raus(503, {'fehler': 'noch kein Bild'})
        if pfad == '/terminal':
            if not self._angemeldet():
                return self._raus(401, {'fehler': 'bitte anmelden'})
            with open(os.path.join(HIER, 'terminal.html'), 'rb') as f:
                return self._raus(200, f.read(), 'text/html', csp="default-src 'none'; script-src 'unsafe-inline'; "
                                  "style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
                                  "frame-ancestors 'self'")
        if pfad == '/desktop':
            if not self._angemeldet():
                return self._raus(401, {'fehler': 'bitte anmelden'})
            with open(os.path.join(HIER, 'desktop.html'), 'rb') as f:
                return self._raus(200, f.read(), 'text/html', csp="default-src 'none'; script-src 'self' 'unsafe-inline'; "
                                  "style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; "
                                  "form-action 'none'; frame-ancestors 'self'")
        if pfad.startswith('/desktop/novnc/'):
            if not self._angemeldet():
                return self._raus(401, {'fehler': 'bitte anmelden'})
            wurzel = os.path.realpath(desktop.NOVNC)
            ziel = os.path.realpath(os.path.join(wurzel, pfad[len('/desktop/novnc/'):]))
            if ziel.endswith('.js') and ziel.startswith((wurzel + '/core/', wurzel + '/vendor/')) and os.path.isfile(ziel):
                with open(ziel, 'rb') as f:
                    return self._raus(200, f.read(), 'text/javascript')
        if pfad == '/desktop/ws':
            return self._desktop_ws()
        if pfad == '/board':
            if not self._angemeldet():
                return self._raus(401, {'fehler': 'bitte anmelden'})
            return self._raus(200, {'karten': kanban.lesen()})
        if pfad == '/denkbrett' or pfad.startswith('/denkbrett/'):
            if not self._angemeldet():
                return self._raus(401, {'fehler': 'bitte anmelden'})
            frage = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            try:
                if pfad == '/denkbrett':
                    with open(os.path.join(HIER, 'denkbrett.html'), 'rb') as f:
                        return self._raus(200, f.read(), 'text/html', csp="default-src 'none'; script-src 'unsafe-inline'; "
                                          "style-src 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; "
                                          "base-uri 'none'; form-action 'none'; frame-ancestors 'self'")
                if pfad == '/denkbrett/liste':
                    return self._raus(200, {'liste': denkbrett.liste(), 'projekte': projekt.liste()})
                if pfad == '/denkbrett/modelle':
                    katalog = lese('modelle.json', {})
                    modelle = denkbrett_ki.modelle(katalog)
                    ausgewaehlt = denkbrett_ki._auswahl(lese('canvas-ki.json', {}), katalog) if modelle else None
                    return self._raus(200, {'modelle': modelle, 'ausgewaehlt': ausgewaehlt})
                if pfad == '/denkbrett/datei':
                    return self._raus(200, denkbrett.laden(frage.get('id', [''])[0]))
                if pfad == '/denkbrett/export':
                    with denkbrett.exportieren(frage.get('id', [''])[0]) as f:
                        self.send_response(200)
                        self.send_header('Content-Type', 'application/zip')
                        self.send_header('Content-Length', str(os.fstat(f.fileno()).st_size))
                        self.send_header('Content-Disposition', 'attachment; filename="Mindmap.zip"')
                        self.send_header('X-Content-Type-Options', 'nosniff')
                        self.send_header('Cache-Control', 'no-store')
                        self.end_headers()
                        shutil.copyfileobj(f, self.wfile, 65536)
                    return
                if pfad == '/denkbrett/bild':
                    p = denkbrett.bild_pfad(frage.get('file', [''])[0])
                    if p:
                        with open(p, 'rb') as f:
                            return self._raus(200, f.read(), {'.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}[os.path.splitext(p)[1]])
                return self._raus(404, {'fehler': 'nicht gefunden'})
            except denkbrett.Denkfehler as e:
                return self._raus(e.code, {'fehler': str(e)})
            except (OSError, ValueError, TypeError):
                return self._raus(400, {'fehler': 'Die Mindmap konnte nicht gelesen werden.'})
        if pfad == '/maschine':
            if not self._angemeldet():
                return self._raus(401, {'fehler': 'bitte anmelden'})
            return self._raus(200, maschine())
        if pfad in ('/lernkurve', '/lernkurve/daten'):
            if not self._angemeldet():
                return self._raus(401, {'fehler': 'bitte anmelden'})
            if pfad == '/lernkurve/daten':
                return self._raus(200, lernkurve.daten())
            with open(os.path.join(HIER, 'lernkurve.html'), 'rb') as f:
                return self._raus(200, f.read(), 'text/html', csp="default-src 'none'; script-src 'unsafe-inline'; "
                                  "style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
                                  "frame-ancestors 'self'")
        if pfad == '/projektdatei':
            if not self._angemeldet():
                return self._raus(401, {'fehler': 'bitte anmelden'})
            frage = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            rel = frage.get('f', [''])[0]
            datei, typ = projekt.ergebnis_pfad(frage.get('p', [''])[0], rel), DATEI_TYPEN.get(os.path.splitext(rel)[1].lower())
            if datei and os.path.getsize(datei) <= 30_000_000:
                with open(datei, 'rb') as f:
                    return self._raus(200, f.read(), typ or 'application/octet-stream', csp=BERICHT_CSP,
                                      laden='' if typ else os.path.basename(rel))
        if pfad == '/plugins':
            if not self._angemeldet():
                return self._raus(401, {'fehler': 'bitte anmelden'})
            return self._raus(200, {'katalog': plugins_web.katalog()})
        if pfad.startswith('/plugin-icon/'):
            name = pfad[len('/plugin-icon/'):]
            if not re.fullmatch(r'[a-z0-9-]{1,32}', name):
                return self._raus(404, {'fehler': 'nicht gefunden'})
            datei = os.path.join(HIER, 'icons', 'plugins', name + '.svg')
            if os.path.isfile(datei):
                with open(datei, 'rb') as f:
                    return self._raus(200, f.read(), 'image/svg+xml')
        if pfad in ('/berichte', '/projekte') or pfad.startswith('/bericht/'):
            if not self._angemeldet():
                return self._raus(401, {'fehler': 'bitte anmelden'})
            if pfad == '/projekte':
                if not self._angemeldet():
                    return self._raus(401, {'fehler': 'bitte anmelden'})
                return self._raus(200, {'projekte': projekt.uebersicht()})
            if pfad == '/berichte':
                return self._raus(200, {'liste': berichte() + weitere_ergebnisse(), 'unfertig': unfertig.liste()})
            datei = bericht_pfad(urllib.parse.unquote(pfad[len('/bericht/'):]))
            if datei:
                with open(datei, 'rb') as f:
                    roh = f.read()
                return self._raus(200, roh, 'text/html' if datei.endswith('.html') else 'text/plain', csp=BERICHT_CSP)
        self._raus(404, {'fehler': 'unbekannt'})

    def do_POST(self):
        # JSON + eigene Herkunft: ein Formular auf einer fremden Seite kommt so nicht durch
        herkunft = self.headers.get('Origin')
        if not self._darf() or (herkunft and herkunft.split('://', 1)[-1] != self.headers.get('Host')) \
                or not (self.headers.get('Content-Type') or '').startswith('application/json'):
            return self._raus(403, {'fehler': 'abgelehnt'})
        gross = self.path in ('/datei', '/sprache', '/denkbrett', '/denkbrett/bild', '/blick')
        if gross and not self._angemeldet():               # erst pruefen, dann die grossen Daten lesen
            self.close_connection = True
            return self._raus(401, {'fehler': 'bitte anmelden'})
        try:
            laenge = int(self.headers.get('Content-Length') or 0)
            grenze = denkbrett.MAX_JSON if self.path == '/denkbrett' else DATEI_MAX * 4 // 3 + 20000 if gross else 20000
            if not 0 < laenge <= grenze:
                return self._raus(413, {'fehler': 'zu gross'})
            daten = json.loads(self.rfile.read(laenge))
            assert isinstance(daten, dict)
        except Exception:
            return self._raus(400, {'fehler': 'kein gueltiges JSON'})
        ip = self.client_address[0]
        if self.path == '/anmelden':
            if zu_oft(ip):
                return self._raus(429, {'fehler': 'Zu viele Versuche. In 5 Minuten nochmal.'})
            if not passwort_stimmt(str(daten.get('passwort') or '')):
                fehlversuche.setdefault(ip, []).append(time.time())
                return self._raus(401, {'fehler': 'Falsches Passwort.'})
            kennung = secrets.token_hex(32)
            sitzungen[_merke(kennung)] = time.time() + SITZUNG_TAGE * 86400
            schreibe('web-sitzungen.json', sitzungen)
            return self._raus(200, {'ok': True}, cookie='pipix=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=%d'
                              % (kennung, SITZUNG_TAGE * 86400))
        if not self._angemeldet():
            return self._raus(401, {'fehler': 'bitte anmelden'})
        if self.path == '/denkbrett/satz':
            try:
                return self._raus(200, {'canvas': denkbrett.satz(daten.get('text'))})
            except denkbrett.Denkfehler as e:
                return self._raus(e.code, {'fehler': str(e)})
        if self.path == '/denkbrett/modell':
            try:
                ausgewaehlt = denkbrett_ki._auswahl(daten, lese('modelle.json', {}))
                schreibe('canvas-ki.json', {'anbieter': ausgewaehlt['anbieter'], 'modell': ausgewaehlt['modell']})
                return self._raus(200, {'ausgewaehlt': ausgewaehlt})
            except denkbrett.Denkfehler as e:
                return self._raus(e.code, {'fehler': str(e)})
        if self.path == '/denkbrett/ki':
            try:
                return self._raus(200, denkbrett_ki.entwurf(daten.get('text'), daten, lese('modelle.json', {})))
            except denkbrett.Denkfehler as e:
                return self._raus(e.code, {'fehler': str(e)})
            except (TypeError, ValueError, OSError):
                return self._raus(502, {'fehler': 'Die KI-Mindmap konnte nicht gelesen werden. Bitte erneut versuchen.'})
        if self.path in ('/denkbrett', '/denkbrett/bild'):
            try:
                erg = denkbrett.bild_speichern(daten) if self.path.endswith('/bild') else denkbrett.speichern(daten)
                return self._raus(200, erg)
            except denkbrett.Denkfehler as e:
                return self._raus(e.code, {'fehler': str(e)})
            except (OSError, ValueError, TypeError):
                return self._raus(400, {'fehler': 'Nicht gespeichert. Bitte deinen Entwurf exportieren und erneut versuchen.'})
        if self.path == '/universum':
            if not self._verschluesselt():
                return self._raus(403, {'fehler': 'HTTPS erforderlich'})
            return self._raus(200, universum_daten(ORDNER, daten))
        if self.path == '/verwalten':        # Menue links: umbenennen, beschreiben, loeschen
            was, z, neu = daten.get('was'), str(daten.get('ziel') or ''), str(daten.get('neu') or '')
            if was == 'lesen':
                md = verwalten.beschreibung(z)
                return self._raus(200, {'text': md}) if md is not None else self._raus(400, {'fehler': 'Gibt es nicht.'})
            vtun = {'umbenennen': lambda: verwalten.umbenennen(z, neu), 'loeschen': lambda: verwalten.loeschen(z),
                   'speichern': lambda: verwalten.beschreibung_schreiben(z, neu),
                   'chat_umbenennen': lambda: verwalten.chat_aendern(z, titel=neu),
                   'chat_loeschen': lambda: verwalten.chat_aendern(z, weg=True)}.get(was)
            meldung = vtun() if vtun else 'Fehler: unbekannt.'
            return self._raus(400 if meldung.startswith('Fehler') else 200,
                              {'fehler': meldung} if meldung.startswith('Fehler') else {'ok': meldung})
        if self.path in ('/nachsortieren', '/bearbeiten'):
            try:
                ts = float(daten.get('ts'))
            except (TypeError, ValueError):
                return self._raus(400, {'fehler': 'Welche Nachricht?'})
            if self.path == '/bearbeiten':
                meldung = verwalten.nachricht_bearbeiten(ts, daten.get('text'))
            else:
                meldung = verwalten.nachricht_verschieben(ts, str(daten.get('projekt') or 'Allgemein'))
                # Unbeantwortet geblieben (nur der Hinweis)? Dann jetzt wirklich an den Agenten geben.
                offen = []
                def holen(l):
                    for i, e in enumerate(l[:-1]):
                        if abs(e.get('ts', 0) - ts) < 1e-4 and str(l[i + 1].get('text', '')).startswith('Ohne Hashtag')\
                                or abs(e.get('ts', 0) - ts) < 1e-4 and OHNE_TAG_MARKE in str(l[i + 1].get('text', '')):
                            offen.append(e.get('text', ''))
                            del l[i:i + 2]
                            return
                if not meldung.startswith('Fehler'):
                    verwalten._verlauf_aendern(holen)
                if offen:
                    nachricht('#%s %s' % (str(daten.get('projekt') or 'Allgemein').lstrip('#'), offen[0]))
            schlecht = meldung.startswith('Fehler')
            return self._raus(400 if schlecht else 200, {'fehler': meldung} if schlecht else {'ok': meldung})
        if self.path == '/projektbeschreibung':
            ok = projekt.abschnitte_setzen(str(daten.get('name') or ''), daten.get('ziel') or '', daten.get('regeln') or '')
            return self._raus(200 if ok else 400, {'ok': True} if ok else {'fehler': 'Dieses Projekt gibt es nicht.'})
        if self.path == '/tag-neu':          # nur anlegen, nichts umschalten
            name = str(daten.get('name') or '')
            if projekt.starten(name).startswith('Fehler'):
                return self._raus(400, {'fehler': 'Diesen Namen kann ich nicht anlegen.'})
            return self._raus(200, {'name': projekt.finde(projekt.sauber(name))})
        if self.path == '/bewerten':
            fehler = bewerte(str(daten.get('name')), daten.get('sterne'))
            return self._raus(400 if fehler else 200, {'fehler': fehler} if fehler else {'ok': True})
        if self.path == '/nachricht':
            fehler = nachricht(daten.get('text'))
            return self._raus(400 if fehler else 200, {'fehler': fehler} if fehler else {'ok': True})
        if self.path == '/bestaetigen':
            fehler = bestaetigen(daten)
            return self._raus(409 if fehler else 200, {'fehler': fehler} if fehler else {'ok': True})
        if self.path == '/blick':
            fehler = blick.annehmen(str(daten.get('id')), daten.get('bild')) if daten.get('id') else blick.melden(daten.get('an') is True)
            return self._raus(400 if fehler else 200, {'fehler': fehler} if fehler else {'ok': True})
        if self.path == '/datei':
            fehler = anhang(daten)
            return self._raus(400 if fehler else 200, {'fehler': fehler} if fehler else {'ok': True})
        if self.path == '/sprache':
            text = abschreiben(daten)
            return self._raus(200 if text else 400, {'text': text} if text else {'fehler': 'Nichts verstanden.'})
        if self.path == '/board':
            fehler = board_tun(daten)
            return self._raus(400 if fehler else 200, {'fehler': fehler} if fehler else {'ok': True})
        # Schluessel und geheime Adressen nie im Klartext uebers WLAN
        verschluesselt = isinstance(self.connection, ssl.SSLSocket) or ipaddress.ip_address(ip) in TAILSCALE \
            or ipaddress.ip_address(ip).is_loopback
        if self.path == '/terminal':
            if not verschluesselt:
                return self._raus(400, {'fehler': 'Das Terminal geht nur ueber die https-Adresse.'})
            if daten.get('was') == 'start':               # eine offene Sitzung allein reicht nicht
                if zu_oft(ip):
                    return self._raus(429, {'fehler': 'Zu viele Versuche. In 5 Minuten nochmal.'})
                if not passwort_stimmt(str(daten.get('passwort') or '')):
                    fehlversuche.setdefault(ip, []).append(time.time())
                    return self._raus(403, {'fehler': 'Falsches Passwort.'})
            return self._raus(*terminal_tun(daten, self._kennung(), ip))
        if self.path == '/desktop':
            if not verschluesselt:
                return self._raus(400, {'fehler': 'Der Desktop geht nur ueber die https-Adresse.'})
            if daten.get('was') == 'stop':
                desktop.stoppen()
                return self._raus(200, {'ok': True})
            if daten.get('was') != 'start':
                return self._raus(400, {'fehler': 'unbekannt'})
            if zu_oft(ip):
                return self._raus(429, {'fehler': 'Zu viele Versuche. In 5 Minuten nochmal.'})
            if not passwort_stimmt(str(daten.get('passwort') or '')):
                fehlversuche.setdefault(ip, []).append(time.time())
                return self._raus(403, {'fehler': 'Falsches Passwort.'})
            try:
                vnc = desktop.starten(daten.get('breite') or 1280, daten.get('hoehe') or 720)
            except (desktop.DesktopFehler, OSError, ValueError, TypeError, subprocess.SubprocessError) as e:
                return self._raus(409, {'fehler': str(e)[:200]})
            DESKTOP[0] = self._kennung()
            abschottung.notiere('desktop', 'Desktop im Browser gestartet', 0)
            return self._raus(200, {'vnc': vnc})
        if self.path == '/surfen':
            if not verschluesselt:
                return self._raus(400, {'fehler': 'Der Browser geht nur ueber die https-Adresse.'})
            # oeffnen, Schalter und Loeschen verlangen das Passwort erneut; die offene Sitzung haengt an der Anmeldung
            if daten.get('was') in ('auf', 'agent', 'loeschen'):
                if zu_oft(ip):
                    return self._raus(429, {'fehler': 'Zu viele Versuche. In 5 Minuten nochmal.'})
                if not passwort_stimmt(str(daten.get('passwort') or '')):
                    fehlversuche.setdefault(ip, []).append(time.time())
                    return self._raus(403, {'fehler': 'Falsches Passwort.'})
                if daten.get('was') == 'auf':
                    SURFER[0] = self._kennung()
            elif daten.get('was') != 'stand' and SURFER[0] != self._kennung():
                return self._raus(403, {'fehler': 'Bitte den Browser erst oeffnen.'})
            return self._raus(*surfen_tun(daten))
        if self.path == '/kalender':
            if daten.get('url') and not verschluesselt:
                return self._raus(400, {'fehler': 'Die Abo-Adresse bitte nur ueber die https-Seite eingeben.'})
            fehler = kalender_tun(daten)
            return self._raus(400 if fehler else 200, {'fehler': fehler} if fehler else {'ok': True})
        if self.path == '/anbieter':
            if daten.get('key') and not verschluesselt:
                return self._raus(400, {'fehler': 'Schluessel nur ueber die https-Adresse eingeben.'})
            fehler = anbieter_tun(daten)
            return self._raus(400 if fehler else 200, {'fehler': fehler} if fehler else {'ok': True})
        if self.path == '/projekt':
            name = str(daten.get('name') or '')
            if daten.get('neu') and projekt.sauber(name):
                projekt.starten(name)
                name = projekt.finde(name)
            titel = str(daten.get('titel') or '')[:60]
            chat = ((projekt.chat_anlegen(name, titel) or projekt.neuer_chat(name)) if daten.get('neuer_chat')
                    else str(daten.get('chat') or ''))
            projekt.waehle('web', name, chat)
            return self._raus(200, {'ok': True, 'projekt': projekt.wahl('web'), 'chat': projekt.chatwahl('web')})
        if self.path == '/tun':
            fehler = tun(daten)
            return self._raus(400 if fehler else 200, {'fehler': fehler} if fehler else {'ok': True})
        if self.path == '/schalter':
            schalten(daten)
            return self._raus(200, {'ok': True})
        if self.path == '/stopp':
            schreibe('abort.json', {'ts': time.time()})
            return self._raus(200, {'ok': True})
        self._raus(404, {'fehler': 'unbekannt'})


def server(port=PORT, adresse='0.0.0.0'):
    return http.server.ThreadingHTTPServer((adresse, port), Anfrage)


def tls_server(port, adresse='0.0.0.0'):
    """Derselbe Server ueber https. Zertifikat und Schluessel entstehen einmal auf dem Geraet."""
    zert, schluessel = os.path.join(ORDNER, 'web-tls.crt'), os.path.join(ORDNER, 'web-tls.key')
    if not (os.path.exists(zert) and os.path.exists(schluessel)):
        os.makedirs(ORDNER, exist_ok=True)
        alt = os.umask(0o077)
        try:
            subprocess.run(['openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1',
                            '-nodes', '-days', '1825', '-subj', '/CN=pipix.local', '-keyout', schluessel,
                            '-out', zert], check=True, capture_output=True, timeout=120)
        finally:
            os.umask(alt)
    kontext = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    kontext.load_cert_chain(zert, schluessel)

    class Sicher(http.server.ThreadingHTTPServer):
        def get_request(self):
            sock, wer = self.socket.accept()
            sock.settimeout(20)
            # Handschlag erst im Anfrage-Faden: ein haengender Client blockiert die anderen nicht
            return kontext.wrap_socket(sock, server_side=True, do_handshake_on_connect=False), wer

        def handle_error(self, request, client_address):
            pass                                        # abgelehnte Zertifikate sind kein Fehler

    return Sicher((adresse, port), Anfrage)


if __name__ == '__main__':
    sitzungen_laden()
    if '--passwort' in sys.argv:
        a = getpass.getpass('Neues Passwort fuer PIpix Web (mindestens 8 Zeichen): ')
        if len(a) < 8 or a != getpass.getpass('Nochmal: '):
            sys.exit('Zu kurz oder nicht gleich. Nichts geaendert.')
        passwort_setzen(a)
        print('Gespeichert. Seite: http://<Adresse-des-Pi>:%d' % PORT)
        sys.exit(0)
    try:
        sicher = tls_server(PORT + 1)
        threading.Thread(target=sicher.serve_forever, daemon=True).start()
        TLS['port'] = PORT + 1
    except Exception as e:
        print('https nicht verfuegbar:', type(e).__name__, e, flush=True)
    threading.Thread(target=terminal.waechter, daemon=True).start()
    threading.Thread(target=desktop.waechter, daemon=True).start()
    print('PIpix Web auf Port %d, https auf %d' % (PORT, TLS['port']), flush=True)
    server().serve_forever()
