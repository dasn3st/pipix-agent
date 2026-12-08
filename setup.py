#!/usr/bin/env python3
"""setup.py — Ersteinrichtung von PIpix ueber das Handy.

Der Bildschirm des Pi ist zu klein fuer Schluessel. Also zeigt er einen QR-Code,
das Handy oeffnet eine Seite im Heimnetz, dort werden die Angaben eingetragen.

Zwei Stufen, damit auch ein Pi ohne Echo und ohne Mikrofon nutzbar ist:

  Stufe 1 (Pflicht)  Telegram-Token, Chat-ID, LLM-Schluessel, Modellname
                     -> der Agent ist ueber Telegram voll benutzbar
  Stufe 2 (optional) Deepgram-Schluessel, Echo-Adresse
                     -> zusaetzlich Sprache ueber Mikrofon oder Echo Dot

Sicherheit: nur Adressen aus dem eigenen Netz, Einmal-Token mit 15 Minuten Frist,
drei Fehlversuche, Server beendet sich nach dem Speichern. Schluessel werden nie
zurueckgezeigt, nur als "gesetzt" gemeldet.

Aufruf:
  python3 setup.py            Server starten (Adresse und Token werden angezeigt)
  python3 setup.py --status    Ist die Konfiguration vollstaendig?
  python3 setup.py --url       Nur die Adresse fuer den QR-Code ausgeben
"""
import http.server
import json
import os
import secrets
import sys
import time
import urllib.parse
import urllib.request

CONF = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
PORT = int(os.environ.get('PIPIX_SETUP_PORT') or 8787)
FRIST = 15 * 60
VERSUCHE_MAX = 3
GEHEIM = os.path.join(CONF, 'geheim.json')
ZUSTAND = os.path.join(CONF, 'setup.json')

T = {
    'de': dict(
        titel='PIpix einrichten', untertitel='Sprachagent auf deinem Raspberry Pi',
        schritt1='Stufe 1 — Telegram (Pflicht)',
        schritt1_hilfe='Ohne diese Angaben kann der Agent nicht denken und nicht antworten.',
        schritt2='Stufe 2 — Sprache (optional)',
        schritt2_hilfe='Nur nötig, wenn du mit ihm sprechen willst. Später nachtragbar.',
        token='Telegram-Token', chat='Chat-ID', llm='LLM-Schlüssel', modell='Modellname',
        dg='Deepgram-Schlüssel', echo='Echo-Adresse',
        token_h='von @BotFather, sieht so aus: 123456789:AA...',
        chat_h='wird beim Prüfen automatisch gefüllt',
        llm_h='von ollama.com',
        modell_h='z. B. deepseek-v4.1-flash:1017',
        dg_h='Spracheingabe und Echo-Stimme',
        echo_h='z. B. 192.168.1.50 — leer lassen ohne Echo',
        pruefen='Prüfen', speichern='Speichern und starten',
        fehlt='Bitte ausfüllen: ',
        falsch='Der Telegram-Token wurde nicht erkannt. Bitte prüfen.',
        ok_tg='Token gültig — Bot heißt %s',
        ok_llm='Schlüssel gültig — %d Modelle verfügbar',
        gespeichert='Gespeichert', gespeichert_text='PIpix startet jetzt. Du kannst dieses Fenster schließen.',
        weiter='Weiter mit Telegram: schreib deinem Bot eine Nachricht.',
        abgelaufen='Diese Seite ist abgelaufen. Starte die Einrichtung am Gerät neu.',
        verboten='Nur aus dem eigenen Netz erreichbar.',
        versuche='Zu viele Fehlversuche. Starte die Einrichtung am Gerät neu.'
    ),
    'en': dict(
        titel='Set up PIpix', untertitel='Voice agent on your Raspberry Pi',
        schritt1='Step 1 — Telegram (required)',
        schritt1_hilfe='Without this the agent cannot think or answer.',
        schritt2='Step 2 — Voice (optional)',
        schritt2_hilfe='Only needed if you want to talk to it. Can be added later.',
        token='Telegram token', chat='Chat ID', llm='LLM key', modell='Model name',
        dg='Deepgram key', echo='Echo address',
        token_h='from @BotFather, looks like 123456789:AA...',
        chat_h='filled in automatically by "Check"',
        llm_h='from ollama.com',
        modell_h='e.g. deepseek-v4.1-flash:1017',
        dg_h='speech input and Echo voice',
        echo_h='e.g. 192.168.1.50 — leave empty without an Echo',
        pruefen='Check', speichern='Save and start',
        fehlt='Please fill in: ',
        falsch='The Telegram token was not recognised. Please check.',
        ok_tg='Token valid — bot is called %s',
        ok_llm='Key valid — %d models available',
        gespeichert='Saved', gespeichert_text='PIpix is starting. You can close this window.',
        weiter='Next: send your bot a message on Telegram.',
        abgelaufen='This page has expired. Restart setup on the device.',
        verboten='Reachable from the local network only.',
        versuche='Too many attempts. Restart setup on the device.'
    )
}


