#!/usr/bin/env python3
"""bericht.py — aus einer Recherche wird ein lesbarer Bericht.

Der Agent liefert Markdown (so schreibt er ohnehin), dieses Modul macht daraus:

  * eine Markdown-Datei zum Weiterverwenden (Notizen, Obsidian, Git)
  * eine eigenstaendige HTML-Seite im Landingpage-Stil: Titelbild-Kopf,
    Inhaltsverzeichnis, Abschnitte als Karten, Tabellen, Bilder, Video-Karten
    mit Vorschaubild, Quellen mit Domain-Namen

Kein Netz, keine Fremdbibliothek: CSS und Schriften stecken in der Datei.
Damit laesst sich der Bericht weitergeben, ohne dass etwas nachgeladen wird.

Aufruf:
  python3 bericht.py --beispiel          Beispielbericht erzeugen
  python3 bericht.py --serve             Berichte im Heimnetz anzeigen
  python3 bericht.py --liste             vorhandene Berichte auflisten
"""
import base64
import html
import json
import os
import re
import secrets
import sys
import time
import urllib.parse
import urllib.request

CONF = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
ORDNER = os.path.join(CONF, 'berichte')
PORT = int(os.environ.get('PIPIX_BERICHT_PORT') or 8789)



# --------------------------------------------------------------- Markdown
def _inline(text):
    """Fett, kursiv, Code, Link, Bild — Reihenfolge wichtig, damit nichts doppelt greift."""
    t = html.escape(text, quote=False)
    t = re.sub(r'!\[([^\]]*)\]\(([^)\s]+)\)',
               r'<img src="\2" alt="\1" loading="lazy">', t)
    t = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)',
               r'<a href="\2" target="_blank" rel="noopener">\1</a>', t)
    t = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', t)
    t = re.sub(r'(?<!\*)\*([^*\n]+)\*(?!\*)', r'<em>\1</em>', t)
    t = re.sub(r'`([^`]+)`', r'<code>\1</code>', t)
    return t


def _tabelle(zeilen):
    kopf = [z.strip() for z in zeilen[0].strip().strip('|').split('|')]
    koerper = []
    for z in zeilen[2:]:
        if not z.strip('| -'):
            continue
        koerper.append([c.strip() for c in z.strip().strip('|').split('|')])
    aus = ['<div class="tabelle"><table><thead><tr>']
    aus += ['<th>%s</th>' % _inline(k) for k in kopf]
    aus.append('</tr></thead><tbody>')
    for reihe in koerper:
        aus.append('<tr>' + ''.join('<td>%s</td>' % _inline(c) for c in reihe) + '</tr>')
    aus.append('</tbody></table></div>')
    return ''.join(aus)


def bloecke(md):
    """Markdown in Bausteine zerlegen. Jeder Baustein ist (art, inhalt)."""
    zeilen = md.replace('\r\n', '\n').split('\n')
    aus = []
    i = 0
    while i < len(zeilen):
        z = zeilen[i]
        if not z.strip():
            i += 1
            continue

        if z.strip().startswith('```'):
            i += 1
            block = []
            while i < len(zeilen) and not zeilen[i].strip().startswith('```'):
                block.append(zeilen[i])
                i += 1
            i += 1
            aus.append(('code', html.escape('\n'.join(block))))
            continue

        if z.strip().startswith('|') and i + 1 < len(zeilen) \
                and re.match(r'^\s*\|[\s:|-]+\|\s*$', zeilen[i + 1]):
            block = []
            while i < len(zeilen) and zeilen[i].strip().startswith('|'):
                block.append(zeilen[i])
                i += 1
            aus.append(('tabelle', _tabelle(block)))
            continue

        m = re.match(r'^(#{1,4})\s+(.*)$', z)
        if m:
            aus.append(('h%d' % len(m.group(1)), m.group(2).strip()))
            i += 1
            continue

        if re.match(r'^\s*(-{3,}|\*{3,})\s*$', z):
            aus.append(('trenner', ''))
            i += 1
            continue

        if z.strip().startswith('>'):
            block = []
            while i < len(zeilen) and zeilen[i].strip().startswith('>'):
                block.append(zeilen[i].strip().lstrip('>').strip())
                i += 1
            aus.append(('zitat', ' '.join(block)))
            continue

        m = re.match(r'^\s*([-*+]|\d+\.)\s+(.*)$', z)
        if m:
            art = 'ol' if m.group(1)[0].isdigit() else 'ul'
            punkte = []
            while i < len(zeilen):
                mm = re.match(r'^\s*([-*+]|\d+\.)\s+(.*)$', zeilen[i])
                if not mm:
                    break
                punkte.append(mm.group(2))
                i += 1
            aus.append((art, punkte))
            continue

        # Bild allein in einer Zeile
        mb = re.match(r'^!\[([^\]]*)\]\(([^)\s]+)\)\s*$', z.strip())
        if mb:
            aus.append(('bild', (mb.group(2), mb.group(1))))
            i += 1
            continue

        # Absatz bis zur naechsten Leerzeile
        block = []
        while i < len(zeilen) and zeilen[i].strip():
            block.append(zeilen[i].strip())
            i += 1
        aus.append(('p', ' '.join(block)))
    return aus


def _titel_saeubern(titel):
    """Eigennummerierung des Modells entfernen — wir zaehlen selbst."""
    return re.sub(r'^\s*(?:\d{1,2}[.)]|\d{1,2}\s*[-–—])\s*', '', titel).strip()


def _anker(text):
    a = re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')
    return a or 'abschnitt'


def _kurz(text, laenge=22):
    text = re.sub(r'\*+', '', text)
    return text if len(text) <= laenge else text[:laenge - 1].rstrip() + '…'


def _abschnitte(bloecke_liste):
    """Bausteine zu Abschnitten (##) zusammenfassen. Vorlauf wird 'einleitung'."""
    abschnitte = []
    aktuell = {'titel': None, 'anker': 'einleitung', 'teile': []}
    for art, inhalt in bloecke_liste:
        if art == 'h2':
            if aktuell['titel'] or aktuell['teile']:
                abschnitte.append(aktuell)
            titel = _titel_saeubern(inhalt)
            aktuell = {'titel': titel, 'anker': _anker(titel), 'teile': []}
        elif art == 'h1':
            continue
        else:
            aktuell['teile'].append((art, inhalt))
    if aktuell['titel'] or aktuell['teile']:
        abschnitte.append(aktuell)
    return abschnitte


def _befund_karten(punkte):
    """Aufzaehlung wird zum Kartenraster — nicht zur Bulletliste."""
    karten = []
    for n, p in enumerate(punkte, 1):
        m = re.match(r'^(?:\*\*|__)(.+?)(?:\*\*|__)[\s:–—-]*(.*)$', p)
        kopf, rest = (m.group(1), m.group(2)) if m else ('', p)
        if kopf:
            karten.append(
                '<div class="befund"><span class="nr">%02d</span>'
                '<h4>%s</h4><p>%s</p></div>' % (n, _inline(kopf), _inline(rest)))
        else:
            karten.append(
                '<div class="befund"><span class="nr">%02d</span><p class="nur">%s</p></div>'
                % (n, _inline(p)))
    return '<div class="befunde">%s</div>' % ''.join(karten)


def _zitat(text):
    return ('<figure class="zitat"><div class="zeichen">“</div>'
            '<blockquote>%s</blockquote></figure>' % _inline(text))


def _abschnitt_html(abschnitt, nummer, hervorheben=False, klebrig=True):
    """Einen Abschnitt als Magazin-Raster bauen: Haupttext links, Beigaben rechts."""
    haupt, seite = [], []
    for art, inhalt in abschnitt['teile']:
        if art == 'p':
            haupt.append(('<p class="lead">%s</p>' if (not haupt and not seite and nummer == 0)
                          else '<p>%s</p>') % _inline(inhalt))
        elif art in ('ul', 'ol'):
            ziel = seite if len(inhalt) <= 6 else haupt
            (seite if ziel is seite else haupt).append(_befund_karten(inhalt))
        elif art == 'tabelle':
            seite.append(inhalt)
        elif art == 'zitat':
            haupt.append(_zitat(inhalt))
        elif art == 'bild':
            pfad, alt = inhalt
            seite.append('<figure><img src="%s" alt="%s" loading="lazy">'
                         '<figcaption>%s</figcaption></figure>'
                         % (html.escape(pfad), html.escape(alt), html.escape(alt)))
        elif art == 'code':
            haupt.append('<pre><code>%s</code></pre>' % inhalt)
        elif art in ('h3', 'h4'):
            haupt.append('<h3>%s</h3>' % _inline(inhalt))
        elif art == 'trenner':
            haupt.append('<hr>')

    titel_html = ''
    if abschnitt['titel']:
        titel_html = ('<header class="kopfzeile"><span class="nr">%02d</span>'
                      '<span class="kopf-ico">%s</span>'
                      '<h2 id="%s">%s</h2></header>'
                      % (nummer + 1, icon(icon_fuer(abschnitt['titel']), 22),
                         abschnitt['anker'], _inline(abschnitt['titel'])))
    # Tabellen brauchen die volle Breite — in einer schmalen Seitenspalte
    # werden sie abgeschnitten, und eine halbe Tabelle ist schlimmer als keine.
    tabellen = [t for a, t in abschnitt['teile'] if a == 'tabelle']
    seite = [t for t in seite if not t.startswith('<div class="tabelle">')]
    if seite and haupt:
        rumpf = ('<div class="raster%s"><div class="haupt">%s</div>'
                 '<aside class="seite">%s</aside></div>'
                 % (' aside-klebrig' if klebrig else '', ''.join(haupt), ''.join(seite)))
    elif haupt:
        rumpf = '<div class="einspaltig">%s</div>' % ''.join(haupt)
    else:
        rumpf = ''
    if tabellen:
        rumpf += ''.join(tabellen)
    else:
        rumpf = '<div class="einspaltig">%s</div>' % ''.join(haupt + seite)
    klasse = 'abschnitt' + (' hervorgehoben' if hervorheben else '')
    return '<section class="%s">%s%s</section>' % (klasse, titel_html, rumpf)


