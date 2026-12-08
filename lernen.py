#!/usr/bin/env python3
"""PIpix Lernen: Selbstverbesserung durch Erfahrung.

Sammelt nicht nur Daten, sondern zieht Schluesse:
  - Tool-Statistik: welches Werkzeug funktioniert in welchem Kontext?
  - Technik-Bibliothek: bewaehrte Abfolgen mit Befehl + Situation
  - Reflexionen: was lief gut, was nicht, welche Lehre folgt daraus
  - Selbstbild: kompakter Block fuer den System-Prompt

Kein zusaetzlicher API-Call noetig — alles heuristisch aus echten Messwerten.

CLI:
  lernen.py --erfahrung        Tool-Erfolgsquoten
  lernen.py --techniken        Technik-Bibliothek
  lernen.py --lehren           letzte Reflexionen
  lernen.py --selbstbild       Gesamtbild
  lernen.py --weiterentwickeln Selbstanalyse + Lehren ableiten
"""
import json, os, re, sqlite3, sys, time

DB = os.path.expanduser('~/.config/pipix/lernen.db')

# Tool -> grobe Kategorie (fuer Kontext-Matching)
TOOL_KATEGORIE = {
    'shell_readonly': 'shell',
    'read_file': 'file',
    'list_dir': 'file',
    'grep_files': 'file',
    'system_status': 'system',
    'searchsploit': 'exploit',
    'nmap_scan': 'scan',
    'netz_geraete': 'scan',
    'befunde_liste': 'knowledge',
}

# Situation (Stichwort) -> passende Technik-Kategorie
SITUATION_KATEGORIE = {
    'scan': ('scan', 'nmap', 'netz', 'geraet', 'port', 'host', 'recon'),
    'web': ('web', 'http', 'url', 'server', 'seite', 'nikto', 'gobuster'),
    'exploit': ('exploit', 'cve', 'schwachstelle', 'luecke', 'ausnutz'),
    'passwort': ('passwort', 'login', 'brute', 'hydra', 'hash'),
    'wlan': ('wlan', 'wifi', 'ssid', 'signal', 'funk'),
    'system': ('system', 'dienst', 'service', 'log', 'speicher', 'cpu', 'temperatur'),
    'file': ('datei', 'file', 'verzeichnis', 'ordner', 'lesen', 'schreiben'),
}


def _c():
    c = sqlite3.connect(DB)
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('''CREATE TABLE IF NOT EXISTS techniken(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        wann TEXT, befehl TEXT,
        kategorie TEXT DEFAULT '',
        erfolgreich INTEGER DEFAULT 0, versuche INTEGER DEFAULT 0,
        letzter_erfolg REAL, erstellt REAL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS tool_statistik(
        tool TEXT NOT NULL, kontext TEXT NOT NULL,
        erfolge INTEGER DEFAULT 0, fehler INTEGER DEFAULT 0,
        summe_ms INTEGER DEFAULT 0, aufrufe INTEGER DEFAULT 0,
        letzte_nutzung REAL,
        PRIMARY KEY(tool, kontext))''')
    c.execute('''CREATE TABLE IF NOT EXISTS reflexionen(
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL,
        auftrag TEXT, werkzeuge TEXT, erfolg INTEGER,
        dauer_s REAL, lehre TEXT)''')
    return c


def kategorie_von(text):
    """Erraet die Kategorie aus einem freien Text (Auftrag, Toolname)."""
    t = (text or '').lower()
    for kat, woerter in SITUATION_KATEGORIE.items():
        for w in woerter:
            if w in t:
                return kat
    return 'allgemein'