# ------------------------------------------------------------------ Hilfen
def lade(name, vorgabe=None):
    try:
        with open(os.path.join(CONF, name)) as f:
            return json.load(f)
    except Exception:
        return {} if vorgabe is None else vorgabe


def schreibe(name, inhalt, rechte=0o600):
    os.makedirs(CONF, exist_ok=True)
    pfad = os.path.join(CONF, name)
    tmp = pfad + '.neu'
    with open(tmp, 'w') as f:
        if isinstance(inhalt, (dict, list)):
            json.dump(inhalt, f, ensure_ascii=False, indent=1)
        else:
            f.write(str(inhalt))
    os.chmod(tmp, rechte)
    os.replace(tmp, pfad)


def vollstaendig():
    """Fehlt etwas, das fuer Stufe 1 noetig ist?"""
    g = lade('geheim.json')
    fehlt = [k for k in ('telegram_token', 'chat_id', 'ollama_key') if not g.get(k)]
    if not lade('model.json').get('name'):
        fehlt.append('model')
    return fehlt


def eigene_ip():
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return '127.0.0.1'


def zustand_neu():
    token = secrets.token_urlsafe(16)
    schreibe('setup.json', {'token': token, 'bis': time.time() + FRIST, 'versuche': 0})
    return token, eigene_ip() + ':%d' % PORT


def zustand_lesen():
    z = lade('setup.json')
    if not z.get('token') or time.time() > float(z.get('bis', 0)):
        return None
    return z


def zustand_verbrauchen():
    z = lade('setup.json')
    z['versuche'] = int(z.get('versuche', 0)) + 1
    schreibe('setup.json', z)


def privat(adresse):
    import ipaddress
    try:
        ip = ipaddress.ip_address(adresse)
        return ip.is_private or ip.is_loopback
    except Exception:
        return False


# ------------------------------------------------------------- Pruefungen
def telegram_pruefen(token):
    """getMe und die letzten Nachrichten lesen — liefert Name und Chat-IDs."""
    name, chats = '', []
    try:
        with urllib.request.urlopen('https://api.telegram.org/bot%s/getMe' % token,
                                    timeout=15) as a:
            daten = json.load(a)
        if not daten.get('ok'):
            return None, chats
        name = daten['result'].get('username') or daten['result'].get('first_name') or ''
    except Exception:
        return None, chats
    try:
        with urllib.request.urlopen('https://api.telegram.org/bot%s/getUpdates' % token,
                                    timeout=15) as a:
            daten = json.load(a)
        for u in daten.get('result', []):
            for schluessel in ('message', 'edited_message', 'channel_post'):
                c = (u.get(schluessel) or {}).get('chat') or {}
                if c.get('id') and c['id'] not in chats:
                    chats.append(c['id'])
    except Exception:
        pass
    return name, chats


def llm_pruefen(key):
    try:
        req = urllib.request.Request('https://ollama.com/v1/models',
                                     headers={'Authorization': 'Bearer ' + key})
        with urllib.request.urlopen(req, timeout=20) as a:
            daten = json.load(a)
        return len(daten.get('data') or [])
    except Exception:
        return -1


# ------------------------------------------------------------------ Seiten
def html(inhalt, sprache='de'):
    return ('''<!doctype html><html lang="%s"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PIpix</title><style>
:root{color-scheme:dark}
body{margin:0;padding:20px;background:#0d1014;color:#e8edf3;
     font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
.karte{max-width:520px;margin:0 auto}
h1{font-size:22px;margin:0 0 4px}
p.unter{margin:0 0 22px;color:#8a97a6;font-size:14px}
h2{font-size:14px;text-transform:uppercase;letter-spacing:.08em;color:#ffc94d;
   margin:26px 0 2px}
p.hilfe{margin:0 0 12px;color:#8a97a6;font-size:13px}
label{display:block;font-size:13px;color:#b9c4d0;margin:14px 0 5px}
input{width:100%%;box-sizing:border-box;padding:12px;border-radius:10px;
      border:1px solid #2a323c;background:#151a20;color:#e8edf3;font-size:15px}
input:focus{outline:none;border-color:#3fd07a}
.knopf{display:inline-block;margin-top:22px;padding:14px 22px;border:0;border-radius:12px;
       background:#3fd07a;color:#06120a;font-size:16px;font-weight:700;width:100%%}
.knopf.zweit{margin-top:10px;background:#1f2a35;color:#e8edf3;font-weight:500}
.meldung{margin-top:16px;padding:12px;border-radius:10px;font-size:14px;
         background:#151a20;border:1px solid #2a323c}
.gut{color:#3fd07a}.schlecht{color:#ff6b78}
.fuss{margin-top:26px;font-size:12px;color:#6b7885}
a{color:#7ec8ff}
</style></head><body><div class="karte">%s</div></body></html>''' % (sprache, inhalt))


