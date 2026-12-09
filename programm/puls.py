#!/usr/bin/env python3
"""Puls: PIpix wacht von allein auf, schaut nach dem Rechten und meldet sich NUR bei Bedarf.

  ~/.config/pipix/PULS.md    Checkliste in Alltagssprache (darf man frei aendern)
  ~/.config/pipix/puls.json  Takt, Ruhezeit, Modell, letzter Stand

Sparsam (auch fuer alte Hardware und kleine Budgets):
  1. Messwerte werden lokal gesammelt, ganz ohne Modell.
  2. Hat sich seit dem letzten Puls nichts Wesentliches geaendert, gibt es KEINEN Modellaufruf.
  3. Sonst ein einziger kurzer Aufruf ohne Werkzeuge. Antwort "OK" = Stille.
  4. Dasselbe wird fruehestens nach 12 Stunden wiederholt.
Der Puls fuehrt nichts aus und veraendert nichts. Ist kein Modell erreichbar,
meldet er lokale Warnungen trotzdem.

CLI:  puls.py [--jetzt | --werte | --status]
"""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time

ORDNER = os.path.expanduser('~/.config/pipix')
DATEI = os.path.join(ORDNER, 'puls.json')
CHECKLISTE = os.path.join(ORDNER, 'PULS.md')
STANDARD = {'aktiv': True, 'minuten': 30, 'ruhe': '23-7', 'modell': None}
WIEDERHOLUNG_S = 12 * 3600
DIENSTE = ('pipix-telegram', 'pipix-display')

CHECKLISTE_STANDARD = """# PIpix Puls
Was soll ich regelmaessig pruefen? Eine Zeile pro Punkt, einfach in Alltagssprache.

- Melde dich, wenn das Geraet zu heiss wird, zu wenig Strom bekommt oder Platte/RAM knapp werden.
- Melde dich, wenn ein Dienst ausgefallen ist oder dauernd neu startet.
- Erinnere mich an ueberfaellige Aufgaben.
"""


# --- Einstellungen ------------------------------------------------------------
def lade():
    d = dict(STANDARD)
    try:
        with open(DATEI, encoding='utf-8') as f:
            d.update(json.load(f))
    except Exception:
        pass
    return d


def speichere(d):
    os.makedirs(ORDNER, exist_ok=True)
    tmp = DATEI + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATEI)


def checkliste():
    try:
        with open(CHECKLISTE, encoding='utf-8', errors='replace') as f:
            return f.read(4000)
    except FileNotFoundError:
        try:
            os.makedirs(ORDNER, exist_ok=True)
            with open(CHECKLISTE, 'w', encoding='utf-8') as f:
                f.write(CHECKLISTE_STANDARD)
        except Exception:
            pass
    except Exception:
        pass
    return CHECKLISTE_STANDARD


def in_ruhe(ruhe, jetzt=None):
    """'23-7' = zwischen 23 und 7 Uhr still. Leer/aus = nie."""
    try:
        a, b = [int(x) % 24 for x in str(ruhe).split('-')]
    except Exception:
        return False
    h = time.localtime(jetzt or time.time()).tm_hour
    if a == b:
        return False
    return a <= h < b if a < b else (h >= a or h < b)


def faellig(jetzt=None):
    jetzt = jetzt or time.time()
    d = lade()
    if not d.get('aktiv') or in_ruhe(d.get('ruhe'), jetzt):
        return False
    return jetzt - float(d.get('zuletzt') or 0) >= max(5, int(d.get('minuten') or 30)) * 60


# --- Messwerte ----------------------------------------------------------------
def _befehl(*argv):
    try:
        return subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15,
                              universal_newlines=True).stdout.strip()
    except Exception:
        return ''


def _lies(pfad):
    try:
        with open(pfad) as f:
            return f.read()
    except Exception:
        return ''