def tool_erfolg(tool, ok, dauer_ms=0, kontext=None):
    """Zeichnet einen Tool-Aufruf auf. Wird bei JEDEM Tool-Call gerufen."""
    kat = kontext or TOOL_KATEGORIE.get(tool) or kategorie_von(tool)
    c = _c()
    row = c.execute('SELECT erfolge, fehler, summe_ms, aufrufe FROM tool_statistik WHERE tool=? AND kontext=?',
                    (tool, kat)).fetchone()
    if row:
        erfolge, fehler, summe, aufrufe = row
        erfolge += 1 if ok else 0
        fehler += 0 if ok else 1
        summe += dauer_ms
        aufrufe += 1
        c.execute('''UPDATE tool_statistik SET erfolge=?, fehler=?, summe_ms=?, aufrufe=?,
                     letzte_nutzung=? WHERE tool=? AND kontext=?''',
                  (erfolge, fehler, summe, aufrufe, time.time(), tool, kat))
    else:
        c.execute('''INSERT INTO tool_statistik(tool,kontext,erfolge,fehler,summe_ms,aufrufe,letzte_nutzung)
                     VALUES(?,?,?,?,?,?,?)''',
                  (tool, kat, 1 if ok else 0, 0 if ok else 1, dauer_ms, 1, time.time()))
    c.commit()
    c.close()


def tool_erfahrung_text():
    """Kompakter Block: welche Tools funktionieren wie gut."""
    c = _c()
    zeilen = c.execute('''SELECT tool, kontext, erfolge, fehler, summe_ms, aufrufe
                          FROM tool_statistik WHERE aufrufe >= 2
                          ORDER BY aufrufe DESC LIMIT 10''').fetchall()
    c.close()
    if not zeilen:
        return ''
    teile = ['[Tool-Erfahrung — aus echten Aufrufen]']
    for tool, kat, erfolge, fehler, summe, aufrufe in zeilen:
        quote = 100 * erfolge / aufrufe if aufrufe else 0
        ms = summe // aufrufe if aufrufe else 0
        marker = '✓' if quote >= 80 else ('⚠' if quote >= 50 else '✗')
        teile.append(f'- {tool} ({kat}): {erfolge}/{aufrufe} {marker} {quote:.0f}%, {ms}ms')
    return '\n'.join(teile)


def technik_merken(name, wann, befehl, kategorie='', erfolg=True):
    """Speichert/aktualisiert eine bewaehrte Technik."""
    name = ''.join(ch if (ch.isalnum() or ch in '-_') else '-' for ch in (name or '').lower()).strip('-')[:48]
    if not name or not befehl:
        return None
    kat = kategorie or kategorie_von(wann + ' ' + befehl)
    c = _c()
    row = c.execute('SELECT id, erfolgreich, versuche FROM techniken WHERE name=?', (name,)).fetchone()
    if row:
        erfolge = row[1] + (1 if erfolg else 0)
        versuche = row[2] + 1
        c.execute('''UPDATE techniken SET wann=?, befehl=?, kategorie=?, erfolgreich=?, versuche=?,
                     letzter_erfolg=? WHERE id=?''',
                  (wann[:300], befehl[:1500], kat, erfolge, versuche,
                   time.time() if erfolg else row[3] if len(row) > 3 else 0, row[0]))
    else:
        c.execute('''INSERT INTO techniken(name,wann,befehl,kategorie,erfolgreich,versuche,letzter_erfolg,erstellt)
                     VALUES(?,?,?,?,?,?,?,?)''',
                  (name, wann[:300], befehl[:1500], kat, 1 if erfolg else 0, 1,
                   time.time() if erfolg else 0, time.time()))
    c.commit()
    c.close()
    return name


def techniken_fuer(situation, limit=3):
    """Findet Techniken, die zur aktuellen Situation passen."""
    kat = kategorie_von(situation)
    c = _c()
    rows = c.execute('''SELECT name, wann, befehl, erfolgreich, versuche FROM techniken
                        WHERE kategorie=? OR kategorie='allgemein'
                        ORDER BY (CAST(erfolgreich AS REAL)/MAX(versuche,1)) DESC, erfolgreich DESC
                        LIMIT ?''', (kat, limit)).fetchall()
    if not rows and kat != 'allgemein':
        rows = c.execute('''SELECT name, wann, befehl, erfolgreich, versuche FROM techniken
                            ORDER BY erfolgreich DESC LIMIT ?''', (limit,)).fetchall()
    c.close()
    return rows


