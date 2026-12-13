#!/usr/bin/env python3
"""Ein Gespraech, ueberall gleich: Telegram, Terminal-CLI, Sprache und Display.

bot.py schreibt jede Frage und jede Antwort nach ~/.config/pipix/gespraech.jsonl,
die CLI zeigt daraus alles an, was nicht bei ihr selbst eingegeben wurde.
Eintrag: {'ts', 'rolle': 'du'|'pipix', 'quelle': 'telegram'|'cli'|'sprache'|'display'|'puls'|'plan', 'text'}
"""
import json
import os
import time

ORDNER = os.path.expanduser('~/.config/pipix')
DATEI = os.path.join(ORDNER, 'gespraech.jsonl')
BEHALTEN = 400
NAMEN = {'telegram': 'Telegram', 'cli': 'CLI', 'sprache': 'Echo', 'display': 'Display', 'web': 'Web',
         'puls': 'Puls', 'plan': 'Plan'}


PROJEKT = CHAT = ''     # setzt der Bot: in welchem Projekt und Chat gerade geredet wird


AUS = None


def schreibe(rolle, quelle, text):
    text = str(text or '').strip()
    if not text:
        return
    try:
        os.makedirs(ORDNER, exist_ok=True)
        neu = not os.path.exists(DATEI)
        with open(DATEI, 'a', encoding='utf-8') as f:
            eintrag = {'ts': time.time(), 'rolle': rolle, 'quelle': quelle, 'text': text[:6000]}
            if PROJEKT:
                eintrag['projekt'] = PROJEKT
            if CHAT:
                eintrag['chat'] = CHAT
            if AUS is not None:          # aus Allgemein einsortiert: dort weiter sichtbar
                eintrag['aus'] = AUS
            f.write(json.dumps(eintrag, ensure_ascii=False) + '\n')
        if neu:
            os.chmod(DATEI, 0o600)
        if os.path.getsize(DATEI) > 600000:
            with open(DATEI, encoding='utf-8') as f:
                zeilen = f.readlines()[-BEHALTEN:]
            with open(DATEI + '.neu', 'w', encoding='utf-8') as f:
                f.writelines(zeilen)
            os.chmod(DATEI + '.neu', 0o600)
            os.replace(DATEI + '.neu', DATEI)
    except Exception:
        pass


def _alle():
    aus = []
    try:
        with open(DATEI, encoding='utf-8', errors='replace') as f:
            for zeile in f.readlines()[-BEHALTEN:]:
                try:
                    aus.append(json.loads(zeile))
                except Exception:
                    pass
    except Exception:
        pass
    return aus


def seit(ts):
    return [e for e in _alle() if float(e.get('ts', 0)) > ts]


def letzte(n=10):
    return _alle()[-max(1, n):]
