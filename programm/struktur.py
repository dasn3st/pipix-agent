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
import difflib
import json
import os
import re
import threading
import time

ORDNER = os.path.expanduser('~/.config/pipix')
TRANSKRIPT_DIR = os.path.join(ORDNER, 'transkripte')
STATE_DATEI = os.path.join(ORDNER, 'struktur_state.json')
ANSAGE_DATEI = os.path.join(ORDNER, 'ansage.json')
# Ergebnis je Memo (damit nichts doppelt angelegt wird) und Stand fuers Display
CACHE_DATEI = os.path.join(ORDNER, 'auswertung_cache.json')
STAND_DATEI = os.path.join(ORDNER, 'auswertung.json')
_sperre = threading.Lock()

KOPF = re.compile(r'^##\s+(\d{2}:\d{2}:\d{2})\s*\(([\d.]+)s Audio\)\s*$', re.M)

STRUKTUR_PROMPT = """Du bekommst gesprochene Diktate (Memo) eines Nutzers. Zerlege sie.

Antworte NUR mit JSON, ohne Erklaerung:
{
  "aufgaben": [{"text": "kurzer Aufgabentext", "faellig": "JJJJ-MM-TT oder leer"}],
  "termine":  [{"text": "was", "wann": "JJJJ-MM-TT HH:MM oder leer"}],
  "notizen":  ["Gedanke, Idee oder Information, die keine Aufgabe ist"],
  "zusammenfassung": "ein Satz, worum es geht",
  "sprech": "ein kurzer gesprochener Satz fuer den Lautsprecher"
}

Regeln:
- Aufgaben nur, wenn wirklich etwas zu tun ist. Kein Wunschdenken, keine Ableitung.
- Aufgabentext max. 12 Woerter, mit Verb, ohne Fuellwoerter.
- faellig nur setzen, wenn ein Datum oder eine Zeit genannt wurde; sonst leer.
- Zerlege in Einzelpunkte: jeder Punkt gehoert in genau eine Liste.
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


def _json_lesen(pfad):
    try:
        with open(pfad, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _json_schreiben(pfad, daten):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad + '.neu', 'w', encoding='utf-8') as f:
        json.dump(daten, f, ensure_ascii=False)
    os.replace(pfad + '.neu', pfad)


def _anlegen(E, text, faellig):
    """Aufgabe nur anlegen, wenn es sie noch nicht (fast wortgleich) gibt."""
    klein = text.lower()
    for a in E.aufgaben_liste(nur_offene=False, limit=1000):
        if difflib.SequenceMatcher(None, klein, str(a.get('text', '')).lower()).ratio() >= 0.8:
            return False
    return bool(E.aufgabe_anlegen(text, faellig))


def auswerten(llm_fn, block):
    """Ein Memo zerlegen. Jedes Memo geht nur einmal ans Modell."""
    schluessel = f"{block['datei']} {block['zeit']}"
    with _sperre:
        cache = _json_lesen(CACHE_DATEI)
        if schluessel in cache:
            return cache[schluessel]
        antwort = llm_fn(f"{STRUKTUR_PROMPT}\n\n[Diktate]\n[Memo {block['datei']} {block['zeit']}]\n{block['text']}")
        daten = _json_aus_antwort(antwort)
        if daten is None:
            raise ValueError('Antwort war kein JSON')

        import erinnerung as E
        e = {'zeit': block['zeit'], 'aufgaben': [], 'termine': [], 'notizen': [], 'neu_angelegt': 0,
             'zusammenfassung': str(daten.get('zusammenfassung') or '')[:300],
             'sprech': str(daten.get('sprech') or '')[:200]}
        for art, vorsatz, datumsfeld in (('aufgaben', '', 'faellig'), ('termine', 'TERMIN: ', 'wann')):
            for a in daten.get(art) or []:
                if isinstance(a, dict) and a.get('text'):
                    text = str(a['text'])[:180]
                    e[art].append({'text': text, 'wann': str(a.get(datumsfeld) or '')[:16]})
                    if _anlegen(E, vorsatz + text, _datum(a.get(datumsfeld))):
                        e['neu_angelegt'] += 1
        for n in daten.get('notizen') or []:
            n = str(n.get('text') if isinstance(n, dict) else n or '').strip()[:300]
            if n:
                e['notizen'].append(n)
                E.merke(f'[Memo-Notiz] {n}', quelle='memo', art='notiz')
        if e['zusammenfassung']:
            E.merke(f"[Memo zusammengefasst] {e['zusammenfassung']}", quelle='memo', art='notiz')
        cache[schluessel] = e
        _json_schreiben(CACHE_DATEI, cache)
        return e


def tag_auswerten(llm_fn, tag=None, max_bloecke=8):
    """Knopf am Display: die Memos eines Tages zerlegen, Zwischenstand laufend schreiben."""
    tag = tag or time.strftime('%Y-%m-%d')
    bloecke = bloecke_aus_datei(os.path.join(TRANSKRIPT_DIR, tag + '.md'))[-max_bloecke:]
    stand = {'ts': time.time(), 'laeuft': True, 'gesamt': len(bloecke), 'eintraege': [], 'fehler': ''}
    _json_schreiben(STAND_DATEI, stand)
    try:
        for block in bloecke:
            stand['eintraege'].append(auswerten(llm_fn, block))
            _json_schreiben(STAND_DATEI, dict(stand, ts=time.time()))
    except Exception as e:
        stand['fehler'] = f'{type(e).__name__}: {e}'[:200]
    stand.update(laeuft=False, ts=time.time())
    _json_schreiben(STAND_DATEI, stand)
    return stand


def verarbeite(llm_fn, max_bloecke=8):
    """Neue Diktate strukturieren. Rueckgabe: dict mit Zusammenfassung oder None."""
    bloecke = neue_bloecke()
    if not bloecke:
        return None
    bloecke = bloecke[-max_bloecke:]
    ergebnis = {'neu': len(bloecke), 'aufgaben': 0, 'termine': 0, 'zusammenfassung': '', 'sprech': ''}
    for block in bloecke:
        try:
            e = auswerten(llm_fn, block)
        except ValueError as fehler:
            _merke_gesehen()   # nicht endlos wiederholen
            return {'fehler': str(fehler), 'neu': len(bloecke)}
        except Exception as fehler:
            return {'fehler': f'Modell nicht erreichbar: {fehler}', 'neu': len(bloecke)}
        ergebnis['aufgaben'] += len(e['aufgaben'])
        ergebnis['termine'] += len(e['termine'])
        ergebnis['zusammenfassung'] = e['zusammenfassung']
        ergebnis['sprech'] = e['sprech']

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