VORLAGE = '''<!doctype html>
<html lang="de"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>%%TITEL%%</title>
<meta name="description" content="%%BESCHREIBUNG%%">
<meta property="og:title" content="%%TITEL%%">
<meta property="og:description" content="%%BESCHREIBUNG%%">
<style>
:root{
  --bg:#0a0d12; --bg2:#0f141b; --karte:#141a22; --karte2:#1a222c; --rand:#222b36;
  --text:#eef2f7; --leise:#93a0b0; --akzent:#4fd1a5; --akzent2:#ffc94d;
  --b:1160px; --r:18px; --s:0 1px 2px rgba(0,0,0,.4),0 16px 40px rgba(0,0,0,.30);
}
@media (prefers-color-scheme:light){
  :root{--bg:#f3f5f8; --bg2:#e9edf2; --karte:#fff; --karte2:#f6f8fa; --rand:#d9e0e8;
        --text:#0d141b; --leise:#57646f; --akzent:#0a8f6a; --akzent2:#a57500;
        --s:0 1px 2px rgba(15,23,32,.05),0 16px 36px rgba(15,23,32,.08);}
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
body{margin:0;background:var(--bg);color:var(--text);
  font:17.5px/1.72 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",sans-serif;
  -webkit-font-smoothing:antialiased}
a{color:var(--akzent);text-decoration:none}
a:hover{text-decoration:underline}
img{max-width:100%}

/* ---------- Fortschritt + Navigation ---------- */
.fortschritt{position:fixed;top:0;left:0;height:3px;width:0;z-index:80;
  background:linear-gradient(90deg,var(--akzent),var(--akzent2));transition:width .12s linear}
nav.menue{position:sticky;top:0;z-index:70;
  background:color-mix(in srgb,var(--bg) 86%,transparent);
  backdrop-filter:blur(16px) saturate(1.2);border-bottom:1px solid var(--rand)}
nav.menue .innen{max-width:var(--b);margin:0 auto;padding:12px 26px;
  display:flex;align-items:center;gap:8px}
nav.menue .marke{display:flex;align-items:center;gap:9px;font-size:11px;font-weight:800;
  letter-spacing:.17em;text-transform:uppercase;color:var(--akzent);white-space:nowrap;
  margin-right:14px}
nav.menue .marke i{width:7px;height:7px;border-radius:50%;background:var(--akzent);
  box-shadow:0 0 0 4px color-mix(in srgb,var(--akzent) 18%,transparent)}
nav.menue .knoepfe{display:flex;flex-wrap:nowrap;gap:5px;align-items:center;
  overflow-x:auto;scrollbar-width:none;min-width:0}
nav.menue .knoepfe::-webkit-scrollbar{display:none}
nav.menue a.knopf{white-space:nowrap;font-size:13px;font-weight:600;color:var(--leise);
  padding:8px 12px;border-radius:999px;border:1px solid transparent;transition:all .15s ease}
nav.menue a.knopf:hover{color:var(--text);background:var(--karte);border-color:var(--rand);
  text-decoration:none}
nav.menue a.knopf.aktiv{color:var(--text);background:var(--karte2);
  border-color:color-mix(in srgb,var(--akzent) 60%,var(--rand))}
nav.menue button.mobil{display:none;margin-left:auto;background:var(--karte);
  color:var(--text);border:1px solid var(--rand);border-radius:999px;padding:9px 16px;
  font-size:13.5px;font-weight:700;cursor:pointer;font-family:inherit}
nav.menue button.mobil::after{content:" ▾"}
nav.menue button.mobil[aria-expanded="true"]::after{content:" ▴"}

/* ---------- Kopf / Hero ---------- */
header.hero{position:relative;overflow:hidden;isolation:isolate}
header.hero .bild{position:absolute;inset:0;z-index:-2}
header.hero .bild{overflow:hidden}
header.hero .bild img{width:100%;height:100%;object-fit:cover;display:block;
  filter:blur(26px) saturate(1.25) brightness(.55);transform:scale(1.15)}
header.hero .verlauf{position:absolute;inset:0;z-index:-1;
  background:
    radial-gradient(780px 400px at 14% 6%,color-mix(in srgb,var(--akzent) 26%,transparent),transparent 72%),
    linear-gradient(180deg,rgba(6,9,13,.72) 0%,rgba(6,9,13,.80) 45%,var(--bg) 97%)}
@media (prefers-color-scheme:light){
  header.hero .verlauf{background:
    radial-gradient(780px 400px at 14% 6%,rgba(10,143,106,.22),transparent 72%),
    linear-gradient(180deg,rgba(255,255,255,.90) 0%,rgba(255,255,255,.94) 45%,var(--bg) 97%)}
}
header.hero.ohne-bild{background:
  radial-gradient(900px 420px at 8% 0%,color-mix(in srgb,var(--akzent) 18%,transparent),transparent 70%),
  radial-gradient(700px 360px at 92% 4%,color-mix(in srgb,var(--akzent2) 14%,transparent),transparent 70%)}
header.hero .innen{max-width:var(--b);margin:0 auto;padding:96px 26px 74px;position:relative}
.kicker{display:inline-flex;align-items:center;gap:10px;font-size:11.5px;font-weight:800;
  letter-spacing:.19em;text-transform:uppercase;color:var(--akzent);margin-bottom:22px}
.kicker .strich{width:30px;height:2px;background:var(--akzent);display:inline-block}
h1{font-size:clamp(32px,5.6vw,62px);line-height:1.03;letter-spacing:-.035em;
  margin:0 0 20px;font-weight:800;max-width:19ch}
.unter{color:var(--leise);font-size:clamp(16px,2vw,21px);line-height:1.55;
  margin:0 0 32px;max-width:48ch}
.chips{display:flex;flex-wrap:wrap;gap:9px}
.chip{font-size:12.5px;font-weight:600;padding:8px 15px;border-radius:999px;
  background:color-mix(in srgb,var(--karte) 80%,transparent);
  border:1px solid var(--rand);color:var(--leise);backdrop-filter:blur(6px)}
.chip b{color:var(--text);font-weight:700}

main{max-width:var(--b);margin:0 auto;padding:0 26px 40px}

/* ---------- Auf einen Blick ---------- */
.aufmacher{margin:-30px 0 60px;position:relative;z-index:2}
.aufmacher .titel{font-size:11.5px;font-weight:800;letter-spacing:.17em;
  text-transform:uppercase;color:var(--leise);margin:0 0 12px;padding-left:2px}
.aufmacher ol{list-style:none;margin:0;padding:0;display:grid;
  grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:12px;counter-reset:k}
.aufmacher li{counter-increment:k;background:var(--karte);border:1px solid var(--rand);
  border-radius:var(--r);padding:18px 20px 18px 20px;box-shadow:var(--s);
  font-size:15.5px;line-height:1.6;display:grid;grid-template-columns:auto 1fr;gap:12px;
  transition:transform .15s ease,border-color .15s ease}
.aufmacher li a{display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;
  overflow:hidden}
.aufmacher li:hover{transform:translateY(-2px);
  border-color:color-mix(in srgb,var(--akzent) 55%,var(--rand))}
.aufmacher li::before{content:counter(k,decimal-leading-zero);font-size:11px;font-weight:800;
  letter-spacing:.08em;color:var(--akzent);padding-top:4px}
.aufmacher a{color:var(--text)}

/* ---------- Abschnitte ---------- */
section.abschnitt{margin:0 0 74px;scroll-margin-top:82px;position:relative}
section.abschnitt.getoent{background:
  linear-gradient(180deg,color-mix(in srgb,var(--akzent) 4%,var(--bg2)),var(--bg2));
  border:1px solid var(--rand);border-radius:26px;
  padding:42px 38px 34px;margin-left:-38px;margin-right:-38px;box-shadow:var(--s)}
section.abschnitt.getoent .kopfzeile{border-bottom-color:
  color-mix(in srgb,var(--akzent) 25%,var(--rand))}
@media (max-width:900px){
  section.abschnitt.getoent{padding:26px 20px 22px;margin-left:-20px;margin-right:-20px;
    border-radius:20px}
}
.kopfzeile{display:grid;grid-template-columns:auto 1fr;gap:18px;align-items:start;
  margin:0 0 28px;padding-bottom:16px;border-bottom:1px solid var(--rand)}
.kopfzeile .nr{font-size:11.5px;font-weight:800;letter-spacing:.12em;color:var(--akzent);
  line-height:1.2;padding-bottom:6px}
h2{font-size:clamp(24px,3.4vw,38px);line-height:1.14;letter-spacing:-.025em;
  margin:0;font-weight:780;max-width:24ch}
.raster{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);gap:42px;
  align-items:start}
.raster.aside-klebrig aside{position:sticky;top:92px}
.einspaltig{max-width:none}
@media (min-width:1000px){
  /* Text ohne Beigaben laeuft zweispaltig — sonst bleibt rechts alles leer */
  .einspaltig{column-count:2;column-gap:54px}
  .einspaltig p,.einspaltig h3,.einspaltig ul,.einspaltig ol{break-inside:avoid}
  .einspaltig p.lead,.einspaltig .befunde,.einspaltig .tabelle,
  .einspaltig figure,.einspaltig pre,.einspaltig hr{column-span:all}
}
p{margin:0 0 19px}
p.lead{font-size:clamp(19px,2.3vw,23px);line-height:1.62;color:var(--text);
  max-width:40ch;margin-bottom:26px}
p.lead::first-letter{font-size:3.3em;line-height:.84;float:left;padding:8px 12px 0 0;
  font-weight:800;color:var(--akzent)}
h3{font-size:21px;margin:34px 0 12px;letter-spacing:-.01em}
hr{border:0;border-top:1px solid var(--rand);margin:38px 0}

/* ---------- Befund-Karten ---------- */
.befunde{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:13px;
  margin:8px 0 24px}
.befund{background:var(--karte);border:1px solid var(--rand);border-radius:16px;
  padding:18px 18px 16px;box-shadow:var(--s);
  transition:transform .15s ease,border-color .15s ease}
.befund:hover{transform:translateY(-3px);
  border-color:color-mix(in srgb,var(--akzent) 55%,var(--rand))}
.befund .nr{font-size:11px;font-weight:800;letter-spacing:.1em;color:var(--akzent)}
.befund h4{margin:7px 0 7px;font-size:16.5px;line-height:1.35}
.befund p{margin:0;font-size:14.5px;color:var(--leise);line-height:1.55}
.befund p.nur{color:var(--text);font-size:15px}

/* ---------- Tabellen ---------- */
.tabelle{margin:0 0 24px;border:1px solid var(--rand);border-radius:16px;overflow:auto;
  background:var(--karte);box-shadow:var(--s)}
table{border-collapse:collapse;width:100%;font-size:14.5px;min-width:520px}
th,td{padding:13px 16px;text-align:left;border-bottom:1px solid var(--rand);vertical-align:top}
thead th{background:var(--karte2);font-size:11.5px;letter-spacing:.09em;text-transform:uppercase;
  color:var(--leise);font-weight:700;position:sticky;top:0}
tbody tr:hover td{background:color-mix(in srgb,var(--akzent) 5%,transparent)}
tbody tr:last-child td{border-bottom:0}
td:first-child{font-weight:600}

/* ---------- Zitat ---------- */
figure.zitat{margin:32px 0;padding:30px 32px 26px;border-radius:var(--r);
  background:linear-gradient(135deg,color-mix(in srgb,var(--akzent) 11%,var(--karte)),var(--karte));
  border:1px solid color-mix(in srgb,var(--akzent) 34%,var(--rand));box-shadow:var(--s)}
figure.zitat .zeichen{font-size:70px;line-height:.55;color:var(--akzent);opacity:.45;
  font-family:Georgia,"Times New Roman",serif;margin-bottom:8px}
figure.zitat blockquote{margin:0;font-size:clamp(18px,2.2vw,22px);line-height:1.52;font-weight:500}

/* ---------- Bilder / Bildstrecke ---------- */
figure.bild{margin:26px 0}
figure.bild img{width:100%;border-radius:16px;border:1px solid var(--rand);display:block;
  box-shadow:var(--s)}
figcaption{font-size:13px;color:var(--leise);margin-top:9px;line-height:1.5}
.strecke{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin:0 0 56px;
  scroll-margin-top:82px}
.strecke figure{margin:0;position:relative;overflow:hidden;border-radius:16px;
  border:1px solid var(--rand);background:var(--karte);box-shadow:var(--s)}
.strecke figure:first-child{grid-column:1/-1}
.strecke img{width:100%;height:100%;display:block;object-fit:cover;
  aspect-ratio:16/10;transition:transform .35s ease}
.strecke figure:first-child img{aspect-ratio:16/7}
.strecke figure:hover img{transform:scale(1.03)}
.strecke figcaption{position:absolute;left:0;right:0;bottom:0;margin:0;padding:26px 16px 12px;
  background:linear-gradient(180deg,transparent,rgba(4,7,10,.82));color:#e9eef4;font-size:12.5px}
.strecke-kopf{display:flex;align-items:baseline;justify-content:space-between;gap:16px;
  margin:0 0 16px;padding-bottom:12px;border-bottom:1px solid var(--rand)}
.strecke-kopf h2{font-size:20px}
.strecke-kopf span{font-size:13px;color:var(--leise)}

.kauf{margin:0 0 52px;scroll-margin-top:82px}
.kaufgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px}
.kaufkarte{background:var(--karte);border:1px solid var(--rand);border-radius:16px;
  padding:16px 18px;box-shadow:var(--s);display:flex;flex-direction:column;gap:6px;
  transition:transform .15s ease,border-color .15s ease}
.kaufkarte:hover{transform:translateY(-2px);
  border-color:color-mix(in srgb,var(--akzent) 55%,var(--rand))}
.kaufkarte .kopf{display:flex;align-items:baseline;justify-content:space-between;gap:10px}
.kaufkarte b{font-size:15.5px;line-height:1.35}
.kaufkarte .preis{font-size:17px;font-weight:800;color:var(--akzent);white-space:nowrap}
.kaufkarte .haendler{font-size:12.5px;color:var(--leise)}
.kaufkarte .notiz{margin:2px 0 0;font-size:13px;color:var(--leise);line-height:1.5}
.kaufkarte .holen{margin-top:auto;padding-top:10px;font-size:13.5px;font-weight:700}
.ico{flex:0 0 auto;vertical-align:-3px;opacity:.92}
.kopf-ico{display:inline-flex;color:var(--akzent);padding-bottom:4px}
.kopfzeile{grid-template-columns:auto auto 1fr}
.videos-kopf h2,.strecke-kopf h2{display:flex;align-items:center;gap:9px}
.videos-kopf h2 .ico,.strecke-kopf h2 .ico{color:var(--akzent)}
.aufmacher .titel{display:flex;align-items:center;gap:8px;color:var(--akzent)}
.aufmacher .titel .ico{color:var(--akzent)}
.quellen .kopf{display:flex;align-items:center;gap:8px}
.quellen .kopf .ico{color:var(--akzent2)}
code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:.9em;
  background:var(--karte2);padding:2px 6px;border-radius:6px}
pre{background:var(--karte);border:1px solid var(--rand);border-radius:16px;
  padding:18px;overflow:auto;margin:0 0 24px;box-shadow:var(--s)}

/* ---------- Videos ---------- */
.videos-kopf{display:flex;align-items:baseline;justify-content:space-between;gap:16px;
  margin:0 0 16px;padding-bottom:12px;border-bottom:1px solid var(--rand)}
.videos-kopf h2{font-size:20px}
.videos-kopf span{font-size:13px;color:var(--leise)}
.videos{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:20px;
  margin:0 0 58px;scroll-margin-top:82px}
.video{display:flex;flex-direction:column;max-width:540px;background:var(--karte);
  border:1px solid var(--rand);
  border-radius:18px;overflow:hidden;box-shadow:var(--s);transition:transform .16s ease,border-color .16s ease}
.video:hover{transform:translateY(-3px);
  border-color:color-mix(in srgb,var(--akzent) 60%,var(--rand));text-decoration:none}
.video .bild{position:relative;aspect-ratio:16/9;background:#000;overflow:hidden}
.video .bild img{width:100%;height:100%;object-fit:cover;display:block;transition:transform .3s ease}
.video:hover .bild img{transform:scale(1.04)}
.video .play{position:absolute;inset:0;display:grid;place-items:center;
  background:linear-gradient(180deg,transparent 42%,rgba(0,0,0,.38))}
.video .play i{width:56px;height:56px;border-radius:50%;background:rgba(10,14,18,.62);
  border:2px solid rgba(255,255,255,.92);display:grid;place-items:center;
  transition:transform .16s ease,background .16s ease}
.video:hover .play i{transform:scale(1.08);background:var(--akzent)}
.video .play i::after{content:"";border-left:17px solid #fff;border-top:10px solid transparent;
  border-bottom:10px solid transparent;margin-left:5px}
.video .text{display:block;padding:15px 17px 17px}
.video .text b{display:block;font-size:15px;line-height:1.42;color:var(--text);margin-bottom:4px}
.video .text span{font-size:12.5px;color:var(--leise)}

/* ---------- Quellen ---------- */
.quellen{margin:0 0 46px;padding:30px 32px;border-radius:var(--r);
  background:linear-gradient(160deg,color-mix(in srgb,var(--akzent2) 7%,var(--karte)),var(--karte));
  border:1px solid var(--rand);box-shadow:var(--s);scroll-margin-top:82px}
.quellen .kopf{font-size:11.5px;font-weight:800;letter-spacing:.17em;text-transform:uppercase;
  color:var(--leise);margin-bottom:18px}
.quellen ol{margin:0;padding:0;list-style:none;counter-reset:q;display:grid;
  grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:12px 30px}
.quellen li{counter-increment:q;display:grid;grid-template-columns:auto 1fr;gap:10px;
  font-size:14.5px;word-break:break-word}
.quellen li::before{content:counter(q,decimal-leading-zero);font-size:11px;font-weight:800;
  color:var(--akzent);padding-top:3px}
.quellen a{color:var(--text)}
.quellen .dom{display:block;font-size:12px;color:var(--leise);margin-top:2px}

footer{border-top:1px solid var(--rand);margin-top:24px;padding:34px 26px 60px;text-align:center;
  color:var(--leise);font-size:13px}
footer b{color:var(--text)}

/* ---------- Handy ---------- */
@media (max-width:900px){
  body{font-size:16.5px;line-height:1.68}
  nav.menue .innen{padding:10px 16px;gap:0}
  nav.menue .marke{margin-right:0}
  nav.menue button.mobil{display:block}
  nav.menue .knoepfe{display:none;position:absolute;left:10px;right:10px;top:calc(100% + 8px);
    background:var(--karte);border:1px solid var(--rand);border-radius:16px;
    padding:10px;box-shadow:0 24px 48px rgba(0,0,0,.4);
    grid-template-columns:1fr 1fr;gap:8px}
  nav.menue .knoepfe.offen{display:grid}
  nav.menue a.knopf{padding:11px 12px;text-align:center;background:var(--karte2);
    border:1px solid var(--rand);font-size:13px;border-radius:12px;white-space:normal;
    line-height:1.3}
  header.hero .innen{padding:56px 18px 44px}
  h1{max-width:100%}
  main{padding:0 18px 30px}
  .aufmacher{margin:-18px 0 44px}
  .aufmacher ol{grid-template-columns:1fr;gap:9px}
  .aufmacher li{padding:15px 16px}
  .raster{grid-template-columns:1fr;gap:26px}
  .raster.aside-klebrig aside{position:static}
  section.abschnitt{margin-bottom:52px}
  .kopfzeile{gap:12px;margin-bottom:22px;padding-bottom:13px}
  .einspaltig{max-width:100%}
  p.lead{max-width:100%}
  .strecke{grid-template-columns:1fr;gap:12px}
  .strecke figure:first-child img{aspect-ratio:16/10}
  .befunde{grid-template-columns:1fr 1fr;gap:10px}
  .videos{grid-template-columns:1fr;gap:14px}
  .quellen{padding:20px 18px}
  .quellen ol{grid-template-columns:1fr}
}
@media (max-width:420px){
  .befunde{grid-template-columns:1fr}
}
@media print{
  .fortschritt,nav.menue,button.mobil{display:none}
  body{background:#fff;color:#000}
  header.hero .bild,header.hero .verlauf{display:none}
  header.hero .innen{padding:0 0 20px}
  .video .play{display:none}
  section.abschnitt,.befund,.quellen,.tabelle,.strecke figure{break-inside:avoid}
  h2{break-after:avoid}
  a{color:#000}
}
</style></head>
<body>
<div class="fortschritt" id="fortschritt"></div>
<nav class="menue"><div class="innen">
  <div class="marke"><i></i>PIpix Recherche</div>
  <button class="mobil" id="mobil" aria-expanded="false">Inhalt</button>
  <div class="knoepfe" id="knoepfe">%%MENUE%%</div>
</div></nav>
<header class="hero%%HERO_KLASSE%%">
  %%HERO_BILD%%
  <div class="verlauf"></div>
  <div class="innen">
    <div class="kicker"><span class="strich"></span>Recherche · %%DATUM%%</div>
    <h1>%%TITEL%%</h1>
    %%UNTERTITEL%%
    <div class="chips">
      <div class="chip"><b>%%ABSCHNITTE%%</b> Abschnitte</div>
      <div class="chip"><b>%%WOERTER%%</b> Wörter</div>
      <div class="chip"><b>%%LESEZEIT%%</b> Min. Lesezeit</div>
      <div class="chip"><b>%%QUELLEN_ANZAHL%%</b> Quellen</div>
      <div class="chip"><b>%%VIDEO_ANZAHL%%</b> Videos</div>
      <div class="chip">Stand %%DATUM%%</div>
    </div>
  </div>
</header>
<main>
  %%AUFMACHER%%
  %%EINLEITUNG%%
  %%STRECKE%%
  %%VIDEOS%%
  %%ABSCHNITTE_HTML%%
  %%KAUF%%
  %%QUELLEN%%
</main>
<footer>Erstellt von <b>PIpix</b> am %%DATUM_LANG%% · eine eigenständige Seite, ohne externe Dateien</footer>
<script>
(function(){
  var balken=document.getElementById('fortschritt');
  function stand(){
    var h=document.documentElement;
    var p=h.scrollTop/Math.max(1,h.scrollHeight-h.clientHeight);
    balken.style.width=Math.min(100,Math.max(0,p*100))+'%';
  }
  addEventListener('scroll',stand,{passive:true});addEventListener('resize',stand);stand();

  var knopf=document.getElementById('mobil'), fach=document.getElementById('knoepfe');
  if(knopf&&fach){
    knopf.addEventListener('click',function(){
      var offen=fach.classList.toggle('offen');
      knopf.setAttribute('aria-expanded',offen?'true':'false');
      knopf.textContent=offen?'Schließen':'Inhalt';
    });
    fach.addEventListener('click',function(e){
      if(e.target.tagName==='A'){
        fach.classList.remove('offen');
        knopf.setAttribute('aria-expanded','false');
        knopf.textContent='Inhalt';
      }
    });
  }

  var knoepfe=[].slice.call(document.querySelectorAll('#knoepfe a.knopf'));
  var ziele=knoepfe.map(function(k){return document.querySelector(k.getAttribute('href'));});
  if('IntersectionObserver' in window){
    var b=new IntersectionObserver(function(es){
      es.forEach(function(e){
        if(!e.isIntersecting)return;
        knoepfe.forEach(function(k){k.classList.remove('aktiv');});
        var i=ziele.indexOf(e.target);
        if(i>=0)knoepfe[i].classList.add('aktiv');
      });
    },{rootMargin:'-45% 0px -50% 0px'});
    ziele.forEach(function(z){if(z)b.observe(z);});
  }
})();
</script>
</body></html>'''


