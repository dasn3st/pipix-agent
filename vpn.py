#!/usr/bin/env python3
"""WireGuard sicher schalten — fuer den ausgehenden Verkehr.

Warum mit Sicherungen: ein Tunnel mit AllowedIPs 0.0.0.0/0 ersetzt die
Standardroute. Ist er falsch konfiguriert oder der Server nicht erreichbar,
ist der Pi aus dem Netz — und nur noch ueber das Display erreichbar.

Deshalb:
  * Autostart gibt es nicht. Der Tunnel wird bewusst gestartet.
  * Nach ABLAUF_MINUTEN schaltet ein Waechter ihn von allein wieder ab,
    wenn niemand bestaetigt. Ein vergessener Tunnel kann so nicht zur Falle werden.
  * `runter()` raeumt Route und Regel immer auf, auch nach einem Fehler.
  * Der Zustand ist jederzeit mit `status()` abfragbar.

Betriebsarten:
  voll     — alles ueber den Tunnel (AllowedIPs 0.0.0.0/0). SSH bricht ab, solange er laeuft.
  gezielt  — nur markierter Verkehr (fwmark 0x504950); die Hauptroute bleibt unberuehrt,
             SSH und Echo-Bridge laufen normal weiter. Dafuer muss das Programm, das
             durch den Tunnel soll, das Socket-Merkmal setzen (SO_MARK, braucht Rechte).

Aufruf:
  python3 vpn.py status
  python3 vpn.py hoch /pfad/zur/provider.conf [--minuten 15] [--art gezielt]
  python3 vpn.py bestaetigen
  python3 vpn.py runter
"""
import json
import os
import shutil
import subprocess
import sys
import time

WG_DIR = '/etc/wireguard'
WG_IF = 'pipix'
WG_CONF = os.path.join(WG_DIR, WG_IF + '.conf')
MERK = os.path.expanduser('~/.config/pipix/vpn.json')
ABLAUF_MINUTEN = 15
FW_MARK = '0x504950'
TABELLE = '51820'
LOG = os.path.expanduser('~/.config/pipix/vpn.log')


def _sh(befehl, timeout=40, sudo=True):
    if sudo:
        befehl = ['sudo', '-n'] + befehl
    try:
        p = subprocess.run(befehl, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or '') + (p.stderr or '')
    except Exception as e:
        return 1, str(e)


