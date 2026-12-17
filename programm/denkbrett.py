"""Freie Mindmaps im JSON-Canvas-Format. Keine Ausfuehrung, kein Abruf fremder Seiten."""
import base64
import contextlib
import fcntl
import json
import math
import os
import re
import secrets
import shutil
import tempfile
import time
import urllib.parse
import zipfile

import projekt

ORDNER = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
MAX_JSON = 1_000_000
MAX_BILD = 5_000_000
MAX_PLATZ = 100_000_000
ID = re.compile(r'^[0-9a-f]{16}$')
BILD = re.compile(r'^bilder/[0-9a-f]{24}\.(png|jpg|webp)$')


class Denkfehler(ValueError):
    def __init__(self, text, code=400):
        super().__init__(text)
        self.code = code


def _ort():
    return os.path.join(ORDNER, 'denkbrett')


def _pfad(kennung):
    if os.path.islink(_ort()):
        raise Denkfehler('Der Mindmap-Ordner ist gesperrt.')
    if not isinstance(kennung, str) or not ID.fullmatch(kennung):
        raise Denkfehler('Ungueltige Mindmap.')
    p = os.path.join(_ort(), kennung + '.canvas')
    if os.path.islink(p):
        raise Denkfehler('Diese Datei ist gesperrt.')
    return p


