#!/usr/bin/env python3
"""PIpix im Terminal — mit demselben Agenten reden wie per Sprache und Display.

Aufruf (per SSH auf dem Pi):  pipix            interaktiv
                              pipix "frage"    eine Frage, Antwort, Ende

Kein zweiter Agent: Die CLI legt Auftraege in die Inbox des laufenden Bots
(~/.config/pipix/inbox) und liest Fortschritt und Antwort aus activity.log und
state.json. Gedaechtnis, Verlauf, Modell und Stufe sind dieselben wie beim Echo.

Einstellungen (/modell, /stufe, /sub, /telegram ...) schreibt die CLI direkt in
dieselben Dateien wie das Display — sie wirken also sofort, auch wenn der Bot
gerade arbeitet.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import time

HIER = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HIER)
import darstellung  # noqa: E402  (Markdown setzen, Werkzeugschritte)
import eingabe  # noqa: E402  (eigene Eingabezeile mit Menue)
import live  # noqa: E402  (Antwort mitlesen, waehrend sie entsteht)
sys.path.insert(0, HIER)

ORDNER = os.path.expanduser('~/.config/pipix')
INBOX = os.path.join(ORDNER, 'inbox')
STATE = os.path.join(ORDNER, 'state.json')
ACTIVITY = os.path.join(ORDNER, 'activity.log')
FERTIG = os.path.join(ORDNER, 'inbox_fertig.json')
BESTAETIGUNG = os.path.join(ORDNER, 'bestaetigung.json')
ABORT = os.path.join(ORDNER, 'abort.json')
HISTORY = os.path.join(ORDNER, 'cli_history')
DIENSTE = ['pipix-telegram', 'pipix-display', 'pipix-echo', 'pipix-berichte', 'pipix-antouch']

# --------------------------------------------------------------------------
# Modi: normal (fragt bei Befehlen), auto (bestaetigt selbst, ausser Gefaehrlichem),
# plan (erst Plan, nichts ausfuehren, dann freigeben). Shift+Tab wechselt.
# --------------------------------------------------------------------------
MODI = ['normal', 'auto', 'plan']
MODUS = {'name': 'normal'}

# Im Automodus trotzdem nachfragen: alles, was den Pi, Daten, Zugaenge oder PIpix selbst trifft
from gefahr import GEFAEHRLICH, ist_gefaehrlich   # gemeinsame Liste mit dem Bot

PLAN_VORSPANN = (
    '[PLANMODUS] Fuehre noch NICHTS aus, was etwas veraendert, und starte keine Subagenten. '
    'Lesende Werkzeuge nur, wenn du sie fuer den Plan wirklich brauchst (hoechstens drei kurze). '
    'Antworte mit einem Plan:\n'
    '1. Ziel in einem Satz\n'
    '2. Nummerierte Schritte — je Schritt: Werkzeug oder Befehl, was er bewirkt, ob er etwas veraendert\n'
    '3. Risiken und was du vorher sicherst\n'
    '4. Geschaetzte Dauer\n'
    'Schliesse mit der Frage, ob du ihn so umsetzen sollst.\n\n'
    'AUFTRAG: %s')
PLAN_AENDERN = ('[PLANMODUS] Ueberarbeite den Plan von eben, fuehre weiterhin nichts aus. '
                'Aenderungswunsch: %s\n\nUrspruenglicher Auftrag: %s')
PLAN_UMSETZEN = ('Der Plan ist freigegeben. Setze ihn jetzt Schritt fuer Schritt um und berichte am Ende, '
                 'was erledigt ist und was nicht.\n\nAuftrag war: %s')


# --------------------------------------------------------------------------
# Farben
# --------------------------------------------------------------------------
FARBE = sys.stdout.isatty() and not os.environ.get('NO_COLOR')


def _c(code):
    return (lambda s: '\033[%sm%s\033[0m' % (code, s)) if FARBE else (lambda s: str(s))


fett, dunkel, rot, gruen, gelb, blau, lila, cyan = (
    _c('1'), _c('2'), _c('31'), _c('32'), _c('33'), _c('34'), _c('35'), _c('36'))

SYMBOL = {
    'think': (dunkel, '…'), 'tool': (cyan, '▸'), 'exec': (blau, '⚙'), 'result': (dunkel, '↳'),
    'error': (rot, '✗'), 'memory': (lila, '◆'), 'token': (dunkel, '¤'), 'cloud': (dunkel, '☁'),
    'info': (dunkel, '·'),
}


def breite():
    return max(40, min(shutil.get_terminal_size((100, 24)).columns, 140))


def zeile_leeren():
    if sys.stdout.isatty():
        sys.stdout.write('\r\033[K')


# --------------------------------------------------------------------------
# Dateien
# --------------------------------------------------------------------------
def lies_json(pfad, standard=None):
    try:
        with open(pfad) as f:
            return json.load(f)
    except Exception:
        return standard


def schreib_json(pfad, daten):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    tmp = pfad + '.neu'
    with open(tmp, 'w') as f:
        json.dump(daten, f, ensure_ascii=False)
    os.replace(tmp, pfad)


def aktivitaet_seit(ts):
    """Neue Zeilen aus activity.log (nach Zeitstempel — die Datei wird gekuerzt, Offsets taugen nicht)."""
    try:
        with open(ACTIVITY, 'rb') as f:
            f.seek(0, 2)
            groesse = f.tell()
            f.seek(max(0, groesse - 65536))
            roh = f.read().decode('utf-8', 'replace')
    except Exception:
        return []
    neu = []
    for z in roh.splitlines():
        try:
            e = json.loads(z)
        except Exception:
            continue
        if float(e.get('ts', 0)) > ts:
            neu.append(e)
    return neu


def dienst_aktiv(name):
    try:
        return subprocess.run(['systemctl', 'is-active', name], capture_output=True,
                              text=True, timeout=5).stdout.strip()
    except Exception:
        return '?'


# --------------------------------------------------------------------------
# Auftrag an den Bot
# --------------------------------------------------------------------------
def einwerfen(text):
    """Text in die Inbox legen. Rueckgabe: Dateiname (darauf wartet die CLI)."""
    os.makedirs(INBOX, exist_ok=True)
    name = '%d-cli.txt' % time.time_ns()
    tmp = os.path.join(INBOX, '.' + name + '.neu')   # ohne .txt: der Bot liest sie noch nicht
    with open(tmp, 'w') as f:
        f.write(text)
    os.replace(tmp, os.path.join(INBOX, name))
    return name


def zeige_antwort(text):
    text = str(text or '').strip()
    if not text:
        return
    print()
    for z in darstellung.antwort(text, breite(), FARBE):
        print(z)
    print()


def denken_sichtbar():
    return os.path.exists(os.path.join(ORDNER, 'denken_an'))


class Mitschrift:
    """Zeigt Denken und Antwort Zeile fuer Zeile, waehrend sie entstehen."""

    def __init__(self):
        self.leser = live.Leser()
        self.art, self.rest, self.antwort, self.gezeigt = None, '', '', []
        self.zeichen, self.satz, self.denk_start = 0, None, 0.0

    def schwanz(self):
        """Das gerade Entstehende (laeuft in der Statuszeile durch)."""
        if self.art == 'denk' and not denken_sichtbar():
            rest = self.antwort
        else:
            rest = self.rest
        return ' '.join(rest.split())[-max(10, breite() - 34):]

    def _zeile(self, z):
        zeile_leeren()
        if self.art == 'text':
            for a in self.satz.zeile(z):
                print(a)
        elif denken_sichtbar() and z.strip():
            for teil in textwrap.wrap(z, breite() - 4):
                print(dunkel('  ┊ ' + teil))

    def _abschluss(self):
        if self.art == 'text':
            if self.rest:
                self._zeile(self.rest)
            zeile_leeren()
            for a in self.satz.fertig():
                print(a)
            print()
            self.gezeigt.append(' '.join(self.antwort.split()))
        elif self.art == 'denk':
            if denken_sichtbar() and self.rest:
                self._zeile(self.rest)
            zeile_leeren()
            print(dunkel('✻ nachgedacht · %d s' % max(1, round(time.time() - self.denk_start))))
        self.art, self.rest, self.antwort = None, '', ''

    def lesen(self):
        for art, s in self.leser.neu():
            if art == 'ende':
                self._abschluss()
                continue
            if art != self.art:
                self._abschluss()
                self.art = art
                if art == 'text':
                    self.satz = darstellung.Satz(breite(), FARBE)
                    print()
                else:
                    self.denk_start = time.time()
            self.zeichen += len(s)
            if art == 'denk':
                self.antwort = (self.antwort + s)[-400:]
                if not denken_sichtbar():
                    continue
            else:
                self.antwort += s
            self.rest += s
            while '\n' in self.rest:
                z, self.rest = self.rest.split('\n', 1)
                self._zeile(z)

    def schon_gezeigt(self, text):
        return ' '.join(str(text or '').split()) in self.gezeigt


def zeige_aktivitaet(e):
    typ, roh = e.get('typ'), str(e.get('text') or '')
    if typ == 'tool':
        return print(darstellung.werkzeug(roh, breite(), FARBE))
    if typ == 'result' and ' → ' in roh:
        return print(darstellung.ergebnis(roh, breite(), FARBE))
    if typ == 'think' and roh.startswith(('Auftrag:', 'Abbruch', 'Abgebrochen')):
        return
    farbe, sym = SYMBOL.get(e.get('typ'), (dunkel, '·'))
    text = str(e.get('text') or '').replace('\n', ' ')
    rest = breite() - 6
    if len(text) > rest:
        text = text[:rest - 1] + '…'
    print('  ' + farbe('%s %s' % (sym, text)))


def ist_rueckfrage(text, seit):
    """Die Rueckfrage "... $ befehl" fragt die CLI selbst — nicht doppelt als Antwort zeigen.
    Ebenso die Startmeldung nach einem Bot-Neustart (z. B. Modellwechsel)."""
    if text.startswith('PIpix ist online.'):
        return True
    b = lies_json(BESTAETIGUNG, {}) or {}
    return float(b.get('ts', 0)) > seit and ('$ %s' % b.get('befehl', '\0')) in text


def warte(datei, gesendet, still=False):
    """Bis der Bot die Inbox-Datei komplett abgearbeitet hat. Zeigt Fortschritt und Antworten.

    Rueckgabe: True = fertig, False = abgebrochen (Esc oder Ctrl+C)."""
    try:
        with eingabe.Waechter(EDITOR) as taste:
            return _warte(datei, gesendet, still, taste)
    except KeyboardInterrupt:
        pass
    zeile_leeren()
    eingabe.vorrat_leeren()
    EDITOR.neu('')
    EDITOR.einfuegungen = {}
    abbrechen(datei)
    return False


def _warte(datei, gesendet, still, taste):
    start = time.time()
    letzte_ts = gesendet
    letzter_state = gesendet
    gezeigt = set()
    i = 0
    mit = Mitschrift()
    zuletzt, zuletzt_um, zeichen_alt = ('', ''), time.time(), 0
    phase, rate, takt_um = 0.0, 0.0, time.time()          # Figur flippt so schnell wie die Schrift
    while True:
        # 1) Fortschritt
        if not still:
            mit.lesen()
            for e in aktivitaet_seit(letzte_ts):
                letzte_ts = max(letzte_ts, float(e.get('ts', 0)))
                zuletzt, zuletzt_um = (str(e.get('typ')), str(e.get('text') or '')), time.time()
                if e.get('typ') == 'cloud':          # steht unten schon: Modell und "arbeitet"
                    continue
                zeile_leeren()
                zeige_aktivitaet(e)
        # 2) Antworten (jede sende() des Bots landet in state.json)
        st = lies_json(STATE, {}) or {}
        ts = float(st.get('ts', 0))
        if ts > letzter_state:
            letzter_state = ts
            text = str(st.get('text') or '').strip()
            if not st.get('busy') and text and text not in gezeigt and not ist_rueckfrage(text, gesendet):
                gezeigt.add(text)
                zeile_leeren()
                if not still:
                    mit.lesen()
                if not mit.schon_gezeigt(text):
                    zeige_antwort(text)
        # 3) Fertig?
        f = lies_json(FERTIG, {}) or {}
        if f.get('datei') == datei:
            zeile_leeren()
            # letzte Antwort kann im selben Takt gekommen sein
            st = lies_json(STATE, {}) or {}
            text = str(st.get('text') or '').strip()
            if (float(st.get('ts', 0)) > gesendet and text and text not in gezeigt
                    and not st.get('busy') and not ist_rueckfrage(text, gesendet)):
                if not still:
                    mit.lesen()
                if not mit.schon_gezeigt(text):
                    zeige_antwort(text)
            return True
        # 4) Statuszeile (und unten die Leiste, alle 2 s)
        LEISTE.zeichnen(alle_sek=2.0)
        if sys.stdout.isatty():
            dauer = time.time() - start
            liegt = os.path.exists(os.path.join(INBOX, datei))
            if liegt and st.get('busy') and dauer > 2:
                status = 'wartet — PIpix arbeitet noch an: %s' % str(st.get('text') or '')[:50]
            elif liegt:
                status = 'wird gleich abgeholt'
            else:
                status = 'arbeitet'
            jetzt = time.time()
            dt, takt_um = max(0.05, jetzt - takt_um), jetzt
            neu = mit.zeichen - zeichen_alt
            rate = 0.6 * rate + 0.4 * (neu / dt)           # geglaettet, damit es nicht zappelt
            phase += darstellung.flipptempo(rate) * min(dt, 0.5)
            if neu:
                zeichen_alt, zuletzt_um = mit.zeichen, jetzt
            art = 'warten' if liegt else darstellung.taetigkeit(
                zuletzt[0], zuletzt[1], mit.art, time.time() - zuletzt_um)
            bild, wort = darstellung.gesicht(art, int(phase) * 4)
            if mit.schwanz():
                rest = '%ds · %s' % (dauer, mit.schwanz())
            else:
                rest = '%ds%s%s · Esc = abbrechen · Enter = noch was schicken' % (
                    dauer, ' · ↓ %d Zeichen' % mit.zeichen if mit.zeichen else '',
                    ' · ' + status if liegt else '')
            vorn = '%s %s' % (bild.ljust(9), wort)
            zeile_leeren()
            sys.stdout.write(('%s \033[38;5;213m%s\033[0m ' % (darstellung.mini_farbig(bild), wort.ljust(8))
                              if FARBE else vorn + ' ')
                             + dunkel(rest[:max(0, breite() - len(vorn) - 4)]))
            sys.stdout.flush()
            i += 1
        if taste.warten(0.1):
            raise KeyboardInterrupt
        while taste.nachrichten:                       # zweite, dritte ... Nachricht hinterherschicken
            extra = taste.nachrichten.pop(0)
            zeile_leeren()
            print(dunkel('❯ ') + extra.replace('\n', ' ⏎ ')[:max(10, breite() - 24)] + dunkel('  (folgt, sobald PIpix frei ist)'))
            datei = einwerfen(extra)                   # ab jetzt wartet die CLI auf diese letzte Datei
            start = time.time()


def abbrechen(datei=None):
    """STOPP wie der Display-Knopf; alles aus diesem Terminal, was noch nicht abgeholt wurde, zurueckziehen."""
    schreib_json(ABORT, {'ts': time.time(), 'quelle': 'cli'})
    weg = 0
    try:
        for n in os.listdir(INBOX):
            if n.endswith('-cli.txt'):
                os.unlink(os.path.join(INBOX, n))
                weg += 1
    except OSError:
        pass
    if weg and datei and not os.path.exists(os.path.join(INBOX, datei)):
        print(gelb('Auftrag zurueckgezogen (war noch nicht abgeholt).' if weg == 1
                   else '%d wartende Auftraege zurueckgezogen.' % weg))
        return
    print(gelb('Abgebrochen.'))


def bestaetigung_pruefen(seit, modus='normal'):
    """Hat der Bot waehrend des Auftrags um Erlaubnis gefragt? Je nach Modus antworten oder fragen."""
    b = lies_json(BESTAETIGUNG, {}) or {}
    if float(b.get('ts', 0)) <= seit or not b.get('kennung'):
        return None
    befehl = str(b.get('befehl'))
    dollar = '' if b.get('anzeige') else '$ '
    if b.get('immer') and modus == 'auto':      # Mail senden & Co.: nie automatisch
        modus = 'normal'
    schreib_json(BESTAETIGUNG, dict(b, ts=0, erledigt=time.time()))   # nicht doppelt fragen
    if modus == 'plan':
        print(cyan('◇ Planmodus — nicht ausgefuehrt: ') + dollar + befehl)
        return '/nein %s' % b['kennung']
    if modus == 'auto' and not ist_gefaehrlich(befehl):
        print(gelb('⚡ auto-bestaetigt: ') + fett('$ ' + befehl))
        return '/ja %s' % b['kennung']
    if modus == 'auto':
        print(rot('⚠ Automodus fragt trotzdem — der Befehl kann Schaden anrichten:'))
    else:
        print(gelb('PIpix moechte ausfuehren:'))
    print('  ' + fett(dollar + befehl))
    eingabe.vorrat_leeren()      # vorher Getipptes darf nie als "ja" zaehlen
    try:
        ja = input(gelb('Ausfuehren? [j/N] ')).strip().lower() in ('j', 'ja', 'y', 'yes')
    except (EOFError, KeyboardInterrupt):
        ja = False
        print()
    return '/%s %s' % ('ja' if ja else 'nein', b['kennung'])


def ausfuehren(text, modus, still=False):
    """Text an den Bot, warten, Bestaetigungen je nach Modus klaeren. False = abgebrochen."""
    while text:
        gesendet = time.time()
        datei = einwerfen(text)
        if not warte(datei, gesendet, still):
            return False
        text = bestaetigung_pruefen(gesendet, modus)
    return True


def planen(text, still=False):
    """Planmodus: Plan holen, freigeben lassen, dann umsetzen (normal oder auto)."""
    anfrage = PLAN_VORSPANN % text
    while True:
        if not ausfuehren(anfrage, 'plan', still):
            return
        eingabe.vorrat_leeren()
        try:
            wahl = input(cyan('Plan umsetzen? [j]a · [a]uto (ohne Rueckfragen) · [n]ein · '
                              'oder Aenderung eintippen: ')).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        w = wahl.lower()
        if w in ('', 'n', 'nein', 'no'):
            return print(dunkel('Plan verworfen. Planmodus bleibt an.'))
        if w in ('j', 'ja', 'y', 'yes', 'a', 'auto'):
            MODUS['name'] = 'auto' if w in ('a', 'auto') else 'normal'
            print(dunkel('Modus jetzt: ') + modus_text())
            ausfuehren(PLAN_UMSETZEN % text, MODUS['name'], still)
            return
        anfrage = PLAN_AENDERN % (wahl, text)


def auftrag(text, still=False, modus=None):
    modus = modus or MODUS['name']
    if modus == 'plan' and not text.startswith('/'):
        return planen(text, still)
    ausfuehren(text, modus, still)


def modus_text(name=None):
    name = name or MODUS['name']
    return {'normal': 'normal', 'auto': gelb('⚡ auto'), 'plan': cyan('◇ plan')}[name]


def modus_setzen(name):
    MODUS['name'] = name
    hinweis = {'normal': 'fragt vor jedem veraendernden Befehl',
               'auto': 'bestaetigt Befehle selbst — Gefaehrliches (reboot, rm -r, dd, eigener Code ...) fragt trotzdem',
               'plan': 'erst Plan, nichts wird ausgefuehrt — danach freigeben'}[name]
    print('Modus: ' + fett(modus_text(name)) + dunkel('  ' + hinweis))


# --------------------------------------------------------------------------
# Eigene Slash-Befehle (sofort, ohne den Bot zu belasten)
# --------------------------------------------------------------------------
def modelle():
    d = lies_json(os.path.join(ORDNER, 'modelle.json'), {}) or {}
    aus = [m.get('name') for m in d.get('modelle', []) if m.get('name') and not m.get('retired')]
    try:
        import anbieter
        aus += [a['modell'] for a in anbieter.waehlbare() if a['modell'] not in aus]
    except Exception:
        pass
    return aus


def modell_aktiv():
    return ((lies_json(os.path.join(ORDNER, 'model.json'), {}) or {}).get('name') or '?').strip()


def b_modell(arg):
    liste = modelle()
    aktiv = modell_aktiv()

    def zeige(filt=''):
        print('Aktiv: ' + fett(aktiv) + dunkel('   (/modell <nr|name> wechselt, /modell <teil> filtert)'))
        for nr, m in enumerate(liste, 1):
            if not filt or filt in m.lower():
                print('  %s %3d  %s' % (gruen('●') if m == aktiv else ' ', nr, fett(m) if m == aktiv else m))

    if arg in ('', 'liste', 'alle'):
        return zeige()
    if arg.isdigit():
        n = int(arg)
        if not 1 <= n <= len(liste):
            return print(rot('Keine Nummer %d. /modell zeigt die Liste.' % n))
        ziel = liste[n - 1]
    else:
        treffer = [m for m in liste if m == arg] or [m for m in liste if arg.lower() in m.lower()]
        if not treffer:
            return print(rot('Kein Modell passt zu "%s". /modell zeigt alle.' % arg))
        if len(treffer) > 1:
            return zeige(arg.lower())
        ziel = treffer[0]
    if ziel == aktiv:
        return print('Ist schon aktiv: ' + fett(ziel))
    schreib_json(os.path.join(ORDNER, 'model.json'), {'name': ziel, 'ts': time.time()})
    print(gruen('Modell: %s → %s' % (aktiv, ziel)) +
          dunkel('   (PIpix laedt neu, sobald er frei ist — ein paar Sekunden)'))


STUFE_ALIAS = {
    'low': 'niedrig', 'n': 'niedrig', 'medium': 'mittel', 'mid': 'mittel', 'm': 'mittel',
    'high': 'hoch', 'h': 'hoch', 'xhigh': 'extrahoch', 'extra': 'extrahoch', 'extra-hoch': 'extrahoch',
    'xhoch': 'extrahoch', 'sehrhoch': 'extrahoch', 'x': 'extrahoch', 'maximum': 'max', 'maximal': 'max',
}


def b_stufe(arg):
    import stufe
    arg = arg.lower().replace(' ', '')
    if arg:
        ziel = STUFE_ALIAS.get(arg, arg)
        if ziel not in stufe.STUFEN:
            return print(rot('Stufen: ' + ' | '.join(stufe.STUFEN) + '   (auch: low medium high xhigh max)'))
        stufe.setzen(ziel)
    jetzt = stufe.aktuell()
    neon = lambda s, t: '\033[38;5;%dm%s\033[0m' % (darstellung.STUFENFARBE[s], t) if FARBE else t
    leiste = '  '.join(neon(s, fett('[%s]' % s) if s == jetzt else s) for s in stufe.STUFEN)
    p = stufe.parameter()
    print('Denkstufe  ' + leiste)
    print(dunkel('           %d Schritte · %d Quellen · Selbstpruefung %s · %s'
                 % (p['schritte'], p['quellen'], 'an' if p['selbstpruefung'] else 'aus', p['kurz'])))


def b_sub(arg):
    import subagent
    if arg in ('an', 'ein', 'on'):
        subagent.setze(True)
    elif arg in ('aus', 'off'):
        subagent.setze(False)
    elif arg in subagent.STUFEN:
        subagent.stufe_setzen(arg)
    elif arg:
        return print(rot('So: /sub an | aus | ' + ' | '.join(subagent.STUFEN)))
    an = subagent.ist_an()
    print('Subagenten: %s · Stufe %s · %d gleichzeitig (RAM erlaubt) '
          % (gruen('AN') if an else rot('AUS'), fett(subagent.stufe()), subagent.parallel())
          + dunkel('  laufen erst ab Denkstufe HOCH'))


def b_telegram(arg):
    pfad = os.path.join(ORDNER, 'telegram_mode.json')
    if arg in ('an', 'ein', 'on', 'aus', 'off'):
        schreib_json(pfad, {'enabled': arg in ('an', 'ein', 'on'), 'ts': time.time()})
    elif arg:
        return print(rot('So: /telegram an | aus'))
    an = bool((lies_json(pfad, {}) or {}).get('enabled'))
    print('Telegram: ' + (gruen('AN') if an else rot('AUS')) + dunkel('   (an = Antworten zusaetzlich an Telegram · /telegram an|aus)'))


def b_status(_arg):
    st = lies_json(STATE, {}) or {}
    import stufe
    try:
        import kontext
        kontext_text = kontext.beschreibung()
    except Exception:
        kontext_text = '?'
    temp = '?'
    try:
        temp = '%.1f °C' % (int(open('/sys/class/thermal/thermal_zone0/temp').read()) / 1000)
    except Exception:
        pass
    mem = subprocess.run(['free', '-m'], capture_output=True, text=True).stdout.split('\n')[1].split()
    disk = subprocess.run(['df', '-h', '/'], capture_output=True, text=True).stdout.split('\n')[1].split()
    up = subprocess.run(['uptime', '-p'], capture_output=True, text=True).stdout.strip()
    print(fett('PIpix'), dunkel('·'), 'Modell', fett(modell_aktiv()), dunkel('·'), 'Stufe', fett(stufe.aktuell()),
          dunkel('·'), 'Kontext', kontext_text)
    print('Zustand:', gelb('arbeitet') if st.get('busy') else gruen('frei'),
          dunkel('· ' + str(st.get('text') or '')[:70].replace('\n', ' ')))
    print('System: ', up, dunkel('·'), temp, dunkel('·'), 'RAM frei %s/%s MB' % (mem[6], mem[1]),
          dunkel('·'), 'SD %s belegt' % disk[4])
    print('Dienste:', '  '.join('%s %s' % (gruen('●') if dienst_aktiv(d) == 'active' else rot('●'),
                                          d.replace('pipix-', '')) for d in DIENSTE))


def b_log(arg):
    n = int(arg) if arg.isdigit() else 15
    for e in aktivitaet_seit(0)[-n:]:
        zeit = time.strftime('%H:%M:%S', time.localtime(float(e.get('ts', 0))))
        sys.stdout.write(dunkel(zeit) + ' ')
        zeige_aktivitaet(e)


def b_kontext(arg):
    import kontext
    if arg in ('neu', 'reset', 'leeren'):
        return b_neu('')
    if arg in ('kompakt', 'compact'):
        return b_kompakt('')
    s = kontext.lies() or {}
    prozent = int(s.get('prozent', 0))
    voll = max(0, min(20, prozent // 5))
    farbe = lambda t: '\033[%sm%s\033[0m' % (darstellung.kontextfarbe(prozent), t) if FARBE else t
    print('Kontext  ' + farbe('█' * voll) + dunkel('░' * (20 - voll)) + farbe('  %d %%' % prozent)
          + dunkel('   /kompakt = verdichten · /neu = frisch beginnen'))


def b_kompakt(arg):
    """Verlauf zusammenfassen statt wegwerfen (laeuft im Bot)."""
    auftrag('/kompakt ' + arg if arg else '/kompakt', modus='normal')


def b_neu(arg):
    import kontext
    leer = arg.strip().lower() == 'leer'
    kontext.fordere_reset(leer)
    if leer:
        return print(gruen('Neues Gespraech ganz ohne Uebergabe. Das Langzeitgedaechtnis bleibt.'))
    print(gruen('Neues Gespraech: PIpix schreibt erst die Uebergabe (ein paar Sekunden) und nimmt sie mit.'))
    print(dunkel('Ansehen mit /uebergabe · ganz leer anfangen: /neu leer'))


def b_uebergabe(arg):
    """Die Markdown-Uebergabe zeigen, die der aktuelle Chat mitbekommen hat."""
    import uebergabe
    if arg.strip().lower() == 'woche':
        return print(uebergabe.letztes_buendel() or dunkel('Noch kein Wochenbuendel. Es entsteht nach Wochenende.'))
    text = uebergabe.aktuell()
    if not text:
        return print(dunkel('Noch keine Uebergabe. Sie entsteht bei /neu oder /clear.'))
    print(text)
    print(dunkel('Datei: %s' % uebergabe.AKTUELL))


def b_plaene(_arg):
    import plan
    print(plan.liste_text() or 'Keine geplanten Auftraege.')


def b_modus(arg):
    if not arg:   # ohne Argument: weiterschalten wie Shift+Tab
        return modus_setzen(MODI[(MODI.index(MODUS['name']) + 1) % len(MODI)])
    if arg not in MODI:
        return print(rot('So: /modus normal | auto | plan'))
    modus_setzen(arg)


def b_auto(arg):
    if arg in ('aus', 'off'):
        return modus_setzen('normal')
    modus_setzen('normal' if MODUS['name'] == 'auto' and not arg else 'auto')


def b_planmodus(arg):
    if arg in ('aus', 'off'):
        return modus_setzen('normal')
    if arg and arg not in ('an', 'on'):    # /plan <auftrag> = einmal planen, Modus bleibt
        return planen(arg)
    modus_setzen('normal' if MODUS['name'] == 'plan' and not arg else 'plan')


VORLAGEN = [
    ('openrouter', 'https://openrouter.ai/api/v1/chat/completions'),
    ('groq', 'https://api.groq.com/openai/v1/chat/completions'),
    ('deepseek', 'https://api.deepseek.com/v1/chat/completions'),
    ('mistral', 'https://api.mistral.ai/v1/chat/completions'),
    ('openai', 'https://api.openai.com/v1/chat/completions'),
    ('ollama-lokal', 'http://127.0.0.1:11434/v1/chat/completions'),
    ('lm-studio', 'http://127.0.0.1:1234/v1/chat/completions'),
    ('eigene-adresse', ''),
]


def _modelle_holen(url, schluessel):
    """Modellnamen eines Anbieters im OpenAI-Format (/models). Leer, wenn er keine nennt."""
    import urllib.request
    kopf = {'User-Agent': 'pipix'}
    if schluessel:
        kopf['Authorization'] = 'Bearer ' + schluessel
    try:
        anfrage = urllib.request.Request(url.replace('/chat/completions', '/models'), headers=kopf)
        with urllib.request.urlopen(anfrage, timeout=20) as r:
            daten = json.loads(r.read(4000000))
        return sorted(str(m['id']) for m in daten.get('data', []) if m.get('id'))
    except Exception as e:
        print(gelb('Modell-Liste nicht abrufbar (%s).' % type(e).__name__))
        return []


def _modell_waehlen(modelle_da):
    filt = ''
    while True:
        treffer = [m for m in modelle_da if filt in m.lower()]
        for nr, m in enumerate(treffer[:15], 1):
            print('  %2d  %s' % (nr, m))
        if len(treffer) > 15:
            print(dunkel('  … %d weitere. Tipp einen Teil des Namens, um zu filtern.' % (len(treffer) - 15)))
        w = input('Modell (Nummer, Teilname oder voller Name): ').strip()
        if not w:
            return ''
        if w.isdigit() and 1 <= int(w) <= min(15, len(treffer)):
            return treffer[int(w) - 1]
        if w in modelle_da or not modelle_da:
            return w
        if any(w.lower() in m.lower() for m in modelle_da):
            filt = w.lower()
            continue
        return w


def anbieter_neu():
    """Gefuehrt: Dienst waehlen, Schluessel verdeckt eingeben, Modell waehlen, testen."""
    import anbieter
    import getpass
    print(fett('Neuen Anbieter dazuholen') + dunkel('  (leer lassen = abbrechen)'))
    for nr, (name, url) in enumerate(VORLAGEN, 1):
        print('  %d  %-15s %s' % (nr, name, dunkel(url)))
    w = input('Nummer: ').strip()
    if not (w.isdigit() and 1 <= int(w) <= len(VORLAGEN)):
        return print(dunkel('Abgebrochen.'))
    name, url = VORLAGEN[int(w) - 1]
    if not url:
        name = '-'.join(input('Name: ').split())
        url = input('Adresse (…/v1/chat/completions): ').strip()
        if not name or not url.startswith(('http://', 'https://')):
            return print(dunkel('Abgebrochen.'))
    daten = anbieter.lade()
    vorhandene = [a.get('name') for a in daten['kette']]
    basis, n = name, 2
    while name in vorhandene:
        name, n = '%s-%d' % (basis, n), n + 1
    schluessel = getpass.getpass('API-Schluessel (unsichtbar, ohne Schluessel einfach Enter): ').strip()
    if schluessel and url.startswith('http://') and not url.startswith(('http://127.', 'http://localhost')):
        if input(gelb('Ohne https geht der Schluessel offen durchs Netz. Trotzdem? [j/N] ')).strip().lower() != 'j':
            return print(dunkel('Abgebrochen.'))
    modell = _modell_waehlen(_modelle_holen(url, schluessel))
    if not modell:
        return print(dunkel('Abgebrochen.'))
    neu = {'name': name, 'format': 'openai', 'url': url, 'modell': modell, 'aktiv': True}
    if schluessel:
        neu['key'] = schluessel
    vorne = input('Als [e]rsatz hinten anstellen oder als [h]auptanbieter nach vorn? [E/h] ').strip().lower() == 'h'
    daten['kette'].insert(0 if vorne else len(daten['kette']), neu)
    anbieter.speichere(daten)
    print(gruen('✓ %s gespeichert (%s).' % (name, 'Hauptanbieter' if vorne else 'Ersatz')))
    print(dunkel('Kurzer Test …'))
    for wer, ok, info in anbieter.testen():
        if wer == name:
            print((gruen('✓ ') if ok else rot('✗ ')) + dunkel(info))


def b_anbieter(arg):
    """Modell-Anbieter mit Ersatzkette: anzeigen, testen, an/aus, Lernmodell."""
    import anbieter
    teile = arg.split()
    if teile and teile[0] in ('neu', 'add', 'hinzufuegen'):
        try:
            return anbieter_neu()
        except (KeyboardInterrupt, EOFError):
            return print(dunkel('\nAbgebrochen.'))
    if len(teile) == 2 and teile[0] == 'weg':
        daten = anbieter.lade()
        rest = [a for a in daten['kette'] if a.get('name') != teile[1]]
        if len(rest) == len(daten['kette']):
            return print(rot('Unbekannt: %s' % teile[1]))
        if not rest:
            return print(rot('Das ist der letzte Anbieter, den lasse ich drin.'))
        if input(gelb('%s samt Schluessel entfernen? [j/N] ' % teile[1])).strip().lower() not in ('j', 'ja'):
            return print(dunkel('Bleibt.'))
        daten['kette'] = rest
        anbieter.speichere(daten)
        return print(gruen('%s entfernt.' % teile[1]))
    if teile and teile[0] == 'test':
        print(dunkel('Frage jeden aktiven Anbieter kurz an …'))
        for name, ok, info in anbieter.testen():
            print((gruen('✓') if ok else rot('✗')) + ' %-14s ' % name + dunkel(info))
        return
    if len(teile) == 2 and teile[0] in ('an', 'aus'):
        daten = anbieter.lade()
        treffer = [a for a in daten['kette'] if a.get('name') == teile[1]]
        if not treffer:
            return print(rot('Unbekannt: %s' % teile[1]))
        treffer[0]['aktiv'] = teile[0] == 'an'
        anbieter.speichere(daten)
        print(gruen('%s ist jetzt %s.' % (teile[1], teile[0])))
    elif len(teile) >= 1 and teile[0] == 'lernmodell':
        daten = anbieter.lade()
        daten['lernmodell'] = teile[1] if len(teile) > 1 and teile[1] != 'aus' else None
        anbieter.speichere(daten)
        print(gruen('Lernmodell: %s' % (daten['lernmodell'] or 'wie eingestellt')))
    elif teile:
        return print(dunkel('Benutzung: /anbieter [neu | test | an <name> | aus <name> | weg <name> | lernmodell <modell|aus>]'))
    print(fett('Anbieter-Kette') + dunkel('  (der erste erreichbare antwortet, Ausfall → naechster)'))
    print(anbieter.beschreibung())
    print(dunkel('Neuen dazuholen: /anbieter neu   ·   Datei: %s' % anbieter.DATEI))


def b_skill(arg):
    """SKILL.md-Skills: anzeigen, lesen, installieren, entfernen, Grossputz."""
    import skills
    teile = arg.split(None, 1)
    was = teile[0] if teile else ''
    rest = teile[1].strip() if len(teile) > 1 else ''
    if was in ('installieren', 'install', 'add') and rest:
        print(dunkel('Hole %s …' % rest))
        try:
            neu = skills.installieren(rest)
        except Exception as e:
            return print(rot('✗ ') + str(e)[:200])
        if not neu:
            return print(rot('✗ ') + 'Keine SKILL.md gefunden.')
        for name, beschr in neu:
            print(gruen('✓ ') + fett(name) + ' ' + dunkel(beschr[:80]))
        return print(dunkel('Skripte in Skills fuehrt PIpix nie ungefragt aus.'))
    if was in ('weg', 'entfernen', 'rm') and rest:
        if skills.entfernen(rest):
            return print(gruen('✓ ') + '%s liegt jetzt im Skill-Papierkorb.' % rest)
        return print(rot('✗ ') + 'Kein Skill namens %s.' % rest)
    if was in ('zeigen', 'show', 'lesen') and rest:
        return print(skills.laden(rest))
    if was == 'grossputz':
        import lernschleife
        print(dunkel('Verdichte alte Werkzeug-Mitschnitte zu echten Skills (dauert etwas) …'))
        for zeile in lernschleife.grossputz():
            print('  ' + zeile)
        return
    if was and was not in ('liste', 'list'):
        return print(dunkel('Benutzung: /skill [zeigen <name> | installieren <git-url|ordner> | weg <name> | grossputz]'))
    z = skills.liste()
    bil = skills.bilanz()
    if not z:
        return print(dunkel('Noch keine Skills. PIpix lernt sie bei der Arbeit, oder: /skill installieren <git-url>'))
    print(fett('Skills') + dunkel('  🧠 gelernt · 📦 installiert   (genutzt / erfolgreich)'))
    for sk in z:
        b = bil.get(sk['name'], {})
        zahl = dunkel(' %d/%d' % (b.get('genutzt', 0), b.get('ok', 0))) if b else ''
        print(' %s %-30s%s  %s' % ('🧠' if sk['quelle'] == 'gelernt' else '📦', sk['name'][:30], zahl,
                                  dunkel(sk['beschreibung'][:70])))


def b_mcp(arg):
    """MCP-Server (Standardformat mcp.json): anzeigen, testen, hinzufuegen, an/aus, vertrauen."""
    import shlex as _sh
    import mcp
    teile = _sh.split(arg) if arg.strip() else []
    if not teile or teile[0] in ('liste', 'list'):
        print(fett('MCP-Server') + dunkel('  · lesend  ! fragt nach   (Datei: %s)' % mcp.DATEI))
        return mcp.main(['--liste'])
    if teile[0] == 'test':
        print(dunkel('Verbinde und hole Werkzeuge … (erster npx-Start kann dauern)'))
        mcp.main(['--test'] + teile[1:2])
        return print(dunkel('Der Agent sieht neue Werkzeuge spaetestens bei der naechsten Frage.'))
    if teile[0] in ('hinzufuegen', 'add') and len(teile) >= 3:
        return mcp.main(['--hinzufuegen'] + teile[1:])
    if teile[0] in ('weg', 'an', 'aus', 'vertrauen', 'misstrauen') and len(teile) == 2:
        return mcp.main(['--' + teile[0], teile[1]])
    print(dunkel('Benutzung: /mcp [test [name] | hinzufuegen <name> <befehl args…|https://url> | '
                 'weg|an|aus|vertrauen|misstrauen <name>]'))


EIGENE_PLUGINS = {'github': 'github_mcp.py', 'gmail': 'google_mcp.py', 'drive': 'google_mcp.py',
                  'tabellen': 'google_mcp.py'}


def plugin_stand():
    """[(name, an, eingerichtet)] — alle aus mcp.json, die eigenen auch wenn noch nicht angemeldet."""
    import mcp
    alle = (lies_json(mcp.DATEI, {}) or {}).get('mcpServers') or {}
    namen = list(EIGENE_PLUGINS) + [n for n in alle if n not in EIGENE_PLUGINS]
    return [(n, bool(n in alle and alle[n].get('aktiv', True)), n in alle) for n in namen]


def b_plugins(arg):
    """Plugins zeigen und per Name ein-/ausschalten."""
    import mcp
    teile = arg.split()
    stand = {n: (an, da) for n, an, da in plugin_stand()}
    if teile and teile[0] in stand:
        name, (an, da) = teile[0], stand[teile[0]]
        if not da:
            return print(gelb('%s ist noch nicht angemeldet. Auf dem Pi:  python3 ~/pipix/%s anmelden'
                              % (name, EIGENE_PLUGINS.get(name, 'mcp.py'))))
        neu = {'an': True, 'aus': False}.get(teile[1] if len(teile) > 1 else '', not an)
        d = mcp.lade()
        d['mcpServers'][name]['aktiv'] = neu
        mcp.speichere(d)
        return print('%s %s ist jetzt %s' % (gelb('●') if neu else dunkel('○'), name, 'an' if neu else 'aus'))
    print(fett('Plugins') + dunkel('  /plugins <name> schaltet um'))
    for n, (an, da) in stand.items():
        print('  %s %-12s %s' % (gelb('●') if an else dunkel('○'), n,
                                 'an' if an else 'aus' if da else dunkel('nicht angemeldet')))
    for skript in sorted({s for n, s in EIGENE_PLUGINS.items() if not stand[n][1]}):
        print(dunkel('Anmelden:  python3 ~/pipix/%s anmelden' % skript))


def b_profil(arg):
    """Was PIpix ueber dich weiss (profil.md) zeigen oder ablegen."""
    import profil
    if arg.strip() == 'weg':
        return print('Profil ins Archiv gelegt.' if profil.ablegen() else dunkel('Es gibt kein Profil.'))
    t = profil.lies().strip()
    if not t:
        return print(dunkel('Noch kein Profil. Fuege deinen Text ein und schreib dazu "das ist ueber mich".'))
    print(fett('Ueber dich') + dunkel('  (%s · %d Zeichen · /profil weg legt es ab)' % (profil.PROFIL, len(t))))
    print(t[:3000])


def b_denken(arg):
    """Gedankengang ausfuehrlich mitlaufen lassen (sonst nur in der Statuszeile)."""
    pfad = os.path.join(ORDNER, 'denken_an')
    an = {'an': True, 'aus': False}.get(arg.strip().lower(), not denken_sichtbar())
    if an:
        os.makedirs(ORDNER, exist_ok=True)
        open(pfad, 'w').close()
    elif os.path.exists(pfad):
        os.remove(pfad)
    print('Gedankengang ' + ('wird ausfuehrlich mitgezeigt.' if an else 'laeuft nur noch unten in der Statuszeile.'))


def b_charakter(_arg):
    """Wer PIpix ist (charakter.md) zeigen; aendern mit einem Editor."""
    import charakter
    for z in darstellung.antwort(charakter.lies(), breite(), FARBE):
        print(z)
    print(dunkel('\nAendern:  nano %s   (gilt ab der naechsten Frage)' % charakter.DATEI))


def b_puls(arg):
    """Der stille Kontrollgang: Status, an/aus, Takt, Ruhezeit, jetzt pruefen."""
    import puls
    teile = arg.split()
    was = teile[0] if teile else ''
    d = puls.lade()
    if was in ('an', 'aus'):
        d['aktiv'] = was == 'an'
        puls.speichere(d)
    elif was == 'alle' and len(teile) == 2 and teile[1].isdigit():
        d['minuten'] = max(5, int(teile[1]))
        puls.speichere(d)
    elif was == 'ruhe' and len(teile) == 2 and (teile[1] == 'aus' or re.match(r'^\d{1,2}-\d{1,2}$', teile[1])):
        d['ruhe'] = '' if teile[1] == 'aus' else teile[1]
        puls.speichere(d)
    elif was == 'jetzt':
        print(dunkel('Kontrollgang …'))
        return print(puls.pulsen(erzwingen=True) or gruen('Alles ok, nichts zu melden.'))
    elif was == 'werte':
        return puls.main(['--werte'])
    elif was == 'liste':
        print(puls.checkliste())
        return print(dunkel('Aendern: %s' % puls.CHECKLISTE))
    elif was:
        return print(dunkel('Benutzung: /puls [jetzt | werte | liste | an | aus | alle <min> | ruhe 23-7|aus]'))
    puls.checkliste()
    print(puls.status_text())
    print(dunkel('Checkliste: /puls liste · jetzt pruefen: /puls jetzt'))


def verlauf_zeilen(eintraege, b):
    """Gespraechseintraege als fertig umbrochene Zeilen (fuer Verlauf und Live-Anzeige)."""
    import gespraech
    zeilen = []
    for e in eintraege:
        quelle = gespraech.NAMEN.get(e.get('quelle'), e.get('quelle') or '?')
        zeit = time.strftime('%H:%M', time.localtime(e.get('ts', 0)))
        du = e.get('rolle') == 'du'
        zeilen.append(dunkel('%s · %s · %s' % (zeit, 'du' if du else 'PIpix', quelle)))
        for absatz in str(e.get('text', '')).split('\n'):
            for teil in textwrap.wrap(absatz, max(20, b - 6)) or ['']:
                zeilen.append((lila('❯ ') if du else gruen('│ ')) + teil)
    return zeilen


def b_verlauf(arg):
    """Das gemeinsame Gespraech aus allen Quellen."""
    import gespraech
    n = int(arg) if arg.strip().isdigit() else 10
    z = verlauf_zeilen(gespraech.letzte(n), breite())
    print('\n'.join(z) if z else dunkel('Noch kein Gespraech protokolliert.'))


def b_gelernt(arg):
    """Was die Lernschleife zuletzt gelernt hat."""
    import lernschleife
    try:
        tage = max(1, int(arg)) if arg.strip() else 1
    except ValueError:
        tage = 1
    z = lernschleife.heute(tage)
    if not z:
        return print(dunkel('In den letzten %d Tag(en) nichts Neues gelernt.' % tage))
    for e in z[-20:]:
        zeit = time.strftime('%d.%m. %H:%M', time.localtime(e.get('ts', 0)))
        aktion = e.get('aktion', '')
        farbe = gruen if aktion in ('neu', 'verbessern') else (rot if aktion == 'fehler' else dunkel)
        print(dunkel(zeit) + ' ' + farbe('%-10s' % aktion) + ' ' + (fett(e['name']) + ' ' if e.get('name') else '')
              + dunkel('· ' + (e.get('lehre') or e.get('anlass') or '')[:90]))


def b_token(_arg):
    daten = lies_json(os.path.join(ORDNER, 'tokens.json'), []) or []
    heute = time.strftime('%d.%m.')
    summe = sum(e.get('gesamt', 0) for e in daten if str(e.get('zeit', '')).startswith(heute))
    print('Heute: %s Tokens in %d Auftraegen' % (fett('{:,}'.format(summe).replace(',', '.')),
                                                 len([e for e in daten if str(e.get('zeit', '')).startswith(heute)])))
    for e in daten[-5:]:
        print(dunkel('  %s  %7d  %4.0fs  %-18s %s' % (e.get('zeit', ''), e.get('gesamt', 0), e.get('dauer_s', 0),
                                                    str(e.get('modell', ''))[:18], str(e.get('aufgabe', ''))[:40])))


def b_stopp(_arg):
    abbrechen()


def b_cls(_arg):
    if LEISTE.an:
        sys.stdout.write('\033[H\033[2J\033[3J')
        n = startbild()
        LEISTE.aus_pos = (min(n + 1, LEISTE.oben()), 1)
        LEISTE.nur_kopf = True
        LEISTE.zeichnen()
    else:
        os.system('clear')
        startbild()


def b_clear(arg):
    """Wie /clear bei Claude Code: neues Gespraech und leerer Bildschirm."""
    b_cls('')
    b_neu(arg)


def b_kurier(_arg):
    """Die eigene Zeitung: Link fuer Handy oder Rechner."""
    import bericht
    if not os.path.exists(os.path.join(bericht.ORDNER, 'kurier.html')):
        return print(dunkel('Noch keine Ausgabe. Sie wird in den naechsten Minuten gedruckt.'))
    print(fett('PIpix Kurier: ') + cyan(bericht.adresse('kurier')))


def b_berichte(arg):
    import bericht
    n = int(arg) if arg.isdigit() else 8
    liste = bericht.liste()
    if not liste:
        return print('Noch keine Berichte.')
    print('Uebersicht: ' + cyan(bericht.adresse()))
    for b in liste[:n]:
        titel = b['name'].split('-', 2)[-1].replace('-', ' ')
        print('  %s  %s' % (dunkel(time.strftime('%d.%m. %H:%M', time.localtime(b['zeit']))), fett(titel[:70])))
        print('                ' + dunkel(bericht.adresse(b['name'])))


def _findings(*args):
    r = subprocess.run([sys.executable, os.path.join(HIER, 'findings.py')] + list(args),
                       capture_output=True, text=True, timeout=60)
    print((r.stdout or r.stderr).strip() or 'Nichts gespeichert.')


def b_befunde(arg):
    _findings('--befunde', *(['--schweregrad', arg] if arg else []))


def b_ziele(_arg):
    _findings('--ziele')


def b_bot_neustart(_arg):
    st = lies_json(STATE, {}) or {}
    if st.get('busy'):
        try:
            if input(gelb('PIpix arbeitet gerade — trotzdem neu starten? [j/N] ')).strip().lower() not in ('j', 'ja'):
                return print('Abgebrochen.')
        except (EOFError, KeyboardInterrupt):
            return print()
    r = subprocess.run(['sudo', '-n', 'systemctl', 'restart', 'pipix-telegram'],
                       capture_output=True, text=True, timeout=60)
    if r.returncode:
        return print(rot('Neustart fehlgeschlagen: ' + (r.stderr or r.stdout).strip()[:200]))
    for _ in range(20):
        time.sleep(0.5)
        if dienst_aktiv('pipix-telegram') == 'active':
            return print(gruen('pipix-telegram laeuft wieder.'))
    print(gelb('pipix-telegram startet noch: ' + dienst_aktiv('pipix-telegram')))


BOT_BEFEHLE = {
    '/merke': 'Fakt merken', '/suche': 'im Gedaechtnis suchen', '/skills': 'gelernte Skills',
    '/vergiss': 'Notizen loeschen', '/memos': 'Memo-Uebersicht', '/memo_loeschen': 'letztes Memo loeschen',
    '/wlan': 'WLAN-Netze', '/dienste': 'Dienste-Status (Bot)',
    '/stimme': 'Pi-Sprachausgabe', '/sag': 'Text vorlesen (Pi)', '/neustart': 'Pi neu starten',
    '/aus': 'Pi ausschalten',
}

EIGENE = {
    '/modus': (b_modus, '[normal|auto|plan]  Modus (ohne Angabe: weiter, wie Shift+Tab)'),
    '/auto': (b_auto, '[aus]  Automodus: bestaetigt selbst, Gefaehrliches fragt trotzdem'),
    '/plan': (b_planmodus, '[aus|<auftrag>]  Planmodus: erst Plan, dann freigeben'),
    '/modell': (b_modell, '[nr|name|filter]  Modell anzeigen/wechseln'),
    '/stufe': (b_stufe, '[niedrig|mittel|hoch|extrahoch|max]  Denkstufe'),
    '/sub': (b_sub, '[an|aus|niedrig|mittel|hoch|extrem]  Subagenten'),
    '/kontext': (b_kontext, 'Fuellstand des Gespraechs'),
    '/kompakt': (b_kompakt, '[schwerpunkt]  Gespraech zusammenfassen, Kontext frei machen'),
    '/neu': (b_neu, '[leer]  neues Gespraech, nimmt eine Uebergabe mit'),
    '/clear': (b_clear, '[leer]  wie /neu + Bildschirm leeren'),
    '/uebergabe': (b_uebergabe, '[woche]  mitgenommene Zusammenfassung / Wochenbuendel'),
    '/cls': (b_cls, 'Bildschirm leeren, Kopfzeile neu'),
    '/status': (b_status, 'Modell, Stufe, Kontext, System, Dienste'),
    '/log': (b_log, '[n]  letzte Aktivitaeten'),
    '/token': (b_token, 'Tokenverbrauch heute'),
    '/anbieter': (b_anbieter, '[neu|test|an|aus|weg|lernmodell]  Modell-Anbieter'),
    '/skill': (b_skill, '[zeigen|installieren|weg|grossputz]  SKILL.md-Skills'),
    '/gelernt': (b_gelernt, '[tage]  was die Lernschleife gelernt hat'),
    '/verlauf': (b_verlauf, '[n]  gemeinsames Gespraech (Telegram, Sprache, CLI, Display)'),
    '/puls': (b_puls, '[jetzt|werte|liste|an|aus|alle|ruhe]  stiller Kontrollgang'),
    '/mcp': (b_mcp, '[test|hinzufuegen|weg|an|aus|vertrauen]  MCP-Server anbinden'),
    '/denken': (b_denken, '[an|aus]  Gedankengang ausfuehrlich mitlesen'),
    '/charakter': (b_charakter, 'wer PIpix ist und wie er redet'),
    '/profil': (b_profil, '[weg]  was PIpix ueber dich weiss'),
    '/plugins': (b_plugins, '[name]  GitHub, Gmail, Drive, Tabellen an/aus'),
    '/kurier': (b_kurier, 'deine Zeitung: Link zur aktuellen Ausgabe'),
    '/berichte': (b_berichte, '[n]  letzte Berichte mit Link'),
    '/befunde': (b_befunde, '[kritisch|hoch|mittel|info]  Pentest-Befunde'),
    '/ziele': (b_ziele, 'bekannte Geraete im Netz'),
    '/plaene': (b_plaene, 'zeitgesteuerte Auftraege (Briefing, Waechter)'),
    '/telegram': (b_telegram, '[an|aus]  Antworten auch an Telegram'),
    '/stopp': (b_stopp, 'laufenden Auftrag abbrechen'),
    '/bot-neustart': (b_bot_neustart, 'PIpix-Dienst neu starten'),
}

# Kurzformen wie bei Claude Code
ALIASE = {
    '/model': '/modell', '/effort': '/stufe', '/denkstufe': '/stufe', '/compact': '/kompakt',
    '/reset': '/neu', '/cost': '/token', '/usage': '/token', '/help': '/hilfe', '/?': '/hilfe',
    '/subagenten': '/sub', '/stop': '/stopp', '/restart': '/bot-neustart', '/context': '/kontext',
    '/mode': '/modus', '/reports': '/berichte', '/provider': '/anbieter', '/providers': '/anbieter',
    '/skills': '/skill', '/learned': '/gelernt',
}


def b_hilfe(_arg=''):
    print(fett('Einfach schreiben') + ' = Auftrag an PIpix (gleicher Agent wie per Sprache).')
    print(fett('\nIn der CLI (sofort):'))
    for k, (_f, h) in EIGENE.items():
        print('  %-14s %s' % (cyan(k), h))
    print(dunkel('  Kurzformen: ' + '  '.join('%s=%s' % (a, z) for a, z in ALIASE.items())))
    print(fett('\nAn den Bot:'))
    for k, h in BOT_BEFEHLE.items():
        print('  %-14s %s' % (cyan(k), h))
    print(dunkel('\n  Shift+Tab = Modus wechseln (normal → auto → plan) · ↑↓ = Menue bzw. Verlauf · '
                 'Tab = ergaenzen\n  Esc oder Ctrl+C im Auftrag = abbrechen · /quit = beenden'))


EIGENE['/hilfe'] = (b_hilfe, 'diese Hilfe')


# --------------------------------------------------------------------------
# Statusleiste am unteren Terminalrand (wie bei Claude Code)
# Scrollbereich = alle Zeilen ausser der letzten; die letzte gehoert der Leiste.
# --------------------------------------------------------------------------
_ANSI = re.compile(r'\033\[[0-9;]*m')


def _cursor_pos(timeout=0.5):
    """Cursorposition per DSR abfragen (nur ausserhalb von input() aufrufen)."""
    try:
        import select
        import termios
        fd = sys.stdin.fileno()
        alt = termios.tcgetattr(fd)
        neu = termios.tcgetattr(fd)
        neu[3] &= ~(termios.ICANON | termios.ECHO)
        termios.tcsetattr(fd, termios.TCSANOW, neu)
        try:
            sys.stdout.write('\033[6n')
            sys.stdout.flush()
            puffer, ende = b'', time.time() + timeout
            while time.time() < ende:
                r, _, _ = select.select([fd], [], [], max(0.0, ende - time.time()))
                if not r:
                    break
                puffer += os.read(fd, 64)
                if b'R' in puffer:
                    break
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, alt)
        m = re.search(rb'\033\[(\d+);(\d+)R', puffer)
        return (int(m.group(1)), int(m.group(2))) if m else None
    except Exception:
        return None


PROMPT_SICHTBAR = '\033[1m❯\033[0m '
PROMPT = '\001\033[1m\002❯\001\033[0m\002 '
_grau = lambda s: '\033[38;5;244m%s\033[0m' % s


class Dock:
    """Eingabe unten angedockt wie bei Claude Code:

        Infozeile (rechtsbuendig)
        ──────────────────────────
        ❯ eingabe
        ──────────────────────────
          Modus / Hinweise

    Der Verlauf scrollt darueber (DECSTBM-Scrollbereich 1 .. H-5)."""
    UNTEN = 5

    def __init__(self):
        self.an = (sys.stdout.isatty() and sys.stdin.isatty() and FARBE
                   and not os.environ.get('PIPIX_KEINE_LEISTE'))
        self.zeilen = self.spalten = 0
        self._dienst = ('?', 0.0)
        self._zuletzt = 0.0
        self.in_eingabe = False
        self.arbeitet = False
        self.nur_kopf = False
        self.aus_pos = (1, 1)
        self._im_resize = False
        self._nochmal = False
        self._neu_beim_prompt = False
        self._letztes = ''
        self.gesehen_ts = time.time()
        self.menue_hoehe = 0
        self._menue_stand = []
        self._voll_zuletzt = 0.0

    def oben(self):
        return self.zeilen - self.UNTEN          # letzte Zeile des Scrollbereichs

    def einrichten(self):
        if not self.an:
            return
        g = shutil.get_terminal_size((100, 24))
        if g.lines < 14 or g.columns < 40:
            self.an = False
            return
        self.zeilen, self.spalten = g.lines, g.columns
        sys.stdout.write('\033[H\033[2J\033[3J\033[1;%dr\033[H' % self.oben())
        self.zeichnen()
        import atexit
        import signal
        atexit.register(self.aufraeumen)
        try:
            signal.signal(signal.SIGWINCH, lambda *_: self.groesse_neu())
            signal.signal(signal.SIGALRM, lambda *_: self._tick())
            signal.setitimer(signal.ITIMER_REAL, 2.0, 2.0)
        except Exception:
            pass

    def bot_dienst(self):
        status, wann = self._dienst
        if time.time() - wann > 10:
            self._dienst = (dienst_aktiv('pipix-telegram'), time.time())
        return self._dienst[0]

    @staticmethod
    def _subagenten():
        """Wie viele Subagenten laufen gerade? (jeder legt lauf/<pid>.json an)"""
        ordner, n = os.path.join(ORDNER, 'lauf'), 0
        try:
            for name in os.listdir(ordner):
                if not name.endswith('.json'):
                    continue
                try:
                    os.kill(int(name[:-5]), 0)
                    n += 1
                except (ValueError, ProcessLookupError):
                    pass
                except PermissionError:
                    n += 1
        except Exception:
            pass
        return n

    def _dock(self, b):
        import stufe as _stufe
        sicht = lambda x: len(_ANSI.sub('', x))
        k = lies_json(os.path.join(ORDNER, 'kontext.json'), {}) or {}
        prozent = int(k.get('prozent', 0))
        voll = max(0, min(10, (prozent + 5) // 10))
        kf = darstellung.kontextfarbe(prozent)
        st = lies_json(STATE, {}) or {}
        dienst = self.bot_dienst()
        if dienst != 'active':
            bot = '\033[31m● Bot %s\033[0m' % dienst
        elif st.get('busy'):
            bot = '\033[33m● arbeitet\033[0m'
        else:
            bot = '\033[32m● bereit\033[0m'
        modus = {'normal': '',
                 'auto': '\033[38;5;214m⏵⏵ automodus an\033[0m',
                 'plan': '\033[38;5;80m⏸ planmodus an\033[0m'}[MODUS['name']]
        subs = self._subagenten()
        # (Text, Wichtigkeit) — bei Platzmangel fliegt die kleinste Wichtigkeit zuerst raus
        # links: Modell · Kontext (· Modus · Subagenten)   rechts: Bot · Stufe — dazwischen frei
        ast = lies_json(os.path.join(ORDNER, 'anbieter_status.json'), {}) or {}
        if ast.get('ersatz') and time.time() - float(ast.get('ts', 0)) < 900:
            modell_teil = '\033[33m◆ %s via %s\033[0m' % (ast.get('modell') or modell_aktiv(), ast.get('aktiv'))
        elif ast.get('aktiv') is None and ast.get('fehler') and time.time() - float(ast.get('ts', 0)) < 900:
            modell_teil = '\033[31m◆ %s · kein Anbieter erreichbar\033[0m' % modell_aktiv()
        else:
            modell_teil = _grau('◆ ' + modell_aktiv())
        links = [(modell_teil, 3),
                 (_grau('Kontext ') + '\033[%sm%s\033[38;5;238m%s\033[0m' % (kf, '▰' * voll, '▱' * (10 - voll))
                  + ' \033[%sm%d%%%s\033[0m' % (kf, prozent, ' → /kompakt' if prozent >= 80 else ''), 5),
                 (modus, 9), ('\033[38;5;141m⧉ %d Sub\033[0m' % subs if subs else '', 8)]
        rechts = [(bot, 9), (darstellung.stufenbalken(_stufe.aktuell(), _stufe.STUFEN), 4)]
        links = [t for t in links if t[0]]
        punkt = _grau(' · ')
        breite_von = lambda gruppe: sicht(punkt.join(t for t, _ in gruppe))
        while breite_von(links) + breite_von(rechts) + 4 > b and len(links) + len(rechts) > 1:
            alle = links + rechts
            weg = min(alle, key=lambda t: t[1])
            (links if weg in links else rechts).remove(weg)
        l, r = punkt.join(t for t, _ in links), punkt.join(t for t, _ in rechts)
        status = ' ' + l + ' ' * max(2, b - 2 - sicht(l) - sicht(r)) + r
        regel = '\033[38;5;238m' + '─' * b + '\033[0m'
        if self.arbeitet:
            eingabe = _grau('❯ PIpix arbeitet …  Esc bricht ab')
        else:
            eingabe = _grau('❯')
        return regel, eingabe, status

    def _tick(self):
        """Alle 2 s: Infozeile auffrischen (Subagenten, Bot-Status), nur wenn sich etwas geaendert hat."""
        if self.an and not self._im_resize:
            try:
                self._menue()
            except Exception:
                pass
            if time.time() - self._voll_zuletzt < 2.0:
                return
            self._voll_zuletzt = time.time()
            try:
                self._fremde_zeigen()
            except Exception:
                pass
            self.zeichnen(nur_wenn_neu=True)

    def _menue(self, weg=False):
        """Befehlsmenue direkt ueber dem Dock; der Verlauf rueckt dafuer nach oben."""
        if not self.an or not (self.in_eingabe or weg):
            return
        zeilen = []
        if not weg:
            eintraege, fuss, wahl = EDITOR.menue()
            zeilen = menue_zeilen(eintraege, fuss, wahl, self.spalten, min(11, self.oben() - 2))
        if zeilen == self._menue_stand:
            return
        unten = self.oben() + 1
        out = '\0337'
        for r in range(unten - self.menue_hoehe + 1, unten + 1):
            out += '\033[%d;1H\033[2K' % r
        if zeilen:
            r, c = self.aus_pos
            anfang = unten - len(zeilen) + 1
            schub = r + (1 if c > 1 else 0) - anfang
            if schub > 0:
                out += '\033[%d;1H' % self.oben() + '\n' * schub
                self.aus_pos = (max(1, r - schub), c)
            for i, z in enumerate(zeilen):
                out += '\033[%d;1H\033[2K%s' % (anfang + i, z)
        self.menue_hoehe, self._menue_stand = len(zeilen), zeilen
        sys.stdout.write(out + '\0338')
        sys.stdout.flush()

    def _fremde_zeigen(self):
        """Nachrichten aus Telegram/Sprache/Display live ueber der Eingabe einblenden.
        Nur waehrend am Prompt gewartet wird; der Eingabe-Cursor bleibt, wo er ist."""
        if not self.in_eingabe or self.menue_hoehe:
            return
        import gespraech
        neu = gespraech.seit(self.gesehen_ts)
        if not neu:
            return
        self.gesehen_ts = max(float(e['ts']) for e in neu)
        zeilen = verlauf_zeilen([e for e in neu if e.get('quelle') != 'cli'], self.spalten)
        if not zeilen:
            return
        self.nur_kopf = False
        r, c = self.aus_pos
        out = '\0337\033[%d;%dH' % (r, c) + ('\n' if c > 1 else '')
        out += ''.join('\033[2K' + z + '\n' for z in zeilen)
        sys.stdout.write(out + '\0338')
        sys.stdout.flush()
        self.aus_pos = (min(r + (1 if c > 1 else 0) + len(zeilen), self.oben()), 1)

    def zeichnen(self, alle_sek=0.0, nur_wenn_neu=False):
        """Dock neu malen (die Eingabezeile nur, wenn gerade nicht getippt wird)."""
        if not self.an or (alle_sek and time.time() - self._zuletzt < alle_sek):
            return
        self._zuletzt = time.time()
        try:
            g = shutil.get_terminal_size((100, 24))
            if (g.lines, g.columns) != (self.zeilen, self.spalten) and not self._im_resize:
                return self.groesse_neu()
            regel, eingabe, status = self._dock(g.columns)
            h = self.zeilen
            out = '\0337'
            out += '\033[%d;1H\033[2K%s' % (h - 3, regel)
            if not self.in_eingabe:
                out += '\033[%d;1H\033[2K%s' % (h - 2, eingabe)
            out += '\033[%d;1H\033[2K%s' % (h - 1, regel)
            out += '\033[%d;1H\033[2K%s' % (h, status)
            if nur_wenn_neu and out == self._letztes:
                return
            self._letztes = out
            sys.stdout.write(out + '\0338')
            sys.stdout.flush()
        except Exception:
            pass

    def vor_eingabe(self):
        if not self.an:
            return
        if self._neu_beim_prompt:
            self._neu_beim_prompt = False
            g = shutil.get_terminal_size((100, 24))
            self.zeilen, self.spalten = g.lines, g.columns
            sys.stdout.write('\033[r\033[H\033[2J\033[3J\033[1;%dr\033[H' % self.oben())
            n = startbild(zwinkern=False)
            self.aus_pos = (min(n + 1, self.oben()), 1)
        else:
            pos = _cursor_pos()
            if pos:
                self.aus_pos = (min(pos[0], self.oben()), pos[1])
        self.in_eingabe = True
        self.zeichnen()
        sys.stdout.write('\033[%d;1H\033[2K' % (self.zeilen - 2))
        sys.stdout.flush()

    def eingabe_malen(self):
        """Menue und Eingabezeile; der Cursor bleibt in der Zeile."""
        self._menue()
        EDITOR.zeile_malen(self.zeilen - 2, self.spalten)

    def nach_eingabe(self):
        if not self.an or not self.in_eingabe:
            return
        self._menue(weg=True)
        self.in_eingabe = False
        self.zeichnen()
        r, c = self.aus_pos
        sys.stdout.write('\033[%d;%dH' % (r, c) + ('\n' if c > 1 else ''))
        sys.stdout.flush()

    def _eingabe_neu(self):
        self._menue_stand = None            # nach Groessenwechsel sicher neu malen
        self.eingabe_malen()

    def groesse_neu(self):
        """SIGWINCH: nie verschachtelt zeichnen. Kommt waehrenddessen noch eine Aenderung,
        wird danach genau einmal neu gezeichnet."""
        if not self.an:
            return
        if self._im_resize:
            self._nochmal = True
            return
        self._im_resize = True
        try:
            while True:
                self._nochmal = False
                self._groesse_neu()
                if not self._nochmal:
                    break
        finally:
            self._im_resize = False

    def _groesse_neu(self):
        try:
            self._menue(weg=True)          # alte Menuezeilen loeschen, der Takt malt neu
        except Exception:
            pass
        g = shutil.get_terminal_size((100, 24))
        h_alt, b_alt = self.zeilen, self.spalten
        self.zeilen, self.spalten = g.lines, g.columns
        if self.nur_kopf and not self.in_eingabe:
            self._neu_beim_prompt = True       # Start laeuft noch: vor dem Prompt neu aufbauen
            return
        if self.nur_kopf and self.in_eingabe:
            # Es steht nur der Kopf da: komplett neu zeichnen, wie Claude Code
            sys.stdout.write('\033[r\033[H\033[2J\033[3J\033[1;%dr\033[H' % self.oben())
            n = startbild(zwinkern=False)
            self.aus_pos = (min(n + 1, self.oben()), 1)
            self.zeichnen()
            return self._eingabe_neu()
        if self.in_eingabe:
            von = None
            if b_alt and self.spalten < b_alt:          # schmaler: Umbruchreste ueber dem Dock
                von = self.aus_pos[0] + 1
            elif h_alt and h_alt < self.zeilen:         # hoeher: alter Dock liegt jetzt im Verlauf
                von = max(1, h_alt - self.UNTEN + 1)
            out = ''
            if von:
                for r in range(von, self.oben() + 1):
                    out += '\033[%d;1H\033[2K' % r
            sys.stdout.write(out + '\033[1;%dr' % self.oben())
            self.aus_pos = (min(self.aus_pos[0], self.oben()), self.aus_pos[1])
            self.zeichnen()
            return self._eingabe_neu()
        # Ausgabe laeuft: unter dem Cursor stehen nur Reste des alten Docks
        sys.stdout.write('\033[J\0337\033[1;%dr\0338' % self.oben())
        self.zeichnen()

    def aufraeumen(self):
        if not self.an or not self.zeilen:
            return
        try:
            import signal
            signal.setitimer(signal.ITIMER_REAL, 0)
        except Exception:
            pass
        pos = None if self.in_eingabe else _cursor_pos(0.3)
        sys.stdout.write('\033[r\033[%d;1H\033[J' % (self.zeilen - self.UNTEN + 1))
        if pos and pos[0] <= self.oben():
            sys.stdout.write('\033[%d;%dH' % pos)
        sys.stdout.flush()
        self.an = False


def dunkel_k(k):
    genutzt, grenze = int(k.get('genutzt', 0)), int(k.get('grenze', 0) or 0)
    return ('(%s/%s)' % (_kurzzahl(genutzt), _kurzzahl(grenze))) if grenze else ''


def _kurzzahl(n):
    n = int(n or 0)
    return '%.1fM' % (n / 1e6) if n >= 1e6 else '%dk' % round(n / 1000) if n >= 1000 else str(n)


LEISTE = Dock()


# --------------------------------------------------------------------------
# Eingabe
# --------------------------------------------------------------------------
UNTER = {
    '/modell': lambda: modelle(), '/model': lambda: modelle(),
    '/stufe': lambda: ['niedrig', 'mittel', 'hoch', 'extrahoch', 'max'],
    '/effort': lambda: ['low', 'medium', 'high', 'xhigh', 'max'],
    '/modus': lambda: MODI, '/neu': lambda: ['leer'], '/clear': lambda: ['leer'],
    '/uebergabe': lambda: ['woche'],
    '/befunde': lambda: ['kritisch', 'hoch', 'mittel', 'info'],
    '/sub': lambda: ['an', 'aus', 'niedrig', 'mittel', 'hoch', 'extrem'],
    '/anbieter': lambda: ['neu', 'test', 'an', 'aus', 'weg', 'lernmodell'],
    '/skill': lambda: ['zeigen', 'installieren', 'weg', 'grossputz'],
    '/puls': lambda: ['jetzt', 'werte', 'liste', 'an', 'aus', 'alle', 'ruhe'],
    '/mcp': lambda: ['test', 'hinzufuegen', 'weg', 'an', 'aus', 'vertrauen', 'misstrauen'],
    '/plugins': lambda: [n for n, _an, _da in plugin_stand()],
    '/profil': lambda: ['weg'],
    '/denken': lambda: ['an', 'aus'],
    '/telegram': lambda: ['an', 'aus'], '/kontext': lambda: ['neu'], '/auto': lambda: ['an', 'aus'],
}
# Bei diesen Befehlen steht zuerst "(anzeigen)" = Befehl ohne Zusatz
MIT_ANZEIGE = ('/uebergabe', '/neu', '/clear', '/anbieter', '/skill', '/puls', '/mcp', '/plugins', '/profil', '/telegram', '/kontext', '/auto', '/sub', '/befunde')
# Beim Waehlen aus dem Menue erst uebernehmen, zweites Enter fuehrt aus
NACHFRAGEN = ('/aus', '/neustart', '/vergiss', '/memo_loeschen', '/clear', '/neu', '/bot-neustart')
# Brauchen noch freien Text
MIT_TEXT = ('/merke', '/suche', '/sag', '/plan')

HILFE_WERT = {
    ('/anbieter', 'neu'): 'Anbieter mit API-Schluessel dazuholen', ('/anbieter', 'test'): 'alle kurz anfragen',
    ('/anbieter', 'lernmodell'): 'billiges Modell fuers Lernen', ('/skill', 'installieren'): 'git-URL oder Ordner',
    ('/skill', 'grossputz'): 'alte Mitschnitte zu Skills verdichten', ('/mcp', 'hinzufuegen'): '<name> <befehl|url>',
}

_skill_merker = [0.0, []]


def skill_liste():
    """[(befehlsname, skillname, beschreibung)], 10 s gemerkt (Dateien lesen ist auf dem Pi teuer)."""
    if time.time() - _skill_merker[0] > 10:
        try:
            import skills
            _skill_merker[1] = [('/' + '-'.join(sk['name'].split()).lower(), sk['name'], sk['beschreibung'])
                                for sk in skills.liste()]
        except Exception:
            _skill_merker[1] = []
        _skill_merker[0] = time.time()
    return _skill_merker[1]


def _anbieter_namen():
    import anbieter
    return [a.get('name', '') for a in anbieter.kette(nur_aktive=False)]


def _mcp_namen():
    import mcp            # nur die Namen: in der Datei koennen Schluessel stehen
    return list((lies_json(mcp.DATEI, {}) or {}).get('mcpServers') or {})


def _zweite_stufe(befehl, wert):
    """Auswahl nach '/befehl wert ' — None: es gibt keine."""
    try:
        if befehl == '/skill' and wert in ('zeigen', 'weg'):
            return [sk[1] for sk in skill_liste()]
        if befehl == '/anbieter' and wert in ('an', 'aus', 'weg'):
            return _anbieter_namen()
        if befehl == '/anbieter' and wert == 'lernmodell':
            return ['aus'] + modelle()
        if befehl == '/mcp' and wert in ('test', 'weg', 'an', 'aus', 'vertrauen', 'misstrauen'):
            return _mcp_namen()
    except Exception:
        return []
    return None


def _braucht_mehr(befehl, wert):
    return ((befehl == '/skill' and wert in ('zeigen', 'weg', 'installieren'))
            or (befehl == '/anbieter' and wert in ('an', 'aus', 'weg', 'lernmodell'))
            or (befehl == '/mcp' and wert in ('hinzufuegen', 'weg', 'an', 'aus', 'vertrauen', 'misstrauen'))
            or (befehl == '/puls' and wert in ('alle', 'ruhe')))


def _aktueller_wert(befehl):
    try:
        if befehl == '/stufe':
            import stufe
            return stufe.aktuell()
        if befehl == '/modell':
            return modell_aktiv()
        if befehl == '/modus':
            return MODUS['name']
    except Exception:
        pass
    return None


def _eintrag(wert, name, hilfe='', aktiv=False, weiter=False):
    return {'wert': wert, 'name': name, 'hilfe': hilfe, 'aktiv': aktiv, 'weiter': weiter}


def menue_eintraege(puffer):
    """(eintraege, fusszeile) zum Getippten: '/' Befehle und Skills, danach die Auswahl."""
    if not puffer.startswith('/'):
        return [], ''
    teile = puffer.split(' ')
    kopf = teile[0].lower()
    befehl = ALIASE.get(kopf, kopf)
    if len(teile) == 1:
        namen = list(EIGENE) + [k for k in BOT_BEFEHLE if k not in EIGENE]
        treffer = [k for k in namen if k.startswith(kopf)] or [a for a in ALIASE if a.startswith(kopf)]
        treffer.sort(key=lambda k: k != kopf)          # genau Getipptes zuerst
        aus = []
        for k in treffer:
            ziel = ALIASE.get(k, k)
            hilfe = EIGENE[ziel][1] if ziel in EIGENE else BOT_BEFEHLE.get(ziel, '')
            if ziel in UNTER or ziel in MIT_TEXT:
                aus.append(_eintrag(k + ' ', k, hilfe, weiter=True))
            else:
                aus.append(_eintrag(k, k, hilfe, weiter=ziel in NACHFRAGEN))
        for k, name, beschr in skill_liste():
            if (k.startswith(kopf) or kopf[1:] and kopf[1:] in name.lower()) and k not in namen and k not in ALIASE:
                aus.append(_eintrag(k + ' ', k, 'Skill · ' + beschr, weiter=True))
        return aus, '↑↓ waehlen · Enter nehmen · Tab ergaenzen · Esc zu'

    rest = teile[-1].lower()
    if len(teile) == 2:
        liste = UNTER.get(kopf) or UNTER.get(befehl)
        if not liste:
            return [], ''
        jetzt = _aktueller_wert(befehl)
        schalter = ({n: '● an' if an else '○ aus' if da else '○ nicht angemeldet' for n, an, da in plugin_stand()}
                    if befehl == '/plugins' else {})
        aus = []
        if befehl in MIT_ANZEIGE and not rest:
            aus.append(_eintrag(kopf, '(anzeigen)', kopf + ' ohne Zusatz'))
        for w in liste():
            if w.lower().startswith(rest) or (befehl == '/modell' and rest in w.lower()):
                mehr = _braucht_mehr(befehl, w)
                aus.append(_eintrag('%s %s%s' % (kopf, w, ' ' if mehr else ''), w,
                                    'aktiv' if w == jetzt else schalter.get(w) or HILFE_WERT.get((befehl, w), ''),
                                    w == jetzt, mehr))
        return aus, '↑↓ waehlen · Enter nehmen · Esc zu'
    if len(teile) == 3:
        liste = _zweite_stufe(befehl, teile[1].lower())
        if not liste:
            return [], ''
        return ([_eintrag('%s %s %s' % (kopf, teile[1], w), w) for w in liste if rest in w.lower()],
                '↑↓ waehlen · Enter nehmen · Esc zu')
    return [], ''


def menue_zeilen(eintraege, fuss, wahl, breite, maximal):
    """Sichtbarer Ausschnitt rund um die Auswahl, die gewaehlte Zeile hervorgehoben."""
    if not eintraege or maximal < 2:
        return []
    platz = maximal - 1
    anfang = max(0, min(wahl - platz // 2, len(eintraege) - platz))
    if len(eintraege) > platz:
        fuss = '%d/%d · %s' % (wahl + 1, len(eintraege), fuss)
    zeilen = []
    for i in range(anfang, min(anfang + platz, len(eintraege))):
        e = eintraege[i]
        name = ('● ' if e['aktiv'] else '') + e['name']
        spalte = max(18, len(name) + 2)
        text = e['hilfe'][:max(0, breite - spalte - 4)]
        if i == wahl:
            inhalt = ('❯ %-*s%s' % (spalte, name, text))[:breite - 1]
            zeilen.append('\033[1;38;5;231;48;5;97m%-*s\033[0m' % (breite - 1, inhalt))
        else:
            zeilen.append('  \033[38;5;%dm%-*s\033[0m%s' % (114 if e['aktiv'] else 141, spalte, name, _grau(text)))
    zeilen.append(_grau(('  ' + fuss)[:breite - 1]))
    return zeilen


def _historie():
    try:
        import readline
        return [readline.get_history_item(i) for i in range(1, readline.get_current_history_length() + 1)]
    except Exception:
        return []


def _historie_merken(zeile):
    try:
        import readline
        if zeile and '\n' not in zeile and (not _historie() or _historie()[-1] != zeile):
            readline.add_history(zeile)
    except Exception:
        pass


EDITOR = eingabe.Editor(menue_eintraege, _historie, '/@modus')


def readline_einrichten():
    try:
        import readline
    except ImportError:
        return
    try:
        readline.read_history_file(HISTORY)
    except Exception:
        pass
    readline.set_history_length(500)
    import atexit
    atexit.register(lambda: _history_sichern(readline))

    alle = sorted(set(list(EIGENE) + list(BOT_BEFEHLE) + list(ALIASE) + ['/quit']))
    def ergaenze(text, zustand):
        puffer = readline.get_line_buffer()
        if ' ' in puffer:
            kopf = puffer.split()[0]
            kandidaten = [k for k in UNTER.get(kopf, lambda: [])() if k.startswith(text)]
        else:
            kandidaten = [k for k in alle if k.startswith(text)]
        return kandidaten[zustand] if zustand < len(kandidaten) else None

    readline.set_completer_delims(' ')
    readline.set_completer(ergaenze)
    readline.parse_and_bind('tab: complete')
    # Shift+Tab: Zeile mit Markierung abschicken -> main() schaltet den Modus und stellt den Text wieder her
    readline.parse_and_bind(r'"\e[Z": "\C-a' + MODUS_MARKE + r' \C-m"')


MODUS_MARKE = '/@modus'


def zeile_vorbelegen(text):
    """Naechste Eingabezeile mit text vorbelegen (nach Shift+Tab bleibt Getipptes stehen)."""
    try:
        import readline
    except ImportError:
        return
    if not text:
        return readline.set_pre_input_hook(None)

    def haken():
        readline.insert_text(text)
        readline.redisplay()
        readline.set_pre_input_hook(None)
    readline.set_pre_input_hook(haken)


def _history_sichern(readline):
    try:
        os.makedirs(ORDNER, exist_ok=True)
        readline.write_history_file(HISTORY)
    except Exception:
        pass


# --------------------------------------------------------------------------
# Kopfzeile: PIpix-Kopf aus avatar.json als Pixelgrafik (Halbbloecke) + Infos
# --------------------------------------------------------------------------
AVATAR_W = 60
# Lila -> Pink von oben nach unten (256 Farben, klappt auch ohne COLORTERM ueber SSH)
AVATAR_VERLAUF = [141, 141, 141, 177, 177, 177, 213, 213, 213, 212, 212, 212]
AVATAR_GESICHT = 233


def _avatar_frames(anim):
    """Alle Frames einer Animation als Raster (Liste von '0/1/2'-Zeilen) + ms-Liste."""
    a = lies_json(os.path.join(HIER, 'avatar.json'), {}) or {}
    try:
        an = a['anims'][anim]
        roh = [a['frames'][i] for i in an['frames']]
        return [[f[y * AVATAR_W:(y + 1) * AVATAR_W] for y in range(len(f) // AVATAR_W)] for f in roh], an['ms']
    except Exception:
        return [], []


def _avatar_klein(raster_liste, schritt):
    """Gemeinsam zuschneiden (damit Animationen nicht springen) und um 'schritt' verkleinern."""
    xs = [x for g in raster_liste for r in g for x, c in enumerate(r) if c != '0']
    ys = [y for g in raster_liste for y, r in enumerate(g) if r.strip('0')]
    if not xs:
        return []
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    aus = []
    for g in raster_liste:
        klein = []
        for y in range(y0, y1 + 1, schritt):
            zeile = ''
            for x in range(x0, x1 + 1, schritt):
                blk = [g[yy][xx] for yy in range(y, min(y + schritt, y1 + 1))
                       for xx in range(x, min(x + schritt, x1 + 1))]
                n2, n1 = blk.count('2'), blk.count('1')
                zeile += '2' if n2 * 3 >= len(blk) else '1' if n1 + n2 > len(blk) / 2 else '0'
            klein.append(zeile)
        if len(klein) % 2:
            klein.append('0' * len(klein[0]))
        aus.append(klein)
    return aus


def _avatar_ansi(raster):
    """Zwei Pixelzeilen pro Terminalzeile. Die obere Haelfte kommt immer aus dem
    Zellenhintergrund, die untere aus ▄: manche Terminals (macOS) zeichnen Blockzeichen
    nicht bis an den oberen Zeilenrand, Hintergrundfarbe fuellt dagegen die ganze Zelle."""
    hoehe = len(raster)

    def farbe(v, y):
        if v == '0':
            return None
        if v == '2':
            return AVATAR_GESICHT
        return AVATAR_VERLAUF[min(len(AVATAR_VERLAUF) - 1, y * len(AVATAR_VERLAUF) // max(1, hoehe))]

    zeilen = []
    for y in range(0, hoehe, 2):
        s = ''
        for o, u in zip(raster[y], raster[y + 1]):
            fo, fu = farbe(o, y), farbe(u, y + 1)
            if fo is None and fu is None:
                s += ' '
            elif fu is None:      # nur oben: invertiert, untere Haelfte = Terminalhintergrund
                s += '\033[7;38;5;%dm▄\033[0m' % fo
            elif fo is None:
                s += '\033[38;5;%dm▄\033[0m' % fu
            elif fo == fu:
                s += '\033[48;5;%dm \033[0m' % fo
            else:
                s += '\033[38;5;%d;48;5;%dm▄\033[0m' % (fu, fo)
        zeilen.append(s)
    return zeilen


def _avatar_mini(raster_liste, tw=12, th=8):
    """Avatar auf Maskottchen-Groesse (12x8 Pixel = 12 Spalten x 4 Zeilen) herunterrechnen."""
    xs = [x for g in raster_liste for r in g for x, c in enumerate(r) if c != '0']
    ys = [y for g in raster_liste for y, r in enumerate(g) if r.strip('0')]
    if not xs:
        return []
    x0, x1, y0, y1 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
    aus = []
    for g in raster_liste:
        bild = []
        for ty in range(th):
            ya, yb = y0 + (y1 - y0) * ty / th, y0 + (y1 - y0) * (ty + 1) / th
            zeile = ''
            for tx in range(tw):
                xa, xb = x0 + (x1 - x0) * tx / tw, x0 + (x1 - x0) * (tx + 1) / tw
                zellen = [g[y][x] for y in range(int(ya), max(int(ya) + 1, int(yb)))
                          for x in range(int(xa), max(int(xa) + 1, int(xb)))]
                n = len(zellen)
                n2, n1 = zellen.count('2'), zellen.count('1')
                zeile += ('2' if n2 / n >= 0.18 and (n1 + n2) / n >= 0.45
                          else '1' if (n1 + n2) / n >= 0.45 else '0')
            bild.append(zeile)
        aus.append(bild)
    return aus


def _faehigkeiten(herz):
    """Skills, Werkzeuge, heute Gelerntes — fuer die Kopfzeile."""
    teile = []
    try:
        import skills
        z = skills.liste()
        gel = sum(1 for x in z if x['quelle'] == 'gelernt')
        teile.append('%d Skills' % len(z) + (' (%d gelernt)' % gel if gel and gel != len(z) else ''))
    except Exception:
        pass
    if herz.get('werkzeuge'):
        teile.append('%d Werkzeuge' % herz['werkzeuge'])
    try:
        import mcp
        server, tools = mcp.anzahl()
        if server:
            teile.append('%d MCP' % server + (' (%d Werkzeuge)' % tools if tools else ''))
    except Exception:
        pass
    try:
        import lernschleife
        n = sum(1 for e in lernschleife.heute(1) if e.get('aktion') in ('neu', 'verbessern'))
        if n:
            teile.append('heute %d× dazugelernt' % n)
    except Exception:
        pass
    try:
        import puls
        p = puls.lade()
        if not p.get('aktiv'):
            teile.append('Puls aus')
        elif p.get('zuletzt'):
            teile.append('Puls vor %d min' % max(0, (time.time() - p['zuletzt']) // 60))
    except Exception:
        pass
    return teile or ['noch keine Skills']


def _hardware():
    """Geraet, Temperatur, freier RAM — billig aus /proc und /sys."""
    teile = []
    try:
        with open('/proc/device-tree/model') as f:
            m = f.read().strip('\x00 \n')
        teile.append(m.replace('Raspberry Pi', 'Pi').replace(' Model ', ' ').replace(' Rev ', ' r'))
    except Exception:
        pass
    try:
        with open('/sys/class/thermal/thermal_zone0/temp') as f:
            teile.append('%d°C' % (int(f.read()) // 1000))
    except Exception:
        pass
    try:
        info = {}
        with open('/proc/meminfo') as f:
            for z in f:
                k, v = z.split(':', 1)
                info[k] = int(v.split()[0])
        teile.append('RAM %d/%d MB frei' % (info['MemAvailable'] // 1024, info['MemTotal'] // 1024))
    except Exception:
        pass
    return teile


def passend(teile, platz):
    """So viele Angaben mit ' · ' wie in die Breite passen; nie umbrechen."""
    aus = ''
    for t in teile:
        neu = aus + ' · ' + t if aus else t
        if len(neu) > platz:
            break
        aus = neu
    if not aus and teile:
        aus = teile[0][:max(1, platz - 1)] + '…'
    return aus


def kopfzeile(zwinkern=True):
    """Kompakter Kopf wie bei Claude Code: Mini-PIpix links, drei Zeilen rechts.
    Gibt die Anzahl der geschriebenen Zeilen zurueck."""
    import socket
    import stufe
    import subagent
    try:
        host = socket.gethostname()
    except Exception:
        host = 'kali'
    sub = ('%s·%d' % (subagent.stufe(), subagent.parallel())) if subagent.ist_an() else 'aus'
    herz = lies_json(os.path.join(ORDNER, 'online.json'), {}) or {}
    if LEISTE.bot_dienst() != 'active' or time.time() - herz.get('zeit', 0) > 90:
        gateway = rot('✗ Agent offline')
    else:
        gateway = {'verbunden': gruen('● Telegram verbunden'), 'getrennt': rot('✗ Telegram getrennt')}.get(
            herz.get('telegram'), _grau('○ Telegram aus'))
    spalten = shutil.get_terminal_size((100, 24)).columns
    daneben = spalten >= 52                      # sonst steht der Text unter dem Logo
    platz = spalten - (17 if daneben else 2)     # 17 = Rand + Logo + Abstand
    erste = fett('PIpix Agent') + _grau(' · ') + gateway
    if len(_ANSI.sub('', erste)) > platz:
        erste = fett('PIpix Agent')
    texte = [
        erste,
        _grau(passend([modell_aktiv(), 'Denkstufe ' + stufe.aktuell(), 'Subagenten ' + sub], platz)),
        _grau(passend(_faehigkeiten(herz), platz)),
        _grau(passend(_hardware() + ['%s@%s' % (os.environ.get('USER', 'kali'), host)], platz)),
    ]
    if not FARBE:
        for t in texte:
            print(_ANSI.sub('', t))
        return len(texte)
    anim = 'sleeping' if LEISTE.bot_dienst() != 'active' else 'idle'
    roh, _ = _avatar_frames(anim)
    wink, wink_ms = _avatar_frames('wink') if anim == 'idle' else ([], [])
    bilder = _avatar_mini(roh[:1] + wink) if roh else []
    logo = [_avatar_ansi(b) for b in bilder]
    lb = len(bilder[0][0]) if bilder else 0
    hoehe = len(logo[0]) if logo else 0
    versatz = 1 if hoehe > len(texte) else 0      # Text auf Hoehe des Gesichts, nicht der Haare
    if daneben:
        zeilen = max(hoehe, len(texte) + versatz)
        for i in range(zeilen):
            l = logo[0][i] if i < hoehe else ' ' * lb
            t = texte[i - versatz] if 0 <= i - versatz < len(texte) else ''
            print(' ' + l + '   ' + t)
    else:
        for l in (logo[0] if logo else []):
            print(' ' + l)
        for t in texte:
            print(' ' + t)
        zeilen = hoehe + len(texte)
    if zwinkern and len(logo) > 1 and sys.stdout.isatty():
        try:
            def male(bild):
                out = ''
                for j, z in enumerate(bild):
                    out += '\033[%dA\r\033[1C%s\r\033[%dB' % (zeilen - j, z, zeilen - j)
                sys.stdout.write(out)
                sys.stdout.flush()
            time.sleep(0.4)
            for bild, ms in zip(logo[1:], wink_ms):
                if LEISTE._neu_beim_prompt:
                    break
                male(bild)
                time.sleep(min(ms, 300) / 1000)
            if not LEISTE._neu_beim_prompt:
                male(logo[0])
        except Exception:
            pass
    return zeilen


def startbild(zwinkern=True):
    """Kopf + Hinweise; gibt die Zeilenzahl zurueck (fuer das Neuzeichnen bei Groessenaenderung)."""
    n = kopfzeile(zwinkern)
    st = lies_json(STATE, {}) or {}
    bot = LEISTE.bot_dienst() if LEISTE.an else dienst_aktiv('pipix-telegram')
    print()
    n += 1
    if bot != 'active':
        print(rot('  pipix-telegram laeuft nicht (%s) — Auftraege bleiben liegen. '
                  'Starten: sudo systemctl start pipix-telegram' % bot))
        n += 1
    elif st.get('busy'):
        print(gelb('  PIpix arbeitet gerade: ' + str(st.get('text') or '')[:70]))
        n += 1
    return n


def banner():
    return startbild()


def befehl_ausfuehren(zeile):
    kopf, _, arg = zeile.partition(' ')
    kopf, arg = kopf.lower(), arg.strip()
    kopf = ALIASE.get(kopf, kopf)
    if kopf in ('/quit', '/exit', '/q'):
        raise EOFError
    if kopf in EIGENE:
        try:
            EIGENE[kopf][0](arg)
        except Exception as e:
            print(rot('Fehler: %s: %s' % (type(e).__name__, e)))
        return
    if kopf == '/':
        return b_hilfe()
    if kopf not in BOT_BEFEHLE:
        for befehlsname, name, _beschr in skill_liste():
            if befehlsname == kopf:
                if not arg:
                    return print(dunkel('Skill %s: schreib dahinter, was er tun soll.' % name))
                return auftrag('Nutze den Skill "%s" (zuerst laden) fuer diesen Auftrag: %s' % (name, arg))
    auftrag(zeile)      # Bot-Befehl (/merke, /suche, ...) oder unbekannt -> der Bot antwortet


def prompt_text():
    zusatz = {'normal': '', 'auto': ' ⚡auto', 'plan': ' ◇plan'}[MODUS['name']]
    if not FARBE:
        return '\npipix%s › ' % zusatz
    farbe = {'normal': '', 'auto': '\001\033[33m\002', 'plan': '\001\033[36m\002'}[MODUS['name']]
    return '\n\001\033[35m\002pipix\001\033[0m\002%s%s\001\033[0m\002 › ' % (farbe, zusatz)


def _stand():
    hier = os.path.dirname(os.path.realpath(__file__))
    return max(os.path.getmtime(os.path.join(hier, n)) for n in ('pipix_cli.py', 'eingabe.py'))


GESTARTET = [0.0, False]


def veraltet_melden():
    """Einmal Bescheid sagen, wenn PIpix nach dem Start dieses Fensters erneuert wurde."""
    try:
        if GESTARTET[0] and not GESTARTET[1] and _stand() > GESTARTET[0]:
            GESTARTET[1] = True
            print(gelb('↻ PIpix wurde erneuert. Bitte /quit und neu starten, dieses Fenster ist noch alt.'))
    except OSError:
        pass


def main():
    GESTARTET[0] = time.time()
    args = sys.argv[1:]
    if args and args[0] == 'update':
        import update
        sys.exit(update.main(args[1:]))
    if args and args[0] in ('-h', '--hilfe', '--help'):
        print(__doc__)
        print('Modi: --auto  --plan   (z. B.  pipix --plan "richte einen Nachtscan ein")')
        return 0
    while args and args[0] in ('--auto', '--plan', '--normal'):
        MODUS['name'] = args.pop(0)[2:]
    if args:                                 # Einmal-Modus: pipix "frage"
        text = ' '.join(args).strip()
        kopf = text.split()[0].lower() if text.startswith('/') else ''
        if ALIASE.get(kopf, kopf) in EIGENE or kopf in ('/hilfe', '/help'):
            befehl_ausfuehren(text)
        else:
            auftrag(text)
        return 0
    readline_einrichten()
    LEISTE.einrichten()
    LEISTE.nur_kopf = True
    banner()
    ctrl_c = 0
    while True:
        try:
            veraltet_melden()
            LEISTE.vor_eingabe()
            if LEISTE.an:
                zeile = EDITOR.lesen(LEISTE.eingabe_malen).strip()
                if not zeile.startswith(MODUS_MARKE):
                    _historie_merken(zeile)
                EDITOR.neu('')
            else:
                zeile = input(prompt_text()).strip()
            LEISTE.nach_eingabe()
            ctrl_c = 0
            if zeile.startswith(MODUS_MARKE):      # Shift+Tab
                rest = zeile[len(MODUS_MARKE):].strip()
                MODUS['name'] = MODI[(MODI.index(MODUS['name']) + 1) % len(MODI)]
                if not LEISTE.an and sys.stdout.isatty():   # die Markierungszeile ueberschreiben
                    sys.stdout.write('\033[1A\r\033[K')
                if LEISTE.an:
                    EDITOR.neu(rest)
                else:
                    zeile_vorbelegen(rest)
                continue
        except EOFError:
            LEISTE.nach_eingabe()
            print(dunkel('Tschuess.'))
            return 0
        except KeyboardInterrupt:
            EDITOR.neu('')
            LEISTE.nach_eingabe()
            ctrl_c += 1
            if ctrl_c >= 2:
                print(dunkel('Tschuess.'))
                return 0
            print(dunkel('(nochmal Ctrl+C oder /quit zum Beenden)'))
            continue
        if not zeile:
            continue
        LEISTE.nur_kopf = False
        if LEISTE.an:                              # eigene Eingabe in den Verlauf, wie bei Claude Code
            if '\n' in zeile:           # grosse Eingabe kompakt zeigen
                erste = next((z.strip() for z in zeile.split('\n') if z.strip()), '')
                print('\033[38;5;252;48;5;237m ❯ ⇡ %d Zeilen · %.1f KB eingelesen \033[0m %s' % (
                    zeile.count('\n') + 1, len(zeile.encode()) / 1024, dunkel(erste[:40])))
            else:
                print('\033[38;5;252;48;5;237m ❯ %s \033[0m' % zeile)
        LEISTE.arbeitet = True
        LEISTE.zeichnen()
        try:
            if zeile.startswith('/'):
                befehl_ausfuehren(zeile)
            else:
                auftrag(zeile)
        except EOFError:
            print(dunkel('Tschuess.'))
            return 0
        finally:
            LEISTE.arbeitet = False
        if LEISTE.an:
            print()


if __name__ == '__main__':
    raise SystemExit(main())
