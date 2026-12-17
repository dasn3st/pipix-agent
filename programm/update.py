#!/usr/bin/env python3
"""PIpix aktualisieren, mit Sicherung und Ruecknahme. Nur Standardbibliothek.

  pipix update                   neuen Stand von GitHub holen und einspielen
  pipix update --pruefen         nur nachsehen, ob es etwas Neues gibt
  pipix update --zurueck         das letzte Update zuruecknehmen
  pipix update --sichern         deine Daten (Gedaechtnis, Skills, Schluessel) in eine Datei packen
  pipix update --daten-zurueck DATEI
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request

REPO = 'dasn3st/pipix-agent'
ZIEL = os.environ.get('PIPIX_ZIEL') or os.path.dirname(os.path.abspath(__file__))
CONF = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
SICHER = os.environ.get('PIPIX_SICHERUNGEN') or os.path.expanduser('~/.pipix-backups')
DIENSTE = ('pipix-telegram', 'pipix-berichte', 'pipix-team', 'pipix-echo', 'pipix-antouch', 'pipix-display', 'pipix-web')
ENDUNGEN = ('.py', '.json', '.sh', '.html', '.service', '.timer', '.png', '.gif', '.ppm', '.svg')


def _lese(name, sonst):
    try:
        with open(os.path.join(CONF, name), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return sonst


def _schreibe(name, d):
    os.makedirs(CONF, exist_ok=True)
    pfad = os.path.join(CONF, name)
    with open(pfad + '.neu', 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(pfad + '.neu', pfad)


def melde(text, fertig=True):
    """Ausgabe fuers Terminal und Stand fuer den Maschinenraum."""
    print(text, flush=True)
    _schreibe('update.json', {'ts': time.time(), 'meldung': text, 'laeuft': not fertig})
    return text


def version():
    return _lese('version.json', {})


def _netz(url, kopf=None):
    anfrage = urllib.request.Request(url, headers=dict({'User-Agent': 'pipix-update'}, **(kopf or {})))
    with urllib.request.urlopen(anfrage, timeout=120) as r:
        return r.read(60 * 1024 * 1024)


def neuester():
    """(commit, titel) des neuesten Stands."""
    d = json.loads(_netz('https://api.github.com/repos/%s/commits/main' % REPO))
    return d['sha'], d['commit']['message'].split('\n')[0][:200]


def paket(sha):
    return _netz('https://codeload.github.com/%s/tar.gz/%s' % (REPO, sha))


def dateien(roh):
    """{Zielname: Inhalt} aus dem Paket: programm/ und install.sh. Alles andere bleibt aussen vor."""
    aus = {}
    with tarfile.open(fileobj=io.BytesIO(roh), mode='r:gz') as tar:
        for m in tar.getmembers():
            teile = m.name.split('/')[1:]                   # erster Teil: "pipix-agent-<commit>"
            if not m.isfile() or not teile or any(t in ('', '.', '..') or t.startswith('.') for t in teile):
                continue
            if teile == ['install.sh']:
                name = 'install.sh'
            elif teile[0] == 'programm' and len(teile) > 1 and teile[-1].endswith(ENDUNGEN):
                name = '/'.join(teile[1:])
            else:
                continue
            aus[name] = tar.extractfile(m).read()
    return aus


def pruefe(neu):
    """Nichts einspielen, was schon beim Uebersetzen scheitert."""
    if 'bot.py' not in neu or 'update.py' not in neu:
        raise ValueError('Paket unvollstaendig')
    for name, inhalt in neu.items():
        if name.endswith('.py'):
            compile(inhalt, name, 'exec')


def laufende():
    if os.environ.get('PIPIX_OHNE_DIENSTE'):
        return []
    return [d for d in DIENSTE if subprocess.run(['systemctl', 'is-active', '--quiet', d]).returncode == 0]


def neustart(dienste):
    for d in dienste:
        subprocess.run(['sudo', '-n', 'systemctl', 'restart', d], timeout=90)


def gesund(dienste):
    """Laufen nach dem Neustart noch alle? Ein kaputtes Programm faellt in den ersten Sekunden um."""
    if not dienste:
        return True
    start = {}
    for runde in range(5):
        time.sleep(5)
        for d in dienste:
            aus = subprocess.run(['systemctl', 'show', d, '-p', 'ActiveState', '-p', 'NRestarts'],
                                 capture_output=True, text=True).stdout
            werte = dict(z.split('=', 1) for z in aus.split() if '=' in z)
            if runde and werte.get('ActiveState') != 'active':
                return False
            if start.setdefault(d, werte.get('NRestarts')) != werte.get('NRestarts'):
                return False
    return True


def _setze(name, inhalt):
    pfad = os.path.join(ZIEL, name)
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad + '.neu', 'wb') as f:
        f.write(inhalt)
    if os.path.exists(pfad):
        shutil.copymode(pfad, pfad + '.neu')
    elif name.endswith('.sh') or name == 'pipix_cli.py':
        os.chmod(pfad + '.neu', 0o755)
    os.replace(pfad + '.neu', pfad)


def _alt(name):
    try:
        with open(os.path.join(ZIEL, name), 'rb') as f:
            return f.read()
    except OSError:
        return None


def einspielen(neu, sha):
    """Geaenderte Dateien sichern und ersetzen. Faellt ein Dienst um, kommt alles zurueck."""
    anders = [n for n, i in neu.items() if _alt(n) != i]
    if not anders:
        _schreibe('version.json', {'commit': sha, 'ts': time.time()})
        return melde('Schon auf dem neuesten Stand.')
    ordner = os.path.join(SICHER, time.strftime('%Y%m%d-%H%M%S') + '-update')
    os.makedirs(ordner, mode=0o700)
    neue_dateien = [n for n in anders if _alt(n) is None]
    for n in anders:
        if n not in neue_dateien:
            ziel = os.path.join(ordner, n)
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            shutil.copy2(os.path.join(ZIEL, n), ziel)
    with open(os.path.join(ordner, 'stand.json'), 'w', encoding='utf-8') as f:
        json.dump({'neu': neue_dateien, 'geaendert': [n for n in anders if n not in neue_dateien],
                   'version': version()}, f)
    dienste = laufende()
    system = [n for n in anders if n == 'install.sh' or n.startswith('systemd/')]
    for n in anders:
        _setze(n, neu[n])
    melde('%d Dateien ersetzt, starte die Dienste neu …' % len(anders), False)
    neustart(dienste)
    if not gesund(dienste):
        _wiederherstellen(ordner)
        neustart(dienste)
        return melde('Update fehlgeschlagen: ein Dienst ist nicht gestartet. Der alte Stand ist wieder da.')
    _schreibe('version.json', {'commit': sha, 'ts': time.time()})
    hinweis = ' Dienste oder Systempakete haben sich geändert: bitte einmal „sh %s/install.sh“ ausführen.' % ZIEL
    return melde('Aktualisiert, %d Dateien.%s' % (len(anders), hinweis if system else ''))


def _wiederherstellen(ordner):
    with open(os.path.join(ordner, 'stand.json'), encoding='utf-8') as f:
        stand = json.load(f)
    for n in stand['geaendert']:
        with open(os.path.join(ordner, n), 'rb') as f:
            _setze(n, f.read())
    for n in stand['neu']:
        try:
            os.remove(os.path.join(ZIEL, n))
        except OSError:
            pass
    return stand


def zurueck():
    try:
        alle = sorted(o for o in os.listdir(SICHER) if o.endswith('-update'))
    except OSError:
        alle = []
    if not alle:
        return melde('Es gibt kein Update, das ich zurücknehmen könnte.')
    ordner = os.path.join(SICHER, alle[-1])
    dienste = laufende()
    stand = _wiederherstellen(ordner)
    _schreibe('version.json', stand.get('version') or {})
    os.rename(ordner, ordner + '-zurueckgenommen')
    neustart(dienste)
    return melde('Letztes Update zurückgenommen.')


def sichern():
    """Alles Persoenliche in eine Datei, nur fuer den eigenen Benutzer lesbar."""
    os.makedirs(SICHER, mode=0o700, exist_ok=True)
    pfad = os.path.join(SICHER, 'daten-%s.tar.gz' % time.strftime('%Y%m%d-%H%M%S'))
    weg = ('lauf', 'inbox', 'eingang', 'backups')
    with open(os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f, \
            tarfile.open(fileobj=f, mode='w:gz') as tar:
        tar.add(CONF, 'pipix', filter=lambda m: None if m.name.split('/')[1:2] and m.name.split('/')[1] in weg else m)
    melde('Gesichert: %s (%d KB). Enthält deine Schlüssel, also nicht weitergeben.' % (pfad, os.path.getsize(pfad) // 1024 + 1))
    return pfad


def daten_zurueck(pfad):
    vorher = sichern()
    with tarfile.open(pfad, 'r:gz') as tar:
        for m in tar.getmembers():
            teile = m.name.split('/')
            if not m.isfile() or teile[0] != 'pipix' or '..' in teile:
                continue
            ziel = os.path.join(CONF, *teile[1:])
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            with open(os.open(ziel, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'wb') as f:
                f.write(tar.extractfile(m).read())
    neustart(laufende())
    return melde('Daten zurückgespielt. Der Stand davor liegt in %s.' % vorher)


def pruefen():
    sha, titel = neuester()
    da = version().get('commit')
    if sha == da:
        return melde('Schon auf dem neuesten Stand (%s).' % sha[:7])
    return melde('Neuer Stand verfügbar: %s · %s' % (sha[:7], titel))


def aktualisieren():
    melde('Hole den neuesten Stand …', False)
    sha, _titel = neuester()
    neu = dateien(paket(sha))
    pruefe(neu)
    return einspielen(neu, sha)


def main(args):
    try:
        if not args:
            aktualisieren()
        elif args == ['--pruefen']:
            pruefen()
        elif args == ['--zurueck']:
            zurueck()
        elif args == ['--sichern']:
            sichern()
        elif len(args) == 2 and args[0] == '--daten-zurueck':
            daten_zurueck(args[1])
        else:
            print(__doc__)
            return 2
    except Exception as e:
        melde('Hat nicht geklappt: %s: %s' % (type(e).__name__, str(e)[:160]))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
