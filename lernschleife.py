#!/usr/bin/env python3
"""PIpix Lernschleife — Erfahrung wird zu Skills (nach dem Vorbild von Hermes Agent).

Nach einer lohnenden Aufgabe setzt sich PIpix kurz hin und destilliert mit einem
(billigen) Modell, was er gelernt hat:
  - neu:        wiederverwendbares Vorgehen -> neue SKILL.md (skills/gelernt/)
  - verbessern: ein genutzter/aehnlicher gelernter Skill war unvollstaendig -> flicken
  - nichts:     Routine, nichts Neues

Lohnend ist eine Aufgabe, wenn sie mehrere Werkzeugschritte hatte, ein Fehler
ueberwunden wurde, der Nutzer korrigiert hat oder er ausdruecklich sagt
"merk dir, wie das geht". Jede Aufgabe mit geladenem Skill bucht dessen Bilanz.

Laeuft im Hintergrund (Faden) — die Antwort an den Nutzer wartet nicht darauf.
Protokoll: ~/.config/pipix/lernlog.jsonl

CLI:  lernschleife.py --heute       was heute gelernt wurde
      lernschleife.py --grossputz   alte Werkzeug-Mitschnitte zu echten Skills verdichten
"""
import json
import os
import re
import sys
import threading
import time

import skills

ORDNER = os.path.expanduser('~/.config/pipix')
LOG = os.path.join(ORDNER, 'lernlog.jsonl')
_KORREKTUR = re.compile(r'^\s*(nein\b|falsch|nicht so|das stimmt nicht|stimmt nicht|so nicht|'
                        r'du hast vergessen|eigentlich wollte)', re.I)
_MERKEN = re.compile(r'merk(e)? dir,? wie|lern(e)? das|speicher(e)? (das|dir) als skill|als skill merken', re.I)
_GEHEIM = re.compile(r'(sk-[A-Za-z0-9_-]{12,}|[0-9]{8,10}:[A-Za-z0-9_-]{30,}|Bearer\s+\S+|'
                     r'(?i:passwor[dt]|token|api[_-]?key)\s*[:=]\s*\S+)')


def _llm_standard(prompt, frist=150):
    import anbieter
    return anbieter.text(prompt, frist=frist, modell=anbieter.lernmodell())


def _json_aus(text):
    text = str(text or '').strip()
    text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text)
    kandidaten = []
    for auf, zu in (('[', ']'), ('{', '}')):
        a, b = text.find(auf), text.rfind(zu)
        if a >= 0 and b > a:
            kandidaten.append((a, b))
    for a, b in sorted(kandidaten):          # was zuerst oeffnet, ist die aeussere Klammer
        try:
            return json.loads(text[a:b + 1])
        except Exception:
            continue
    return None


def _sauber(text, n=200):
    return _GEHEIM.sub('[geheim]', ' '.join(str(text or '').split()))[:n]


def _protokoll(eintrag):
    try:
        os.makedirs(ORDNER, exist_ok=True)
        eintrag['ts'] = time.time()
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(json.dumps(eintrag, ensure_ascii=False) + '\n')
    except Exception:
        pass


def lohnt_sich(auftrag, spur, erfolg):
    """Ist aus dieser Aufgabe etwas zu lernen?"""
    if _MERKEN.search(auftrag or ''):
        return 'ausdruecklich'
    if not spur:
        return ''
    fehler = sum(1 for s in spur if not s[2])
    if _KORREKTUR.search(auftrag or ''):
        return 'korrektur'
    if erfolg and fehler and len(spur) >= 2:
        return 'fehler-ueberwunden'
    if erfolg and len(set(s[0] for s in spur)) >= 3 and len(spur) >= 5:
        return 'mehrschrittig'
    return ''


