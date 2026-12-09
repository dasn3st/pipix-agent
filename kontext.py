#!/usr/bin/env python3
"""Kontextfenster: wie voll ist es, und wie setzt man es sauber zurueck.

Das Kontextfenster ist der Verlauf, den der Bot bei jeder Anfrage mitschickt:
die letzten 24 Nachrichten plus Systemprompt (Regeln, Gedaechtnis, Denkstufe).
Ist es voll, wird die Antwort teurer und ungenauer — dann hilft ein frischer Start.

Vor dem Zuruecksetzen wird das Wichtige ins Gedaechtnis geschrieben. Ein Reset
verliert also nicht, was gelernt wurde.

Datei: ~/.config/pipix/kontext.json  {genutzt, grenze, prozent, nachrichten, ts, empfehlung}
Reset-Anforderung: ~/.config/pipix/kontext_reset.json  {ts}
"""
import json
import os
import time

ORDNER = os.path.expanduser('~/.config/pipix')
DATEI = os.path.join(ORDNER, 'kontext.json')
ANFORDERUNG = os.path.join(ORDNER, 'kontext_reset.json')

# Bezugsgroesse fuer die Anzeige. Der Verlauf ist auf 24 Nachrichten begrenzt,
# das Modell selbst hat mehr Platz — die Zahl zeigt, wie voll der MITGESCHICKTE
# Kontext ist, nicht die Modellgrenze.
GRENZE = int(os.environ.get('PIPIX_KONTEXT_GRENZE', '32000'))
WARNUNG_AB = 70          # Prozent


def schaetze_tokens(text):
    """Grobe Schaetzung: rund vier Zeichen je Token (deutsch eher drei)."""
    return max(0, int(len(text or '') / 3.6))


def berechne(system_text, verlauf):
    """Stand aus Systemprompt und Verlauf."""
    zeichen_system = len(system_text or '')
    zeichen_verlauf = sum(len(str(m.get('content') or '')) for m in (verlauf or []))
    tokens = (schaetze_tokens(system_text)
              + sum(schaetze_tokens(str(m.get('content') or '')) for m in (verlauf or [])))
    prozent = min(100, int(round(100.0 * tokens / max(1, GRENZE))))
    return {
        'genutzt': tokens,
        'grenze': GRENZE,
        'prozent': prozent,
        'nachrichten': len(verlauf or []),
        'zeichen_system': zeichen_system,
        'zeichen_verlauf': zeichen_verlauf,
        'empfehlung': prozent >= WARNUNG_AB,
        'ts': time.time(),
    }


def schreibe(stand):
    try:
        os.makedirs(ORDNER, exist_ok=True)
        tmp = DATEI + '.neu'
        with open(tmp, 'w') as f:
            json.dump(stand, f, ensure_ascii=False)
        os.replace(tmp, DATEI)
    except Exception:
        pass
    return stand


def lies():
    try:
        with open(DATEI) as f:
            return json.load(f)
    except Exception:
        return {'genutzt': 0, 'grenze': GRENZE, 'prozent': 0, 'nachrichten': 0,
                'empfehlung': False, 'ts': 0}


def fordere_reset(leer=False):
    """Display/CLI: der Bot setzt beim naechsten Durchlauf zurueck (leer = ohne Uebergabe)."""
    try:
        os.makedirs(ORDNER, exist_ok=True)
        tmp = ANFORDERUNG + '.neu'
        with open(tmp, 'w') as f:
            json.dump({'ts': time.time(), 'leer': bool(leer)}, f)
        os.replace(tmp, ANFORDERUNG)
        return True
    except Exception:
        return False


def reset_leer():
    try:
        with open(ANFORDERUNG) as f:
            return bool(json.load(f).get('leer'))
    except Exception:
        return False


def reset_gefordert(seit=0.0):
    try:
        with open(ANFORDERUNG) as f:
            return float(json.load(f).get('ts', 0)) > seit
    except Exception:
        return False


def reset_erledigt():
    """Anforderung als erledigt markieren (Zeitstempel auf 0)."""
    try:
        with open(ANFORDERUNG, 'w') as f:
            json.dump({'ts': 0}, f)
    except Exception:
        pass


def beschreibung():
    """Kurztext fuer das Display, z. B. 'K 34 %'."""
    s = lies()
    return 'K %d%%' % int(s.get('prozent', 0))


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == '--reset':
        print('angefordert' if fordere_reset() else 'fehlgeschlagen')
    else:
        print(json.dumps(lies(), ensure_ascii=False, indent=1))
