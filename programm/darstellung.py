#!/usr/bin/env python3
"""Saubere Terminal-Darstellung fuer die PIpix-CLI: Markdown setzen, Werkzeugschritte kurz zeigen.

Satz bekommt die Antwort Zeile fuer Zeile (auch waehrend sie entsteht). Nur Standardbibliothek.
"""
import json
import re
import textwrap

FETT, CODE, DUNKEL, WEISS, VIOLETT, GRUEN, ROT, AUS = (
    '\033[1m', '\033[38;5;117m', '\033[38;5;245m', '\033[38;5;255m', '\033[38;5;141m', '\033[38;5;114m',
    '\033[38;5;203m', '\033[0m')
_ANSI = re.compile(r'\033\[[0-9;]*m')


def nackt(text):
    return _ANSI.sub('', text)


# --- Fliesstext -------------------------------------------------------------
def _umbrechen(text, breite, farbe=True):
    """Umbrechen mit **fett** und `code`, ohne dass die Farbcodes die Breite verfaelschen."""
    text = re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)', r'\1 (\2)', text)
    text = re.sub(r'\*\*(.+?)\*\*', '\x01\\1\x02', text)
    text = re.sub(r'`([^`]+)`', '\x03\\1\x04', text)
    zeilen = textwrap.wrap(text, max(20, breite), replace_whitespace=False, drop_whitespace=True) or ['']
    aus, offen = [], ''
    for z in zeilen:
        z = offen + z
        offen = ''
        for auf, zu in (('\x01', '\x02'), ('\x03', '\x04')):
            if z.rfind(auf) > z.rfind(zu):
                offen, z = offen + auf, z + zu
        if farbe:
            z = z.replace('\x01', FETT).replace('\x03', CODE).replace('\x02', AUS).replace('\x04', AUS)
        else:
            z = re.sub('[\x01-\x04]', '', z)
        aus.append(z)
    return aus


# --- Tabellen ---------------------------------------------------------------
def _tabelle(rohzeilen, breite, farbe=True):
    zeilen = [[c.strip() for c in z.strip().strip('|').split('|')] for z in rohzeilen]
    zeilen = [z for z in zeilen if not all(re.match(r'^:?-{2,}:?$', c) or not c for c in z)]
    if not zeilen:
        return []
    n = max(len(z) for z in zeilen)
    zeilen = [[re.sub(r'\*\*|`', '', c) for c in z] + [''] * (n - len(z)) for z in zeilen]
    w = [max(1, max(len(z[i]) for z in zeilen)) for i in range(n)]
    platz = max(n * 6, breite - 3 * n - 1)
    while sum(w) > platz and max(w) > 6:
        w[w.index(max(w))] -= 1
    d, aus_ = (DUNKEL, AUS) if farbe else ('', '')
    strich = lambda l, m, r: d + l + m.join('─' * (x + 2) for x in w) + r + aus_
    aus = [strich('┌', '┬', '┐')]
    for nr, z in enumerate(zeilen):
        teile = [textwrap.wrap(c, w[i]) or [''] for i, c in enumerate(z)]
        for k in range(max(len(t) for t in teile)):
            felder = []
            for i, t in enumerate(teile):
                inhalt = (t[k] if k < len(t) else '').ljust(w[i])
                felder.append(FETT + inhalt + AUS if farbe and nr == 0 else inhalt)
            aus.append(d + '│' + aus_ + ' ' + (' ' + d + '│' + aus_ + ' ').join(felder) + ' ' + d + '│' + aus_)
        if nr == 0 and len(zeilen) > 1:
            aus.append(strich('├', '┼', '┤'))
    aus.append(strich('└', '┴', '┘'))
    return aus


class Satz:
    """Setzt eine Antwort: erster Absatz mit Punkt, Rest eingerueckt."""

    def __init__(self, breite, farbe=True):
        self.breite, self.farbe = breite, farbe
        self.erste, self.code, self.tabelle, self.leer = True, False, [], False

    def _f(self, code, text):
        return code + text + AUS if self.farbe else text

    def _raus(self, zeilen):
        aus = []
        for z in zeilen:
            if self.erste and nackt(z).strip():
                aus.append(self._f(WEISS, '⏺ ') + z)
                self.erste = False
            else:
                aus.append('  ' + z)
        return aus

    def _tabelle_fertig(self):
        if not self.tabelle:
            return []
        z, self.tabelle = _tabelle(self.tabelle, self.breite - 2, self.farbe), []
        return self._raus(z)

    def zeile(self, z):
        z = z.rstrip()
        if z.lstrip().startswith('```'):
            self.code = not self.code
            return self._tabelle_fertig()
        if self.code:
            return self._raus(['  ' + self._f(CODE, z)])
        if z.lstrip().startswith('|') and z.count('|') >= 2:
            self.tabelle.append(z)
            return []
        aus = self._tabelle_fertig()
        if not z.strip():
            if not self.leer and not self.erste:
                aus.append('')
            self.leer = True
            return aus
        self.leer = False
        breite = self.breite - 4
        if re.match(r'^\s*#{1,6}\s', z):
            titel = re.sub(r'\*\*|`', '', z.lstrip().lstrip('#').strip())
            return aus + self._raus([self._f(FETT + VIOLETT, t) for t in textwrap.wrap(titel, breite)])
        if re.match(r'^\s*([-*_])\1{2,}\s*$', z):
            return aus + self._raus([self._f(DUNKEL, '─' * min(40, breite))])
        punkt = re.match(r'^(\s*)([-*•]|\d+[.)])\s+(.*)$', z)
        if punkt:
            ein = ' ' * min(6, len(punkt.group(1)))
            marke = '•' if punkt.group(2) in '-*•' else punkt.group(2)
            teile = _umbrechen(punkt.group(3), breite - len(ein) - len(marke) - 1, self.farbe)
            return aus + self._raus([ein + self._f(VIOLETT, marke) + ' ' + teile[0]]
                                    + [ein + ' ' * (len(marke) + 1) + t for t in teile[1:]])
        if z.lstrip().startswith('>'):
            return aus + self._raus([self._f(DUNKEL, '▎ ') + t
                                     for t in _umbrechen(z.lstrip(' >'), breite - 2, self.farbe)])
        return aus + self._raus(_umbrechen(z, breite, self.farbe))

    def fertig(self):
        return self._tabelle_fertig()


