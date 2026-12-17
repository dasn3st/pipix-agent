#!/usr/bin/env python3
"""Schluessel fuer laptop-zugang.sh freischalten. Er darf NUR den Tunnel fuer die Browser-Fernbedienung
aufbauen: keine Shell, keine Befehle, kein Zugriff auf andere Dienste des Pi.

  python3 zugang.py --erlauben 'ssh-ed25519 AAAA... pipix-zugang'
  python3 zugang.py --entziehen       (alle Zugangsschluessel wieder weg)
  python3 zugang.py                   (zeigt, ob einer freigeschaltet ist)"""
import os
import re
import sys

DATEI = os.path.join(os.path.expanduser('~'), '.ssh', 'authorized_keys')
MARKE = 'pipix-zugang'
REGELN = ('restrict,port-forwarding,permitlisten="127.0.0.1:9223",permitlisten="127.0.0.1:9224",permitopen="127.0.0.1:1",'
          'command="echo Dieser Schluessel darf nur den PIpix-Tunnel aufbauen."')


def _zeilen():
    try:
        with open(DATEI, encoding='utf-8') as f:
            return f.read().splitlines()
    except FileNotFoundError:
        return []


def _schreiben(zeilen):
    os.makedirs(os.path.dirname(DATEI), mode=0o700, exist_ok=True)
    with open(DATEI + '.neu', 'w', encoding='utf-8') as f:
        f.write(''.join(z + '\n' for z in zeilen))
    os.chmod(DATEI + '.neu', 0o600)
    os.replace(DATEI + '.neu', DATEI)


def erlauben(schluessel):
    m = re.fullmatch(r'\s*(ssh-ed25519 [A-Za-z0-9+/]{68}={0,2})(?:\s+\S+)?\s*', str(schluessel))
    if not m:
        return 'Das sieht nicht nach dem Schluessel aus laptop-zugang.sh aus (ssh-ed25519 ...).'
    zeilen = _zeilen()
    if any(m.group(1) in z for z in zeilen):
        return 'Dieser Schluessel steht schon drin. An seinen Rechten aendere ich nichts.'
    _schreiben(zeilen + ['%s %s %s' % (REGELN, m.group(1), MARKE)])
    return 'Freigeschaltet. Jetzt auf dem Rechner laptop-zugang.sh starten.'


def entziehen():
    zeilen = _zeilen()
    rest = [z for z in zeilen if not (z.startswith('restrict,') and z.endswith(' ' + MARKE))]
    _schreiben(rest)
    return '%d Zugangsschluessel entfernt.' % (len(zeilen) - len(rest))


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--erlauben':
        print(erlauben(' '.join(sys.argv[2:])))
    elif sys.argv[1:] == ['--entziehen']:
        print(entziehen())
    else:
        n = sum(1 for z in _zeilen() if z.endswith(' ' + MARKE))
        print('%d Zugangsschluessel freigeschaltet.' % n if n else 'Kein Zugangsschluessel freigeschaltet.')