def seite_formular(sprache, token, meldung=''):
    t = T[sprache]
    g = lade('geheim.json')
    m = lade('model.json').get('name') or ''
    dg = os.path.exists(os.path.join(CONF, 'deepgram.key'))
    echo = lade('echo.json').get('host') or ''
    q = 's/%s' % token
    anderes = 'en' if sprache == 'de' else 'de'
    return html('''
<h1>%s</h1><p class="unter">%s · <a href="/%s?lang=%s">%s</a></p>
<form method="post" action="/%s?lang=%s">
  <h2>%s</h2><p class="hilfe">%s</p>
  <label>%s</label><input name="telegram_token" value="" placeholder="%s" autocomplete="off">
  <label>%s</label><input name="chat_id" value="%s" placeholder="%s" inputmode="numeric">
  <label>%s</label><input name="llm_key" value="" placeholder="%s" autocomplete="off">
  <label>%s</label><input name="modell" value="%s" placeholder="%s" autocomplete="off">
  <button class="knopf zweit" name="aktion" value="telegram">%s</button>
  <h2>%s</h2><p class="hilfe">%s</p>
  <label>%s</label><input name="deepgram_key" value="" placeholder="%s" autocomplete="off">
  <label>%s</label><input name="echo_host" value="%s" placeholder="%s">
  <button class="knopf" name="aktion" value="speichern">%s</button>
</form>
%s
<p class="fuss">PIpix · %s</p>''' % (
        t['titel'], t['untertitel'], q, anderes, 'English' if sprache == 'de' else 'Deutsch',
        q, sprache,
        t['schritt1'], t['schritt1_hilfe'],
        t['token'], t['token_h'],
        t['chat'], g.get('chat_id') or '', t['chat_h'],
        t['llm'], t['llm_h'],
        t['modell'], m, t['modell_h'],
        t['pruefen'],
        t['schritt2'], t['schritt2_hilfe'],
        t['dg'], t['dg_h'],
        t['echo'], echo, t['echo_h'],
        t['speichern'],
        ('<div class="meldung %s">%s</div>' % meldung) if meldung else '',
        'Stufe 1 nötig, Stufe 2 freiwillig' if sprache == 'de'
        else 'Step 1 required, step 2 optional'), sprache)


def seite_fertig(sprache):
    t = T[sprache]
    return html('<h1 class="gut">%s</h1><p class="unter">%s</p><p class="meldung">%s</p>'
                % (t['gespeichert'], t['gespeichert_text'], t['weiter']), sprache)


def seite_fehler(text, sprache):
    return html('<h1 class="schlecht">%s</h1>' % text, sprache)


