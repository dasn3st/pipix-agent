#!/usr/bin/env python3
"""Kalender: eigene Termine (mit Erinnerung) und abonnierte Kalender (Google, iCloud, Outlook, Nextcloud
ueber ihre geheime iCal-Adresse, nur lesend). Nur Standardbibliothek.

  python3 kalender.py [tage]        Termine anzeigen
"""
import contextlib
import datetime as dt
import fcntl
import json
import os
import re
import secrets
import sys
import time
import urllib.parse
import urllib.request

try:
    from zoneinfo import ZoneInfo
except ImportError:                                      # sehr altes Python
    ZoneInfo = None

ORDNER = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
TAGE = ('MO', 'TU', 'WE', 'TH', 'FR', 'SA', 'SU')
_cache = {}                                              # url -> (zeit, text)


def _lese(name, sonst):
    try:
        with open(os.path.join(ORDNER, name), encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, type(sonst)) else sonst
    except Exception:
        return sonst


@contextlib.contextmanager
def _aendern(name):
    os.makedirs(ORDNER, exist_ok=True)
    pfad = os.path.join(ORDNER, name)
    with open(pfad + '.lock', 'w') as sperre:
        fcntl.flock(sperre, fcntl.LOCK_EX)
        daten = _lese(name, [])
        yield daten
        with open(os.open(pfad + '.neu', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
            json.dump(daten, f, ensure_ascii=False)
        os.replace(pfad + '.neu', pfad)


# ---------------------------------------------------------------- eigene Termine
def eintragen(titel, datum, uhrzeit=None, dauer_min=60, ort='', erinnern_min=None):
    """(termin, fehler). datum 'JJJJ-MM-TT', uhrzeit 'HH:MM' (ohne: ganzer Tag)."""
    titel = ' '.join(str(titel or '').split())[:200]
    if not titel:
        return None, 'Der Termin braucht einen Namen.'
    try:
        tag = dt.date.fromisoformat(str(datum).strip())
        zeit = dt.datetime.strptime(str(uhrzeit).strip(), '%H:%M').time() if uhrzeit else None
        dauer = max(0, min(14 * 1440, int(float(dauer_min or 60))))
        vorher = None if erinnern_min in (None, '') else max(0, min(14 * 1440, int(float(erinnern_min))))
    except (TypeError, ValueError):
        return None, 'Datum bitte als JJJJ-MM-TT und Uhrzeit als HH:MM.'
    start = dt.datetime.combine(tag, zeit or dt.time()).timestamp()
    ende = start + (dauer * 60 if zeit else 86400)
    t = {'id': secrets.token_hex(4), 'titel': titel, 'start': start, 'ende': ende, 'ort': str(ort or '')[:200],
         'ganztags': zeit is None}
    if vorher is not None and start > time.time():
        t['erinnern'] = start - vorher * 60              # schickt der Agent selbst, siehe faellige()
    with _aendern('kalender.json') as liste:
        liste.append(t)
    return t, ''


def loeschen(kennung):
    with _aendern('kalender.json') as liste:
        t = next((x for x in liste if x.get('id') == kennung), None)
        if not t:
            return False
        liste.remove(t)
    return True


def faellige(jetzt=None):
    """Termine, an die jetzt erinnert werden soll; jeder genau einmal."""
    jetzt = jetzt or time.time()
    reif = lambda t: t.get('erinnern') and t['erinnern'] <= jetzt
    if not any(reif(t) for t in _lese('kalender.json', [])):
        return []
    with _aendern('kalender.json') as liste:
        aus = [dict(t) for t in liste if reif(t)]
        for t in liste:
            if reif(t):
                t.pop('erinnern')
    return [t for t in aus if t['ende'] > jetzt]         # nichts Laengstvergangenes nachholen


# ---------------------------------------------------------------- abonnierte Kalender
def quellen():
    return _lese('kalender-quellen.json', [])


def abonnieren(name, url):
    """Fehlertext oder ''. Die Adresse ist geheim wie ein Schluessel und wird nie wieder angezeigt."""
    name = ' '.join(str(name or '').split())[:40] or 'Kalender'
    url = re.sub(r'^webcals?://', 'https://', str(url or '').strip())
    if urllib.parse.urlparse(url).scheme != 'https' or len(url) > 1000:
        return 'Die Adresse muss mit https:// oder webcal:// beginnen.'
    try:
        if 'BEGIN:VCALENDAR' not in _hole(url, frisch=True):
            return 'Unter der Adresse liegt kein Kalender (keine iCal-Datei).'
    except Exception as e:
        return 'Adresse nicht erreichbar: %s' % type(e).__name__
    with _aendern('kalender-quellen.json') as liste:
        liste[:] = [q for q in liste if q.get('name') != name] + [{'name': name, 'url': url}]
    return ''


def abbestellen(name):
    with _aendern('kalender-quellen.json') as liste:
        vorher = len(liste)
        liste[:] = [q for q in liste if q.get('name') != name]
        return len(liste) < vorher


def _hole(url, frisch=False):
    alt = _cache.get(url)
    if alt and not frisch and time.time() - alt[0] < 600:
        return alt[1]
    anfrage = urllib.request.Request(url, headers={'User-Agent': 'pipix-kalender'})
    try:
        with urllib.request.urlopen(anfrage, timeout=20) as r:
            text = r.read(5 * 1024 * 1024).decode('utf-8', 'replace')
    except Exception:
        if alt:
            return alt[1]                                # lieber der alte Stand als gar keiner
        raise
    _cache[url] = (time.time(), text)
    return text


def _felder(text):
    """VEVENT-Bloecke als Liste von {NAME: [(parameter, wert)]}. Unterbloecke (Alarme) zaehlen nicht."""
    zeilen = re.sub(r'\r?\n[ \t]', '', text).splitlines()
    block, tiefe = None, 0
    for z in zeilen:
        if z == 'BEGIN:VEVENT':
            block, tiefe = {}, 0
        elif block is None:
            continue
        elif z.startswith('BEGIN:'):
            tiefe += 1
        elif z.startswith('END:') and tiefe:
            tiefe -= 1
        elif z == 'END:VEVENT':
            yield block
            block = None
        elif not tiefe and ':' in z:
            kopf, wert = z.split(':', 1)
            name, _, par = kopf.partition(';')
            block.setdefault(name.upper(), []).append((par, wert))


def _zeit(par, wert):
    """(datetime ohne oder mit Zone, ganztags)."""
    if len(wert) == 8:
        return dt.datetime.strptime(wert, '%Y%m%d'), True
    d = dt.datetime.strptime(wert.rstrip('Z'), '%Y%m%dT%H%M%S')
    if wert.endswith('Z'):
        return d.replace(tzinfo=dt.timezone.utc), False
    m = re.search(r'TZID="?([^";:]+)', par)
    if m and ZoneInfo:
        try:
            return d.replace(tzinfo=ZoneInfo(m.group(1))), False
        except Exception:
            pass
    return d, False


def _klar(wert):
    return wert.replace('\\n', ' ').replace('\\N', ' ').replace('\\,', ',').replace('\\;', ';').replace('\\\\', '\\').strip()


def _nter(jahr, monat, angabe):
    """'2TU' / '-1FR' -> Datum in diesem Monat."""
    m = re.match(r'([+-]?\d)?([A-Z]{2})$', angabe)
    if not m or m.group(2) not in TAGE:
        return None
    n, wt = int(m.group(1) or 1), TAGE.index(m.group(2))
    alle = [dt.date(jahr, monat, t) for t in range(1, 32)
            if _gibt(jahr, monat, t) and dt.date(jahr, monat, t).weekday() == wt]
    try:
        return alle[n - 1 if n > 0 else n]
    except IndexError:
        return None


def _gibt(j, m, t):
    try:
        dt.date(j, m, t)
        return True
    except ValueError:
        return False


def _wiederholungen(start, regel, bis_ts):
    """Alle Startzeiten einer RRULE (die gaengigen Faelle: taeglich, woechentlich, monatlich, jaehrlich)."""
    r = dict(x.split('=', 1) for x in regel.split(';') if '=' in x)
    art, schritt = r.get('FREQ'), max(1, int(r.get('INTERVAL', 1)))
    anzahl = int(r.get('COUNT', 0)) or None
    ende = bis_ts
    if r.get('UNTIL'):
        u, ganz = _zeit('', r['UNTIL'])
        ende = min(ende, u.timestamp() + (86399 if ganz else 0))
    tage = [t for t in r.get('BYDAY', '').split(',') if t]
    gezaehlt = 0
    for i in range(0, 4000):
        if art == 'DAILY':
            kandidaten = [start + dt.timedelta(days=i * schritt)]
            if tage:
                kandidaten = [k for k in kandidaten if TAGE[k.weekday()] in tage]
        elif art == 'WEEKLY':
            montag = start - dt.timedelta(days=start.weekday()) + dt.timedelta(weeks=i * schritt)
            wt = sorted(TAGE.index(t[-2:]) for t in tage if t[-2:] in TAGE) or [start.weekday()]
            kandidaten = [montag + dt.timedelta(days=d) for d in wt]
        elif art in ('MONTHLY', 'YEARLY'):
            monate = start.month - 1 + i * schritt * (1 if art == 'MONTHLY' else 12)
            j, m = start.year + monate // 12, monate % 12 + 1
            if art == 'MONTHLY' and tage:
                kandidaten = [start.replace(year=j, month=m, day=d.day) for d in (_nter(j, m, t) for t in tage) if d]
            else:
                t = int(r.get('BYMONTHDAY', str(start.day)).split(',')[0])
                kandidaten = [start.replace(year=j, month=m, day=t)] if _gibt(j, m, t) else []
        else:
            yield start
            return
        for k in sorted(kandidaten):
            if k < start:
                continue
            if k.timestamp() > ende or (anzahl and gezaehlt >= anzahl):
                return
            gezaehlt += 1
            yield k
        if kandidaten and min(kandidaten).timestamp() > ende:
            return


def aus_ics(text, von, bis, quelle=''):
    """Termine aus einer iCal-Datei, die das Fenster [von, bis) beruehren."""
    bloecke = list(_felder(text))
    ersetzt = {}                                          # uid -> {urspruengliche Startzeit}
    for b in bloecke:
        if 'RECURRENCE-ID' in b and 'UID' in b:
            try:
                ersetzt.setdefault(b['UID'][0][1], set()).add(_zeit(*b['RECURRENCE-ID'][0])[0].timestamp())
            except ValueError:
                pass
    for b in bloecke:
        try:
            if 'DTSTART' not in b or (b.get('STATUS') or [('', '')])[0][1] == 'CANCELLED':
                continue
            start, ganz = _zeit(*b['DTSTART'][0])
            if 'DTEND' in b:
                dauer = _zeit(*b['DTEND'][0])[0].timestamp() - start.timestamp()
            else:
                m = re.match(r'P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?', (b.get('DURATION') or [('', 'P')])[0][1])
                w, d, h, mi = (int(x or 0) for x in (m.groups() if m else (0, 0, 0, 0)))
                dauer = (w * 7 + d) * 86400 + h * 3600 + mi * 60 or (86400 if ganz else 3600)
            aus = {_zeit(p, w)[0].timestamp() for p, werte in b.get('EXDATE', []) for w in werte.split(',')}
            regel = b.get('RRULE') if 'RECURRENCE-ID' not in b else None
            if regel:
                aus |= ersetzt.get((b.get('UID') or [('', '')])[0][1], set())
            for s in (_wiederholungen(start, regel[0][1], bis) if regel else [start]):
                ts = s.timestamp()
                if ts in aus or ts >= bis or ts + max(dauer, 1) <= von:
                    continue
                yield {'id': '', 'titel': _klar((b.get('SUMMARY') or [('', '(ohne Titel)')])[0][1])[:200],
                       'ort': _klar((b.get('LOCATION') or [('', '')])[0][1])[:200],
                       'start': ts, 'ende': ts + dauer, 'ganztags': ganz, 'quelle': quelle}
        except (ValueError, OverflowError, KeyError):
            continue


# ---------------------------------------------------------------- alles zusammen
def termine(tage=14):
    """(liste, fehler): ab heute 0 Uhr, nach Zeit sortiert."""
    von = dt.datetime.combine(dt.date.today(), dt.time()).timestamp()
    bis = von + max(1, min(400, int(tage))) * 86400
    liste = [dict(t, quelle='') for t in _lese('kalender.json', []) if t['start'] < bis and t['ende'] > von]
    fehler = []
    for q in quellen():
        try:
            liste.extend(aus_ics(_hole(q['url']), von, bis, q['name']))
        except Exception as e:
            fehler.append('%s nicht erreichbar (%s)' % (q['name'], type(e).__name__))
    return sorted(liste, key=lambda t: (t['start'], t['titel']))[:200], fehler


def wann(t):
    d = dt.datetime.fromtimestamp(t['start'])
    heute = dt.date.today()
    tag = 'heute' if d.date() == heute else 'morgen' if d.date() == heute + dt.timedelta(1) \
        else '%s %02d.%02d.' % (('Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So')[d.weekday()], d.day, d.month)
    return tag if t.get('ganztags') else '%s %02d:%02d' % (tag, d.hour, d.minute)


def als_text(tage=14):
    liste, fehler = termine(tage)
    zeilen = ['%s · %s%s%s%s' % (wann(t), t['titel'], ' (%s)' % t['ort'] if t['ort'] else '',
                                 ' [%s]' % t['quelle'] if t['quelle'] else '', ' #%s' % t['id'] if t['id'] else '')
              for t in liste]
    return '\n'.join(zeilen + fehler) or 'Keine Termine in den nächsten %d Tagen.' % int(tage)


if __name__ == '__main__':
    print(als_text(int(sys.argv[1]) if len(sys.argv) > 1 else 14))
