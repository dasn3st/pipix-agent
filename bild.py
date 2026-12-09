#!/usr/bin/env python3
"""PIpix kann jetzt sehen.

Drei Quellen:
  * ein Bild von der Platte oder aus dem Netz   -> ansehen()
  * ein Screenshot einer Webseite (Chromium)     -> seite_ansehen()
  * ein Standbild aus einem YouTube-Video        -> video_bild()

Das Modell (deepseek-v4.1-flash ueber ollama.com) nimmt Bilder im Ollama-Format:
    messages: [{"role": "user", "content": "<Frage>", "images": ["<base64>"]}]
Der OpenAI-Stil (content als Array mit image_url) wird dort abgelehnt — getestet.

Alles laeuft mit Zeitlimits und raeumt hinter sich auf. Chromium und yt-dlp werden
sofort beendet, damit der Pi den Speicher zurueckbekommt.
"""
import base64
import io
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request

import web

ORDNER = os.path.expanduser('~/.config/pipix')
MAX_KANTE = 896
SEHMODELL = os.environ.get('PIPIX_BILDMODELL') or 'deepseek-v4.1-flash:1017'
ZEIT = 90


class BildFehler(Exception):
    pass


def _schluessel():
    try:
        with open(os.path.join(ORDNER, 'geheim.json')) as f:
            return json.load(f).get('ollama_key', '')
    except Exception:
        return ''


def _modell():
    try:
        with open(os.path.join(ORDNER, 'model.json')) as f:
            return json.load(f).get('name') or 'deepseek-v4.1-flash'
    except Exception:
        return 'deepseek-v4.1-flash'


def _b64(pfad, max_kante=MAX_KANTE):
    """Bild laden, auf max_kante verkleinern, als JPEG-Base64 zurueckgeben."""
    try:
        from PIL import Image
    except Exception:
        raise BildFehler('Pillow fehlt auf diesem Rechner.')
    try:
        im = Image.open(pfad)
    except Exception as e:
        raise BildFehler('Bild nicht lesbar: %s' % e)
    im = im.convert('RGB')
    if max(im.size) > max_kante:
        faktor = max_kante / float(max(im.size))
        im = im.resize((max(1, int(im.width * faktor)), max(1, int(im.height * faktor))))
    puffer = io.BytesIO()
    im.save(puffer, format='JPEG', quality=82)
    return base64.b64encode(puffer.getvalue()).decode()


def frage_zum_bild(b64, frage, timeout=ZEIT):
    """Schickt ein Bild mit einer Frage an das Modell."""
    key = _schluessel()
    if not key:
        raise BildFehler('Kein Modellschluessel hinterlegt.')
    # Erst das erprobte Sehmodell, dann das gewaehlte (das vielleicht gar keine Bilder kann)
    fehler = None
    for modell in dict.fromkeys((SEHMODELL, _modell())):
        try:
            return _frage_modell(modell, key, b64, frage, timeout)
        except BildFehler as e:
            fehler = e
    raise fehler


