#!/usr/bin/env python3
"""PIpix Anbieter: mehrere Modell-Anbieter mit automatischem Ersatz.

Alle Modellaufrufe von PIpix laufen hier durch. Die Aufrufer sprechen intern
weiter das Ollama-Format (/api/chat); fuer Anbieter im OpenAI-Format
(OpenRouter, Groq, DeepSeek, Mistral, OpenAI, LM Studio, llama.cpp, lokales
Ollama /v1 ...) wird Anfrage und Antwort hier uebersetzt.

Konfiguration: ~/.config/pipix/anbieter.json  (fehlt sie, gilt: nur Ollama Cloud)
{
  "kette": [
    {"name": "ollama-cloud", "format": "ollama", "url": "https://ollama.com/api/chat",
     "key_aus": "ollama_key"},
    {"name": "ollama-ersatz", "format": "ollama", "url": "https://ollama.com/api/chat",
     "key_aus": "ollama_key", "modell": "deepseek-v4.1-flash"},
    {"name": "openrouter", "format": "openai", "aktiv": false,
     "url": "https://openrouter.ai/api/v1/chat/completions",
     "key": "sk-or-...", "modell": "deepseek/deepseek-chat"}
  ],
  "lernmodell": null
}
- "modell" fehlt beim ersten Eintrag -> das eingestellte Modell (model.json).
  Bei Ersatz-Eintraegen ohne "modell" wird ebenfalls das eingestellte genommen.
- Schluessel: "key" direkt, "key_aus" = Feld in geheim.json, "key_env" = Umgebungsvariable.
- Ein Anbieter, der versagt, wird 60 s uebersprungen (dann wieder versucht).

Nur Standardbibliothek — laeuft auf jedem Schrott-Rechner mit Python 3.7+.

CLI:  anbieter.py            Kette + Zustand
      anbieter.py --test     jeden aktiven Anbieter mit einer Mini-Frage pruefen
"""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

ORDNER = os.path.expanduser('~/.config/pipix')
DATEI = os.environ.get('PIPIX_ANBIETER') or os.path.join(ORDNER, 'anbieter.json')
STATUS = os.path.join(ORDNER, 'anbieter_status.json')
SPERRE_S = 60.0
OLLAMA_URL = 'https://ollama.com/api/chat'

_gesperrt = {}          # name -> bis wann uebersprungen
_sperre_lock = threading.Lock()


# --------------------------------------------------------------------------
# Konfiguration
# --------------------------------------------------------------------------
def _json(pfad, standard):
    try:
        with open(pfad) as f:
            return json.load(f)
    except Exception:
        return standard


def standard_kette():
    return [{'name': 'ollama-cloud', 'format': 'ollama', 'url': OLLAMA_URL, 'key_aus': 'ollama_key'}]


def lade():
    daten = _json(DATEI, None)
    if not isinstance(daten, dict) or not isinstance(daten.get('kette'), list) or not daten['kette']:
        daten = {'kette': standard_kette(), 'lernmodell': None}
    return daten


def speichere(daten):
    os.makedirs(ORDNER, exist_ok=True)
    tmp = DATEI + '.neu'
    with open(tmp, 'w') as f:
        json.dump(daten, f, ensure_ascii=False, indent=2)
    os.chmod(tmp, 0o600)            # kann Schluessel enthalten
    os.replace(tmp, DATEI)


def kette(nur_aktive=True):
    return [a for a in lade()['kette'] if isinstance(a, dict) and (a.get('aktiv', True) or not nur_aktive)]


def lernmodell():
    """Billiges Modell fuer Lern-/Hintergrundaufrufe (None = eingestelltes Modell)."""
    return lade().get('lernmodell') or None


def _schluessel(a, standard=''):
    if a.get('key'):
        return str(a['key'])
    if a.get('key_env'):
        return os.environ.get(a['key_env'], '')
    if a.get('key_aus'):
        geheim = _json(os.path.join(ORDNER, 'geheim.json'), {}) or {}
        return str(geheim.get(a['key_aus']) or standard or '')
    return standard or ''


