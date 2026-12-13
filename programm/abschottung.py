#!/usr/bin/env python3
"""Abschottung: Befehle, die ohne deine Bestaetigung laufen, sehen das System nur lesend und keine Schluessel.

Zonen
  lesen     alles schreibgeschuetzt, Schluessel unsichtbar, eigenes /tmp, keine Sitzungs-Sockets
  wurzel    wie lesen, als root, aber nur mit den Rechten zum Nachsehen (arp-scan, dmesg ...)
  schreiben Automodus: nur im eigenen Ordner schreiben, Programm, Einstellungen und Autostart bleiben fest
Bestaetigte Befehle laufen wie bisher. Jeder Befehl steht im Protokoll (befehle.jsonl).
Grenzen: das Netz bleibt offen, und Dienste, die ueber D-Bus erreichbar sind, erreicht man auch von innen."""
import json
import os
import subprocess
import time

HEIM = os.path.expanduser('~')
CONF = os.environ.get('PIPIX_CONF') or os.path.join(HEIM, '.config', 'pipix')
HIER = os.path.dirname(os.path.abspath(__file__))
PROTOKOLL = os.path.join(CONF, 'befehle.jsonl')
GEHEIM_ORDNER = [os.path.join(HEIM, p) for p in ('.ssh', '.gnupg', '.aws', '.config/pipix/vpn', '.config/pipix/browser-profil', '.config/pipix/desktop')] + \
    ['/etc/wireguard', '/etc/NetworkManager/system-connections', '/etc/ssh']
GEHEIM_DATEIEN = [os.path.join(CONF, n) for n in ('geheim.json', 'deepgram.key', 'google.json', 'github.json',
                  'anbieter.json', 'mcp.json', 'web.json', 'web-sitzungen.json', 'web-tls.key', 'team.json', 'echo.json', 'tokens.json', 'kalender-quellen.json', 'browser_konten.json')] + \
    [os.path.join(HEIM, n) for n in ('.netrc', '.git-credentials', '.Xauthority', '.bash_history')] + \
    ['/etc/wpa_supplicant/wpa_supplicant.conf', '/etc/shadow', '/etc/gshadow']
NUR_LESEN = [os.path.join(HEIM, p) for p in ('.config', '.local', '.pipix-backups', '.bashrc', '.bash_aliases',
             '.profile', '.bash_logout', '.zshrc')]
ROOT_RECHTE = ('CAP_NET_RAW', 'CAP_NET_ADMIN', 'CAP_DAC_READ_SEARCH', 'CAP_SYSLOG')
_bereit = None


def eingeschaltet():
    try:
        with open(os.path.join(CONF, 'abschottung.json')) as f:
            return bool(json.load(f).get('an', True))
    except Exception:
        return True


def bereit():
    """Geht bwrap hier wirklich? Einmal ausprobiert, dann gemerkt."""
    global _bereit
    if _bereit is None:
        try:
            _bereit = subprocess.run(['bwrap', '--ro-bind', '/', '/', 'true'], capture_output=True,
                                     timeout=15).returncode == 0
        except Exception:
            _bereit = False
    return _bereit


def argv(befehl, zone):
    """Die Aufrufliste fuer einen Befehl in der Zone."""
    a = ['bwrap', '--die-with-parent', '--new-session', '--ro-bind', '/', '/', '--dev-bind', '/dev', '/dev']
    if zone == 'schreiben':
        a += ['--bind', HEIM, HEIM]
        for p in NUR_LESEN + [HIER]:
            if os.path.exists(p):
                a += ['--ro-bind', p, p]
    a += ['--tmpfs', '/tmp', '--tmpfs', '/run/user']
    for p in GEHEIM_ORDNER:
        if os.path.isdir(p):
            a += ['--tmpfs', p]
    for p in GEHEIM_DATEIEN:
        if os.path.isfile(p):
            a += ['--ro-bind', '/dev/null', p]
    for name in ('DISPLAY', 'XAUTHORITY', 'SSH_AUTH_SOCK', 'DBUS_SESSION_BUS_ADDRESS'):
        a += ['--unsetenv', name]
    if zone == 'wurzel':
        a += ['--tmpfs', '/run/systemd', '--tmpfs', '/run/dbus']     # root darf von hier keine Dienste steuern
        for r in ROOT_RECHTE:
            a += ['--cap-add', r]
        a = ['sudo', '-n'] + a
    return a + ['--', 'bash', '-c', befehl]


def ohne_sudo(befehl):
    c = befehl.strip()
    for vor in ('sudo -n ', 'sudo -S -p "" ', 'sudo '):
        if c.startswith(vor):
            return c[len(vor):].strip(), True
    return c, False


def notiere(zone, befehl, code):
    try:
        os.makedirs(CONF, exist_ok=True)
        zeile = json.dumps({'ts': time.time(), 'zone': zone, 'befehl': str(befehl)[:600], 'code': code},
                           ensure_ascii=False) + '\n'
        with open(os.open(PROTOKOLL, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), 'a', encoding='utf-8') as f:
            f.write(zeile)
        if os.path.getsize(PROTOKOLL) > 300_000:
            with open(PROTOKOLL, encoding='utf-8') as f:
                rest = f.readlines()[-200:]
            with open(PROTOKOLL, 'w', encoding='utf-8') as f:
                f.writelines(rest)
    except Exception:
        pass


def letzte(n=50):
    try:
        with open(PROTOKOLL, encoding='utf-8') as f:
            return [json.loads(z) for z in f.readlines()[-n:]][::-1]
    except Exception:
        return []
