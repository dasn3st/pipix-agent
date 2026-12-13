"""Projekte: ein Ordner unter ~/projekte, darin Dateien schreiben, aendern und ausfuehren.

Geschrieben wird nur im Projektordner. Befehle laufen abgeschottet (bwrap): ohne Netz, das
Benutzerverzeichnis ist leer bis auf das Projekt, Schluessel sind ausgeblendet."""
import json
import os
import re
import signal
import subprocess
import tempfile

import abschottung

ORT = os.environ.get('PIPIX_PROJEKTE') or os.path.expanduser('~/projekte')
MERKER = os.path.join(abschottung.CONF, 'projekt.json')
NAMEN = ('projekt_starten', 'datei_schreiben', 'datei_aendern', 'datei_lesen', 'projekt_befehl')


def schemas():
    def t(name, text, pflicht, **felder):
        return {'type': 'function', 'function': {'name': name, 'description': text, 'parameters': {
            'type': 'object', 'required': pflicht,
            'properties': {k: {'type': 'string', 'description': v} for k, v in felder.items()}}}}
    return [
        t('projekt_starten', 'Projektordner unter ~/projekte anlegen oder ein vorhandenes Projekt oeffnen. Immer zuerst, '
          'wenn etwas gebaut, programmiert oder in Dateien abgelegt werden soll.', ['name'], name='Kurzer Ordnername'),
        t('datei_schreiben', 'Datei im offenen Projekt neu schreiben (ganzer Inhalt).', ['pfad', 'inhalt'],
          pfad='Pfad relativ zum Projekt', inhalt='Vollstaendiger Dateiinhalt'),
        t('datei_aendern', 'Eine Stelle in einer Projektdatei ersetzen. "alt" muss genau einmal vorkommen.',
          ['pfad', 'alt', 'neu'], pfad='Pfad relativ zum Projekt', alt='Vorhandener Text', neu='Neuer Text'),
        t('datei_lesen', 'Projektdatei lesen.', ['pfad'], pfad='Pfad relativ zum Projekt', ab_zeile='Ab welcher Zeile'),
        t('projekt_befehl', 'Befehl im Projektordner ausfuehren (bauen, testen, ansehen). Ohne Netz, ohne sudo, '
          'hoechstens 120 s, keine dauerhaft laufenden Server.', ['befehl'], befehl='Shell-Befehl')]


def aktiv():
    try:
        with open(MERKER) as f:
            d = os.path.join(ORT, json.load(f)['name'])
        return d if os.path.isdir(d) and not os.path.islink(d) else ''
    except Exception:
        return ''


def _liste(d):
    aus = []
    for wurzel, ordner, dateien in os.walk(d):
        ordner[:] = sorted(o for o in ordner if o not in ('.git', '__pycache__', 'node_modules'))
        aus += [os.path.relpath(os.path.join(wurzel, n), d) for n in sorted(dateien)]
        if len(aus) > 80:
            return aus[:80] + ['...']
    return aus


def starten(name):
    name = re.sub(r'[^A-Za-z0-9._-]+', '-', str(name).strip()).strip('.-')[:50]
    if not name:
        return 'Fehler: Name fehlt.'
    d = os.path.join(ORT, name)
    if os.path.islink(d):
        return 'Fehler: %s ist eine Verknuepfung.' % name
    neu = not os.path.isdir(d)
    os.makedirs(d, exist_ok=True)
    os.makedirs(abschottung.CONF, exist_ok=True)
    with open(MERKER, 'w') as f:
        json.dump({'name': name}, f)
    return 'Projekt %s: %s\n%s' % ('angelegt' if neu else 'geoeffnet', d, '\n'.join(_liste(d)) or '(noch leer)')


def _pfad(pfad):
    """Voller Pfad, nur wenn er wirklich im offenen Projekt liegt."""
    d = aktiv()
    if not d:
        raise ValueError('Kein Projekt offen. Erst projekt_starten.')
    ziel = os.path.realpath(os.path.join(d, str(pfad or '')))
    if not ziel.startswith(os.path.realpath(d) + os.sep):
        raise ValueError('Pfad liegt ausserhalb des Projekts.')
    return ziel


def _befehl(befehl):
    d = aktiv()
    if not d:
        return 'Kein Projekt offen. Erst projekt_starten.'
    if not abschottung.bereit():
        return 'Befehle gehen hier nicht: die Abschottung (bwrap) fehlt.'
    heim = abschottung.HEIM
    a = ['bwrap', '--die-with-parent', '--new-session', '--unshare-net', '--unshare-pid', '--ro-bind', '/', '/',
         '--dev', '/dev', '--proc', '/proc', '--tmpfs', '/tmp', '--tmpfs', '/run', '--tmpfs', heim]
    for p in abschottung.GEHEIM_ORDNER:
        if os.path.isdir(p) and not p.startswith(heim + os.sep):
            a += ['--tmpfs', p]
    for p in abschottung.GEHEIM_DATEIEN:
        if os.path.isfile(p) and not p.startswith(heim + os.sep):
            a += ['--ro-bind', '/dev/null', p]
    a += ['--bind', d, d, '--chdir', d, '--clearenv', '--setenv', 'PATH', '/usr/local/bin:/usr/bin:/bin',
          '--setenv', 'HOME', d, '--setenv', 'LANG', 'C.UTF-8', '--', 'bash', '-c', befehl]
    with tempfile.TemporaryFile('w+b') as aus:
        p = subprocess.Popen(a, stdout=aus, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            code = p.wait(120)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            code = 'Zeitlimit'
        aus.seek(max(0, aus.seek(0, 2) - 4000))
        text = aus.read().decode(errors='replace').strip()
    abschottung.notiere('projekt', befehl[:500], code)
    return 'Ende %s\n%s' % (code, text or '(keine Ausgabe)')


def werkzeug(name, args):
    try:
        if name == 'projekt_starten':
            return starten(args.get('name', ''))
        if name == 'projekt_befehl':
            return _befehl(str(args.get('befehl', '')))
        ziel = _pfad(args.get('pfad'))
        if name == 'datei_lesen':
            with open(ziel, encoding='utf-8', errors='replace') as f:
                zeilen = f.read(400000).split('\n')
            ab = max(1, int(args.get('ab_zeile') or 1))
            text = '\n'.join(zeilen[ab - 1:])
            return text if len(text) <= 4800 else text[:4700] + '\n… weiter ab Zeile %d' % (ab + text[:4700].count('\n'))
        if name == 'datei_schreiben':
            inhalt = str(args.get('inhalt', ''))
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
        else:
            with open(ziel, encoding='utf-8') as f:
                vorher = f.read()
            alt = str(args.get('alt', ''))
            if not alt or vorher.count(alt) != 1:
                return 'Fehler: "alt" kommt %d-mal vor, noetig ist genau einmal.' % (vorher.count(alt) if alt else 0)
            inhalt = vorher.replace(alt, str(args.get('neu', '')))
        with open(ziel, 'w', encoding='utf-8') as f:
            f.write(inhalt)
        return 'Geschrieben: %s (%d Zeichen)' % (ziel, len(inhalt))
    except (OSError, ValueError) as e:
        return 'Fehler: %s' % e