def werte():
    """(Zeilen fuer das Modell, Warnungen {schluessel: text}). Nur lesend, kein Modell."""
    zeilen, warn = [], {}
    t = _lies('/sys/class/thermal/thermal_zone0/temp').strip()
    if t.isdigit():
        grad = int(t) // 1000
        zeilen.append('CPU-Temperatur: %d°C' % grad)
        if grad >= 75:
            warn['hitze'] = 'CPU ist %d°C heiss' % grad
    th = _befehl('vcgencmd', 'get_throttled')
    if '=' in th:
        try:
            bits = int(th.split('=')[1], 16)
            if bits & 0x1:
                warn['strom'] = 'Unterspannung JETZT (Netzteil/Kabel zu schwach)'
            if bits & 0x4:
                warn['drossel'] = 'CPU wird gerade gedrosselt'
            zeilen.append('Strom: ' + ('Unterspannung jetzt' if bits & 0x1 else
                                       'ok (seit Start schon einmal Unterspannung)' if bits & 0x10000 else 'ok'))
        except ValueError:
            pass
    try:
        du = shutil.disk_usage('/')
        voll = int(100 * du.used / du.total)
        zeilen.append('Platte: %d%% belegt, %.1f GB frei' % (voll, du.free / 1e9))
        if voll >= 90:
            warn['platte'] = 'Platte zu %d%% voll' % voll
    except Exception:
        pass
    mem = {}
    for z in _lies('/proc/meminfo').splitlines():
        k, _, v = z.partition(':')
        if v.split():
            mem[k] = int(v.split()[0])
    if 'MemAvailable' in mem:
        frei = mem['MemAvailable'] // 1024
        zeilen.append('RAM: %d von %d MB verfuegbar' % (frei, mem.get('MemTotal', 0) // 1024))
        if frei < 80:
            warn['ram'] = 'Nur noch %d MB RAM frei' % frei
    kaputt = []
    for zustand in ('failed', 'activating'):      # activating = haengt in der Neustart-Schleife
        for z in _befehl('systemctl', 'list-units', '--type=service', '--state=' + zustand,
                         '--no-legend', '--plain').splitlines():
            teile = z.split()
            if teile and (zustand == 'failed' or 'auto-restart' in teile):
                kaputt.append((teile[0], 'ausgefallen' if zustand == 'failed' else 'startet dauernd neu'))
    for name, art in kaputt[:6]:
        warn['dienst:' + name] = 'Dienst %s %s' % (name, art)
    for name in DIENSTE:
        if shutil.which('systemctl'):
            stand = _befehl('systemctl', 'is-active', name)
            if stand and stand != 'active':
                warn['dienst:' + name] = 'Eigener Dienst %s ist %s' % (name, stand)
    zeilen.append('Dienste mit Problem: ' + (', '.join('%s (%s)' % k for k in kaputt[:6]) or 'keine'))
    for text, wann in _aufgaben():
        zeilen.append('Offene Aufgabe: %s%s' % (text, wann))
        if 'ueberfaellig' in wann:
            warn['aufgabe:' + text[:40]] = 'Ueberfaellig: ' + text
    return zeilen, warn


def _aufgaben(limit=8):
    pfad = os.path.join(ORDNER, 'erinnerung.db')
    if not os.path.exists(pfad):
        return []
    try:
        c = sqlite3.connect(pfad, timeout=5)
        rows = c.execute('SELECT text, faellig FROM aufgaben WHERE erledigt IS NULL '
                         'ORDER BY (faellig IS NULL), faellig LIMIT ?', (limit,)).fetchall()
        c.close()
    except Exception:
        return []
    aus = []
    for text, f in rows:
        wann = ''
        if isinstance(f, (int, float)) and f > 0:
            wann = ' (%s %s)' % ('ueberfaellig seit' if f < time.time() else 'faellig',
                                 time.strftime('%d.%m. %H:%M', time.localtime(f)))
        aus.append((' '.join(str(text).split())[:120], wann))
    return aus


# --- Der Puls -------------------------------------------------------------------
PROMPT = """Du bist PIpix und machst deinen stillen Kontrollgang auf einem kleinen Raspberry Pi.

Checkliste des Besitzers:
{liste}

Aktuelle Messwerte ({zeit}):
{werte}

Lokal erkannte Warnungen:
{warn}

Regeln:
- Gibt es nach der Checkliste NICHTS, was den Besitzer jetzt interessieren muss, antworte exakt: OK
- Sonst: hoechstens 4 kurze Zeilen auf Deutsch, das Wichtigste zuerst, mit konkretem naechstem Schritt.
- Nur was in den Messwerten steht. Nichts erfinden, keine Befehle ausfuehren, keine Einleitung."""


def _fingerabdruck(zeilen, warn, liste):
    """Aendert sich nur bei Wesentlichem — nicht bei jedem Grad oder MB."""
    wesentlich = [sorted(warn), [z for z in zeilen if z.startswith('Offene Aufgabe')], liste,
                  time.strftime('%Y-%m-%d')]
    return hashlib.sha1(json.dumps(wesentlich, ensure_ascii=False).encode('utf-8')).hexdigest()


def _llm_standard(prompt, modell=None):
    import anbieter
    return anbieter.text(prompt, frist=90, modell=modell or anbieter.lernmodell())


def pulsen(llm=None, erzwingen=False):
    """Ein Kontrollgang. Gibt die Meldung zurueck oder '' (Stille)."""
    d = lade()
    liste = checkliste()
    zeilen, warn = werte()
    abdruck = _fingerabdruck(zeilen, warn, liste)
    jetzt = time.time()
    d['zuletzt'] = jetzt
    if not erzwingen and abdruck == d.get('abdruck') and jetzt - float(d.get('abdruck_ts') or 0) < WIEDERHOLUNG_S:
        d['ergebnis'] = 'unveraendert'
        speichere(d)
        return ''
    prompt = PROMPT.format(liste=liste, zeit=time.strftime('%d.%m. %H:%M'), werte='\n'.join(zeilen),
                           warn='\n'.join('- ' + w for w in warn.values()) or '(keine)')
    ohne_modell = False
    try:
        antwort = (llm or (lambda p: _llm_standard(p, d.get('modell'))))(prompt).strip()
    except Exception:
        ohne_modell = True
        antwort = '\n'.join(warn.values()) or 'OK'
    if not antwort or antwort.strip(' .!*`"').upper() == 'OK':
        meldung = ''
    else:
        meldung = antwort[:900]
    d.update({'abdruck': abdruck, 'abdruck_ts': jetzt,
              'ergebnis': ('gemeldet' if meldung else 'alles ok') + (' (ohne Modell)' if ohne_modell else '')})
    if meldung:
        d['letzte_meldung'] = meldung
        d['gemeldet_ts'] = jetzt
    speichere(d)
    return meldung


def status_text():
    d = lade()
    if not d.get('aktiv'):
        return 'Puls ist AUS.'
    zuletzt = d.get('zuletzt')
    t = 'Puls alle %d min, Ruhe %s' % (int(d.get('minuten') or 30), d.get('ruhe') or 'keine')
    if zuletzt:
        t += ' · zuletzt %s (%s)' % (time.strftime('%d.%m. %H:%M', time.localtime(zuletzt)),
                                     d.get('ergebnis', '?'))
    if d.get('letzte_meldung'):
        t += '\nLetzte Meldung %s:\n%s' % (time.strftime('%d.%m. %H:%M', time.localtime(d.get('gemeldet_ts', 0))),
                                          d['letzte_meldung'])
    return t


def main(a):
    if a and a[0] == '--werte':
        zeilen, warn = werte()
        print('\n'.join(zeilen))
        print('Warnungen:', ', '.join(warn.values()) or 'keine')
    elif a and a[0] == '--jetzt':
        print(pulsen(erzwingen=True) or 'OK — nichts zu melden.')
    else:
        checkliste()
        print(status_text())
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