# ------------------------------------------------------------------ Server
class Griff(http.server.BaseHTTPRequestHandler):
    server_version = 'PIpixSetup/1.0'

    def log_message(self, *a):
        pass

    def _senden(self, code, inhalt, typ='text/html; charset=utf-8'):
        roh = inhalt.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', typ)
        self.send_header('Content-Length', str(len(roh)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            self.wfile.write(roh)
        except Exception:
            pass

    def _sprache(self, pfad):
        q = urllib.parse.urlparse(pfad).query
        wahl = urllib.parse.parse_qs(q).get('lang', ['de'])[0]
        return wahl if wahl in T else 'de'

    def do_GET(self):
        sprache = self._sprache(self.path)
        if not privat(self.client_address[0]):
            return self._senden(403, seite_fehler(T[sprache]['verboten'], sprache))
        z = zustand_lesen()
        if not z:
            return self._senden(410, seite_fehler(T[sprache]['abgelaufen'], sprache))
        pfad = urllib.parse.urlparse(self.path).path.strip('/')
        if pfad == 'status':
            return self._senden(200, json.dumps({'fehlt': vollstaendig()}), 'application/json')
        if pfad != 's/%s' % z['token']:
            return self._senden(404, seite_fehler('404', sprache))
        self._senden(200, seite_formular(sprache, z['token']))

    def do_POST(self):
        sprache = self._sprache(self.path)
        if not privat(self.client_address[0]):
            return self._senden(403, seite_fehler(T[sprache]['verboten'], sprache))
        z = zustand_lesen()
        if not z or int(z.get('versuche', 0)) >= VERSUCHE_MAX:
            return self._senden(410, seite_fehler(T[sprache]['versuche'], sprache))
        pfad = urllib.parse.urlparse(self.path).path.strip('/')
        if pfad != 's/%s' % z['token']:
            return self._senden(404, seite_fehler('404', sprache))

        laenge = int(self.headers.get('Content-Length') or 0)
        if laenge > 8192:
            return self._senden(413, seite_fehler('zu groß', sprache))
        roh = self.rfile.read(laenge).decode('utf-8', 'replace')
        felder = {k: v[0] for k, v in urllib.parse.parse_qs(roh).items()}
        aktion = felder.get('aktion', 'speichern')

        if aktion == 'telegram':
            token = (felder.get('telegram_token') or '').strip()
            if not token:
                return self._senden(200, seite_formular(
                    sprache, z['token'], 'schlecht">' + T[sprache]['fehlt'] + 'Token'))
            name, chats = telegram_pruefen(token)
            if name is None:
                zustand_verbrauchen()
                return self._senden(200, seite_formular(
                    sprache, z['token'], 'schlecht">' + T[sprache]['falsch']))
            texte = lade('geheim.json')
            texte['telegram_token'] = token
            if chats:
                texte['chat_id'] = chats[0]
            schreibe('geheim.json', texte)
            meldung = 'gut">' + (T[sprache]['ok_tg'] % name)
            if chats:
                meldung += ' · Chat-ID %s' % chats[0]
            return self._senden(200, seite_formular(sprache, z['token'], meldung))

        # speichern
        fehlt = [n for n, k in (('telegram_token', 'token'), ('chat_id', 'chat'),
                                ('llm_key', 'llm'), ('modell', 'modell'))
                 if not (felder.get(n) or '').strip()]
        g_alt = lade('geheim.json')
        for n, k in (('telegram_token', None), ('chat_id', None), ('llm_key', None)):
            if not (felder.get(n) or '').strip():
                if n == 'telegram_token' and g_alt.get('telegram_token'):
                    fehlt = [x for x in fehlt if x != 'telegram_token']
                if n == 'chat_id' and g_alt.get('chat_id'):
                    fehlt = [x for x in fehlt if x != 'chat_id']
                if n == 'llm_key' and g_alt.get('ollama_key'):
                    fehlt = [x for x in fehlt if x != 'llm_key']
        if fehlt:
            return self._senden(200, seite_formular(
                sprache, z['token'], 'schlecht">' + T[sprache]['fehlt'] + ', '.join(fehlt)))

        geheim = lade('geheim.json')
        if (felder.get('telegram_token') or '').strip():
            geheim['telegram_token'] = felder['telegram_token'].strip()
        if (felder.get('chat_id') or '').strip():
            wert = felder['chat_id'].strip()
            geheim['chat_id'] = int(wert) if wert.lstrip('-').isdigit() else wert
        if (felder.get('llm_key') or '').strip():
            geheim['ollama_key'] = felder['llm_key'].strip()
        schreibe('geheim.json', geheim)
        schreibe('model.json', {'name': felder['modell'].strip(), 'ts': time.time()})
        if (felder.get('deepgram_key') or '').strip():
            schreibe('deepgram.key', felder['deepgram_key'].strip() + '\n')
        if 'echo_host' in felder:
            host = (felder['echo_host'] or '').strip()
            schreibe('echo.json', {'host': host, 'port': 26053})

        # Einrichtung abgeschlossen: Zustand loeschen, damit die Seite nicht offen bleibt
        try:
            os.remove(ZUSTAND)
        except Exception:
            pass
        self._senden(200, seite_fertig(sprache))
        # Server beendet sich, sobald die Antwort draussen ist
        import threading
        threading.Thread(target=lambda: (time.sleep(1.0), os._exit(0)), daemon=True).start()


def main():
    if '--status' in sys.argv:
        fehlt = vollstaendig()
        print('vollstaendig' if not fehlt else 'fehlt: ' + ', '.join(fehlt))
        return 0 if not fehlt else 1
    token, adresse = zustand_neu()
    if '--url' in sys.argv:
        print('http://%s/s/%s' % (adresse, token))
        return 0
    print('Einrichtung laeuft:  http://%s/s/%s' % (adresse, token), flush=True)
    print('Frist: %d Minuten · Abbruch mit Strg+C' % (FRIST // 60), flush=True)
    # Nach Ablauf der Frist von allein schliessen — kein offener Server bleibt stehen
    import threading
    threading.Timer(FRIST, lambda: os._exit(0)).start()
    srv = http.server.ThreadingHTTPServer(('0.0.0.0', PORT), Griff)
    srv.daemon_threads = True
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
