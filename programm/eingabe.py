#!/usr/bin/env python3
"""Eigene Eingabezeile mit auswaehlbarem Menue fuer die PIpix-CLI.

readline kann waehrend des Tippens keine Auswahl steuern, darum liest diese Zeile
die Tasten selbst:

  Menue offen:  ↑ ↓ waehlen · Enter nehmen · Tab uebernehmen · Esc schliessen
  sonst:        ↑ ↓ Verlauf · ← → Pos1 Ende · Ctrl+A E U K W

Ein Menueeintrag ist ein dict: wert (neue Zeile), name, hilfe, aktiv, weiter
(True = nur uebernehmen, noch nicht ausfuehren). Nur Standardbibliothek.
"""
import codecs
import os
import re
import select
import sys
import time

PROMPT = '\033[1m❯\033[0m '
FOLGEN = {
    '[A': 'hoch', 'OA': 'hoch', '[B': 'runter', 'OB': 'runter', '[C': 'rechts', 'OC': 'rechts',
    '[D': 'links', 'OD': 'links', '[H': 'pos1', 'OH': 'pos1', '[1~': 'pos1', '[7~': 'pos1',
    '[F': 'ende', 'OF': 'ende', '[4~': 'ende', '[8~': 'ende', '[3~': 'entf', '[Z': 'shifttab',
}
STEUER = {'\r': 'enter', '\n': 'enter', '\t': 'tab', '\x7f': 'rueck', '\x08': 'rueck', '\x01': 'pos1',
          '\x05': 'ende', '\x15': 'leeren', '\x0b': 'restweg', '\x17': 'wortweg', '\x04': 'strg_d',
          '\x10': 'hoch', '\x0e': 'runter'}


def zerlege(text):
    """Rohtext in Tasten teilen: Namen fuer Sondertasten, sonst einzelne Zeichen.
    Rueckgabe (tasten, rest) — rest ist eine noch unvollstaendige Escape-Folge."""
    tasten, i = [], 0
    while i < len(text):
        z = text[i]
        if z != '\x1b':
            if z in STEUER:
                tasten.append((STEUER[z], ''))
            elif z >= ' ':
                tasten.append(('zeichen', z))
            i += 1
            continue
        folge = text[i + 1:i + 2]
        if folge not in ('[', 'O'):
            if not folge:
                return tasten, text[i:]
            tasten.append(('esc', ''))
            i += 1
            continue
        j = i + 2
        while j < len(text) and not ('@' <= text[j] <= '~'):
            j += 1
        if j >= len(text):
            return tasten, text[i:]
        name = FOLGEN.get(text[i + 1:j + 1])
        if name:
            tasten.append((name, ''))
        i = j + 1
    return tasten, ''


EINFUEGEN_AN, EINFUEGEN_AUS = '\x1b[?2004h', '\x1b[?2004l'
ANFANG, ENDE = '\x1b[200~', '\x1b[201~'


def vorrat_leeren():
    """Alles verwerfen, was schon im Eingabepuffer liegt (nie als Antwort oder Auftrag werten)."""
    try:
        import termios
        termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    except Exception:
        pass


class Waechter:
    """Tastatur waehrend PIpix arbeitet: Esc bricht ab, Enter schickt eine weitere Nachricht hinterher
    (sie kommt in die Warteschlange des Bots), Getipptes ohne Enter wartet in der Eingabezeile."""

    def __init__(self, editor):
        self.editor, self.fd, self.alt = editor, None, None
        self.nachrichten = []               # waehrend der Arbeit mit Enter abgeschickte Zusatz-Nachrichten

    def __enter__(self):
        try:
            import termios
            import tty
            if sys.stdin.isatty():
                self.fd = sys.stdin.fileno()
                self.alt = termios.tcgetattr(self.fd)
                tty.setcbreak(self.fd, termios.TCSADRAIN)
                sys.stdout.write(EINFUEGEN_AN)
                self.entschluesseln = codecs.getincrementaldecoder('utf-8')('replace')
                self.offen = None
        except Exception:
            self.fd = None
        return self

    def __exit__(self, *_):
        if self.fd is not None:
            import termios
            sys.stdout.write(EINFUEGEN_AUS)
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.alt)
        return False

    def warten(self, sekunden):
        """So lange warten; True = Esc gedrueckt."""
        if self.fd is None:
            time.sleep(sekunden)
            return False
        if not select.select([self.fd], [], [], sekunden)[0]:
            return False
        stueck = ''
        while select.select([self.fd], [], [], 0.05)[0]:
            roh = os.read(self.fd, 4096)
            if not roh:
                break
            stueck += self.entschluesseln.decode(roh)
        if stueck == '\x1b' and self.offen is None:
            return True
        e = self.editor
        vorher, e.vorrat = e.vorrat, []
        _rest, self.offen = e._aufteilen(stueck, self.offen)
        for name, wert in e.vorrat:
            if name == 'enter':
                t = e.text.strip()
                if t and not t.startswith('/') and not (e.modus_marke and t.startswith(e.modus_marke)):
                    self.nachrichten.append(e.ausklappen(e.text))
                    e.neu('')
                elif t.startswith('/'):
                    e.neu('')                       # Befehle gehen erst am Prompt
            elif name == 'einfuegen':
                e.einfuegen(wert)
            elif name in ('zeichen', 'rueck', 'links', 'rechts', 'pos1', 'ende', 'leeren', 'wortweg'):
                e.taste(name, wert)
        e.vorrat = vorher
        return False