@contextlib.contextmanager
def _sperre():
    if os.path.islink(_ort()):
        raise Denkfehler('Der Mindmap-Ordner ist gesperrt.')
    os.makedirs(_ort(), mode=0o700, exist_ok=True)
    p = os.path.join(_ort(), '.lock')
    fd = os.open(p, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _lesen(p):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        raise Denkfehler('Diese Mindmap gibt es nicht.', 404)


def _kurz(d, k):
    m = d.get('_pipix', {})
    return dict(id=k, titel=m.get('titel', 'Unbenannte Mindmap'), projekt=m.get('projekt', ''),
                version=m.get('version', 0), ts=m.get('ts', 0), karten=len(d.get('nodes', [])))


def liste():
    try:
        namen = os.listdir(_ort())
    except FileNotFoundError:
        return []
    erg = []
    for n in namen:
        if n.endswith('.canvas') and ID.fullmatch(n[:-7]):
            try:
                erg.append(_kurz(_lesen(_pfad(n[:-7])), n[:-7]))
            except (Denkfehler, OSError, ValueError, TypeError):
                continue
    return sorted(erg, key=lambda x: x['ts'], reverse=True)


def laden(kennung):
    d = _lesen(_pfad(kennung))
    return dict(_kurz(d, kennung), canvas={'nodes': d.get('nodes', []), 'edges': d.get('edges', [])},
                ansicht=d.get('_pipix', {}).get('ansicht', {}))


def _text(wert, grenze=20000):
    if not isinstance(wert, str) or len(wert) > grenze:
        raise Denkfehler('Der Text ist zu lang oder ungueltig.')
    return wert


def _zahl(wert, unten, oben):
    if isinstance(wert, bool) or not isinstance(wert, (int, float)) or not math.isfinite(wert) \
            or not unten <= wert <= oben:
        raise Denkfehler('Ungueltige Position oder Groesse.')
    return round(wert)


def _farbe(d, ziel):
    if 'color' in d:
        f = d['color']
        if not isinstance(f, str) or not re.fullmatch(r'[1-6]|#[0-9a-fA-F]{6}', f):
            raise Denkfehler('Ungueltige Farbe.')
        ziel['color'] = f


def pruefen(d):
    if not isinstance(d, dict) or not isinstance(d.get('nodes'), list) or not isinstance(d.get('edges'), list):
        raise Denkfehler('Die Mindmap braucht Karten und Verbindungen.')
    if len(d['nodes']) > 200 or len(d['edges']) > 400:
        raise Denkfehler('Eine Mindmap kann bis zu 200 Karten und 400 Verbindungen enthalten.')
    ids, karten, kanten = set(), [], []

    def kennung(v):
        if not isinstance(v, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', v) or v in ids:
            raise Denkfehler('Karten und Verbindungen brauchen eindeutige Kennungen.')
        ids.add(v)
        return v

    for n in d['nodes']:
        if not isinstance(n, dict):
            raise Denkfehler('Ungueltige Karte.')
        t = n.get('type')
        if t not in ('text', 'link', 'file', 'group'):
            raise Denkfehler('Diesen Kartentyp kenne ich nicht.')
        k = dict(id=kennung(n.get('id')), type=t,
                 x=_zahl(n.get('x'), -100000, 100000), y=_zahl(n.get('y'), -100000, 100000),
                 width=_zahl(n.get('width'), 40, 10000), height=_zahl(n.get('height'), 40, 10000))
        _farbe(n, k)
        if '_pipix' in n:
            stil = n['_pipix']
            if not isinstance(stil, dict):
                raise Denkfehler('Ungueltige Schrift.')
            schrift = _zahl(stil.get('schrift', 14), 10, 36)
            art = stil.get('schriftart', 'sans')
            if art not in ('sans', 'serif', 'mono'):
                raise Denkfehler('Ungueltige Schriftart.')
            k['_pipix'] = dict(schrift=schrift, schriftart=art)
        if t == 'text':
            k['text'] = _text(n.get('text'))
        elif t == 'link':
            u = _text(n.get('url'), 4000)
            if not re.match(r'^https?://[^\s<>]+$', u, re.I):
                raise Denkfehler('Links brauchen eine http- oder https-Adresse.')
            try:
                teile = urllib.parse.urlsplit(u)
                if not teile.hostname or teile.username or teile.password:
                    raise ValueError()
                teile.port
            except ValueError:
                raise Denkfehler('Bitte eine gueltige Linkadresse ohne eingebettete Zugangsdaten verwenden.')
            k['url'] = u
            if 'label' in n:
                k['label'] = _text(n['label'], 200)
        elif t == 'group':
            k['label'] = _text(n.get('label', ''), 200)
        else:
            k['file'] = _text(n.get('file'), 100)
            if not BILD.fullmatch(k['file']) or not bild_pfad(k['file']):
                raise Denkfehler('Das Bild fehlt. Bitte Bilder direkt einfuegen oder hochladen.')
            if 'label' in n:
                k['label'] = _text(n['label'], 200)
        karten.append(k)
    node_ids = set(ids)
    for e in d['edges']:
        if not isinstance(e, dict) or e.get('fromNode') not in node_ids or e.get('toNode') not in node_ids:
            raise Denkfehler('Eine Verbindung zeigt auf eine fehlende Karte.')
        k = dict(id=kennung(e.get('id')), fromNode=e['fromNode'], toNode=e['toNode'])
        _farbe(e, k)
        for feld, erlaubt in (('fromSide', ('top', 'right', 'bottom', 'left')),
                              ('toSide', ('top', 'right', 'bottom', 'left')),
                              ('fromEnd', ('none', 'arrow')), ('toEnd', ('none', 'arrow'))):
            if feld in e:
                if e[feld] not in erlaubt:
                    raise Denkfehler('Ungueltige Verbindung.')
                k[feld] = e[feld]
        if 'label' in e:
            k['label'] = _text(e['label'], 300)
        kanten.append(k)
    erg = {'nodes': karten, 'edges': kanten}
    if len(json.dumps(erg, ensure_ascii=False).encode()) > MAX_JSON - 10000:
        raise Denkfehler('Diese Mindmap ist zu gross.')
    return erg


def speichern(d, sichern=False):
    """sichern=True (Agent, Wiederherstellen): der vorige Stand wird immer als Version aufgehoben."""
    canvas = pruefen(d.get('canvas'))
    k = d.get('id') or secrets.token_hex(8)
    p = _pfad(k)
    titel = _text(d.get('titel', ''), 120).strip() or 'Unbenannte Mindmap'
    name = _text(d.get('projekt', ''), 50).strip().lstrip('#')
    if name and (name != projekt.sauber(name) or name in ('.', '..')):
        raise Denkfehler('Bitte einen einfachen Projektnamen ohne Leerzeichen verwenden.')
    v = d.get('version', 0)
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise Denkfehler('Ungueltiger Speicherstand.')
    a = d.get('ansicht') or {}
    if not isinstance(a, dict):
        raise Denkfehler('Ungueltige Ansicht.')
    zoom = a.get('zoom', 1)
    if isinstance(zoom, bool) or not isinstance(zoom, (int, float)) or not math.isfinite(zoom) or not .15 <= zoom <= 3:
        raise Denkfehler('Ungueltiger Zoom.')
    ansicht = dict(x=_zahl(a.get('x', 0), -500000, 500000), y=_zahl(a.get('y', 0), -500000, 500000), zoom=zoom)
    with _sperre():
        vorhanden = os.path.exists(p)
        alt = _lesen(p) if vorhanden else {}
        if alt.get('_pipix', {}).get('version', 0) != v:
            raise Denkfehler('In einem anderen Fenster wurde gespeichert. Bitte erst deinen Entwurf exportieren und dann neu laden.', 409)
        if not vorhanden and len(liste()) >= 100:
            raise Denkfehler('Die Bibliothek hat Platz fuer 100 Mindmaps.')
        if name:
            name = projekt.finde(name) or name
            if not projekt.finde(name) and projekt.starten(name, wechsel=False).startswith('Fehler'):
                raise Denkfehler('Das Projekt konnte nicht angelegt werden.')
        canvas['_pipix'] = dict(titel=titel, projekt=name, version=v + 1, ts=time.time(), ansicht=ansicht)
        temp = p + '.neu'
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(canvas, f, ensure_ascii=False)
        if vorhanden:
            sicher = p + '.vorher'
            if os.path.islink(sicher):
                raise Denkfehler('Die Sicherungsdatei ist gesperrt.')
            shutil.copyfile(p, sicher)
            os.chmod(sicher, 0o600)
            _version(k, p, sichern)
        os.replace(temp, p)
    return laden(k)


VERSIONEN_MAX = 30
VERSION_ABSTAND = 600      # beim Tippen speichert die Seite laufend: dann hoechstens alle 10 Minuten eine Version


def _unterordner(name):
    d = os.path.join(_ort(), name)
    if os.path.islink(d):
        raise Denkfehler('Der Sicherungsordner ist gesperrt.')
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def versionen(kennung):
    """Aufgehobene Staende einer Mindmap, neueste zuerst."""
    _pfad(kennung)
    d = os.path.join(_ort(), 'versionen', kennung)
    return sorted((n for n in os.listdir(d) if re.fullmatch(r'\d{13}\.canvas', n)), reverse=True) if os.path.isdir(d) else []


def _version(kennung, p, immer):
    d = os.path.join(_unterordner('versionen'), kennung)
    os.makedirs(d, mode=0o700, exist_ok=True)
    alte = versionen(kennung)
    if not immer and alte and time.time() - int(alte[0][:13]) / 1000 < VERSION_ABSTAND:
        return
    ziel = os.path.join(d, '%013d.canvas' % (time.time() * 1000))
    shutil.copyfile(p, ziel)
    os.chmod(ziel, 0o600)
    for n in versionen(kennung)[VERSIONEN_MAX:]:
        os.unlink(os.path.join(d, n))


def wiederherstellen(kennung, schritte=1):
    """Einen frueheren Stand zurueckholen; der jetzige wird vorher selbst zur Version. Geht auch nach dem Loeschen."""
    p, alle = _pfad(kennung), versionen(kennung)
    if not os.path.exists(p):
        korb = os.path.join(_unterordner('papierkorb'), kennung + '.canvas')
        if not os.path.isfile(korb) or os.path.islink(korb):
            raise Denkfehler('Diese Mindmap gibt es nicht.', 404)
        with _sperre():
            os.replace(korb, p)
        return laden(kennung)
    if not 1 <= int(schritte) <= len(alle):
        raise Denkfehler('Es gibt %d fruehere Staende.' % len(alle))
    alt, jetzt = _lesen(os.path.join(_ort(), 'versionen', kennung, alle[int(schritte) - 1])), laden(kennung)
    m = alt.get('_pipix', {})
    return speichern({'id': kennung, 'titel': m.get('titel') or jetzt['titel'], 'projekt': m.get('projekt', ''),
                      'version': jetzt['version'], 'canvas': alt, 'ansicht': m.get('ansicht') or {}}, sichern=True)


def loeschen(kennung):
    """In den Papierkorb, nicht weg."""
    p = _pfad(kennung)
    with _sperre():
        if not os.path.isfile(p):
            raise Denkfehler('Diese Mindmap gibt es nicht.', 404)
        os.replace(p, os.path.join(_unterordner('papierkorb'), kennung + '.canvas'))


def papierkorb():
    d, aus = os.path.join(_ort(), 'papierkorb'), []
    for n in os.listdir(d) if os.path.isdir(d) and not os.path.islink(d) else []:
        if n.endswith('.canvas') and ID.fullmatch(n[:-7]):
            try:
                aus.append(_kurz(_lesen(os.path.join(d, n)), n[:-7]))
            except (Denkfehler, OSError, ValueError, TypeError):
                continue
    return aus


def bild_pfad(datei):
    if not isinstance(datei, str) or not BILD.fullmatch(datei) or os.path.islink(_ort()):
        return ''
    p = os.path.join(_ort(), datei)
    if os.path.islink(os.path.dirname(p)) or os.path.islink(p):
        return ''
    return p if os.path.isfile(p) else ''


def satz(text):
    """Kurze Bauanweisungen ohne Modellaufruf: Anzahl, Liste, Farbe, Schrift und Verbindungen."""
    text = _text(text, 2000).strip()
    if not text:
        raise Denkfehler('Beschreibe kurz, welche Karten du anlegen moechtest.')
    klein = text.lower()
    zahlen = dict(zip(('ein', 'zwei', 'drei', 'vier', 'fuenf', 'sechs', 'sieben', 'acht', 'neun', 'zehn',
                       'elf', 'zwoelf', 'dreizehn', 'vierzehn', 'fuenfzehn', 'sechzehn', 'siebzehn',
                       'achtzehn', 'neunzehn', 'zwanzig'), range(1, 21)))
    zahlen.update(eine=1, einen=1, eins=1, dreissig=30, vierzig=40, fuenfzig=50)
    wort = re.search(r'\b(\d+|[\wäöüß]+)\s+(?:(?:einzelne|einzelnen|neue|neuen|leere|leeren)\s+)*(?:felder|feld|karten|karte|notizen|notiz|boxen|box)\b', klein)
    anzahl = None
    if wort:
        w = wort[1].replace('ä', 'ae').replace('ö', 'oe').replace('ü', 'ue').replace('ß', 'ss')
        anzahl = int(w) if w.isdigit() else zahlen.get(w)
        if anzahl is None:
            for zehner, wert in (('zwanzig', 20), ('dreissig', 30), ('vierzig', 40), ('fuenfzig', 50)):
                if w.endswith('und' + zehner):
                    anzahl = zahlen.get(w[:-len('und' + zehner)], 0) + wert
                    break
        if anzahl == 0 or re.search(r'-\s*\d+\s+(?:karten|felder|notizen|boxen)', klein):
            raise Denkfehler('Bitte mindestens eine Karte anlegen.')
    namen = [a or b for a, b in re.findall(r'„([^“]+)“|"([^"]+)"', text)]
    if not namen:
        liste = re.search(r'(?:beschriftungen|beschriftet(?:\s+mit)?|themen|titeln|texte|texten)\s*[:=]?\s*(.+)', text, re.I)
        ende = liste[1] if liste else text.split(':', 1)[1] if ':' in text else ''
        if not ende and 'mindmap' in klein:
            m = re.search(r'\bmit\s+(.+)', text, re.I)
            ende = m[1] if m and ',' in m[1] else ''
        ende = re.split(r'\s+(?:in\s+(?:rot|blau|gruen|grün|violett|gelb|orange)|mit\s+(?:einer\s+)?(?:schrift|großer schrift|grosser schrift))', ende, flags=re.I)[0]
        namen = [n.strip(' .-') for n in re.split(r'[,;\n]+|\s+und\s+', ende) if n.strip(' .-')]
    thema = re.search(r'(?:zum\s+thema|ueber|über|mindmap\s+(?:zu|fuer|für))\s+(.+?)(?:\s+mit\s+|:|$)', text, re.I)
    mitte = thema[1].strip(' .')[:180] if thema and 'mindmap' in klein else ''
    anzahl = max(anzahl or len(namen) or (4 if mitte else 1), len(namen))
    if not 1 <= anzahl <= 200 - bool(mitte):
        raise Denkfehler('Bitte zwischen 1 und %d Karten auf einmal anlegen.' % (200 - bool(mitte)))
    if not namen and anzahl == 1:
        namen = [text]
    while len(namen) < anzahl:
        namen.append('Idee %d' % (len(namen) + 1))
    farbe = next((f for wort, f in [('violett', '6'), ('lila', '6'), ('grün', '4'), ('gruen', '4'),
                                   ('blau', '5'), ('gelb', '3'), ('orange', '2'), ('rot', '1')]
                  if re.search(r'\b' + wort + r'(?:e[nmrs]?|en)?\b', klein)), '')
    groesse = re.search(r'schrift(?:groesse|größe|große|groesse|grad)?\s*(?:von\s*)?(\d{1,2})', klein)
    schrift = int(groesse[1]) if groesse else 24 if re.search(r'gro[ßs]+e[rn]?\s+schrift', klein) else 12 if 'kleine schrift' in klein else 14
    if not 10 <= schrift <= 36:
        raise Denkfehler('Die Schriftgroesse kann zwischen 10 und 36 liegen.')
    art = 'mono' if 'monospace' in klein or 'schreibmaschine' in klein else 'serif' if 'serif' in klein else 'sans'
    nodes, edges = [], []

    def knoten(label, x, y):
        n = dict(id=secrets.token_hex(8), type='text', x=x, y=y, width=290, height=170,
                 text='# ' + label[:180], _pipix=dict(schrift=schrift, schriftart=art))
        if farbe:
            n['color'] = farbe
        nodes.append(n)
        return n['id']

    mitte_id = knoten(mitte, 0, max(0, (anzahl - 1) * 105)) if mitte else ''
    spalten = max(1, min(5, math.ceil(math.sqrt(anzahl * 1.5))))
    for i, label in enumerate(namen):
        k = knoten(label, 430 if mitte else (i % spalten) * 350, i * 210 if mitte else (i // spalten) * 230)
        if mitte_id:
            edges.append(dict(id=secrets.token_hex(8), fromNode=mitte_id, toNode=k, fromSide='right', toSide='left', toEnd='arrow'))
        elif i and re.search(r'verbinde|verbunden|verbinden|pfeil', klein):
            edges.append(dict(id=secrets.token_hex(8), fromNode=nodes[i - 1]['id'], toNode=k, toEnd='arrow'))
    return pruefen({'nodes': nodes, 'edges': edges})


def bild_speichern(d):
    s = d.get('daten')
    if not isinstance(s, str) or len(s) > MAX_BILD * 4 // 3 + 4:
        raise Denkfehler('Das Bild darf hoechstens 5 MB gross sein.')
    try:
        roh = base64.b64decode(s, validate=True)
    except (ValueError, TypeError):
        raise Denkfehler('Ungueltiges Bild.')
    if not roh or len(roh) > MAX_BILD:
        raise Denkfehler('Das Bild darf hoechstens 5 MB gross sein.')
    endung = 'png' if roh.startswith(b'\x89PNG\r\n\x1a\n') else 'jpg' if roh.startswith(b'\xff\xd8\xff') \
        else 'webp' if roh.startswith(b'RIFF') and roh[8:12] == b'WEBP' else ''
    if not endung:
        raise Denkfehler('Bitte ein PNG-, JPEG- oder WebP-Bild verwenden.')
    with _sperre():
        bilder = os.path.join(_ort(), 'bilder')
        if os.path.islink(bilder):
            raise Denkfehler('Der Bildordner ist gesperrt.')
        os.makedirs(bilder, mode=0o700, exist_ok=True)
        belegt = sum(e.stat(follow_symlinks=False).st_size for e in os.scandir(bilder) if e.is_file(follow_symlinks=False))
        if belegt + len(roh) > MAX_PLATZ:
            raise Denkfehler('Der Bildspeicher ist voll. Bitte kleinere Bilder verwenden.')
        name = 'bilder/' + secrets.token_hex(12) + '.' + endung
        fd = os.open(os.path.join(_ort(), name), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(roh)
    return {'file': name}


def exportieren(kennung):
    d = _lesen(_pfad(kennung))
    buf = tempfile.TemporaryFile()
    try:
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            z.writestr('Mindmap.canvas', json.dumps(d, ensure_ascii=False, indent=2))
            for name in {n.get('file') for n in d.get('nodes', []) if n.get('type') == 'file'}:
                p = bild_pfad(name)
                if p:
                    z.write(p, name, compress_type=zipfile.ZIP_STORED)
        buf.seek(0)
        return buf
    except Exception:
        buf.close()
        raise