# ------------------------------------------------------------ Bilder
def _og_bild(seite):
    """Vorschaubild einer Seite aus den Metadaten holen."""
    try:
        anfrage = urllib.request.Request(seite, headers={'User-Agent': 'Mozilla/5.0 PIpix'})
        with urllib.request.urlopen(anfrage, timeout=8) as a:
            roh = a.read(400000).decode('utf-8', 'replace')
        for muster in (r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)',
                       r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image',
                       r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)'):
            m = re.search(muster, roh, re.I)
            if m:
                bild = html.unescape(m.group(1).strip())
                if bild.startswith('//'):
                    bild = 'https:' + bild
                if bild.startswith('http'):
                    return bild
    except Exception:
        pass
    return ''


def _bild_daten(url, breite=1100, guete=72):
    """Bild laden, verkleinern und als data:-URI zurueckgeben (Seite bleibt eigenstaendig)."""
    try:
        anfrage = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 PIpix'})
        with urllib.request.urlopen(anfrage, timeout=12) as a:
            roh = a.read(4 * 1024 * 1024)
    except Exception:
        return ''
    try:
        from PIL import Image
        import io
        bild = Image.open(io.BytesIO(roh)).convert('RGB')
        # Logos und weisse Flaechen aussortieren: sie sehen als Foto wie ein
        # leerer Kasten aus und machen die Seite unruhig.
        klein = bild.resize((40, 40))
        punkte = list(klein.getdata())
        hell = sum(1 for q in punkte if sum(q) / 3.0 > 222)
        if hell > len(punkte) * 0.55:
            return ''
        farben = {(q[0] // 32, q[1] // 32, q[2] // 32) for q in punkte}
        if len(farben) < 6:
            return ''
        if bild.width > breite:
            hoehe = int(bild.height * breite / bild.width)
            bild = bild.resize((breite, hoehe), Image.LANCZOS)
        puffer = io.BytesIO()
        bild.save(puffer, 'JPEG', quality=guete, optimize=True)
        roh = puffer.getvalue()
        typ = 'image/jpeg'
    except Exception:
        typ = 'image/png' if roh[:4] == b'\x89PNG' else 'image/jpeg'
    if len(roh) > 900 * 1024:
        return ''
    return 'data:%s;base64,%s' % (typ, base64.b64encode(roh).decode('ascii'))

def _menue(abschnitte, hat_videos, hat_quellen, hat_strecke, hat_kauf=False):
    knoepfe = []
    for a in abschnitte[:6]:
        if not a['titel']:
            continue
        knoepfe.append((a['anker'], _kurz(a['titel'], 14)))
    if hat_kauf:
        knoepfe.append(('kauf', 'Preise'))
    if hat_videos:
        knoepfe.append(('videos', 'Videos'))
    if hat_strecke:
        knoepfe.append(('strecke', 'Bilder'))
    if hat_quellen:
        knoepfe.append(('quellen', 'Quellen'))
    return ''.join('<a class="knopf" href="#%s">%s</a>' % (html.escape(z), html.escape(t))
                   for z, t in knoepfe[:9])


def _nur_text(md, laenge=260):
    """Markdown-Zeichen raus: Links behalten nur ihren Titel. Gekuerzt wird an der Wortgrenze."""
    t = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', md)
    t = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', t)
    t = re.sub(r'\[([^\]]*)\]\(\S*…?$', r'\1 …', t)
    t = re.sub(r'https?://\S+?(?=[).,;:]*(?:\s|$))', '', t)
    t = re.sub(r'[*`]|__', '', t)
    t = re.sub(r'\(\s*\)', '', t)
    t = re.sub(r'\s+([.,;:])', r'\1', re.sub(r'\s+', ' ', t)).strip()
    return t if len(t) <= laenge else t[:laenge].rsplit(' ', 1)[0].rstrip(' ,;:(') + ' …'


def _aufmacher(abschnitte):
    """Auf einen Blick: die Kernsätze aller Abschnitte als Karten."""
    karten = []
    for a in abschnitte:
        for art, inhalt in a['teile']:
            if art == 'p':
                karten.append('<li><a href="#%s">%s</a></li>'
                              % (a['anker'], html.escape(_nur_text(inhalt))))
                break
    if len(karten) < 2:
        return ''
    return ('<div class="aufmacher"><div class="titel">Auf einen Blick</div>'
            '<ol>%s</ol></div>' % ''.join(karten))


def _abschnitte_html(abschnitte, mit_aside=True):
    """Abschnitte der Reihe nach; Beigaben-Spalte klebt beim Scrollen."""
    teile = []
    for n, a in enumerate(abschnitte):
        stueck = _abschnitt_html(a, n, klebrig=mit_aside)
        if n % 2 == 1:
            stueck = stueck.replace('class="abschnitt', 'class="abschnitt getoent', 1)
        teile.append(stueck)
    return ''.join(teile)


def _strecke(bilder):
    """Bildstrecke: erstes Bild gross, die uebrigen im Raster."""
    if not bilder:
        return ''
    figuren = []
    for daten, beschriftung in bilder:
        figuren.append('<figure><img src="%s" alt="%s" loading="lazy">%s</figure>'
                       % (daten, html.escape(beschriftung or ''),
                          ('<figcaption>%s</figcaption>' % html.escape(beschriftung))
                          if beschriftung else ''))
    return ('<div class="strecke-kopf" id="strecke"><h2>' + icon('bild', 18) +
            ' Bilder</h2><span>%d Aufnahmen</span></div><section class="strecke">%s</section>'
            % (len(bilder), ''.join(figuren)))


def _video_html(videos):
    if not videos:
        return ''
    karten = []
    for vid, link, titel in videos:
        karten.append(
            '<a class="video" href="%s" target="_new" rel="noopener">'
            '<span class="bild"><img src="https://img.youtube.com/vi/%s/hqdefault.jpg" '
            'alt="%s" loading="lazy"><span class="play"><i></i></span></span>'
            '<span class="text"><b>%s</b><span>%s</span></span></a>'
            % (html.escape(link), vid, html.escape(titel or 'Video'),
               html.escape(titel or 'Video'),
               html.escape(VIDEO_TEXT.get(vid) or 'Video auf YouTube ansehen')))
    return ('<div class="videos-kopf" id="videos"><h2>' + icon('play', 18) +
            ' Videos zum Thema</h2><span>%d gefunden</span></div>'
            '<section class="videos">%s</section>'
            % (len(videos), ''.join(karten)))


def _kauf_html(kauf):
    """Bezugsquellen: Preis, Haendler und direkter Link als Karten."""
    if not kauf:
        return ''
    karten = []
    for e in kauf:
        if not isinstance(e, dict):
            continue
        name = str(e.get('name') or e.get('produkt') or '').strip()
        preis = str(e.get('preis') or '').strip()
        haendler = str(e.get('haendler') or e.get('laden') or '').strip()
        url = str(e.get('url') or '').strip()
        hinweis = str(e.get('hinweis') or e.get('notiz') or '').strip()
        if not name:
            continue
        knopf = ('<a class="holen" href="%s" target="_blank" rel="noopener">Ansehen ↗</a>'
                 % html.escape(url)) if url else ''
        karten.append(
            '<div class="kaufkarte"><div class="kopf"><b>%s</b>%s</div>%s%s%s</div>'
            % (html.escape(name),
               ('<span class="preis">%s</span>' % html.escape(preis)) if preis else '',
               ('<div class="haendler">%s</div>' % html.escape(haendler)) if haendler else '',
               ('<p class="notiz">%s</p>' % html.escape(hinweis)) if hinweis else '',
               knopf))
    if not karten:
        return ''
    return ('<section class="kauf" id="kauf"><div class="strecke-kopf"><h2>' +
            icon('preis', 18) + ' Preise &amp; Bezugsquellen</h2>'
            '<span>%d Angebote</span></div><div class="kaufgrid">%s</div></section>'
            % (len(karten), ''.join(karten)))


def _quellen_html(quellen):
    if not quellen:
        return ''
    eintraege = []
    for q in quellen:
        eintraege.append('<li><span><a href="%s" target="_blank" rel="noopener">%s</a>'
                         '<span class="dom">%s</span></span></li>'
                         % (html.escape(q), html.escape(q), html.escape(_domain(q))))
    return ('<section class="quellen" id="quellen"><div class="kopf">' +
            icon('link', 15) + ' Quellen · %d</div><ol>%s</ol></section>'
            % (len(quellen), ''.join(eintraege)))


# ------------------------------------------------------------- Icons (SVG)
# Eigene Linien-Icons im Lucide-Stil: 24x24, 1.6 px Strich, runde Enden.
# Keine Emojis, keine externen Dateien — sie erben die Textfarbe des Bereichs.
ICONS = {
    'lupe': '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4.3-4.3"/>',
    'waage': '<path d="M12 3v18"/><path d="M5 7h14"/><path d="M7 7l-3 6h6z"/>'
             '<path d="M17 7l-3 6h6z"/><path d="M7 21h10"/>',
    'preis': '<path d="M20.6 13.4l-7.2 7.2a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8z"/>'
             '<circle cx="7.5" cy="7.5" r="1.4"/>',
    'play': '<circle cx="12" cy="12" r="9"/><path d="M10 8.5l6 3.5-6 3.5z"/>',
    'bild': '<rect x="3" y="4" width="18" height="16" rx="2"/>'
            '<circle cx="8.5" cy="9.5" r="1.6"/><path d="M4 17l5-5 4 4 3-3 4 4"/>',
    'link': '<path d="M10 13a5 5 0 0 0 7 0l2-2a5 5 0 0 0-7-7l-1 1"/>'
            '<path d="M14 11a5 5 0 0 0-7 0l-2 2a5 5 0 0 0 7 7l1-1"/>',
    'schild': '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>'
              '<path d="M9 12l2 2 4-4"/>',
    'blitz': '<path d="M13 2L4.5 13.5H11l-1 8.5 8.5-11.5H12z"/>',
    'chip': '<rect x="7" y="7" width="10" height="10" rx="2"/>'
            '<path d="M10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4"/>',
    'cloud': '<path d="M7 18a4 4 0 0 1 0-8 6 6 0 0 1 11.5-1.5A3.5 3.5 0 0 1 18 18z"/>',
    'globus': '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/>'
              '<path d="M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18"/>',
    'check': '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.8 2.8L16.5 9"/>',
    'warnung': '<path d="M12 4l9 16H3z"/><path d="M12 10v4"/><path d="M12 17.5v.5"/>',
    'uhr': '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    'dokument': '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>'
                '<path d="M9 12h6M9 16h6"/>',
    'server': '<rect x="3" y="4" width="18" height="7" rx="2"/>'
              '<rect x="3" y="13" width="18" height="7" rx="2"/>'
              '<path d="M7 7.5h.01M7 16.5h.01"/>',
    'liste': '<path d="M8 6h13M8 12h13M8 18h13"/><path d="M3.5 6l1.2 1.2L7 5"/>'
             '<path d="M3.5 12l1.2 1.2L7 11"/><path d="M3.5 18l1.2 1.2L7 17"/>',
    'pfeil': '<path d="M4 12h14"/><path d="M13 6l6 6-6 6"/>',
}

ICON_REGELN = (
    (r'kost|preis|geld|teuer|budget|abo|euro|dollar|gebuehr|gebühr', 'preis'),
    (r'vergleich|gegenueber|gegenüber|vs|unterschied', 'waage'),
    (r'empfehlung|fazit|entscheidung|fuer wen|für wen|welcher|geeignet|richtige', 'check'),
    (r'video', 'play'),
    (r'quelle|link|literatur', 'link'),
    (r'bild|foto|grafik', 'bild'),
    (r'datenschutz|recht|dsgvo|sicherheit|risiko', 'schild'),
    (r'schnell|geschwindigkeit|latenz|tempo|performance', 'blitz'),
    (r'hardware|lokal|server|geraet|gerät|raspberry|pi|chip', 'chip'),
    (r'cloud|api|anbieter|plattform', 'cloud'),
    (r'china|markt|global|laender|länder|region', 'globus'),
    (r'zukunft|ausblick|trend|entwicklung', 'pfeil'),
    (r'methode|vorgehen|recherche|wie ich', 'lupe'),
    (r'zeit|dauer|monat|jahr', 'uhr'),
)


def icon(name, groesse=20):
    """Inline-SVG. Erbt die Textfarbe, skaliert mit der Schrift, kein Netz noetig."""
    pfad = ICONS.get(name) or ICONS['dokument']
    return ('<svg class="ico" viewBox="0 0 24 24" width="%d" height="%d" aria-hidden="true" '
            'fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" '
            'stroke-linejoin="round">%s</svg>' % (groesse, groesse, pfad))


def icon_fuer(text):
    """Passendes Icon aus dem Titel ableiten."""
    t = str(text).lower()
    for muster, name in ICON_REGELN:
        if re.search(muster, t):
            return name
    return 'dokument'


# ------------------------------------------------------------------ Helfer
def _slug(titel):
    s = titel.lower()
    for alt, neu in (('ä', 'ae'), ('ö', 'oe'), ('ü', 'ue'), ('ß', 'ss')):
        s = s.replace(alt, neu)
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-')
    return (s or 'bericht')[:60]


def _oembed_titel(vid, cache=None):
    """Titel eines Videos direkt bei YouTube holen — leichtgewichtig, ohne API-Schluessel."""
    cache = cache if cache is not None else VIDEO_TITEL
    if vid in cache and cache[vid]:
        return cache[vid]
    try:
        adresse = 'https://www.youtube.com/oembed?format=json&url=' \
                  'https://www.youtube.com/watch?v=%s' % vid
        anfrage = urllib.request.Request(adresse, headers={'User-Agent': 'Mozilla/5.0 PIpix'})
        with urllib.request.urlopen(anfrage, timeout=8) as a:
            daten = json.load(a)
        titel = str(daten.get('title') or '')[:120]
        if titel:
            cache[vid] = titel
        return titel
    except Exception:
        return ''


def _video_id(link):
    m = re.search(r'(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})', link or '')
    return m.group(1) if m else ''


def _domain(link):
    try:
        return urllib.parse.urlparse(link).netloc.replace('www.', '')
    except Exception:
        return link


def _woerter(text):
    return len(re.findall(r'[A-Za-zÄÖÜäöüß0-9][A-Za-zÄÖÜäöüß0-9\-]*', text))


def _lesezeit(text):
    woerter = len(re.findall(r'\w+', text))
    return max(1, int(round(woerter / 200.0)))


def _anzahl_abschnitte(md):
    return len(re.findall(r'^##\s+', md, flags=re.M))


def _videos_finden(md, videos):
    gefunden = []
    for v in (videos or []):
        vid = _video_id(v)
        if vid and vid not in [x[0] for x in gefunden]:
            gefunden.append((vid, v, VIDEO_TITEL.get(vid, '')))
    # Titel fuer nackte Links nachschlagen (der Agent liefert oft nur URLs)
    for n, (vid, link, titel) in enumerate(gefunden):
        if not titel:
            gefunden[n] = (vid, link, _oembed_titel(vid))

    # Jedes Video gegen das Thema pruefen — auch die vom Modell gelieferten.
    # Bei "Modell" findet YouTube sonst Modellbau, bei "Saetzen" Fitness.
    # Themenwoerter NUR aus den Abschnittsueberschriften — aus dem Fliesstext
    # kommen Woerter wie "Aufbau" oder "Haus", die jedes Fremdvideo passieren lassen.
    ueberschriften = re.findall(r'^##\s+(.+)$', md, re.M)
    woerter = _themenwoerter(' '.join(ueberschriften)) if ueberschriften else _themenwoerter(md)
    if woerter:
        # 1) Fremdthemen immer aussperren (Muskelaufbau, LARP, Modellbau)
        ohne_sperre = [v for v in gefunden if not _gesperrt(v[2])]
        # 2) Zusaetzlich am Thema messen — aber nur, wenn genug uebrig bleibt.
        #    Englische Titel ("LLM API Pricing") tragen keine deutschen Themenwoerter.
        mit_thema = [v for v in ohne_sperre if _passt_zum_thema(v[2], '', woerter)]
        gefunden = mit_thema if len(mit_thema) >= 3 else ohne_sperre
    for m in re.finditer(r'\[([^\]]+)\]\((https?://[^)\s]+)\)', md):
        titel, link = m.group(1), m.group(2)
        vid = _video_id(link)
        if vid and vid not in [x[0] for x in gefunden]:
            gefunden.append((vid, link, titel))
    return gefunden


# ------------------------------------------------------------------ Bauen
AUTOMATIK = False      # setzt der Bot waehrend eines Plan-Laufs: solche Berichte heissen auto-...
PROJEKT = ''           # setzt der Bot: Berichte gehoeren dann zu diesem Projekt
GLEICH_STUNDEN = 24    # so lange ueberschreibt derselbe Titel seine eigene Datei, statt eine neue anzulegen


def _zuordnung():
    try:
        with open(os.path.join(os.path.dirname(ORDNER), 'berichte_projekt.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _dateiname(ziel, titel):
    """Nachbessern darf keine Kopien erzeugen: gleicher Titel in kurzer Zeit = gleiche Datei."""
    praefix = 'auto-' if AUTOMATIK else ''
    muster = re.compile(r'^%s\d{8}-\d{4}-%s\.md$' % (praefix, re.escape(_slug(titel))))
    try:
        alte = sorted(n for n in os.listdir(ziel) if muster.match(n)
                      and _zuordnung().get(n[:-3], '') == PROJEKT and time.time() - os.path.getmtime(os.path.join(ziel, n)) < GLEICH_STUNDEN * 3600)
    except OSError:
        alte = []
    return alte[-1][:-3] if alte else '%s%s-%s' % (praefix, time.strftime('%Y%m%d-%H%M'), _slug(titel))


def bauen(titel, inhalt, untertitel='', videos=None, quellen=None, bilder=None,
          ordner=None, mit_bildern=True, kauf=None, video_text=None, rubrik=None, name=None):
    """Markdown ablegen und die HTML-Fassung dazu erzeugen.

    bilder: Liste von Links oder (Link, Beschriftung). Fehlen sie, werden die
    Vorschaubilder der Quellen geholt — damit die Seite nicht nur Text ist."""
    ziel = ordner or ORDNER
    os.makedirs(ziel, exist_ok=True)
    name = name or _dateiname(ziel, titel)                # fester Name = wird ueberschrieben
    if PROJEKT and ziel == ORDNER:
        zu = _zuordnung()
        zu[name] = PROJEKT
        with open(os.path.join(os.path.dirname(ORDNER), 'berichte_projekt.json'), 'w', encoding='utf-8') as f:
            json.dump(zu, f, ensure_ascii=False)
    pfad_md = os.path.join(ziel, name + '.md')
    pfad_html = os.path.join(ziel, name + '.html')

    for vid, text in (video_text or {}).items():
        if text:
            VIDEO_TEXT[vid] = str(text)[:200]
    gefundene_videos = _videos_finden(inhalt, videos)
    quellen = list(quellen or [])
    for m in re.finditer(r'\((https?://[^)\s]+)\)', inhalt):
        if m.group(1) not in quellen:
            quellen.append(m.group(1))

    # --- Bilder sammeln: erst die ausdruecklichen, dann die der Quellen
    roh = []
    for b in (bilder or []):
        if isinstance(b, (list, tuple)):
            roh.append((b[0], b[1] if len(b) > 1 else ''))
        else:
            roh.append((b, ''))
    if mit_bildern and len(roh) < 4:
        for q in quellen[:14]:          # mehr Quellen probieren, nicht nur vier
            if len(roh) >= 4:
                break
            if any(q == r[0] for r in roh):
                continue
            treffer = _og_bild(q)
            if treffer and not any(treffer == r[0] for r in roh):
                roh.append((treffer, _domain(q)))

    eingebettet = []
    for link, beschriftung in roh[:4]:
        daten = _bild_daten(link)
        if daten:
            eingebettet.append((daten, beschriftung))

    hero_bild = ('<div class="bild"><img src="%s" alt=""></div>' % eingebettet[0][0]
                 if eingebettet else '')
    strecke = _strecke(eingebettet[1:]) if len(eingebettet) > 2 else ''

    abschnitte = _abschnitte(bloecke(inhalt))
    mit_titel = [a for a in abschnitte if a['titel']]
    ohne_titel = [a for a in abschnitte if not a['titel']]

    seite = VORLAGE
    ersetzungen = {
        'TITEL': html.escape(titel),
        'BESCHREIBUNG': html.escape(untertitel or titel),
        'UNTERTITEL': ('<p class="unter">%s</p>' % html.escape(untertitel)) if untertitel else '',
        'DATUM': time.strftime('%d.%m.%Y'),
        'DATUM_LANG': time.strftime('%d.%m.%Y um %H:%M'),
        'ABSCHNITTE': str(len(mit_titel)),
        'WOERTER': ('%d' % _woerter(inhalt)).replace('000', '.000') if _woerter(inhalt) < 1000
                   else '{:,}'.format(_woerter(inhalt)).replace(',', '.'),
        'LESEZEIT': str(_lesezeit(inhalt)),
        'QUELLEN_ANZAHL': str(len(quellen)),
        'VIDEO_ANZAHL': str(len(gefundene_videos)),
        'MENUE': _menue(mit_titel, bool(gefundene_videos), bool(quellen), bool(strecke),
                        bool(kauf)),
        'HERO_KLASSE': '' if hero_bild else ' ohne-bild',
        'HERO_BILD': hero_bild,
        'AUFMACHER': _aufmacher(mit_titel),
        'EINLEITUNG': _abschnitte_html(ohne_titel),
        'STRECKE': strecke,
        'VIDEOS': _video_html(gefundene_videos),
        'ABSCHNITTE_HTML': _abschnitte_html(mit_titel),
        'KAUF': _kauf_html(kauf),
        'QUELLEN': _quellen_html(quellen),
    }
    for k, v in ersetzungen.items():
        seite = seite.replace('%%' + k + '%%', v)

    if rubrik:          # eigene Rubrik statt "Recherche", ohne leere Quellen-/Video-Zaehler
        r = html.escape(rubrik)
        seite = seite.replace('PIpix Recherche</div>', 'PIpix %s</div>' % r)
        seite = seite.replace('<span class="strich"></span>Recherche ·', '<span class="strich"></span>%s ·' % r)
        for leer in ('<div class="chip"><b>0</b> Quellen</div>', '<div class="chip"><b>0</b> Videos</div>'):
            seite = seite.replace(leer, '')

    kopf_md = '# %s\n\n' % titel
    if untertitel:
        kopf_md += '*%s*\n\n' % untertitel
    kopf_md += '> Erstellt am %s von PIpix\n\n' % time.strftime('%d.%m.%Y um %H:%M')
    with open(pfad_md, 'w') as f:
        f.write(kopf_md + inhalt)
    with open(pfad_html, 'w') as f:
        f.write(seite)
    os.chmod(pfad_html, 0o644)

    return {'md': pfad_md, 'html': pfad_html, 'name': name,
            'videos': len(gefundene_videos), 'quellen': len(quellen),
            'bilder': len(eingebettet), 'woerter': _woerter(inhalt),
            'kauf': len(kauf or [])}


def entwurf_ordner():
    """Hier liegt ein Bericht, bis er geprueft ist. Nichts daraus erscheint unter „Ergebnisse“."""
    d = os.path.join(CONF, 'bericht-entwuerfe')
    os.makedirs(d, mode=0o700, exist_ok=True)
    for n in os.listdir(d):
        p = os.path.join(d, n)
        if os.path.isfile(p) and time.time() - os.path.getmtime(p) > 7 * 86400:
            os.unlink(p)
    return d


def entwurf_sichern(titel, inhalt):
    with open(os.path.join(entwurf_ordner(), _slug(titel) + '-entwurf.md'), 'w', encoding='utf-8') as f:
        f.write(inhalt)


def freigeben(r, titel):
    """Geprueften Entwurf veroeffentlichen. Erst ab hier sieht ihn der Mensch."""
    os.makedirs(ORDNER, exist_ok=True)
    name = _dateiname(ORDNER, titel)
    ziel = {art: os.path.join(ORDNER, name + '.' + art) for art in ('md', 'html')}
    if PROJEKT:
        zu = _zuordnung()
        zu[name] = PROJEKT
        with open(os.path.join(os.path.dirname(ORDNER), 'berichte_projekt.json'), 'w', encoding='utf-8') as f:
            json.dump(zu, f, ensure_ascii=False)
    for art in ziel:
        os.replace(r[art], ziel[art])
    return dict(r, name=name, **ziel)


def vorpruefung(inhalt, quellen=None, videos=None):
    """Kennzahlen aus dem Text allein, ohne Netz und ohne Seite: reicht, um vor dem Bauen zu urteilen."""
    alle = set(quellen or []) | set(re.findall(r'\((https?://[^)\s]+)\)', inhalt))
    return {'woerter': _woerter(inhalt), 'quellen': len(alle), 'videos': len(videos or []), 'bilder': None}


def _titel_aus_md(pfad):
    """Echten Titel aus der Markdown-Fassung lesen, sonst aus dem Dateinamen."""
    try:
        with open(os.path.splitext(pfad)[0] + '.md') as f:
            erste = f.readline().strip()
        if erste.startswith('#'):
            return erste.lstrip('# ').strip()
    except Exception:
        pass
    return os.path.splitext(os.path.basename(pfad))[0].split('-', 2)[-1].replace('-', ' ')


QUALITAET = os.path.join(CONF, 'qualitaet.json')


def protokoll(ergebnis, maengel=None, hinweise=None, titel='', anlaeufe=0, videos_falsch=0):
    """Haelt fest, wie ein Bericht geworden ist — damit der Agent daraus lernt.

    Der Agent bekommt diese Zahlen beim naechsten Lauf vorgehalten. Ohne
    Rueckmeldung ueber die eigenen Fehler lernt kein Modell etwas."""
    woerter = int(ergebnis.get('woerter') or 0)
    quellen = int(ergebnis.get('quellen') or 0)
    eintrag = {
        'ts': time.time(),
        'zeit': time.strftime('%d.%m. %H:%M'),
        'titel': str(titel)[:80],
        'woerter': woerter,
        'quellen': quellen,
        'belegdichte': (woerter // quellen) if quellen else 0,
        'videos': int(ergebnis.get('videos') or 0),
        'videos_falsch': int(videos_falsch or 0),
        'bilder': int(ergebnis.get('bilder') or 0),
        'bezugsquellen': int(ergebnis.get('kauf') or 0),
        'anlaeufe': int(anlaeufe or 0),
        'maengel': [str(m)[:120] for m in (maengel or [])][:4],
    }
    try:
        daten = json.load(open(QUALITAET)) if os.path.exists(QUALITAET) else []
        if not isinstance(daten, list):
            daten = []
        daten.append(eintrag)
        with open(QUALITAET + '.neu', 'w') as f:
            json.dump(daten[-50:], f, ensure_ascii=False, indent=1)
        os.replace(QUALITAET + '.neu', QUALITAET)
    except Exception:
        pass
    return eintrag


def bewertung_text():
    """Was der Mensch von den letzten Ergebnissen haelt."""
    try:
        with open(os.path.join(os.path.dirname(QUALITAET), 'bewertungen.json'), encoding='utf-8') as f:
            l = sorted(json.load(f).values(), key=lambda b: b.get('ts', 0))[-20:]
        if not l:
            return ''
        zeilen = ['BEWERTUNG DURCH DEN MENSCHEN (1-5 Sterne, Schnitt %.1f aus %d). Mach mehr wie bei den guten, '
                  'aendere etwas bei den schwachen:' % (sum(b['sterne'] for b in l) / len(l), len(l))]
        for wort, passt in (('gut', lambda n: n >= 4), ('schwach', lambda n: n <= 2)):
            titel = [str(b.get('titel', ''))[:80] for b in l if passt(b['sterne'])][-3:]
            if titel:
                zeilen.append('- %s: %s' % (wort, '; '.join(titel)))
        return '\n'.join(zeilen)
    except Exception:
        return ''


def erfahrung_text(anzahl=3):
    """Die letzten Berichte als Selbstkontrolle — das bekommt der Agent zu lesen."""
    try:
        daten = json.load(open(QUALITAET))
    except Exception:
        return ''
    if not isinstance(daten, list) or not daten:
        return ''
    zeilen = []
    for e in daten[-anzahl:]:
        schlecht = []
        if e.get('belegdichte', 0) > 220:
            schlecht.append('Belegdichte schwach (1 Quelle je %d Woerter)' % e['belegdichte'])
        if e.get('videos_falsch'):
            schlecht.append('%d unpassende Videos' % e['videos_falsch'])
        if e.get('anlaeufe', 0) > 2:
            schlecht.append('%d Anlaeufe noetig' % e['anlaeufe'])
        if e.get('bilder', 0) == 0:
            schlecht.append('kein Bild')
        zeilen.append('- %s: %d Woerter, %d Quellen (1 je %d), %d Videos%s'
                      % (e.get('zeit', '?'), e.get('woerter', 0), e.get('quellen', 0),
                         e.get('belegdichte', 0), e.get('videos', 0),
                         (' — ' + '; '.join(schlecht)) if schlecht else ''))
    letzte = daten[-1]
    lehre = ''
    if letzte.get('belegdichte', 0) > 220:
        lehre = ('Beim letzten Mal war die Belegdichte zu schwach. Jeder Absatz braucht eine '
                 'Quelle — lieber kuerzer und belegt als lang und duenn.')
    elif letzte.get('videos_falsch'):
        lehre = ('Beim letzten Mal passten mehrere Videos nicht zum Thema. Pruefe jeden Titel, '
                 'bevor du ihn aufnimmst.')
    return ('DEINE LETZTEN BERICHTE (Selbstkontrolle, gemessen):\n%s\n%s'
            % ('\n'.join(zeilen), lehre))


WOERTER_JE_QUELLE = 350


def pruefen(ergebnis, titel, inhalt, kauf=None):
    """Prueft einen fertigen Bericht gegen die Qualitaetsvorgaben.

    Rueckgabe: (maengel, hinweise) — Maengel muessen behoben werden,
    Hinweise sind Kaution (z.B. wenn es zu einem Thema einfach kein Video gibt)."""
    maengel, hinweise = [], []
    woerter = ergebnis.get('woerter') or _woerter(inhalt)
    abschnitte = _anzahl_abschnitte(inhalt)
    if woerter < 1800:
        maengel.append('Zu kurz: %d Woerter (mindestens 1800). Ein Absatz je Weg mit '
                       'Was, Kosten, Fuer wen, Grenzen.' % woerter)
    elif woerter < 2500:
        hinweise.append('%d Woerter — kompakt, aber ausreichend. Nicht aufblaehen.' % woerter)
    if abschnitte < 6:
        maengel.append('Nur %d Abschnitte (mindestens 6).' % abschnitte)
    if not ergebnis.get('quellen'):
        maengel.append('Keine Quellen. Jede Behauptung braucht einen Link.')
    elif woerter > WOERTER_JE_QUELLE * ergebnis['quellen']:
        maengel.append('Zu duenn belegt: %d Quellen fuer %d Woerter (hoechstens %d Woerter je Quelle).'
                       % (ergebnis['quellen'], woerter, WOERTER_JE_QUELLE))
    elif ergebnis['quellen'] < 5:
        hinweise.append('Nur %d Quellen — fuer einen Vergleich duerften es mehr sein.'
                        % ergebnis['quellen'])
    if not ergebnis.get('videos'):
        hinweise.append('Keine Videos — werden im eigenen Durchgang ergaenzt.')
    elif ergebnis['videos'] < 6:
        hinweise.append('Nur %d Videos — angestrebt sind zehn. Such mit anderen Begriffen '
                        'weiter (Geraet, Hersteller, Test, Vergleich).' % ergebnis['videos'])
    if ergebnis.get('bilder', 0) == 0:
        hinweise.append('Keine Bilder eingebettet — die Seite wirkt dadurch textlastiger.')
    if not kauf and re.search(r'\b(kauf|preis|kostet|EUR|Euro|Dollar|Haendler|'
                              r'Raspberry|ESP32|Pi Zero|Hardware|Geraet)\b',
                              inhalt, re.I):
        maengel.append('Keine Bezugsquellen, obwohl es um Produkte geht. Fuelne das Feld '
                       'kauf mit name, preis, haendler (mit Datum) und url.')
    return maengel, hinweise


# Titel der automatisch gefundenen Videos (Kennung -> Titel), damit die Karten
# nicht alle "Video" heissen. Wird von videos_nachziehen gefuellt.
VIDEO_TITEL = {}
VIDEO_TEXT = {}   # Kennung -> ein Satz, worum es im Video geht

STOPPWOERTER = {
    'vier', 'wege', 'zum', 'zur', 'und', 'der', 'die', 'das', 'den', 'dem', 'des',
    'ein', 'eine', 'einer', 'fuer', 'für', 'mit', 'von', 'vom', 'sich', 'auch',
    'was', 'ist', 'sind', 'wie', 'wer', 'wen', 'welcher', 'welche', 'welches',
    'unter', 'ueber', 'über', 'nach', 'bei', 'aus', 'auf', 'kann', 'man', 'wird',
    'mehr', 'sehr', 'dass', 'wenn', 'aber', 'oder', 'nicht', 'dieser', 'diese',
}


def _themenwoerter(text, minimum=5):
    """Die inhaltstragenden Woerter eines Themas — ohne Fuellwoerter."""
    woerter = re.findall(r'[a-zäöüß][a-zäöüß0-9]{%d,}' % (minimum - 1), str(text).lower())
    return [w for w in dict.fromkeys(woerter) if w not in STOPPWOERTER]


SPERRWOERTER = {
    'muskel', 'fitness', 'workout', 'bodybuilding', 'abnehmen', 'diaet', 'diät',
    'larp', 'buddha', 'meditation', 'defa', 'trailer', 'kinofilm', 'modellbau',
    'massstab', 'maßstab', 'basteln', 'rezept', 'kochen', 'backen', 'garten',
    'hochzeit', 'urlaub', 'wandern', 'fussball', 'fußball', 'gaming', 'minecraft',
}


def _gesperrt(titel='', kanal=''):
    """Erkennbar fremdes Thema? Dann taugt das Video nicht als Quelle."""
    text = ('%s %s' % (titel or '', kanal or '')).lower()
    return any(w in text for w in SPERRWOERTER)


def _passt_zum_thema(titel, kanal, woerter):
    """Passt ein Videotitel zum Thema? Sonst ist er ein Fehlgriff der Suche."""
    text = ('%s %s' % (titel or '', kanal or '')).lower()
    return any(w in text for w in woerter)


def _dauer_sekunden(text):
    """'12:34' oder '1:02:03' in Sekunden."""
    teile = str(text or '').split(':')
    try:
        zahlen = [int(t) for t in teile if t.strip().isdigit()]
    except Exception:
        return 0
    sek = 0
    for z in zahlen:
        sek = sek * 60 + z
    return sek


def videos_nachziehen(titel, inhalt, ergebnis, videos=None, ziel=10):
    """Fehlende Videos automatisch suchen — themenbezogen und gefiltert.

    Suchbegriffe kommen aus den Abschnittsueberschriften, nicht aus dem
    Berichtstitel: "Vier Wege zum Sprachmodell" liefert bei YouTube sonst
    LARP-Trailer und Buddhisten-Vortraege. Jeder Treffer muss ein Themenwort
    in Titel oder Kanal tragen, sonst fliegt er raus."""
    vorhanden = [v for v in (videos or []) if v]
    if len(vorhanden) >= ziel:
        return vorhanden[:ziel]

    # Themenwoerter aus den Abschnitten — das sind die tragenden Begriffe
    abschnitte = re.findall(r'^##\s+(.+)$', inhalt, re.M)
    themen_text = ' '.join(abschnitte) if abschnitte else titel
    woerter = _themenwoerter(themen_text)
    if not woerter:
        woerter = _themenwoerter(titel)

    # Suchbegriffe: je Abschnitt einer, dazu zwei Kombinationen
    fragen = []
    for a in abschnitte[:6]:
        fragen.append(a.strip()[:70])
    if len(woerter) >= 2:
        fragen.append(' '.join(woerter[:3]))
        fragen.append(' '.join(woerter[3:6]))
    fragen.append(titel[:60])

    treffer, verworfen = [], 0
    for frage in fragen:
        if len(vorhanden) + len(treffer) >= ziel + 4:
            break
        try:
            import web
            for t in (web.youtube_suche(frage, 10) or []):
                if not t.get('id'):
                    continue
                if not _passt_zum_thema(t.get('titel'), t.get('kanal'), woerter):
                    verworfen += 1
                    continue
                if _dauer_sekunden(t.get('dauer')) and _dauer_sekunden(t.get('dauer')) < 90:
                    verworfen += 1
                    continue
                treffer.append(t)
        except Exception:
            pass

    links = list(vorhanden)
    for t in treffer:
        link = 'https://www.youtube.com/watch?v=%s' % t['id']
        if t.get('titel'):
            VIDEO_TITEL[t['id']] = str(t['titel'])[:120]
        if link not in links:
            links.append(link)
        if len(links) >= ziel:
            break
    if verworfen:
        try:
            import log as _l
        except Exception:
            pass
    return links


def videos_suchen(thema, titel='', ziel=10):
    """Videos zum Thema suchen, filtern und beschreiben.

    Rueckgabe: (links, beschreibungen). Laeuft ohne Modell und ohne Agent —
    schnell und wiederholbar. Der Agent darf das nicht (Orchestrator-Regel)."""
    # Kernwort erzwingen: "Cloud" allein liefert Cloud-Speicher statt Cloud-Modelle.
    kern = ''
    for wort in ('sprachmodell', 'llm', 'ki', 'agent'):
        if wort in str(thema).lower() or wort in str(titel).lower():
            kern = wort
            break
    begriffe = []
    for teil in re.split(r'[,:()]', str(thema)):
        teil = teil.strip()
        if len(teil) > 8:
            begriffe.append((teil[:60] + ' ' + kern).strip())
    if titel:
        begriffe.append((str(titel)[:60] + ' ' + kern).strip())

    treffer, gesehen = [], set()
    for begriff in begriffe[:5]:
        try:
            import web
            for t in (web.youtube_suche(begriff, 12) or []):
                vid = t.get('id')
                if not vid or vid in gesehen:
                    continue
                gesehen.add(vid)
                if _gesperrt(t.get('titel'), t.get('kanal')):
                    continue
                dauer = _dauer_sekunden(t.get('dauer'))
                if dauer and dauer < 120:
                    continue
                treffer.append(t)
        except Exception:
            continue

    def views(t):
        ziffern = re.sub(r'[^0-9]', '', str(t.get('views') or '0'))
        return int(ziffern) if ziffern else 0

    treffer.sort(key=views, reverse=True)
    links, texte = [], {}
    for t in treffer[:ziel]:
        vid = t['id']
        links.append('https://www.youtube.com/watch?v=%s' % vid)
        texte[vid] = ('%s · %s%s' % (str(t.get('titel') or '')[:70],
                                     str(t.get('kanal') or ''),
                                     (' · ' + str(t.get('alter'))) if t.get('alter') else ''))[:180]
    return links, texte


def liste():
    try:
        dateien = sorted(f for f in os.listdir(ORDNER) if f.endswith('.html'))
    except Exception:
        return []
    aus = []
    for f in reversed(dateien):
        pfad = os.path.join(ORDNER, f)
        aus.append({'name': f[:-5], 'pfad': pfad, 'titel': _titel_aus_md(pfad),
                    'zeit': os.path.getmtime(pfad), 'groesse': os.path.getsize(pfad)})
    return aus


BEISPIEL = '''Der Vergleich entstand aus zwölf Quellen und zwei Testläufen auf einem Raspberry Pi 3.

## Was verglichen wurde

Drei offene Grundgerüste für Agenten, die Werkzeuge aufrufen und ein Gedächtnis behalten.
Alle drei sind in Python geschrieben, alle drei brauchen ein Modell, das sie nicht mitbringen.

| Rahmen | Sterne | Abhängigkeiten | Für wen |
| --- | --- | --- | --- |
| AutoGen | 39.500 | mittel | Forschung, Multi-Agent-Dialoge |
| CrewAI | 61.600 | viele | Teams mit klaren Rollen |
| LangGraph | 46.000 | sechs | Abläufe mit Zustand und Verzweigung |

Das ist der Punkt, an dem die Wahl meist schon entschieden ist: Wer ein Gerät mit
964 MB Speicher betreibt, zählt Abhängigkeiten, nicht Sterne.

## Die wichtigsten Befunde

**AutoGen ist archiviert.** Seit dem 20. November 2026 bekommt es keine
Sicherheitskorrekturen mehr, der Nachfolger heißt Microsoft Agent Framework.

- **CrewAI verlangt Python unter 3.14** — auf dem Testgerät lief 3.14.6, die Installation scheiterte
- **LangGraph hat das kleinste Rad** — sechs Kernabhängigkeiten, SQLite als Speicher
- **Keiner bringt ein Modell mit** — alle drei brauchen eine Leitung oder eine große Festplatte
- **Sterne sagen wenig** — AutoGen hat die meisten, ist aber tot

> Auf einem Gerät mit 964 MB ist nicht die Bibliothek das Problem, sondern das Modell.
> Wer lokal denkt, braucht Platz; wer in der Cloud denkt, braucht eine Leitung.

## Empfehlung

Für einen Agenten, der Werkzeuge aufruft und ein Gedächtnis braucht, ist LangGraph die
nüchternste Wahl: wenig Abhängigkeiten, klarer Zustand, gute Dokumentation.

Für einen einzelnen Agenten mit festem Ablauf reicht auch ein eigener Schleifen-Code —
so wie hier. Eine Bibliothek lohnt sich erst, wenn mehrere Agenten zusammenarbeiten.
'''

VIDEOS = ['https://www.youtube.com/watch?v=dQw4w9WgXcQ']
QUELLEN = ['https://github.com/langchain-ai/langgraph',
           'https://github.com/crewAIInc/crewAI',
           'https://www.heise.de/']

# ------------------------------------------------------------------ Server
def _privat(adresse):
    import ipaddress
    try:
        ip = ipaddress.ip_address(adresse)
        return ip.is_private or ip.is_loopback
    except Exception:
        return False


def _eigene_ip():
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[1 - 1]
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return '127.0.0.1'


def _token():
    pfad = os.path.join(CONF, 'berichte.json')
    try:
        with open(pfad) as f:
            t = json.load(f).get('token')
        if t:
            return t
    except Exception:
        pass
    t = secrets.token_urlsafe(12)
    os.makedirs(CONF, exist_ok=True)
    with open(pfad, 'w') as f:
        json.dump({'token': t, 'ts': time.time()}, f)
    os.chmod(pfad, 0o600)
    return t


def liste_md():
    """Markdown-Fassungen aller Berichte, neueste zuerst."""
    try:
        dateien = sorted(f for f in os.listdir(ORDNER) if f.endswith('.md'))
    except Exception:
        return []
    aus = []
    for f in reversed(dateien):
        pfad = os.path.join(ORDNER, f)
        aus.append({'name': f[:-3], 'pfad': pfad, 'titel': _titel_aus_md(pfad),
                    'zeit': os.path.getmtime(pfad), 'groesse': os.path.getsize(pfad)})
    return aus


def adresse(name=''):
    basis = 'http://%s:%d/s/%s/' % (_eigene_ip(), PORT, _token())
    return basis + (name + '.html' if name else '')


def _uebersicht():
    eintraege = []
    for b in liste():
        titel = b['name'].split('-', 2)[-1].replace('-', ' ')
        eintraege.append(
            '<a class="karte" href="%s"><b>%s</b><span>%s · %d KB</span></a>'
            % (html.escape(b['name'] + '.html'), html.escape(titel.title()),
               time.strftime('%d.%m.%Y %H:%M', time.localtime(b['zeit'])),
               max(1, b['groesse'] // 1024)))
    if not eintraege:
        eintraege.append('<p class="leer">Noch keine Berichte.</p>')
    return VORLAGE_UEBERSICHT % ''.join(eintraege)


VORLAGE_UEBERSICHT = """<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>PIpix Berichte</title>
<style>
:root{color-scheme:dark}
body{margin:0;padding:32px 20px;background:#0e1116;color:#e9eef4;
     font:16px/1.6 ui-sans-serif,system-ui,-apple-system,sans-serif}
h1{font-size:26px;margin:0 0 4px}
p.unter{color:#96a2b1;margin:0 0 26px;font-size:14px}
.karte{display:block;padding:16px 18px;margin:0 0 12px;border-radius:14px;
       background:#171d25;border:1px solid #242c36;color:inherit;text-decoration:none}
.karte:hover{border-color:#4fd1a5}
.karte b{display:block;font-size:17px;margin-bottom:4px}
.karte span{color:#96a2b1;font-size:13px}
.leer{color:#96a2b1}
</style></head><body><div style="max-width:680px;margin:0 auto">
<h1>PIpix Berichte</h1><p class="unter">Recherchen, Vergleiche und Zusammenfassungen</p>
%s</div></body></html>"""


def serve():
    import http.server
    import urllib.parse

    class Griff(http.server.BaseHTTPRequestHandler):
        server_version = 'PIpixBericht/1.0'

        def log_message(self, *a):
            pass

        def _senden(self, code, inhalt, typ='text/html; charset=utf-8'):
            roh = inhalt if isinstance(inhalt, bytes) else inhalt.encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', typ)
            self.send_header('Content-Length', str(len(roh)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            try:
                self.wfile.write(roh)
            except Exception:
                pass

        def do_GET(self):
            if not _privat(self.client_address[0]):
                return self._senden(403, 'nur im eigenen Netz')
            pfad = urllib.parse.urlparse(self.path).path
            teile = [t for t in pfad.split('/') if t]
            if len(teile) < 2 or teile[0] != 's' or teile[1] != _token():
                return self._senden(403, 'kein Zutritt')
            if len(teile) == 2:
                return self._senden(200, _uebersicht())
            name = os.path.basename(teile[2])
            if not name.endswith(('.html', '.md')):
                return self._senden(404, 'unbekannt')
            ziel = os.path.join(ORDNER, name)
            if not os.path.isfile(ziel):
                return self._senden(404, 'nicht gefunden')
            typ = 'text/html; charset=utf-8' if name.endswith('.html') else 'text/plain; charset=utf-8'
            with open(ziel, 'rb') as f:
                self._senden(200, f.read(), typ)

    srv = http.server.ThreadingHTTPServer(('0.0.0.0', PORT), Griff)
    srv.daemon_threads = True
    print('Berichte: %s' % adresse(), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def main():
    if '--beispiel' in sys.argv:
        r = bauen('Agenten-Grundgerüste im Vergleich', BEISPIEL,
                  'Drei Rahmen für Werkzeug nutzende Agenten, geprüft auf einem Raspberry Pi',
                  videos=VIDEOS, quellen=QUELLEN)
        print('Markdown: %s' % r['md'])
        print('HTML:     %s' % r['html'])
        print('Videos: %d · Quellen: %d' % (r['videos'], r['quellen']))
        return 0
    if '--serve' in sys.argv:
        return serve()
    if '--adresse' in sys.argv:
        print(adresse())
        return 0
    if '--liste' in sys.argv:
        for b in liste():
            print('%s  %6d Byte  %s' % (time.strftime('%d.%m. %H:%M', time.localtime(b['zeit'])),
                                        b['groesse'], b['name']))
        return 0
    print(__doc__)
    return 0


if __name__ == '__main__':
    sys.exit(main())
