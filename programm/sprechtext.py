#!/usr/bin/env python3
"""Text fuer die Sprachausgabe aufbereiten: nur lesen, was man hoeren will.

Entfernt Emojis, Markdown, Links, Pfade und Zeichenketten; schreibt Zahlen, Uhrzeiten, Daten,
Einheiten und Abkuerzungen so aus, wie man sie spricht; macht aus Binde- und Gedankenstrichen
Pausen oder Leerzeichen. Reine Funktion, ohne Netz.
"""
import re

MONATE = ['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September',
          'Oktober', 'November', 'Dezember']
EINHEITEN = [
    (r'°\s?C\b', ' Grad Celsius'), (r'°', ' Grad'), (r'\bGHz\b', ' Gigahertz'), (r'\bMHz\b', ' Megahertz'),
    (r'\bGB\b', ' Gigabyte'), (r'\bMB\b', ' Megabyte'), (r'\bKB\b', ' Kilobyte'), (r'\bkB\b', ' Kilobyte'),
    (r'\bmAh\b', ' Milliamperestunden'), (r'\bkm/h\b', ' Kilometer pro Stunde'),
    (r'\bms\b', ' Millisekunden'), (r'(?<=\d)\s?V\b', ' Volt'), (r'(?<=\d)\s?A\b', ' Ampere'),
    (r'(?<=\d)\s?W\b', ' Watt'), (r'%', ' Prozent'), (r'€', ' Euro'), (r'\$', ' Dollar'),
]
ABKUERZUNGEN = [
    (r'\bz\.\s?B\.', 'zum Beispiel'), (r'\bd\.\s?h\.', 'das heißt'), (r'\bu\.\s?a\.', 'unter anderem'),
    (r'\bbzw\.', 'beziehungsweise'), (r'\bca\.', 'circa'), (r'\busw\.', 'und so weiter'),
    (r'\bggf\.', 'gegebenenfalls'), (r'\bvs\.?', 'gegen'), (r'\bVB\b', 'Verhandlungsbasis'),
    (r'\bTG\b', 'Telegram'), (r'\bRAM\b', 'Arbeitsspeicher'), (r'\bCPU\b', 'Prozessor'),
    (r'\bSSH\b', 'S S H'), (r'\bWLAN\b', 'W-Lan'), (r'\bURL\b', 'Adresse'),
]


def _datum(m):
    t, mo, j = int(m.group(1)), int(m.group(2)), m.group(3)
    if not (1 <= t <= 31 and 1 <= mo <= 12):
        return m.group(0)
    return '%d. %s%s' % (t, MONATE[mo - 1], (' ' + j) if j and len(j) == 4 else '')


def _uhr(m):
    h, mi = int(m.group(1)), int(m.group(2))
    if h > 24 or mi > 59:
        return m.group(0)
    return '%d Uhr' % h if mi == 0 else '%d Uhr %d' % (h, mi)


def fuer_sprache(text):
    t = str(text or '').replace('\r', '')
    # Code, Links, Adressen, Pfade
    t = re.sub(r'```.*?```', ' ', t, flags=re.S)
    t = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', t)
    t = re.sub(r'https?://\S+|www\.\S+', ' ', t)
    t = re.sub(r'(?<!\w)(?:~|\.)?/[\w./\-]{3,}', ' ', t)
    t = re.sub(r'\b\d{1,3}(?:\.\d{1,3}){3}\b', 'eine Adresse', t)
    # Emojis und Symbole
    t = re.sub('[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍]', ' ', t)
    t = t.replace('→', ', dann ').replace('←', ' ').replace('↔', ' ').replace('…', '.')
    # Markdown, Tabellen
    zeilen = []
    for z in t.split('\n'):
        z = z.strip()
        if not z or z.count('|') >= 2 or set(z) <= set('-|: =_*'):
            continue
        z = re.sub(r'^(?:[-*•>]+|\d+[.)])\s+', '', z)
        z = re.sub(r'^#+\s*', '', z)
        zeilen.append(z if z[-1:] in '.!?:;' else z + '.')
    t = ' '.join(zeilen)
    t = t.replace('**', '').replace('__', '').replace('`', '').replace('*', '').replace('#', ' ')
    # Datum, Uhrzeit
    t = re.sub(r'\b(\d{1,2})\.(\d{1,2})\.(\d{4})?(?!\d)', lambda m: _datum(m), t)
    t = re.sub(r'\b(\d{1,2}):(\d{2})(?::\d{2})?\b', _uhr, t)
    # Zahlen: Dezimalkomma sprechen, Tausenderpunkte raus
    t = re.sub(r'(?<=\d)\.(?=\d{3}\b)', '', t)
    t = re.sub(r'(?<=\d),(?=\d)', ' Komma ', t)
    t = re.sub(r'(?<=\d)\.(?=\d)', ' Punkt ', t)
    for muster, ersatz in ABKUERZUNGEN + EINHEITEN:
        t = re.sub(muster, ersatz, t)
    # Striche: Gedankenstrich = Pause, Bindestrich in Woertern = zusammenlesen
    t = re.sub(r'\s[–—-]+\s', ', ', t)
    t = re.sub(r'(?<=\w)[–—]+(?=\w)', ' ', t)
    t = re.sub(r'(?<=[A-Za-zÄÖÜäöüß])-(?=[A-Za-zÄÖÜäöüß])', '', t)   # Prozessor-Last -> ProzessorLast (ein Wort)
    t = re.sub(r'(?<=\d)-(?=\d)', ' bis ', t)
    t = t.replace('-', ' ')
    t = t.replace('&', ' und ').replace('+', ' plus ').replace('=', ' gleich ').replace('/', ' oder ')
    t = re.sub(r'[()\[\]{}<>"„“”«»]', ' ', t)
    t = re.sub(r'[~^\\|]', ' ', t)
    # Satzzeichen aufraeumen
    t = re.sub(r'\s+([,.;:!?])', r'\1', t)
    t = re.sub(r'([,.;:!?])(?:\s*[,.;:])+', r'\1', t)
    t = re.sub(r'\s+', ' ', t).strip(' ,;')
    return t


if __name__ == '__main__':
    import sys
    print(fuer_sprache(' '.join(sys.argv[1:]) or sys.stdin.read()))