PROMPT = """Du bist das Lernzentrum von PIpix, einem kleinen Agenten auf einem Raspberry Pi.
Werte die gerade erledigte Aufgabe aus und entscheide, ob daraus ein wiederverwendbares
VORGEHEN (Skill) entsteht oder ein vorhandener gelernter Skill verbessert werden muss.

Anlass: {anlass}
Erfolg: {erfolg}
Auftrag des Nutzers: {auftrag}

Werkzeugspur (Werkzeug(Argumente) -> ok/FEHLER: Ergebnis-Anfang):
{spur}

Ergebnis an den Nutzer (Anfang):
{antwort}

Vorhandene Skills (Name: Beschreibung):
{katalog}
{geladen}
Regeln:
- "nichts", wenn es Routine war oder nichts Allgemeines zu lernen ist. Lieber "nichts" als Muell.
- "verbessern", wenn ein vorhandener GELERNTER Skill dasselbe abdeckt (auch wenn er heute
  geholfen hat, aber unvollstaendig oder falsch war). Dann vollstaendigen neuen Inhalt liefern,
  der das Alte bewahrt und die neue Erfahrung einarbeitet. Name unveraendert lassen.
- "neu" nur fuer ein wirklich neues, wiederverwendbares Vorgehen.
- Allgemein schreiben: Platzhalter wie <ziel-ip>, <thema>, <datei> statt einmaliger Werte.
  Keine Passwoerter, Schluessel, Tokens.
- Beschreibung = EIN Satz, wann der Skill passt ("Nutze das, wenn ...").
- Inhalt in Markdown, KURZ (hoechstens 900 Zeichen), mit genau diesen Abschnitten:
  ## Schritte    (3 bis 6 nummerierte Zeilen mit den konkreten PIpix-Werkzeugen und Befehlen)
  ## Achte auf   (hoechstens 3 echte Fallen)
  ## Fertig wenn (eine Zeile)
- "lehre": ein kurzer Satz, was PIpix aus dieser Aufgabe mitnimmt (auch bei "nichts").

Antworte NUR mit JSON:
{{"aktion": "neu|verbessern|nichts", "name": "kebab-case-name", "beschreibung": "...",
  "inhalt": "## Wann einsetzen\\n...", "lehre": "..."}}"""


def destilliere(auftrag, spur, antwort, erfolg, anlass, geladene=(), llm=None):
    """Ein Modellaufruf -> {'aktion', 'name', 'beschreibung', 'inhalt', 'lehre'} oder None."""
    llm = llm or _llm_standard
    spur_text = '\n'.join('%d. %s(%s) -> %s: %s' % (i + 1, n, _sauber(a, 140), 'ok' if ok else 'FEHLER', _sauber(r, 140))
                          for i, (n, a, ok, r) in enumerate(spur[:25])) or '(keine Werkzeuge)'
    katalog = '\n'.join('- %s (%s): %s' % (s['name'], s['quelle'], s['beschreibung'][:140])
                        for s in skills.liste()[:40]) or '(noch keine)'
    geladen_text = ''
    for name in list(geladene)[:2]:
        s = skills.finde(name)
        if s and s['quelle'] == 'gelernt':
            with open(s['pfad'], encoding='utf-8', errors='replace') as f:
                geladen_text += '\nHeute genutzter gelernter Skill "%s" (aktueller Inhalt):\n%s\n' % (name, f.read(3000))
    prompt = PROMPT.format(anlass=anlass, erfolg='ja' if erfolg else 'nein', auftrag=_sauber(auftrag, 600),
                           spur=spur_text, antwort=_sauber(antwort, 700), katalog=katalog, geladen=geladen_text)
    return _json_aus(llm(prompt))


def anwenden(ergebnis, auftrag='', anlass=''):
    """Ergebnis der Destillation umsetzen. Gibt (aktion, name) zurueck."""
    if not isinstance(ergebnis, dict):
        return ('fehler', '')
    aktion = str(ergebnis.get('aktion') or 'nichts').lower()
    name = skills.slug(str(ergebnis.get('name') or ''))
    inhalt = str(ergebnis.get('inhalt') or '').strip()
    beschreibung = str(ergebnis.get('beschreibung') or '').strip()
    if aktion in ('neu', 'verbessern') and (len(inhalt) < 80 or not beschreibung or not name):
        aktion = 'nichts'
    if aktion == 'verbessern':
        alt = skills.finde(name)
        if not alt or alt['quelle'] != 'gelernt':
            aktion = 'neu'                       # installierte Skills fasst PIpix nicht an
    if aktion == 'neu' and skills.finde(name):
        aktion = 'nichts'                        # gibt es schon: keine Zwillinge anlegen
    if aktion in ('neu', 'verbessern'):
        inhalt = _GEHEIM.sub('[geheim]', inhalt)[:1400]
        skills.schreiben(name, beschreibung, inhalt, meta={'metadata-pipix': {
            'quelle': 'lernschleife', 'anlass': anlass, 'stand': time.strftime('%Y-%m-%d %H:%M')}})
    _protokoll({'aktion': aktion, 'name': name if aktion != 'nichts' else '', 'anlass': anlass,
                'lehre': _sauber(ergebnis.get('lehre'), 240), 'auftrag': _sauber(auftrag, 160)})
    return (aktion, name)


