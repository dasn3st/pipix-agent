#!/usr/bin/env python3
"""iconbake.py — Pixelmatrizen als geglaettete PNGs backen.

Die Icons auf dem Display sind keine Bilddateien von der Stange: sie entstehen aus
den 16x16-Matrizen in pixelicons.py und werden mit LANCZOS auf die Zielgroesse
hochgerechnet. Dadurch haben sie weiche Kanten und dieselbe Anmutung wie der Rest.

Aufruf:  python3 iconbake.py herz [herz_puls]
         python3 iconbake.py --alle          (alle Formen neu backen)
"""
import os
import sys

import math

from PIL import Image, ImageColor, ImageDraw, ImageFilter

import pixelicons

HIER = os.path.dirname(os.path.abspath(__file__))

# Farbrollen je Symbol: o=Rand, c/s=Fuelle, d=Schatten, h/w=Licht
FARBEN = {
    'herz':      dict(o='#7d1b25', c='#ff6b78', d='#c31f2e', h='#ffd9dd', w='#ffeef0'),
    'herz_puls': dict(o='#8f1f2b', c='#ff95a0', d='#e0333f', h='#ffffff', w='#ffffff'),
}
GRAU = dict(o='#5c6878', c='#8e9cab', d='#6b7784', h='#c9d3dd', w='#dde5ec')

ZIELE = [
    ('icons', 40, ''),
    ('icons/28', 28, ''),
    ('icons/28', 28, '_grau'),
    ('icons_tk/studio/28', 28, ''),
    ('icons_tk/studio/26', 26, ''),
    ('icons_tk/cyberdeck/28', 28, ''),
    ('icons_tk/cyberdeck/26', 26, ''),
    ('icons_tk/studio/160', 160, ''),
]


def _herzpunkte(groesse, rand=0.06):
    """Herzkurve (x = 16 sin^3 t ...) als geschlossener Polygonzug."""
    punkte = []
    for i in range(240):
        t = 2.0 * math.pi * i / 240.0
        x = 16 * math.sin(t) ** 3
        y = (13 * math.cos(t) - 5 * math.cos(2 * t)
             - 2 * math.cos(3 * t) - math.cos(4 * t))
        punkte.append((x, y))
    xs = [p[0] for p in punkte]
    ys = [p[1] for p in punkte]
    breite = max(xs) - min(xs)
    hoehe = max(ys) - min(ys)
    rand_px = groesse * rand
    nutz = groesse - 2 * rand_px
    faktor = min(nutz / breite, nutz / hoehe)
    mx = (max(xs) + min(xs)) / 2.0
    my = (max(ys) + min(ys)) / 2.0
    return [(groesse / 2.0 + (x - mx) * faktor,
             groesse / 2.0 - (y - my) * faktor) for x, y in punkte]


def herz_vector(groesse, oben, unten, glanz=True):
    """Glattes Herz: Verlauf von oben nach unten, weicher Glanz, weiche Kanten."""
    S = groesse * 8
    maske = Image.new('L', (S, S), 0)
    ImageDraw.Draw(maske).polygon(_herzpunkte(S), fill=255)
    # Verlauf
    verlauf = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    zeichner = ImageDraw.Draw(verlauf)
    r1, g1, b1 = ImageColor.getrgb(oben)
    r2, g2, b2 = ImageColor.getrgb(unten)
    for y in range(S):
        m = y / float(S - 1)
        zeichner.line([(0, y), (S, y)],
                      fill=(int(r1 + (r2 - r1) * m), int(g1 + (g2 - g1) * m),
                            int(b1 + (b2 - b1) * m), 255))
    bild = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    bild.paste(verlauf, (0, 0), maske)
    if glanz:
        # weicher Lichtfleck oben links, nur innerhalb des Herzens
        fleck = Image.new('L', (S, S), 0)
        r = int(S * 0.11)
        ImageDraw.Draw(fleck).ellipse([int(S * 0.22), int(S * 0.24),
                                       int(S * 0.22) + 2 * r, int(S * 0.24) + 2 * r],
                                      fill=105)
        fleck = fleck.filter(ImageFilter.GaussianBlur(S * 0.035))
        hell = Image.new('RGBA', (S, S), (255, 255, 255, 255))
        bild.paste(hell, (0, 0), Image.composite(fleck, Image.new('L', (S, S), 0), maske))
    return bild.resize((groesse, groesse), Image.LANCZOS)


def kleinbild(name, farben):
    """16x16-Maske in Farbe giessen."""
    basis = name.split('_puls')[0]
    m = pixelicons.raster(basis)
    bild = Image.new('RGBA', (16, 16), (0, 0, 0, 0))
    for y, zeile in enumerate(m):
        for x, ch in enumerate(zeile):
            if ch == '.':
                continue
            wert = farben.get(ch) or farben.get('c')
            if wert:
                bild.putpixel((x, y), ImageColor.getrgb(wert) + (255,))
    return bild


def backen(name):
    """Ein Symbol in allen Groessen und Fassungen schreiben."""
    geschrieben = []
    for ordner, groesse, endung in ZIELE:
        farben = GRAU if endung == '_grau' else FARBEN.get(name)
        if not farben:
            continue
        ziel = os.path.join(HIER, ordner, '%s%s.png' % (name, endung))
        if not os.path.isdir(os.path.dirname(ziel)):
            continue
        if name.startswith('herz'):
            oben, unten = farben['c'], farben['d']
            bild = herz_vector(groesse, oben, unten)
        else:
            bild = kleinbild(name, farben).resize((groesse, groesse), Image.LANCZOS)
        bild.save(ziel)
        geschrieben.append(ziel)
    return geschrieben


if __name__ == '__main__':
    namen = sys.argv[1:]
    if not namen or namen[0] == '--alle':
        namen = [n for n in pixelicons.FORMEN if n in FARBEN]
    for n in namen:
        for pfad in backen(n):
            print('  ', os.path.relpath(pfad, HIER))
