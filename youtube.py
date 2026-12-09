#!/usr/bin/env python3
"""YouTube: Transkript holen und als Markdown aufbereiten.

Nutzt `youtube-transcript-api` (reines Python, im Benutzerverzeichnis installiert).
YouTube liefert die Untertitel seit einiger Zeit nur noch mit Token aus — der direkte
timedtext-Abruf kommt leer zurueck, die Bibliothek loest das.

Titel, Kanal und Dauer stehen nicht im Transkript; die werden aus der Videoseite gelesen.
Faellt das aus, ist das Transkript trotzdem da.
"""
import fcntl
import json
import os
import re
import time
import urllib.request

UA = ('Mozilla/5.0 (X11; Linux armv7l) AppleWebKit/537.36 (KHTML, like Gecko) '
      'Chrome/120.0 Safari/537.36')
KOPF = {'User-Agent': UA, 'Accept-Language': 'de-DE,de;q=0.9,en;q=0.8',
        'Cookie': 'CONSENT=YES+cb; SOCS=CAI'}

MAX_ZEICHEN = 20000


class YoutubeFehler(Exception):
    pass


def video_id(url_oder_id):
    """Aus beliebigen YouTube-Adressen die Video-ID holen."""
    s = (url_oder_id or '').strip()
    if re.fullmatch(r'[A-Za-z0-9_-]{11}', s):
        return s
    for muster in (r'[?&]v=([A-Za-z0-9_-]{11})',
                   r'youtu\.be/([A-Za-z0-9_-]{11})',
                   r'/shorts/([A-Za-z0-9_-]{11})',
                   r'/embed/([A-Za-z0-9_-]{11})',
                   r'/live/([A-Za-z0-9_-]{11})'):
        m = re.search(muster, s)
        if m:
            return m.group(1)
    raise YoutubeFehler('Das sieht nicht nach einem YouTube-Link aus: %s' % s[:60])


def _hole(url, timeout=20, maxbytes=2_000_000, versuche=2):
    for _ in range(versuche):
        try:
            req = urllib.request.Request(url, headers=KOPF)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read(maxbytes).decode('utf-8', 'replace')
        except Exception:
            time.sleep(1)
    return ''


