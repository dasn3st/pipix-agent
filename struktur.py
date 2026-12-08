#!/usr/bin/env python3
"""Struktur-Stufe: aus einem Diktat werden Aufgaben, Termine und ein Satz.

Die Bridge schreibt jedes Memo als Block in ~/.config/pipix/transkripte/JJJJ-MM-TT.md:

    # Transkripte 2026-12-08

    ## 04:29:29 (50s Audio)

    Okay, wir machen jetzt mal eine ausfuehrliche Memo ...

Diese Stufe liest die Dateien, erkennt **neue** Bloecke ueber eine Positionsdatei
und laesst das Modell daraus JSON machen:

    {"aufgaben": [...], "termine": [...], "zusammenfassung": "...", "sprech": "..."}

Aufgaben landen in erinnerung.db, die Zusammenfassung wird zur Erinnerung, und
"sprech" geht als kurze Ansage an den Echo (ueber ansage.json, die die Bridge liest).

Wichtig: Diese Stufe ist idempotent. Ein Block wird nur einmal verarbeitet, auch
wenn der Dienst zwischendurch neu startet.
"""
import json
import os
import re
import time

ORDNER = os.path.expanduser('~/.config/pipix')
TRANSKRIPT_DIR = os.path.join(ORDNER, 'transkripte')
STATE_DATEI = os.path.join(ORDNER, 'struktur_state.json')
ANSAGE_DATEI = os.path.join(ORDNER, 'ansage.json')

KOPF = re.compile(r'^##\s+(\d{2}:\d{2}:\d{2})\s*\(([\d.]+)s Audio\)\s*$', re.M)

STRUKTUR_PROMPT = """Du bekommst gesprochene Diktate (Memo) eines Nutzers. Zerlege sie.

Antworte NUR mit JSON, ohne Erklaerung:
{
  "aufgaben": [{"text": "kurzer Aufgabentext", "faellig": "JJJJ-MM-TT oder leer"}],
  "termine":  [{"text": "was", "wann": "JJJJ-MM-TT HH:MM oder leer"}],
  "zusammenfassung": "ein Satz, worum es geht",
  "sprech": "ein kurzer gesprochener Satz fuer den Lautsprecher"
}

Regeln:
- Aufgaben nur, wenn wirklich etwas zu tun ist. Kein Wunschdenken, keine Ableitung.
- Aufgabentext max. 12 Woerter, mit Verb, ohne Fuellwoerter.
- faellig nur setzen, wenn ein Datum oder eine Zeit genannt wurde; sonst leer.
- sprech ist das, was der Assistent sagen wuerde: kurz, freundlich, informativ.
  Beispiel: "Drei Aufgaben notiert, eine davon bis Freitag."
- Wenn nichts Substanzielles dabei ist: leere Listen und sprech leer.
- Sprache des Nutzers beibehalten.
"""


def _lese_state():
    try:
        with open(STATE_DATEI) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _schreibe_state(d):
    try:
        os.makedirs(ORDNER, exist_ok=True)
        tmp = STATE_DATEI + '.neu'
        with open(tmp, 'w') as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, STATE_DATEI)
    except Exception:
        pass


def bloecke_aus_datei(pfad):
    """Alle Memo-Bloecke einer Tagesdatei als Liste von dicts."""
    try:
        with open(pfad, encoding='utf-8', errors='replace') as f:
            text = f.read()
    except Exception:
        return []
    treffer = list(KOPF.finditer(text))
    bloecke = []
    for i, m in enumerate(treffer):
        ende = treffer[i + 1].start() if i + 1 < len(treffer) else len(text)
        inhalt = text[m.end():ende].strip()
        if not inhalt:
            continue
        bloecke.append({'zeit': m.group(1), 'dauer': float(m.group(2)),
                        'text': inhalt, 'datei': os.path.basename(pfad)})
    return bloecke


def neue_bloecke():
    """Alles, was seit dem letzten Lauf dazugekommen ist."""
    if not os.path.isdir(TRANSKRIPT_DIR):
        return []
    state = _lese_state()
    gesehen = state.get('gesehen', {})
    neu = []
    for name in sorted(os.listdir(TRANSKRIPT_DIR)):
        if not name.endswith('.md'):
            continue
        pfad = os.path.join(TRANSKRIPT_DIR, name)
        alle = bloecke_aus_datei(pfad)
        anzahl_alt = int(gesehen.get(name, 0))
        if len(alle) > anzahl_alt:
            neu.extend(alle[anzahl_alt:])
    return neu


