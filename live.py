#!/usr/bin/env python3
"""Live-Mitschrift einer Modellantwort: anbieter.py schreibt, die CLI liest mit. Nur Standardbibliothek."""
import json
import os
import time

DATEI = os.path.join(os.path.expanduser('~/.config/pipix'), 'live.jsonl')
MAX_DATEI = 400_000


class Schreiber:
    """Sammelt Haeppchen und schreibt hoechstens alle 0,1 s (schont die SD-Karte)."""

    def __init__(self):
        self.art, self.puffer, self.zuletzt = None, '', 0.0
        try:
            os.makedirs(os.path.dirname(DATEI), exist_ok=True)
            gross = os.path.exists(DATEI) and os.path.getsize(DATEI) > MAX_DATEI
            os.close(os.open(DATEI, os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if gross else 0), 0o600))
        except OSError:
            pass

    def __call__(self, art, text):
        if art != self.art:
            self.leeren()
            self.art = art
        self.puffer += text
        if time.time() - self.zuletzt > 0.1:
            self.leeren()

    def _zeile(self, d):
        try:
            with open(DATEI, 'a', encoding='utf-8') as f:
                f.write(json.dumps(d, ensure_ascii=False) + '\n')
        except OSError:
            pass

    def leeren(self):
        if self.puffer:
            self._zeile({'a': self.art, 's': self.puffer})
        self.puffer, self.zuletzt = '', time.time()

    def ende(self):
        self.leeren()
        self._zeile({'a': 'ende'})


class Leser:
    """Liest ab dem jetzigen Stand mit; neu() liefert [(art, text)]."""

    def __init__(self):
        self.pos = self._groesse()

    @staticmethod
    def _groesse():
        try:
            return os.path.getsize(DATEI)
        except OSError:
            return 0

    def neu(self):
        g = self._groesse()
        if g < self.pos:          # wurde gekuerzt
            self.pos = 0
        if g == self.pos:
            return []
        try:
            with open(DATEI, 'rb') as f:
                f.seek(self.pos)
                roh = f.read()
        except OSError:
            return []
        roh = roh[:roh.rfind(b'\n') + 1]
        self.pos += len(roh)
        aus = []
        for z in roh.decode('utf-8', 'replace').splitlines():
            try:
                d = json.loads(z)
                aus.append((d['a'], d.get('s', '')))
            except (ValueError, KeyError):
                pass
        return aus
