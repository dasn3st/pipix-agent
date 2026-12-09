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
import select
import sys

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


class Editor:
    def __init__(self, vorschlaege, historie=lambda: [], modus_marke=''):
        self.vorschlaege = vorschlaege      # puffer -> (eintraege, fusszeile)
        self.historie = historie            # -> Liste aelterer Eingaben
        self.modus_marke = modus_marke
        self.vorrat = []                    # schon gelesene, noch nicht verarbeitete Tasten
        self.aktiv = False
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
        rest = ''
        self.aktiv = True
        try:
            tty.setcbreak(fd, termios.TCSADRAIN)
            malen()
            while True:
                while self.vorrat:
                    fertig = self.taste(*self.vorrat.pop(0))
                    if fertig is not None:
                        return fertig
                    if not self.vorrat:
                        malen()
                if rest and not select.select([fd], [], [], 0.08)[0]:
                    # einzelnes Esc: nichts folgt
                    self.vorrat, rest = [('esc', '')], ''
                    continue
                roh = os.read(fd, 1024)
                if not roh:
                    raise EOFError
                tasten, rest = zerlege(rest + entschluesseln.decode(roh))
                self.vorrat.extend(tasten)
        finally:
            self.aktiv = False
            termios.tcsetattr(fd, termios.TCSADRAIN, alt)
