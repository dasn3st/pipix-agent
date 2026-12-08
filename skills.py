#!/usr/bin/env python3
"""PIpix Skills im SKILL.md-Standard (Agent Skills — wie Claude, Hermes Agent, OpenClaw).

Ein Skill ist ein Ordner mit einer SKILL.md:

    ---
    name: netz-inventur
    description: Nutze das, wenn alle Geraete im Heimnetz erfasst werden sollen.
    ---
    ## Wann
    ## Schritte
    ## Stolpersteine
    ## Erfolg pruefen

Ablage:  ~/.config/pipix/skills/gelernt/<name>/      (von PIpix selbst geschrieben)
         ~/.config/pipix/skills/installiert/<name>/  (aus dem Oekosystem, nur auf Befehl)
Bilanz:  ~/.config/pipix/skills_bilanz.json          (genutzt / geklappt / gescheitert)

Progressive Disclosure: im Prompt stehen nur Name + Beschreibung; den vollen Text
holt sich der Agent mit dem Werkzeug skill_laden, wenn er ihn braucht.
Skripte in Skills laufen NIE automatisch — nur ueber den Bestaetigungsweg.

Nur Standardbibliothek.

CLI:  skills.py                     Liste mit Bilanz
      skills.py --zeigen <name>     SKILL.md ausgeben
      skills.py --installieren <git-url|ordner>
      skills.py --weg <name>        in den Papierkorb
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ORDNER = os.path.expanduser('~/.config/pipix')
SKILLS = os.path.join(ORDNER, 'skills')
GELERNT = os.path.join(SKILLS, 'gelernt')
INSTALLIERT = os.path.join(SKILLS, 'installiert')
PAPIERKORB = os.path.join(SKILLS, '.papierkorb')
BILANZ = os.path.join(ORDNER, 'skills_bilanz.json')
MAX_ORDNER_BYTES = 5 * 1024 * 1024


# --------------------------------------------------------------------------
# SKILL.md lesen/schreiben (minimales YAML-Frontmatter, ohne PyYAML)
# --------------------------------------------------------------------------
def _wert(roh):
    roh = roh.strip()
    if len(roh) >= 2 and roh[0] == roh[-1] == '"':
        try:
            return json.loads(roh)
        except Exception:
            return roh[1:-1]
    if len(roh) >= 2 and roh[0] == roh[-1] == "'":
        return roh[1:-1].replace("''", "'")
    return roh


def frontmatter(text):
    """(felder, rumpf). Versteht 'key: wert', Anfuehrungszeichen und >/| Bloecke."""
    if not text.startswith('---'):
        return {}, text
    teile = text.split('\n')
    ende = None
    for i in range(1, len(teile)):
        if teile[i].strip() == '---':
            ende = i
            break
    if ende is None:
        return {}, text
    felder, schluessel, block = {}, None, []
    for zeile in teile[1:ende] + ['__ende__: x']:
        m = re.match(r'^([A-Za-z0-9_-]+):\s*(.*)$', zeile)
        if m and not zeile.startswith((' ', '\t')):
            if schluessel and block:
                felder[schluessel] = ' '.join(b.strip() for b in block if b.strip())
            schluessel, wert = m.group(1), m.group(2)
            block = []
            if wert in ('>', '|', '>-', '|-', ''):
                continue
            felder[schluessel] = _wert(wert)
            schluessel = None
        elif schluessel:
            block.append(zeile)
    felder.pop('__ende__', None)
    return felder, '\n'.join(teile[ende + 1:]).lstrip('\n')


def slug(text, maximal=48):
    t = text.lower()
    for a, b in (('ä', 'ae'), ('ö', 'oe'), ('ü', 'ue'), ('ß', 'ss')):
        t = t.replace(a, b)
    t = re.sub(r'[^a-z0-9]+', '-', t).strip('-')
    return t[:maximal].strip('-') or 'skill'


def _dateien():
    """Alle SKILL.md unterhalb von skills/ (gelernt zuerst, damit sie gewinnen)."""
    aus = []
    for wurzel in (GELERNT, INSTALLIERT):
        if not os.path.isdir(wurzel):
            continue
        for pfad, ordner, dateien in os.walk(wurzel):
            ordner[:] = [o for o in ordner if not o.startswith('.')]
            if pfad[len(wurzel):].count(os.sep) > 4:
                ordner[:] = []
            if 'SKILL.md' in dateien:
                aus.append((os.path.join(pfad, 'SKILL.md'), 'gelernt' if wurzel == GELERNT else 'installiert'))
    return aus


def liste():
    """[{name, beschreibung, pfad, quelle}] — gleicher Name: der gelernte gewinnt."""
    gesehen, aus = set(), []
    for pfad, quelle in _dateien():
        try:
            with open(pfad, encoding='utf-8', errors='replace') as f:
                felder, _ = frontmatter(f.read(20000))
        except Exception:
            continue
        name = str(felder.get('name') or os.path.basename(os.path.dirname(pfad)))
        if name in gesehen:
            continue
        gesehen.add(name)
        aus.append({'name': name, 'beschreibung': str(felder.get('description') or '').strip(),
                    'pfad': pfad, 'quelle': quelle})
    return aus


def finde(name):
    name = str(name or '').strip()
    for s in liste():
        if s['name'] == name:
            return s
    for s in liste():                               # tolerant: slug / Gross-Klein
        if slug(s['name']) == slug(name):
            return s
    return None


def laden(name, max_zeichen=8000):
    """Voller Text fuer den Agenten (+ welche Zusatzdateien im Ordner liegen)."""
    s = finde(name)
    if not s:
        namen = ', '.join(x['name'] for x in liste()[:30]) or 'keine'
        return 'Unbekannter Skill "%s". Vorhanden: %s' % (name, namen)
    with open(s['pfad'], encoding='utf-8', errors='replace') as f:
        text = f.read(max_zeichen + 1)
    ordner = os.path.dirname(s['pfad'])
    extra = []
    for pfad, _o, dateien in os.walk(ordner):
        for d in dateien:
            if d != 'SKILL.md' and not d.startswith('.'):
                extra.append(os.path.relpath(os.path.join(pfad, d), ordner))
    kopf = '[Skill %s · %s · %s]\n' % (s['name'], s['quelle'], ordner)
    fuss = ''
    if extra:
        fuss = ('\n\n[Zusatzdateien im Skill-Ordner: %s — bei Bedarf mit read_file lesen. '
                'Skripte NICHT selbst starten, sondern als Befehl zur Bestaetigung vorschlagen.]'
                % ', '.join(sorted(extra)[:20]))
    if len(text) > max_zeichen:
        text = text[:max_zeichen] + '\n[... gekuerzt]'
    return kopf + text + fuss


def schreiben(name, beschreibung, inhalt, quelle='gelernt', meta=None):
    """SKILL.md (neu oder ueberschreiben; die vorige Fassung bleibt als SKILL.md.alt)."""
    name = slug(name)
    wurzel = GELERNT if quelle == 'gelernt' else INSTALLIERT
    ordner = os.path.join(wurzel, name)
    os.makedirs(ordner, exist_ok=True)
    pfad = os.path.join(ordner, 'SKILL.md')
    if os.path.exists(pfad):
        shutil.copy2(pfad, pfad + '.alt')
    zeilen = ['---', 'name: %s' % name,
              'description: %s' % json.dumps(' '.join(str(beschreibung).split())[:600], ensure_ascii=False)]
    for k, v in (meta or {}).items():
        zeilen.append('%s: %s' % (slug(k), json.dumps(v, ensure_ascii=False)))
    zeilen += ['---', '', str(inhalt).strip(), '']
    tmp = pfad + '.neu'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write('\n'.join(zeilen))
    os.replace(tmp, pfad)
    return pfad


# --------------------------------------------------------------------------
# Bilanz
# --------------------------------------------------------------------------
def _bilanz_lesen():
    try:
        with open(BILANZ) as f:
            return json.load(f)
    except Exception:
        return {}


def bilanz(name=None):
    b = _bilanz_lesen()
    return b.get(name, {}) if name else b


def bilanz_buchen(name, erfolg):
    b = _bilanz_lesen()
    e = b.setdefault(name, {'genutzt': 0, 'ok': 0, 'fehl': 0})
    e['genutzt'] += 1
    e['ok' if erfolg else 'fehl'] += 1
    e['zuletzt'] = time.time()
    try:
        tmp = BILANZ + '.%d' % os.getpid()
        with open(tmp, 'w') as f:
            json.dump(b, f, ensure_ascii=False, indent=1)
        os.replace(tmp, BILANZ)
    except Exception:
        pass
    return e


# --------------------------------------------------------------------------
# Katalog fuer den Prompt
# --------------------------------------------------------------------------
def _terme(text):
    return set(t for t in re.findall(r'[a-zäöüß0-9]{3,}', str(text).lower()))


def katalog_text(auftrag='', limit=12):
    """Kurzer Block fuer den Systemprompt: die passendsten Skills mit Beschreibung."""
    alle = liste()
    if not alle:
        return ''
    b = _bilanz_lesen()
    t = _terme(auftrag)

    def wert(s):
        treffer = len(t & _terme(s['name'] + ' ' + s['beschreibung']))
        e = b.get(s['name'], {})
        return (treffer, e.get('ok', 0) - e.get('fehl', 0), e.get('genutzt', 0))
    gewaehlt = sorted(alle, key=wert, reverse=True)[:limit]
    zeilen = ['[Skills] Erprobte Anleitungen. Passt eine zum Auftrag, lade sie ZUERST mit '
              'skill_laden(name) und folge ihr. (%d vorhanden)' % len(alle)]
    for s in gewaehlt:
        zeilen.append('- %s: %s' % (s['name'], s['beschreibung'][:160]))
    return '\n'.join(zeilen) + '\n'


# --------------------------------------------------------------------------
# Installieren / entfernen (nur auf ausdruecklichen Befehl)
# --------------------------------------------------------------------------
def _groesse(ordner):
    g = 0
    for pfad, _o, dateien in os.walk(ordner):
        for d in dateien:
            try:
                g += os.path.getsize(os.path.join(pfad, d))
            except OSError:
                pass
    return g


def installieren(quelle):
    """Skills aus einem Git-Repo (https://...) oder einem Ordner uebernehmen.
    Gibt [(name, beschreibung)] zurueck."""
    tmp = None
    try:
        if re.match(r'^(https?://|git@)', quelle):
            tmp = tempfile.mkdtemp(prefix='pipix-skill-')
            r = subprocess.run(['git', 'clone', '--depth', '1', '--quiet', quelle, tmp],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
            if r.returncode != 0:
                raise RuntimeError('git clone fehlgeschlagen: %s' % r.stdout.decode('utf-8', 'replace')[-200:])
            wurzel = tmp
        else:
            wurzel = os.path.expanduser(quelle)
            if not os.path.isdir(wurzel):
                raise RuntimeError('Ordner nicht gefunden: %s' % quelle)
        neu = []
        for pfad, ordner, dateien in os.walk(wurzel):
            ordner[:] = [o for o in ordner if not o.startswith('.')]
            if 'SKILL.md' not in dateien:
                continue
            with open(os.path.join(pfad, 'SKILL.md'), encoding='utf-8', errors='replace') as f:
                felder, _ = frontmatter(f.read(20000))
            name = slug(str(felder.get('name') or os.path.basename(pfad)))
            if _groesse(pfad) > MAX_ORDNER_BYTES:
                continue
            ziel = os.path.join(INSTALLIERT, name)
            if os.path.exists(ziel):
                shutil.rmtree(ziel)
            shutil.copytree(pfad, ziel, ignore=shutil.ignore_patterns('.git', '__pycache__', 'node_modules'))
            neu.append((name, str(felder.get('description') or '')))
            ordner[:] = []                      # Unterordner eines Skills sind seine Dateien
        return neu
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def entfernen(name):
    s = finde(name)
    if not s:
        return False
    os.makedirs(PAPIERKORB, exist_ok=True)
    ordner = os.path.dirname(s['pfad'])
    shutil.move(ordner, os.path.join(PAPIERKORB, '%s-%d' % (os.path.basename(ordner), int(time.time()))))
    return True


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['--zeigen'] and len(a) > 1:
        print(laden(a[1]))
    elif a[:1] == ['--installieren'] and len(a) > 1:
        for n, b in installieren(a[1]):
            print('+ %s: %s' % (n, b[:100]))
    elif a[:1] == ['--weg'] and len(a) > 1:
        print('entfernt' if entfernen(a[1]) else 'nicht gefunden')
    else:
        b = _bilanz_lesen()
        for s in liste():
            e = b.get(s['name'], {})
            print('%-34s %-11s %2d× (%d✓ %d✗)  %s' % (s['name'][:34], s['quelle'], e.get('genutzt', 0),
                                                    e.get('ok', 0), e.get('fehl', 0), s['beschreibung'][:70]))
