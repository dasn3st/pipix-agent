#!/usr/bin/env python3
"""PIpix-Gedaechtnis v2 — Erinnerungen, Fakten, Entitaeten, Seiten, Aufgaben.

An Hindsight angelehnt, aber auf dem Pi 3B+ lauffaehig (armv7l, 964 MB RAM):

  retain   — jede Episode wird gespeichert (Diktat, Frage, Ereignis)
  recall   — Wortsuche (FTS5/unicode61) + Teilstringsuche (FTS5/trigram)
             + Entitaeten-Graph + Aktualitaet + Wichtigkeit
  reflect  — verdichtet Erinnerungen zu Fakten und Seiten (ein LLM-Aufruf)
  seiten   — "mental models": pro Thema eine gepflegte Zusammenfassung

Alles liegt in ~/.config/pipix/erinnerung.db (SQLite). Der Speicher ist lokal,
kein Modell im Prozess, numpy wird nicht gebraucht. Nur `verdichte()` ruft ein
Modell — das Cloud-LLM, das der Agent ohnehin benutzt.

Grundsaetze:
  * Nichts wird ueberschrieben. Ein alter Fakt bleibt mit Datum stehen,
    ein neuer bekommt gueltig_ab. Widerspruch ist Geschichte, nicht Fehler.
  * Doppeltes wird nicht doppelt gespeichert (Hash auf normalisiertem Text).
  * Jede Suche ist erklaerbar: Treffer, Graph, Zeit und Gewicht getrennt.
"""
import hashlib
import difflib
import json
import os
import re
import sqlite3
import sys
import time

ORDNER = os.path.expanduser('~/.config/pipix')
DB = os.path.join(ORDNER, 'erinnerung.db')
ALT_DB = os.path.join(ORDNER, 'gedaechtnis.db')

QUELLEN = ('memo', 'frage', 'telegram', 'display', 'system', 'migration', 'user', 'team')
ARTEN = ('episode', 'notiz', 'ereignis', 'fakt')


# --------------------------------------------------------------------------
# Schema
# --------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS erinnerungen (
    id        INTEGER PRIMARY KEY,
    inhalt    TEXT NOT NULL,
    quelle    TEXT,
    art       TEXT,
    tags      TEXT,
    wichtig   INTEGER DEFAULT 0,
    hash      TEXT UNIQUE,
    verdichtet INTEGER DEFAULT 0,
    ts        REAL,
    erstellt  REAL
);
CREATE INDEX IF NOT EXISTS idx_er_ts      ON erinnerungen(ts);
CREATE INDEX IF NOT EXISTS idx_er_verd    ON erinnerungen(verdichtet);

CREATE VIRTUAL TABLE IF NOT EXISTS erinnerungen_fts
    USING fts5(inhalt, tags, tokenize='unicode61 remove_diacritics 2');
CREATE VIRTUAL TABLE IF NOT EXISTS erinnerungen_tri
    USING fts5(inhalt, tokenize='trigram');