# --------------------------------------------------------------------------
# Uebersetzung Ollama <-> OpenAI
# --------------------------------------------------------------------------
def nach_openai(anfrage, modell):
    """Ollama-/api/chat-Anfrage -> OpenAI-/chat/completions-Anfrage."""
    msgs, offene_ids, zaehler = [], [], [0]

    def neue_id():
        zaehler[0] += 1
        return 'call_%d' % zaehler[0]

    for m in anfrage.get('messages') or []:
        rolle = m.get('role', 'user')
        neu = {'role': rolle, 'content': m.get('content') or ''}
        if m.get('images'):
            teile = [{'type': 'text', 'text': neu['content']}] if neu['content'] else []
            for b in m['images']:
                url = b if str(b).startswith('data:') else 'data:image/jpeg;base64,' + str(b)
                teile.append({'type': 'image_url', 'image_url': {'url': url}})
            neu['content'] = teile
        if rolle == 'assistant' and m.get('tool_calls'):
            aufrufe, offene_ids = [], []
            for tc in m['tool_calls']:
                fn = tc.get('function') or {}
                args = fn.get('arguments', {})
                if not isinstance(args, str):
                    args = json.dumps(args if args is not None else {}, ensure_ascii=False)
                kennung = tc.get('id') or neue_id()
                offene_ids.append(kennung)
                aufrufe.append({'id': kennung, 'type': 'function',
                                'function': {'name': fn.get('name', ''), 'arguments': args}})
            neu['tool_calls'] = aufrufe
            if not neu['content']:
                neu['content'] = None
        if rolle == 'tool':
            kennung = m.get('tool_call_id') or ''
            if kennung in offene_ids:
                offene_ids.remove(kennung)
            elif offene_ids:
                kennung = offene_ids.pop(0)
            else:
                kennung = kennung or neue_id()
            neu['tool_call_id'] = kennung
            if m.get('tool_name') or m.get('name'):
                neu['name'] = m.get('tool_name') or m.get('name')
        msgs.append(neu)
    aus = {'model': modell, 'messages': msgs, 'stream': False}
    if anfrage.get('tools'):
        aus['tools'] = anfrage['tools']
    opt = anfrage.get('options') or {}
    if 'temperature' in opt:
        aus['temperature'] = opt['temperature']
    if opt.get('num_predict'):
        aus['max_tokens'] = opt['num_predict']
    if anfrage.get('format') == 'json':
        aus['response_format'] = {'type': 'json_object'}
    return aus


def von_openai(antwort):
    """OpenAI-Antwort -> Ollama-Form ({'message': {...}, 'prompt_eval_count', 'eval_count'})."""
    wahl = (antwort.get('choices') or [{}])[0]
    m = wahl.get('message') or {}
    msg = {'role': 'assistant', 'content': m.get('content') or ''}
    if m.get('tool_calls'):
        aufrufe = []
        for tc in m['tool_calls']:
            fn = tc.get('function') or {}
            args = fn.get('arguments') or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args) if args.strip() else {}
                except Exception:
                    args = {}
            aufrufe.append({'id': tc.get('id', ''), 'function': {'name': fn.get('name', ''), 'arguments': args}})
        msg['tool_calls'] = aufrufe
    nutzung = antwort.get('usage') or {}
    return {'message': msg, 'usage': nutzung, 'done': True,
            'prompt_eval_count': nutzung.get('prompt_tokens', 0),
            'eval_count': nutzung.get('completion_tokens', 0)}


# --------------------------------------------------------------------------
# Aufruf
# --------------------------------------------------------------------------
def _post(url, daten, kopf, frist):
    """POST mit harter Frist (Faden: haengende Sockets blockieren nicht)."""
    ergebnis = {}

    def arbeite():
        try:
            req = urllib.request.Request(url, daten, kopf)
            with urllib.request.urlopen(req, timeout=frist) as r:
                ergebnis['daten'] = json.load(r)
        except urllib.error.HTTPError as e:
            try:
                text = e.read().decode('utf-8', 'replace')[:200]
            except Exception:
                text = ''
            ergebnis['fehler'] = RuntimeError('HTTP %s %s' % (e.code, text.strip()))
            ergebnis['fehler'].code = e.code
        except Exception as e:
            ergebnis['fehler'] = e

    faden = threading.Thread(target=arbeite, daemon=True)
    faden.start()
    faden.join(frist)
    if faden.is_alive():
        raise TimeoutError('keine Antwort seit %d s' % frist)
    if 'fehler' in ergebnis:
        raise ergebnis['fehler']
    return ergebnis.get('daten') or {}


def _einmal(a, anfrage, frist, standard_key=''):
    modell = a.get('modell') or anfrage.get('model')
    key = _schluessel(a, standard_key)
    kopf = {'Content-Type': 'application/json'}
    if key:
        kopf['Authorization'] = 'Bearer ' + key
    kopf.update(a.get('kopf') or {})
    if a.get('format') == 'openai':
        daten = json.dumps(nach_openai(anfrage, modell)).encode()
        antwort = von_openai(_post(a['url'], daten, kopf, frist))
    else:
        neu = dict(anfrage)
        neu['model'] = modell
        neu['stream'] = False
        antwort = _post(a.get('url') or OLLAMA_URL, json.dumps(neu).encode(), kopf, frist)
        if not isinstance(antwort.get('message'), dict):
            raise RuntimeError('Antwort ohne message: %s' % str(antwort)[:120])
    antwort['_anbieter'] = a.get('name', '?')
    antwort['_modell'] = modell
    return antwort