def nach_aufgabe(auftrag, spur, antwort, erfolg, geladene=(), melden=None, llm=None, im_hintergrund=True):
    """Einstieg fuer bot.py nach jeder Aufgabe.

    spur: [(werkzeug, argumente, ok, ergebnis_anfang)]
    melden(aktion, name, lehre): Rueckmeldung (Aktivitaetslog, XP, Avatar)."""
    for name in set(geladene or ()):
        skills.bilanz_buchen(name, erfolg)
    anlass = lohnt_sich(auftrag, spur, erfolg)
    if not anlass and not (geladene and not erfolg):
        return None
    anlass = anlass or 'skill-gescheitert'

    def arbeite():
        try:
            ergebnis = destilliere(auftrag, spur, antwort, erfolg, anlass, geladene, llm)
            aktion, name = anwenden(ergebnis, auftrag, anlass)
            if melden:
                melden(aktion, name, (ergebnis or {}).get('lehre', '') if isinstance(ergebnis, dict) else '')
        except Exception as e:
            _protokoll({'aktion': 'fehler', 'anlass': anlass, 'lehre': '%s: %s' % (type(e).__name__, str(e)[:120]),
                        'auftrag': _sauber(auftrag, 160)})
    if im_hintergrund:
        threading.Thread(target=arbeite, daemon=True).start()
    else:
        arbeite()
    return anlass


def heute(tage=1):
    grenze = time.time() - tage * 86400
    aus = []
    try:
        with open(LOG, encoding='utf-8') as f:
            for z in f:
                try:
                    e = json.loads(z)
                except Exception:
                    continue
                if e.get('ts', 0) >= grenze:
                    aus.append(e)
    except Exception:
        pass
    return aus


# --------------------------------------------------------------------------
# Grossputz: alte Mitschnitte (gedaechtnis.db skills + lernen.db techniken) verdichten
# --------------------------------------------------------------------------
GROSSPUTZ_PROMPT = """Hier sind alte, mechanisch aufgezeichnete Werkzeug-Mitschnitte von PIpix
(ein Agent auf einem Raspberry Pi mit Werkzeugen wie web_suche, seite_lesen, recherche_parallel,
bericht_erstellen, nmap_scan, shell_readonly, gedaechtnis_suche, wissen_merken, youtube_suche ...).
Viele sind fast doppelt und an einen einzigen Auftrag gebunden.

Verdichte sie zu HOECHSTENS {anzahl} echten, allgemeinen Skills (wiederverwendbare Vorgehen).
Fasse Aehnliches zusammen, lass Einmaliges weg. Platzhalter statt konkreter Werte.

Mitschnitte:
{material}

Antworte NUR mit einer JSON-Liste:
[{{"name": "kebab-case", "beschreibung": "Nutze das, wenn ...",
   "inhalt": "## Wann einsetzen\\n...\\n## Schritte\\n1. ...\\n## Stolpersteine\\n- ...\\n## Erfolg pruefen\\n- ..."}}]"""


def grossputz(llm=None, anzahl=8):
    import sqlite3
    llm = llm or (lambda p: _llm_standard(p, frist=300))
    material = []
    try:
        c = sqlite3.connect(os.path.join(ORDNER, 'gedaechtnis.db'))
        for n, b, s in c.execute('SELECT name, beschreibung, schritte FROM skills ORDER BY genutzt DESC'):
            material.append('SKILL %s | Auftrag: %s | Schritte: %s' % (n, _sauber(b, 160), _sauber(s, 320)))
        c.close()
    except Exception:
        pass
    try:
        c = sqlite3.connect(os.path.join(ORDNER, 'lernen.db'))
        for n, w, b in c.execute('SELECT name, wann, befehl FROM techniken ORDER BY rowid DESC LIMIT 40'):
            material.append('TECHNIK %s | %s | %s' % (n, _sauber(w, 140), _sauber(b, 220)))
        c.close()
    except Exception:
        pass
    if not material:
        return []
    liste_ = _json_aus(llm(GROSSPUTZ_PROMPT.format(anzahl=anzahl, material='\n'.join(material)[:30000])))
    if isinstance(liste_, dict):
        liste_ = liste_.get('skills') or [liste_]
    neu = []
    for e in (liste_ or [])[:anzahl]:
        if not isinstance(e, dict):
            continue
        name = skills.slug(str(e.get('name') or ''))
        inhalt = str(e.get('inhalt') or '').strip()
        if not name or len(inhalt) < 80:
            continue
        skills.schreiben(name, str(e.get('beschreibung') or ''), _GEHEIM.sub('[geheim]', inhalt),
                         meta={'metadata-pipix': {'quelle': 'grossputz', 'stand': time.strftime('%Y-%m-%d %H:%M')}})
        neu.append(name)
    _protokoll({'aktion': 'grossputz', 'name': ', '.join(neu), 'anlass': '%d Mitschnitte' % len(material),
                'lehre': '', 'auftrag': ''})
    return neu


if __name__ == '__main__':
    if '--grossputz' in sys.argv:
        for n in grossputz():
            print('+', n)
    else:
        for e in heute(7 if '--woche' in sys.argv else 1):
            print('%s  %-10s %-30s %s' % (time.strftime('%H:%M', time.localtime(e['ts'])), e.get('aktion'),
                                          e.get('name', '')[:30], e.get('lehre', '')[:80]))
