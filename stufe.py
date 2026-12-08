#!/usr/bin/env python3
"""Denkstufe: wie tief der Agent arbeitet.

Vier Stufen, die drei Dinge steuern:
  1. wie viele Werkzeugschritte er hoechstens macht
  2. ob nach der Antwort eine Selbstpruefung laeuft (unbelegte Zahlen, Vollstaendigkeit)
  3. wie viele Quellen/Videos er mindestens zieht (Hinweis an das Modell)

Gespeichert in ~/.config/pipix/denkstufe.json.
"""
import json
import os

ORDNER = os.path.expanduser('~/.config/pipix')
DATEI = os.path.join(ORDNER, 'denkstufe.json')

STUFEN = ['niedrig', 'mittel', 'hoch', 'extrahoch', 'max']
VORGABE = 'mittel'

PARAMETER = {
    'niedrig': dict(schritte=8, selbstpruefung=False, quellen=1,
                     kurz='kurz und direkt, ohne Umschweife'),
    'mittel': dict(schritte=25, selbstpruefung=True, quellen=2,
                    kurz='sorgfaeltig, zwei bis drei Quellen'),
    'hoch': dict(schritte=45, selbstpruefung=True, quellen=4,
                  kurz='gruendlich, mehrere Quellen, Widersprueche benennen'),
    'extrahoch': dict(schritte=52, selbstpruefung=True, quellen=5,
                       kurz='sehr gruendlich: viele unabhaengige Quellen, Zahlen gegenpruefen, '
                            'Widersprueche und Luecken benennen'),
    'max': dict(schritte=60, selbstpruefung=True, quellen=6,
                 kurz='maximale Tiefe: so viele Quellen wie noetig, Luecken ausdruecklich benennen'),
}


def aktuell():
    """Aktuelle Stufe als Wort."""
    try:
        with open(DATEI) as f:
            wert = str(json.load(f).get('stufe', '')).strip().lower()
        return wert if wert in STUFEN else VORGABE
    except Exception:
        return VORGABE


def setzen(name):
    name = str(name or '').strip().lower()
    if name not in STUFEN:
        return aktuell()
    try:
        os.makedirs(ORDNER, exist_ok=True)
        tmp = DATEI + '.neu'
        with open(tmp, 'w') as f:
            json.dump({'stufe': name}, f)
        os.replace(tmp, DATEI)
    except Exception:
        pass
    return name


def weiter():
    """Naechste Stufe (im Kreis)."""
    return setzen(STUFEN[(STUFEN.index(aktuell()) + 1) % len(STUFEN)])


def parameter():
    """Kennzahlen der aktuellen Stufe."""
    return dict(PARAMETER[aktuell()], stufe=aktuell())


def prompt_zusatz():
    """Text fuer den Systemprompt: wie tief gearbeitet werden soll."""
    p = parameter()
    return ('\n\nDENKSTUFE: %s — %s.\n'
            'Arbeite entsprechend: bei niedrig kurz und direkt, bei max mit aller Tiefe, '
            'die die Werkzeuge hergeben. Mindestens %d Quelle(n) ziehen.\n'
            % (p['stufe'].upper(), p['kurz'], p['quellen']))


def beschreibung():
    p = parameter()
    return '%s · %d Schritte · %d Quellen' % (p['stufe'].upper(), p['schritte'], p['quellen'])


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] in STUFEN:
        print('gesetzt:', setzen(sys.argv[1]))
    elif len(sys.argv) > 1 and sys.argv[1] == '--weiter':
        print('jetzt:', weiter())
    else:
        print('Stufe:', aktuell(), '|', beschreibung())