def _status(**neu):
    try:
        alt = _json(STATUS, {}) or {}
        alt.update(neu)
        alt['ts'] = time.time()
        tmp = STATUS + '.%d' % os.getpid()
        with open(tmp, 'w') as f:
            json.dump(alt, f, ensure_ascii=False)
        os.replace(tmp, STATUS)
    except Exception:
        pass


def anfrage(body, frist=150, standard_key=''):
    """Eine /api/chat-Anfrage (bytes oder dict) ueber die Kette schicken.

    Gibt die Antwort im Ollama-Format zurueck (plus '_anbieter', '_modell').
    Wirft den letzten Fehler, wenn alle Anbieter versagen."""
    anfrage_ = json.loads(body) if isinstance(body, (bytes, str)) else dict(body)
    liste = kette()
    start, fehler = time.time(), []
    jetzt = time.time()
    with _sperre_lock:
        frei = [a for a in liste if _gesperrt.get(a.get('name'), 0) <= jetzt]
    if not frei:                      # alle gesperrt: trotzdem der Reihe nach versuchen
        frei = liste
    for i, a in enumerate(frei):
        rest = frist - (time.time() - start)
        if i and rest < 20:
            rest = min(frist, 60)     # Ersatz bekommt noch eine faire Chance
        try:
            antwort = _einmal(a, anfrage_, max(10, rest), standard_key)
            with _sperre_lock:
                _gesperrt.pop(a.get('name'), None)
            _status(aktiv=a.get('name'), modell=antwort.get('_modell'), ersatz=bool(i),
                    fehler={n: t for n, t in fehler})
            return antwort
        except Exception as e:
            text = '%s: %s' % (type(e).__name__, str(e)[:160])
            fehler.append((a.get('name', '?'), text))
            with _sperre_lock:
                _gesperrt[a.get('name')] = time.time() + SPERRE_S
    _status(aktiv=None, fehler={n: t for n, t in fehler})
    letzter = RuntimeError('kein Anbieter erreichbar: ' + ' | '.join('%s → %s' % f for f in fehler))
    letzter.code = 'alle'
    raise letzter


def text(prompt, frist=120, modell=None, standard_key=''):
    """Einfacher Textaufruf ohne Werkzeuge."""
    body = {'model': modell or _aktuelles_modell(), 'stream': False,
            'messages': [{'role': 'user', 'content': prompt}]}
    return ((anfrage(body, frist, standard_key).get('message') or {}).get('content') or '').strip()


def _aktuelles_modell():
    return (_json(os.path.join(ORDNER, 'model.json'), {}) or {}).get('name') or 'deepseek-v4.1-flash'


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def beschreibung():
    st = _json(STATUS, {}) or {}
    zeilen = []
    for i, a in enumerate(kette(nur_aktive=False), 1):
        an = a.get('aktiv', True)
        modell = a.get('modell') or '(eingestelltes Modell)'
        fehler = (st.get('fehler') or {}).get(a.get('name'))
        mark = '●' if st.get('aktiv') == a.get('name') else ('○' if an else '·')
        zeilen.append('%s %d. %-14s %-7s %s%s%s' % (
            mark, i, a.get('name', '?'), a.get('format', 'ollama'), modell,
            '' if an else '  [aus]', ('  letzter Fehler: ' + fehler[:70]) if fehler else ''))
    if lernmodell():
        zeilen.append('  Lernmodell: %s' % lernmodell())
    return '\n'.join(zeilen)


def testen():
    aus = []
    for a in kette():
        t0 = time.time()
        try:
            antwort = _einmal(a, {'model': _aktuelles_modell(), 'stream': False,
                                  'messages': [{'role': 'user', 'content': 'Antworte nur mit: ok'}]}, 60)
            inhalt = ((antwort.get('message') or {}).get('content') or '').strip()[:30]
            aus.append((a.get('name'), True, '%.1f s · %s · „%s“' % (time.time() - t0, antwort['_modell'], inhalt)))
        except Exception as e:
            aus.append((a.get('name'), False, '%s: %s' % (type(e).__name__, str(e)[:100])))
    return aus


if __name__ == '__main__':
    if '--test' in sys.argv:
        for name, ok, info in testen():
            print('%s %-14s %s' % ('✓' if ok else '✗', name, info))
    else:
        print(beschreibung())