def techniken_text(limit=8):
    c = _c()
    rows = c.execute('''SELECT name, wann, befehl, erfolgreich, versuche, kategorie
                        FROM techniken ORDER BY erfolgreich DESC, versuche DESC LIMIT ?''',
                     (limit,)).fetchall()
    c.close()
    if not rows:
        return ''
    teile = ['[Bewaehrte Techniken]']
    for name, wann, befehl, erfolge, versuche, kat in rows:
        teile.append(f'- {name} [{kat}]: {wann[:100]} → `{befehl.splitlines()[0][:110]}` ({erfolge}/{versuche})')
    return '\n'.join(teile)


def reflexion_anhaengen(auftrag, werkzeuge, erfolg, dauer_s, lehre=''):
    """Speichert eine abgeschlossene Aufgabe zur Selbstanalyse."""
    c = _c()
    c.execute('''INSERT INTO reflexionen(ts,auftrag,werkzeuge,erfolg,dauer_s,lehre)
                 VALUES(?,?,?,?,?,?)''',
              (time.time(), (auftrag or '')[:300], json.dumps(werkzeuge or [])[:800],
               1 if erfolg else 0, float(dauer_s), (lehre or '')[:500]))
    c.commit()
    c.close()


def lehren_text(limit=4):
    c = _c()
    rows = c.execute('''SELECT auftrag, werkzeuge, erfolg, lehre FROM reflexionen
                        WHERE lehre != '' ORDER BY ts DESC LIMIT ?''', (limit,)).fetchall()
    c.close()
    if not rows:
        return ''
    teile = ['[Lehren aus frueheren Aufgaben]']
    for auftrag, werkzeuge, erfolg, lehre in rows:
        zeichen = '✓' if erfolg else '✗'
        teile.append(f'- {zeichen} {auftrag[:70]}: {lehre[:150]}')
    return '\n'.join(teile)


def weiterentwickeln():
    """Selbstanalyse: liest die letzten Reflexionen und leitet Lehren ab.

    Heuristisch, ohne API-Call:
      - Tools mit hoher Fehlerquote -> Warnung
      - Wiederkehrende erfolgreiche Tool-Ketten -> Technik speichern
      - Sehr langsame Tools -> Hinweis
    Gibt eine Liste der neuen Erkenntnisse zurueck.
    """
    erkenntnisse = []
    c = _c()

    # 1) Problematische Tools
    schlecht = c.execute('''SELECT tool, kontext, erfolge, aufrufe FROM tool_statistik
                            WHERE aufrufe >= 3 AND CAST(erfolge AS REAL)/aufrufe < 0.5
                            ORDER BY aufrufe DESC LIMIT 3''').fetchall()
    for tool, kat, erfolge, aufrufe in schlecht:
        erkenntnisse.append(
            f'{tool} funktioniert im Kontext "{kat}" schlecht ({erfolge}/{aufrufe}) — '
            f'Alternativen pruefen oder Parameter genauer setzen.')

    # 2) Langsame Tools
    langsam = c.execute('''SELECT tool, summe_ms/aufrufe AS ms, aufrufe FROM tool_statistik
                           WHERE aufrufe >= 2 AND summe_ms/aufrufe > 20000
                           ORDER BY ms DESC LIMIT 2''').fetchall()
    for tool, ms, aufrufe in langsam:
        erkenntnisse.append(f'{tool} ist langsam ({ms/1000:.0f}s im Schnitt) — '
                            f'bei knapper Zeit engere Parameter waehlen.')

    # 3) Erfolgreiche Tool-Ketten aus Reflexionen
    refs = c.execute('SELECT auftrag, werkzeuge FROM reflexionen WHERE erfolg=1 ORDER BY ts DESC LIMIT 20').fetchall()
    ketten = {}
    for auftrag, wz_json in refs:
        try:
            wz = json.loads(wz_json or '[]')
        except Exception:
            continue
        if len(wz) >= 2:
            schluessel = tuple(wz)
            ketten.setdefault(schluessel, []).append(auftrag)
    for kette, auftraege in sorted(ketten.items(), key=lambda x: -len(x[1]))[:3]:
        if len(auftraege) >= 2:
            name = 'kette-' + '-'.join(kette)[:40]
            wann = 'Aehnliche Aufgabe: ' + auftraege[0][:100]
            befehl = ' → '.join(kette)
            if technik_merken(name, wann, befehl, erfolg=True):
                erkenntnisse.append(f'Technik gespeichert: {name} (Kette {kette})')

    # 4) Fehlversuche mit Lehre
    fehl = c.execute('''SELECT auftrag, werkzeuge FROM reflexionen WHERE erfolg=0
                        ORDER BY ts DESC LIMIT 5''').fetchall()
    for auftrag, wz_json in fehl:
        try:
            wz = json.loads(wz_json or '[]')
        except Exception:
            wz = []
        if wz:
            erkenntnisse.append(f'Fehlversuch bei "{auftrag[:60]}" mit {wz} — '
                                f'andere Strategie noetig.')

    c.close()
    return erkenntnisse