CREATE TABLE IF NOT EXISTS entitaeten (
    id       INTEGER PRIMARY KEY,
    name     TEXT UNIQUE,
    art      TEXT,
    aliase   TEXT,
    erstmals REAL,
    zuletzt  REAL
);
CREATE TABLE IF NOT EXISTS erinnerung_entitaet (
    erinnerung_id INTEGER,
    entitaet_id   INTEGER,
    PRIMARY KEY (erinnerung_id, entitaet_id)
);
CREATE TABLE IF NOT EXISTS fakten (
    id               INTEGER PRIMARY KEY,
    aussage          TEXT NOT NULL,
    entitaet_id      INTEGER,
    thema            TEXT,
    konfidenz        REAL DEFAULT 0.7,
    gueltig_ab       REAL,
    gueltig_bis      REAL,
    quelle_erinnerung INTEGER,
    erstellt         REAL
);
CREATE INDEX IF NOT EXISTS idx_fk_ent ON fakten(entitaet_id);
CREATE TABLE IF NOT EXISTS seiten (
    name         TEXT PRIMARY KEY,
    titel        TEXT,
    inhalt       TEXT,
    quellen      INTEGER DEFAULT 0,
    aktualisiert REAL
);
CREATE TABLE IF NOT EXISTS aufgaben (
    id               INTEGER PRIMARY KEY,
    text             TEXT NOT NULL,
    faellig          REAL,
    erledigt         REAL,
    quelle_erinnerung INTEGER,
    erstellt         REAL
);
"""


def _c():
    os.makedirs(ORDNER, exist_ok=True)
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('PRAGMA synchronous=NORMAL')
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='erinnerungen'").fetchone():
        c.executescript(SCHEMA)
    return c


def _normal(text):
    """Kleinschreibung, Satzzeichen weg, Leerraum glatt — fuer Vergleich und Hash."""
    t = (text or '').lower()
    t = re.sub(r'[^\wäöüß]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def _hash(text):
    return hashlib.sha1(_normal(text).encode('utf-8', 'replace')).hexdigest()


# --------------------------------------------------------------------------
# retain — speichern
# --------------------------------------------------------------------------
def merke(inhalt, quelle='user', art='episode', tags='', wichtig=0, ts=None):
    """Eine Erinnerung speichern. Rueckgabe: id oder None (leer/doppelt).

    Doppelte werden ueber den normalisierten Text erkannt. Wenn derselbe
    Inhalt noch einmal kommt, wird die vorhandene Erinnerung aktualisiert
    (zuletzt gesehen), nicht neu angelegt."""
    inhalt = (inhalt or '').strip()
    if len(inhalt) < 3:
        return None
    jetzt = time.time()
    h = _hash(inhalt)
    gespraech = sys.modules.get('gespraech')      # laufendes Projekt als #Hashtag mitschreiben
    if gespraech and getattr(gespraech, 'PROJEKT', '') and '#' not in (tags or ''):
        tags = ((tags or '') + ' #' + gespraech.PROJEKT).strip()
    c = _c()
    try:
        alt = c.execute('SELECT id FROM erinnerungen WHERE hash=?', (h,)).fetchone()
        if alt:
            c.execute('UPDATE erinnerungen SET ts=?, wichtig=MAX(wichtig,?) WHERE id=?',
                      (ts or jetzt, wichtig, alt['id']))
            c.commit()
            return alt['id']
        cur = c.execute(
            'INSERT INTO erinnerungen(inhalt, quelle, art, tags, wichtig, hash, ts, erstellt) '
            'VALUES(?,?,?,?,?,?,?,?)',
            (inhalt, quelle if quelle in QUELLEN else 'user',
             art if art in ARTEN else 'episode', tags or '', int(wichtig),
             h, ts or jetzt, jetzt))
        rid = cur.lastrowid
        c.execute('INSERT INTO erinnerungen_fts(rowid, inhalt, tags) VALUES(?,?,?)',
                  (rid, inhalt, tags or ''))
        c.execute('INSERT INTO erinnerungen_tri(rowid, inhalt) VALUES(?,?)', (rid, inhalt))
        c.commit()
    finally:
        c.close()
    _entitaeten_aus_text(rid, inhalt)
    return rid


def merke_viele(liste):
    """Viele Erinnerungen in einem Rutsch (Migration). Rueckgabe: Anzahl neu."""
    n = 0
    for eintrag in liste:
        if isinstance(eintrag, str):
            eintrag = {'inhalt': eintrag}
        if merke(eintrag.get('inhalt', ''),
                 quelle=eintrag.get('quelle', 'migration'),
                 art=eintrag.get('art', 'notiz'),
                 tags=eintrag.get('tags', ''),
                 wichtig=eintrag.get('wichtig', 0),
                 ts=eintrag.get('ts')):
            n += 1
    return n


# --------------------------------------------------------------------------
# Entitaeten (leichter Graph)
# --------------------------------------------------------------------------
STOPP = set("""der die das den dem des ein eine einen einem einer und oder aber
auch nicht kein keine mit ohne fuer von vom zu zum zur im in am an auf aus bei
ist sind war waren wird werden wurde wurden hat haben hatte hatten kann koennen
ich du er sie es wir ihr wir mich mir dich dir sich uns euch mein meine dein
deine sein seine ihre unser unsere was wer wie wo wann warum dass diese dieser
dieses jener jene noch schon sehr mehr weniger als dann dort hier jetzt heute
gestern morgen bitte danke mal halt eben also wenn weil dass ob""".split())


def _kandidaten(text):
    """Eigennamen und technische Bezeichner als Entitaet vorschlagen.
    Bewusst konservativ: Grossschreibung mitten im Satz, CamelCase, Ziffern."""
    treffer = set()
    for wort in re.findall(r'[A-Za-zÄÖÜäöüß][\w\-\.]{2,}', text or ''):
        if wort.lower() in STOPP or len(wort) < 3:
            continue
        if (wort[0].isupper() and not wort.isupper()) or re.search(r'\d', wort) \
                or re.search(r'[a-z][A-Z]', wort) or '-' in wort:
            treffer.add(wort.strip('.'))
    return treffer


def entitaet(name, art='thema', aliase=''):
    name = (name or '').strip()
    if not name:
        return None
    jetzt = time.time()
    c = _c()
    try:
        row = c.execute('SELECT id FROM entitaeten WHERE lower(name)=lower(?)', (name,)).fetchone()
        if row:
            c.execute('UPDATE entitaeten SET zuletzt=?, aliase=CASE WHEN ?=\'\' THEN aliase '
                      'ELSE ? END WHERE id=?', (jetzt, aliase, aliase or None, row['id']))
            c.commit()
            return row['id']
        cur = c.execute('INSERT INTO entitaeten(name, art, aliase, erstmals, zuletzt) '
                        'VALUES(?,?,?,?,?)', (name, art, aliase or '', jetzt, jetzt))
        c.commit()
        return cur.lastrowid
    finally:
        c.close()


def _entitaeten_aus_text(erinnerung_id, text):
    if not erinnerung_id:
        return
    namen = _kandidaten(text)
    if not namen:
        return
    c = _c()
    try:
        for name in namen:
            row = c.execute('SELECT id FROM entitaeten WHERE lower(name)=lower(?)', (name,)).fetchone()
            if row:
                eid = row['id']
                c.execute('UPDATE entitaeten SET zuletzt=? WHERE id=?', (time.time(), eid))
            else:
                cur = c.execute('INSERT INTO entitaeten(name, art, aliase, erstmals, zuletzt) '
                                'VALUES(?,?,?,?,?)', (name, 'thema', '', time.time(), time.time()))
                eid = cur.lastrowid
            c.execute('INSERT OR IGNORE INTO erinnerung_entitaet(erinnerung_id, entitaet_id) VALUES(?,?)',
                      (erinnerung_id, eid))
        c.commit()
    finally:
        c.close()


def entitaeten_liste(limit=25):
    c = _c()
    try:
        return [dict(r) for r in c.execute(
            'SELECT e.id, e.name, e.art, e.zuletzt, '
            '(SELECT COUNT(*) FROM erinnerung_entitaet x WHERE x.entitaet_id=e.id) AS n '
            'FROM entitaeten e ORDER BY n DESC, e.zuletzt DESC LIMIT ?', (limit,))]
    finally:
        c.close()


# --------------------------------------------------------------------------
# recall — suchen
# --------------------------------------------------------------------------
def _fts_query(frage):
    """Suchbegriffe fuer FTS5 bauen: Woerter, mit OR verbunden, Praefix erlaubt."""
    woerter = [w for w in _normal(frage).split() if len(w) > 1 and w not in STOPP][:10]
    if not woerter:
        return ''
    return ' OR '.join(w + '*' for w in woerter)


def suche(frage, limit=8, tage=None):
    """Erinnerungen finden. Kombiniert Wort-, Teilstring-, Graph- und Zeitsignal.

    Rueckgabe: Liste von dicts mit 'inhalt', 'ts', 'quelle', 'treffer' (Score)
    und 'warum' (welche Signale gegriffen haben) — nachvollziehbar statt Blackbox."""
    frage = (frage or '').strip()
    if not frage:
        return []
    jetzt = time.time()
    grenze = jetzt - (tage * 86400 if tage else 0)
    fts = _fts_query(frage)
    c = _c()
    try:
        punkte = {}
        warum = {}

        def _add(rid, wert, grund):
            punkte[rid] = punkte.get(rid, 0.0) + wert
            warum.setdefault(rid, []).append(grund)

        if fts:
            try:
                for r in c.execute(
                        'SELECT rowid AS id, bm25(erinnerungen_fts) AS s FROM erinnerungen_fts '
                        'WHERE erinnerungen_fts MATCH ? ORDER BY s LIMIT 40', (fts,)):
                    _add(r['id'], 3.0 / (1.0 + abs(r['s'])), 'wort')
            except sqlite3.Error:
                pass
        if len(frage) >= 3:
            try:
                for r in c.execute(
                        'SELECT rowid AS id, bm25(erinnerungen_tri) AS s FROM erinnerungen_tri '
                        'WHERE erinnerungen_tri MATCH ? ORDER BY s LIMIT 40',
                        ('"' + frage.replace('"', ' ') + '"',)):
                    _add(r['id'], 2.0 / (1.0 + abs(r['s'])), 'teilstring')
            except sqlite3.Error:
                pass

        # Graph: Erinnerungen, die dieselben Entitaeten beruehren wie die Suchbegriffe
        namen = [n for n in _kandidaten(frage)] + [
            w for w in _normal(frage).split() if len(w) > 2 and w not in STOPP][:5]
        if namen:
            platzhalter = ','.join('?' * len(namen))
            try:
                for r in c.execute(
                        f'SELECT ee.erinnerung_id AS id, COUNT(*) AS n '
                        f'FROM erinnerung_entitaet ee JOIN entitaeten e ON e.id=ee.entitaet_id '
                        f'WHERE lower(e.name) IN ({platzhalter}) '
                        f'GROUP BY ee.erinnerung_id ORDER BY n DESC LIMIT 30',
                        tuple(n.lower() for n in namen)):
                    _add(r['id'], 1.2 * r['n'], 'graph')
            except sqlite3.Error:
                pass

        if not punkte:
            # Fallback fuer Tippfehler und schiefe Schreibweisen:
            # grobe Vorauswahl ueber die ersten drei Zeichen, dann Aehnlichkeit.
            woerter = [w for w in _normal(frage).split() if len(w) >= 4 and w not in STOPP][:4]
            if woerter:
                try:
                    kandidaten = c.execute(
                        'SELECT id, inhalt FROM erinnerungen ORDER BY ts DESC LIMIT 2000').fetchall()
                except sqlite3.Error:
                    kandidaten = []
                for r in kandidaten:
                    klein = _normal(r['inhalt'])
                    bestes = 0.0
                    for w in woerter:
                        if w[:3] not in klein:
                            continue
                        for teil in klein.split():
                            if abs(len(teil) - len(w)) > 3 or teil[:2] != w[:2]:
                                continue
                            q = difflib.SequenceMatcher(None, w, teil).ratio()
                            bestes = max(bestes, q)
                    if bestes >= 0.72:
                        _add(r['id'], 1.6 * bestes, 'aehnlich')

        if not punkte:
            return []

        ids = list(punkte)
        platzhalter = ','.join('?' * len(ids))
        zeilen = c.execute(
            f'SELECT id, inhalt, quelle, art, tags, wichtig, ts FROM erinnerungen '
            f'WHERE id IN ({platzhalter})' + (' AND ts>=?' if tage else ''),
            tuple(ids) + ((grenze,) if tage else ())).fetchall()

        ergebnis = []
        for z in zeilen:
            alter_tage = max(0.0, (jetzt - float(z['ts'] or jetzt)) / 86400.0)
            frisch = 1.0 / (1.0 + alter_tage / 30.0)     # 30 Tage Halbwertszeit
            wertung = punkte.get(z['id'], 0.0) + 0.6 * frisch + 0.8 * (z['wichtig'] or 0)
            ergebnis.append({
                'id': z['id'], 'inhalt': z['inhalt'], 'quelle': z['quelle'], 'art': z['art'],
                'tags': z['tags'], 'ts': z['ts'], 'treffer': round(wertung, 3),
                'warum': warum.get(z['id'], []),
            })
        ergebnis.sort(key=lambda x: x['treffer'], reverse=True)
        return ergebnis[:limit]
    finally:
        c.close()


def verlauf(limit=10, tage=None):
    c = _c()
    try:
        if tage:
            grenze = time.time() - tage * 86400
            rows = c.execute('SELECT * FROM erinnerungen WHERE ts>=? ORDER BY ts DESC LIMIT ?',
                             (grenze, limit))
        else:
            rows = c.execute('SELECT * FROM erinnerungen ORDER BY ts DESC LIMIT ?', (limit,))
        return [dict(r) for r in rows]
    finally:
        c.close()


def suche_text(frage, limit=8, tage=None):
    """Wie suche(), aber als lesbarer Text — fuer den Prompt und zum Vorlesen."""
    treffer = suche(frage, limit=limit, tage=tage)
    if not treffer:
        return f'Keine Erinnerung zu "{frage}".'
    zeilen = []
    for t in treffer:
        wann = time.strftime('%d.%m.%Y', time.localtime(float(t['ts'] or 0)))
        zeilen.append(f"[{wann} · {t['quelle']}] {t['inhalt']}")
    return '\n'.join(zeilen)


# --------------------------------------------------------------------------
# Fakten und Seiten
# --------------------------------------------------------------------------
def fakt_setzen(aussage, entitaet_name=None, konfidenz=0.7, quelle_erinnerung=None, thema=None):
    """Einen Fakt ablegen.

    Widerspruch haengt am **Thema**, nicht an der Person: "Alex wohnt in X" und
    "Alex nutzt Kali" sind kein Widerspruch. Wird ein Thema genannt, werden
    aeltere offene Fakten zu genau diesem Thema geschlossen (gueltig_bis) statt
    geloescht — die Geschichte bleibt lesbar."""
    aussage = (aussage or '').strip()
    if len(aussage) < 5:
        return None
    eid = entitaet(entitaet_name) if entitaet_name else None
    thema_n = _normal(thema) if thema else ''
    jetzt = time.time()
    c = _c()
    try:
        gleich = c.execute('SELECT id FROM fakten WHERE lower(aussage)=lower(?) AND gueltig_bis IS NULL',
                           (aussage,)).fetchone()
        if gleich:
            c.execute('UPDATE fakten SET konfidenz=MAX(konfidenz,?) WHERE id=?', (konfidenz, gleich['id']))
            c.commit()
            return gleich['id']
        if thema_n:
            alt = c.execute('SELECT id FROM fakten WHERE thema=? AND gueltig_bis IS NULL',
                            (thema_n,)).fetchall()
            for a in alt:
                c.execute('UPDATE fakten SET gueltig_bis=? WHERE id=?', (jetzt, a['id']))
        cur = c.execute('INSERT INTO fakten(aussage, entitaet_id, thema, konfidenz, gueltig_ab, '
                        'quelle_erinnerung, erstellt) VALUES(?,?,?,?,?,?,?)',
                        (aussage, eid, thema_n, float(konfidenz), jetzt, quelle_erinnerung, jetzt))
        c.commit()
        return cur.lastrowid
    finally:
        c.close()


def _fakt_schliessen(aussage):
    """Einen offenen Fakt als ueberholt markieren (Widerspruch aus der Verdichtung)."""
    aussage = (aussage or '').strip()
    if not aussage:
        return 0
    c = _c()
    try:
        cur = c.execute('UPDATE fakten SET gueltig_bis=? WHERE lower(aussage)=lower(?) '
                        'AND gueltig_bis IS NULL', (time.time(), aussage))
        c.commit()
        return cur.rowcount
    finally:
        c.close()


def fakten_holen(entitaet_name=None, limit=30, nur_aktuelle=True):
    c = _c()
    try:
        if entitaet_name:
            rows = c.execute(
                'SELECT f.* FROM fakten f JOIN entitaeten e ON e.id=f.entitaet_id '
                'WHERE lower(e.name)=lower(?)' + (' AND f.gueltig_bis IS NULL' if nur_aktuelle else '') +
                ' ORDER BY f.gueltig_ab DESC LIMIT ?', (entitaet_name, limit))
        else:
            rows = c.execute(
                'SELECT f.* FROM fakten f' + (' WHERE f.gueltig_bis IS NULL' if nur_aktuelle else '') +
                ' ORDER BY f.gueltig_ab DESC LIMIT ?', (limit,))
        return [dict(r) for r in rows]
    finally:
        c.close()


def seite_setzen(name, titel, inhalt, quellen=None):
    name = (name or '').strip().lower()
    if not name:
        return None
    c = _c()
    try:
        c.execute('INSERT INTO seiten(name, titel, inhalt, quellen, aktualisiert) VALUES(?,?,?,?,?) '
                  'ON CONFLICT(name) DO UPDATE SET titel=excluded.titel, inhalt=excluded.inhalt, '
                  'quellen=seiten.quellen+1, aktualisiert=excluded.aktualisiert',
                  (name, titel or name, inhalt or '', 1 if quellen is None else quellen, time.time()))
        c.commit()
        return name
    finally:
        c.close()


def seite_holen(name):
    c = _c()
    try:
        r = c.execute('SELECT * FROM seiten WHERE name=?', ((name or '').lower(),)).fetchone()
        return dict(r) if r else None
    finally:
        c.close()


def seiten_liste(limit=20):
    c = _c()
    try:
        return [dict(r) for r in c.execute(
            'SELECT name, titel, aktualisiert, quellen FROM seiten '
            'ORDER BY aktualisiert DESC LIMIT ?', (limit,))]
    finally:
        c.close()


# --------------------------------------------------------------------------
# Aufgaben
# --------------------------------------------------------------------------
def aufgabe_anlegen(text, faellig=None, quelle_erinnerung=None):
    text = (text or '').strip()
    if len(text) < 3:
        return None
    c = _c()
    try:
        cur = c.execute('INSERT INTO aufgaben(text, faellig, erledigt, quelle_erinnerung, erstellt) '
                        'VALUES(?,?,NULL,?,?)', (text, faellig, quelle_erinnerung, time.time()))
        c.commit()
        return cur.lastrowid
    finally:
        c.close()


def aufgaben_liste(nur_offene=True, limit=30):
    c = _c()
    try:
        rows = c.execute('SELECT * FROM aufgaben' + (' WHERE erledigt IS NULL' if nur_offene else '') +
                         ' ORDER BY (faellig IS NULL), faellig, erstellt LIMIT ?', (limit,))
        return [dict(r) for r in rows]
    finally:
        c.close()


def aufgabe_erledigt_text(suche):
    """Aufgabe anhand ihres Textes abhaken. Rueckgabe: (gefunden, text).

    Damit kann man sagen "das mit dem Panel ist erledigt" — das Modell muss keine
    id kennen. Sucht zuerst exakt, dann als Teilzeichenkette, dann wortweise."""
    suche = (suche or '').strip().lower()
    if not suche:
        return 0, ''
    offene = aufgaben_liste(limit=60)
    for a in offene:
        if suche == (a['text'] or '').lower():
            aufgabe_erledigt(a['id'])
            return 1, a['text']
    for a in offene:
        if suche in (a['text'] or '').lower():
            aufgabe_erledigt(a['id'])
            return 1, a['text']
    woerter = [w for w in re.split(r'\W+', suche) if len(w) > 3]
    if woerter:
        beste, treffer = None, 0
        for a in offene:
            text = (a['text'] or '').lower()
            n = sum(1 for w in woerter if w in text)
            if n > treffer:
                beste, treffer = a, n
        if beste is not None and treffer >= max(1, len(woerter) // 2):
            aufgabe_erledigt(beste['id'])
            return 1, beste['text']
    return 0, ''


def aufgabe_erledigt(kennung):
    c = _c()
    try:
        cur = c.execute('UPDATE aufgaben SET erledigt=? WHERE id=? AND erledigt IS NULL',
                        (time.time(), kennung))
        c.commit()
        return cur.rowcount
    finally:
        c.close()


# --------------------------------------------------------------------------
# reflect — verdichten
# --------------------------------------------------------------------------
VERDICHT_PROMPT = """Du bist das Langzeitgedaechtnis eines Assistenten. Du bekommst neue
Erinnerungen und den bisherigen Stand der betroffenen Themen. Verdichte sie zu
dauerhaftem Wissen.

