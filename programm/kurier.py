#!/usr/bin/env python3
"""PIpix Kurier: die Titelseite zum eigenen Gedaechtnis, im Zeitungsformat.

Aufmacher, Zahlenkacheln, Grafiken, Spalten, Recherchen und Videos — als Paar
kurier.html + kurier.md im Vault. Alles aus vorhandenen Daten: kein Modell, kein
Layout vom Modell, keine Fremdbibliothek. Aeltere Wochen bleiben als
kurier-JJJJ-Wnn liegen.
"""
import datetime
import hashlib
import html
import json
import os
import re
import shutil
import time

import bericht
import erinnerung
import gespraech
import struktur
import uebergabe

VAULT = bericht.ORDNER
STAND = os.path.expanduser('~/.config/pipix/kurier.json')
TAGE = ('Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So')
EIGENE_SEITEN = ('kurier', 'gedaechtnis-')
HIER = os.path.dirname(os.path.realpath(__file__))
VERLAUF = ('#af87ff', '#d787ff', '#ff87ff', '#ff87d7')      # Violett -> Pink, wie am Display


def logo():
    """Der Avatarkopf als eingebettetes SVG (aus avatar.json), '' wenn er fehlt."""
    try:
        with open(os.path.join(HIER, 'avatar.json')) as f:
            a = json.load(f)
        anim = a['anims'].get('idle') or next(iter(a['anims'].values()))
        bild = a['frames'][anim['frames'][0]]
        zeilen = [bild[i:i + 60] for i in range(0, len(bild), 60)]
        xs = [x for z in zeilen for x, c in enumerate(z) if c != '0']
        ys = [y for y, z in enumerate(zeilen) if z.strip('0')]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        kaesten = []
        for y in range(y0, y1 + 1):
            farbe = VERLAUF[min(len(VERLAUF) - 1, (y - y0) * len(VERLAUF) // (y1 - y0 + 1))]
            for treffer in re.finditer(r'1+|2+', zeilen[y]):      # gleiche Pixel zu einem Streifen
                kaesten.append('<rect x="%d" y="%d" width="%d" height="1.05" fill="%s"/>' % (
                    treffer.start(), y, len(treffer.group()),
                    '#121212' if treffer.group()[0] == '2' else farbe))
        return ('<svg class="logo" viewBox="%d %d %d %d" aria-hidden="true" shape-rendering="crispEdges">%s</svg>'
                % (x0, y0, x1 - x0 + 1, y1 - y0 + 1, ''.join(kaesten)))
    except Exception:
        return ''


def _kurz(text, n=220):
    text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', str(text or ''))
    text = ' '.join(re.sub(r'[*_`>#|]+', ' ', text).split())
    return text if len(text) <= n else text[:n].rsplit(' ', 1)[0] + ' …'


def _abschnitte(md):
    """[(ueberschrift, [punkte])] aus einer Uebergabe oder einem Wochenbuendel."""
    aus = []
    for zeile in md.split('\n'):
        if zeile.startswith('## '):
            aus.append((zeile[3:].strip(), []))
        elif aus and zeile.strip().startswith(('- ', '* ')):
            punkt = zeile.strip()[2:].strip()
            if punkt.lower() != 'nichts':
                aus[-1][1].append(punkt)
    return [(t, p) for t, p in aus if p]


def _lies(pfad, grenze=400000):
    try:
        with open(pfad, encoding='utf-8', errors='replace') as f:
            return f.read(grenze)
    except OSError:
        return ''


def recherchen(anzahl=4, videos_max=6):
    """Neueste Berichte mit Titel, Anrisstext, Bild; dazu ihre Videos."""
    artikel, videos, gesehen = [], [], set()
    try:                                                     # Automatik-Berichte nicht in den Kurier
        with open(os.path.join(os.path.dirname(VAULT), 'berichte_intern.json'), encoding='utf-8') as f:
            intern = set(json.load(f))
    except (OSError, ValueError, TypeError):
        intern = set()
    try:
        namen = sorted((n for n in os.listdir(VAULT) if re.match(r'^\d{8}-\d{4}-.*\.html$', n)), reverse=True)
    except OSError:
        namen = []
    for name in namen:
        if len(artikel) >= anzahl and len(videos) >= videos_max:
            break
        if re.search(r'-(uebergabe|wochenb)', name) or name[:-5] in intern or name.startswith('auto-'):
            continue
        seite = _lies(os.path.join(VAULT, name), 3000000)
        md = _lies(os.path.join(VAULT, name[:-5] + '.md'))
        zeilen = md.split('\n')
        titel = zeilen[0].lstrip('# ').strip() if zeilen and zeilen[0].startswith('#') else name[14:-5]
        schluessel = ' '.join(re.findall(r'\w+', titel.lower())[:2])      # gleiches Thema = gleiche ersten Woerter
        for link, vid, vtitel in re.findall(
                r'<a class="video" href="(https://[^"]+)".*?/vi/([\w-]{6,})/hqdefault\.jpg" alt="([^"]*)"', seite):
            if len(videos) < videos_max and vid not in [v[1] for v in videos]:
                videos.append((html.unescape(link), vid, html.unescape(vtitel)))
        if schluessel in gesehen or len(artikel) >= anzahl:      # nur die neueste Fassung je Thema
            continue
        gesehen.add(schluessel)
        anriss = next((z for z in zeilen[1:] if len(z) > 60 and not z.startswith(('>', '#', '|', '*', '-'))), '')
        bild = re.search(r'<div class="bild"><img src="(data:image/[^"]+)"', seite)
        artikel.append({'titel': titel, 'anriss': anriss, 'link': name, 'bild': bild.group(1) if bild else '',
                        'datum': '%s.%s.' % (name[6:8], name[4:6])})
    return artikel, videos


def sammeln():
    heute = datetime.date.today()
    alle = erinnerung.aufgaben_liste(nur_offene=False, limit=2000)
    offen = [a for a in alle if not a.get('erledigt')]
    seiten = []
    for s in erinnerung.seiten_liste(limit=500):
        seiten.append(s)
    tage = [heute - datetime.timedelta(days=i) for i in range(6, -1, -1)]
    zaehler = dict.fromkeys(tage, 0)
    for e in gespraech.letzte(400):
        if e.get('rolle') == 'du':
            tag = datetime.date.fromtimestamp(float(e.get('ts', 0)))
            if tag in zaehler:
                zaehler[tag] += 1
    memos = {}
    try:
        memos = json.loads(_lies(struktur.CACHE_DATEI) or '{}')
    except ValueError:
        pass
    notizen = [n for k in sorted(memos, reverse=True) for n in memos[k].get('notizen') or []][:6]
    termine = sorted((a for a in offen if a.get('faellig')), key=lambda a: a['faellig'])
    termine = [a for a in termine if a['faellig'] >= time.mktime(heute.timetuple())][:6]
    artikel, videos = recherchen()
    return {
        'aufmacher': uebergabe.aktuell() or uebergabe.letztes_buendel(),
        'offen': len(offen), 'erledigt': len(alle) - len(offen),
        'fakten': len(erinnerung.fakten_holen(limit=2000)), 'seiten': len(seiten), 'memos': len(memos),
        'neueste_aufgaben': [a['text'] for a in sorted(offen, key=lambda a: a.get('erstellt') or 0, reverse=True)[:7]],
        'termine': [(a['faellig'], a['text'].replace('TERMIN: ', '')) for a in termine],
        'wissen': [{'titel': s.get('titel') or s['name'],
                    'text': (erinnerung.seite_holen(s['name']) or {}).get('inhalt', '')} for s in seiten[:4]],
        'woche': [(t.isoformat(), zaehler[t]) for t in tage],
        'notizen': notizen, 'artikel': artikel, 'videos': videos,
    }


# Papierfaser: Rauschen als eingebettetes SVG, kein Bild aus dem Netz
FASER = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='220' height='220'%3E"
         "%3Cfilter id='f'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.7 .55' numOctaves='5' "
         "stitchTiles='stitch'/%3E%3CfeColorMatrix type='saturate' values='0'/%3E"
         "%3CfeComponentTransfer%3E%3CfeFuncR type='linear' slope='3.2' intercept='-1.25'/%3E%3CfeFuncG type='linear' slope='3.2' intercept='-1.25'/%3E%3CfeFuncB type='linear' slope='3.2' intercept='-1.25'/%3E%3CfeFuncA type='linear' slope='0' intercept='1'/%3E%3C/feComponentTransfer%3E"
         "%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23f)'/%3E%3C/svg%3E")

# Der Schimmer liegt ueber allem, faengt aber keine Klicks ab
LICHT_CSS = """
.papier,.faserlicht,.schimmer{position:fixed;inset:0;pointer-events:none;mix-blend-mode:screen}
.papier{background:url("FASER");opacity:.07;z-index:5}
.faserlicht,.schimmer{opacity:0;transition:opacity .5s;z-index:6}
.faserlicht{background:url("FASER");
 -webkit-mask-image:radial-gradient(230px circle at var(--x,50%) var(--y,30%),#000,transparent 72%);
 mask-image:radial-gradient(230px circle at var(--x,50%) var(--y,30%),#000,transparent 72%)}
.schimmer{background:radial-gradient(300px circle at var(--x,50%) var(--y,30%),
 rgba(175,135,255,.26),rgba(255,135,215,.13) 42%,transparent 72%)}
body.maus .faserlicht{opacity:.38}
body.maus .schimmer{opacity:1}
""".replace('FASER', FASER)

LICHT_HTML = """<div class="papier"></div><div class="faserlicht"></div><div class="schimmer"></div>
<script>
if (matchMedia('(hover:hover)').matches) {
  var warte = false, x = 0, y = 0, w = document.documentElement.style, b = document.body;
  addEventListener('mousemove', function (e) {
    x = e.clientX; y = e.clientY;
    if (warte) return;
    warte = true;
    requestAnimationFrame(function () {
      w.setProperty('--x', x + 'px'); w.setProperty('--y', y + 'px');
      b.classList.add('maus'); warte = false;
    });
  });
  document.addEventListener('mouseleave', function () { b.classList.remove('maus'); });
}
</script>"""

CSS = """
:root{--bg:#000;--blatt:#0b0b0b;--linie:#2b2b2b;--text:#ededed;--leise:#9a9a9a;--stark:#fff;--matt:#c4c4c4}
img,.logo{filter:grayscale(1) contrast(1.05);transition:filter .35s}
@media(hover:hover){img:hover,a:hover img,header h1:hover .logo{filter:none}}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font:17px/1.45 'Times New Roman',Times,'Nimbus Roman','Liberation Serif',serif;padding:18px}
.zeitung{max-width:1120px;margin:0 auto}
h1,h2,h3,.rubrik,.kachel b,.ring span{font-family:Impact,Haettenschweiler,'Anton','Oswald','Arial Narrow',sans-serif-condensed,sans-serif;
 font-weight:400;line-height:1.1;letter-spacing:.01em}
h2,.rubrik,.artikel h3{font-style:italic}
.spalten,.artikel p,.wissen p{hyphens:auto}
a{color:inherit;text-decoration:none}
header{text-align:center;border-bottom:4px double var(--linie);padding:10px 0 16px}
header h1{font-size:clamp(40px,10vw,112px);text-transform:uppercase;font-style:italic;white-space:nowrap;
 color:var(--stark)}
.logo{height:.92em;width:auto;vertical-align:-.1em;margin-right:.18em}
.dach{display:flex;justify-content:space-between;color:var(--leise);font-size:12px;letter-spacing:.18em;text-transform:uppercase}
.rubrik{color:var(--matt);font-size:17px;letter-spacing:.08em;text-transform:uppercase;margin-bottom:8px}
.kacheln{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:18px 0}
.kachel{background:var(--blatt);border:1px solid var(--linie);border-radius:2px;padding:14px;text-align:center}
.kachel b{display:block;font-size:44px;color:var(--stark)}
.kachel span{color:var(--leise);font-size:13px}
.reihe{display:grid;grid-template-columns:repeat(12,1fr);gap:16px;margin-top:16px}
.block{background:var(--blatt);border:1px solid var(--linie);border-radius:2px;padding:20px;min-width:0;overflow-wrap:anywhere}
.s8{grid-column:span 8}.s6{grid-column:span 6}.s4{grid-column:span 4}.s12{grid-column:span 12}
.auf h2{font-size:clamp(30px,5vw,54px);margin-bottom:14px}
.spalten{columns:2 260px;column-gap:28px;column-rule:1px solid var(--linie)}
.spalten section{break-inside:avoid;margin-bottom:14px}
h3{font-size:19px;margin-bottom:6px}
ul{list-style:none}
li{padding:6px 0 6px 18px;position:relative;border-bottom:1px solid var(--linie)}
li:last-child{border:0}
li::before{content:'';position:absolute;left:0;top:14px;width:7px;height:7px;border-radius:2px;background:var(--matt)}
.balken{display:flex;align-items:flex-end;gap:10px;height:150px}
.balken div{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;font-size:12px;color:var(--leise)}
.balken i{display:block;width:100%;border-radius:0;background:linear-gradient(var(--stark),#6a6a6a);min-height:3px}
.ring{width:150px;height:150px;border-radius:50%;margin:4px auto 10px;display:grid;place-items:center}
.ring span{width:106px;height:106px;border-radius:50%;background:var(--blatt);display:grid;place-items:center;font-size:32px}
.mitte{text-align:center;color:var(--leise);font-size:13px}
.zeit{border-left:2px solid var(--stark);margin-left:6px;padding-left:18px}
.zeit div{position:relative;padding-bottom:14px}
.zeit div::before{content:'';position:absolute;left:-25px;top:6px;width:12px;height:12px;border-radius:50%;background:var(--matt)}
.zeit b{display:block;color:var(--stark);font-size:13px}
.artikel{display:block;border:1px solid var(--linie);border-radius:2px;overflow:hidden;background:var(--blatt)}
.artikel img{width:100%;height:150px;object-fit:cover;display:block}
.artikel div{padding:14px}
.artikel small{color:var(--matt)}
.artikel p,.wissen p{color:var(--leise);font-size:14px;margin-top:6px}
.karten{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:16px;margin-top:12px}
.video img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:2px;display:block}
.video b{display:block;font-size:14px;margin-top:6px}
.abschnitt{margin-top:26px;border-top:4px double var(--linie);padding-top:14px}
footer{text-align:center;color:var(--leise);font-size:13px;padding:26px 0}
footer a{color:var(--stark);margin:0 8px}
@media(max-width:760px){.s8,.s6,.s4{grid-column:span 12}body{padding:10px}}
"""


def seite_html(d, t):
    """t = Text saeubern und fuer HTML schuetzen."""
    heute = datetime.date.today()
    jahr, woche, wtag = heute.isocalendar()
    teile = ['<!doctype html><html lang="de"><head><meta charset="utf-8">'
             '<meta name="viewport" content="width=device-width,initial-scale=1">'
             '<title>PIpix Kurier</title><style>%s</style></head><body><div class="zeitung">' % (CSS + LICHT_CSS),
             '<header><div class="dach"><span>%s, %s</span><span>Ausgabe KW %d / %d</span></div>'
             '<h1>%sPIpix Kurier</h1><div class="dach" style="justify-content:center">Dein Gedächtnis, frisch gedruckt'
             '</div></header>' % (TAGE[wtag - 1], heute.strftime('%d.%m.%Y'), woche, jahr, logo())]

    teile.append('<div class="kacheln">' + ''.join(
        '<div class="kachel"><b>%d</b><span>%s</span></div>' % (zahl, name) for zahl, name in (
            (d['offen'], 'offene Aufgaben'), (d['erledigt'], 'erledigt'), (d['fakten'], 'Fakten'),
            (d['seiten'], 'Wissensseiten'), (d['memos'], 'Memos'))) + '</div>')

    # Aufmacher
    abschnitte = _abschnitte(d['aufmacher'])
    teile.append('<div class="reihe"><article class="block auf s8"><div class="rubrik">Aufmacher</div>')
    if abschnitte:
        teile.append('<h2>%s</h2><div class="spalten">' % t(_kurz(abschnitte[0][1][0], 90)))
        for titel, punkte in abschnitte[:5]:
            teile.append('<section><h3>%s</h3><ul>%s</ul></section>' % (
                t(titel), ''.join('<li>%s</li>' % t(_kurz(p, 200)) for p in punkte[:6])))
        teile.append('</div>')
    else:
        erste = d['wissen'][0] if d['wissen'] else {'titel': 'Noch ist Ruhe im Blätterwald', 'text': ''}
        teile.append('<h2>%s</h2><div class="spalten">%s</div>' % (t(erste['titel']), t(_kurz(erste['text'], 900))))
    teile.append('</article>')

    # Rechte Spalte: Ring erledigt/offen
    summe = d['offen'] + d['erledigt']
    anteil = round(100 * d['erledigt'] / summe) if summe else 0
    teile.append('<aside class="block s4"><div class="rubrik">Bilanz</div>'
                 '<div class="ring" style="background:conic-gradient(var(--matt) 0 %d%%,var(--linie) 0)">'
                 '<span>%d%%</span></div><div class="mitte">%d erledigt, %d offen</div>' % (
                     anteil, anteil, d['erledigt'], d['offen']))
    hoch = max([n for _, n in d['woche']] + [1])
    teile.append('<div class="rubrik" style="margin-top:22px">Deine Fragen, 7 Tage</div><div class="balken">')
    for tag, n in d['woche']:
        teile.append('<div><span>%s</span><i style="height:%d%%"></i><span>%s</span></div>' % (
            n or '', round(75 * n / hoch), TAGE[datetime.date.fromisoformat(tag).weekday()]))
    teile.append('</div></aside></div>')

    # Meldungen
    teile.append('<div class="reihe">')
    teile.append('<section class="block s6"><div class="rubrik">Auf dem Zettel</div><ul>%s</ul></section>' % (
        ''.join('<li>%s</li>' % t(_kurz(a.replace('TERMIN: ', ''), 140)) for a in d['neueste_aufgaben'])
        or '<li>nichts offen</li>'))
    if d['termine']:
        inhalt = '<div class="zeit">%s</div>' % ''.join(
            '<div><b>%s</b>%s</div>' % (time.strftime('%d.%m.', time.localtime(ts)), t(_kurz(text, 120)))
            for ts, text in d['termine'])
        rubrik = 'Fahrplan'
    else:
        inhalt = '<ul>%s</ul>' % (''.join('<li>%s</li>' % t(_kurz(n, 160)) for n in d['notizen'])
                                  or '<li>noch keine Memo-Notizen</li>')
        rubrik = 'Aus deinen Memos'
    teile.append('<section class="block s6"><div class="rubrik">%s</div>%s</section></div>' % (rubrik, inhalt))

    if d['artikel']:
        teile.append('<div class="abschnitt"><div class="rubrik">Aus der Recherche</div><div class="karten">')
        for a in d['artikel']:
            teile.append('<a class="artikel" href="%s">%s<div><small>%s</small><h3>%s</h3><p>%s</p></div></a>' % (
                html.escape(a['link']), '<img src="%s" alt="">' % a['bild'] if a['bild'] else '',
                a['datum'], t(_kurz(a['titel'], 90)), t(_kurz(a['anriss'], 170))))
        teile.append('</div></div>')
    if d['videos']:
        teile.append('<div class="abschnitt"><div class="rubrik">Bewegte Bilder</div><div class="karten">')
        for link, vid, titel in d['videos']:
            teile.append('<a class="video" href="%s" target="_blank" rel="noopener">'
                         '<img src="https://img.youtube.com/vi/%s/hqdefault.jpg" alt="" loading="lazy">'
                         '<b>%s</b></a>' % (html.escape(link), vid, t(_kurz(titel, 80))))
        teile.append('</div></div>')
    if d['wissen']:
        teile.append('<div class="abschnitt"><div class="rubrik">Wissen zum Schmökern</div><div class="karten">')
        for w in d['wissen']:
            teile.append('<a class="block wissen" href="gedaechtnis-wissen.html"><h3>%s</h3><p>%s</p></a>' % (
                t(_kurz(w['titel'], 70)), t(_kurz(w['text'], 240))))
        teile.append('</div></div>')

    teile.append('<footer><a href="gedaechtnis-wissen.html">Alles Wissen</a>'
                 '<a href="gedaechtnis-aufgaben.html">Alle Aufgaben</a></footer></div>' + LICHT_HTML + '</body></html>')
    return ''.join(teile)


def seite_md(d):
    z = ['# PIpix Kurier %s' % time.strftime('%d.%m.%Y'), '',
         '%d Aufgaben offen, %d erledigt, %d Fakten, %d Wissensseiten, %d Memos.' % (
             d['offen'], d['erledigt'], d['fakten'], d['seiten'], d['memos'])]
    for titel, punkte in _abschnitte(d['aufmacher'])[:5]:
        z += ['', '## ' + titel] + ['- ' + p for p in punkte[:6]]
    if d['neueste_aufgaben']:
        z += ['', '## Auf dem Zettel'] + ['- ' + _kurz(a, 140) for a in d['neueste_aufgaben']]
    if d['artikel']:
        z += ['', '## Recherchen'] + ['- %s (%s)' % (a['titel'], a['link'][:-5] + '.md') for a in d['artikel']]
    return '\n'.join(z) + '\n'


def _schreibe(name, text):
    pfad = os.path.join(VAULT, name)
    with open(pfad + '.neu', 'w', encoding='utf-8') as f:
        f.write(text)
    os.chmod(pfad + '.neu', 0o600)
    os.replace(pfad + '.neu', pfad)


def drucken(saeubern=lambda s: s):
    """Neue Ausgabe, falls sich etwas geaendert hat. Rueckgabe: True, wenn gedruckt."""
    d = sammeln()
    kennung = '%d-W%02d' % datetime.date.today().isocalendar()[:2]
    marke = hashlib.sha256((json.dumps(d, sort_keys=True, default=str) + CSS + LICHT_CSS + LICHT_HTML
                            + logo() + datetime.date.today().isoformat()).encode()).hexdigest()
    try:
        with open(STAND) as f:
            alt = json.load(f)
    except Exception:
        alt = {}
    if alt.get('marke') == marke and os.path.exists(os.path.join(VAULT, 'kurier.html')):
        return False
    os.makedirs(VAULT, exist_ok=True)
    if alt.get('woche') and alt['woche'] != kennung:      # letzte Wochenausgabe aufheben
        for endung in ('.html', '.md'):
            quelle = os.path.join(VAULT, 'kurier' + endung)
            if os.path.exists(quelle):
                shutil.copy2(quelle, os.path.join(VAULT, 'kurier-%s%s' % (alt['woche'], endung)))
    _schreibe('kurier.html', seite_html(d, lambda s: html.escape(saeubern(str(s)))))
    _schreibe('kurier.md', saeubern(seite_md(d)))
    os.makedirs(os.path.dirname(STAND), exist_ok=True)
    with open(STAND, 'w') as f:
        json.dump({'marke': marke, 'woche': kennung}, f)
    return True


if __name__ == '__main__':
    print('gedruckt' if drucken() else 'nichts Neues')