def selbstbild():
    """Textuelles Selbstbild: Faehigkeiten, Erfahrung, Techniken, Lehren."""
    c = _c()
    n_techniken = c.execute('SELECT COUNT(*) FROM techniken').fetchone()[0]
    n_reflex = c.execute('SELECT COUNT(*) FROM reflexionen').fetchone()[0]
    n_tools = c.execute('SELECT COUNT(DISTINCT tool) FROM tool_statistik').fetchone()[0]
    n_aufrufe = c.execute('SELECT SUM(aufrufe) FROM tool_statistik').fetchone()[0] or 0
    erfolge = c.execute('SELECT SUM(erfolge) FROM tool_statistik').fetchone()[0] or 0
    c.close()
    quote = 100 * erfolge / n_aufrufe if n_aufrufe else 0
    return (f'Techniken: {n_techniken} | Reflexionen: {n_reflex} | '
            f'Tools im Einsatz: {n_tools} | Aufrufe: {n_aufrufe} | Erfolgsquote: {quote:.0f}%')


def kontext_block():
    """Alles, was der Agent ueber sich selbst wissen sollte — fuer den Prompt."""
    teile = []
    # Techniken stecken seit der Lernschleife in SKILL.md (Skill-Katalog), nicht mehr hier.
    for block in (tool_erfahrung_text(), lehren_text(3)):
        if block:
            teile.append(block)
    return '\n'.join(teile)


def xp_fuer_leistung(typ, anzahl=1):
    """XP fuer echte Leistung. Gibt (punkte, grund) zurueck."""
    werte = {
        'neues_geraet': 25,
        'neuer_port': 15,
        'kritischer_befund': 50,
        'schwachstelle_verifiziert': 100,
        'netz_scan': 20,
        'bericht': 30,
        'neuer_skill': 40,
        'neues_tool': 20,
    }
    punkte = werte.get(typ, 0) * anzahl
    return punkte, typ


# --- CLI --------------------------------------------------------------------
def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 1
    if a[0] == '--erfahrung':
        print(tool_erfahrung_text() or '(noch keine Tool-Aufrufe)')
        return 0
    if a[0] == '--techniken':
        print(techniken_text(20) or '(noch keine Techniken)')
        return 0
    if a[0] == '--lehren':
        print(lehren_text(10) or '(noch keine Lehren)')
        return 0
    if a[0] == '--selbstbild':
        print(selbstbild())
        for b in (tool_erfahrung_text(), techniken_text(6), lehren_text(3)):
            if b:
                print()
                print(b)
        return 0
    if a[0] == '--weiterentwickeln':
        erk = weiterentwickeln()
        if not erk:
            print('(keine neuen Erkenntnisse)')
        for e in erk:
            print('• ' + e)
        return 0
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main())
