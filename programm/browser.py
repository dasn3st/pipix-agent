#!/usr/bin/env python3
"""PIpix bedient selbst eine Webseite: oeffnen, klicken, tippen, auswaehlen.

Ein unsichtbarer Chromium mit Wegwerf-Profil (keine Anmeldungen, keine Cookies ueber die Sitzung hinaus),
gesteuert ueber seine eigene Schnittstelle (--remote-debugging-pipe, kein offener Port, kein Zusatzpaket).
Sein ganzer Verkehr laeuft durch einen kleinen Filter in diesem Prozess: nur oeffentliche Adressen, nichts
aus dem Heimnetz. Was kauft, bezahlt, sendet, loescht oder anmeldet, wird erst gefragt (Nachfrage).
Passwoerter, Karten- und Kontonummern tippt er nie.

Mit fern=True bedient er stattdessen den Chrome auf dem Rechner des Menschen. Den gibt der Mensch dort mit
laptop-zugang.sh frei: ein eigenes Chrome-Profil, erreichbar nur ueber einen SSH-Tunnel auf 127.0.0.1:FERN_PORT
des Pi. Kein offener Port im Netz; Strg-C auf dem Rechner nimmt den Zugang weg.
"""
import base64
import hashlib
import contextlib
import fcntl
import ipaddress
import json
import os
import re
import select
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.parse

import web

RUHE = int(os.environ.get('PIPIX_BROWSER_RUHE', '600'))       # Sekunden ohne Auftrag, dann zu
ORDNER = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
# Fuer die Weboberflaeche (eigener Prozess): laeuft der Browser, was ist zu sehen, schaut jemand zu
STAND, BILD, SCHAUEN = (os.path.join(ORDNER, n) for n in ('browser_stand.json', 'browser.jpg', 'browser_schauen.json'))
MIN_MB = int(os.environ.get('PIPIX_BROWSER_MIN_MB', '200'))
HEIKEL = re.compile(r'kauf|bestell|bezahl|zahlungspflichtig|\bbuy\b|order|\bpay|checkout|purchase|anmeld|einlog|log.?in|'
                    r'sign.?(in|up)|registrier|konto erstellen|absend|\bsend|submit|ver(oe|ö)ffentlich|publish|\bpost(en)?\b|'
                    r'l(oe|ö)sch|delete|entfern.*konto|k(ue|ü)ndig|abonn|subscri|zustimm|akzept|accept|allow|erlauben|'
                    r'best(ae|ä)tig|confirm|buchen|reservier|\bbook\b|spende|donat', re.I)
FERN_PORT = int(os.environ.get('PIPIX_FERN_PORT', '9223'))
KASSE = re.compile(r'checkout|kasse|payment|bezahl|warenkorb|/cart|order', re.I)


# Bleibendes Profil mit den Anmeldungen des Menschen. Nie zwei Chromium gleichzeitig darauf.
KONTEN = os.path.join(ORDNER, 'browser-profil')
SCHALTER = os.path.join(ORDNER, 'browser_konten.json')


def agent_darf():
    try:
        with open(SCHALTER, encoding='utf-8') as f:
            return json.load(f).get('agent') is True
    except (OSError, ValueError, AttributeError):
        return False


def agent_darf_setzen(an):
    os.makedirs(ORDNER, exist_ok=True)
    with open(SCHALTER + '.neu', 'w', encoding='utf-8') as f:
        json.dump({'agent': bool(an)}, f)
    os.replace(SCHALTER + '.neu', SCHALTER)


