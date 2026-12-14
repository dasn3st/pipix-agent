#!/usr/bin/env python3
"""PIpix: Startbildschirm und Touch-Steuerung fuer den Pi (320x480)."""
import re
import base64, json, os, random, shutil, socket, subprocess, sys, threading, time, tkinter as tk
from datetime import date, datetime
import ort

HIER = os.path.dirname(os.path.abspath(__file__))
STAND = os.path.expanduser('~/.config/pipix/stand.json')
STATE = os.path.expanduser('~/.config/pipix/state.json')
TOUCH = os.path.expanduser('~/.config/pipix/touch.json')
TGMODE = os.path.expanduser('~/.config/pipix/telegram_mode.json')
BACKUP_DIR = os.path.expanduser('~/.config/pipix/backups')
LAST_BACKUP_FILE = os.path.expanduser('~/.config/pipix/last_backup.json')
ACTIVITY_LOG = os.path.expanduser('~/.config/pipix/activity.log')
BACKUP_ALLE_SEKUNDEN = 12 * 3600  # 12 Stunden
PORT = 47931  # Einzelinstanz: ein zweiter Start holt das Fenster nach vorn
DIENSTE = ort.dienste()
# Wie viele Sekunden ohne Touch der Avatar einschlaeft
SLEEPY_NACH = 180
# Wie viele Sekunden ohne Touch er voll schlaeft
SCHLAFEN_NACH = 480

# --- Themes (aus design-tokens.json des Uebergabepakets) --------------------
THEMES = {
    'studio': dict(bg='#E7EBE9', bg2='#F3F4F1', panel='#FBFCF9', panel2='#DFEBEB',
                   border='#B7C7CA', text='#1A2B33', muted='#607780', accent='#277D78',
                   sub='#347495', danger='#B65456', warm='#A67535', radius=15),
    'cyberdeck': dict(bg='#090D12', bg2='#121923', panel='#171F28', panel2='#282A2A',
                      border='#695742', text='#F3EBDD', muted='#A9A08E', accent='#FFCE78',
                      sub='#F28BB4', danger='#FF6D71', warm='#FFC56F', radius=6),
}


def thema(nacht):
    """night = cyberdeck, hell = studio."""
    return THEMES['cyberdeck' if nacht else 'studio']

ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icons')
TK_ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icons_tk')
AVATAR_ZOOM = 4   # 60x54 px * 4 = 240x216, Raender sind durchsichtig
AVATAR_VERLAUF = ('#af87ff', '#d787ff', '#ff87ff', '#ff87d7')  # Violett -> Pink (wie CLI 141/177/213/212)
AVATAR_GESICHT = '#121212'


def avatar_verlauf(farbton=None):
    """Vier Stufen oben->unten. None = Markenverlauf; sonst Verlauf rund um den Farbton (0-359)."""
    if farbton is None:
        return AVATAR_VERLAUF
    import colorsys
    stufen = []
    for i in range(4):
        r, g, b = colorsys.hsv_to_rgb(((farbton + (i - 1.5) * 7) % 360) / 360.0, 0.53 + i * 0.02, 1.0)
        stufen.append('#%02x%02x%02x' % (int(r * 255), int(g * 255), int(b * 255)))
    return tuple(stufen)
                  # 4 = groesser, 5 = alte Groesse (fuellt die ganze Flaeche).


def sh(*cmd, timeout=15):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except Exception as e:
        return 1, str(e)


def lade_stand():
    try:
        s = json.load(open(STAND))
    except Exception:
        s = {}
    s.setdefault('geburt', date.today().isoformat())
    s.setdefault('starts', 0)
    s.setdefault('nacht', False)
    return s


def speichere(s):
    os.makedirs(os.path.dirname(STAND), exist_ok=True)
    json.dump(s, open(STAND, 'w'))


def lese_json(name):
    try:
        return json.load(open(os.path.join(os.path.dirname(STAND), name)))
    except Exception:
        return {}


def lese_state():
    """Liest ~/.config/pipix/state.json — wird vom Bot und antouch beschrieben.
    Erwartete Felder: emotion (idle/serious/happy/sad/...), busy (bool), text (str),
    ts (float). Gibt Dict zurueck, {} wenn nicht lesbar."""
    try:
        return json.load(open(STATE))
    except Exception:
        return {}


def lese_touch():
    """Letzter Touch-Zeitpunkt aus ~/.config/pipix/touch.json (von antouch.py gepflegt)."""
    try:
        return float(json.load(open(TOUCH)).get('ts', 0))
    except Exception:
        return 0.0


def bubble_kuerzen(text, max_chars=72):
    """Kuerzt Text fuer die Sprechblase (max 2 Zeilen ueber dem Kopf)."""
    text = ' '.join(text.split())
    if len(text) <= max_chars:
        return text
    return text[:max_chars - 1].rstrip() + '…'


def telegram_modus():
    """Liest ~/.config/pipix/telegram_mode.json. True = Bot sendet an Telegram, False = nur Display."""
    try:
        return bool(json.load(open(TGMODE)).get('enabled', True))
    except Exception:
        return True


def telegram_setzen(enabled):
    """Schreibt den Telegram-Modus in die State-Datei (atomar)."""
    try:
        os.makedirs(os.path.dirname(TGMODE), exist_ok=True)
        tmp = TGMODE + '.neu'
        with open(tmp, 'w') as f:
            json.dump({'enabled': bool(enabled), 'ts': time.time()}, f)
        os.replace(tmp, TGMODE)
    except Exception:
        pass


def schreibe_state(emotion, text='', busy=False):
    """Schreibt den Bot-Zustand fuer das Display (auch von pipix.py aus). Atomar."""
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        tmp = STATE + '.neu'
        with open(tmp, 'w') as f:
            json.dump({'emotion': emotion, 'text': text, 'busy': busy, 'ts': time.time()}, f)
        os.replace(tmp, STATE)
    except Exception:
        pass


def wissens_save(grund='manual'):
    """Sichert das gesamte Wissen: Gedaechtnis-DB + alle State-Files.
    Atomar in BACKUP_DIR/<timestamp>_<grund>/.
    Schreibt last_backup.json mit Zeitstempel fuer den 12h-Auto-Save."""
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        ts = time.strftime('%Y%m%d-%H%M%S')
        ziel = os.path.join(BACKUP_DIR, f'{ts}_{grund}')
        os.makedirs(ziel, exist_ok=True)
        # SQLite-DB konsistent sichern
        db_src = os.path.expanduser('~/.config/pipix/gedaechtnis.db')
        if os.path.exists(db_src):
            try:
                import sqlite3, shutil
                # online backup via sqlite3
                tmp_db = os.path.join(ziel, 'gedaechtnis.db')
                with sqlite3.connect(db_src) as src, sqlite3.connect(tmp_db) as dst:
                    src.backup(dst)
            except Exception as e:
                shutil.copy2(db_src, os.path.join(ziel, 'gedaechtnis.db'))
        # Alle State-Files kopieren
        for fname in ('stand.json', 'xp.json', 'state.json', 'telegram_mode.json', 'touch.json'):
            src = os.path.expanduser(f'~/.config/pipix/{fname}')
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(ziel, fname))
        # Manifest schreiben
        with open(os.path.join(ziel, 'manifest.json'), 'w') as f:
            json.dump({'ts': time.time(), 'grund': grund, 'iso': ts}, f)
        # last_backup.json schreiben
        with open(LAST_BACKUP_FILE, 'w') as f:
            json.dump({'ts': time.time(), 'grund': grund, 'pfad': ziel}, f)
        # Alte Backups (>30) loeschen
        backups = sorted(os.listdir(BACKUP_DIR))
        for alt in backups[:-30]:
            try:
                shutil.rmtree(os.path.join(BACKUP_DIR, alt))
            except Exception:
                pass
        return ziel
    except Exception as e:
        return f'fehler: {e}'


def letzte_backup_zeit():
    """Unix-Timestamp des letzten Backups, oder 0 wenn nie."""
    try:
        return float(json.load(open(LAST_BACKUP_FILE)).get('ts', 0))
    except Exception:
        return 0.0


def lese_activity(anzahl=20):
    """Liest die letzten N Zeilen aus dem Activity-Log (JSONL).
    Gibt Liste von (typ, text, ts) zurueck, neueste zuerst."""
    out = []
    try:
        with open(ACTIVITY_LOG) as f:
            lines = f.readlines()
        for line in lines[-anzahl:]:
            try:
                e = json.loads(line)
                out.append((e.get('typ', 'info'), e.get('text', ''), e.get('ts', 0)))
            except Exception:
                pass
    except Exception:
        pass
    return list(reversed(out))  # neueste zuerst


ACTIVITY_TYP_FARBE = {
    'think': '#5096eb',
    'cloud': '#ff8c42',
    'exec': '#ffd966',
    'result': '#1a8a4f',
    'info': '#8c96a4',
    'error': '#cc4040',
    'memory': '#a87ddc',
}
ACTIVITY_TYP_LABEL = {
    'think': 'GEDANKE',
    'cloud': 'CLOUD',
    'exec': 'BEFEHL',
    'result': 'ERGEBNIS',
    'info': 'INFO',
    'error': 'FEHLER',
    'memory': 'GEDÄCHTNIS',
}


# Globaler Backup-Status (wird von Worker-Thread aktualisiert, von Tkinter gelesen)
_backup_state = {
    'running': False,
    'phase': '',
    'progress': 0.0,
    'result': '',
    'started': 0.0,
    'finished': 0.0,
    'files_done': 0,
    'files_total': 0,
}


def _backup_worker(grund):
    """Worker-Thread fuer wissens_save() mit Phasen-Reporting."""
    import sqlite3
    state = _backup_state
    state.update({
        'running': True,
        'phase': 'Vorbereitung...',
        'progress': 0.05,
        'result': '',
        'started': time.time(),
        'finished': 0.0,
        'files_done': 0,
        'files_total': 0,
    })
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        ts = time.strftime('%Y%m%d-%H%M%S')
        ziel = os.path.join(BACKUP_DIR, f'{ts}_{grund}')
        os.makedirs(ziel, exist_ok=True)
        # Phase 1: SQLite-DB sichern
        state['phase'] = 'Sichere Gedaechtnis-DB...'
        state['progress'] = 0.2
        time.sleep(0.2)  # sichtbar machen
        db_src = os.path.expanduser('~/.config/pipix/gedaechtnis.db')
        if os.path.exists(db_src):
            tmp_db = os.path.join(ziel, 'gedaechtnis.db')
            with sqlite3.connect(db_src) as src, sqlite3.connect(tmp_db) as dst:
                src.backup(dst)
        # Phase 2: State-Files kopieren
        state['phase'] = 'Sichere Status-Files...'
        state['progress'] = 0.5
        files = ('stand.json', 'xp.json', 'state.json', 'telegram_mode.json', 'touch.json')
        state['files_total'] = len(files)
        for i, fname in enumerate(files):
            src = os.path.expanduser(f'~/.config/pipix/{fname}')
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(ziel, fname))
            state['files_done'] = i + 1
            state['progress'] = 0.5 + 0.3 * (i + 1) / len(files)
            time.sleep(0.15)
        # Phase 3: Manifest
        state['phase'] = 'Schreibe Manifest...'
        state['progress'] = 0.85
        time.sleep(0.2)
        with open(os.path.join(ziel, 'manifest.json'), 'w') as f:
            json.dump({'ts': time.time(), 'grund': grund, 'iso': ts}, f)
        # Phase 4: last_backup.json
        with open(LAST_BACKUP_FILE, 'w') as f:
            json.dump({'ts': time.time(), 'grund': grund, 'pfad': ziel}, f)
        # Phase 5: Aufräumen (alte Backups)
        state['phase'] = 'Raeume alte Backups auf...'
        state['progress'] = 0.95
        time.sleep(0.2)
        backups = sorted(os.listdir(BACKUP_DIR))
        for alt in backups[:-30]:
            try:
                shutil.rmtree(os.path.join(BACKUP_DIR, alt))
            except Exception:
                pass
        # Fertig
        state.update({
            'phase': 'Fertig!',
            'progress': 1.0,
            'result': ziel,
            'running': False,
            'finished': time.time(),
        })
    except Exception as e:
        state.update({
            'phase': f'Fehler: {e}',
            'progress': -1.0,
            'running': False,
            'finished': time.time(),
        })


def wissens_save_async(grund='manual'):
    """Startet das Backup im Worker-Thread, ohne UI zu blocken.
    Aktualisiert _backup_state fuer die UI."""
    if _backup_state['running']:
        return False
    threading.Thread(target=_backup_worker, args=(grund,), daemon=True).start()
    return True


def level_aus(xp):
    """Wie ESPix: Kosten je Level wachsen quadratisch."""
    level = 1
    while xp >= level * level * 50 + 50:
        xp -= level * level * 50 + 50
        level += 1
    return level, xp, level * level * 50 + 50


def speicher_frei():
    m = dict(l.split(':', 1) for l in open('/proc/meminfo'))
    return int(int(m['MemAvailable'].split()[0]) * 100 / int(m['MemTotal'].split()[0]))


def wlan():
    """(Name, Staerke 0-100) der aktiven Verbindung."""
    _, out = sh('nmcli', '-t', '-f', 'IN-USE,SIGNAL,SSID', 'device', 'wifi', 'list', '--rescan', 'no', timeout=5)
    for l in out.splitlines():
        if l.startswith('*:'):
            _, sig, ssid = l.split(':', 2)
            return ssid, int(sig)
    return '', 0


def ip_adresse():
    _, out = sh('hostname', '-I', timeout=3)
    ips = [i for i in out.split() if not i.startswith('10.55.0.')] if out else []
    return ips[0] if ips else 'offline'


def abbruch_laeuft(max_alter=120.0):
    """Wurde gerade ein Abbruch angefordert? (dann STOPP sichtbar lassen)"""
    try:
        with open(os.path.expanduser('~/.config/pipix/abort.json')) as f:
            return time.time() - float(json.load(f).get('ts', 0)) < max_alter
    except Exception:
        return False


def _stufe_aktuell():
    try:
        import stufe
        return stufe.aktuell()
    except Exception:
        return 'mittel'


def _subagenten_an():
    try:
        import subagent
        return bool(subagent.ist_an())
    except Exception:
        return False


def _kontext_kurz():
    try:
        import kontext
        return kontext.beschreibung()
    except Exception:
        return 'K ?'


def _fehler_kurz():
    try:
        import json as _j, os as _o
        with open(_o.path.expanduser('~/.config/pipix/fehler.json')) as f:
            return 'F %d' % int(_j.load(f).get('anzahl', 0))
    except Exception:
        return 'F 0'


def _subagenten_parallel():
    try:
        import subagent
        return subagent.parallel()
    except Exception:
        return 2


def _vault_anzahl():
    try:
        import bericht
        return len(bericht.liste())
    except Exception:
        return 0


def _plaene_anzahl():
    try:
        import plan
        return plan.anzahl()
    except Exception:
        return 0


AKTION_TEXT = {
    'web_suche': 'Sucht im Netz',
    'seite_lesen': 'Liest eine Seite',
    'seite_js': 'Seite im Browser',
    'seite_ansehen': 'Sieht sich eine Seite an',
    'youtube_suche': 'Sucht Videos',
    'youtube_transkript': 'Holt ein Video-Transkript',
    'video_bild': 'Sieht sich ein Video an',
    'video_bilder': 'Sieht sich ein Video an',
    'wikipedia': 'Liest Wikipedia',
    'github_suche': 'Sucht auf GitHub',
    'gedaechtnis_suche': 'Durchsucht das Gedaechtnis',
    'wissen_merken': 'Merkt sich etwas',
    'memos_holen': 'Holt Memos',
    'aufgaben': 'Arbeitet an Aufgaben',
    'briefing': 'Stellt ein Briefing zusammen',
    'shell_readonly': 'Fuehrt einen Befehl aus',
    'system_status': 'Prueft das System',
    'telegram_dokument': 'Schickt ein Dokument',
    'telegram_senden': 'Schickt eine Nachricht',
    'bild_ansehen': 'Sieht sich ein Bild an',
    'wecker_stellen': 'Stellt einen Wecker',
}


