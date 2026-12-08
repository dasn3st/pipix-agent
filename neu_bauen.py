#!/usr/bin/env python3
"""neu_bauen.py — einen vorhandenen Bericht mit der aktuellen Vorlage neu erzeugen.

Nimmt die Markdown-Fassung als Inhalt und zieht Videos und Quellen aus der alten
HTML-Seite. So lässt sich das Layout ändern, ohne die Recherche zu wiederholen.

Aufruf:
  python3 neu_bauen.py              neuesten Bericht neu bauen
  python3 neu_bauen.py <name>       bestimmten Bericht (Teil des Dateinamens)
"""
import glob
import os
import re
import sys

import bericht

ORDNER = bericht.ORDNER


def html_von(name=None):
    dateien = sorted(glob.glob(os.path.join(ORDNER, '*.html')), key=os.path.getmtime)
    if name:
        dateien = [d for d in dateien if name in os.path.basename(d)]
    return dateien[-1] if dateien else None


def md_zum(html_pfad):
    md = html_pfad[:-5] + '.md'
    if os.path.exists(md):
        return md
    # Sonst die neueste Markdown-Datei nehmen
    alle = sorted(glob.glob(os.path.join(ORDNER, '*.md')), key=os.path.getmtime)
    return alle[-1] if alle else None


def zerlegen(md_pfad):
    """Titel, Untertitel und Inhalt aus der Markdown-Datei loesen."""
    zeilen = open(md_pfad).read().split('\n')
    titel = zeilen[0].lstrip('# ').strip()
    i = 1
    while i < len(zeilen) and not zeilen[i].strip():
        i += 1
    unter = ''
    if i < len(zeilen) and zeilen[i].startswith('*') and zeilen[i].endswith('*'):
        unter = zeilen[i].strip('*')
        i += 1
    while i < len(zeilen) and (not zeilen[i].strip() or zeilen[i].startswith('>')):
        i += 1
    return titel, unter, '\n'.join(zeilen[i:])


def verweise(roh):
    """Videos und Quellen aus der alten Seite ziehen."""
    videos, quellen = [], []
    for link in re.findall(r'href="(https?://[^"]+)"', roh):
        if 'youtube.com/watch' in link or 'youtu.be/' in link:
            if link not in videos:
                videos.append(link)
        elif 'img.youtube' not in link and link not in quellen:
            quellen.append(link)
    return videos, quellen


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else None
    alt = html_von(name)
    if not alt:
        print('Kein Bericht gefunden.')
        return 1
    roh = open(alt).read()
    videos, quellen = verweise(roh)
    md = md_zum(alt)
    titel, unter, inhalt = zerlegen(md)
    # Videos auf zehn auffuellen (dieselbe Reparatur wie im Bot)
    videos = bericht.videos_nachziehen(titel, inhalt, {'videos': len(videos)}, videos, ziel=10)
    r = bericht.bauen(titel, inhalt, unter, videos=videos, quellen=quellen)
    print('Vorlage: %s' % os.path.basename(alt))
    print('Neu:     %s' % os.path.basename(r['html']))
    print('         %d Bilder · %d Quellen · %d Videos · %d KB'
          % (r['bilder'], r['quellen'], r['videos'], os.path.getsize(r['html']) // 1024))
    return 0


if __name__ == '__main__':
    sys.exit(main())