def antwort(text, breite, farbe=True):
    s = Satz(breite, farbe)
    aus = []
    for z in str(text).strip().split('\n'):
        aus += s.zeile(z)
    return aus + s.fertig()


# --- Werkzeugschritte -------------------------------------------------------
NAMEN = {
    'shell_readonly': 'Befehl', 'read_file': 'Liest', 'list_dir': 'Ordner', 'system_status': 'Systemstatus',
    'web_suche': 'Websuche', 'seite_lesen': 'Webseite', 'seite_js': 'Webseite', 'seite_ansehen': 'Webseite ansehen',
    'wikipedia': 'Wikipedia', 'github_suche': 'GitHub-Suche', 'youtube_suche': 'YouTube-Suche',
    'youtube_transkript': 'Transkript', 'bild_ansehen': 'Bild ansehen', 'wissen_merken': 'Merken',
    'gedaechtnis_suche': 'Gedächtnis', 'aufgaben': 'Aufgaben', 'skill_laden': 'Skill laden',
    'datei_schicken': 'Datei schicken', 'telegram_senden': 'Telegram', 'telegram_dokument': 'Dokument senden',
    'bericht_erstellen': 'Bericht', 'recherche_parallel': 'Recherche', 'nmap_scan': 'Netzscan',
    'plan_anlegen': 'Plan anlegen', 'memos_holen': 'Memos', 'briefing': 'Briefing', 'wecker_stellen': 'Wecker',
}
_HAUPTFELD = ('command', 'path', 'pfad', 'url', 'frage', 'begriff', 'suche', 'name', 'ziel', 'titel', 'text')


def werkzeug(eintrag, breite, farbe=True):
    """'name({...})' aus dem Protokoll -> '⏺ Name  Hauptangabe'."""
    m = re.match(r'^([A-Za-z0-9_]+)\((.*)\)?\s*$', eintrag, re.S)
    name, rest = (m.group(1), m.group(2).rstrip(')')) if m else (eintrag, '')
    wert = ''
    for feld in _HAUPTFELD:
        f = re.search(r'"%s":\s*"((?:\\.|[^"\\])*)' % feld, rest)
        if f:
            try:
                wert = json.loads('"%s"' % f.group(1))
            except ValueError:
                wert = f.group(1)
            break
    if name.startswith('mcp_'):
        teile = name.split('_', 2)
        titel = '%s: %s' % (teile[1].capitalize(), teile[2] if len(teile) > 2 else '')
    else:
        titel = NAMEN.get(name, name.replace('_', ' ').capitalize())
    wert = ' '.join(str(wert).split())
    platz = max(10, breite - len(titel) - 5)
    if len(wert) > platz:
        wert = wert[:platz - 1] + '…'
    if not farbe:
        return '⏺ %s  %s' % (titel, wert)
    return '%s⏺%s %s%s%s  %s%s%s' % (GRUEN, AUS, FETT, titel, AUS, DUNKEL, wert, AUS)


def ergebnis(eintrag, breite, farbe=True):
    """'name → ✓ ausgabe' -> eingerueckte, kurze Ergebniszeile."""
    m = re.match(r'^\S+ → (✓|✗)\s*(.*)$', eintrag, re.S)
    gut, text = (m.group(1) == '✓', m.group(2)) if m else (True, eintrag)
    aus = re.search(r'"(?:stdout|error)":\s*"((?:\\.|[^"\\])*)', text)
    if aus:
        text = aus.group(1).replace('\\n', ' · ').replace('\\"', '"')
    text = ' '.join(text.split()).strip(' ·') or ('fertig' if gut else 'Fehler')
    platz = max(10, breite - 7)
    if len(text) > platz:
        text = text[:platz - 1] + '…'
    if not farbe:
        return '  ⎿ ' + text
    return '  %s⎿%s %s%s%s' % (DUNKEL, AUS, DUNKEL if gut else ROT, text, AUS)


