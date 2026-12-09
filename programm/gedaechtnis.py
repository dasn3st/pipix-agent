"""PIpix-Gedaechtnis: dauerhafte Notizen und gelernte Skills (SQLite/FTS5)."""
import os, sqlite3, time
DB = os.path.expanduser('~/.config/pipix/gedaechtnis.db')
def _c():
    c = sqlite3.connect(DB)
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('CREATE VIRTUAL TABLE IF NOT EXISTS notizen USING fts5(inhalt, zeit UNINDEXED, quelle UNINDEXED)')
    c.execute('CREATE TABLE IF NOT EXISTS skills (name TEXT PRIMARY KEY, beschreibung TEXT, schritte TEXT, erstellt REAL, genutzt INTEGER DEFAULT 0)')
    return c
def merke(text, quelle='user'):
    text = (text or '').strip()
    if not text: return False
    c = _c()
    neu = not c.execute('SELECT 1 FROM notizen WHERE inhalt=? AND quelle=?', (text, quelle)).fetchone()
    if neu:
        c.execute('INSERT INTO notizen(inhalt,zeit,quelle) VALUES(?,?,?)', (text, time.time(), quelle)); c.commit()
    c.close(); return neu
def suche(text, limit=8):
    w = ''.join(ch if ch.isalnum() else ' ' for ch in (text or '')).split()[:8]
    if not w: return []
    try:
        c = _c()
        z = c.execute('SELECT inhalt FROM notizen WHERE notizen MATCH ? ORDER BY zeit DESC LIMIT ?', (' OR '.join(w), limit)).fetchall()
        c.close(); return [x[0] for x in z]
    except Exception:
        return []
def skill_anlegen(name, beschreibung, schritte):
    name = ''.join(ch if ch.isalnum() else '-' for ch in (name or '').lower()).strip('-')[:40]
    if not name or not (schritte or '').strip(): return None
    c = _c()
    c.execute('''INSERT INTO skills(name,beschreibung,schritte,erstellt,genutzt) VALUES(?,?,?,?,1)
                 ON CONFLICT(name) DO UPDATE SET beschreibung=excluded.beschreibung,
                 schritte=excluded.schritte, genutzt=skills.genutzt+1''',
              (name, (beschreibung or '')[:200], schritte[:2000], time.time()))
    c.commit(); c.close(); return name
def skills_liste(limit=12):
    try:
        c = _c()
        z = c.execute('SELECT name,beschreibung FROM skills ORDER BY genutzt DESC, erstellt DESC LIMIT ?', (limit,)).fetchall()
        c.close(); return z
    except Exception:
        return []
def skill_details(name):
    c = _c()
    z = c.execute('SELECT beschreibung,schritte FROM skills WHERE name=?', (name,)).fetchone()
    c.close(); return z or ('', '')
def letzte(limit=5):
    try:
        c = _c()
        z = c.execute('SELECT inhalt FROM notizen ORDER BY zeit DESC LIMIT ?', (limit,)).fetchall()
        c.close(); return [x[0] for x in z]
    except Exception:
        return []
def kontext(text, limit=4000):
    """Systemblock fuer den Prompt: Kern-Fakten + passende Suchtreffer + Skillnamen.
    Die Kern-Fakten (quelle='system-seed') sind kuratiert und werden bei JEDEM
    Request mitgeschickt — so verliert der Agent Rolle, Netz und Regeln nie."""
    try:
        t = []
        c = _c()
        kern = c.execute("SELECT inhalt FROM notizen WHERE quelle='system-seed' ORDER BY zeit").fetchall()
        c.close()
        if kern:
            t.append('[Kern-Wissen]')
            t.extend('- ' + x[0][:220] for x in kern)
        z = suche(text, 3)
        if z:
            t.append('[Passende Erinnerungen]')
            t.extend('- ' + x[:200] for x in z)
        # Skills kommen seit der Lernschleife als SKILL.md-Katalog (skills.py), nicht mehr aus der DB.
        return '\n'.join(t)[:limit] + '\n' if t else ''
    except Exception:
        return ''
def skill_suche(text, limit=3):
    w = [x for x in ''.join(ch if ch.isalnum() else ' ' for ch in (text or '')).lower().split() if len(x) > 3][:6]
    if not w: return []
    try:
        c = _c()
        alle = c.execute('SELECT name,beschreibung,schritte FROM skills').fetchall()
        c.close()
        punkte = [(sum(1 for x in w if x in (n + ' ' + (b or '')).lower()), n, b, s) for n, b, s in alle]
        punkte = [x for x in punkte if x[0]]
        punkte.sort(reverse=True)
        return [(n, b, s) for p, n, b, s in punkte[:limit]]
    except Exception:
        return []
def vergiss(suchtext):
    try:
        c = _c()
        z = c.execute('SELECT inhalt FROM notizen WHERE notizen MATCH ?', (suchtext,)).fetchall()
        for (x,) in z: c.execute('DELETE FROM notizen WHERE inhalt = ?', (x,))
        c.commit(); c.close(); return len(z)
    except Exception:
        return 0
def skill_weg(name):
    c = _c()
    c.execute('DELETE FROM skills WHERE name = ?', ((name or '').strip().lower(),))
    n = c.rowcount; c.commit(); c.close(); return n
if __name__ == '__main__':
    import sys
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == '--merke':
        print('OK' if merke(a[1]) else 'DOPPELT_ODER_LEER')
    elif len(a) >= 2 and a[0] == '--skill':
        b, s = skill_details(a[1].lower())
        print(b + '\n' + s if b else 'NICHT_GEFUNDEN')
    elif len(a) >= 2 and a[0] == '--suche':
        print('\n'.join(suche(a[1])) or 'NICHTS')
    elif a and a[0] == '--skills':
        print('\n'.join(n for n, _ in skills_liste()) or 'NICHTS')
    else:
        print('Nutzung: --merke TEXT | --skill NAME | --suche TEXT | --skills')