Antworte NUR mit JSON, ohne Erklaerung:
{
  "fakten": [{"aussage": "...", "entitaet": "Name oder leer", "thema": "kurzes thema", "konfidenz": 0.8}],
  "widersprueche": [{"alte_aussage": "...", "neue_aussage": "..."}],
  "entitaeten": [{"name": "...", "art": "person|geraet|projekt|ort|thema", "aliase": ["..."]}],
  "seiten": [{"name": "kurz-name", "titel": "Titel", "inhalt": "..."}],
  "aufgaben": [{"text": "...", "faellig": "JJJJ-MM-TT oder leer"}],
  "zusammenfassung": "ein Satz"
}

Regeln:
- Ein Fakt ist EIN kurzer Satz, maximal 25 Woerter. Keine Aufzaehlungen, keine Befehlslisten,
  keine Codebloecke. Verdichten heisst zusammenfassen, nicht abschreiben.
- Nur dauerhafte, spaeter wieder brauchbare Fakten. Keine Vermutungen, keine Fuellsaetze.
- "thema" ist ein kurzer Begriff fuer den Sachverhalt (z.B. "wohnort", "netzteil",
  "wake-word"). Zwei Fakten mit gleichem Thema widersprechen sich — dann muss der neue
  Fakt den alten ersetzen.