def _log(text):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, 'a') as f:
            f.write('%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), text))
    except Exception:
        pass


def _merk(daten=None):
    """Zustand merken (Startzeit, Ablauf, Art)."""
    if daten is None:
        try:
            with open(MERK) as f:
                return json.load(f)
        except Exception:
            return {}
    try:
        os.makedirs(os.path.dirname(MERK), exist_ok=True)
        tmp = MERK + '.neu'
        with open(tmp, 'w') as f:
            json.dump(daten, f)
        os.replace(tmp, MERK)
    except Exception:
        pass
    return daten


def _ist_oben():
    rc, _ = _sh(['wg', 'show', WG_IF], sudo=True)
    return rc == 0


def status():
    """Kurzbericht als dict."""
    oben = _ist_oben()
    bericht = {'aktiv': oben, 'schnittstelle': WG_IF if oben else None}
    if oben:
        rc, aus = _sh(['wg', 'show', WG_IF])
        for zeile in aus.splitlines():
            if 'handshake' in zeile.lower():
                bericht['letzter_handshake'] = zeile.split(':', 1)[-1].strip()
            if 'endpoint' in zeile:
                bericht['endpoint'] = zeile.split(':', 1)[-1].strip()
        rc, ipaus = _sh(['curl', '-s', '--max-time', '8', 'https://ifconfig.me'], sudo=False)
        if rc == 0 and ipaus.strip():
            bericht['aussen_ip'] = ipaus.strip()[:40]
    merk = _merk()
    if merk.get('ablauf'):
        bericht['laeuft_bis'] = time.strftime('%H:%M:%S', time.localtime(merk['ablauf']))
        bericht['art'] = merk.get('art')
    return bericht


def runter():
    """Tunnel beenden und alles aufraeumen."""
    _sh(['wg-quick', 'down', WG_IF])
    _sh(['ip', 'rule', 'del', 'fwmark', FW_MARK, 'table', TABELLE], sudo=True)
    _sh(['ip', 'route', 'flush', 'table', TABELLE], sudo=True)
    _merk({})
    _log('Tunnel beendet')
    return not _ist_oben()


def hoch(config_pfad, minuten=ABLAUF_MINUTEN, art='voll'):
    """Tunnel starten. Rueckgabe: (ok, meldung)."""
    if not os.path.exists(config_pfad):
        return False, 'Konfigurationsdatei nicht gefunden: %s' % config_pfad
    if art not in ('voll', 'gezielt'):
        art = 'voll'
    if _ist_oben():
        return True, 'Tunnel laeuft bereits.'
    # Konfiguration uebernehmen und absichern
    rc, aus = _sh(['mkdir', '-p', WG_DIR])
    if rc != 0:
        return False, 'Konnte %s nicht anlegen: %s' % (WG_DIR, aus[:120])
    try:
        with open(config_pfad) as f:
            inhalt = f.read()
    except Exception as e:
        return False, 'Konfiguration nicht lesbar: %s' % e
    if '[Interface]' not in inhalt:
        return False, 'Das sieht nicht nach einer WireGuard-Konfiguration aus.'
    if art == 'gezielt' and 'Table' not in inhalt:
        inhalt = inhalt.replace('[Interface]', '[Interface]\nTable = off', 1)
    rc, aus = _sh(['tee', WG_CONF], sudo=True) if False else (0, '')
    # schreiben mit sudo
    p = subprocess.run(['sudo', '-n', 'bash', '-c', 'cat > %s && chmod 600 %s && chown root:root %s'
                        % (WG_CONF, WG_CONF, WG_CONF)],
                       input=inhalt, capture_output=True, text=True, timeout=20)
    if p.returncode != 0:
        return False, 'Konfiguration konnte nicht geschrieben werden: %s' % (p.stderr or '')[:120]

    rc, aus = _sh(['wg-quick', 'up', WG_IF], timeout=60)
    if rc != 0:
        _sh(['wg-quick', 'down', WG_IF])
        _log('Start fehlgeschlagen: %s' % aus[:200])
        return False, 'Tunnel kam nicht hoch: %s' % aus[:200]

    if art == 'gezielt':
        _sh(['ip', 'route', 'add', 'default', 'dev', WG_IF, 'table', TABELLE])
        _sh(['ip', 'rule', 'add', 'fwmark', FW_MARK, 'table', TABELLE])

    ablauf = time.time() + float(minuten) * 60
    _merk({'start': time.time(), 'ablauf': ablauf, 'art': art, 'config': config_pfad})
    _log('Tunnel gestartet (%s), faellt um %s' %
         (art, time.strftime('%H:%M:%S', time.localtime(ablauf))))
    return True, 'Tunnel laeuft (%s), schaltet sich um %s ab, wenn nicht bestaetigt.' % (
        art, time.strftime('%H:%M:%S', time.localtime(ablauf)))


def bestaetigen(minuten=ABLAUF_MINUTEN):
    """Laufzeit verlaengern — der Waechter schaltet nicht ab."""
    merk = _merk()
    if not merk.get('start'):
        return False, 'Es laeuft kein Tunnel.'
    merk['ablauf'] = time.time() + float(minuten) * 60
    _merk(merk)
    return True, 'Laufzeit bis %s verlaengert.' % time.strftime('%H:%M', time.localtime(merk['ablauf']))


def waechter():
    """Vom systemd-Timer aufgerufen: schaltet ab, wenn die Zeit abgelaufen ist."""
    merk = _merk()
    if not merk.get('ablauf'):
        return 'nichts zu tun'
    if time.time() < float(merk['ablauf']):
        return 'laeuft noch'
    runter()
    return 'abgeschaltet (Zeit abgelaufen)'


if __name__ == '__main__':
    befehl = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if befehl == 'status':
        print(json.dumps(status(), ensure_ascii=False, indent=1))
    elif befehl == 'hoch' and len(sys.argv) > 2:
        minuten = ABLAUF_MINUTEN
        art = 'voll'
        for i, a in enumerate(sys.argv):
            if a == '--minuten' and i + 1 < len(sys.argv):
                minuten = int(sys.argv[i + 1])
            if a == '--art' and i + 1 < len(sys.argv):
                art = sys.argv[i + 1]
        ok, meldung = hoch(sys.argv[2], minuten, art)
        print(('OK: ' if ok else 'FEHLER: ') + meldung)
        sys.exit(0 if ok else 1)
    elif befehl == 'bestaetigen':
        print(bestaetigen()[1])
    elif befehl == 'runter':
        print('beendet' if runter() else 'war nicht aktiv')
    elif befehl == 'waechter':
        print(waechter())
    else:
        print(__doc__)
