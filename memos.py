#!/usr/bin/env python3
"""PIpix Memos: gesprochene Textmemos verwalten.

Die Echo-Bridge schreibt jedes Transkript nach
  ~/.config/pipix/transkripte/JJJJ-MM-TT.md
Dieses Modul liest, listet und exportiert sie — fuer den Bot, das Display
und als Agent-Tool.

CLI:
  memos.py --heute            Memos von heute
  memos.py --liste            welche Tage existieren
  memos.py --tag 2026-12-08   Memos eines Tages
  memos.py --datei [tag]      Pfad der Tagesdatei (zum Versenden)
  memos.py --suche begriff    Volltextsuche ueber alle Memos
"""
import os, re, sys, time

DIR = os.path.expanduser('~/.config/pipix/transkripte')
MUSTER = re.compile(r'## (\d{2}:\d{2}:\d{2}) \((\d+)s Audio\)\n\n(.*?)(?=\n## |\Z)', re.S)


def _pfad(tag: str) -> str:
    return os.path.join(DIR, f'{tag}.md')


def heute_tag() -> str:
    return time.strftime('%Y-%m-%d')


def liste() -> list[tuple[str, int, int]]:
    """(Tag, Anzahl Memos, Bytes) je vorhandener Tagesdatei, neueste zuerst."""
    out = []
    if not os.path.isdir(DIR):
        return out
    for name in sorted(os.listdir(DIR), reverse=True):
        if not name.endswith('.md'):
            continue
        p = os.path.join(DIR, name)
        try:
            inhalt = open(p, encoding='utf-8', errors='replace').read()
            anzahl = len(MUSTER.findall(inhalt))
            out.append((name[:-3], anzahl, os.path.getsize(p)))
        except Exception:
            continue
    return out


def memos(tag: str | None = None) -> list[dict]:
    """Liste von {'zeit', 'dauer', 'text'} fuer einen Tag (default: heute)."""
    tag = tag or heute_tag()
    p = _pfad(tag)
    if not os.path.exists(p):
        return []
    try:
        inhalt = open(p, encoding='utf-8', errors='replace').read()
    except Exception:
        return []
    return [{'zeit': z, 'dauer': int(d), 'text': t.strip()}
            for z, d, t in MUSTER.findall(inhalt)]


def text(tag: str | None = None) -> str:
    """Alle Memos eines Tage als lesbarer Text."""
    tag = tag or heute_tag()
    eintraege = memos(tag)
    if not eintraege:
        return ''
    teile = []
    for m in eintraege:
        teile.append(f'[{m["zeit"]}] {m["text"]}')
    return '\n\n'.join(teile)


def suche(begriff: str, max_treffer: int = 20) -> list[dict]:
    """Volltextsuche ueber alle Memos."""
    begriff = (begriff or '').strip().lower()
    if not begriff:
        return []
    out = []
    for tag, _, _ in liste():
        for m in memos(tag):
            if begriff in m['text'].lower():
                out.append({'tag': tag, **m})
                if len(out) >= max_treffer:
                    return out
    return out


def loeschen_letztes(tag: str | None = None) -> bool:
    """Entfernt den letzten Memo-Eintrag eines Tages. True wenn etwas geloescht wurde."""
    tag = tag or heute_tag()
    p = _pfad(tag)
    if not os.path.exists(p):
        return False
    try:
        inhalt = open(p, encoding='utf-8', errors='replace').read()
    except Exception:
        return False
    treffer = list(MUSTER.finditer(inhalt))
    if not treffer:
        return False
    letzter = treffer[-1]
    neu = inhalt[:letzter.start()].rstrip() + '\n'
    if not neu.strip() or neu.strip() == f'# Transkripte {tag}':
        neu = f'# Transkripte {tag}\n\n'
    try:
        with open(p, 'w', encoding='utf-8') as f:
            f.write(neu)
        return True
    except Exception:
        return False


def datei(tag: str | None = None, ziel: str | None = None) -> str | None:
    """Pfad der Tagesdatei. Mit ziel: sauber formatierten Export schreiben.
    Gibt None zurueck wenn es fuer den Tag keine Memos gibt."""
    tag = tag or heute_tag()
    quelle = _pfad(tag)
    if not os.path.exists(quelle) or not memos(tag):
        return None
    if not ziel:
        return quelle
    eintraege = memos(tag)
    zeilen = [f'# PIpix Memos — {tag}', '']
    for m in eintraege:
        zeilen.append(f'## {m["zeit"]}  ({m["dauer"]}s)')
        zeilen.append('')
        zeilen.append(m['text'])
        zeilen.append('')
    zeilen.append(f'_{len(eintraege)} Memo(s), exportiert {time.strftime("%d.%m.%Y %H:%M")}_')
    with open(ziel, 'w', encoding='utf-8') as f:
        f.write('\n'.join(zeilen))
    return ziel


def statistik() -> dict:
    alle = liste()
    gesamt = sum(a for _, a, _ in alle)
    return {'tage': len(alle), 'memos': gesamt,
            'heute': len(memos(heute_tag())),
            'bytes': sum(b for _, _, b in alle)}


# --- CLI --------------------------------------------------------------------
def main():
    a = sys.argv[1:]
    if not a or a[0] == '--heute':
        t = text()
        if not t:
            print('(keine Memos heute)')
        else:
            for m in memos():
                print(f'[{m["zeit"]}] {m["text"]}')
        return 0
    if a[0] == '--liste':
        st = statistik()
        print(f'{st["tage"]} Tag(e), {st["memos"]} Memo(s), heute {st["heute"]}')
        print()
        for tag, anzahl, groesse in liste():
            print(f'  {tag}  {anzahl:3d} Memo(s)  {groesse/1024:.1f} KB')
        return 0
    if a[0] == '--tag':
        tag = a[1] if len(a) > 1 else heute_tag()
        for m in memos(tag):
            print(f'[{m["zeit"]}] {m["text"]}')
        return 0
    if a[0] == '--datei':
        tag = a[1] if len(a) > 1 else heute_tag()
        p = datei(tag)
        if p:
            print(p)
            return 0
        print(f'(keine Memos fuer {tag})')
        return 1
    if a[0] == '--suche':
        b = ' '.join(a[1:])
        treffer = suche(b)
        if not treffer:
            print('(nichts gefunden)')
            return 0
        for t in treffer:
            print(f'[{t["tag"]} {t["zeit"]}] {t["text"][:200]}')
        return 0
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main())