def _merke_gesehen():
    """Nach erfolgreicher Verarbeitung die Blockzahlen festschreiben."""
    state = _lese_state()
    gesehen = state.get('gesehen', {})
    if not os.path.isdir(TRANSKRIPT_DIR):
        return
    for name in os.listdir(TRANSKRIPT_DIR):
        if name.endswith('.md'):
            gesehen[name] = len(bloecke_aus_datei(os.path.join(TRANSKRIPT_DIR, name)))
    state['gesehen'] = gesehen
    state['zuletzt'] = time.time()
    _schreibe_state(state)


def _json_aus_antwort(text):
    t = (text or '').strip()
    if '```' in t:
        t = re.sub(r'^.*?```(?:json)?\s*', '', t, flags=re.S)
        t = re.sub(r'```.*$', '', t, flags=re.S)
    start, ende = t.find('{'), t.rfind('}')
    if start < 0 or ende <= start:
        return None
    try:
        return json.loads(t[start:ende + 1])
    except Exception:
        return None


def _datum(text):
    text = str(text or '').strip()[:10]
    if not text:
        return None
    try:
        return time.mktime(time.strptime(text, '%Y-%m-%d'))
    except Exception:
        return None


def ansage(text):
    """Kurze Ansage an den Echo. Die Bridge liest die Datei und spricht sie."""
    text = (text or '').strip()
    if not text:
        return False
    try:
        os.makedirs(ORDNER, exist_ok=True)
        tmp = ANSAGE_DATEI + '.neu'
        with open(tmp, 'w') as f:
            json.dump({'text': text[:300], 'ts': time.time()}, f, ensure_ascii=False)
        os.replace(tmp, ANSAGE_DATEI)
        return True
    except Exception:
        return False


def verarbeite(llm_fn, max_bloecke=8):
    """Neue Diktate strukturieren. Rueckgabe: dict mit Zusammenfassung oder None."""
    bloecke = neue_bloecke()
    if not bloecke:
        return None
    bloecke = bloecke[-max_bloecke:]

    stueck = '\n\n'.join(
        f"[Memo {b['datei']} {b['zeit']}, {b['dauer']:.0f}s]\n{b['text']}"
        for b in bloecke)
    prompt = STRUKTUR_PROMPT + '\n\n[Diktate]\n' + stueck

    try:
        antwort = llm_fn(prompt)
    except Exception as e:
        return {'fehler': f'Modell nicht erreichbar: {e}', 'neu': len(bloecke)}

    daten = _json_aus_antwort(antwort)
    if daten is None:
        _merke_gesehen()   # nicht endlos wiederholen
        return {'fehler': 'Antwort war kein JSON', 'neu': len(bloecke),
                'roh': (antwort or '')[:200]}

    import erinnerung as E

    ergebnis = {'neu': len(bloecke), 'aufgaben': 0, 'termine': 0,
                'zusammenfassung': str(daten.get('zusammenfassung') or '')[:300],
                'sprech': str(daten.get('sprech') or '')[:200]}

    for a in daten.get('aufgaben') or []:
        if isinstance(a, dict) and a.get('text'):
            if E.aufgabe_anlegen(str(a['text'])[:200], _datum(a.get('faellig'))):
                ergebnis['aufgaben'] += 1

    for t in daten.get('termine') or []:
        if isinstance(t, dict) and t.get('text'):
            wann = _datum(t.get('wann'))
            if E.aufgabe_anlegen('TERMIN: ' + str(t['text'])[:180], wann):
                ergebnis['termine'] += 1

    if ergebnis['zusammenfassung']:
        E.merke(f"[Memo zusammengefasst] {ergebnis['zusammenfassung']}",
                quelle='memo', art='notiz')

    _merke_gesehen()

    if ergebnis['sprech'] and (ergebnis['aufgaben'] or ergebnis['termine']):
        ansage(ergebnis['sprech'])

    return ergebnis


if __name__ == '__main__':
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if '--neu' in sys.argv:
        b = neue_bloecke()
        print(f'{len(b)} neue Bloecke')
        for x in b:
            print(f"  {x['datei']} {x['zeit']} ({x['dauer']:.0f}s): {x['text'][:80]}")
    elif '--bloecke' in sys.argv:
        for x in bloecke_aus_datei(TRANSKRIPT_DIR + '/' + sys.argv[-1]):
            print(f"  {x['zeit']}: {x['text'][:100]}")
    else:
        print(__doc__)
