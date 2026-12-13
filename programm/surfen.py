"""Der Browser auf dem Pi, vom Menschen selbst bedient (Weboberflaeche): ansehen, klicken, tippen, anmelden.

Er hat ein eigenes, bleibendes Profil, damit Anmeldungen erhalten bleiben. PIpix darf dieses Profil erst
mitbenutzen, wenn der Schalter an ist. Passwoerter tippt hier nur der Mensch; nichts davon wird protokolliert.
Wie beim Agenten geht der Verkehr nur ins offene Netz, nie ins Heimnetz."""
import shutil
import threading
import time

import browser

_b = None
_sperre = threading.RLock()
TASTEN = {'Enter': 13, 'Backspace': 8, 'Tab': 9, 'Escape': 27, 'Delete': 46, 'ArrowLeft': 37, 'ArrowUp': 38,
          'ArrowRight': 39, 'ArrowDown': 40, 'Home': 36, 'End': 35, 'PageUp': 33, 'PageDown': 34}


def _zahl(wert, unten, oben):
    return max(unten, min(oben, int(float(wert))))


def _offen(benutzt=True):
    if not _b or not _b.p or _b.p.poll() is not None:
        raise browser.BrowserFehler('Der Browser ist zu.')
    if benutzt:
        _b._wach()                               # nur echte Schritte halten ihn wach, nicht das Auffrischen
    neu = getattr(_b, '_neues_fenster', None)
    if neu:                                      # ein Klick hat ein neues Fenster geoeffnet (Anmeldefenster)
        _b._neues_fenster = None
        _b.sitzung = _b._ruf('Target.attachToTarget', {'targetId': neu, 'flatten': True}, sitzung=False)['sessionId']
        _b._ruf('Page.enable')
    return _b


def _groesse(b, breite, hoehe):
    b._ruf('Emulation.setDeviceMetricsOverride', {'width': _zahl(breite, 320, 1400), 'height': _zahl(hoehe, 300, 1400),
                                                   'deviceScaleFactor': 1, 'mobile': False})


def tun(daten):
    """Ein Schritt des Menschen. Gibt {'bild': jpeg-b64, 'url': ...} zurueck."""
    global _b
    was = daten.get('was')
    with _sperre:
        if was == 'zu':
            if _b:
                _b.schliessen()
            return {'ok': True}
        if was == 'loeschen':                    # alle Anmeldungen vergessen
            if _b:
                _b.schliessen()
            with browser.profil_sperre() as frei:
                if not frei:
                    raise browser.BrowserFehler('PIpix benutzt den Browser gerade. Gleich nochmal.')
                shutil.rmtree(browser.KONTEN, ignore_errors=True)
            return {'ok': True}
        if was == 'auf':
            if not _b:
                _b = browser.Browser(live=False, konten='pflicht')
            _b._start()
            _b._wach()
            _groesse(_b, daten.get('breite', 800), daten.get('hoehe', 700))
        b = _offen(was != 'bild')
        if was == 'gehe':
            url = str(daten.get('url') or '').strip()
            if url and '://' not in url:
                url = 'https://' + url if '.' in url.split('/')[0] and ' ' not in url else \
                    'https://duckduckgo.com/?q=' + browser.urllib.parse.quote(url)
            try:
                browser.web._pruefe_ziel(url)
            except browser.web.NetzFehler as e:
                raise browser.BrowserFehler(str(e))
            r = b._ruf('Page.navigate', {'url': url}, warten=90)
            if r.get('errorText'):
                raise browser.BrowserFehler('Seite nicht erreichbar: ' + r['errorText'])
        elif was == 'klick':
            x, y = _zahl(daten.get('x'), 0, 1400), _zahl(daten.get('y'), 0, 1400)
            for art in ('mousePressed', 'mouseReleased'):
                b._ruf('Input.dispatchMouseEvent', {'type': art, 'x': x, 'y': y, 'button': 'left', 'clickCount': 1})
        elif was == 'rolle':
            b._ruf('Input.dispatchMouseEvent', {'type': 'mouseWheel', 'x': 200, 'y': 200, 'deltaX': 0,
                                                'deltaY': _zahl(daten.get('dy'), -2000, 2000)})
        elif was == 'text':
            b._ruf('Input.insertText', {'text': str(daten.get('text') or '')[:2000]})
        elif was == 'taste':
            taste = str(daten.get('taste') or '')
            if taste == 'alles':
                b._ruf('Input.dispatchKeyEvent', {'type': 'keyDown', 'key': 'a', 'code': 'KeyA', 'modifiers': 2,
                                                  'commands': ['selectAll']})
                b._ruf('Input.dispatchKeyEvent', {'type': 'keyUp', 'key': 'a', 'code': 'KeyA', 'modifiers': 2})
            elif taste in TASTEN:
                for art in ('keyDown', 'keyUp'):
                    b._ruf('Input.dispatchKeyEvent', {'type': art, 'key': taste, 'code': taste,
                                                      'windowsVirtualKeyCode': TASTEN[taste],
                                                      'text': '\r' if taste == 'Enter' and art == 'keyDown' else ''})
        elif was == 'zurueck':
            v = b._ruf('Page.getNavigationHistory')
            if v['currentIndex'] > 0:
                b._ruf('Page.navigateToHistoryEntry', {'entryId': v['entries'][v['currentIndex'] - 1]['id']})
        elif was == 'neu_laden':
            b._ruf('Page.reload')
        elif was == 'groesse':
            _groesse(b, daten.get('breite'), daten.get('hoehe'))
        return _ansicht()


def _ansicht(sek=30):
    """Bild und Adresse. Beim Seitenwechsel ist Chromium kurz nicht ansprechbar (auf dem Pi ~1 s): abwarten."""
    ende = time.time() + sek
    while True:
        try:
            b = _offen(False)                    # ein neues Fenster wird hier mit uebernommen
            v = b._ruf('Page.getNavigationHistory')
            bild = b._ruf('Page.captureScreenshot', {'format': 'jpeg', 'quality': 55}, warten=60)['data']
            return {'bild': bild, 'url': v['entries'][v['currentIndex']]['url'][:2000]}
        except browser.BrowserFehler:
            if time.time() > ende or not _b.p or _b.p.poll() is not None:
                raise
            time.sleep(0.7)