- Sprache und Namen beibehalten (nichts uebersetzen, nichts umbenennen).
- Aufgaben nur, wenn wirklich eine Aufgabe genannt wurde.
- Seiten nur fuer Themen, zu denen es schon mehrfaches Wissen gibt.
- Wenn nichts Substanzielles dabei ist: leere Listen zurueckgeben.
"""


def _json_aus_antwort(text):
    """JSON aus einer Modellantwort schneiden (auch mit ```json-Block drumherum)."""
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


def verdichte(llm_fn, max_erinnerungen=25):
    """Neue Erinnerungen zu Fakten, Entitaeten, Seiten und Aufgaben verdichten.

    llm_fn(prompt) -> str muss ein Modell aufrufen und Text zurueckgeben.
    Rueckgabe: Zusammenfassung als dict (auch bei Fehlern, dann mit 'fehler')."""
    c = _c()
    try:
        rows = c.execute('SELECT id, inhalt, quelle, ts FROM erinnerungen '
                         'WHERE verdichtet=0 ORDER BY ts LIMIT ?', (max_erinnerungen,)).fetchall()
    finally:
        c.close()
    if not rows:
        return {'fehler': None, 'neu': 0, 'hinweis': 'Nichts Neues zu verdichten.'}

    stueck = '\n'.join(
        f"- ({time.strftime('%d.%m.%Y', time.localtime(float(r['ts'] or 0)))}, {r['quelle']}) {r['inhalt']}"
        for r in rows)

    # bisherigen Stand zu den beruehrten Entitaeten mitgeben
    c = _c()
    try:
        ids = [r['id'] for r in rows]
        platzhalter = ','.join('?' * len(ids))
        bekannt = c.execute(
            f'SELECT DISTINCT e.name, f.aussage FROM erinnerung_entitaet ee '
            f'JOIN entitaeten e ON e.id=ee.entitaet_id '
            f'LEFT JOIN fakten f ON f.entitaet_id=e.id AND f.gueltig_bis IS NULL '
            f'WHERE ee.erinnerung_id IN ({platzhalter}) LIMIT 60', tuple(ids)).fetchall()
    finally:
        c.close()
    stand = '\n'.join(f"- {b['name']}: {b['aussage']}" for b in bekannt if b['aussage'])
    seiten = '\n'.join(f"- {s['name']}: {s['titel']}" for s in seiten_liste(10))

    prompt = (VERDICHT_PROMPT + '\n\n[Neue Erinnerungen]\n' + stueck
              + ('\n\n[Bisher bekannte Fakten]\n' + stand if stand else '')
              + ('\n\n[Vorhandene Seiten]\n' + seiten if seiten else ''))

    try:
        antwort = llm_fn(prompt)
    except Exception as e:
        return {'fehler': f'Modell nicht erreichbar: {e}', 'neu': 0}

    daten = _json_aus_antwort(antwort)
    if daten is None:
        return {'fehler': 'Antwort war kein JSON', 'neu': 0, 'roh': (antwort or '')[:300]}

    ergebnis = {'neu': 0, 'fakten': 0, 'entitaeten': 0, 'seiten': 0, 'aufgaben': 0,
                'widersprueche': len(daten.get('widersprueche') or []),
                'zusammenfassung': daten.get('zusammenfassung') or ''}

    for e in daten.get('entitaeten') or []:
        if isinstance(e, dict) and e.get('name'):
            aliase = e.get('aliase') or []
            entitaet(e['name'], e.get('art') or 'thema',
                     ', '.join(aliase) if isinstance(aliase, list) else str(aliase))
            ergebnis['entitaeten'] += 1

    for f in daten.get('fakten') or []:
        if isinstance(f, dict) and f.get('aussage'):
            if fakt_setzen(f['aussage'], f.get('entitaet'), float(f.get('konfidenz') or 0.7),
                           rows[0]['id'] if rows else None, f.get('thema')):
                ergebnis['fakten'] += 1

    for w in daten.get('widersprueche') or []:
        if isinstance(w, dict) and w.get('alte_aussage'):
            _fakt_schliessen(w['alte_aussage'])

    for s in daten.get('seiten') or []:
        if isinstance(s, dict) and s.get('name') and s.get('inhalt'):
            seite_setzen(s['name'], s.get('titel'), s['inhalt'])
            ergebnis['seiten'] += 1

    for a in daten.get('aufgaben') or []:
        if isinstance(a, dict) and a.get('text'):
            faellig = None
            try:
                if a.get('faellig'):
                    faellig = time.mktime(time.strptime(str(a['faellig'])[:10], '%Y-%m-%d'))
            except Exception:
                faellig = None
            aufgabe_anlegen(a['text'], faellig, rows[0]['id'] if rows else None)
            ergebnis['aufgaben'] += 1

    c = _c()
    try:
        platzhalter = ','.join('?' * len(rows))
        c.execute(f'UPDATE erinnerungen SET verdichtet=1 WHERE id IN ({platzhalter})',
                  tuple(r['id'] for r in rows))
        c.commit()
    finally:
        c.close()

    ergebnis['neu'] = len(rows)
    return ergebnis


# --------------------------------------------------------------------------
# Prompt-Block
# --------------------------------------------------------------------------
def kontext(frage='', budget=3200):
    """Gedaechtnis-Block fuer den System-Prompt: aktuelle Fakten, passende
    Erinnerungen, offene Aufgaben, Seiten. Bleibt im Budget."""
    teile = []

    fakten = fakten_holen(limit=15)
    if fakten:
        teile.append('[Gewusst]\n' + '\n'.join(f"- {f['aussage']}" for f in fakten))

    aufgaben = aufgaben_liste(limit=10)
    if aufgaben:
        zeilen = []
        for a in aufgaben:
            wann = (' · fällig ' + time.strftime('%d.%m.', time.localtime(float(a['faellig'])))).rstrip() \
                if a['faellig'] else ''
            zeilen.append(f"- {a['text']}{wann} (id {a['id']})")
        teile.append('[Offene Aufgaben]\n' + '\n'.join(zeilen))

    if frage:
        treffer = suche(frage, limit=6)
        if treffer:
            zeilen = []
            for t in treffer:
                wann = time.strftime('%d.%m.%Y', time.localtime(float(t['ts'] or 0)))
                zeilen.append(f"- [{wann} · {t['quelle']}] {t['inhalt'][:300]}")
            teile.append('[Passende Erinnerungen]\n' + '\n'.join(zeilen))

    seiten = seiten_liste(6)
    if seiten:
        teile.append('[Themen-Seiten]\n' + ', '.join(s['name'] for s in seiten))

    block = '\n\n'.join(teile)
    if len(block) > budget:
        # an der letzten Zeilen- ODER Wortgrenze kuerzen — nie mitten im Wort,
        # und nie so, dass der ganze Block verschwindet.
        roh = block[:budget]
        schnitt = max(roh.rfind('\n'), roh.rfind(' '))
        block = (roh[:schnitt] if schnitt > budget * 0.3 else roh).rstrip() + '\n…'
    return block


# --------------------------------------------------------------------------
# Migration und Statistik
# --------------------------------------------------------------------------
def migriere_altbestand():
    """Notizen aus dem alten gedaechtnis.db uebernehmen (einmalig, idempotent)."""
    if not os.path.exists(ALT_DB):
        return 0
    try:
        alt = sqlite3.connect(ALT_DB, timeout=5)
        alt.row_factory = sqlite3.Row
        rows = alt.execute('SELECT inhalt, zeit, quelle FROM notizen').fetchall()
        alt.close()
    except Exception:
        return 0
    eintraege = [{'inhalt': r['inhalt'], 'ts': r['zeit'],
                  'quelle': 'migration', 'art': 'notiz'} for r in rows]
    return merke_viele(eintraege)


def statistik():
    c = _c()
    try:
        def z(sql):
            return c.execute(sql).fetchone()[0]
        return {
            'erinnerungen': z('SELECT COUNT(*) FROM erinnerungen'),
            'unverdichtet': z('SELECT COUNT(*) FROM erinnerungen WHERE verdichtet=0'),
            'entitaeten': z('SELECT COUNT(*) FROM entitaeten'),
            'fakten': z('SELECT COUNT(*) FROM fakten WHERE gueltig_bis IS NULL'),
            'fakten_historisch': z('SELECT COUNT(*) FROM fakten WHERE gueltig_bis IS NOT NULL'),
            'seiten': z('SELECT COUNT(*) FROM seiten'),
            'aufgaben_offen': z('SELECT COUNT(*) FROM aufgaben WHERE erledigt IS NULL'),
            'aufgaben_erledigt': z('SELECT COUNT(*) FROM aufgaben WHERE erledigt IS NOT NULL'),
            'db_kb': round(os.path.getsize(DB) / 1024) if os.path.exists(DB) else 0,
        }
    finally:
        c.close()


if __name__ == '__main__':
    import sys
    befehl = sys.argv[1] if len(sys.argv) > 1 else '--statistik'
    if befehl == '--statistik':
        print(json.dumps(statistik(), ensure_ascii=False, indent=1))
    elif befehl == '--suche' and len(sys.argv) > 2:
        print(suche_text(' '.join(sys.argv[2:])))
    elif befehl == '--verlauf':
        for r in verlauf(15):
            print(time.strftime('%d.%m. %H:%M', time.localtime(float(r['ts'] or 0))),
                  f"[{r['quelle']}]", r['inhalt'][:120])
    elif befehl == '--aufgaben':
        for a in aufgaben_liste(nur_offene=False):
            print(('x' if a['erledigt'] else ' '), a['id'], a['text'])
    elif befehl == '--migration':
        print('uebernommen:', migriere_altbestand())
    elif befehl == '--entitaeten':
        for e in entitaeten_liste():
            print(f"{e['n']:>3}x {e['name']} ({e['art']})")
    else:
        print(__doc__)