class Editor:
    def __init__(self, vorschlaege, historie=lambda: [], modus_marke=''):
        self.vorschlaege = vorschlaege      # puffer -> (eintraege, fusszeile)
        self.historie = historie            # -> Liste aelterer Eingaben
        self.modus_marke = modus_marke
        self.vorrat = []                    # schon gelesene, noch nicht verarbeitete Tasten
        self.aktiv = False
        self.einfuegungen = {}              # Platzhalter -> eingefuegter mehrzeiliger Text
        self.neu('')

    def neu(self, text):
        self.text, self.pos = text, len(text)
        self.wahl, self.zu = None, None
        self._alt, self._hist_i, self._entwurf = None, None, ''

    # --- Menue ---------------------------------------------------------------
    def menue(self):
        """(eintraege, fuss, gewaehlter Index) zum aktuellen Text."""
        if self.zu == self.text or self._hist_i is not None:
            return [], '', 0
        if self._alt is None or self._alt[0] != self.text:
            self._alt = (self.text,) + tuple(self.vorschlaege(self.text))
        eintraege, fuss = self._alt[1], self._alt[2]
        if not eintraege:
            return [], '', 0
        if self.wahl is None:
            wahl = next((i for i, e in enumerate(eintraege) if e.get('aktiv')), 0)
        else:
            wahl = self.wahl % len(eintraege)
        return eintraege, fuss, wahl

    def _setze(self, text, pos=None):
        self.text = text
        self.pos = len(text) if pos is None else pos
        self.wahl, self._hist_i = None, None

    # --- Tasten --------------------------------------------------------------
    def taste(self, name, zeichen=''):
        """Eine Taste verarbeiten. Rueckgabe: fertige Zeile oder None."""
        eintraege, _fuss, wahl = self.menue()
        t, p = self.text, self.pos
        if name == 'zeichen':
            self._setze(t[:p] + zeichen + t[p:], p + 1)
        elif name == 'enter':
            if eintraege:
                e = eintraege[wahl]
                if e['wert'].strip() == t.strip() or not e.get('weiter'):
                    return e['wert'].strip()
                self._setze(e['wert'])
            else:
                return t
        elif name == 'tab':
            if eintraege:
                self._setze(eintraege[wahl]['wert'])
        elif name in ('hoch', 'runter'):
            if eintraege:
                self.wahl = (wahl + (-1 if name == 'hoch' else 1)) % len(eintraege)
            else:
                self._blaettern(-1 if name == 'hoch' else 1)
        elif name == 'esc':
            if eintraege:
                self.zu = t
            else:
                self._setze('')
        elif name == 'rueck' and p:
            self._setze(t[:p - 1] + t[p:], p - 1)
        elif name == 'entf':
            self._setze(t[:p] + t[p + 1:], p)
        elif name == 'links':
            self.pos = max(0, p - 1)
        elif name == 'rechts':
            self.pos = min(len(t), p + 1)
        elif name == 'pos1':
            self.pos = 0
        elif name == 'ende':
            self.pos = len(t)
        elif name == 'leeren':
            self._setze(t[p:], 0)
        elif name == 'restweg':
            self._setze(t[:p], p)
        elif name == 'wortweg':
            links = t[:p].rstrip()
            links = links[:links.rfind(' ') + 1]
            self._setze(links + t[p:], len(links))
        elif name == 'shifttab':
            return ('%s %s' % (self.modus_marke, t)).strip()
        elif name == 'strg_d':
            if not t:
                raise EOFError
            self._setze(t[:p] + t[p + 1:], p)
        return None

    def _blaettern(self, richtung):
        alt = self.historie()
        if not alt:
            return
        if self._hist_i is None:
            if richtung > 0:
                return
            self._entwurf, i = self.text, len(alt) - 1
        else:
            i = max(0, self._hist_i + richtung)
        if i >= len(alt):
            self._setze(self._entwurf)
            return
        self._setze(alt[i])
        self._hist_i = i

    # --- Einfuegen -----------------------------------------------------------
    def einfuegen(self, roh):
        """Eingefuegtes bleibt EINE Nachricht: mehrzeilig als Platzhalter, nie zeilenweise abschicken."""
        text = roh.replace('\r\n', '\n').replace('\r', '\n')
        text = re.sub(r'\x1b\[[0-9;?]*[ -/]*[@-~]|[\x00-\x08\x0b-\x1f\x7f]', '', text).replace('\t', '    ')
        text = text.strip('\n')
        if '\n' in text:
            marke = '⟦Text %d: %d Zeilen⟧' % (len(self.einfuegungen) + 1, text.count('\n') + 1)
            self.einfuegungen[marke] = text
            text = marke
        self._setze(self.text[:self.pos] + text + self.text[self.pos:], self.pos + len(text))

    def ausklappen(self, zeile):
        """Platzhalter in der fertigen Zeile wieder durch den Text ersetzen."""
        if self.modus_marke and zeile.startswith(self.modus_marke):
            return zeile                    # nur Moduswechsel, Eingabe bleibt stehen
        for marke, text in self.einfuegungen.items():
            zeile = zeile.replace(marke, '\n' + text + '\n')
        self.einfuegungen = {}
        return zeile.strip('\n')

    # --- Anzeige und Lesen ---------------------------------------------------
    def zeile_malen(self, reihe, breite):
        """Eingabezeile in Terminalreihe `reihe`; lange Texte rollen seitlich mit."""
        platz = max(10, breite - 3)
        start = max(0, self.pos - platz + 1)
        sys.stdout.write('\033[%d;1H\033[2K%s%s\033[%d;%dH' % (
            reihe, PROMPT, self.text[start:start + platz], reihe, 3 + self.pos - start))
        sys.stdout.flush()

    def lesen(self, malen):
        """Blockiert bis zur fertigen Zeile. `malen()` zeichnet Zeile und Menue."""
        import termios
        import tty
        fd = sys.stdin.fileno()
        alt = termios.tcgetattr(fd)
        entschluesseln = codecs.getincrementaldecoder('utf-8')('replace')
        rest, einfuegung = '', None
        self.aktiv = True
        try:
            tty.setcbreak(fd, termios.TCSADRAIN)
            sys.stdout.write(EINFUEGEN_AN)      # Terminal markiert Eingefuegtes
            malen()
            while True:
                while self.vorrat:
                    name, wert = self.vorrat.pop(0)
                    if name == 'einfuegen':
                        self.einfuegen(wert)
                        fertig = None
                    else:
                        fertig = self.taste(name, wert)
                    if fertig is not None:
                        return self.ausklappen(fertig)
                    if not self.vorrat:
                        malen()
                if einfuegung is None and rest and not select.select([fd], [], [], 0.08)[0]:
                    # einzelnes Esc: nichts folgt
                    self.vorrat, rest = [('esc', '')], ''
                    continue
                roh = os.read(fd, 4096)
                if not roh:
                    raise EOFError
                stueck = entschluesseln.decode(roh)
                while select.select([fd], [], [], 0.03)[0]:     # alles holen, was schon da ist
                    mehr = os.read(fd, 4096)
                    if not mehr:
                        break
                    stueck += entschluesseln.decode(mehr)
                rest, einfuegung = self._aufteilen(rest + stueck, einfuegung)
        finally:
            sys.stdout.write(EINFUEGEN_AUS)
            self.aktiv = False
            termios.tcsetattr(fd, termios.TCSADRAIN, alt)

    def _aufteilen(self, strom, einfuegung):
        """Rohstrom in Tasten und Einfuegungen zerlegen. Rueckgabe (rest, offene Einfuegung)."""
        while strom:
            if einfuegung is not None:
                alles = einfuegung + strom
                i = alles.find(ENDE)
                if i < 0:
                    return '', alles
                self.vorrat.append(('einfuegen', alles[:i]))
                strom, einfuegung = alles[i + len(ENDE):], None
                continue
            i = strom.find(ANFANG)
            if i == 0:
                strom, einfuegung = strom[len(ANFANG):], ''
                continue
            teil, strom = (strom, '') if i < 0 else (strom[:i], strom[i:])
            # Terminal ohne Markierung: Zeilenumbruch mit Text dahinter in einem Schwung = eingefuegt
            if '\x1b' not in teil and re.search(r'[\r\n][^\r\n]', teil):
                self.vorrat.append(('einfuegen', teil))
                continue
            tasten, rest = zerlege(teil)
            self.vorrat.extend(tasten)
            if not strom:
                return rest, None
        return '', einfuegung
