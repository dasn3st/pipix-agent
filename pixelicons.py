#!/usr/bin/env python3
"""Pixel-Art-Icons fuer das Arsenal — 16x16, aus Zeichen-Primitiven gebaut.

Warum generiert statt abgemalt: eine einzige Quelle fuer den Entwurf (PIL) und
das Display (Tkinter). Kein PNG-Asset, kein zusaetzliches Paket auf dem Pi, und
Groesse/Farbe bleiben einstellbar.

Rollen:
    o  Umriss (dunkel)      c  Kategoriefarbe
    h  Hervorhebung (hell)  w  Papier/Weiss
    d  Schatten (dunkel)    s  Zweitfarbe
"""
GRID = 16

# --- Rasterizer ------------------------------------------------------------
def _leer():
    return [['.' for _ in range(GRID)] for _ in range(GRID)]


def _setz(m, x, y, ch):
    if 0 <= x < GRID and 0 <= y < GRID:
        m[y][x] = ch


def _rect(m, x, y, w, h, ch):
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            _setz(m, xx, yy, ch)


def _disc(m, cx, cy, r, ch):
    for yy in range(GRID):
        for xx in range(GRID):
            if (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r:
                _setz(m, xx, yy, ch)


def _line(m, x1, y1, x2, y2, ch):
    dx, dy = abs(x2 - x1), -abs(y2 - y1)
    sx = 1 if x1 < x2 else -1
    sy = 1 if y1 < y2 else -1
    fehler = dx + dy
    while True:
        _setz(m, x1, y1, ch)
        if x1 == x2 and y1 == y2:
            break
        e2 = 2 * fehler
        if e2 >= dy:
            fehler += dy
            x1 += sx
        if e2 <= dx:
            fehler += dx
            y1 += sy


def _poly(m, punkte, ch):
    ys = [p[1] for p in punkte]
    for y in range(min(ys), max(ys) + 1):
        schnitte = []
        for i in range(len(punkte)):
            x1, y1 = punkte[i]
            x2, y2 = punkte[(i + 1) % len(punkte)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                x = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
                schnitte.append(x)
        schnitte.sort()
        for i in range(0, len(schnitte) - 1, 2):
            for x in range(int(round(schnitte[i])), int(round(schnitte[i + 1])) + 1):
                _setz(m, x, y, ch)


FORMEN = {
    # --- Recon -----------------------------------------------------------
    'nmap': [('disc', 8, 8, 7, 'o'), ('disc', 8, 8, 6, 'c'),
             ('line', 1, 8, 15, 8, 'o'), ('line', 8, 1, 8, 15, 'o'),
             ('disc', 11, 5, 1, 'h'), ('disc', 11, 5, 2, 'h')],
    'netz': [('rect', 2, 2, 2, 6, 'o'), ('rect', 12, 2, 2, 6, 'o'),
             ('rect', 3, 2, 1, 5, 'c'), ('rect', 13, 2, 1, 5, 'c'),
             ('rect', 1, 8, 14, 6, 'o'), ('rect', 2, 9, 12, 4, 'c'),
             ('disc', 4, 11, 1, 'h'), ('disc', 8, 11, 1, 'h'), ('disc', 12, 11, 1, 'h'),
             ('rect', 5, 14, 6, 1, 'd')],
    'web': [('disc', 8, 8, 7, 'o'), ('disc', 8, 8, 6, 'c'),
            ('line', 2, 8, 14, 8, 'o'), ('line', 8, 2, 8, 14, 'o'),
            ('line', 4, 3, 4, 13, 'o'), ('line', 12, 3, 12, 13, 'o'),
            ('disc', 5, 5, 1, 'h')],
    'sh': [('rect', 0, 2, 16, 12, 'o'), ('rect', 1, 3, 14, 10, 'd'),
           ('line', 4, 6, 7, 8, 'h'), ('line', 4, 10, 7, 8, 'h'),
           ('line', 9, 10, 12, 10, 'h')],
    # --- Exploit ---------------------------------------------------------
    'spl': [('disc', 7, 9, 5, 'o'), ('disc', 7, 9, 4, 'c'),
            ('disc', 5, 7, 1, 'h'), ('line', 11, 5, 13, 3, 'h'),
            ('disc', 13, 2, 1, 'h'), ('disc', 14, 2, 1, 'h')],
    'find': [('rect', 2, 2, 12, 13, 'o'), ('rect', 3, 3, 10, 11, 'w'),
             ('rect', 5, 0, 6, 3, 'o'), ('rect', 6, 1, 4, 2, 'c'),
             ('line', 4, 6, 11, 6, 'c'), ('line', 4, 9, 11, 9, 'c'),
             ('line', 4, 12, 9, 12, 'h')],
    # --- System ----------------------------------------------------------
    'read': [('rect', 2, 1, 12, 14, 'o'), ('rect', 3, 2, 10, 12, 'w'),
             ('line', 5, 5, 11, 5, 'c'), ('line', 5, 7, 11, 7, 'c'),
             ('line', 5, 9, 11, 9, 'c'), ('line', 5, 11, 8, 11, 'c'),
             ('poly', [(10, 1), (14, 5), (10, 5)], 'd')],
    'ls': [('rect', 1, 3, 7, 3, 'o'), ('rect', 1, 5, 14, 9, 'o'),
           ('rect', 2, 6, 12, 7, 'c'), ('rect', 3, 7, 10, 2, 'h'),
           ('rect', 3, 10, 10, 2, 'c')],
    'sys': [('disc', 8, 9, 7, 'o'), ('disc', 8, 9, 6, 'c'),
            ('line', 2, 9, 4, 9, 'o'), ('line', 12, 9, 14, 9, 'o'),
            ('line', 8, 3, 8, 5, 'o'), ('line', 8, 9, 11, 5, 'h'),
            ('disc', 8, 9, 1, 'o')],
    'tg': [('poly', [(1, 7), (15, 2), (9, 14), (7, 9)], 'c'),
           ('poly', [(1, 7), (15, 2), (7, 9)], 'h'),
           ('line', 7, 9, 9, 14, 'o')],
    # --- Wissen ----------------------------------------------------------
    'such': [('disc', 6, 6, 5, 'o'), ('disc', 6, 6, 4, 'c'),
             ('disc', 5, 5, 1, 'h'), ('line', 10, 10, 14, 14, 'o'),
             ('line', 11, 10, 14, 13, 'h')],
    'fakt': [('disc', 8, 6, 4, 'o'), ('disc', 8, 6, 3, 'c'),
             ('disc', 7, 5, 1, 'h'), ('rect', 6, 10, 4, 2, 'o'),
             ('rect', 6, 12, 4, 1, 'd'), ('rect', 7, 13, 2, 1, 'o'),
             ('line', 8, 0, 8, 1, 'h')],
    'aufg': [('rect', 1, 2, 14, 12, 'o'), ('rect', 2, 3, 12, 10, 'w'),
             ('rect', 3, 4, 3, 3, 'o'), ('line', 3, 5, 5, 7, 'c'),
             ('line', 5, 7, 8, 4, 'c'),
             ('rect', 3, 9, 3, 3, 'o'),
             ('line', 8, 5, 13, 5, 'c'), ('line', 8, 10, 13, 10, 'c')],
    'brf': [('rect', 1, 3, 14, 10, 'o'), ('rect', 2, 4, 12, 8, 'w'),
            ('rect', 3, 5, 5, 4, 'c'), ('line', 9, 5, 13, 5, 'c'),
            ('line', 9, 7, 13, 7, 'c'), ('line', 9, 9, 13, 9, 'c'),
            ('line', 3, 11, 13, 11, 'd')],
    # --- Stimme ----------------------------------------------------------
    'memo': [('rect', 6, 1, 5, 8, 'o'), ('rect', 7, 2, 3, 6, 'c'),
             ('rect', 7, 2, 3, 1, 'h'),
             ('line', 3, 7, 3, 10, 'o'), ('line', 13, 7, 13, 10, 'o'),
             ('line', 3, 10, 13, 10, 'o'), ('line', 8, 10, 8, 14, 'o'),
             ('line', 5, 14, 11, 14, 'o')],
    'herz': [('disc', 5, 5, 4, 'c'), ('disc', 10, 5, 4, 'c'),
             ('poly', [(1, 6), (15, 6), (8, 15)], 'c'),
             ('poly', [(9, 9), (14, 9), (8, 14)], 'd'),   # Schattenseite
             ('disc', 4, 4, 1, 'h'), ('disc', 9, 4, 1, 'h')],
    'wck': [('disc', 8, 9, 6, 'o'), ('disc', 8, 9, 5, 'c'),
            ('disc', 4, 3, 2, 'o'), ('disc', 12, 3, 2, 'o'),
            ('line', 8, 9, 8, 5, 'h'), ('line', 8, 9, 11, 10, 'h'),
            ('line', 3, 15, 5, 15, 'd'), ('line', 11, 15, 13, 15, 'd')],
}


def raster(name):
    """16x16-Matrix (list of strings) fuer ein Icon."""
    m = _leer()
    for form in FORMEN.get(name, []):
        art, args, ch = form[0], form[1:-1], form[-1]
        if art == 'rect':
            _rect(m, *args, ch)
        elif art == 'disc':
            _disc(m, *args, ch)
        elif art == 'line':
            _line(m, *args, ch)
        elif art == 'poly':
            _poly(m, args[0], ch)
    return [''.join(z) for z in m]


def punkte(name):
    """[(x, y, rolle), ...] — fertig zum Zeichnen."""
    return [(x, y, ch)
            for y, zeile in enumerate(raster(name))
            for x, ch in enumerate(zeile) if ch != '.']


if __name__ == '__main__':
    for name in FORMEN:
        print('---', name)
        for zeile in raster(name):
            print('   ' + zeile.replace('.', ' ').replace('o', '#').replace('c', 'O')
                  .replace('h', '@').replace('w', ':').replace('d', ',').replace('s', '+'))
