#!/usr/bin/env python3
"""fern.py — das Display aufs Handy, fuer Rechner ohne eigenen Bildschirm.

Ein Pi ohne TFT braucht trotzdem eine Oberflaeche. Statt einen Bildschirm
anzuschliessen, zeigt dieser Server den laufenden Bildschirm als Bild im
Heimnetz — und nimmt Beruehrungen entgegen. Damit laesst sich PIpix mit
nichts als einem Pi und einem Telefon bedienen.

  GET  /s/<token>         Seite mit dem Bild (aktualisiert sich selbst)
  GET  /s/<token>/bild    aktueller Bildschirm als PNG
  POST /s/<token>/klick   Beruehrung als Klick an das Display  {"x":..,"y":..}

Sicherheit: nur Adressen aus dem eigenen Netz, Token noetig (steht in
~/.config/pipix/fern.json und im Journal). Der Server laeuft nur, wenn er
gebraucht wird — gestartet ueber die Kachel im Maschinenraum.

Aufruf:
  python3 fern.py            Server starten
  python3 fern.py --url      Adresse ausgeben (fuer den QR-Code)
"""
import http.server
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import urllib.parse

CONF = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
PORT = int(os.environ.get('PIPIX_FERN_PORT') or 8788)
BILD = os.path.join(CONF, 'fern.png')
TOKEN_DATEI = os.path.join(CONF, 'fern.json')
DISPLAY = os.environ.get('DISPLAY', ':0')
XAU = os.environ.get('XAUTHORITY', os.path.expanduser('~/.Xauthority'))
BILD_ALTER = 1.0          # Sekunden, die ein Bild wiederverwendet wird


def token():
    try:
        with open(TOKEN_DATEI) as f:
            t = json.load(f).get('token')
        if t:
            return t
    except Exception:
        pass
    t = secrets.token_urlsafe(12)
    os.makedirs(CONF, exist_ok=True)
    with open(TOKEN_DATEI, 'w') as f:
        json.dump({'token': t, 'ts': time.time()}, f)
    os.chmod(TOKEN_DATEI, 0o600)
    return t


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


def url():
    return 'http://%s:%d/s/%s' % (eigene_ip(), PORT, token())


def privat(adresse):
    import ipaddress
    try:
        ip = ipaddress.ip_address(adresse)
        return ip.is_private or ip.is_loopback
    except Exception:
        return False


def bild_holen():
    """Bildschirm abfotografieren. Ergebnis als PNG-Bytes oder None."""
    try:
        if os.path.exists(BILD) and time.time() - os.path.getmtime(BILD) < BILD_ALTER:
            with open(BILD, 'rb') as f:
                return f.read()
    except Exception:
        pass
    umgebung = dict(os.environ, DISPLAY=DISPLAY, XAUTHORITY=XAU)
    for befehl in (['import', '-window', 'root', 'png:-'],
                   ['xwd', '-root', '-silent']):
        try:
            p = subprocess.run(befehl, capture_output=True, timeout=8, env=umgebung)
            if p.returncode == 0 and p.stdout:
                daten = p.stdout
                if befehl[0] == 'xwd':
                    p2 = subprocess.run(['convert', 'xwd:-', 'png:-'], input=daten,
                                        capture_output=True, timeout=8, env=umgebung)
                    daten = p2.stdout if p2.returncode == 0 else b''
                if daten:
                    try:
                        with open(BILD, 'wb') as f:
                            f.write(daten)
                    except Exception:
                        pass
                    return daten
        except Exception:
            continue
    return None


def klicken(x, y):
    umgebung = dict(os.environ, DISPLAY=DISPLAY, XAUTHORITY=XAU)
    try:
        subprocess.run(['xdotool', 'mousemove', str(int(x)), str(int(y)), 'click', '1'],
                       timeout=5, env=umgebung)
        return True
    except Exception:
        return False


SEITE = '''<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no">
<title>PIpix</title><style>
html,body{margin:0;background:#0d1014;color:#e8edf3;
          font:13px system-ui,-apple-system,sans-serif}
img{width:100%%;display:block;touch-action:manipulation;cursor:pointer}
p{margin:6px 10px;color:#6b7885;font-size:11px}
</style></head><body>
<img id="b" src="/s/%s/bild" alt="PIpix">
<p>Antippen wirkt wie ein Fingertipp auf dem Gerät.</p>
<script>
var b=document.getElementById('b'), basis='/s/%s';
function neu(){ b.src = basis + '/bild?t=' + Date.now(); }
b.onload=function(){ setTimeout(neu, 1200); };
b.onerror=function(){ setTimeout(neu, 3000); };
setInterval(neu, 20000);
b.addEventListener('click', function(e){
  var r = b.getBoundingClientRect();
  var x = Math.round((e.clientX - r.left) / r.width * 320);
  var y = Math.round((e.clientY - r.top) / r.height * 480);
  fetch(basis + '/klick', {method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify({x:x, y:y})});
  setTimeout(neu, 250);
});
b.addEventListener('touchstart', function(e){
  if (e.touches.length !== 1) return;
  var t = e.touches[0], r = b.getBoundingClientRect();
  var x = Math.round((t.clientX - r.left) / r.width * 320);
  var y = Math.round((t.clientY - r.top) / r.height * 480);
  fetch(basis + '/klick', {method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify({x:x, y:y})});
  setTimeout(neu, 250);
}, {passive:true});
</script></body></html>'''


class Griff(http.server.BaseHTTPRequestHandler):
    server_version = 'PIpixFern/1.0'

    def log_message(self, *a):
        pass

    def _senden(self, code, inhalt, typ='text/html; charset=utf-8'):
        roh = inhalt if isinstance(inhalt, bytes) else inhalt.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', typ)
        self.send_header('Content-Length', str(len(roh)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            self.wfile.write(roh)
        except Exception:
            pass

    def _pfad(self):
        return urllib.parse.urlparse(self.path).path.strip('/')

    def _erlaubt(self, pfad):
        if not privat(self.client_address[0]):
            return False
        teile = pfad.split('/')
        return len(teile) >= 2 and teile[0] == 's' and teile[1] == token()

    def do_GET(self):
        pfad = self._pfad()
        if not self._erlaubt(pfad):
            return self._senden(403, 'kein Zutritt')
        if pfad.endswith('/bild'):
            daten = bild_holen()
            if not daten:
                return self._senden(503, 'kein Bild')
            return self._senden(200, daten, 'image/png')
        return self._senden(200, SEITE % (token(), token()))

    def do_POST(self):
        pfad = self._pfad()
        if not self._erlaubt(pfad):
            return self._senden(403, 'kein Zutritt')
        if not pfad.endswith('/klick'):
            return self._senden(404, 'unbekannt')
        laenge = int(self.headers.get('Content-Length') or 0)
        roh = self.rfile.read(min(laenge, 512)).decode('utf-8', 'replace')
        try:
            daten = json.loads(roh or '{}')
            x = max(0, min(319, int(daten.get('x', 0))))
            y = max(0, min(479, int(daten.get('y', 0))))
        except Exception:
            return self._senden(400, 'schlechte Daten')
        ok = klicken(x, y)
        self._senden(200 if ok else 500, json.dumps({'ok': ok}), 'application/json')


def main():
    if '--url' in sys.argv:
        print(url())
        return 0
    srv = http.server.ThreadingHTTPServer(('0.0.0.0', PORT), Griff)
    srv.daemon_threads = True
    print('Fernbedienung: %s' % url(), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