def _frage_modell(modell, key, b64, frage, timeout):
    body = json.dumps({
        'model': modell,
        'stream': False,
        'messages': [{'role': 'user',
                       'content': frage or 'Beschreibe das Bild in zwei Saetzen.',
                       'images': [b64]}],
    }).encode()
    req = urllib.request.Request('https://ollama.com/api/chat', body,
                                 {'Authorization': 'Bearer ' + key,
                                  'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            daten = json.load(r)
    except Exception as e:
        raise BildFehler('Modell nicht erreichbar: %s' % str(e)[:100])
    antwort = ((daten.get('message') or {}).get('content') or '').strip()
    return antwort or '(keine Beschreibung erhalten)'


def ansehen(quelle, frage=''):
    """Bild von der Platte oder aus dem Netz ansehen."""
    quelle = (quelle or '').strip()
    if not quelle:
        raise BildFehler('Keine Bildquelle angegeben.')
    if quelle.startswith(('http://', 'https://')):
        web._pruefe_ziel(quelle)
        ziel = os.path.join(tempfile.gettempdir(), 'pipix-bild-%d' % os.getpid())
        roh, _ = web.hole_bytes(quelle)
        with open(ziel, 'wb') as f:
            f.write(roh)
        try:
            return frage_zum_bild(_b64(ziel), frage)
        finally:
            try:
                os.unlink(ziel)
            except Exception:
                pass
    pfad = os.path.expanduser(quelle)
    if not os.path.exists(pfad):
        raise BildFehler('Datei nicht gefunden: %s' % pfad)
    return frage_zum_bild(_b64(pfad), frage)


def seite_ansehen(url, frage='', breite=900, hoehe=1400):
    """Screenshot einer Webseite machen und das Bild beschreiben lassen.

    Nutzt denselben ueberwachten Browser-Lauf wie web.seite_js: ein Browser zur
    Zeit, RAM-Pruefung vorher, hartes Ende, Kosten im Rueckgabetext."""
    url = (url or '').strip()
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    ziel = os.path.join(tempfile.gettempdir(), 'pipix-seite-%d.png' % os.getpid())
    try:
        try:
            _ok, info = web.browser_lauf(url, ziel=ziel, breite=breite, hoehe=hoehe, art='shot',
                                         timeout=45)
        except web.NetzFehler as e:
            # Schwere Seite: statt aufzugeben die Textfassung holen.
            try:
                text = web.seite_lesen(url, 4000)
                return ('Der Browser kam bei dieser Seite nicht durch (%s). '
                        'Hier die Textfassung:\n\n%s' % (e, text))
            except web.NetzFehler:
                raise BildFehler('%s Und die Textfassung war auch nicht zu holen. '
                                 'Nimm eine andere Quelle.' % e)
        antwort = frage_zum_bild(_b64(ziel), frage or 'Was zeigt diese Webseite? Zwei Saetze.')
        return antwort + '\n\n' + web.browser_kosten(info)
    finally:
        try:
            os.unlink(ziel)
        except Exception:
            pass


def video_bild(url_oder_id, sekunde=10, frage=''):
    """Standbild aus einem YouTube-Video holen und beschreiben lassen."""
    vid = None
    try:
        import youtube
        vid = youtube.video_id(url_oder_id)
    except Exception:
        raise BildFehler('Das ist kein YouTube-Link.')
    try:                                    # waehrend der YouTube-Pause keine weiteren Abrufe
        bis = youtube.gesperrt_bis()
    except Exception:
        bis = 0
    if bis:
        raise BildFehler('YouTube sperrt gerade die Adresse dieses Netzes. Pause bis %s. '
                         'Bilder spaeter holen.' % time.strftime('%d.%m. %H:%M', time.localtime(bis)))
    ytdlp = shutil.which('yt-dlp') or os.path.expanduser('~/.local/bin/yt-dlp')
    if not os.path.exists(ytdlp) and not shutil.which('yt-dlp'):
        raise BildFehler('yt-dlp fehlt (pip3 install --user yt-dlp)')
    if not shutil.which('ffmpeg'):
        raise BildFehler('ffmpeg fehlt.')
    stream = _stream_url(vid, ytdlp)
    ziel = os.path.join(tempfile.gettempdir(), 'pipix-frame-%d.jpg' % os.getpid())
    try:
        subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-ss', str(int(sekunde)),
                        '-i', stream, '-frames:v', '1', '-y', ziel],
                       capture_output=True, timeout=60)
        if not os.path.exists(ziel):
            raise BildFehler('Kein Bild aus dem Video erhalten.')
        return frage_zum_bild(_b64(ziel),
                              frage or 'Was ist auf diesem Standbild zu sehen? Zwei Saetze.')
    finally:
        try:
            os.unlink(ziel)
        except Exception:
            pass


if __name__ == '__main__':
    import sys
    print(__doc__)
    if len(sys.argv) > 1:
        print(ansehen(sys.argv[1], ' '.join(sys.argv[2:])))


def video_bilder(url_oder_id, sekunden=None, frage=''):
    """Mehrere Standbilder aus einem Video — guenstig, weil der Stream einmal laeuft."""
    sekunden = [int(x) for x in (sekunden or [10])][:6]
    teile = []
    for i, sek in enumerate(sekunden, 1):
        try:
            teile.append('Bild %d (bei %d s):\n%s' % (i, sek, video_bild(url_oder_id, sek, frage)))
        except BildFehler as e:
            teile.append('Bild %d (bei %d s): %s' % (i, sek, e))
    return '\n\n'.join(teile) if teile else 'Keine Bilder erhalten.'