class PIpix:
    def __init__(self, root):
        self.root = root
        self.s = lade_stand()
        self.s['starts'] += 1
        speichere(self.s)
        a = json.load(open(os.path.join(HIER, 'avatar.json')))
        self.frames, self.anims = a['frames'], a['anims']
        self.bilder = {}
        self._avatar_farbton = ort.avatar_farbe()
        self._avatar_vorschau = None
        self.arsenal_bilder = {}
        self.icon_cache = {}
        self.anim, self.pos, self.bis, self.naechste_geste = 'idle', 0, 0, time.time() + 25
        self.netz = ('', 0)
        self.seite = 'start'
        # State-Tracking fuer Avatar-Reaktionen
        self.letzte_emotion = None
        self.letzter_bubble = None
        # Beim Start steht die letzte Antwort schon in state.json. Sie gilt als
        # bereits gezeigt, sonst oeffnet das Display nach jedem Neustart mit dem
        # alten Text statt mit dem Avatar.
        try:
            self.letzte_antwort = str(lese_state().get('text') or '').strip() or None
        except Exception:
            self.letzte_antwort = None
        self.bubble_bis = 0
        self.cpu = 0
        self.last_touch_ts = lese_touch() or time.time()
        # Voice-Knopf-State (initialisiert hier, damit Mikro-Schnellauswahl nicht crasht
        # bevor die Sprich-Seite zum ersten Mal geoeffnet wurde)
        self.voice_btn_rect_id = None
        self.voice_btn_text_id = None
        self.voice_btn_label = '●  AUFNAHME STARTEN'
        self.voice_btn_farbe = '#cc4040'
        self.voice_status = None  # Canvas-Item auf Sprich-Seite (kann None sein)
        self.voice_text = None    # Canvas-Item auf Sprich-Seite (kann None sein)
        self.mikro_indikator = None  # Roter Blink-Punkt auf Startseite (kann None sein)
        self.c = tk.Canvas(root, width=320, height=480, highlightthickness=0, cursor='arrow')
        # sofort die Theme-Farbe setzen: sonst blitzt beim Start ein weisses Fenster auf
        try:
            self.root.configure(bg=self.farben()['bg'])
            self.c.configure(bg=self.farben()['bg'])
        except Exception:
            pass
        self.c.pack()
        self.zeige('start')
        self.animiere()
        self.takt()
        self._check_antwort()
        self._schoner_start()
        self._check_backup()

    # --- Bildschirmschoner: schwarz, wenn nichts zu tun ist ---------------------------------
    def _schoner_konfig(self):
        d = lese_json('schoner.json')
        return bool(d.get('an', True)), max(10, int(d.get('sekunden', 45) or 45))

    def _schoner_start(self):
        """Nach N Sekunden ohne Arbeit und ohne Beruehrung wird der Bildschirm schwarz (das
        Hintergrundlicht dieses Displays laesst sich nicht schalten). Beruehrung weckt, neue
        Arbeit oder Antwort weckt von allein."""
        self._schoner_aktiv = False
        self._akt_ts = time.time()
        self._state_ts = lese_state().get('ts', 0)
        try:
            self.root.bind_all('<ButtonPress-1>', lambda e: setattr(self, '_akt_ts', time.time()), add='+')
        except Exception:
            pass
        self.root.after(2000, self._schoner_tick)

    def _schoner_wecken(self):
        try:
            self.c.configure(cursor='')
            self.root.configure(cursor='')
        except Exception:
            pass
        self.c.delete('schoner')
        self._schoner_aktiv = False
        self._akt_ts = time.time()

    def _schoner_tick(self):
        try:
            an, sek = self._schoner_konfig()
            state = lese_state()
            neu = state.get('ts', 0) != self._state_ts
            self._state_ts = state.get('ts', 0)
            arbeit = bool(state.get('busy')) or neu or self.seite not in ('start', 'terminal', 'antwort') \
                or time.time() - lese_json('wecken.json').get('ts', 0) < 10      # jemand schaut im Browser zu
            if arbeit:
                self._akt_ts = time.time()
            if self._schoner_aktiv:
                if arbeit or not an:
                    self._schoner_wecken()
                elif not self.c.find_withtag('schoner'):
                    self.c.create_rectangle(0, 0, 320, 480, fill='#000000', outline='#000000', tags='schoner')
                    self.c.tag_bind('schoner', '<ButtonRelease-1>', lambda e: self._schoner_wecken())
                else:
                    self.c.tag_raise('schoner')
            elif an and time.time() - self._akt_ts > sek:
                self.c.create_rectangle(0, 0, 320, 480, fill='#000000', outline='#000000', tags='schoner')
                self.c.tag_raise('schoner')
                self.c.tag_bind('schoner', '<ButtonRelease-1>', lambda e: self._schoner_wecken())
                self._schoner_aktiv = True
                self.c.configure(cursor='none')
                self.root.configure(cursor='none')
            elif self._schoner_aktiv is False:
                self.c.delete('schoner')
        except Exception:
            pass
        self.root.after(1500, self._schoner_tick)

    def _check_antwort(self):
        """Prueft ob der Bot gerade geantwortet hat — wenn ja, zeige Riesen-Sprechblase.
        Wenn der Bot arbeitet (busy + neuer Activity-Eintrag), zeige Terminal."""
        # Einrichtung fertig -> den QR-Bildschirm von allein verlassen
        if self.seite == 'einrichten' and self._konfig_ok():
            self.zeige('start')
            self.root.after(2000, self._check_antwort)
            return
        if self.seite not in ('start', 'terminal', 'antwort'):
            self.root.after(2000, self._check_antwort)
            return
        # Ersteinrichtung hat Vorrang: ohne Schluessel kann der Agent nichts tun
        if (self.seite == 'start' and not self._konfig_ok()
                and time.time() > getattr(self, '_einrichten_pause', 0)):
            self.zeige('einrichten')
            self.root.after(3000, self._check_antwort)
            return
        state = lese_state()
        text = str(state.get('text') or '').strip()
        busy = bool(state.get('busy'))
        # Bot arbeitet → Live-Monitor. Bewusst ohne Frische-Pruefung: bei langsamen
        # Werkzeugen (Seite lesen 20 s, Browser 45 s) ist der letzte Log-Eintrag aelter
        # als 5 s, und der Monitor erschien dann nie.
        if busy:
            if self.seite != 'terminal':
                self.zeige('terminal')
            self.root.after(500, self._check_antwort)
            return
        # Bot hat gerade geantwortet (text neu + busy=False) → Antwort-Modus
        if text and text != self.letzte_antwort and not busy and self.seite == 'start':
            self.antwort_text = text
            self.letzte_antwort = text
            # Sprechblase nicht mehr fuer diesen Text zeigen (Vollbild uebernimmt)
            self.letzter_bubble = text
            self.zeige('antwort')
        self.root.after(500, self._check_antwort)

    def _check_backup(self):
        """Prueft ob 12h-Auto-Save faellig ist (wenn Geraet laeuft)."""
        letzte = letzte_backup_zeit()
        if letzte == 0 or (time.time() - letzte) > BACKUP_ALLE_SEKUNDEN:
            ergebnis = wissens_save('auto-12h')
            if not ergebnis.startswith('fehler:'):
                # kurze Bestaetigung — Avatar zeigt 'love'
                self.spiele('love')
        self.root.after(BACKUP_ALLE_SEKUNDEN * 1000 // 12, self._check_backup)  # 12x pro Zyklus pruefen

    # --- Antwort-Modus (Riesige Sprechblase, kein Avatar) -----------------
    def _konfig_ok(self):
        """Sind die Pflichtangaben da? Ergebnis wird 30 s zwischengespeichert."""
        jetzt = time.time()
        if jetzt - getattr(self, '_konfig_ts', 0) < 30:
            return getattr(self, '_konfig_wert', True)
        try:
            import setup
            wert = not setup.vollstaendig()
        except Exception:
            wert = True      # im Zweifel nicht stoeren
        self._konfig_ts, self._konfig_wert = jetzt, wert
        return wert

    def _seite_notfall(self, seite, fehler):
        """Letzte Rettung: dunkler Grund, klare Meldung, Weg zurueck."""
        t = thema(True)          # immer dunkel, damit es nie wie ein Fehler aussieht
        self.c.delete('all')
        self.c.configure(bg=t['bg'])
        self._sans(160, 120, 'SEITE NICHT DARSTELLBAR', 12, t['danger'], 'center')
        self._sans(160, 150, str(seite), 10, t['text'], 'center')
        text = str(fehler)[:60]
        for i, teil in enumerate([text[j:j + 34] for j in range(0, len(text), 34)][:3]):
            self._sans(160, 190 + i * 16, teil, 9, t['muted'], 'center')
        self.knopf(20, 380, 280, 34, 'Zurueck zum Start', lambda: self.zeige('start'), px=12)

    def _qr_bild(self, text, px=5):
        """QR-Code als Tk-Bild — ohne Bilddatei, ohne Zusatzpaket."""
        try:
            import qrcode
        except Exception:
            return None
        try:
            qr = qrcode.QRCode(border=1, box_size=1)
            qr.add_data(text)
            qr.make(fit=True)
            m = qr.get_matrix()
        except Exception:
            return None
        n = len(m)
        bild = tk.PhotoImage(width=n * px, height=n * px)
        bild.put('#ffffff', to=(0, 0, n * px, n * px))
        for y, zeile in enumerate(m):
            for x, an in enumerate(zeile):
                if an:
                    bild.put('#0d1014', to=(x * px, y * px, x * px + px, y * px + px))
        return bild

    def _fern_adresse(self):
        try:
            import fern
            return fern.url()
        except Exception as e:
            print('Fern-Adresse nicht ermittelbar:', e, flush=True)
            return ''

    def _fern_oeffnen(self):
        """Kleinen Bildschirm-Server starten (ohne sudo) und den Code zeigen."""
        try:
            import socket
            laeuft = False
            s = socket.socket()
            s.settimeout(1)
            try:
                s.connect(('127.0.0.1', 8788))
                laeuft = True
            except Exception:
                pass
            finally:
                s.close()
            if not laeuft:
                hier = os.path.dirname(os.path.abspath(__file__))
                subprocess.Popen([sys.executable, os.path.join(hier, 'fern.py')],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
                time.sleep(1.5)
        except Exception as e:
            print('Fernbedienung nicht startbar:', e, flush=True)
        self.zeige('fern')

    def seite_fern(self):
        """Display aufs Handy: QR-Code, damit auch ein Pi ohne Bildschirm nutzbar ist."""
        t = thema(self.s['nacht'])
        self.c.delete('all')
        self.c.configure(bg=t['bg'])
        self._sans(160, 34, 'FERNBEDIENUNG', 15, t['text'], 'center', tags='f')
        self._sans(160, 54, 'Display aufs Handy', 9, t['muted'], 'center', tags='f')
        adresse = self._fern_adresse()
        bild = self._qr_bild(adresse, 5) if adresse else None
        if bild is not None:
            self.c.create_image(160, 150, image=bild, tags='f')
            self.fern_bild = bild
        else:
            self._sans(160, 150, 'QR-Code nicht verfuegbar', 10, t['muted'], 'center', tags='f')
        rest = adresse.replace('http://', '')
        for i, zeile in enumerate([rest[j:j + 26] for j in range(0, len(rest), 26)][:3]):
            self._sans(160, 300 + i * 15, zeile, 10, t['accent'], 'center', tags='f')
        self._sans(160, 372, 'Antippen wirkt wie ein Fingertipp', 9, t['sub'], 'center', tags='f')
        self._sans(160, 388, 'Nur im eigenen Netz erreichbar', 8, t['muted'], 'center', tags='f')
        self.knopf(20, 428, 280, 30, 'Zurueck zum Avatar', lambda: self.zeige('start'), px=11)

    def seite_webseite(self):
        """Adresse der PIpix-Webseite (web_ui.py) zum Abscannen oder Abtippen."""
        t = thema(self.s['nacht'])
        self.c.delete('all')
        self.c.configure(bg=t['bg'])
        self._sans(160, 30, 'PIPIX IM BROWSER', 15, t['text'], 'center', tags='f')
        self._sans(160, 52, 'Handy oder Laptop im selben WLAN', 9, t['muted'], 'center', tags='f')
        try:
            ips = subprocess.run(['hostname', '-I'], capture_output=True, text=True, timeout=5).stdout.split()
        except Exception:
            ips = []
        # das Kabel zum zweiten Pi (10.55.0.x) erreicht kein Handy
        ips = [i for i in ips if i.count('.') == 3 and not i.startswith(('10.55.0.', '127.', '169.254.'))]
        port = os.environ.get('PIPIX_WEB_PORT') or '8793'
        adresse = 'http://%s:%s' % (ips[0], port) if ips else ''
        bild = self._qr_bild(adresse, 6) if adresse else None
        if bild is not None:
            self.c.create_image(160, 170, image=bild, tags='f')
            self.fern_bild = bild
        elif not adresse:
            self._sans(160, 170, 'Kein Netz - erst WLAN verbinden', 10, t['muted'], 'center', tags='f')
        if adresse:
            self._sans(160, 292, 'ADRESSE ZUM ABTIPPEN', 8, t['muted'], 'center', tags='f')
            self._sans(160, 312, adresse, 12, t['accent'], 'center', tags='f')
        import socket
        s = socket.socket()
        s.settimeout(1)
        laeuft = s.connect_ex(('127.0.0.1', int(port))) == 0
        s.close()
        passwort = os.path.exists(os.path.expanduser('~/.config/pipix/web.json'))
        self._sans(160, 350, 'Dienst laeuft' if laeuft else 'Dienst laeuft NICHT', 10,
                   t['text'] if laeuft else t['accent'], 'center', tags='f')
        self._sans(160, 370, 'Anmelden mit deinem Web-Passwort' if passwort else 'Noch kein Passwort gesetzt:', 9, t['sub'], 'center', tags='f')
        if not passwort:
            self._sans(160, 386, 'python3 ~/pipix/web_ui.py --passwort', 8, t['sub'], 'center', tags='f')
        self.knopf(20, 428, 280, 30, 'Zurueck zum Maschinenraum', lambda: self.zeige('menue'), px=11)

    def seite_ssh(self):
        """Adresse fuer die Terminal-Verbindung vom Rechner oder Handy."""
        import getpass
        t = thema(self.s['nacht'])
        self.c.delete('all')
        self.c.configure(bg=t['bg'])
        self._sans(160, 34, 'SSH', 15, t['text'], 'center', tags='f')
        self._sans(160, 54, 'Terminal-Verbindung zu diesem Pi', 9, t['muted'], 'center', tags='f')

        def lauf(*argv):
            try:
                return subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                      universal_newlines=True, timeout=5).stdout.strip()
            except Exception:
                return ''
        nutzer = getpass.getuser()
        ips = [i for i in lauf('hostname', '-I').split() if i.count('.') == 3 and not i.startswith('10.55.0.')][:2]
        an = lauf('systemctl', 'is-active', 'ssh') == 'active'
        self._sans(160, 82, '● SSH-Dienst laeuft' if an else '○ SSH-Dienst ist AUS', 10,
                   '#2f8f57' if an else t['danger'], 'center', tags='f')
        if ips:
            bild = self._qr_bild('ssh://%s@%s' % (nutzer, ips[0]), 4)
            if bild is not None:
                self.c.create_image(160, 164, image=bild, tags='f')
                self.ssh_bild = bild
        y = 244
        self._sans(160, y, 'Am Rechner ins Terminal tippen:', 9, t['sub'], 'center', tags='f')
        ziele = ips + [os.uname().nodename + '.local']
        for ziel in ziele:
            y += 28
            self._sans(160, y, 'ssh %s@%s' % (nutzer, ziel), 11, t['accent'], 'center', tags='f')
        if not ips:
            y += 24
            self._sans(160, y, 'Kein Netz — zuerst WLAN verbinden', 9, t['danger'], 'center', tags='f')
        self._sans(160, y + 30, 'Passwort = dein Pi-Passwort. Danach: pipix', 9, t['muted'], 'center', tags='f')
        if not an:
            self._sans(160, y + 48, 'Einschalten: sudo systemctl enable --now ssh', 8, t['muted'],
                       'center', tags='f')
        self.knopf(20, 428, 280, 30, 'Zurueck zum Maschinenraum', lambda: self.zeige('menue'), px=11)

    def seite_vault(self):
        """Vault: alle Berichte, getrennt nach HTML-Seiten und Markdown-Dateien."""
        f = self.farben()
        self.c.delete('all')
        self.c.configure(bg=f['bg'])
        self._karte(8, 5, 48, 48, fill=f['kachel'], outline=f['linie'], width=1, tags='v_back')
        bild = self._icon('zurueck', 28)
        if bild is not None:
            self.c.create_image(32, 29, image=bild, tags='v_back')
        self.c.tag_bind('v_back', '<ButtonRelease-1>',
                        lambda e: self.root.after(10, lambda: self.zeige('menue')))
        self._sans(68, 16, 'VAULT', 13, f['ink'], 'w')
        self._sans(68, 32, 'BERICHTE & RECHERCHEN', 7, f['soft'], 'w')

        art = getattr(self, 'vault_art', 'html')
        try:
            import bericht
            html_liste = bericht.liste()
            md_liste = bericht.liste_md()
        except Exception:
            html_liste, md_liste = [], []

        # Reiter
        for i, (kennung, beschriftung, anzahl) in enumerate(
                (('html', 'SEITEN', len(html_liste)), ('md', 'MARKDOWN', len(md_liste)))):
            x = 8 + i * 154
            aktiv = (art == kennung)
            self._karte(x, 58, 148, 30,
                        fill=f['panel2'] if aktiv else f['kachel'],
                        outline=f['accent'] if aktiv else f['linie'],
                        width=2 if aktiv else 1, r=8, tags='v_tab_' + kennung)
            self._sans(x + 12, 73, '%s %d' % (beschriftung, anzahl), 9,
                       f['ink'] if aktiv else f['soft'], 'w', tags='v_tab_' + kennung)
            self.c.tag_bind('v_tab_' + kennung, '<ButtonRelease-1>',
                            lambda e, k=kennung: self._vault_reiter(k))

        eintraege = html_liste if art == 'html' else md_liste
        if not eintraege:
            self._sans(160, 240, 'Noch keine Berichte.', 11, f['soft'], 'center')
            self._sans(160, 262, 'Sag ihm: "recherchier das und mach einen Bericht"',
                       9, f['soft'], 'center')
            return
        # Blaettern: acht Eintraege je Seite
        seite = max(0, min(getattr(self, 'vault_seite', 0), (len(eintraege) - 1) // 8))
        self.vault_seite = seite
        for n, e in enumerate(eintraege[seite * 8:seite * 8 + 8]):
            y = 100 + n * 38
            self._karte(8, y, 304, 34, fill=f['kachel'], outline=f['linie'], width=1,
                        r=8, tags='v_%d' % n)
            titel = e.get('titel') or e['name'].split('-', 2)[-1].replace('-', ' ')
            self._sans(16, y + 9, titel[:40], 9, f['ink'], 'w', tags='v_%d' % n)
            self._sans(16, y + 22, '%s · %d KB' % (
                time.strftime('%d.%m. %H:%M', time.localtime(e['zeit'])),
                max(1, e['groesse'] // 1024)), 8, f['soft'], 'w', tags='v_%d' % n)
            self._sans(300, y + 17, '\u203a', 12, f['accent'], 'e', tags='v_%d' % n)
            self.c.tag_bind('v_%d' % n, '<ButtonRelease-1>',
                            lambda ev, p=e['pfad']: self._vault_oeffnen(p))

        # Blaetterknoepfe
        if len(eintraege) > 8:
            self._karte(8, 424, 80, 42, fill=f['kachel'], outline=f['linie'], r=8, tags='v_prev')
            self._sans(48, 445, '\u2039', 14, f['ink'], 'center', tags='v_prev')
            self._sans(160, 445, '%d / %d' % (seite + 1, (len(eintraege) + 7) // 8),
                       9, f['soft'], 'center')
            self._karte(232, 424, 80, 42, fill=f['kachel'], outline=f['accent'], width=2,
                        r=8, tags='v_next')
            self._sans(272, 445, '\u203a', 14, f['accent'], 'center', tags='v_next')
            self.c.tag_bind('v_prev', '<ButtonRelease-1>',
                            lambda e: self._vault_blaettern(-1))
            self.c.tag_bind('v_next', '<ButtonRelease-1>',
                            lambda e: self._vault_blaettern(1))

    def _vault_reiter(self, art):
        self.vault_art = art
        self.vault_seite = 0
        self.zeige('vault')

    def _vault_blaettern(self, richtung):
        self.vault_seite = max(0, getattr(self, 'vault_seite', 0) + richtung)
        self.zeige('vault')

    def _vault_oeffnen(self, pfad):
        """Bericht im eigenen Fenster zeigen — kein Browser, kein Fensterwechsel."""
        if pfad.endswith('.md'):
            return self._markdown_zeigen(pfad)
        self.bericht_pfad = pfad
        self.zeige('bericht')

    def seite_bericht(self):
        """Bericht auf dem Display: Einordnung, QR fuer das Handy, Volltext als Markdown."""
        f = self.farben()
        pfad = getattr(self, 'bericht_pfad', '')
        self.c.delete('all')
        self.c.configure(bg=f['bg'])
        self._karte(8, 5, 48, 48, fill=f['kachel'], outline=f['linie'], width=1, tags='b_back')
        bild = self._icon('zurueck', 28)
        if bild is not None:
            self.c.create_image(32, 29, image=bild, tags='b_back')
        self.c.tag_bind('b_back', '<ButtonRelease-1>',
                        lambda e: self.root.after(10, lambda: self.zeige('vault')))
        self._sans(68, 16, 'BERICHT', 12, f['ink'], 'w')

        md = pfad[:-5] + '.md' if pfad.endswith('.html') else pfad
        titel, woerter, abschnitte = '(unbekannt)', 0, 0
        try:
            zeilen = open(md).read().split('\n')
            if zeilen and zeilen[0].startswith('#'):
                titel = zeilen[0].lstrip('# ').strip()
            woerter = len(' '.join(zeilen).split())
            abschnitte = sum(1 for z in zeilen if z.startswith('## '))
        except Exception:
            pass
        self._sans(68, 32, '%d Woerter · %d Abschnitte' % (woerter, abschnitte), 8, f['soft'], 'w')

        # Titel, umbrochen
        y = 68
        for zeile in self._terminal_wrap(titel, 34)[:3]:
            self._sans(12, y, zeile, 13, f['ink'], 'w')
            y += 20

        # Meta aus der HTML-Fassung
        kauf = videos = quellen = 0
        if pfad.endswith('.html'):
            try:
                roh = open(pfad).read()
                kauf = roh.count('class="kaufkarte"')
                videos = roh.count('class="video"')
                quellen = roh.count('class="dom"')
            except Exception:
                pass
        y += 6
        self._sans(12, y, '%d Quellen · %d Videos · %d Bezugsquellen' % (quellen, videos, kauf),
                   9, f['sub'], 'w')

        # QR-Code fuer das Handy
        try:
            import bericht
            adresse = bericht.adresse(os.path.basename(pfad)[:-5])
        except Exception:
            adresse = ''
        qr = self._qr_bild(adresse, 4) if adresse else None
        if qr is not None:
            self.c.create_image(160, 250, image=qr, tags='b_qr')
            self.bericht_qr = qr
            self._sans(160, 330, 'Am Handy oeffnen', 9, f['soft'], 'center')
            kurz = adresse.replace('http://', '')
            self._sans(160, 346, kurz[:38], 8, f['accent'], 'center')
        else:
            self._sans(160, 250, 'Kein QR-Code', 9, f['soft'], 'center')

        # Volltext (Markdown) und Zurueck
        self.knopf(20, 392, 280, 34, 'Volltext lesen', lambda: self._markdown_zeigen(md), px=11)
        self.knopf(20, 432, 280, 30, 'Zurueck zur Liste', lambda: self.zeige('vault'), px=10)

    def _markdown_zeigen(self, pfad, seite=0, merken=True):
        """Markdown im Display: Blaettern statt Scrollen."""
        f = self.farben()
        try:
            zeilen = open(pfad).read().split('\n')
        except Exception as e:
            return self._hinweis('Nicht lesbar: %s' % str(e)[:30])
        if merken:
            self.vault_datei, self.vault_text_seite = pfad, seite
        je_seite = 30
        anfang = seite * je_seite
        self.c.delete('all')
        self.c.configure(bg=f['bg'])
        self._karte(8, 5, 48, 48, fill=f['kachel'], outline=f['linie'], width=1, tags='m_back')
        bild = self._icon('zurueck', 28)
        if bild is not None:
            self.c.create_image(32, 29, image=bild, tags='m_back')
        self.c.tag_bind('m_back', '<ButtonRelease-1>',
                        lambda e: self.root.after(10, lambda: self.zeige('vault')))
        self._sans(68, 22, 'MARKDOWN', 11, f['ink'], 'w')
        self._sans(68, 36, '%d von %d' % (seite + 1, (len(zeilen) + je_seite - 1) // je_seite),
                   8, f['soft'], 'w')
        y = 58
        for zeile in zeilen[anfang:anfang + je_seite]:
            roh = zeile.rstrip()
            if not roh:
                y += 5
                continue
            if roh.startswith('# '):
                self._sans(10, y, roh[2:][:40], 11, f['accent'], 'w'); y += 16
            elif roh.startswith('## '):
                self._sans(10, y, roh[3:][:40], 10, f['sub'], 'w'); y += 14
            elif roh.startswith(('- ', '* ')):
                self._sans(14, y, '\u2022 ' + roh[2:][:38], 8, f['ink'], 'w'); y += 11
            elif roh.startswith('>'):
                self._sans(10, y, roh.lstrip('> ')[:42], 8, f['soft'], 'w'); y += 11
            else:
                for stueck in self._terminal_wrap(roh, 52)[:2]:
                    self._sans(10, y, stueck, 8, f['ink'], 'w'); y += 10
            if y > 410:
                break
        if anfang > 0:
            self._karte(8, 424, 70, 42, fill=f['kachel'], outline=f['linie'], r=8, tags='m_prev')
            self._sans(43, 445, '\u2039', 13, f['ink'], 'center', tags='m_prev')
            self.c.tag_bind('m_prev', '<ButtonRelease-1>',
                            lambda e: self._md_blaettern(-1))
        if anfang + je_seite < len(zeilen):
            self._karte(242, 424, 70, 42, fill=f['kachel'], outline=f['accent'], width=2,
                        r=8, tags='m_next')
            self._sans(277, 445, '\u203a', 13, f['accent'], 'center', tags='m_next')
            self.c.tag_bind('m_next', '<ButtonRelease-1>',
                            lambda e: self._md_blaettern(1))

    def _md_blaettern(self, richtung):
        seite = max(0, getattr(self, 'vault_text_seite', 0) + richtung)
        self.vault_text_seite = seite
        self._markdown_zeigen(getattr(self, 'vault_datei', ''), seite, merken=False)

    def seite_subagenten(self):
        """Subagenten: an oder aus, und wie viele gleichzeitig arbeiten duerfen."""
        f = self.farben()
        try:
            import subagent
            an = subagent.ist_an()
            stufe_name = subagent.stufe()
            anzahl = subagent.parallel()
        except Exception:
            an, stufe_name, anzahl = False, 'niedrig', 2
        self.c.delete('all')
        self.c.configure(bg=f['bg'])
        self._karte(8, 5, 48, 48, fill=f['kachel'], outline=f['linie'], width=1, tags='s_back')
        bild = self._icon('zurueck', 28)
        if bild is not None:
            self.c.create_image(32, 29, image=bild, tags='s_back')
        self.c.tag_bind('s_back', '<ButtonRelease-1>',
                        lambda e: self.root.after(10, lambda: self.zeige('menue')))
        self._sans(68, 16, 'SUBAGENTEN', 13, f['ink'], 'w')
        self._sans(68, 32, 'RECHERCHE VERTEILEN', 7, f['soft'], 'w')

        # Ein/Aus
        self._karte(8, 58, 304, 46, fill=f['kachel'],
                    outline=f['accent'] if an else f['linie'], width=2, r=10,
                    tags='s_an')
        self._sans(20, 81, 'Subagenten %s' % ('AN' if an else 'AUS'), 12,
                   f['accent'] if an else f['soft'], 'w', tags='s_an')
        self._sans(300, 81, 'antippen', 8, f['soft'], 'e', tags='s_an')
        self.c.tag_bind('s_an', '<ButtonRelease-1>',
                        lambda e: self._subagenten_wechsel())

        # Stufen
        self._sans(12, 128, 'WIE VIELE GLEICHZEITIG', 8, f['soft'], 'w')
        for i, (kennung, beschriftung, wert) in enumerate(
                (('niedrig', 'NIEDRIG', 2), ('mittel', 'MITTEL', 3),
                 ('hoch', 'HOCH', 6), ('extrem', 'EXTREM', 20))):
            x = 8 + (i % 2) * 154
            y = 140 + (i // 2) * 52
            aktiv = (stufe_name == kennung)
            self._karte(x, y, 148, 46, fill=f['panel2'] if aktiv else f['kachel'],
                        outline=f['accent'] if aktiv else f['linie'],
                        width=2 if aktiv else 1, r=10, tags='s_st_' + kennung)
            self._sans(x + 74, y + 17, beschriftung, 9,
                       f['ink'] if aktiv else f['soft'], 'center', tags='s_st_' + kennung)
            self._sans(x + 74, y + 32, '%d parallel' % wert, 8,
                       f['accent'] if aktiv else f['soft'], 'center',
                       tags='s_st_' + kennung)
        for kennung in ('niedrig', 'mittel', 'hoch', 'extrem'):
            self.c.tag_bind('s_st_' + kennung, '<ButtonRelease-1>',
                            lambda e, k=kennung: self._subagenten_stufe(k))

        # Erklaerung und Messwerte
        try:
            frei = 0
            for zeile in open('/proc/meminfo'):
                if zeile.startswith('MemAvailable'):
                    frei = int(zeile.split()[1]) // 1024
                    break
        except Exception:
            frei = 0
        y = 252
        try:
            import subagent as _sa
            gewuenscht = _sa.STUFEN.get(stufe_name, 2)
        except Exception:
            gewuenscht = anzahl
        self._sans(12, y, 'Aktuell: %d Subagenten gleichzeitig' % anzahl, 10, f['ink'], 'w')
        y += 19
        self._sans(12, y, 'Speicher frei: %d MB' % frei, 9, f['sub'], 'w')
        y += 16
        hinweis = 'je Subagent etwa 30 MB, 120 MB bleiben frei'
        if anzahl < gewuenscht:
            hinweis = 'Speicher bremst: gewuenscht %d, erlaubt %d' % (gewuenscht, anzahl)
        self._sans(12, y, hinweis, 8, f['soft'], 'w')
        y += 30
        for zeile in ('Ein Subagent recherchiert selbststaendig:',
                      'Netzsuche, Seiten lesen, Ergebnis zurueck.',
                      'Sechs gleichzeitig heisst: sechs Themen in',
                      'der Zeit von einem. Der Speicher ist selten',
                      'der Engpass, eher das Netz.'):
            self._sans(12, y, zeile, 8, f['soft'], 'w')
            y += 14
        self.knopf(20, 432, 280, 32, 'Zurueck zum Maschinenraum',
                   lambda: self.zeige('menue'), px=11)

    def _subagenten_stufe(self, name):
        try:
            import subagent
            subagent.stufe_setzen(name)
            self._hinweis('Subagenten: %s (%d parallel)'
                          % (name.upper(), subagent.parallel()))
        except Exception as e:
            self._hinweis('Nicht setzbar: %s' % str(e)[:30])
        if getattr(self, 'seite', '') == 'subagenten':
            self.zeige('subagenten')

    def _einrichten_oeffnen(self):
        """Einrichtungsseite zeigen — und den kleinen Server dazu starten.

        Bewusst ohne sudo: setup.py laeuft als derselbe Benutzer auf Port 8787.
        So braucht die Oberflaeche keinerlei Systemrechte."""
        try:
            import socket
            laeuft = False
            s = socket.socket()
            s.settimeout(1)
            try:
                s.connect(('127.0.0.1', 8787))
                laeuft = True
            except Exception:
                pass
            finally:
                s.close()
            if not laeuft:
                hier = os.path.dirname(os.path.abspath(__file__))
                subprocess.Popen([sys.executable, os.path.join(hier, 'setup.py')],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
                time.sleep(1.5)
        except Exception as e:
            print('Einrichtung nicht startbar:', e, flush=True)
        self.zeige('einrichten')

    def _setup_adresse(self):
        """Adresse der Einrichtungsseite holen — Token notfalls selbst erzeugen."""
        try:
            import setup
            z = setup.zustand_lesen()
            if not z:
                token, adresse = setup.zustand_neu()
            else:
                token, adresse = z['token'], setup.eigene_ip() + ':%d' % setup.PORT
            return 'http://%s/s/%s' % (adresse, token)
        except Exception as e:
            print('Setup-Adresse nicht ermittelbar:', e, flush=True)
            return ''

    def seite_einrichten(self):
        """Ersteinrichtung: QR-Code aufs Handy, dort die Angaben eintragen."""
        t = thema(self.s['nacht'])
        self.c.delete('all')
        self.c.configure(bg=t['bg'])
        self._sans(160, 34, 'EINRICHTEN', 15, t['text'], 'center', tags='e')
        self._sans(160, 54, 'Mit dem Handy scannen', 9, t['muted'], 'center', tags='e')
        url = self._setup_adresse()
        bild = self._qr_bild(url, 5) if url else None
        if bild is not None:
            self.c.create_image(160, 150, image=bild, tags='e')
            self.qr_bild = bild          # Referenz halten, sonst verschwindet das Bild
        else:
            self._sans(160, 150, 'QR-Code nicht verfuegbar', 10, t['muted'], 'center', tags='e')
        # Adresse als Text, damit sie notfalls abgetippt werden kann
        rest = url.replace('http://', '')
        teile = [rest[i:i + 26] for i in range(0, len(rest), 26)][:3]
        for i, zeile in enumerate(teile):
            self._sans(160, 300 + i * 15, zeile, 10, t['accent'], 'center', tags='e')
        self._sans(160, 372, 'Telegram, Ollama, Deepgram', 9, t['sub'], 'center', tags='e')
        self._sans(160, 388, 'Mehr braucht es nicht', 9, t['sub'], 'center', tags='e')
        self._sans(160, 410, 'Frist 15 Minuten', 8, t['muted'], 'center', tags='e')
        self.knopf(20, 428, 280, 30, 'Einrichtung neu starten', self._setup_neu, px=11)
        self.knopf(268, 6, 44, 34, 'X', self._einrichten_schliessen, px=14)

    # --- Team: Agenten miteinander verbinden -----------------------------
    def _team_aufruf(self, pfad, daten=None, timeout=3):
        import urllib.request
        req = urllib.request.Request('http://127.0.0.1:8790' + pfad, data=json.dumps(daten or {}).encode(),
                                     method='POST')
        with urllib.request.urlopen(req, timeout=timeout) as a:
            return json.load(a)

    def _team_im_hintergrund(self, pfad, daten=None, ergebnis=None, timeout=15):
        def lauf():
            try:
                r = self._team_aufruf(pfad, daten, timeout)
                if ergebnis:
                    ergebnis(r)
            except Exception as e:
                self._team_fehler = str(e)[:40]
        threading.Thread(target=lauf, daemon=True).start()

    def _team_start(self):
        self._team_laeuft = False
        self._team_tick()

    def _team_tick(self):
        """Alle 1,5 s den Team-Dienst fragen; Seite neu zeichnen, wenn sich etwas aendert."""
        if self.seite != 'team':
            return
        def holen():
            try:
                st = self._team_aufruf('/lokal/stand', timeout=2)
            except Exception:
                st = {'phase': 'aus'}
            sig = json.dumps([st.get('phase'), st.get('sas'), st.get('rest', 0) // 5, st.get('meldung'),
                              [x['name'] for x in st.get('partner_liste', [])],
                              getattr(self, '_team_funde', None) is not None,
                              st.get('ja_ich'), st.get('ja_partner')])
            self._team_stand = st
            if sig != getattr(self, '_team_sig', None):
                self._team_sig = sig
                self.root.after(10, lambda: self.seite == 'team' and self.zeige('team'))
        threading.Thread(target=holen, daemon=True).start()
        self.root.after(1500, self._team_tick)

    def seite_team(self):
        t = thema(self.s['nacht'])
        st = getattr(self, '_team_stand', None) or {'phase': 'ruhig', 'partner_liste': []}
        phase = st.get('phase', 'ruhig')
        self._sans(160, 30, 'TEAM', 15, t['text'], 'center', tags='f')
        self._sans(160, 50, 'Ich bin: ' + str(st.get('ich') or ort.spitzname() or '-'), 9, t['accent'],
                   'center', tags='f')
        zurueck = lambda: self.zeige('menue')

        if phase == 'aus':
            self._sans(160, 160, 'Team-Dienst laeuft nicht', 12, t['text'], 'center', tags='f')
            self._sans(160, 185, 'sudo systemctl start pipix-team', 8, t['muted'], 'center', tags='f')
        elif phase == 'offen':
            self._sans(160, 120, 'Warte auf den anderen Pi ...', 12, t['text'], 'center', tags='f')
            self._sans(160, 150, 'Dort: Team -> Partner suchen', 9, t['muted'], 'center', tags='f')
            self._sans(160, 190, 'noch %d s' % st.get('rest', 0), 11, t['accent'], 'center', tags='f')
            self.knopf(20, 380, 280, 34, 'Abbrechen',
                       lambda: (self._team_im_hintergrund('/lokal/abbrechen'), None)[1], px=12)
            self.knopf(20, 428, 280, 30, 'Zurueck zum Maschinenraum', zurueck, px=11)
            return
        elif phase == 'vergleich':
            z = st.get('sas', '')
            self._sans(160, 105, 'Verbinde mit ' + str(st.get('partner') or '?'), 11, t['text'], 'center', tags='f')
            self._sans(160, 190, z[:3] + '  ' + z[3:], 34, t['accent'], 'center', tags='f')
            self._sans(160, 240, 'Zeigt der andere Pi dieselbe Zahl?', 10, t['sub'], 'center', tags='f')
            if st.get('ja_ich'):
                self._sans(160, 300, 'Warte auf den Partner ...', 11, t['muted'], 'center', tags='f')
            else:
                self.knopf(20, 280, 135, 44, 'Ja, gleich',
                           lambda: self._team_im_hintergrund('/lokal/bestaetigen', {'ja': True}), px=13)
                self.knopf(165, 280, 135, 44, 'Nein',
                           lambda: self._team_im_hintergrund('/lokal/bestaetigen', {'ja': False}), px=13)
            if st.get('meldung'):
                self._sans(160, 350, st['meldung'], 9, t['muted'], 'center', tags='f')
            self.knopf(20, 428, 280, 30, 'Zurueck zum Maschinenraum', zurueck, px=11)
            return
        elif phase == 'fertig':
            self._sans(160, 130, 'Verbunden', 16, t['accent'], 'center', tags='f')
            self._sans(160, 160, str(st.get('meldung') or ''), 10, t['text'], 'center', tags='f')
            self._sans(160, 190, 'Sie gleichen jetzt ihr Gedaechtnis ab.', 9, t['muted'], 'center', tags='f')

        # Partnerliste (Ruhe, fertig, aus)
        y = 85
        liste = st.get('partner_liste') or []
        if not liste and phase in ('ruhig', 'fertig'):
            self._sans(160, 105, 'Noch kein Partner verbunden.', 10, t['muted'], 'center', tags='f')
        for x in liste[:4]:
            wann = x.get('zuletzt') or 0
            if wann:
                m = int((time.time() - wann) / 60)
                txt = 'abgeglichen vor %d min' % m if m < 120 else 'abgeglichen vor %d h' % (m // 60)
            else:
                txt = 'noch nicht abgeglichen'
            self._sans(24, y, '\u25cf ' + str(x['name'])[:22], 11, t['text'], 'w', tags='f')
            self._sans(40, y + 15, x.get('host', '') + ' \u00b7 ' + txt, 8, t['muted'], 'w', tags='f')
            y += 40

        if phase in ('ruhig', 'fertig', 'aus'):
            funde = getattr(self, '_team_funde', None)
            if funde is not None:
                self._sans(160, 270, 'Gefunden:' if funde else 'Kein Pi mit offener Kopplung gefunden.',
                           9, t['sub'], 'center', tags='f')
                for i, f in enumerate(funde[:3]):
                    self.knopf(20, 285 + i * 36, 280, 32, str(f['name'])[:24],
                               lambda f=f: self._team_verbinden(f), px=11)
            if funde is None:
                self.knopf(20, 342, 135, 30, 'Verbinden', self._team_oeffnen, px=10)
                self.knopf(165, 342, 135, 30, 'Gespraeche', lambda: self.zeige('team_chat'), px=10)
            if funde is None:
                self.knopf(20, 376, 135, 30, 'Partner suchen', self._team_suchen, px=10)
                self.knopf(165, 376, 135, 30, 'Jetzt abgleichen', self._team_abgleichen, px=10)
            self.knopf(20, 428, 280, 30, 'Zurueck zum Maschinenraum', zurueck, px=11)

    def seite_team_chat(self):
        """Mitlesen: was die Agenten untereinander besprochen haben (neuestes Gespraech)."""
        t = thema(self.s['nacht'])
        self._sans(160, 30, 'GESPRAECHE', 15, t['text'], 'center', tags='f')
        try:
            liste = self._team_aufruf('/lokal/gespraeche').get('liste', [])
        except Exception:
            liste = []
        if not liste:
            self._sans(160, 160, 'Noch keine Gespraeche.', 11, t['muted'], 'center', tags='f')
        else:
            g = liste[0]
            self._sans(160, 56, '%s \u00b7 %d Nachrichten' % (str(g.get('partner', ''))[:18],
                                                           len(g.get('msgs', []))), 9, t['accent'], 'center', tags='f')
            y = 80
            for m in (g.get('msgs') or [])[-6:]:
                wer = 'ICH' if m.get('von') == 'ich' else str(m.get('von'))[:10].upper()
                self._sans(14, y, wer, 8, t['accent'] if m.get('von') == 'ich' else t['sub'], 'w', tags='f')
                y += 13
                text = ' '.join(str(m.get('text', '')).split())[:110]
                for zeile in [text[i:i + 44] for i in range(0, len(text), 44)][:3]:
                    self._sans(14, y, zeile, 9, t['text'], 'w', tags='f')
                    y += 13
                y += 7
                if y > 400:
                    break
        self.knopf(20, 428, 280, 30, 'Zurueck zum Team', lambda: self.zeige('team'), px=11)

    def _team_oeffnen(self):
        self._team_funde = None
        self._team_im_hintergrund('/lokal/oeffnen')

    def _team_suchen(self):
        self._hinweis('Suche im Heimnetz ...')

        def fertig(r):
            self._team_funde = r.get('funde', [])
            self._team_sig = None
        self._team_im_hintergrund('/lokal/suchen', ergebnis=fertig, timeout=20)

    def _team_verbinden(self, f):
        self._team_funde = None

        def fertig(r):
            self._team_sig = None
        self._team_im_hintergrund('/lokal/verbinden', {'host': f['host'], 'port': f.get('port', 8790)},
                                  ergebnis=fertig, timeout=15)

    def _team_abgleichen(self):
        self._hinweis('Abgleich laeuft ...')
        self._team_im_hintergrund('/lokal/abgleich', timeout=60)

    def seite_farbe(self):
        """Farbpicker: dem Avatar dieses Geraets einen Farbton geben (mehrere Pis auseinanderhalten)."""
        t = thema(self.s['nacht'])
        self._sans(160, 30, 'AVATAR-FARBE', 15, t['text'], 'center', tags='f')
        self._sans(160, 52, 'Tippe oder ziehe auf den Farbbalken', 9, t['muted'], 'center', tags='f')
        start = self._avatar_farbton
        self._farbwahl = start
        vorschau = self.c.create_image(160, 160, image=None, tags='f')
        balken_y, balken_h, x0, breite = 290, 44, 20, 280

        def zeigen():
            self._avatar_vorschau = -1 if self._farbwahl is None else self._farbwahl
            self.bilder.clear()
            self.c.itemconfigure(vorschau, image=self.bild(self.anims['idle']['frames'][0]))
            marke = 0 if self._farbwahl is None else int(x0 + self._farbwahl / 360.0 * breite)
            self.c.coords(zeiger, marke, balken_y - 5, marke, balken_y + balken_h + 5)
            self.c.itemconfigure(zeiger, state='hidden' if self._farbwahl is None else 'normal')
            self.c.itemconfigure(name_zeile, text='Standard (Violett-Rosa)' if self._farbwahl is None
                                 else 'Eigener Farbton')

        for i in range(56):
            r, g, b = __import__('colorsys').hsv_to_rgb(i / 56.0, 0.55, 1.0)
            self.c.create_rectangle(x0 + i * breite / 56.0, balken_y, x0 + (i + 1) * breite / 56.0 + 1,
                                    balken_y + balken_h, outline='',
                                    fill='#%02x%02x%02x' % (int(r * 255), int(g * 255), int(b * 255)),
                                    tags=('f', 'farbbalken'))
        zeiger = self.c.create_line(0, 0, 0, 0, fill=t['text'], width=3, tags='f')
        name_zeile = self._sans(160, 272, '', 10, t['sub'], 'center', tags='f')

        def waehlen(e):
            self._farbwahl = int(max(0, min(359, (e.x - x0) * 360.0 / breite)))
            zeigen()
        self.c.tag_bind('farbbalken', '<Button-1>', waehlen)
        self.c.tag_bind('farbbalken', '<B1-Motion>', waehlen)

        def standard():
            self._farbwahl = None
            zeigen()

        def speichern():
            ort.avatar_farbe_setzen(self._farbwahl)
            self._avatar_farbton, self._avatar_vorschau = self._farbwahl, None
            self.bilder.clear()
            self.zeige('menue')

        def abbrechen():
            self._avatar_vorschau = None
            self.bilder.clear()
            self.zeige('menue')
        self.knopf(20, 350, 135, 34, 'Standard', standard, px=11)
        self.knopf(165, 350, 135, 34, 'Speichern', speichern, px=11)
        self.knopf(20, 394, 280, 30, 'Abbrechen', abbrechen, px=11)
        zeigen()

    def seite_spitzname(self):
        """Dem Geraet einen Namen geben, der oben neben der Uhr steht (bei mehreren Pis)."""
        t = thema(self.s['nacht'])
        self._sans(160, 34, 'SPITZNAME', 15, t['text'], 'center', tags='f')
        self._sans(160, 56, 'Steht oben neben der Uhrzeit', 9, t['muted'], 'center', tags='f')
        self._sans(160, 120, 'Aktuell: ' + (ort.spitzname() or '-'), 11, t['sub'], 'center', tags='f')
        eintrag = tk.Entry(self.root, font=('DejaVu Sans', 16), justify='center')
        eintrag.insert(0, ort.spitzname())
        self.spitz_eintrag = eintrag
        self.c.create_window(160, 175, window=eintrag, width=280, height=40, tags='f')
        eintrag.focus_set()
        eintrag.select_range(0, 'end')
        self._tastatur_an()

        def speichern():
            ort.spitzname_setzen(eintrag.get())
            fertig()

        def fertig():
            self._tastatur_aus()
            try:
                eintrag.destroy()
            except Exception:
                pass
            self.zeige('menue')
        self.knopf(20, 232, 280, 36, 'Speichern', speichern, px=13)
        self.knopf(20, 276, 280, 30, 'Abbrechen', fertig, px=11)
        self._sans(160, 330, 'Maximal 14 Zeichen. Leer = kein Name.', 8, t['muted'], 'center', tags='f')

    def _tastatur_an(self):
        if shutil.which('onboard') and sh('pgrep', '-x', 'onboard')[0] != 0:
            subprocess.Popen(['onboard'], start_new_session=True)

    def _tastatur_aus(self):
        sh('pkill', '-x', 'onboard')

    def _touch_kalibrieren(self):
        """Vier Kreuze antippen (kalibrieren.py im Vollbild darueber). Danach zurueck in den Maschinenraum."""
        skript = os.path.join(HIER, 'kalibrieren.py')
        if not os.path.exists(skript):
            return self._hinweis('kalibrieren.py fehlt')

        def lauf():
            try:
                r = subprocess.run([sys.executable, skript], capture_output=True, text=True, timeout=400)
                ok = 'gespeichert' in r.stdout
                msg = 'Touch kalibriert' if ok else 'Kalibrierung abgebrochen'
            except Exception as e:
                msg = 'Kalibrierung: %s' % str(e)[:40]
            self.root.after(0, lambda: (setattr(self, 'menue_seite', 4), self.zeige('menue'), self._hinweis(msg)))
        threading.Thread(target=lauf, daemon=True).start()

    def _einrichten_schliessen(self):
        """Kreuz: Einrichtung jetzt weglegen, kommt nach 15 Minuten wieder, wenn noch nichts da ist."""
        self._einrichten_pause = time.time() + 900
        self.zeige('start')

    def _setup_neu(self):
        try:
            import setup
            setup.zustand_neu()
            self._hinweis('Neuer Code erzeugt')
        except Exception as e:
            self._hinweis('Nicht moeglich: %s' % str(e)[:30])
        self.zeige('einrichten')

    def seite_antwort(self):
        """Vollbild-Antwort: grosser Text ueber den ganzen Bildschirm.
        Oben (falls vorhanden) der per Sprache erkannte Satz, darunter die Antwort.
        Tippen = schliessen. Auto-Rueckkehr nach 60 s."""
        self.seite = 'antwort'
        f = self.farben()
        self.c.configure(bg=f['bg'])

        # --- Was wurde gehoert? (nur wenn per Sprache) ---
        gehoert = self._letzte_spracheingabe(max_alter=180)
        y = 8
        if gehoert:
            self.text(8, y, '🎤 gehoert:', 10, '#1a8a4f')
            for i, zeile in enumerate(self._antwort_umbrechen(gehoert, breite=42)[:2]):
                self.text(8, y + 14 + i * 13, zeile, 11, f['soft'])
            y += 14 + 13 * min(2, len(self._antwort_umbrechen(gehoert, breite=42)))
            y += 4
        self.c.create_line(0, y, 320, y, fill=f['linie'])
        y += 6

        # --- Antwort: so gross wie moeglich ---
        text = (self.antwort_text or '').strip()
        platz_hoehe = 470 - y - 44          # Platz bis zum Schliessen-Knopf
        # Schriftgroesse so waehlen, dass es moeglichst gross bleibt, aber passt
        gewaehlt = None
        for font_size, breite in ((26, 17), (22, 20), (19, 23), (16, 28), (14, 32), (12, 38)):
            zeilen = self._antwort_umbrechen(text, breite=breite)
            if len(zeilen) * (font_size + 6) <= platz_hoehe:
                gewaehlt = (font_size, breite, zeilen)
                break
        if gewaehlt is None:
            font_size, breite = 12, 38
            zeilen = self._antwort_umbrechen(text, breite=breite)
            max_zeilen = max(1, platz_hoehe // (font_size + 6))
            zeilen = zeilen[:max_zeilen]
        else:
            font_size, breite, zeilen = gewaehlt

        yy = y
        for z in zeilen:
            self.text(160, yy, z, font_size, farbe=f['ink'], anker='n')
            yy += font_size + 6

        # --- Schliessen-Knopf ---
        self.antwort_close_bg = self.c.create_rectangle(100, 444, 220, 474,
                                                       fill='#1a8a4f', outline='',
                                                       tags='antwort_close')
        self.antwort_close_text = self.text(160, 459, 'Schliessen', px=12,
                                            farbe='#ffffff', anker='center',
                                            tags='antwort_close')
        self.c.tag_bind('antwort_close', '<Button-1>', lambda e: self.zeige('start'))

        # Auto-Rueckkehr nach 60 s
        if getattr(self, '_antwort_return_job', None) is not None:
            try:
                self.root.after_cancel(self._antwort_return_job)
            except Exception:
                pass
        self._antwort_return_job = self.root.after(60000, lambda: self.zeige('start'))

    def _aufnahme_status(self):
        """Sekunden der laufenden Echo-Aufnahme, oder None wenn keine laeuft."""
        try:
            p = os.path.expanduser('~/.config/pipix/recording.json')
            d = json.load(open(p))
            if not d.get('recording') or time.time() - float(d.get('ts', 0)) > 8:
                return None
            if d.get('art') not in (None, 'memo', 'frage'):
                return None   # z.B. 'transkribiere' -> kein REC anzeigen
            return float(d.get('seconds') or 0)
        except Exception:
            pass
        return None

    def _letzte_spracheingabe(self, max_alter=180):
        """Liest den zuletzt per Echo gesprochenen Satz (voice_input.json), wenn frisch."""
        try:
            p = os.path.expanduser('~/.config/pipix/voice_input.json')
            d = json.load(open(p))
            if time.time() - float(d.get('ts', 0)) <= max_alter:
                return str(d.get('text') or '').strip()
        except Exception:
            pass
        return ''

    def _antwort_umbrechen(self, text, breite=22):
        """Bricht Text in Zeilen mit max `breite` Zeichen um."""
        woerter = text.split()
        zeilen = []
        aktuell = ''
        for w in woerter:
            if not aktuell:
                aktuell = w
            elif len(aktuell) + 1 + len(w) <= breite:
                aktuell += ' ' + w
            else:
                zeilen.append(aktuell)
                aktuell = w
        if aktuell:
            zeilen.append(aktuell)
        return zeilen

    # --- Terminal-Ansicht: Live-Log der Bot-Aktivitaet -------------------
    def _zerlege_tool(self, text):
        """'web_suche({"frage": "x"})' -> ('Sucht im Netz', 'x')"""
        m = re.match(r'([a-z_]+)\((.*)\)\s*$', text or '', re.S)
        if not m:
            return (text or '?', '')
        name, roh = m.group(1), m.group(2).strip()
        ziel = ''
        if roh.startswith('{'):
            try:
                d = json.loads(roh)
                for k in ('url', 'frage', 'begriff', 'command', 'titel', 'quelle', 'text'):
                    if d.get(k):
                        ziel = str(d[k])
                        break
            except Exception:
                ziel = roh[:90]
        else:
            ziel = roh[:90]
        return (AKTION_TEXT.get(name, name), ziel)

    def _jetzt(self):
        """Was laeuft in dieser Sekunde? -> (was, ziel, sekunden) oder None"""
        eintraege = lese_activity(8)
        if not eintraege:
            return None
        typ, text, ts = eintraege[-1]
        if typ != 'tool':
            return None
        was, ziel = self._zerlege_tool(text)
        return was, ziel, max(0.0, time.time() - ts)

    def seite_terminal(self):
        """Live-Monitor: gross, was er JETZT tut, darunter die letzten Schritte."""
        self.seite = 'terminal'
        t = thema(self.s['nacht'])
        self.kopf_knoepfe = {}
        self.c.bind('<ButtonRelease-1>', self._canvas_klick)
        self.terminal_header = self._sans(16, 20, 'PIpix arbeitet', 13, t['text'], 'w')
        self.terminal_status = self._sans(304, 20, '', 10, t['muted'], 'e')
        self.c.create_line(0, 34, 320, 34, fill=t['border'])
        self._karte(8, 42, 304, 104, fill=t['panel'], outline=t['accent'], width=2, tags='jetzt')
        self._sans(20, 58, 'GERADE', 8, t['muted'], 'w', tags='jetzt')
        self.terminal_jetzt_was = self._sans(20, 80, '', 15, t['text'], 'w', tags='jetzt')
        self.terminal_jetzt_ziel = self._sans(20, 104, '', 9, t['muted'], 'w',
                                              tags='jetzt', width=274)
        self.terminal_jetzt_sek = self._sans(304, 58, '', 8, t['accent'], 'e', tags='jetzt')
        self.term_schritte = self._sans(20, 160, 'SCHRITTE', 8, t['muted'], 'w')
        self.terminal_log_items = []
        # Messwerte unten, damit man waehrend der Arbeit Temperatur, Speicher und Last sieht
        self._karte(8, 366, 304, 72, fill=t['panel'], outline=t['border'], width=1)
        self.term_balken = {}
        for name, x, y, farbe in (('TEMP', 18, 376, t['danger']), ('RAM', 166, 376, t['accent']),
                                  ('CPU', 18, 394, t['sub']), ('DSK', 166, 394, t['warm'])):
            self._sans(x, y + 4, name, 7, farbe, 'w')
            zahl = self._sans(x + 138, y + 3, '', 8, t['muted'], 'e')
            self.term_balken[name] = dict(x=x + 36, y=y, w=72, h=7, farbe=farbe, zahl=zahl, tag='tb_' + name)
        self.term_modell = self._sans(20, 424, '', 8, t['sub'], 'w')
        self._terminal_mess_zaehler = 0
        self._terminal_render()
        self._karte(8, 446, 148, 28, fill=t['danger'], outline=t['danger'], width=1,
                    tags='terminal_stopp', r=14)
        self._sans(82, 460, '\u25a0  STOPP', 11, '#ffffff', 'center', tags='terminal_stopp')
        self.c.tag_bind('terminal_stopp', '<ButtonRelease-1>', lambda e: self._stopp_gedrueckt())
        self._karte(164, 446, 148, 28, fill=t['panel2'], outline=t['border'], width=1,
                    tags='terminal_close', r=14)
        self._sans(238, 460, 'Schliessen', 11, t['text'], 'center', tags='terminal_close')
        self.c.tag_bind('terminal_close', '<ButtonRelease-1>', lambda e: self.zeige('start'))
        self._terminal_tick()

    def _subagenten_stand(self):
        """Laufende Subagenten samt Fortschritt (sie schreiben je eine Datei)."""
        ordner = os.path.expanduser('~/.config/pipix/lauf')
        raus = []
        try:
            for name in os.listdir(ordner):
                if not name.endswith('.json'):
                    continue
                try:
                    with open(os.path.join(ordner, name)) as f:
                        d = json.load(f)
                except Exception:
                    continue
                if time.time() - float(d.get('ts', 0)) > 120:
                    continue
                raus.append(d)
        except Exception:
            pass
        return sorted(raus, key=lambda d: int(d.get('pid', 0)))[:20]

    def _terminal_render(self):
        """Die letzten Werkzeugschnitte kompakt unter dem GERADE-Block."""
        f = self.farben()
        for item_id in getattr(self, 'terminal_log_items', []):
            try:
                self.c.delete(item_id)
            except Exception:
                pass
        try:
            self.c.delete('lauf')
        except Exception:
            pass
        self.terminal_log_items = []
        # Laufende Subagenten: eine Kachel je Arbeiter, zwei Spalten, alle 20 sichtbar
        y = 178
        laufend = self._subagenten_stand()
        self.c.itemconfigure(self.term_schritte,
                             text='SCHWARM  %d aktiv' % len(laufend) if laufend else 'SCHRITTE')
        if laufend:
            for i, lauf in enumerate(laufend):
                xx, yy = 20 + (i % 2) * 146, 176 + (i // 2) * 18
                name = str(lauf.get('thema') or '').split(':')[0]
                name = re.sub(r'\s+(neueste Version|latest release)$', '', name)[:22]
                anteil = min(1.0, float(lauf.get('nr', 0)) / max(1, float(lauf.get('gesamt', 6))))
                self.terminal_log_items.append(self._sans(xx, yy, name, 7, f['ink'], 'w'))
                self._balken(xx, yy + 7, 132, 3, anteil * 100, f['accent'], tags='lauf')
            return                      # waehrend des Schwarms gehoert die Flaeche den Subagenten
        eintraege = [e for e in lese_activity(20) if e[0] == 'tool'][-6:]
        for typ, text, ts in reversed(eintraege):
            if y > 340:
                break
            was, ziel = self._zerlege_tool(text)
            try:
                zeit = time.strftime('%H:%M:%S', time.localtime(ts))
            except Exception:
                zeit = '--:--:--'
            self.terminal_log_items.append(self._sans(20, y, zeit, 8, f['soft'], 'w'))
            self.terminal_log_items.append(self._sans(74, y, was[:28], 9, f['ink'], 'w'))
            if ziel:
                kurz = ziel[:36] + ('\u2026' if len(ziel) > 36 else '')
                self.terminal_log_items.append(self._sans(74, y + 11, kurz, 8, f['soft'], 'w'))
            y += 34

    def _terminal_tick(self):
        """Alle 500 ms: GERADE-Block und Schritte aktualisieren."""
        if getattr(self, 'seite', '') != 'terminal':
            return
        t = thema(self.s['nacht'])
        state = lese_state()
        busy = bool(state.get('busy'))
        try:
            jetzt = self._jetzt()
            schwarm = len(self._subagenten_stand())
            if schwarm:
                self.c.itemconfigure(self.terminal_jetzt_was, text='Schwarm arbeitet')
                self.c.itemconfigure(self.terminal_jetzt_sek, text='')
                self.c.itemconfigure(self.terminal_jetzt_ziel,
                                     text='%d Subagenten lesen gerade' % schwarm)
            elif jetzt:
                was, ziel, sek = jetzt
                self.c.itemconfigure(self.terminal_jetzt_was, text=was)
                self.c.itemconfigure(self.terminal_jetzt_sek, text='%ds' % int(sek))
                self.c.itemconfigure(self.terminal_jetzt_ziel, text=ziel[:150] or 'laeuft ...')
            elif busy:
                self.c.itemconfigure(self.terminal_jetzt_was, text='Denkt nach')
                self.c.itemconfigure(self.terminal_jetzt_sek, text='')
                self.c.itemconfigure(self.terminal_jetzt_ziel,
                                     text='wartet auf das Modell')
            else:
                self.c.itemconfigure(self.terminal_jetzt_was, text='Fertig')
                self.c.itemconfigure(self.terminal_jetzt_sek, text='')
                self.c.itemconfigure(self.terminal_jetzt_ziel, text='')
            anzahl = len([e for e in lese_activity(80) if e[0] == 'tool'])
            self.c.itemconfigure(self.terminal_status,
                                 text=('\u25cf %d Schritte' % anzahl) if busy else '\u25cb idle',
                                 fill=t['danger'] if busy else t['muted'])
        except Exception:
            return
        self._terminal_render()
        self._terminal_mess_zaehler = getattr(self, '_terminal_mess_zaehler', 0) + 1
        if self._terminal_mess_zaehler % 4 == 1:
            try:
                mess = self._system_werte()
                for name, wert, text in (('TEMP', min(100.0, mess['temp'] * 100.0 / 85.0), '%.0f\u00b0C' % mess['temp']),
                                         ('RAM', mess['ram'], '%.0f%%' % mess['ram']),
                                         ('CPU', mess['cpu'], '%.0f%%' % mess['cpu']),
                                         ('DSK', mess['disk'], '%.0f%%' % mess['disk'])):
                    geo = self.term_balken[name]
                    farbe = self._temp_farbe(mess['temp']) if name == 'TEMP' else geo['farbe']
                    self.c.delete(geo['tag'])
                    self._balken(geo['x'], geo['y'], geo['w'], geo['h'], wert, farbe, tags=(geo['tag'],))
                    self.c.itemconfigure(geo['zahl'], text=text, fill=farbe)
                self.c.itemconfigure(self.term_modell, text='\u25c6 %s \u00b7 %s \u00b7 W%d%%' % (
                    self._modell_kurz(), _kontext_kurz(), mess['wlan']))
            except Exception:
                pass
        activity = lese_activity(1)
        letzte_ts = activity[-1][2] if activity else 0
        if not busy and letzte_ts and (time.time() - letzte_ts > 8):
            self.zeige('start')
            return
        self.root.after(500, self._terminal_tick)

    def farben(self):
        """Farben des aktiven Themes. Die alten Schluessel bleiben erhalten,
        damit alle Unterseiten ohne Umbau mitziehen."""
        t = thema(self.s['nacht'])
        return dict(bg=t['bg'], ink=t['text'], soft=t['muted'], linie=t['border'],
                    kachel=t['panel'], panel2=t['panel2'], accent=t['accent'],
                    sub=t['sub'], danger=t['danger'], warm=t['warm'],
                    radius=t['radius'], roh=t)
    def text(self, x, y, t, px=13, farbe=None, anker='nw', tags=None,
             width=None, justify='left'):
        """Text auf den Canvas. width bricht um (wird von meldung() und der
        Sprachseite gebraucht) — fehlte hier und liess beide Seiten abstuerzen."""
        kw = {}
        if tags is not None:
            kw['tags'] = tags
        if width:
            kw['width'] = width
            kw['justify'] = justify
        return self.c.create_text(x, y, text=t, anchor=anker, fill=farbe or self.farben()['ink'],
                                  font=('DejaVu Sans Mono', -px, 'bold'), **kw)

    def knopf(self, x, y, w, h, beschriftung, aktion, zeichen='', farbe='#1b7fbd', px=13):
        f = self.farben()
        tag = f'k{x}_{y}'
        self.c.create_rectangle(x, y, x + w, y + h, fill=f['kachel'], outline=f['linie'], width=2, tags=tag)
        tx = x + 10
        if zeichen:
            self.c.create_oval(x + 8, y + h / 2 - 13, x + 34, y + h / 2 + 13, fill=farbe, outline='', tags=tag)
            self.text(x + 21, y + h / 2, zeichen, 13, '#ffffff', 'center', tags=tag)
            tx = x + 42
        self.text(tx, y + h / 2, beschriftung, px, anker='w', tags=tag)
        self.c.tag_bind(tag, '<ButtonRelease-1>', lambda e: self.root.after(10, aktion))

    def zeige(self, seite):
        """Seite aufbauen. Ein Fehler darf nie eine leere (weisse) Flaeche hinterlassen:
        dann wird die Startseite gezeichnet und der Fehler protokolliert."""
        self.seite = seite
        e = getattr(self, 'spitz_eintrag', None)
        if e is not None:        # Eingabefeld der Spitznamen-Seite nie stehen lassen
            self.spitz_eintrag = None
            try:
                e.destroy()
            except Exception:
                pass
        try:
            self.c.delete('all')
            # Der Canvas ist jetzt leer: alle gemerkten Item-Nummern sind ungueltig.
            # Ohne dieses Zuruecksetzen laufen Timer in TclError-Fehlerfluten.
            self.mikro_label = self.mikro_bg = self.mikro_indikator = None
            self.status_herz = self.status_herz_text = None
            self.herz_item = None
            self.qr_bild = self.fern_bild = None
            self.c.configure(bg=self.farben()['bg'])
            getattr(self, 'seite_' + seite)()
            if seite == 'team' and not getattr(self, '_team_laeuft', False):
                self._team_laeuft = True
                self.root.after(100, self._team_start)
        except Exception as e:
            import traceback
            print('SEITEN-FEHLER in %r: %s' % (seite, e), flush=True)
            traceback.print_exc()
            if seite != 'start' and not getattr(self, '_seiten_notfall', False):
                self._seiten_notfall = True
                try:
                    self.c.delete('all')
                    self.seite = 'start'
                    self.seite_start()
                except Exception:
                    # Auch die Startseite scheitert: dann eine sichtbare Meldung
                    # malen, damit nie eine leere (weisse) Flaeche stehen bleibt.
                    try:
                        self._seite_notfall(seite, e)
                    except Exception:
                        pass
                self._seiten_notfall = False

    def kopf(self, titel):
        self.knopf(6, 6, 78, 40, '< zurück', lambda: self.zeige('menue' if self.seite != 'menue' else 'start'), px=11)
        self.text(96, 26, titel, 17, anker='w')
        self.c.create_line(0, 52, 320, 52, fill=self.farben()['linie'])

    # --- Startbildschirm ---------------------------------------------------
    def _wand(self, bis=470):
        """Gestrichene Wand als Hintergrund fuer Unterseiten — gleicher Stil wie das Zimmer."""
        nacht = self.s['nacht']
        wand = '#0a0f14' if nacht else '#eef3f8'
        streifen = '#0d141b' if nacht else '#e5ecf3'
        self.c.create_rectangle(0, 54, 320, bis, outline='', fill=wand, tags='wand')
        for y in range(56, bis, 7):
            self.c.create_line(0, y, 320, y, fill=streifen, tags='wand')

    # --- Arsenal: die Werkstatt hinter dem Avatar --------------------------
    def _zeichne_zimmer(self):
        """Wand, Boden, Haengelampe und zwei Regalbretter.

        Folgt dem Sonne/Mond-Schalter: tagsueber hell, nachts dunkel mit
        Lampenschein. Auf dunklem Grund leuchten die freigeschalteten Icons."""
        nacht = self.s['nacht']
        wand = '#0a0f14' if nacht else '#eef3f8'
        streifen = '#0d141b' if nacht else '#e5ecf3'
        boden = '#101820' if nacht else '#d3dde8'
        holz = '#3b2a1c' if nacht else '#5d3f28'
        holz_hell = '#573f2a' if nacht else '#8a6440'
        self.c.create_rectangle(0, 59, 320, 344, outline='', fill=wand, tags='zimmer')
        for y in range(62, 342, 7):                       # feine Tapetenlinien
            self.c.create_line(0, y, 320, y, fill=streifen, tags='zimmer')
        # Haengelampe
        self.c.create_line(160, 59, 160, 70, fill=holz, tags='zimmer')
        self.c.create_polygon(147, 70, 173, 70, 166, 80, 154, 80,
                              outline='', fill='#39434f' if nacht else '#6b7684', tags='zimmer')
        if nacht:
            for r in (26, 20, 14):
                self.c.create_oval(160 - r, 82 - r // 2, 160 + r, 82 + r,
                                   outline='#3a3320', tags='zimmer')
        # zwei Regalbretter mit Schatten und Konsolen
        for y in (126, 318):
            self.c.create_rectangle(2, y + 8, 318, y + 10, outline='',
                                     fill='#05080b' if nacht else '#000000', tags='zimmer')
            self.c.create_rectangle(2, y, 318, y + 8, outline='', fill=holz, tags='zimmer')
            self.c.create_rectangle(2, y, 318, y + 2, outline='', fill=holz_hell, tags='zimmer')
            for kx in (14, 298):
                self.c.create_rectangle(kx, y + 10, kx + 8, y + 17, outline='', fill=holz, tags='zimmer')
        self.c.create_rectangle(0, 336, 320, 344, outline='', fill=boden, tags='zimmer')

    def _icon(self, name, px=28):
        """Icon laden: erst die vorgerenderten Theme-Fassungen (icons_tk), dann
        das farbige 40er, zuletzt das 160er mit ganzzahligem Teiler."""
        theme = 'cyberdeck' if self.s['nacht'] else 'studio'
        schluessel = (name, px, theme)
        if schluessel in self.icon_cache:
            return self.icon_cache[schluessel]
        for pfad in (os.path.join(TK_ICON_DIR, theme, str(px), '%s.png' % name),
                      os.path.join(TK_ICON_DIR, theme, '28', '%s.png' % name),
                      os.path.join(ICON_DIR, '28', '%s.png' % name),
                      os.path.join(ICON_DIR, '%s.png' % name),
                      os.path.join(ICON_DIR, '160', '%s.png' % name)):
            if not os.path.exists(pfad):
                continue
            try:
                bild = tk.PhotoImage(file=pfad)
                if px and bild.width() > px:
                    faktor = max(1, bild.width() // px)
                    if faktor > 1:
                        bild = bild.subsample(faktor)
                self.icon_cache[schluessel] = bild
                return bild
            except Exception:
                continue
        # 3) Rueckfall: Pixelmatrix — fuer Symbole ohne Bilddatei
        try:
            bild = self._icon_pixel(name, px, not name.endswith('_grau'))
            if bild is not None:
                self.icon_cache[schluessel] = bild
                return bild
        except Exception:
            pass
        return None

    def _icon_pixel(self, name, px=28, aktiv=True):
        """Icon ohne PNG: aus der Pixelmatrix zeichnen. Traegt neue Symbole,
        ohne dass jemand Bilddateien backen muss."""
        try:
            from pixelicons import raster
        except Exception:
            return None
        t = thema(self.s['nacht'])
        nacht = self.s['nacht']
        basis = 'herz' if str(name).startswith('herz') else str(name).replace('_grau', '')
        if basis == 'herz' and 'puls' in str(name):
            farbe = '#ff9aa5' if nacht else '#ff7a86'
            umriss = '#3a1016' if nacht else '#b23a48'
            hell = '#ffffff'
            dunkel = '#ff6b78' if nacht else '#e0525f'
        elif basis == 'herz':
            farbe = '#ff4d5e' if nacht else '#e63946'
            umriss = '#12161c' if nacht else '#7d1b25'
            hell = '#ffb3bb'
            dunkel = '#c22a3a' if nacht else '#a82330'
        elif aktiv:
            farbe = t['text']
            umriss = '#05080b' if nacht else '#4a5665'
            hell = '#ffffff' if not nacht else '#cfd8e2'
            dunkel = t['panel2']
        else:
            farbe = '#39434f' if nacht else '#8e9cab'
            umriss = '#05080b' if nacht else '#5c6878'
            hell = '#6d7885'
            dunkel = '#2a333d' if nacht else '#b8c4d1'
        farben = {'o': umriss, 'c': farbe, 's': farbe, 'h': hell,
                  'w': '#ffffff' if not nacht else '#cfd8e2', 'd': dunkel}
        k = 1
        while (16 * k) % px:
            k += 1
        gross = 16 * k
        bild = tk.PhotoImage(width=gross, height=gross)
        for y, zeile in enumerate(raster(basis)):
            for x, ch in enumerate(zeile):
                col = farben.get(ch)
                if col:
                    bild.put(col, to=(x * k, y * k, x * k + k, y * k + k))
        faktor = max(1, gross // px)
        if faktor > 1:
            bild = bild.subsample(faktor)
        return bild

    def _karte(self, x, y, w, h, fill=None, outline=None, r=None, width=1, tags=None):
        """Abgerundete Karte. Tk kann keine runden Rechtecke — ein geglaettetes
        Polygon mit doppelten Eckpunkten liefert saubere Ecken in einem Item."""
        t = thema(self.s['nacht'])
        r = t['radius'] if r is None else r
        fill = t['panel'] if fill is None else fill
        outline = t['border'] if outline is None else outline
        r = max(0.0, min(float(r), w / 2.0, h / 2.0))
        p = [x + r, y, x + w - r, y, x + w, y, x + w, y + r,
             x + w, y + h - r, x + w, y + h, x + w - r, y + h,
             x + r, y + h, x, y + h, x, y + h - r, x, y + r, x, y]
        kw = dict(smooth=True, splinesteps=14)
        if tags:
            kw['tags'] = tags
        kw['fill'] = fill if fill else ''
        kw['outline'] = outline if outline else ''
        if outline:
            kw['width'] = width
        return self.c.create_polygon(*p, **kw)

    def _balken(self, x, y, w, h, wert, farbe, hintergrund=None, tags=None):
        """Runder Fortschrittsbalken. Rueckgabe: (Hintergrund, Fuellung)."""
        t = thema(self.s['nacht'])
        hg = self._karte(x, y, w, h, fill=hintergrund or t['panel2'],
                         outline=hintergrund or t['panel2'], r=h / 2.0, tags=tags)
        wert = max(0.0, min(100.0, float(wert)))
        breite = max(h, w * wert / 100.0)
        fuellung = self._karte(x, y, breite, h, fill=farbe, outline=farbe,
                               r=h / 2.0, tags=tags)
        return hg, fuellung

    def _sans(self, x, y, t, px=11, farbe=None, anker='nw', tags=None, fett=True,
               width=None, justify='left'):
        kw = {}
        if tags is not None:
            kw['tags'] = tags
        if width:
            kw['width'] = width
            kw['justify'] = justify
        return self.c.create_text(x, y, text=t, anchor=anker,
                                  fill=farbe or self.farben()['ink'],
                                  font=('DejaVu Sans', -px, 'bold' if fett else 'normal'), **kw)

    def _arsenal_bild(self, name, farbe, aktiv):
        """Icon als PhotoImage. Erst das PNG-Asset aus icons/, sonst die alte
        16x16-Pixel-Art als Rueckfall — so kann ein fehlendes Icon nichts kaputt machen."""
        schluessel = (name, aktiv, self.s['nacht'])
        if schluessel in self.arsenal_bilder:
            return self.arsenal_bilder[schluessel]
        # 1) PNG-Asset (40x40, mit Alpha). Gesperrte Icons als graue Silhouette.
        for dateiname in ('%s%s.png' % (name, '' if aktiv else '_grau'), '%s.png' % name):
            pfad = os.path.join(ICON_DIR, dateiname)
            if os.path.exists(pfad):
                try:
                    bild = tk.PhotoImage(file=pfad)
                    self.arsenal_bilder[schluessel] = bild
                    return bild
                except Exception:
                    continue
        # 2) Rueckfall: Pixel-Art
        try:
            from pixelicons import raster
        except Exception:
            return None
        nacht = self.s['nacht']
        if aktiv:
            dunkel = '#000000'
            umriss = '#05080b' if nacht else '#4a5665'
        else:
            farbe = '#39434f' if nacht else '#8e9cab'
            dunkel = '#2a333d' if nacht else '#b8c4d1'
            umriss = '#05080b' if nacht else '#5c6878'
        farben = {'o': umriss, 'c': farbe, 's': farbe,
                  'h': '#ffffff', 'w': '#f2f7fc' if not nacht else '#cfd8e2', 'd': dunkel}
        bild = tk.PhotoImage(width=32, height=32)
        for y, zeile in enumerate(raster(name)):
            for x, ch in enumerate(zeile):
                col = farben.get(ch)
                if col:
                    bild.put(col, to=(x * 2, y * 2, x * 2 + 2, y * 2 + 2))
        self.arsenal_bilder[schluessel] = bild
        return bild

    def _zeichne_arsenal(self, stand=None):
        """Ein Pixel-Icon pro Werkzeug auf den Regalbrettern."""
        if stand is None:
            try:
                import arsenal
                stand = arsenal.stand()
            except Exception:
                return
        self.arsenal = stand
        nacht = self.s['nacht']
        f = self.farben()
        icons = stand.get('icons') or []
        plaetze = [(20 + 40 * i, 126) for i in range(8)] + \
                  [(24 + 34 * i, 318) for i in range(9)]
        self.arsenal_plaetze = []
        for i, (ic, (x, y)) in enumerate(zip(icons, plaetze)):
            bild = self._arsenal_bild(ic['name'], ic['farbe'], ic['aktiv'])
            if bild is None:
                continue
            tag = 'ars_' + ic['name']
            # Schatten auf dem Brett
            self.c.create_oval(x - 16, y + 1, x + 16, y + 6, outline='',
                               fill='#241a11' if nacht else '#3a2617', tags='arsenal')
            # anchor='s': das Icon STEHT auf dem Brett (sonst haengt es mittendrin)
            self.c.create_image(x, y, image=bild, anchor='s', tags=('arsenal', tag))
            # Trefferzone merken: der Klick-Handler prueft selbst
            # (Tk-Item-Bindings sind auf dem Touchscreen unzuverlaessig)
            self.arsenal_plaetze.append((ic['name'], ic['erfolge'], ic['tools'], x, y))
            if ic.get('glanz', 0) >= 3:
                self.c.create_rectangle(x + 16, y - 42, x + 19, y - 39, outline='',
                                       fill='#ffffff', tags=('arsenal', tag))
        # Statusband: Erinnerungen, Fakten, Skills, To-dos, Wecker, Heartbeat
        self._zeichne_status(stand)
        self._zeichne_buecher(stand)
        try:
            self.c.tag_lower('arsenal', 'avatar')
        except Exception:
            pass

    def _stopp_knopf(self, an):
        """Roter STOPP-Streifen am unteren Rand — nur sichtbar, solange der Agent arbeitet."""
        self.stopp_sichtbar = an
        try:
            self.c.delete('stopp')
        except Exception:
            pass
        if not an:
            return
        t = thema(self.s['nacht'])
        self._karte(12, 448, 296, 28, fill=t['danger'], outline=t['danger'], width=1,
                    tags='stopp', r=14)
        self._sans(160, 462, '\u25a0  STOPP', 11, '#ffffff', 'center', tags='stopp')

    def _herz_takt(self, gen, phase=0):
        """Das Herz schlaegt: zwei Fassungen im Wechsel, solange die Seite steht."""
        if gen != getattr(self, 'herz_gen', 0):
            return
        item = getattr(self, 'herz_item', None)
        if not item:
            return
        try:
            if not self.c.type(item):
                return
            bild = self._icon('herz_puls' if phase else 'herz', 28)
            if bild is not None:
                self.c.itemconfigure(item, image=bild)
        except Exception:
            return
        self.root.after(750, lambda: self._herz_takt(gen, 1 - phase))

    def _herzschlag_zeigen(self):
        """Antippen des Herzens: lebt er, und seit wann?"""
        try:
            import arsenal
            sek = arsenal._herzschlag()
        except Exception as e:
            return self._hinweis('Herzschlag nicht lesbar: %s' % str(e)[:30])
        if sek < 0:
            return self._hinweis('Kein Lebenszeichen gefunden')
        if sek < 5:
            return self._hinweis('Herzschlag: gerade eben · lebt')
        if sek < 90:
            return self._hinweis('Herzschlag: vor %.0f Sekunden' % sek)
        if sek < 5400:
            return self._hinweis('Herzschlag: seit %.0f Minuten still' % (sek / 60))
        return self._hinweis('Herzschlag: seit %.1f Stunden still' % (sek / 3600))

    def _stufe_wechsel(self):
        """Denkstufe weiterschalten: niedrig -> mittel -> hoch -> max."""
        try:
            import stufe
            neu = stufe.wechseln() if hasattr(stufe, 'wechseln') else stufe.weiter()
            self.zeige('menue')
            self._hinweis('Denkstufe: %s' % neu.upper())
        except Exception as e:
            self._hinweis('Denkstufe nicht umstellbar: %s' % e)

    def _stopp_gedrueckt(self):
        try:
            import json as _json
            pfad = os.path.expanduser('~/.config/pipix/abort.json')
            with open(pfad + '.neu', 'w') as f:
                _json.dump({'ts': time.time()}, f)
            os.replace(pfad + '.neu', pfad)
            self.spiele('surprised')
            self._hinweis('Abbruch angefordert')
            return True
        except Exception:
            return False

    def _canvas_klick(self, event):
        """Ein Handler fuer alles: Kopfzeile, Arsenal-Icons, sonst Avatar streicheln.

        Bewusst ohne Tk-Item-Bindings: die feuern auf diesem Touchscreen unzuverlaessig."""
        # Nur auf dem Startbild: die Bindung haengt am Canvas und bliebe sonst auch unter
        # den Knoepfen im Maschinenraum aktiv (Tipp in die Mitte startete die Aufnahme).
        if self.seite != 'start':
            return
        # Kopfzeile (Telegram, Modelle, Mikrofon, Hell/Dunkel)
        for name, (bx, bw) in getattr(self, 'kopf_knoepfe', {}).items():
            if bx <= event.x <= bx + bw and 3 <= event.y <= 51:
                if name == 'tg':
                    self._tg_toggle()
                elif name == 'modelle':
                    self.zeige('modelle')
                elif name == 'mikro':
                    self._voice_toggle()
                elif name == 'thema':
                    self.nacht()
                return
        # Statusband antippen = Live-Monitor
        if 8 <= event.x <= 312 and 44 <= event.y <= 76:
            self.zeige('terminal')
            return
        # STOPP hat Vorrang, solange er sichtbar ist
        if getattr(self, 'stopp_sichtbar', False) and 12 <= event.x <= 308 and 448 <= event.y <= 476:
            self._stopp_gedrueckt()
            return
        # Unterer Block = Maschinenraum
        if 8 <= event.x <= 312 and 352 <= event.y <= 480:
            self.zeige('menue')
            return
        for (name, erfolge, tools, x, y) in getattr(self, 'arsenal_plaetze', []):
            if abs(event.x - x) <= 18 and abs(event.y - y) <= 16:
                if name == 'herz':
                    self._herzschlag_zeigen()
                    return
                self._arsenal_hinweis(name, erfolge, tools)
                return
        # Kopf antippen = nur Reaktion. Aufgenommen wird ueber den Knopf am Echo oder im Maschinenraum.
        if 10 <= event.x <= 310 and 66 <= event.y <= 338:
            self.spiele(random.choice(['happy', 'wink']))

    def _zeichne_status(self, stand=None):
        """Statusband oben im Zimmer: was der Agent weiss und ob er lebt.

        Zellen: Herzschlag · SCHARF/STUMM · ER · FA · SK · TO · WK
        Der Punkt pulsiert im Takt; Farbe nach Alter des letzten Lebenszeichens."""
        if stand is None:
            try:
                import arsenal
                stand = arsenal.stand()
            except Exception:
                return
        f = self.farben()
        self.c.create_rectangle(4, 60, 316, 78, outline=f['linie'],
                               fill=f['kachel'], tags='arsenal')
        # Heartbeat-Punkt (wird im Takt aktualisiert)
        self.status_herz = self.c.create_oval(10, 65, 18, 73, outline='',
                                             fill='#3fd07a', tags='arsenal')
        self.status_herz_text = self.text(21, 69, '', 8, f['soft'], 'w', tags='arsenal')
        self.status_scharf = self.text(46, 69, '', 8, f['soft'], 'w', tags='arsenal')
        # Zaehler rechtsbuendig
        zellen = [('ER', stand.get('erinnerungen', 0), '#3fd07a'),
                  ('FA', stand.get('fakten', 0), '#4fa3ff'),
                  ('SK', stand.get('skills', 0), '#b48cff'),
                  ('TO', stand.get('aufgaben', 0), '#ffc94d'),
                  ('WK', stand.get('wecker', 0), '#ff9a4d')]
        x = 312
        self.status_x = {}
        for kuerzel, wert, farbe in reversed(zellen):
            txt = str(wert)
            self.text(x, 69, txt, 8, farbe, 'e', tags='arsenal')
            self.status_x[kuerzel] = x
            x -= 5 * len(txt) + 3
            self.text(x, 69, kuerzel, 8, f['soft'], 'e', tags='arsenal')
            x -= 17
            if kuerzel != 'ER':
                self.text(x + 3, 69, '·', 8, f['linie'], 'e', tags='arsenal')
                x -= 5
        # Zuwachs sichtbar machen: "+1" blinkt kurz auf, wenn ein Zaehler steigt
        alt_werte = getattr(self, 'status_werte', None)
        self.status_werte = {k: v for k, v, _ in zellen}
        if alt_werte:
            for kuerzel, wert, farbe in zellen:
                zuwachs = wert - alt_werte.get(kuerzel, wert)
                if zuwachs > 0 and kuerzel in self.status_x:
                    tag = 'zuwachs_' + kuerzel
                    self.c.delete(tag)
                    self.c.create_text(self.status_x[kuerzel], 86, text='+%d' % zuwachs,
                                       fill=farbe, anchor='center',
                                       font=('DejaVu Sans Mono', -8, 'bold'),
                                       tags=(tag, 'arsenal'))
                    self.root.after(9000, lambda t=tag: self.c.delete(t))
        self._status_takt(stand.get('herz', -1))

    def _status_takt(self, alter=None):
        """Nur den Herzschlag aktualisieren — zwei Canvas-Operationen."""
        if getattr(self, 'status_herz', None) is None:
            return
        t = thema(self.s['nacht'])
        if alter is None:
            try:
                import arsenal
                alter = arsenal._herzschlag()
            except Exception:
                alter = -1.0
        if alter < 0:
            farbe, text, scharf = t['muted'], '', 'STUMM'
        elif alter < 90:
            farbe, text, scharf = '#3FD07A', '%ds' % int(alter), 'SCHARF'
        elif alter < 300:
            farbe, text, scharf = t['warm'], '%dm' % int(alter // 60), 'SCHARF'
        else:
            farbe, text, scharf = t['danger'], '%dm' % int(alter // 60), 'STUMM'
        try:
            self.c.itemconfigure(self.status_herz, fill=farbe)
            self.c.itemconfigure(self.status_herz_text, text=text)
            self.c.itemconfigure(self.status_scharf, text=scharf,
                                 fill=t['accent'] if scharf == 'SCHARF' else t['muted'])
        except Exception:
            pass
    def _hinweis(self, text):
        """Kurze Einblendung am unteren Rand, verschwindet nach drei Sekunden."""
        try:
            self.c.delete('arsinfo')
        except Exception:
            pass
        f = self.farben()
        if len(text) > 46:
            text = text[:45] + '\u2026'
        # In die freie Luecke ueber der TOOLS-Reihe — dort verdeckt sie nichts
        self.c.create_rectangle(10, 292, 310, 308, outline=f['linie'], fill=f['kachel'],
                                tags='arsinfo')
        self.c.create_text(160, 300, text=text, fill=f['ink'], anchor='center',
                           font=('DejaVu Sans Mono', -8, 'bold'), tags='arsinfo')
        self.root.after(3000, lambda: self.c.delete('arsinfo'))

    def _arsenal_hinweis(self, name, erfolge, tools):
        """Antippen eines Icons zeigt, wofuer es steht."""
        text = '%s \u00b7 %dx benutzt%s' % (
            name, erfolge, '  (' + ', '.join(tools) + ')' if len(tools) > 1 else '')
        self._hinweis(text)
    def _arsenal_aktualisieren(self):
        """Nur neu aufbauen, wenn sich der Arsenal-Zustand wirklich geaendert hat."""
        try:
            import arsenal
            neu = arsenal.stand()
        except Exception:
            return
        if getattr(self, 'arsenal', None) and neu.get('hash') == self.arsenal.get('hash'):
            return
        self.arsenal = neu
        if getattr(self, 'seite', '') == 'start':
            self.zeige('start')
    def _kopf_knoepfe(self):
        """Kopfzeile: Telegram (x=4), Modelle (56), Mikrofon (108), Hell/Dunkel (264)."""
        t = thema(self.s['nacht'])
        self.kopf_knoepfe = {}
        for name, x, w, ziel in (('tg', 4, 48, self._tg_toggle),
                                 ('modelle', 56, 48, lambda: self.zeige('modelle')),
                                 ('mikro', 108, 48, self._voice_toggle)):
            self._karte(x, 3, w, 48, fill=t['panel'], outline=t['border'], width=1,
                        tags=('kopf_' + name,))
            self.kopf_knoepfe[name] = (x, w)
        self._karte(264, 3, 52, 48, fill=t['panel'], outline=t['border'], width=1,
                    tags='kopf_thema')
        self.kopf_knoepfe['thema'] = (264, 52)
        self._kopf_update()

    def _kopf_update(self):
        """Kopf-Icons passend zu Zustand und Theme neu zeichnen.
        Seit die Knoepfe im Maschinenraum liegen, gibt es hier meist nichts zu tun."""
        if not getattr(self, 'kopf_knoepfe', None):
            return
        try:
            self.c.delete('kopf_icon')
        except Exception:
            pass
        t = thema(self.s['nacht'])
        aufnahme = self._aufnahme_status() is not None
        tg_an = telegram_modus()
        for schluessel, icon in (('modelle', 'modelle'),
                                 ('mikro', 'mikro_rec' if aufnahme else 'mikro'),
                                 ('thema', 'sonne' if self.s['nacht'] else 'mond')):
            x, w = self.kopf_knoepfe[schluessel]
            bild = self._icon(icon, 28)
            if bild is not None:
                setattr(self, 'kopf_bild_' + schluessel, bild)
                self.c.create_image(x + w / 2, 27, image=bild,
                                    tags=('kopf_icon', 'kopf_i_' + schluessel,
                                          'kopf_' + schluessel))
        if aufnahme:
            x, w = self.kopf_knoepfe['mikro']
            self._karte(x, 3, 48, 48, fill='', outline=t['danger'], width=2, tags='kopf_icon')
        x, w = self.kopf_knoepfe['tg']
        if tg_an:
            bild = self._icon('tg', 28)
            if bild is not None:
                self.kopf_bild_tg = bild
                self.c.create_image(x + w / 2, 27, image=bild, tags=('kopf_icon',))
        else:
            self.c.create_line(x + 15, 17, x + 33, 35, fill=t['muted'], width=2,
                               tags=('kopf_icon', 'kopf_tg'))
            self.c.create_line(x + 33, 17, x + 15, 35, fill=t['muted'], width=2,
                               tags=('kopf_icon', 'kopf_tg'))

    def _kachel(self, seite, pos, icon, label, aktion=None):
        """Maschinenraum-Kachel im 56-px-Raster. Ohne aktion = reine Statusflaeche."""
        t = thema(self.s['nacht'])
        spalte, zeile = pos % 2, pos // 2
        x = 8 + spalte * 156
        y = 91 + zeile * 64
        w, h = 148, 56
        tag = 'mk_%d_%d' % (seite, pos)
        if aktion:
            self._karte(x, y, w, h, fill=t['panel'], outline=t['accent'], width=2, tags=tag)
        else:
            self._karte(x, y, w, h, fill=t['panel2'], outline=t['border'], width=1, tags=tag)
        bild = self._icon(icon, 28) if icon else None
        if bild is not None:
            self.c.create_image(x + 28, y + h / 2, image=bild, tags=tag)
        farbe = t['text'] if aktion else t['muted']
        if not label:
            # reine Statusflaeche: kein Callback, kein Text
            return
        if len(label) > 13 and ' ' in label:
            a, b = label.split(' ', 1)
            self._sans(x + 50, y + h / 2 - 9, a, 10, farbe, 'nw', tags=tag)
            self._sans(x + 50, y + h / 2 + 3, b, 10, farbe, 'nw', tags=tag)
        else:
            self._sans(x + 50, y + h / 2, label, 11, farbe, 'w', tags=tag)
        if aktion:
            self.c.tag_bind(tag, '<ButtonRelease-1>', lambda e: self.root.after(10, aktion))

    def _stand_holen(self):
        try:
            import arsenal
            self.arsenal = arsenal.stand()
        except Exception:
            self.arsenal = {}
        return self.arsenal

    def _band(self, stand):
        """Statusband direkt unter der Kopfzeile."""
        t = thema(self.s['nacht'])
        self._karte(8, 36, 304, 28, fill=t['panel'], outline=t['border'], width=1, tags='band')
        self._sans(18, 50, 'PIpix', 11, t['text'], 'w', tags='band')
        self.status_herz = self.c.create_oval(56, 46, 64, 54, outline='', fill=t['accent'],
                                             tags='band')
        self.status_herz_text = self._sans(66, 50, '', 8, t['muted'], 'w', tags='band')
        self.status_scharf = self._sans(96, 50, '', 9, t['accent'], 'w', tags='band')
        x = 304
        for kuerzel, wert, farbe in (('SK', stand.get('skills', 0), t['sub']),
                                     ('FA', stand.get('fakten', 0), t['sub']),
                                     ('ER', stand.get('erinnerungen', 0), t['accent'])):
            txt = str(wert)
            self._sans(x, 50, txt, 9, farbe, 'e', tags='band')
            x -= 6 * len(txt) + 4
            self._sans(x, 50, kuerzel, 8, t['muted'], 'e', tags='band')
            x -= 20
            if kuerzel != 'ER':
                self._sans(x + 3, 50, '.', 9, t['muted'], 'e', tags='band')
                x -= 6
        self._status_takt(stand.get('herz', -1))
    def _arsenal_reihe(self, stand):
        """Zwei Reihen mit je acht Icons: farbig = freigeschaltet, grau = noch nicht."""
        t = thema(self.s['nacht'])
        icons = stand.get('icons') or []
        self.arsenal_plaetze = []
        for reihe, (y, links, rechts) in enumerate(((86, 'ARSENAL', 'F\u00c4HIGKEITEN'),
                                                    (330, 'TOOLS', 'VERF\u00dcGBAR'))):
            teil = icons[reihe * 8:(reihe + 1) * 8] if reihe == 0 else icons[8:]
            self._sans(8, y - 17, links, 8, t['muted'], 'w', tags='arsenal')
            self._sans(312, y - 17, rechts, 8, t['muted'], 'e', tags='arsenal')
            # Die TOOLS-Reihe hat neun Plaetze (das Herz kam dazu) — etwas enger
            enger = len(teil) > 8
            for i, ic in enumerate(teil):
                x = 24 + 34 * i if enger else 20 + 40 * i
                name = ic['name'] if ic.get('aktiv') else ic['name'] + '_grau'
                bild = self._icon(name, 28)
                if bild is not None:
                    item = self.c.create_image(x, y, image=bild,
                                               tags=('arsenal', 'ars_' + ic['name']))
                    if ic['name'] == 'herz':
                        self.herz_item = item
                        self.herz_gen = getattr(self, 'herz_gen', 0) + 1
                        self.root.after(750, lambda g=self.herz_gen: self._herz_takt(g, 0))
                self.arsenal_plaetze.append((ic['name'], ic['erfolge'], ic['tools'], x, y))
            self.c.create_line(6, y + 17, 314, y + 17, fill=t['border'], tags='arsenal')
    def _system_werte(self):
        """Echte Messwerte des Pi: Temperatur, RAM, CPU-Last, Platte, WLAN."""
        w = dict(temp=0.0, ram=0.0, cpu=0.0, disk=0.0, wlan=0)
        try:
            w['temp'] = int(open('/sys/class/thermal/thermal_zone0/temp').read().strip()) / 1000.0
        except Exception:
            pass
        try:
            m = dict(z.split(':', 1) for z in open('/proc/meminfo'))
            total = int(m['MemTotal'].split()[0])
            frei = int(m['MemAvailable'].split()[0])
            w['ram'] = 100.0 * (1.0 - frei / max(1, total))
        except Exception:
            pass
        try:
            last = os.getloadavg()[0]
            kerne = os.cpu_count() or 1
            w['cpu'] = min(100.0, 100.0 * last / kerne)
        except Exception:
            pass
        try:
            import shutil
            d = shutil.disk_usage('/')
            w['disk'] = 100.0 * d.used / max(1, d.total)
        except Exception:
            pass
        try:
            w['wlan'] = int(self.netz[1])
        except Exception:
            pass
        return w

    def _temp_farbe(self, temp):
        t = thema(self.s['nacht'])
        if temp >= 78:
            return t['danger']
        if temp >= 68:
            return t['warm']
        return '#3FD07A'

    def _fussbereich(self):
        """Unterer Block: Level, XP und vier Messreihen — so hoch wie der Inhalt.

        Der ganze Block ist der Maschinenraum-Knopf."""
        t = thema(self.s['nacht'])
        self._karte(8, 352, 304, 128, fill=t['panel'], outline=t['border'], width=1, tags='mk_auf')
        self.levelzeile = self._sans(20, 366, 'LV 00', 10, t['accent'], 'w', tags='fuss')
        self.xpzeile = self._sans(300, 366, '', 8, t['muted'], 'e', tags='fuss')
        self.balken = {}
        reihen = (('TEMP', 18, 400, t['danger']), ('RAM', 166, 400, t['accent']),
                  ('CPU', 18, 420, t['sub']), ('DSK', 166, 420, t['warm']))
        for name, x, y, farbe in reihen:
            self._sans(x, y + 4, name, 7, farbe, 'w', tags='fuss')
            self._balken(x + 36, y, 72, 7, 0, farbe, tags='fuss')
            zahl = self._sans(x + 138, y + 3, '', 8, t['muted'], 'e', tags='fuss')
            self.balken[name] = dict(x=x + 36, y=y, w=72, h=7, farbe=farbe, zahl=zahl,
                                     tag='bar_' + name)
        self.modelzeile = self._sans(20, 442, '', 8, t['sub'], 'w', tags='fuss')
        self.tg = self._sans(300, 442, '', 8, t['muted'], 'e', tags='fuss')
        self.netzzeile = self._sans(20, 462, '', 7, t['muted'], 'w', tags='fuss')
        self.dauerzeile = self._sans(200, 462, '', 7, t['muted'], 'center', tags='fuss')
        self.startzeile = self._sans(300, 462, '', 7, t['muted'], 'e', tags='fuss')

    def seite_start(self):
        t = thema(self.s['nacht'])
        # Ein Handler fuer alle Tipps dieser Seite (Tk-Item-Bindings sind hier unzuverlaessig)
        self.c.bind('<ButtonRelease-1>', self._canvas_klick)
        # Kopfzeile: nur Datum und Uhrzeit — die Knoepfe sind in den Maschinenraum gewandert
        self.kopf_knoepfe = {}
        # Kopfzeile: Uhrzeit links, Datum rechts — Knoepfe sind im Maschinenraum
        self.kopf_knoepfe = {}
        self.uhr = self._sans(12, 18, '', 24, t['text'], 'w')
        self.datum = self._sans(308, 18, '', 9, t['muted'], 'e')
        _sn = ort.spitzname()
        if _sn:
            self._sans(178, 18, _sn, 11, t['accent'], 'center')
        # Kettenglied neben der Uhr: gruen = Partner-Pi erreichbar, grau = gekoppelt aber nicht erreichbar
        self.link_a = self.c.create_oval(94, 11, 110, 25, outline=t['muted'], width=2, state='hidden', tags='link')
        self.link_b = self.c.create_oval(103, 11, 119, 25, outline=t['muted'], width=2, state='hidden', tags='link')
        # Netzwerkstecker daneben: sichtbar, solange die beiden ueber das Kabel reden
        g = '#2f8f57'
        self.stecker = [
            self.c.create_rectangle(126, 13, 142, 23, outline=g, width=2, state='hidden', tags='link'),
            self.c.create_rectangle(131, 23, 137, 26, outline=g, fill=g, state='hidden', tags='link'),
            self.c.create_line(134, 13, 134, 8, fill=g, width=2, state='hidden', tags='link')]
        self.stecker += [self.c.create_line(x, 14, x, 18, fill=g, width=1, state='hidden', tags='link')
                         for x in (130, 134, 138)]
        self._link_start()
        # Echo Dot hinter dem Namen: gruen = verbunden, grau = eingerichtet aber nicht erreichbar
        self.echo_zeichen = [
            self.c.create_oval(207, 10, 225, 26, outline=t['muted'], width=2, state='hidden', tags='link'),
            self.c.create_oval(213, 15, 219, 21, outline=t['muted'], width=2, state='hidden', tags='link')]
        stand = self._stand_holen()
        self._band(stand)
        self._arsenal_reihe(stand)
        # Buehne fuer den Avatar
        self.c.create_oval(160 - 94, 212 - 92, 160 + 94, 212 + 92,
                           outline=t['border'], width=1, tags='buehne')
        self.avatar = self.c.create_image(160, 202, tags='avatar')
        # Sprechblase ueber dem Kopf (von werte() gesteuert)
        self.bubble_bg = self._karte(24, 140, 272, 36, fill=t['panel'], outline=t['border'],
                                     tags='bubble')
        self.bubble_tail = self.c.create_polygon(150, 176, 170, 176, 160, 186,
                                                fill=t['panel'], outline=t['border'],
                                                width=1, tags='bubble', state='hidden')
        self.bubble_text = self._sans(160, 158, '', 9, t['text'], 'center', tags='bubble')
        for item in (self.bubble_bg, self.bubble_tail, self.bubble_text):
            self.c.itemconfigure(item, state='hidden')
        self._fussbereich()
        self.werte()
        self.male_avatar()
    def nacht(self):
        """Wechselt zwischen cyberdeck (dunkel) und studio (hell).
        Bildschirm und Unterseite bleiben erhalten."""
        self.s['nacht'] = not self.s['nacht']
        speichere(self.s)
        # Ansagen, damit der Wechsel nicht wie ein Fehler aussieht
        self.root.after(120, lambda: self._hinweis(
            'Nachtmodus' if self.s['nacht'] else 'Tagmodus (hell) — Tippe oben rechts'))
        for cache in ('bilder', 'arsenal_bilder', 'icon_cache'):
            try:
                getattr(self, cache).clear()
            except Exception:
                pass
        self.zeige(getattr(self, 'seite', 'start'))
    def bild(self, n):
        if n not in self.bilder:
            img = tk.PhotoImage(width=60, height=54)
            daten = self.frames[n]
            # Markenzeichen: derselbe Violett-Rosa-Verlauf wie in der CLI. Die Stufen richten sich
            # nach der Figur im ersten Ruhebild, damit sie bei Animationen nicht wandern.
            ruhe = self.frames[self.anims['idle']['frames'][0]]
            reihen = [p // 60 for p, v in enumerate(ruhe) if v != '0']
            oben, hoehe = min(reihen), max(reihen) - min(reihen) + 1
            verlauf = avatar_verlauf(self._avatar_farbton if getattr(self, '_avatar_vorschau', None) is None
                                     else (None if self._avatar_vorschau == -1 else self._avatar_vorschau))
            for p, v in enumerate(daten):
                if v != '0':
                    stufe_nr = max(0, min(len(verlauf) - 1,
                                          (p // 60 - oben) * len(verlauf) // hoehe))
                    img.put(AVATAR_GESICHT if v == '2' else verlauf[stufe_nr], (p % 60, p // 60))
            self.bilder[n] = img.zoom(AVATAR_ZOOM)
        return self.bilder[n]

    def male_avatar(self):
        a = self.anims[self.anim]
        self.c.itemconfigure(self.avatar, image=self.bild(a['frames'][self.pos % len(a['frames'])]))

    def spiele(self, name):
        if name in self.anims:
            a = self.anims[name]
            self.anim, self.pos = name, 0
            self.bis = time.time() + max(sum(a['ms']) / 1000, 1.5)

    def animiere(self):
        jetzt = time.time()
        if self.anim != 'idle' and jetzt > self.bis:
            self.anim, self.pos = 'idle', 0
        elif self.anim == 'idle' and jetzt > self.naechste_geste:
            self.naechste_geste = jetzt + random.uniform(20, 40)
            self.spiele('wink')
        a = self.anims[self.anim]
        if self.seite == 'start' and self.root.state() == 'normal':
            self.male_avatar()
        warte = a['ms'][self.pos % len(a['ms'])]
        self.pos += 1
        self.root.after(max(warte, 120), self.animiere)

    def takt(self):
        self.netz = wlan()
        # CPU-Last fuer System-Emotionen
        try:
            self.cpu = os.getloadavg()[0]
        except Exception:
            self.cpu = 0
        # Touch-Zeitpunkt aktualisieren
        self.last_touch_ts = lese_touch() or self.last_touch_ts
        # Mikro-Icon an den echten Aufnahmezustand anpassen
        try:
            if self.seite == 'start':
                self._mikro_icon_update()
        except Exception:
            pass
        # Avatar-Emotion aus State + Touch + System ableiten
        self.aktualisiere_emotion()
        if self.seite == 'start':
            self.werte()
            self._arsenal_aktualisieren()
            self._status_takt()
        self.root.after(3000, self.takt)

    def aktualisiere_emotion(self):
        """Leitet Avatar-Emotion aus Bot-State, Touch-Pause und System-Last ab."""
        jetzt = time.time()
        state = lese_state()
        busy = bool(state.get('busy'))
        bot_emotion = str(state.get('emotion') or '').strip()
        seit_touch = jetzt - self.last_touch_ts
        # Bot-Aktivitaet hat hoechste Prioritaet
        if busy and bot_emotion in self.anims:
            ziel = bot_emotion
        elif busy:
            ziel = 'serious'
        elif bot_emotion == 'sad' and 'sad' in self.anims:
            ziel = 'sad'
        elif bot_emotion == 'happy' and 'happy' in self.anims:
            ziel = 'happy'
        # Touch-Schlaf: erst sleepy, dann sleeping
        elif seit_touch >= SCHLAFEN_NACH and 'sleeping' in self.anims:
            ziel = 'sleeping'
        elif seit_touch >= SLEEPY_NACH and 'sleepy' in self.anims:
            ziel = 'sleepy'
        # System-Last
        elif self.cpu >= 4.0 and 'angry' in self.anims:
            ziel = 'angry'
        elif self.cpu >= 2.0 and 'serious' in self.anims:
            ziel = 'serious'
        else:
            return
        # Nur spielen, wenn neue Emotion und wir nicht schon was Ausgepraegtes spielen
        if ziel == 'sleeping':
            self.anim = 'sleeping'
            self.pos = 0
            self.letzte_emotion = ziel
        elif ziel != self.letzte_emotion and self.anim not in ('happy', 'surprised', 'love', 'crying', 'sleeping'):
            self.spiele(ziel)
            self.letzte_emotion = ziel

    def _modell_kurz(self, max_zeichen=21):
        """Modellname ohne Quant-/Datums-Suffix, gekuerzt fuer die Zeile."""
        name = 'glm-5.3-flash'
        try:
            with open(os.path.expanduser('~/.config/pipix/model.json')) as f:
                name = json.load(f).get('name', '').strip() or name
        except Exception:
            pass
        kurz = name.split(':')[0]
        if len(kurz) > max_zeichen:
            kurz = kurz[:max_zeichen - 1] + '\u2026'
        return kurz

    def _link_start(self):
        """Hintergrund: alle 20 s pruefen, ob der gekoppelte Partner-Pi antwortet (/hallo, unsigniert)."""
        if getattr(self, '_link_thread', False):
            return
        self._link_thread = True
        self._link = None            # None = kein Partner gekoppelt

        def lauf():
            import urllib.request
            while True:
                try:
                    liste = self._team_aufruf('/lokal/stand', timeout=3).get('partner_liste') or []
                    if not liste:
                        self._link, self._kabel = None, False
                    else:
                        ok = kabel = False
                        for pa in liste:
                            for host in (pa.get('kabel'), pa['host']):      # Kabel zuerst, sonst WLAN
                                if not host:
                                    continue
                                try:
                                    with urllib.request.urlopen('http://%s:8790/hallo' % host, timeout=2.5) as a:
                                        ok = ok or a.status == 200
                                        kabel = kabel or host == pa.get('kabel')
                                        break
                                except Exception:
                                    pass
                        self._link, self._kabel = ok, kabel
                except Exception:
                    self._link = None
                time.sleep(20)
        threading.Thread(target=lauf, daemon=True).start()

    def werte(self):
        jetzt = datetime.now()
        t = thema(self.s['nacht'])
        try:
            l = getattr(self, '_link', None)
            farbe = '#2f8f57' if l else t['muted']
            for it in (self.link_a, self.link_b):
                self.c.itemconfigure(it, state='hidden' if l is None else 'normal', outline=farbe)
            for it in self.stecker:
                self.c.itemconfigure(it, state='normal' if l and getattr(self, '_kabel', False) else 'hidden')
        except Exception:
            pass
        try:
            da = bool(lese_json('echo.json').get('host'))
            st = lese_json('echo_status.json') if da else {}
            an = bool(st.get('verbunden')) and time.time() - float(st.get('ts', 0)) < 30
            for it in self.echo_zeichen:
                self.c.itemconfigure(it, state='normal' if da else 'hidden', outline='#2f8f57' if an else t['muted'])
        except Exception:
            pass
        self.c.itemconfigure(self.uhr, text=jetzt.strftime('%H:%M'))
        self.c.itemconfigure(self.datum, text=jetzt.strftime('%d.%m.%Y'))
        level, rest, bedarf = level_aus(lese_json('xp.json').get('xp', 0))
        self.c.itemconfigure(self.levelzeile, text='LV %02d' % level)
        self.c.itemconfigure(self.xpzeile, text='%d / %d XP' % (rest, bedarf))
        online = time.time() - lese_json('online.json').get('zeit', 0) < 90
        state = lese_state()
        bot_online = online or (jetzt.timestamp() - state.get('ts', 0) < 90)
        self.c.itemconfigure(self.tg, text='\u25cf Telegram' if bot_online else '\u25cb Telegram',
                             fill='#2f8f57' if bot_online else t['muted'])
        # XP-Balken
        self.c.delete('bar_XP')
        self._balken(20, 378, 280, 6, 100.0 * rest / max(1, bedarf), t['accent'], tags='bar_XP')
        # Messreihen: Temperatur, RAM, CPU-Last, Platte
        mess = self._system_werte()
        for name, wert, text in (('TEMP', min(100.0, mess['temp'] * 100.0 / 85.0),
                                  '%.0f\u00b0C' % mess['temp']),
                                 ('RAM', mess['ram'], '%.0f%%' % mess['ram']),
                                 ('CPU', mess['cpu'], '%.0f%%' % mess['cpu']),
                                 ('DSK', mess['disk'], '%.0f%%' % mess['disk'])):
            geo = self.balken[name]
            farbe = self._temp_farbe(mess['temp']) if name == 'TEMP' else geo['farbe']
            self.c.delete(geo['tag'])
            self._balken(geo['x'], geo['y'], geo['w'], geo['h'], wert, farbe,
                         tags=(geo['tag'],))
            self.c.itemconfigure(geo['zahl'], text=text, fill=farbe)
        self.c.itemconfigure(self.modelzeile,
                             text='\u25c6 %s \u00b7 %s \u00b7 %s \u00b7 %s \u00b7 W%d%%' % (self._modell_kurz(), _stufe_aktuell().upper()[:1], _kontext_kurz(), _fehler_kurz(), mess['wlan']))
        self.c.itemconfigure(self.netzzeile, text=ip_adresse())
        tage = (date.today() - date.fromisoformat(self.s['geburt'])).days
        self.c.itemconfigure(self.dauerzeile,
                             text='Seit heute da' if tage == 0 else 'Lebt %d Tage' % tage)
        self.c.itemconfigure(self.startzeile, text='Start #%d' % self.s['starts'])
        # STOPP nur zeigen, solange der Agent rechnet
        beschaeftigt = bool(state.get('busy')) or abbruch_laeuft()
        if beschaeftigt != getattr(self, 'stopp_sichtbar', False):
            self._stopp_knopf(beschaeftigt)
        # Aufnahme-Status hat Vorrang vor der Antwort
        aufnahme = self._aufnahme_status()
        if aufnahme is not None:
            try:
                self.c.itemconfigure(self.bubble_text,
                                     text='\U0001F3A4 nimmt auf \u2026 %d s' % int(aufnahme),
                                     fill=t['danger'])
                for item in (self.bubble_bg, self.bubble_tail, self.bubble_text):
                    self.c.itemconfigure(item, state='normal')
                    self.c.tag_raise(item)
            except Exception:
                pass
            return
        bubble_text = str(state.get('text') or '').strip()
        if bubble_text and (jetzt.timestamp() - state.get('ts', 0) < 25):
            if bubble_text != self.letzter_bubble:
                self.letzter_bubble = bubble_text
                self.bubble_bis = jetzt.timestamp() + 25
                self.c.itemconfigure(self.bubble_text, text=bubble_kuerzen(bubble_text, 64),
                                     fill=t['text'])
                for item in (self.bubble_bg, self.bubble_tail, self.bubble_text):
                    self.c.itemconfigure(item, state='normal')
                    self.c.tag_raise(item)
        elif jetzt.timestamp() > self.bubble_bis:
            for item in (getattr(self, 'bubble_bg', None), getattr(self, 'bubble_tail', None),
                         getattr(self, 'bubble_text', None)):
                if item is not None:
                    self.c.itemconfigure(item, state='hidden')
    # --- Maschinenraum -----------------------------------------------------
    def _zeichne_buecher(self, stand):
        """Gelernte Skills als Buecher auf einem kleinen Brett links im Zimmer.

        Jedes Buch ist ein Skill. Antippen zeigt den Namen."""
        namen = stand.get('skill_namen') or []
        f = self.farben()
        nacht = self.s['nacht']
        holz = '#3b2a1c' if nacht else '#5d3f28'
        x0, y0 = 8, 262
        self.c.create_rectangle(x0, y0, x0 + 58, y0 + 4, outline='', fill=holz, tags='arsenal')
        farben = ('#5096eb', '#ff9a4d', '#cc4040', '#1a8a4f', '#a87ddc', '#dfa032')
        for i, name in enumerate(namen[:7]):
            bx = x0 + 4 + i * 7
            bh = 15 + (i % 3) * 3
            col = farben[i % len(farben)]
            tag = 'buch_%d' % i
            self.c.create_rectangle(bx, y0 - bh, bx + 6, y0, outline='',
                                     fill=col, tags=('arsenal', tag))
            self.c.create_line(bx + 1, y0 - bh + 3, bx + 5, y0 - bh + 3,
                               fill='#ffffff', tags=('arsenal', tag))
            self.c.tag_bind(tag, '<ButtonRelease-1>',
                            lambda e, n=name: self._hinweis('Skill: ' + n))
        self.text(x0, y0 + 6, 'SKILLS %d' % stand.get('skills', 0), 7, f['soft'], tags='arsenal')

    def _wecker_lesen(self):
        try:
            import wecker
            return sorted([w for w in wecker.lesen() if w.get('aktiv')],
                          key=lambda w: float(w.get('faellig', 0)))
        except Exception:
            return []

    def seite_wecker(self):
        """Alle aktiven Wecker und Erinnerungen. Antippen loescht den Eintrag."""
        self._wand()
        self.kopf('WECKER')
        f = self.farben()
        liste = self._wecker_lesen()
        if not liste:
            self.text(160, 140, 'Keine Wecker gestellt.', 15, f['soft'], 'center')
            self.text(160, 172, 'Per Sprache:', 10, f['soft'], 'center')
            self.text(160, 188, '\u201eAlexa, weck mich um sieben\u201c', 12, f['ink'], 'center')
            self.text(160, 206, '\u201eAlexa, erinnere mich in 20 Minuten\u201c', 12, f['ink'], 'center')
        else:
            y = 62
            for w in liste[:8]:
                ist_wecker = w.get('art') == 'wecker'
                farbe = '#c0392b' if ist_wecker else '#8c5ac8'
                tag = 'wck_' + str(w.get('id'))
                self.c.create_rectangle(8, y, 312, y + 34, fill=f['kachel'],
                                         outline=f['linie'], tags=tag)
                self.c.create_rectangle(8, y, 14, y + 34, fill=farbe, outline='', tags=tag)
                try:
                    wann = time.strftime('%d.%m. %H:%M', time.localtime(float(w.get('faellig', 0))))
                except Exception:
                    wann = '?'
                self.text(22, y + 5, wann, 13, farbe, tags=tag)
                self.text(22, y + 20, str(w.get('text') or '')[:40], 9, f['ink'], tags=tag)
                self.text(304, y + 9, '\u00d7', 17, f['soft'], 'e', tags=tag)
                self.c.tag_bind(tag, '<ButtonRelease-1>',
                                lambda e, k=w.get('id'), t=str(w.get('text') or ''), yy=y:
                                self._wecker_loeschen(k, t, yy))
                y += 38
            self.text(160, 386, 'Antippen loescht den Eintrag', 9, f['soft'], 'center')
        self.knopf(8, 404, 148, 40, 'NEU VIA SPRACHE', lambda: self.zeige('voice'), 'M', '#1a8a4f', 9)
        self.knopf(164, 404, 148, 40, 'ZUR\u00dcCK', lambda: self.zeige('menue'), '', '#667380', 9)

    def _wecker_loeschen(self, kennung, text, y=None):
        """Eintrag loeschen und die Zeile sofort als geloescht markieren.

        Wichtig: NICHT sofort neu zeichnen. Sonst rutscht der naechste Eintrag an
        dieselbe Bildschirmposition und ein zweiter Tipp (oder ein Preller am
        Touchscreen) loescht ihn mit. Erst nach 1,2 s neu aufbauen."""
        try:
            import wecker
            wecker.loeschen(kennung)
            tag = 'wck_' + str(kennung)
            try:
                self.c.tag_unbind(tag, '<ButtonRelease-1>')
            except Exception:
                pass
            if y is not None:
                self.c.create_rectangle(8, y, 312, y + 34, outline='',
                                        fill='#e6ebf1' if not self.s['nacht'] else '#0d141b',
                                        stipple='gray50', tags=('arsenal',))
                self.c.create_text(160, y + 17, text='gel\u00f6scht', fill='#5a6675',
                                   font=('DejaVu Sans Mono', -11, 'bold'), tags=('arsenal',))
            self._hinweis('Geloescht: ' + text[:30])
            self.root.after(1200, lambda: self.zeige('wecker') if self.seite == 'wecker' else None)
        except Exception as e:
            self._hinweis('Loeschen fehlgeschlagen: %s' % e)

    def _vpn_aktiv(self):
        try:
            import vpn
            return bool(vpn.status().get('aktiv'))
        except Exception:
            return False

    def _plaene_zeigen(self):
        """Kurz zeigen, welche Plaene laufen und wann der naechste faellig ist."""
        try:
            import plan
            liste = [p for p in plan.lesen() if p.get('aktiv')]
            if not liste:
                return self._hinweis('Keine Plaene — sag "jeden Morgen um 7 ein Briefing"')
            liste.sort(key=lambda p: float(p.get('naechste', 0)))
            naechster = liste[0]
            self._hinweis('%d Plaene · naechster: %s' % (len(liste), str(naechster.get('text'))[:28]))
        except Exception as e:
            self._hinweis('Plaene nicht lesbar: %s' % str(e)[:40])

    def _kontext_reset(self):
        """Kontextfenster zuruecksetzen — der Bot sichert vorher ins Gedaechtnis."""
        try:
            import kontext
            kontext.fordere_reset()
            self.zeige('menue')
            self._hinweis('Kontext wird zurueckgesetzt, Gedaechtnis wird gesichert')
        except Exception as e:
            self._hinweis('Reset nicht moeglich: %s' % str(e)[:40])

    def _subagenten_wechsel(self):
        """Subagenten ein- oder ausschalten."""
        try:
            import subagent
            an = subagent.umschalten()
            self.zeige('menue')
            self._hinweis('Subagenten %s' % ('AN' if an else 'AUS'))
        except Exception as e:
            self._hinweis('Subagenten nicht schaltbar: %s' % str(e)[:40])

    def _vpn_schalten(self):
        """VPN ein- oder ausschalten. Konfigurationen liegen in ~/.config/pipix/vpn/."""
        try:
            import vpn
        except Exception as e:
            return self._hinweis('VPN-Modul fehlt: %s' % e)
        try:
            if vpn.status().get('aktiv'):
                vpn.runter()
                self.zeige('menue')
                return self._hinweis('VPN aus — wieder normale Verbindung')
            ordner = os.path.expanduser('~/.config/pipix/vpn')
            dateien = [f for f in sorted(os.listdir(ordner))] if os.path.isdir(ordner) else []
            dateien = [f for f in dateien if f.endswith('.conf')]
            if not dateien:
                self.zeige('menue')
                return self._hinweis('Keine VPN-Datei in ~/.config/pipix/vpn/ ablegen')
            ok, meldung = vpn.hoch(os.path.join(ordner, dateien[0]))
            self.zeige('menue')
            self._hinweis(meldung[:64])
        except Exception as e:
            self._hinweis('VPN-Fehler: %s' % str(e)[:50])

    def seite_menue(self):
        """Maschinenraum in vier Seiten: Schnellzugriff, System, Schalter, Aussehen."""
        t = thema(self.s['nacht'])
        seite = int(getattr(self, 'menue_seite', 1))
        if seite not in (1, 2, 3, 4):
            seite = 1
        seiten = {
            1: [('Sprich mit PIpix', 'sprache', lambda: self.zeige('voice')),
                ('MEMO aufnehmen', 'memo_auf', lambda: self.zeige('memo')),
                ('Memos heute', 'memos', lambda: self.zeige('memo_liste')),
                ('Wecker', 'wecker_liste', lambda: self.zeige('wecker')),
                ('WLAN', 'wlan', lambda: self.zeige('wlan')),
                ('Bluetooth', 'bluetooth', lambda: self.programm('blueman-manager')),
                ('Terminal', 'terminal', lambda: self.programm('x-terminal-emulator', tastatur=True)),
                ('Dateien', 'dateien', lambda: self.programm('thunar')),
                ('Skills', 'skills', lambda: self.zeige('skills')),
                ('Modelle', 'modelle', lambda: self.zeige('modelle'))],
            2: [('Dienste', 'dienste', lambda: self.zeige('dienste')),
                ('System', 'system', lambda: self.zeige('system')),
                ('PENTEST', 'pentest', lambda: self.zeige('pentest')),
                ('Befunde', 'befunde', lambda: self.zeige('befunde')),
                ('Bericht senden', 'bericht', self._bericht_senden),
                ('Neustart', 'neustart', lambda: self.frage('Pi neu starten?', ['reboot'])),
                ('Aus', 'aus', lambda: self.frage('Pi ausschalten?', ['poweroff'])),
                ('Telegram ' + ('AN' if telegram_modus() else 'AUS'), 'tg', self._tg_toggle),
                ('Tag/Nacht', 'mond' if self.s['nacht'] else 'sonne', self.nacht),
                ('Denkstufe ' + _stufe_aktuell().upper(), 'modelle', self._stufe_wechsel)],
            3: [('VPN ' + ('AN' if self._vpn_aktiv() else 'AUS'), 'system', self._vpn_schalten),
                ('Spitzname', 'gehirn', lambda: self.zeige('spitzname')),
                ('Subagenten ' + ('AN' if _subagenten_an() else 'AUS') + ' \u00b7 %d'
                 % _subagenten_parallel(), 'modelle', lambda: self.zeige('subagenten')),
                ('Kontext ' + _kontext_kurz().replace('K ', '') + '  \u21ba', 'system',
                 self._kontext_reset),
                ('Plaene %d' % _plaene_anzahl(), 'wecker_liste', self._plaene_zeigen),
                ('Team', 'web', lambda: self.zeige('team')),
                ('Einrichten (QR)', 'gehirn', self._einrichten_oeffnen),
                ('Fernbedienung', 'web', self._fern_oeffnen),
                ('Vault %d' % _vault_anzahl(), 'memos', lambda: self.zeige('vault')),
                ('SSH', 'terminal', lambda: self.zeige('ssh'))],
            4: [('Avatar-Farbe', 'gehirn', lambda: self.zeige('farbe')),
                ('Touch kalibrieren', 'system', self._touch_kalibrieren),
                ('Web-Seite (QR)', 'web', lambda: self.zeige('webseite'))],
        }
        # Kopf
        self._karte(8, 5, 48, 48, fill=t['panel'], outline=t['border'], width=1, tags='mk_back')
        bild = self._icon('zurueck', 28)
        if bild is not None:
            self.c.create_image(32, 29, image=bild, tags='mk_back')
        self.c.tag_bind('mk_back', '<ButtonRelease-1>',
                        lambda e: self.root.after(10, lambda: self.zeige('start')))
        self._sans(68, 16, 'MASCHINENRAUM', 13, t['text'], 'w')
        self._sans(68, 32, 'FUNKTIONEN & EINSTELLUNGEN', 7, t['muted'], 'w')
        for i in range(4):
            x = 288 - i * 14
            self.c.create_oval(x, 22 if i == 0 else 25, x + 12 if i == 0 else x + 8,
                               34, outline='',
                               fill=t['accent'] if seite == i + 1 else t['panel2'])
        self.c.create_line(0, 58, 320, 58, fill=t['border'])
        untertitel = {1: 'SCHNELLZUGRIFF', 2: 'SYSTEM & WARTUNG', 3: 'SCHALTER', 4: 'AUSSEHEN & WEB'}[seite]
        self._sans(8, 70, untertitel, 8, t['muted'], 'w')
        self._sans(312, 70, '56 PX', 8, t['muted'], 'e')
        for pos, (label, icon, aktion) in enumerate(seiten[seite]):
            self._kachel(seite, pos, icon, label, aktion)
        # Seitensteuerung
        self._karte(8, 422, 78, 50, fill=t['panel'], outline=t['border'], width=1, tags='pg_prev')
        self._sans(47, 447, '\u2039 ZURUECK', 9, t['text'], 'center', tags='pg_prev')
        self._sans(160, 447, 'SEITE %d / 4' % seite, 9, t['muted'], 'center')
        self._karte(234, 422, 78, 50, fill=t['panel'],
                    outline=t['accent'] if seite < 4 else t['border'], width=2, tags='pg_next')
        self._sans(273, 447, 'WEITER \u203a' if seite < 4 else 'FERTIG',
                   9, t['accent'] if seite < 4 else t['text'], 'center', tags='pg_next')

        def zurueck():
            if seite > 1:
                self.menue_seite = seite - 1
                self.zeige('menue')
            else:
                self.zeige('start')

        def weiter():
            if seite < 4:
                self.menue_seite = seite + 1
                self.zeige('menue')
            else:
                self.menue_seite = 1
                self.zeige('start')

        self.c.tag_bind('pg_prev', '<ButtonRelease-1>', lambda e: self.root.after(10, zurueck))
        self.c.tag_bind('pg_next', '<ButtonRelease-1>', lambda e: self.root.after(10, weiter))


    def _aufnahme_detail(self):
        """Voller Aufnahmestatus aus recording.json: dict oder None."""
        try:
            p = os.path.expanduser('~/.config/pipix/recording.json')
            d = json.load(open(p))
            if time.time() - float(d.get('ts', 0)) > 8:
                return None
            return d
        except Exception:
            return None

    def _pegelbalken(self, x, y, w, h, pegel):
        """Zeichnet einen Pegelbalken (0..100) mit Farbverlauf."""
        f = self.farben()
        self.c.create_rectangle(x, y, x + w, y + h, fill=f['kachel'],
                                outline=f['linie'], width=1)
        anteil = max(0.0, min(100.0, pegel)) / 100.0
        if anteil > 0:
            farbe = '#1a8a4f' if anteil < 0.6 else ('#dfa032' if anteil < 0.85 else '#c0392b')
            self.c.create_rectangle(x + 1, y + 1, x + 1 + (w - 2) * anteil, y + h - 1,
                                    fill=farbe, outline='')
        # Skalenstriche
        for i in range(1, 10):
            xx = x + w * i / 10
            self.c.create_line(xx, y, xx, y + h, fill=f['linie'])

    def seite_memo(self):
        """Memo-Seite mit drei Zustaenden: aufnehmen (Pegel), transkribieren (Fortschritt), fertig (Aktionen)."""
        self._wand()
        self.kopf('MEMO')
        f = self.farben()
        info = self._aufnahme_detail() or {}
        art = info.get('art') or 'idle'
        sekunden = float(info.get('seconds') or 0)
        pegel = float(info.get('pegel') or 0)
        letztes = self._letztes_memo(max_alter=600)
        # Zustand merken, damit der Poll nur bei Aenderung neu zeichnet
        self._memo_zustand = (art, int(sekunden), int(letztes.get('ts', 0)) if letztes else 0,
                              info.get('mikro', True))
        self.root.after(400, self._memo_poll)

        if art == 'memo':
            # ---------- AUFNAHME ----------
            self.text(160, 66, f'● REC  {sekunden:.0f} s', 26, '#c0392b', 'center')
            if info.get('mikro', True):
                self.text(160, 98, 'Pegel — sprich ins Echo-Mikrofon', 10, f['soft'], 'center')
            else:
                self.text(160, 98, 'Sag „Alexa“, dann sprich', 14, '#dfa032', 'center')
            self._pegelbalken(16, 112, 288, 26, pegel)
            self.c.create_rectangle(16, 150, 304, 210, fill='#1a8a4f', outline='', tags='memo_btn')
            self.text(160, 180, '■ STOPPEN + TRANSKRIBIEREN', 15, '#ffffff', 'center', tags='memo_btn')
            self.c.tag_bind('memo_btn', '<Button-1>', lambda e: self._memo_toggle())
            return

        if art == 'transkribiere':
            # ---------- TRANSKRIPTION ----------
            start_ts = float(info.get('ts') or time.time())
            vergangen = max(0.0, time.time() - start_ts)
            # erwartete Dauer: ~1 s pro 4 s Audio, mindestens 4 s
            erwartet = max(4.0, sekunden / 4.0)
            fortschritt = min(0.95, vergangen / erwartet)
            self.text(160, 74, 'Transkribiere …', 22, '#8c5ac8', 'center')
            self.text(160, 104, f'{sekunden:.0f} s Audio', 11, f['soft'], 'center')
            # Fortschrittsbalken
            self.c.create_rectangle(16, 126, 304, 146, fill=f['kachel'],
                                    outline=f['linie'], width=1)
            self.c.create_rectangle(17, 127, 17 + 286 * fortschritt, 145,
                                    fill='#8c5ac8', outline='')
            self.text(160, 162, f'{int(fortschritt * 100)} %', 12, '#8c5ac8', 'center')
            dot = '.' * (int(time.time() * 2) % 4)
            self.text(160, 186, f'bite warten{dot}', 11, f['soft'], 'center')
            return

        if letztes and (time.time() - float(letztes.get('ts') or 0)) < 600:
            # ---------- FERTIG + AKTIONEN ----------
            self.text(160, 58, '✓ Memo fertig', 15, '#1a8a4f', 'center')
            self.text(160, 76, f'{letztes.get("dauer", 0):.0f} s aufgenommen · '
                              f'{len(str(letztes.get("text") or ""))} Zeichen', 9, f['soft'], 'center')
            self.c.create_line(0, 90, 320, 90, fill=f['linie'])
            # Text: ganzer Bildschirm bis zu den Buttons (10px, 12px Zeilen)
            volltext = str(letztes.get('text') or '').strip()
            zeilen = self._terminal_wrap(volltext, 44, max_zeilen=None)
            max_zeilen = 19          # 92..320 px
            abgeschnitten = len(zeilen) > max_zeilen
            yy = 94
            for z in zeilen[:max_zeilen]:
                self.text(8, yy, z, 10, f['ink'])
                yy += 12
            if abgeschnitten:
                self.text(8, yy + 2, f'… {len(volltext)} Zeichen — Rest mit /memo holen',
                          9, '#c85a0a')
            # Aktionsknoepfe unten
            self.knopf(8, 330, 304, 38, 'An Telegram senden',
                       lambda: self._memo_aktion('senden'), 'T', '#2f9aa0', 12)
            self.knopf(8, 372, 148, 36, 'Nochmal',
                       lambda: self._memo_aktion('nochmal'), 'R', '#1b7fbd', 11)
            self.knopf(164, 372, 148, 36, 'Loeschen',
                       lambda: self._memo_aktion('loeschen'), 'X', '#c0392b', 11)
            self.knopf(8, 412, 148, 34, 'Auswerten', self._memo_auswerten, 'A', '#8c5ac8', 11)
            self.knopf(164, 412, 148, 34, 'Fertig',
                       lambda: self.zeige('start'), '', '#667380', 11)
            return

        # ---------- BEREIT ----------
        self.text(160, 78, 'bereit', 22, f['soft'], 'center')
        self.text(160, 106, 'Das Echo-Mikro nimmt auf · max 30 min', 10, f['soft'], 'center')
        self.text(160, 122, 'Ring leuchtet gruen waehrend der Aufnahme', 10, '#1a8a4f', 'center')
        self.c.create_rectangle(16, 146, 304, 214, fill='#c0392b', outline='', tags='memo_btn')
        self.text(160, 180, '● AUFNAHME STARTEN', 16, '#ffffff', 'center', tags='memo_btn')
        self.c.tag_bind('memo_btn', '<Button-1>', lambda e: self._memo_toggle())
        # letzte Memos
        self.c.create_line(0, 228, 320, 228, fill=f['linie'])
        self.text(10, 234, 'Heute:', 11, f['soft'])
        try:
            import memos as mm
            eintraege = mm.memos()
        except Exception:
            eintraege = []
        if not eintraege:
            self.text(160, 266, 'noch keine Memos heute', 11, f['soft'], 'center')
        else:
            yy = 252
            for m in eintraege[-4:]:
                if yy > 430:
                    break
                self.text(10, yy, f'{m["zeit"]} · {m["dauer"]}s', 10, '#8c5ac8')
                wz = self._terminal_wrap(m['text'], 40)
                for i, zeile in enumerate(wz[:2]):
                    self.text(10, yy + 12 + i * 12, zeile, 10, f['ink'])
                yy += 12 + 12 * min(2, len(wz)) + 6

    def _alexa_hinweis(self):
        """Nur wenn nach dem Start noch kein Ton kommt (Echo wartet auf sein Weckwort)."""
        d = self._aufnahme_detail() or {}
        if d.get('art') == 'memo' and d.get('mikro') is False:
            self.meldung('Sag „Alexa“, dann sprich')

    def _memo_poll(self):
        """Zeichnet die Memo-Seite neu, sobald sich der Zustand aendert
        (Aufnahme laeuft / transkribiert / fertig). Sonst nur weiterpollen."""
        if self.seite != 'memo':
            return
        info = self._aufnahme_detail() or {}
        art = info.get('art') or 'idle'
        sekunden = float(info.get('seconds') or 0)
        letztes = self._letztes_memo(max_alter=600)
        zustand = (art, int(sekunden), int(letztes.get('ts', 0)) if letztes else 0,
                   info.get('mikro', True))
        if zustand != getattr(self, '_memo_zustand', None):
            self._memo_zustand = zustand
            self.zeige('memo')
            return
        self.root.after(400, self._memo_poll)

    def _letztes_memo(self, max_alter=600):
        """Letztes transkribiertes Memo (letztes_memo.json), wenn frisch."""
        try:
            p = os.path.expanduser('~/.config/pipix/letztes_memo.json')
            d = json.load(open(p))
            if time.time() - float(d.get('ts') or 0) <= max_alter:
                return d
        except Exception:
            pass
        return None

    def _memo_aktion(self, aktion):
        """Aktionen nach dem Memo: senden / loeschen / nochmal."""
        if aktion == 'nochmal':
            return self._memo_toggle()
        if aktion == 'senden':
            try:
                inbox = os.path.expanduser('~/.config/pipix/inbox')
                os.makedirs(inbox, exist_ok=True)
                with open(os.path.join(inbox, f'{time.time_ns()}.txt'), 'w') as f:
                    f.write('/memo_senden')
                self.meldung('wird an Telegram gesendet …')
            except Exception as e:
                return self.meldung(f'Fehler: {e}')
            self.root.after(1200, lambda: self.zeige('start'))
            return
        if aktion == 'loeschen':
            try:
                inbox = os.path.expanduser('~/.config/pipix/inbox')
                os.makedirs(inbox, exist_ok=True)
                with open(os.path.join(inbox, f'{time.time_ns()}.txt'), 'w') as f:
                    f.write('/memo_loeschen')
                self.meldung('Memo geloescht')
                # letztes_memo entwerten, damit die Aktionen verschwinden
                p = os.path.expanduser('~/.config/pipix/letztes_memo.json')
                if os.path.exists(p):
                    os.unlink(p)
            except Exception as e:
                return self.meldung(f'Fehler: {e}')
            self.root.after(1200, lambda: self.zeige('memo'))
            return

    def _memo_toggle(self):
        """Startet/stoppt die Memo-Aufnahme ueber recorder.json (Bridge liest das)."""
        aufnahme = self._aufnahme_status()
        aktion = 'stop' if aufnahme is not None else 'start'
        try:
            p = os.path.expanduser('~/.config/pipix/recorder.json')
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w') as f:
                json.dump({'action': aktion, 'ts': time.time()}, f)
        except Exception as e:
            return self.meldung(f'Fehler: {e}')
        self.spiele('surprised' if aktion == 'start' else 'happy')
        self.root.after(600, lambda: self.zeige('memo'))
        if aktion == 'start':
            self.root.after(1800, self._alexa_hinweis)

    def seite_memo_liste(self):
        """Alle Memos von heute, seitenweise."""
        self.kopf('MEMOS HEUTE')
        f = self.farben()
        try:
            import memos as mm
            eintraege = mm.memos()
            st = mm.statistik()
        except Exception:
            eintraege, st = [], {}
        self.text(310, 62, f'{st.get("memos", 0)} ges.', 10, f['soft'], 'ne')
        if not eintraege:
            return self.text(160, 200, 'noch keine Memos heute', 12, f['soft'], 'center')
        yy = 62
        for m in eintraege:
            if yy > 360:
                break
            self.text(10, yy, f'{m["zeit"]}', 10, '#8c5ac8')
            zeilen = self._terminal_wrap(m['text'], 38)
            for i, zeile in enumerate(zeilen[:3]):
                self.text(74, yy + i * 12, zeile, 10, f['ink'])
            yy += 12 * min(3, len(zeilen)) + 8
        self.knopf(8, 408, 304, 42, 'Auswerten: Aufgaben & Notizen', self._memo_auswerten,
                   'A', '#8c5ac8', 12)
        self.text(160, 466, 'Bericht senden schickt alles per Telegram', 10, f['soft'], 'center')

    # --- Memo-Auswertung ---------------------------------------------------
    def _auswertung_lesen(self):
        try:
            with open(os.path.expanduser('~/.config/pipix/auswertung.json'), encoding='utf-8') as fh:
                return json.load(fh)
        except Exception:
            return {}

    def _memo_auswerten(self):
        """Auftrag an den Agenten legen und die Ergebnisseite zeigen."""
        try:
            ordner = os.path.expanduser('~/.config/pipix')
            os.makedirs(os.path.join(ordner, 'inbox'), exist_ok=True)
            with open(os.path.join(ordner, 'auswertung.json'), 'w') as fh:
                json.dump({'ts': time.time(), 'laeuft': True, 'eintraege': []}, fh)
            with open(os.path.join(ordner, 'inbox', f'{time.time_ns()}.txt'), 'w') as fh:
                fh.write('/memo_auswerten')
        except Exception as e:
            return self.meldung(f'Fehler: {e}')
        self._auswertung_seite = 0
        self.zeige('auswertung')

    def seite_auswertung(self):
        """Aufgaben, Termine und Notizen aus den heutigen Memos."""
        self._wand()
        self.kopf('AUSWERTUNG')
        f = self.farben()
        st = self._auswertung_lesen()
        if getattr(self, '_auswertung_job', None):
            self.root.after_cancel(self._auswertung_job)
        self._auswertung_job = self.root.after(1000, lambda: self._auswertung_poll(st.get('ts')))

        zeilen = []
        for art, titel, farbe in (('aufgaben', 'AUFGABEN', '#c85a0a'), ('termine', 'TERMINE', '#1b7fbd'),
                                  ('notizen', 'NOTIZEN', '#8c5ac8')):
            punkte = [p for e in st.get('eintraege') or [] for p in e.get(art) or []]
            if not punkte:
                continue
            zeilen.append((f'{titel} ({len(punkte)})', farbe, 12))
            for p in punkte:
                text = p if isinstance(p, str) else p.get('text', '')
                if not isinstance(p, str) and p.get('wann'):
                    text += f" ({p['wann']})"
                for i, z in enumerate(self._terminal_wrap(text, 40, max_zeilen=None)):
                    zeilen.append((('• ' if i == 0 else '  ') + z, f['ink'], 10))

        warten = st.get('laeuft') and time.time() - float(st.get('ts') or 0) < 150
        if warten:
            self.text(160, 66, 'liest und sortiert …', 12, '#8c5ac8', 'center')
        elif st.get('fehler') or st.get('laeuft'):
            self.text(160, 66, 'Auswertung hat nicht geklappt', 12, '#c0392b', 'center')
        elif not zeilen:
            self.text(160, 200, 'nichts zum Notieren gefunden' if st.get('eintraege')
                      else 'noch keine Memos heute', 12, f['soft'], 'center')

        je_seite = 22
        seiten = max(1, (len(zeilen) + je_seite - 1) // je_seite)
        nr = getattr(self, '_auswertung_seite', 0) % seiten
        yy = 82
        for text, farbe, groesse in zeilen[nr * je_seite:(nr + 1) * je_seite]:
            self.text(8, yy, text, groesse, farbe)
            yy += 15
        if seiten > 1:
            def weiter():
                self._auswertung_seite = nr + 1
                self.zeige('auswertung')
            self.knopf(8, 428, 304, 40, f'Weiter ({nr + 1}/{seiten})', weiter, px=12)

    def _auswertung_poll(self, stand_ts):
        self._auswertung_job = None
        if self.seite != 'auswertung':
            return
        st = self._auswertung_lesen()
        if st.get('ts') != stand_ts:
            return self.zeige('auswertung')
        if st.get('laeuft'):
            self._auswertung_job = self.root.after(1000, lambda: self._auswertung_poll(stand_ts))

    # --- Befunde-Anzeige ---------------------------------------------------
    SCHWER_FARBE = {'kritisch': '#c0392b', 'hoch': '#c85a0a',
                    'mittel': '#dfa032', 'info': '#5096eb'}

    def seite_befunde(self):
        """Zeigt Befunde aus der Findings-DB, sortiert nach Schweregrad."""
        self.kopf('BEFUNDE')
        f = self.farben()
        try:
            import findings as fdb
            zaehlung = fdb.diffs_zaehlen()
            zeilen = fdb.befunde(limit=40)
        except Exception as e:
            return self.meldung(f'Fehler: {e}')
        # Kopfzeile mit Zaehlung
        x = 8
        for sg in ('kritisch', 'hoch', 'mittel', 'info'):
            n = zaehlung.get(sg, 0)
            self.text(x, 58, f'{n}', 14, self.SCHWER_FARBE.get(sg, f['soft']))
            self.text(x, 74, sg[:5], 9, self.SCHWER_FARBE.get(sg, f['soft']))
            x += 78
        self.c.create_line(0, 90, 320, 90, fill=f['linie'])
        if not zeilen:
            return self.text(160, 160, 'Noch keine Befunde.\nPENTEST > Netz-Scan starten.',
                             12, f['soft'], 'center')
        y = 98
        for ip, port, proto, dienst, version, schwere, erst, letzt in zeilen[:6]:
            farbe = self.SCHWER_FARBE.get(schwere, f['soft'])
            self.c.create_rectangle(8, y, 312, y + 46, fill=f['kachel'],
                                    outline=farbe, width=2)
            self.text(16, y + 6, f'{ip}:{port}', 12, farbe)
            self.text(312, y + 6, schwere.upper(), 10, farbe, 'ne')
            self.text(16, y + 24, (dienst or '?')[:20] + '  ' + (version or '')[:24], 10, f['ink'])
            y += 50
        self.text(160, 464, f'{len(zeilen)} Befunde - Bericht senden fuer Details', 10, f['soft'], 'center')

    def _bericht_senden(self):
        """Schickt den Markdown-Bericht per Telegram (ueber Bot-Inbox)."""
        try:
            inbox = os.path.expanduser('~/.config/pipix/inbox')
            os.makedirs(inbox, exist_ok=True)
            with open(os.path.join(inbox, f'{time.time_ns()}.txt'), 'w') as f:
                f.write('Erstelle den Netzwerk-Bericht mit python3 ' + os.path.join(HIER, 'findings.py') + ' --bericht '
                        'und schicke ihn mir als formatierte Antwort. Fasse die wichtigsten Risiken '
                        'in 2-3 Saetzen zusammen.')
            self.meldung('Bericht wird erstellt...')
            self.spiele('happy')
        except Exception as e:
            self.meldung(f'Fehler: {e}')

    # --- PENTEST-Menue -----------------------------------------------------
    # (Label, Icon, Modus, Prompt-Vorlage)
    # Modus: 'direkt' = sofort starten | 'ziel' = Ziel waehlen | 'software' = Software waehlen
    PENTEST_AKTIONEN = [
        ('Netz-Scan', 'N', 'direkt',
         'Scanne mein Heimnetz mit arp-scan --localnet und einem Ping-Scan (nmap -sn) ueber das eigene /24. '
         'Liste alle Geraete mit IP, MAC und Hersteller in einer Tabelle auf und markiere unbekannte Geraete.'),
        ('Port-Scan', 'P', 'ziel',
         'Scanne {ziel} mit nmap -sV --top-ports 1000 -T4. Liste alle offenen Ports mit Dienst und Version. '
         'Bewerte kurz, welche davon riskant sind.'),
        ('Web-Audit', 'W', 'ziel',
         'Pruefe den Web-Server auf {ziel}: whatweb und nikto auf http:// und https:// (falls offen). '
         'Berichte Technik-Stack, Server-Header und gefundene Risiken.'),
        ('Verzeichnisse', 'V', 'ziel',
         'Suche auf http://{ziel} mit gobuster nach versteckten Verzeichnissen und Dateien '
         '(wordlist /usr/share/wordlists/dirb/common.txt). Zeige die interessanten Treffer.'),
        ('SMB-Check', 'S', 'ziel',
         'Pruefe {ziel} auf SMB-Schwachstellen: nmap -p445 --script smb-vuln*,smb-os-discovery. '
         'Berichte, was offen ist und ob bekannte Luecken bestehen.'),
        ('Exploit-Suche', 'X', 'software',
         'Suche in der Exploit-DB nach Exploits fuer: {software}. '
         'Nenne EDB-IDs und ob sie lokal ausnutzbar waeren.'),
        ('WLAN-Analyse', 'I', 'direkt',
         'Analysiere die WLAN-Umgebung: nmcli device wifi list, iwconfig wlan0, Signalstaerke, Kanal, '
         'und welche Geraete im Netz sind. Berichte Stoerungen und Empfehlungen.'),
        ('Pi-Health', 'H', 'direkt',
         'Pruefe die Gesundheit des Pi: CPU, RAM, Disk, Temperatur, Throttle-Status '
         '(vcgencmd get_throttled), fehlerhafte Dienste (journalctl -p err -n 20). '
         'Gib eine Ampel-Bewertung pro Bereich.'),
    ]

    def seite_pentest(self):
        self.kopf('PENTEST')
        f = self.farben()
        y = 58
        for label, icon, modus, prompt in self.PENTEST_AKTIONEN:
            self.knopf(8, y, 304, 46, label,
                       lambda l=label, m=modus, p=prompt: self._pentest_aktion(l, m, p),
                       icon, '#c0392b' if modus != 'direkt' else '#1a8a4f', 13)
            y += 50
        self.text(160, 466, 'Rot = Ziel waehlen | Gruen = sofort', 10, f['soft'], 'center')

    def _pentest_aktion(self, label, modus, prompt):
        """Startet eine Pentest-Aktion. Bei 'ziel'/'software' erst Auswahl anzeigen."""
        if modus == 'ziel':
            self.pentest_aktion = (label, prompt)
            self.zeige('pentest_ziel')
        elif modus == 'software':
            self.pentest_aktion = (label, prompt)
            self.zeige('pentest_soft')
        else:
            self._pentest_starte(label, prompt)

    def _pentest_starte(self, label, prompt):
        """Schreibt den Auftrag in die Bot-Inbox und zeigt Fortschritt."""
        try:
            inbox = os.path.expanduser('~/.config/pipix/inbox')
            os.makedirs(inbox, exist_ok=True)
            with open(os.path.join(inbox, f'{time.time_ns()}.txt'), 'w') as f:
                f.write(prompt)
        except Exception as e:
            return self.meldung(f'Fehler: {e}')
        self.spiele('serious')
        schreibe_state('serious', f'{label} gestartet...', busy=True)
        self.zeige('start')
        self.root.after(300, lambda: self.meldung(f'{label} laeuft — siehe Terminal'))

    def seite_pentest_ziel(self):
        """Ziel-Auswahl: Geraete per arp-scan ermitteln und als Buttons zeigen."""
        self.kopf('ZIEL WAEHLEN')
        f = self.farben()
        ziele = self._geraete_ermitteln()
        if not ziele:
            self.meldung('Keine Geraete gefunden — Netz-Scan zuerst.')
            self.root.after(1800, lambda: self.zeige('pentest'))
            return
        y = 58
        for ip, mac, hers in ziele[:7]:
            label = f'{ip}  {hers or "?"}'
            self.knopf(8, y, 304, 44, label,
                       lambda i=ip: self._pentest_mit_ziel(i), '', '#c0392b', 12)
            y += 48
        self.text(160, 466, 'Tippen = Ziel waehlen', 10, f['soft'], 'center')

    def _geraete_ermitteln(self):
        """Schneller arp-scan, parst IP/MAC/Hersteller. Max 7 Treffer."""
        code, out = sh('sudo', '-n', 'arp-scan', '--localnet', timeout=20)
        if code != 0 and not out:
            return []
        treffer = []
        eigene = ip_adresse()
        for zeile in out.splitlines():
            teile = zeile.split()
            if len(teile) >= 3 and teile[0].count('.') == 3:
                ip = teile[0]
                if ip == eigene:
                    continue
                mac = teile[1] if ':' in teile[1] else ''
                hersteller = ' '.join(teile[2:])[:22]
                treffer.append((ip, mac, hersteller))
        return treffer

    def _pentest_mit_ziel(self, ip):
        """Baut den Prompt mit gewaehltem Ziel und startet."""
        if not hasattr(self, 'pentest_aktion') or not self.pentest_aktion:
            return self.zeige('pentest')
        label, prompt = self.pentest_aktion
        self._pentest_starte(label, prompt.replace('{ziel}', ip))

    def seite_pentest_soft(self):
        """Software-Auswahl fuer Exploit-Suche."""
        self.kopf('SOFTWARE')
        f = self.farben()
        kandidaten = [
            'apache 2.4', 'nginx 1.18', 'openssh 8', 'vsftpd 3',
            'samba 4', 'mysql 8', 'wordpress', 'tomcat 9',
            'proftpd', 'openssl 1.1', 'sudo 1.8', 'polkit',
        ]
        y = 58
        for soft in kandidaten[:10]:
            self.knopf(8, y, 304, 40, soft,
                       lambda s=soft: self._pentest_soft(s), '', '#c0392b', 12)
            y += 42
        self.text(160, 466, 'Tippen = Exploits suchen', 10, f['soft'], 'center')

    def _pentest_soft(self, software):
        if not hasattr(self, 'pentest_aktion') or not self.pentest_aktion:
            return self.zeige('pentest')
        label, prompt = self.pentest_aktion
        self._pentest_starte(label, prompt.replace('{software}', software))

    def seite_skills(self):
        """Zeigt die gelernten Skills aus der SQLite-DB."""
        self.kopf('SKILLS')
        f = self.farben()
        try:
            import sqlite3
            db = os.path.expanduser('~/.config/pipix/gedaechtnis.db')
            c = sqlite3.connect(db)
            zeilen = c.execute('SELECT name, beschreibung FROM skills ORDER BY name').fetchall()
            c.close()
        except Exception:
            zeilen = []
        if not zeilen:
            return self.meldung('Keine Skills.')
        y = 58
        for name, beschr in zeilen[:7]:
            self.knopf(8, y, 304, 44, f'{name}',
                       lambda n=name: self._skill_zeigen(n), '', '#5a4a78', 12)
            y += 48
        self.text(160, 466, f'{len(zeilen)} Skills - tippen fuer Details', 10, f['soft'], 'center')

    def _skill_zeigen(self, name):
        """Zeigt die Schritte eines Skills."""
        try:
            import sqlite3
            db = os.path.expanduser('~/.config/pipix/gedaechtnis.db')
            c = sqlite3.connect(db)
            row = c.execute('SELECT beschreibung, schritte FROM skills WHERE name=?', (name,)).fetchone()
            c.close()
        except Exception:
            row = None
        if not row:
            return self.meldung('Skill nicht gefunden.')
        beschr, schritte = row
        self.c.delete('all')
        self.c.configure(bg=self.farben()['bg'])
        self.knopf(6, 6, 78, 40, '< zurueck', lambda: self.zeige('skills'), px=11)
        self.text(96, 26, name[:22], 15, anker='w')
        self.c.create_line(0, 52, 320, 52, fill=self.farben()['linie'])
        self.text(10, 60, beschr[:150], 11, self.farben()['soft']) if beschr else None
        y = 100
        for zeile in (schritte or '').splitlines():
            if y > 440:
                break
            for i, teil in enumerate(self._terminal_wrap(zeile, 40)):
                if y + i * 13 > 440:
                    break
                self.text(10, y + i * 13, teil, 10)
            y += 13 * max(1, len(self._terminal_wrap(zeile, 40)))
            y += 2
        self.text(160, 466, 'Tippen zum Schliessen', 10, self.farben()['soft'], 'center')
        self.c.tag_bind('all', '<Button-1>', lambda e: None)

    def meldung(self, t):
        self.c.delete('meldung')
        self.c.create_rectangle(6, 424, 314, 474, fill='#e6f0f6', outline='#1b7fbd', tags='meldung')
        self.text(14, 430, t[:110], 11, '#10161d', width=292, tags='meldung')
        self.root.update_idletasks()

    def programm(self, name, tastatur=False):
        if not shutil.which(name):
            return self.meldung(f'{name} ist nicht installiert.')
        prozess = subprocess.Popen([name], start_new_session=True)
        if tastatur:
            self.tastatur()
        self.root.iconify()
        self._zurueck_wenn_zu(prozess, time.time())

    def _zurueck_wenn_zu(self, prozess, start):
        """Programm wieder geschlossen -> PIpix von selbst nach vorn holen. Manche Programme
        geben sofort an eine laufende Instanz ab; dann hilft das PIpix-Symbol auf dem Desktop."""
        if prozess.poll() is None:
            self.root.after(1000, lambda: self._zurueck_wenn_zu(prozess, start))
        elif time.time() - start > 3:
            self.root.deiconify()
            self.root.attributes('-fullscreen', True)
            self.root.lift()

    def tastatur(self):
        if sh('pgrep', '-x', 'onboard')[0] == 0:
            sh('pkill', '-x', 'onboard')
        elif shutil.which('onboard'):
            subprocess.Popen(['onboard'], start_new_session=True)

    def frage(self, t, befehl, danach=None):
        self.c.delete('all')
        self.text(160, 130, t, 15, anker='center', width=290, justify='center')

        def ja():
            self.meldung('Wird ausgeführt …')
            code, out = sh('sudo', '-n', *(['systemctl'] + befehl), timeout=40)
            self.zeige(danach or 'menue')
            if code:
                self.meldung('Fehler: ' + out)
        self.knopf(30, 220, 260, 70, '        JA', ja, px=18)
        self.knopf(30, 310, 260, 70, '       NEIN', lambda: self.zeige(danach or 'menue'), px=18)

    def seite_dienste(self):
        self.kopf('DIENSTE')
        for i, d in enumerate(DIENSTE):
            an = sh('systemctl', 'is-active', d, timeout=4)[1] == 'active'
            befehl = ['stop' if an else 'start', d]
            warnung = ' Achtung: Danach fehlt der Fernzugriff.' if an and d in ('ssh', 'NetworkManager') else ''
            frage = f'{d} {"stoppen" if an else "starten"}?{warnung}'
            self.knopf(8, 60 + i * 40, 304, 36, f'{"●" if an else "○"} {d:<18}{"läuft" if an else "aus"}',
                       lambda q=frage, b=befehl: self.frage(q, b, 'dienste'), px=12)

    def seite_system(self):
        self.kopf('SYSTEM')
        t = int(open('/sys/class/thermal/thermal_zone0/temp').read()) / 1000
        up = float(open('/proc/uptime').read().split()[0])
        d = shutil.disk_usage('/')
        zeilen = [('Name', socket.gethostname()), ('IP', ip_adresse()), ('WLAN', self.netz[0] or '-'),
                  ('Signal', f'{self.netz[1]} %'), ('Temperatur', f'{t:.1f} °C'),
                  ('CPU-Last', f'{os.getloadavg()[0]:.2f}'), ('RAM frei', f'{speicher_frei()} %'),
                  ('Karte frei', f'{d.free / 1e9:.1f} GB'), ('Laufzeit', f'{int(up // 3600)}h {int(up % 3600 // 60)}m')]
        for i, (k, v) in enumerate(zeilen):
            self.text(14, 70 + i * 34, k, 13, self.farben()['soft'])
            self.text(306, 70 + i * 34, v[:20], 13, anker='ne')
        self.knopf(8, 380, 304, 36, 'Aktualisieren', lambda: self.zeige('system'))

    def seite_wlan(self):
        self.kopf('WLAN')
        self.meldung('Suche Netze …')
        _, out = sh('nmcli', '-t', '-f', 'IN-USE,SIGNAL,SSID', 'device', 'wifi', 'list', timeout=25)
        self.c.delete('meldung')
        netze = {}
        for l in out.splitlines():
            teile = l.split(':', 2)
            if len(teile) == 3 and teile[2] and teile[1].isdigit():
                netze.setdefault(teile[2].replace('\\:', ':'), (teile[0] == '*', int(teile[1])))
        for i, (ssid, (aktiv, sig)) in enumerate(sorted(netze.items(), key=lambda n: (-n[1][0], -n[1][1]))[:7]):
            self.knopf(8, 60 + i * 42, 304, 38, f'{"●" if aktiv else " "} {ssid[:20]:<21}{sig:>3}%',
                       lambda s=ssid: self.verbinde(s), px=12)
        self.knopf(8, 360, 148, 44, 'Neu suchen', lambda: self.zeige('wlan'), px=12)
        self.knopf(164, 360, 148, 44, 'Verwalten', lambda: self.programm('nm-connection-editor', True), px=12)

    def verbinde(self, ssid):
        self.meldung(f'Verbinde mit {ssid} …')
        code, out = sh('sudo', '-n', 'nmcli', '--wait', '20', 'device', 'wifi', 'connect', ssid, timeout=30)
        self.netz = wlan()
        self.zeige('wlan')
        self.meldung('Neues Netz: bitte über "Verwalten" mit Passwort anlegen.' if code else f'Verbunden mit {ssid}')

    # --- Modell-Auswahl (Z.ai Cloud-Modelle) -------------------------------
    def seite_modelle(self):
        """Listet alle verfuegbaren Cloud-Modelle und erlaubt Wechsel.
        Aktives Modell steht ganz oben mit gruenem Haken.
        Filter-Buttons oben fuer schnellen Zugriff auf Top-Familien.
        Quelle: Liste aus modelle.json, aktives aus model.json (vom Bot gepflegt)."""
        self.kopf('MODELLE')
        f = self.farben()
        # Filter-State
        filter_name = getattr(self, 'modell_filter', 'Alle')
        # Liste aus modelle.json, aktives aus model.json
        modelle = []
        aktives = ''
        try:
            data = json.load(open(os.path.expanduser('~/.config/pipix/modelle.json')))
            # Format kann String oder Dict {name, retired} sein
            for entry in data.get('modelle', []):
                if isinstance(entry, dict):
                    name = entry.get('name', '')
                    retired = entry.get('retired', False)
                    if retired:
                        continue  # retired Modelle ueberspringen
                    modelle.append(name)
                else:
                    modelle.append(entry)
        except Exception:
            pass
        try:
            aktives = json.load(open(os.path.expanduser('~/.config/pipix/model.json'))).get('name', '').strip()
        except Exception:
            pass
        if not modelle:
            modelle = ['glm-5.3-flash']
        if not aktives:
            aktives = 'glm-5.3-flash'
        # Filter-Buttons (Reihe 1) - 4 breitere Buttons fuer vollen Text
        filter_buttons = [('Alle', '#667380'), ('Deepseek', '#1a8a4f'), ('GLM', '#8c5ac8'),
                          ('Kimi', '#c85a0a')]
        btn_w = 76
        for i, (label, farbe) in enumerate(filter_buttons):
            aktiv = (label == filter_name)
            bg = farbe if aktiv else f['kachel']
            fg = '#ffffff' if aktiv else farbe
            self.knopf(8 + i * btn_w, 58, btn_w - 4, 28, label,
                       lambda l=label: self._modell_filter_setzen(l),
                       '✓' if aktiv else '', bg, 10)
        # Liste sortieren: Aktives oben, dann nach Filter
        if filter_name != 'Alle' and filter_name:
            modelle = [m for m in modelle if filter_name.lower() in m.lower()]
        if aktives in modelle:
            modelle = [aktives] + [m for m in modelle if m != aktives]
        # Liste rendern (max 7 sichtbar unter den Filtern, die bei y=58-86 sind)
        y = 96
        for name in modelle[:7]:
            ist_aktiv = (name == aktives)
            label = ('● ' if ist_aktiv else '○ ') + name
            farbe = '#1a8a4f' if ist_aktiv else '#8c5ac8'
            self.knopf(8, y, 304, 36, label,
                       lambda n=name: self._modell_waehlen(n),
                       '✓' if ist_aktiv else '', farbe, 12)
            y += 40
        self.text(160, 466, f'Aktiv: {aktives[:30]}  |  {len(modelle)} gefiltert',
                  10, f['soft'], 'center')

    def _modell_filter_setzen(self, name):
        """Setzt Filter-Familie und rendert die Seite neu."""
        self.modell_filter = name
        self.zeige('modelle')

    def _modell_waehlen(self, name):
        """Schreibt Modell-Wechsel nach model.json und gibt Feedback."""
        try:
            os.makedirs(os.path.expanduser('~/.config/pipix'), exist_ok=True)
            with open(os.path.expanduser('~/.config/pipix/model.json'), 'w') as f:
                json.dump({'name': name, 'ts': time.time()}, f)
        except Exception:
            pass
        # Avatar-Animation + Speech-Bubble
        self.spiele('happy')
        schreibe_state('happy', f'Modell: {name}', busy=False)
        self.meldung(f'Modell gewechselt: {name}')
        # Seite neu laden, damit Haken sichtbar
        self.zeige('modelle')

    # --- Voice (Push-to-Talk am USB-Mikro) -------------------------------
    def seite_voice(self):
        self.kopf('SPRICH MIT PIX')
        f = self.farben()
        # Hinweis-Text
        self.c.create_rectangle(8, 60, 312, 130, fill=f['kachel'], outline=f['linie'])
        self.text(160, 76, 'Sprich direkt ins Echo-Mikro', 14, f['ink'], 'center')
        self.text(160, 100, 'PIpix nimmt auf, transkribiert und antwortet.', 11, f['soft'],
                  'center', width=292, justify='center')
        self.text(160, 116, 'Oder tippe einfach den Avatar an.', 10, f['soft'],
                  'center', width=292, justify='center')
        # Aufnahme-Status
        self.voice_status = self.text(160, 150, '', 13, '#c85a0a', 'center')
        # Grosser Knopf — Items als Attribute speichern, damit Tag-Binding erhalten bleibt
        self.voice_btn_label = '●  AUFNAHME STARTEN'
        self.voice_btn_farbe = '#cc4040'
        self.voice_btn_aktion = self._voice_toggle
        self._voice_knopf_zeichnen()
        # Letzte Transkription
        self.c.create_line(0, 320, 320, 320, fill=f['linie'])
        self.text(160, 332, 'Letzte Eingabe:', 11, f['soft'], 'center')
        self.voice_text = self.text(160, 354, '(noch nichts aufgenommen)', 12, f['ink'], 'center', width=300)

    def _zeichne_mikro(self):
        """Zeichnet die Mikro-Schnellauswahl (oben mitte).
        Bei Aufnahme: Icon wird rot + blinkt zwischen ⏺ und ⏸,
        zusaetzlich blinkt ein roter Punkt rechts oben am Knopf."""
        f = self.farben()
        self.mikro_bg = self.c.create_rectangle(96, 6, 138, 48, outline='#1a8a4f', width=2, fill=f['kachel'], tags='mikro_quick')
        self.mikro_label = self.text(117, 27, '🎤', px=20, farbe='#1a8a4f', anker='center', tags='mikro_quick')
        # Roter Aufnahme-Punkt rechts oben am Knopf (blinkt spaeter)
        self.mikro_indikator = self.c.create_oval(132, 4, 144, 16, fill='#cc4040', outline='#ffffff', width=1, state='hidden', tags='mikro_quick')
        self.c.tag_bind('mikro_quick', '<Button-1>', lambda e: self._voice_toggle())

    def _zeichne_telegram(self):
        """Zeichnet den Telegram-Toggle (oben links neben Gehirn).
        AN = ✈ (Papierflieger/Telegram-Logo), AUS = ✕."""
        f = self.farben()
        self.tg_bg = self.c.create_rectangle(4, 6, 46, 48, outline='', width=2,
                                             fill=f['kachel'], tags='tg_quick')
        self.tg_label = self.c.create_text(25, 27, text='',  font=('DejaVu Sans Mono', -16, 'bold'),
                                           anchor='center', tags='tg_quick')
        self.c.tag_bind('tg_quick', '<Button-1>', lambda e: self._tg_toggle())
        self._tg_update()

    def _tg_toggle(self):
        """Wechselt den Telegram-Modus und aktualisiert die Anzeige."""
        jetzt_an = not telegram_modus()
        telegram_setzen(jetzt_an)
        self._tg_update()
        if jetzt_an:
            schreibe_state('happy', 'Telegram AN — Antworten gehen raus.', busy=False)
        else:
            schreibe_state('sleepy', 'Telegram AUS — nur hier auf dem Display.', busy=False)
        self.spiele('happy' if jetzt_an else 'sleepy')

    def _tg_update(self):
        self._kopf_update()

    def _mikro_icon_update(self):
        self._kopf_update()
    def _zeichne_brain(self):
        """Gehirn / Wissens-Save-Knopf (zwischen Telegram und Mikro)."""
        f = self.farben()
        self.brain_bg = self.c.create_rectangle(50, 6, 92, 48, outline='#8c5ac8', width=2, fill=f['kachel'], tags='brain_quick')
        # Versuche erst das Gehirn-Emoji mit emoji-faehiger Schriftart, sonst Sternchen
        self.brain_label = self.text(71, 27, '🧠', px=18, farbe='#8c5ac8', anker='center', tags='brain_quick')
        self.c.tag_bind('brain_quick', '<Button-1>', lambda e: self._brain_save())

    def _brain_save(self):
        """Startet asynchrones Backup, zeigt Ladebalken-Overlay auf der Startseite."""
        print('BRAIN-SAVE clicked', flush=True)
        if not wissens_save_async('manual'):
            print('backup schon am laufen', flush=True)
            self.spiele('surprised')
            return
        # Ladebalken-Overlay (kräftige Farben fuer Sichtbarkeit)
        self.brain_overlay_bg = self.c.create_rectangle(20, 130, 300, 240,
                                                       fill='#2a1f3d', outline='#a87ddc', width=3)
        self.brain_overlay_title = self.text(160, 148, '🧠 Wissen wird gespeichert', px=14, farbe='#ffd966', anker='center')
        self.brain_overlay_bar_bg = self.c.create_rectangle(40, 195, 280, 213, fill='#1a1226', outline='#a87ddc', width=1)
        self.brain_overlay_bar = self.c.create_rectangle(40, 195, 40, 213, fill='#a87ddc', outline='')
        self.brain_overlay_phase = self.text(160, 230, 'starte...', px=12, farbe='#d4c2ec', anker='center')
        print(f'overlay items: bg={self.brain_overlay_bg} title={self.brain_overlay_title} phase={self.brain_overlay_phase}', flush=True)
        # Items nach ganz oben
        for attr in ('brain_overlay_bg', 'brain_overlay_title',
                     'brain_overlay_bar_bg', 'brain_overlay_bar',
                     'brain_overlay_phase'):
            try:
                item_id = getattr(self, attr)
                self.c.tag_raise(item_id)
            except Exception:
                pass
        self._brain_overlay_tick()

    def _brain_overlay_tick(self):
        """Liest _backup_state und updated den Ladebalken. Versteckt Overlay wenn fertig."""
        state = _backup_state
        if state['running']:
            # Bar wachsen lassen
            fortschritt = max(0, min(1.0, state['progress']))
            try:
                self.c.coords(self.brain_overlay_bar, 40, 195, 40 + 240 * fortschritt, 210)
                self.c.itemconfigure(self.brain_overlay_phase, text=state['phase'])
            except Exception:
                pass
            self.root.after(150, self._brain_overlay_tick)
        else:
            # Fertig — Overlay 2s zeigen, dann weg
            try:
                self.c.coords(self.brain_overlay_bar, 40, 195, 280, 210)
                fertig_text = state.get('result') or state.get('phase', 'Fertig')
                self.c.itemconfigure(self.brain_overlay_phase,
                                     text='✓ ' + (state['phase'] if not state['result'] else 'gespeichert'))
                self.c.itemconfigure(self.brain_overlay_title, text='🧠 Gespeichert', fill='#1a8a4f')
            except Exception:
                pass
            # Brain-Icon kurz grün
            self.c.itemconfigure(self.brain_bg, outline='#1a8a4f')
            self.c.itemconfigure(self.brain_label, fill='#1a8a4f')
            self.root.after(2000, self._brain_overlay_weg)

    def _brain_overlay_weg(self):
        """Entfernt den Ladebalken-Overlay und setzt Brain-Farbe zurueck."""
        for attr in ('brain_overlay_bg', 'brain_overlay_title',
                     'brain_overlay_bar_bg', 'brain_overlay_bar',
                     'brain_overlay_phase'):
            try:
                self.c.delete(getattr(self, attr))
            except Exception:
                pass
        try:
            self.c.itemconfigure(self.brain_bg, outline='#8c5ac8')
            self.c.itemconfigure(self.brain_label, fill='#8c5ac8')
        except Exception:
            pass
        self.spiele('love')

    def _voice_knopf_zeichnen(self):
        """Zeichnet den grossen Voice-Knopf auf der Sprich-Seite mit stabilem Tag-Binding.
        Spätere Updates mutieren Label + Farbe via itemconfigure — kein Recreate."""
        f = self.farben()
        tag = 'voice_btn'
        self.c.create_rectangle(20, 180, 300, 300, fill=f['kachel'], outline=f['linie'],
                                width=2, tags=tag)
        self.voice_btn_rect_id = self.c.create_rectangle(20, 180, 300, 300,
                                                         fill=self.voice_btn_farbe,
                                                         outline='', width=0, tags=tag)
        self.voice_btn_text_id = self.c.create_text(160, 240, text=self.voice_btn_label,
                                                   fill='#ffffff', anchor='center',
                                                   font=('DejaVu Sans Mono', -16, 'bold'),
                                                   tags=tag)
        # Tap = Button-1 (Press). Touch-Screens emittieren sowohl Press als auch Release,
        # daher nur EINEN davon binden — sonst doppeltes Toggle.
        self.c.tag_bind(tag, '<Button-1>', lambda e: self._voice_toggle())

    def _voice_toggle(self):
        """Mikro-Taste oben: startet/stoppt die Memo-Aufnahme ueber das ECHO-Mikro.
        (Das USB-Mikro am Pi ist nicht mehr in Gebrauch.)"""
        laeuft = self._aufnahme_status() is not None
        aktion = 'stop' if laeuft else 'start'
        try:
            p = os.path.expanduser('~/.config/pipix/recorder.json')
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w') as f:
                json.dump({'action': aktion, 'ts': time.time()}, f)
        except Exception as e:
            return self.meldung(f'Fehler: {e}')
        self.spiele('surprised' if aktion == 'start' else 'happy')
        # Zustand wird vom Taktrhythmus aus recording.json nachgezogen
        self.root.after(500, self._mikro_icon_update)
        if aktion == 'start':
            self.root.after(1800, self._alexa_hinweis)

    def _mikro_icon_update(self):
        """Malt das Mikro-Icon je nach Aufnahmezustand (Echo-Stream)."""
        # Der Mikro-Knopf existiert nur auf Seiten, die ihn zeichnen. Fehlt er,
        # darf der Takt nicht mit AttributeError abbrechen (sonst Fehlerflut im Log).
        if getattr(self, 'mikro_label', None) is None or getattr(self, 'mikro_bg', None) is None:
            return
        aufnahme = self._aufnahme_status()
        if aufnahme is not None:
            self.c.itemconfigure(self.mikro_bg, outline='#cc4040', fill='#fff0f0')
            self.c.itemconfigure(self.mikro_label, text='⏺', fill='#cc4040')
            if getattr(self, 'mikro_indikator', None) is not None:
                self.c.itemconfigure(self.mikro_indikator, state='normal')
        else:
            f = self.farben()
            self.c.itemconfigure(self.mikro_bg, outline='#1a8a4f', fill=f['kachel'])
            self.c.itemconfigure(self.mikro_label, text='🎤', fill='#1a8a4f')
            if getattr(self, 'mikro_indikator', None) is not None:
                self.c.itemconfigure(self.mikro_indikator, state='hidden')

    def _mikro_blink_aus(self):
        """Stoppt das Blinken. Icon-Farbe und Punkt werden bereits in voice_stop zurueckgesetzt."""
        self._mikro_blink = False

    def _voice_button_update(self):
        """Mutiert Label + Farbe des bestehenden Knopfs (kein Recreate, Binding bleibt)."""
        if self.voice_btn_rect_id is None:
            return  # Knopf noch nicht gezeichnet (sollte nicht passieren)
        self.c.itemconfigure(self.voice_btn_rect_id, fill=self.voice_btn_farbe)
        self.c.itemconfigure(self.voice_btn_text_id, text=self.voice_btn_label)

    def _mikro_blink_tick(self):
        """Waehrend Aufnahme: roter Punkt blinkt + Mikro-Text wechselt zwischen ⏺ und ⏸."""
        if not getattr(self, '_mikro_blink', False):
            return
        try:
            # 1) roter Punkt: state togglen
            if getattr(self, 'mikro_indikator', None) is not None:
                aktuell = self.c.itemcget(self.mikro_indikator, 'state')
                self.c.itemconfigure(self.mikro_indikator, state='hidden' if aktuell == 'normal' else 'normal')
            # 2) Mikro-Text: zwischen ⏺ und ⏸ wechseln
            if getattr(self, 'mikro_label', None) is not None:
                aktuell_text = self.c.itemcget(self.mikro_label, 'text')
                self.c.itemconfigure(self.mikro_label, text='⏸' if aktuell_text == '⏺' else '⏺')
        except Exception:
            return
        self.root.after(500, self._mikro_blink_tick)


    def _terminal_wrap(self, text, breite, max_zeilen=2):
        """Einfaches Text-Wrapping. max_zeilen=None = unbegrenzt."""
        woerter = text.split()
        zeilen = []
        aktuell = ''
        for w in woerter:
            if not aktuell:
                aktuell = w
            elif len(aktuell) + 1 + len(w) <= breite:
                aktuell += ' ' + w
            else:
                zeilen.append(aktuell)
                aktuell = w
        if aktuell:
            zeilen.append(aktuell)
        return zeilen if max_zeilen is None else zeilen[:max_zeilen]  # max 2 Zeilen pro Eintrag


def _warte_auf_display(versuche=90, pause=1.0):
    """Nach einem Reboot ist der X-Server manchmal noch nicht da — dann wirft
    tk.Tk() 'couldn't connect to display'. Statt zu sterben (und ein leeres
    weisses Root-Fenster zu hinterlassen) warten wir darauf."""
    letzter = None
    for i in range(versuche):
        try:
            return tk.Tk(className='PIpix')
        except tk.TclError as e:
            letzter = e
            if i == 0:
                print('Display noch nicht bereit, warte ...', flush=True)
            time.sleep(pause)
    raise letzter


def main():
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind(('127.0.0.1', PORT))
    except OSError:
        socket.create_connection(('127.0.0.1', PORT), timeout=2).close()
        return
    srv.listen()
    srv.setblocking(False)
    root = _warte_auf_display()
    def schirm_wach():
        # Erst wenn die Anzeige steht (vorher liefe xset ins Leere) und immer wieder:
        # der Stromverwalter des Desktops schaltet das Abdunkeln sonst nachtraeglich ein.
        sh('xset', 's', 'off', '-dpms')
        root.after(120000, schirm_wach)
    schirm_wach()
    root.title('PIpix')
    root.geometry('320x480+0+0')
    root.attributes('-fullscreen', True)
    PIpix(root)

    def wecken():
        try:
            srv.accept()[0].close()
            root.deiconify()
            root.attributes('-fullscreen', True)
            root.lift()
        except BlockingIOError:
            pass
        root.after(500, wecken)
    wecken()
    root.mainloop()


if __name__ == '__main__':
    main()