def _kopfdaten(vid):
    """Titel, Kanal und Dauer aus der Videoseite. Fehlertolerant."""
    daten = {'titel': '', 'kanal': '', 'dauer': ''}
    html = _hole('https://www.youtube.com/watch?v=%s&hl=de' % vid)
    if not html:
        return daten
    m = re.search(r'<meta name="title" content="([^"]{1,200})"', html)
    if m:
        daten['titel'] = m.group(1)
    else:
        m = re.search(r'"title":\s*"([^"]{3,200})"', html)
        if m:
            daten['titel'] = m.group(1)
    m = re.search(r'"ownerChannelName":\s*"([^"]{1,120})"', html)
    if m:
        daten['kanal'] = m.group(1)
    m = re.search(r'"lengthSeconds":\s*"(\d+)"', html)
    if m:
        sek = int(m.group(1))
        daten['dauer'] = '%d:%02d' % (sek // 60, sek % 60)
    return daten


# --- Schonend mit YouTube: Zwischenspeicher, Abstand, Sperrpause -------------
# Alle Prozesse (Hauptagent und Subagenten) teilen sich das ueber Dateien.
ORDNER = os.path.expanduser('~/.config/pipix')
SPEICHER = os.path.join(ORDNER, 'transkript_cache')
TAKT = os.path.join(ORDNER, 'youtube_takt')
SPERRE = os.path.join(ORDNER, 'youtube_sperre.json')
ABSTAND = 20          # Sekunden zwischen zwei Abrufen
MAX_WARTEN = 100
PAUSE = 12 * 3600     # so lange Ruhe, wenn YouTube die Adresse sperrt


def gesperrt_bis():
    try:
        with open(SPERRE) as f:
            bis = float(json.load(f)['bis'])
    except (OSError, ValueError, KeyError):
        return 0
    return bis if bis > time.time() else 0


def _sperr_meldung(bis):
    return ('YouTube sperrt gerade die Adresse dieses Netzes (zu viele Abrufe). Pause bis %s. Keine weiteren '
            'Versuche und keine Umwege. SAG DEM NUTZER ZUERST DEN AUSWEG, der sofort geht: Auf der Videoseite in '
            'Chrome die Erweiterung "PIpix Post" oeffnen, Reiter "YouTube", "Transkript schicken" druecken. '
            'Dann liegt es im Postkasten ("Post?") und du fasst es zusammen. Ersatzweise kannst du nur '
            'kennzeichnen, was du ueber das Video aus anderen Quellen weisst, und sagst klar, dass es nicht '
            'das Video selbst ist.' % time.strftime('%d.%m. %H:%M', time.localtime(bis)))


def _ist_sperre(e):
    return type(e).__name__ in ('IpBlocked', 'RequestBlocked')


def _sperren():
    bis = time.time() + PAUSE
    with open(SPERRE, 'w') as f:
        json.dump({'bis': bis}, f)
    raise YoutubeFehler(_sperr_meldung(bis))


def _warte_auf_takt():
    """Einen Platz in der Schlange nehmen: Abrufe mit mindestens ABSTAND Sekunden dazwischen."""
    os.makedirs(ORDNER, exist_ok=True)
    with open(TAKT, 'a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        try:
            frei = float(f.read() or 0)
        except ValueError:
            frei = 0
        start = max(time.time(), frei)
        if start - time.time() > MAX_WARTEN:
            raise YoutubeFehler('Zu viele Videos auf einmal. Hoechstens 5 je Durchlauf; den Rest spaeter.')
        f.seek(0)
        f.truncate()
        f.write(str(start + ABSTAND))
    time.sleep(max(0, start - time.time()))


def transkript(url_oder_id, sprachen=None):
    """Transkript mit Zwischenspeicher; schont YouTube und stoppt bei Sperre."""
    vid = video_id(url_oder_id)
    datei = os.path.join(SPEICHER, vid + '.json')
    try:
        with open(datei, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        pass
    bis = gesperrt_bis()
    if bis:
        raise YoutubeFehler(_sperr_meldung(bis))
    _warte_auf_takt()
    bis = gesperrt_bis()                      # ein anderer kann inzwischen gesperrt worden sein
    if bis:
        raise YoutubeFehler(_sperr_meldung(bis))
    d = _abrufen(vid, sprachen)
    os.makedirs(SPEICHER, exist_ok=True)
    with open(datei, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False)
    return d


def _abrufen(url_oder_id, sprachen=None):
    """Vollstaendiges Transkript. Rueckgabe: dict mit id, titel, kanal, dauer, sprache, text."""
    vid = video_id(url_oder_id)
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except Exception:
        raise YoutubeFehler('youtube-transcript-api fehlt (pip3 install --user youtube-transcript-api)')
    sprachen = sprachen or ['de', 'de-DE', 'en', 'en-US']
    try:
        t = None
        api = YouTubeTranscriptApi()
        t = api.fetch(vid, languages=sprachen)
        stuecke = list(t)
    except Exception as e:
        if _ist_sperre(e):
            _sperren()
        # Zweiter Versuch: jede vorhandene Spur nehmen
        try:
            api = YouTubeTranscriptApi()
            liste = api.list(vid)
            erste = next(iter(liste))
            stuecke = list(erste.fetch())
        except Exception as zweiter:
            if _ist_sperre(zweiter):
                _sperren()
            raise YoutubeFehler('Kein Transkript fuer %s (%s)' % (vid, str(e)[:100]))
    if not stuecke:
        raise YoutubeFehler('Transkript war leer.')
    # Zeilenumbrueche an Satzenden, damit es lesbar bleibt
    saetze, puffer = [], ''
    for s in stuecke:
        puffer += (' ' if puffer else '') + s.text.replace('\n', ' ')
        if puffer.rstrip().endswith(('.', '!', '?', ':')) and len(puffer) > 60:
            saetze.append(puffer.strip())
            puffer = ''
    if puffer.strip():
        saetze.append(puffer.strip())
    text = '\n'.join(saetze)
    kopf = _kopfdaten(vid)
    return {
        'id': vid,
        'titel': kopf['titel'] or vid,
        'kanal': kopf['kanal'],
        'dauer': kopf['dauer'],
        'sprache': getattr(t, 'language_code', '') or '',
        'segmente': len(stuecke),
        'text': text,
    }


def transkript_text(url_oder_id, max_zeichen=MAX_ZEICHEN):
    """Lesbare Fassung fuer das Modell."""
    d = transkript(url_oder_id)
    text = d['text']
    if len(text) > max_zeichen:
        text = text[:max_zeichen].rsplit(' ', 1)[0] + '\n… (gekuerzt)'
    kopf = 'Video: %s' % d['titel']
    if d['kanal']:
        kopf += '\nKanal: %s' % d['kanal']
    if d['dauer']:
        kopf += '\nDauer: %s' % d['dauer']
    kopf += '\nSprache: %s · %d Segmente' % (d['sprache'] or '?', d['segmente'])
    return kopf + '\n\n' + text


def markdown(datei, url_oder_id, gliederung='', zusammenfassung=''):
    """Schreibt eine Markdown-Datei mit Kopf, Zusammenfassung, Gliederung und Transkript."""
    d = transkript(url_oder_id)
    zeilen = ['# %s' % d['titel'], '']
    if d['kanal']:
        zeilen.append('- **Kanal:** %s' % d['kanal'])
    if d['dauer']:
        zeilen.append('- **Dauer:** %s' % d['dauer'])
    zeilen.append('- **Quelle:** https://youtu.be/%s' % d['id'])
    zeilen.append('- **Transkript:** %d Segmente, %d Zeichen' % (d['segmente'], len(d['text'])))
    zeilen.append('- **Erstellt:** %s' % time.strftime('%d.%m.%Y %H:%M'))
    if zusammenfassung:
        zeilen += ['', '## Zusammenfassung', '', zusammenfassung.strip()]
    if gliederung:
        zeilen += ['', '## Gliederung', '', gliederung.strip()]
    zeilen += ['', '## Transkript', '', d['text'], '']
    inhalt = '\n'.join(zeilen)
    with open(datei, 'w') as f:
        f.write(inhalt)
    return datei, d


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)
    print(transkript_text(sys.argv[1])[:800])