# --- Statuszeile: Neonfarben ------------------------------------------------
STUFENFARBE = {'niedrig': 51, 'mittel': 46, 'hoch': 226, 'extrahoch': 208, 'max': 199}


def stufenbalken(name, stufen):
    """'▮▮▮▯▯ hoch': je Stufe eine eigene Neonfarbe."""
    teile = ''.join('\033[38;5;%dm▮' % STUFENFARBE.get(s, 245) if i <= stufen.index(name) else '\033[38;5;238m▯'
                    for i, s in enumerate(stufen))
    return '%s %s\033[1;38;5;%dm%s%s' % (teile, AUS, STUFENFARBE.get(name, 245), name, AUS)


def kontextfarbe(prozent):
    """Neongruen, ab 50 gelb, ab 70 orange, ab 80 rot."""
    return '1;38;5;196' if prozent >= 80 else '1;38;5;208' if prozent >= 70 else '38;5;226' if prozent >= 50 else '38;5;46'


# --- Gesichter: dieselben Stimmungen wie die Tamagotchi auf dem Display ------
# Mini-Fassung des Logos in einer Zeile: linker Zopf, Gesicht, rechter Zopf. Augen wie im Original (schraeg).
_AUGEN = {
    'idle': ('◣‿◢', '—‿—'),      'happy': ('^‿^', '^▿^'),        'play': ('^▿^', '◠▿◠'),
    'love': ('♥‿♥', '♡‿♡'),      'eating': ('◠~◠', '◠o◠'),       'hungry': ('◣o◢', '◣O◢'),
    'sad': ('◤︵◥', '·︵·'),       'serious': ('◣_◢', '▸_◂'),      'angry': ('◣▁◢', '◣▃◢'),
    'surprised': ('●o●', '○o○'), 'confused': ('●_○', '○_●'),    'wink': ('◣‿—', '—‿◢'),
    'sleepy': ('—_—', '‾_‾'),    'sleeping': ('—.—', '—o—'),
}
GESICHTER = {name: tuple('◟(%s)◤' % a for a in paar) for name, paar in _AUGEN.items()}


def mini_farbig(bild):
    """Markenverlauf: Zoepfe violett, Gesicht pink."""
    return '\033[38;5;141m%s\033[38;5;213m%s\033[38;5;177m%s%s' % (bild[0], bild[1:-1], bild[-1], AUS)


# Taetigkeit -> (Stimmungen im Wechsel, Wort)
TAETIGKEIT = {
    'denken':   (('serious', 'confused', 'wink'), 'grübelt'),
    'schreiben': (('happy', 'wink', 'idle'), 'schreibt'),
    'suchen':   (('surprised', 'play', 'surprised'), 'stöbert'),
    'lesen':    (('eating', 'idle', 'eating'), 'liest'),
    'befehl':   (('serious', 'angry', 'serious'), 'werkelt'),
    'merken':   (('love', 'wink'), 'merkt sich was'),
    'fehler':   (('sad', 'confused'), 'hakt kurz'),
    'warten':   (('hungry', 'idle'), 'wartet'),
    'zaeh':     (('sleepy', 'sleeping'), 'braucht noch'),
    'los':      (('idle', 'play'), 'legt los'),
}


def taetigkeit(typ, text, strom, sekunden_still):
    """Aus dem letzten Protokolleintrag und dem Modellstrom die Taetigkeit ableiten."""
    if sekunden_still > 45:
        return 'zaeh'
    if strom == 'text':
        return 'schreiben'
    if strom == 'denk':
        return 'denken'
    if typ == 'error' or (typ == 'result' and ' → ✗' in text):
        return 'fehler'
    if typ == 'memory':
        return 'merken'
    if typ in ('tool', 'exec'):
        name = text.split('(', 1)[0]
        if name.startswith('shell') or typ == 'exec':
            return 'befehl'
        if re.search(r'suche|recherche|wikipedia|netz|nmap|searchsploit', name):
            return 'suchen'
        if re.search(r'lesen|read|list|seite|ansehen|transkript|memos|skill', name):
            return 'lesen'
        if re.search(r'merken|gedaechtnis|wissen', name):
            return 'merken'
        return 'befehl'
    if typ in ('think', 'result'):
        return 'denken'
    return 'los'


def flipptempo(zeichen_je_sekunde):
    """Bilder pro Sekunde: ruhig 1,5, bei schnell durchratternder Schrift bis 10."""
    return 1.5 + min(8.5, max(0.0, zeichen_je_sekunde) / 45.0)


def gesicht(art, takt):
    """Gesicht und Wort; wechselt alle paar Takte durch die Stimmungen."""
    stimmungen, wort = TAETIGKEIT[art]
    bilder = [b for s in stimmungen for b in GESICHTER[s]]
    return bilder[(takt // 4) % len(bilder)], wort