def _sperre_holen():
    os.makedirs(ORDNER, exist_ok=True)
    fd = os.open(KONTEN + '.lock', os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except OSError:
        os.close(fd)
        return None


@contextlib.contextmanager
def profil_sperre():
    fd = _sperre_holen()
    try:
        yield fd is not None
    finally:
        if fd is not None:
            os.close(fd)


def fern_adresse():
    """Pfad der Browser-Schnittstelle, wenn der Rechner des Menschen gerade freigegeben ist, sonst ''."""
    try:
        with socket.create_connection(('127.0.0.1', FERN_PORT), timeout=3) as s:
            s.sendall(b'GET /json/version HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nConnection: close\r\n\r\n' % FERN_PORT)
            roh = b''
            while len(roh) < 65536:               # Chrome haelt die Verbindung offen: nach Content-Length aufhoeren
                teil = s.recv(8192)
                if not teil:
                    break
                roh += teil
                kopf, _, koerper = roh.partition(b'\r\n\r\n')
                laenge = re.search(rb'(?im)^content-length:\s*(\d+)', kopf)
                if _ and laenge and len(koerper) >= int(laenge.group(1)):
                    break
        url = json.loads(roh.split(b'\r\n\r\n', 1)[1]).get('webSocketDebuggerUrl', '')
        return urllib.parse.urlsplit(url).path if url.startswith('ws://') else ''
    except (OSError, ValueError, IndexError, AttributeError):
        return ''


class _Fern:
    """Sieht fuer Browser aus wie der Chromium-Prozess mit seinen Rohren, redet aber per WebSocket durch den Tunnel."""
    pid = None

    def __init__(self, pfad):
        self.s = socket.create_connection(('127.0.0.1', FERN_PORT), timeout=10)
        schluessel = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(('GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                        'Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n' % (pfad, FERN_PORT, schluessel)).encode())
        kopf = b''
        while b'\r\n\r\n' not in kopf:
            teil = self.s.recv(4096)
            if not teil or len(kopf) > 16384:
                raise BrowserFehler('Der Rechner antwortet nicht. Ist der Zugang noch offen?')
            kopf += teil
        kopf, self.rest = kopf.split(b'\r\n\r\n', 1)
        soll = base64.b64encode(hashlib.sha1((schluessel + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest())
        if b' 101 ' not in kopf.split(b'\r\n')[0] or soll not in kopf:
            self.s.close()
            raise BrowserFehler('Der Chrome auf dem Rechner hat die Verbindung abgelehnt.')
        self.s.settimeout(None)
        self.lesen, schreiben = os.pipe()
        self.stdout, self.stdin, self.zu, self.sperre, self.puffer = self, self, False, threading.Lock(), b''
        threading.Thread(target=self._pumpe, args=(schreiben,), daemon=True).start()

    # Browser liest aus stdout.fileno() und schreibt nach stdin: Nachrichten mit \0 dahinter
    def fileno(self):
        return self.lesen

    def write(self, daten):
        self.puffer += daten
        *fertig, self.puffer = self.puffer.split(b'\0')
        for m in fertig:
            self._rahmen(1, m)

    def flush(self):
        pass

    def _rahmen(self, art, nutz):
        n, maske = len(nutz), os.urandom(4)
        kopf = bytes([0x80 | art]) + (bytes([0x80 | n]) if n < 126 else bytes([0xfe]) + n.to_bytes(2, 'big') if n < 65536
                                       else bytes([0xff]) + n.to_bytes(8, 'big'))
        with self.sperre:
            if self.zu:
                raise OSError('zu')
            self.s.sendall(kopf + maske + bytes(b ^ maske[i % 4] for i, b in enumerate(nutz)))

    def _genau(self, n):
        while len(self.rest) < n:
            teil = self.s.recv(65536)
            if not teil:
                raise OSError('zu')
            self.rest += teil
        stueck, self.rest = self.rest[:n], self.rest[n:]
        return stueck

    def _pumpe(self, schreiben):
        nachricht = b''
        try:
            while True:
                a, b = self._genau(2)
                n = b & 0x7f
                if n >= 126:
                    n = int.from_bytes(self._genau(2 if n == 126 else 8), 'big')
                maske = self._genau(4) if b & 0x80 else b''
                nutz = self._genau(n)
                if maske:
                    nutz = bytes(x ^ maske[i % 4] for i, x in enumerate(nutz))
                art = a & 0x0f
                if art == 8:
                    break
                if art == 9:
                    self._rahmen(10, nutz)
                elif art in (0, 1, 2):
                    nachricht += nutz
                    if a & 0x80:
                        os.write(schreiben, nachricht + b'\0')
                        nachricht = b''
        except OSError:
            pass
        self.zu = True
        os.close(schreiben)                    # Browser._lesen sieht das Ende wie bei einem beendeten Prozess

    def poll(self):
        return 0 if self.zu else None

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.zu = True
        try:
            self.s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.s.close()


class BrowserFehler(Exception):
    pass


class Nachfrage(Exception):
    """Der Schritt braucht das Ja des Menschen. .weiter() fuehrt ihn dann aus."""

    def __init__(self, text, weiter):
        super().__init__(text)
        self.weiter = weiter


# ---------------------------------------------------------------- Filter: nur ins offene Netz
def _ziel_ip(host, port):
    """Eine oeffentliche IP zu host, sonst None. Verbunden wird genau mit dieser (kein DNS-Umbiegen)."""
    host = host.lower().strip('[].')
    if host in web.VERBOTEN or host.endswith(('.local', '.lan')):
        return None
    try:
        adressen = [a[4][0] for a in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
        if not adressen or any(not ipaddress.ip_address(a.split('%')[0]).is_global for a in adressen):
            return None
        return adressen[0]
    except (OSError, ValueError):
        return None


def _durchreichen(a, b):
    paar = {a: b, b: a}
    while True:
        bereit, _, _ = select.select(list(paar), [], [], 90)
        if not bereit:
            return
        for s in bereit:
            daten = s.recv(65536)
            if not daten:
                return
            paar[s].sendall(daten)


def _bedienen(c):
    ziel = None
    try:
        c.settimeout(30)
        kopf = b''
        while b'\r\n\r\n' not in kopf and len(kopf) < 65536:
            teil = c.recv(4096)
            if not teil:
                return
            kopf += teil
        methode, adresse, version = kopf.split(b'\r\n', 1)[0].decode('latin-1').split(' ', 2)
        if methode == 'CONNECT':
            host, _, port = adresse.rpartition(':')
        else:
            t = urllib.parse.urlsplit(adresse)
            host, port = t.hostname or '', t.port or 80
        ip = _ziel_ip(host, int(port))
        if not ip:
            c.sendall(b'HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            return
        ziel = socket.create_connection((ip, int(port)), timeout=30)
        if methode == 'CONNECT':
            c.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
        else:                                             # eine Anfrage je Verbindung, sonst rutscht die naechste ungeprueft durch
            zeilen, _, rest = kopf.partition(b'\r\n\r\n')
            z = [x for x in zeilen.split(b'\r\n') if not x.lower().startswith((b'proxy-', b'connection:'))]
            pfad = urllib.parse.urlunsplit(('', '', t.path or '/', t.query, ''))
            z[0] = ('%s %s %s' % (methode, pfad, version)).encode('latin-1')
            ziel.sendall(b'\r\n'.join(z + [b'Connection: close']) + b'\r\n\r\n' + rest)
        c.settimeout(None)
        _durchreichen(c, ziel)
    except (OSError, ValueError):
        pass
    finally:
        for s in (c, ziel):
            if s:
                try:
                    s.close()
                except OSError:
                    pass


def _filter_starten():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    s.listen(64)

    def los():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            threading.Thread(target=_bedienen, args=(c,), daemon=True).start()
    threading.Thread(target=los, daemon=True).start()
    return s


# ---------------------------------------------------------------- Chromium
ELEMENTE = r"""(() => {
const sicht = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
  return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none' };
const name = e => (e.getAttribute('aria-label') || (e.labels && e.labels[0] && e.labels[0].innerText) || e.innerText ||
  (['submit','button','reset'].includes(e.type) ? e.value : '') || e.placeholder || e.title || e.alt || e.name ||
  (e.querySelector('img[alt]') || {}).alt || '').replace(/\s+/g, ' ').trim().slice(0, 80);
const alle = [...document.querySelectorAll('a[href],button,input:not([type=hidden]),select,textarea,summary,[role=button],[role=link],[role=tab],[role=checkbox],[role=menuitem],[onclick]')].filter(sicht);
window.__pipix = alle;
return { titel: document.title, url: location.href, text: (document.body ? document.body.innerText : '').replace(/\n\s*\n+/g, '\n').slice(0, 6000),
  elemente: alle.slice(0, 400).map((e, i) => { const f = e.form, t = e.tagName.toLowerCase();
    const feld = t === 'textarea' || (t === 'input' && !['submit','button','reset','checkbox','radio','image','file'].includes(e.type));
    return { nr: i + 1, t, typ: (e.getAttribute('type') || e.getAttribute('role') || '').toLowerCase(), name: name(e), feld,
      auto: e.getAttribute('autocomplete') || '', kennung: ((e.name || '') + ' ' + (e.id || '')).toLowerCase().slice(0, 80),
      wert: feld && e.type !== 'password' ? String(e.value || '').slice(0, 60) : '',
      an: !!e.checked, wahl: t === 'select' ? [...e.options].slice(0, 25).map(o => o.text.trim().slice(0, 40)) : null,
      sendet: !!f && ((t === 'button' && e.type === 'submit') || ['submit','image'].includes(e.type)),
      methode: f ? (f.getAttribute('method') || 'get').toLowerCase() : '', kennwortform: !!(f && f.querySelector('input[type=password]')),
      werte: f ? [...f.elements].filter(x => x.value && !['hidden','password','submit','button'].includes(x.type) && (x.type !== 'checkbox' || x.checked) && (x.type !== 'radio' || x.checked))
                 .slice(0, 12).map(x => (name(x) || x.name) + ': ' + String(x.value).slice(0, 60)) : [] } }) } })()"""


class Browser:
    def __init__(self, live=True, konten=None, fern=False):
        # konten: None = Wegwerf-Profil, 'erlaubt' = Anmeldungen, falls Schalter an und frei, 'pflicht' = nur damit
        # fern: den freigegebenen Chrome auf dem Rechner des Menschen bedienen
        self.live, self.konten, self.schloss, self.fern = live, konten, None, fern
        self.p = self.filter = self.profil = self.wecker = None
        self.sperre = threading.RLock()
        self.seite = None

    # ---- Start / Ende
    def _start(self):
        if self.p and self.p.poll() is None:
            return
        self.schliessen()
        if self.fern:
            pfad = fern_adresse()
            if not pfad:
                raise BrowserFehler('Der Rechner ist nicht freigegeben. Dort laeuft laptop-zugang.sh nicht (mehr).')
            self.p = _Fern(pfad)
        else:
            self._prozess()
        self.nr, self.offen, self.schreibsperre = 0, {}, threading.Lock()
        self.sitzung = None
        threading.Thread(target=self._lesen, args=(self.p,), daemon=True).start()
        ziel = self._ruf('Target.createTarget', {'url': 'about:blank'}, sitzung=False)['targetId']
        self.sitzung = self._ruf('Target.attachToTarget', {'targetId': ziel, 'flatten': True}, sitzung=False)['sessionId']
        self.ziel = ziel
        self._ruf('Page.enable')
        self._ruf('Browser.setDownloadBehavior', {'behavior': 'deny'}, sitzung=False)
        self._ruf('Target.setDiscoverTargets', {'discover': True}, sitzung=False)
        self._frisch, self.host = False, ''
        try:
            os.remove(BILD)                               # nichts von der letzten Sitzung zeigen
        except OSError:
            pass
        if self.live:
            threading.Thread(target=self._live, args=(self.p,), daemon=True).start()

    def _prozess(self):
        programm = os.environ.get('PIPIX_CHROMIUM') or shutil.which('chromium') or shutil.which('chromium-browser')
        if not programm:
            raise BrowserFehler('Kein Chromium installiert.')
        if not web._speicher_abwarten(MIN_MB):
            raise BrowserFehler('Zu wenig Arbeitsspeicher (%d MB frei).' % web.frei_mb())
        if self.konten == 'pflicht' or (self.konten == 'erlaubt' and agent_darf()):
            self.schloss = _sperre_holen()
            if self.schloss is None and self.konten == 'pflicht':
                raise BrowserFehler('PIpix benutzt den Browser gerade. In ein paar Minuten nochmal.')
        self.filter = _filter_starten()
        if self.schloss is None:
            self.profil = tempfile.mkdtemp(prefix='chrome-pipix-')
        else:
            self.profil = KONTEN
            os.makedirs(KONTEN, mode=0o700, exist_ok=True)
            for rest in ('SingletonLock', 'SingletonCookie', 'SingletonSocket'):   # Reste eines Absturzes
                try:
                    os.remove(os.path.join(KONTEN, rest))
                except OSError:
                    pass
        args = [programm, '--headless=new', '--remote-debugging-pipe', '--no-sandbox', '--disable-gpu',
                '--disable-dev-shm-usage', '--password-store=basic', '--use-mock-keychain', '--no-first-run',
                '--disable-extensions', '--disable-background-networking', '--disable-sync', '--disable-translate',
                '--disable-quic', '--force-webrtc-ip-handling-policy=disable_non_proxied_udp',
                '--proxy-server=http://127.0.0.1:%d' % self.filter.getsockname()[1], '--proxy-bypass-list=<-loopback>',
                '--window-size=1100,1400', '--lang=de-DE', '--user-data-dir=' + self.profil, 'about:blank']
        # Chromium redet ueber die Deskriptoren 3 und 4; die Shell legt unsere Rohre dorthin
        self.p = subprocess.Popen(['/bin/sh', '-c', 'exec "$0" "$@" 3<&0 4>&1 0</dev/null 1>/dev/null'] + args,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  start_new_session=True)

    # ---- Zuschauen
    def _schreibe(self, pfad, daten):
        try:
            os.makedirs(ORDNER, exist_ok=True)
            neu = '%s.%d.neu' % (pfad, threading.get_ident())
            with open(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'wb') as f:
                f.write(daten)
            os.replace(neu, pfad)
        except OSError:
            pass

    def _melde(self, offen):
        if not self.live:
            return
        self._schreibe(STAND, json.dumps({'offen': offen, 'host': self.host, 'ts': time.time()}).encode())

    def _knipsen(self):
        if not self.live or self.schloss is not None:     # Seiten mit Anmeldung landen nie im Zuschau-Bild
            return
        try:
            r = self._ruf('Page.captureScreenshot', {'format': 'jpeg', 'quality': 55}, warten=20)
            self._schreibe(BILD, base64.b64decode(r['data']))
        except (BrowserFehler, KeyError, ValueError):
            pass

    def _live(self, p):
        while self.p is p and p.poll() is None:
            self._melde(True)
            try:
                schaut = time.time() - os.path.getmtime(SCHAUEN) < 8
            except OSError:
                schaut = False
            if schaut or self._frisch:                    # Bilder kosten auf dem Pi Zeit: nur wenn jemand hinsieht
                self._frisch = False
                self._knipsen()
            time.sleep(1.5)

    def _lesen(self, p):
        rest = b''
        while True:
            daten = os.read(p.stdout.fileno(), 65536)
            if not daten:
                break
            *fertig, rest = (rest + daten).split(b'\0')
            for roh in fertig:
                try:
                    m = json.loads(roh)
                except ValueError:
                    continue
                if m.get('id') in self.offen:
                    eintrag = self.offen[m['id']]
                    eintrag[1] = m
                    eintrag[0].set()
                elif m.get('method') == 'Page.javascriptDialogOpening':       # nie von selbst "OK" sagen
                    self._sende('Page.handleJavaScriptDialog', {'accept': False}, m.get('sessionId'))
                elif m.get('method') == 'Target.targetCreated':               # neue Fenster: hier weiterlesen
                    t = m['params']['targetInfo']
                    if t.get('type') == 'page' and t.get('openerId'):
                        self._neues_fenster = t['targetId']
        for eintrag in list(self.offen.values()):
            eintrag[0].set()

    def _sende(self, methode, params, sitzung, ereignis=None):
        with self.schreibsperre:
            self.nr += 1
            nr = self.nr
            if ereignis:
                self.offen[nr] = ereignis                 # vor dem Senden: die Antwort kann sofort kommen
            m = {'id': nr, 'method': methode, 'params': params}
            if sitzung:
                m['sessionId'] = sitzung
            try:
                self.p.stdin.write(json.dumps(m).encode() + b'\0')
                self.p.stdin.flush()
            except OSError:
                raise BrowserFehler('Der Browser ist abgestuerzt.')
        return nr

    def _ruf(self, methode, params=None, sitzung=True, warten=45):
        ereignis = [threading.Event(), None]
        nr = self._sende(methode, params or {}, self.sitzung if sitzung else None, ereignis)
        da = ereignis[0].wait(warten)
        self.offen.pop(nr, None)
        if not da or ereignis[1] is None:
            raise BrowserFehler('Der Browser antwortet nicht (%s).' % methode)
        if 'error' in ereignis[1]:
            raise BrowserFehler(ereignis[1]['error'].get('message', 'Fehler'))
        return ereignis[1].get('result', {})

    def schliessen(self):
        with self.sperre:
            if self.wecker:
                self.wecker.cancel()
            if self.p:
                if self.p.poll() is None and getattr(self, 'sitzung', None):
                    self._knipsen()                       # letztes Bild bleibt kurz ansehbar
                if self.fern and self.p.poll() is None:   # nur den eigenen Reiter schliessen, sein Chrome bleibt
                    try:
                        self._sende('Target.closeTarget', {'targetId': self.ziel}, None)
                        time.sleep(0.3)
                    except (BrowserFehler, AttributeError):
                        pass
                if self.schloss is not None and self.p.poll() is None:
                    try:                                  # sauber beenden, damit Anmeldungen gespeichert werden
                        self._sende('Browser.close', {}, None)
                        self.p.wait(8)
                    except (BrowserFehler, subprocess.TimeoutExpired):
                        pass
                p, self.p = self.p, None                  # beendet auch den Zuschau-Faden
                web._toete(p)
                self._melde(False)
            if self.filter:
                self.filter.close()
            if self.schloss is not None:
                os.close(self.schloss)
                self.schloss = None
            elif self.profil:
                shutil.rmtree(self.profil, ignore_errors=True)
            self.p = self.filter = self.profil = self.wecker = self.seite = None
            self._neues_fenster = None

    def _wach(self):
        if self.wecker:
            self.wecker.cancel()
        self.wecker = threading.Timer(RUHE, self.schliessen)
        self.wecker.daemon = True
        self.wecker.start()

    # ---- Seite lesen
    def _js(self, code):
        """In einer eigenen Welt: die Seite kann unsere Funktionen nicht verbiegen."""
        rahmen = self._ruf('Page.getFrameTree')['frameTree']['frame']['id']
        welt = self._ruf('Page.createIsolatedWorld', {'frameId': rahmen, 'worldName': 'pipix'})['executionContextId']
        r = self._ruf('Runtime.evaluate', {'expression': code, 'contextId': welt, 'returnByValue': True})
        if 'exceptionDetails' in r:
            raise BrowserFehler('Die Seite hat sich nicht lesen lassen.')
        return r['result'].get('value')

    def _warten(self, sek=25):
        time.sleep(1.2)
        neu = getattr(self, '_neues_fenster', None)
        if neu:                                          # ein Klick hat ein neues Fenster geoeffnet: dorthin wechseln
            self._neues_fenster = None
            self.sitzung = self._ruf('Target.attachToTarget', {'targetId': neu, 'flatten': True}, sitzung=False)['sessionId']
            self.ziel = neu
            self._ruf('Page.enable')
        ende, letzte = time.time() + sek, None
        while time.time() < ende:
            try:
                stand = self._js('[document.readyState, document.body ? document.body.innerText.length : 0]')
            except BrowserFehler:
                stand = None
            if stand and stand[0] != 'loading' and stand == letzte:
                return
            letzte = stand
            time.sleep(1)

    def zeigen(self, suche=''):
        """Titel, Text und nummerierte Bedienelemente."""
        with self.sperre:
            self._offen()
            self.seite = s = self._js(ELEMENTE)
            self.host, self._frisch = urllib.parse.urlsplit(s['url']).hostname or '', True
            suche = str(suche or '').lower().strip()
            liste = [e for e in s['elemente'] if not suche or suche in (e['name'] + ' ' + e['kennung']).lower()]
            zeilen = []
            for e in liste[:70]:
                art = {'a': 'Link', 'button': 'Knopf', 'select': 'Auswahl', 'textarea': 'Textfeld'}.get(e['t']) \
                    or ('Feld' if e['feld'] else 'Haekchen' if e['typ'] in ('checkbox', 'radio') else 'Knopf')
                z = '[%d] %s „%s“' % (e['nr'], art, e['name'] or e['kennung'].strip() or '?')
                if e['wert']:
                    z += ' = "%s"' % e['wert']
                if e['an']:
                    z += ' (angehakt)'
                if e['wahl']:
                    z += ' Optionen: ' + ' | '.join(e['wahl'])
                zeilen.append(z)
            if len(liste) > 70:
                zeilen.append('… %d weitere. Mit suche="..." eingrenzen.' % (len(liste) - 70))
            text = '' if suche else s['text'][:3000]
            return 'Seite: %s\n%s\n\n%s\n\nBedienelemente:\n%s' % (s['titel'], s['url'], text, '\n'.join(zeilen) or '(keine)')

    def _offen(self):
        if not self.p or self.p.poll() is not None:
            raise BrowserFehler('Es ist keine Seite offen. Erst aktion="oeffnen".')
        self._wach()

    def _element(self, nr):
        self._offen()
        if not self.seite:
            self.zeigen()
        try:
            e = self.seite['elemente'][int(nr) - 1]
            if int(nr) < 1:
                raise IndexError
        except (IndexError, ValueError, TypeError):
            raise BrowserFehler('Die Nummer %s gibt es nicht. Erst aktion="zeigen".' % nr)
        return e

    def _noch_da(self, e, url):
        """Nach einer Rueckfrage: genau dasselbe Element auf derselben Seite, sonst nichts tun."""
        self._offen()
        jetzt = self._js(ELEMENTE)
        self.seite = jetzt
        if jetzt['url'] != url:
            raise BrowserFehler('Die Seite hat sich inzwischen geaendert. Nichts geklickt.')
        passend = [x for x in jetzt['elemente'] if (x['t'], x['name'], x['kennung']) == (e['t'], e['name'], e['kennung'])]
        if not passend:
            raise BrowserFehler('Das Element ist nicht mehr da. Nichts geklickt.')
        return min(passend, key=lambda x: abs(x['nr'] - e['nr']))

    def _frage(self, was, e, weiter):
        url = self.seite['url']
        zeilen = ['🌐 %s auf %s?' % (was, urllib.parse.urlsplit(url).hostname), url[:200]]
        if e['werte']:
            zeilen.append('Mitgeschickt wird:\n' + '\n'.join('· ' + w for w in e['werte']))

        def ja():
            with self.sperre:
                weiter(self._noch_da(e, url))
                self._warten()
                return self.zeigen()
        raise Nachfrage('\n'.join(zeilen), ja)

    # ---- Handeln
    def oeffnen(self, url):
        url = str(url or '').strip()
        if not re.match(r'https?://', url):
            url = 'https://' + url
        try:
            web._pruefe_ziel(url)
        except web.NetzFehler as e:
            raise BrowserFehler(str(e))
        with self.sperre:
            self._start()
            self._wach()
            r = self._ruf('Page.navigate', {'url': url}, warten=90)
            if r.get('errorText'):
                raise BrowserFehler('Seite nicht erreichbar: ' + r['errorText'])
            self._warten()
            return self.zeigen()

    def _klicke(self, e):
        self._js(ELEMENTE + '; { const x = window.__pipix[%d]; x.scrollIntoView({block: "center"}); '
                 'if (x.target) x.target = "_self"; x.click() } 1' % (e['nr'] - 1))

    def klick(self, nr):
        with self.sperre:
            e = self._element(nr)
            if e['typ'] == 'file':
                raise BrowserFehler('Dateien hochladen kann ich im Browser nicht.')
            sendet = e['sendet'] and (e['methode'] != 'get' or e['kennwortform'])
            kasse = KASSE.search(self.seite['url']) and e['t'] != 'a'
            if sendet or kasse or HEIKEL.search(e['name'] + ' ' + (e['kennung'] if e['sendet'] else '')):
                self._frage('„%s“ anklicken' % (e['name'] or e['kennung'] or 'Knopf'), e, self._klicke)
            self._klicke(e)
            self._warten()
            return self.zeigen()

    def _enter(self):
        for art in ('keyDown', 'keyUp'):
            self._ruf('Input.dispatchKeyEvent', {'type': art, 'key': 'Enter', 'code': 'Enter',
                                                 'windowsVirtualKeyCode': 13, 'text': '\r' if art == 'keyDown' else ''})

    def _fokus(self, e):
        self._js(ELEMENTE + '; { const x = window.__pipix[%d]; x.scrollIntoView({block: "center"}); x.focus(); '
                 'if (x.select) x.select() } 1' % (e['nr'] - 1))

    def tippe(self, nr, text, enter=False):
        with self.sperre:
            e = self._element(nr)
            if not e['feld']:
                raise BrowserFehler('Element %s ist kein Eingabefeld.' % nr)
            geheim = e['typ'] == 'password' or e['auto'].startswith('cc-') or 'password' in e['auto'] \
                or re.search(r'passw|kennwort|iban|kreditkarte|card.?num|cvc|cvv|\bpin\b', e['kennung'] + ' ' + e['name'].lower())
            if geheim:
                raise BrowserFehler('Passwoerter, Karten- und Kontodaten tippe ich nie. Das muss der Mensch selbst tun.')
            self._fokus(e)
            self._ruf('Input.insertText', {'text': str(text)[:2000]})
            if enter:
                self.zeigen()
                neu = self._element(e['nr'])
                if neu['methode'] not in ('', 'get') or neu['kennwortform'] or KASSE.search(self.seite['url']):
                    def mit_enter(x):
                        self._fokus(x)
                        self._enter()
                    self._frage('Formular abschicken', neu, mit_enter)
                self._enter()
            self._warten(12 if enter else 4)
            return self.zeigen()

    def waehle(self, nr, wert):
        with self.sperre:
            e = self._element(nr)
            if not e['wahl']:
                raise BrowserFehler('Element %s ist keine Auswahl.' % nr)
            ok = self._js(ELEMENTE + '; { const x = window.__pipix[%d], w = %s.toLowerCase(); '
                          'const o = [...x.options].find(o => o.text.trim().toLowerCase() === w) || [...x.options].find(o => o.text.toLowerCase().includes(w)); '
                          'if (o) { x.value = o.value; x.dispatchEvent(new Event("input", {bubbles: true})); x.dispatchEvent(new Event("change", {bubbles: true})) } !!o }'
                          % (e['nr'] - 1, json.dumps(str(wert))))
            if not ok:
                raise BrowserFehler('Diese Option gibt es nicht: ' + ' | '.join(e['wahl']))
            self._warten()
            return self.zeigen()

    def zurueck(self):
        with self.sperre:
            self._offen()
            v = self._ruf('Page.getNavigationHistory')
            if v['currentIndex'] < 1:
                raise BrowserFehler('Weiter zurueck geht nicht.')
            self._ruf('Page.navigateToHistoryEntry', {'entryId': v['entries'][v['currentIndex'] - 1]['id']})
            self._warten()
            return self.zeigen()

    def bild(self):
        """Screenshot des sichtbaren Ausschnitts als JPEG."""
        with self.sperre:
            self._offen()
            return base64.b64decode(self._ruf('Page.captureScreenshot', {'format': 'jpeg', 'quality': 70}, warten=90)['data'])
