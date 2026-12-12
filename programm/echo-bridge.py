#!/usr/bin/env python3
"""PIpix Echo-Bridge: Echo Dot 2 (echo-dot-assist, ESPHome) als Sprachgeraet.

Pipeline:
  Echo-Wake-Word -> Mikro-Audio ueber ESPHome-API -> Vosk (lokal, 16 kHz)
  -> PIpix-Bot (ueber die Inbox/state.json, gleicher Agent wie Telegram)
  -> espeak-ng TTS -> Audio zurueck an den Echo-Lautsprecher.

Der Echo ist im ESPHome-Modus (hassmic -P esphome, Port 26053).
Dieses Skript verbindet sich als "Home Assistant" und uebernimmt den Voice-Flow.

Start:  python3 echo-bridge.py [-v]
"""
import argparse, array, asyncio, io, json, logging, math, os, re, shutil, socket, struct, subprocess, sys, tempfile, time, uuid, wave

from aioesphomeapi import APIClient, VoiceAssistantEventType
from aiohttp import web

import wecker

LOG = logging.getLogger('echo-bridge')

def _echo_konfig():
    """Adresse aus ~/.config/pipix/echo.json, sonst Vorgabe."""
    try:
        import json as _json
        with open(os.path.expanduser('~/.config/pipix/echo.json')) as f:
            d = _json.load(f)
        return str(d.get('host') or '').strip(), int(d.get('port') or 26053)
    except Exception:
        return '', 26053


_host, _port = _echo_konfig()
ECHO_HOST = os.environ.get('ECHO_HOST') or _host
ECHO_PORT = int(os.environ.get('ECHO_PORT') or _port)
ECHO_PSK = os.environ.get('ECHO_KEY') or None

MIC_RATE = 16000                 # was der Echo liefert: 16 kHz, 16 bit, mono
MIC_WIDTH = 2
MIC_CHANNELS = 1
MEMO_MIC = os.environ.get('PIPIX_MEMO_MIC', 'plughw:1,0')  # (nicht mehr genutzt)
RING_KEY = int(os.environ.get('PIPIX_RING_KEY', '52'))       # Light-Entity "Light ring"
# Ring = Zustandsanzeige. Ohne Ring weiss man nicht, ob das Geraet zuhoert.
RING_FARBEN = {
    'gruen': (0.0, 1.0, 0.0),    # Memo-Aufnahme laeuft
    'blau': (0.0, 0.45, 1.0),    # Frage: wir hoeren zu
    'rot': (1.0, 0.0, 0.0),      # Fehler
}
MAX_TURN_SEKUNDEN = float(os.environ.get('PIPIX_MAX_TURN', '600'))   # 10 min Notbremse
STILLE_MS = int(os.environ.get('PIPIX_STILLE_MS', '2500'))           # 2,5 s Pause beendet
STILLE_SCHWELLE = int(os.environ.get('PIPIX_STILLE_RMS', '200'))     # RMS-Schwelle
MIN_SPRACHZEIT_S = 1.0           # erst ab so viel erkannter Sprache darf Stille abbrechen
PIPIX_TIMEOUT = float(os.environ.get('PIPIX_TIMEOUT', '180'))        # Agent darf laenger denken
VOICE_TIMEOUT = float(os.environ.get('PIPIX_VOICE_TIMEOUT', '45'))    # Sprachauftraege: kurz halten
FILLER_NACH_S = float(os.environ.get('PIPIX_FILLER_AB', '8'))       # ab hier kurz quittieren
FILLER_TEXT = os.environ.get('PIPIX_FILLER', 'Moment, ich schaue nach.')
SPRACH_MAX = int(os.environ.get('PIPIX_SPRACH_MAX', '340'))          # max. Zeichen einer gesprochenen Antwort
TRANSKRIPT_DIR = os.path.expanduser('~/.config/pipix/transkripte')
RECORDING_FILE = os.path.expanduser('~/.config/pipix/recording.json')
RECORDER_FILE = os.path.expanduser('~/.config/pipix/recorder.json')
LETZTES_MEMO_FILE = os.path.expanduser('~/.config/pipix/letztes_memo.json')
ANSAGE_FILE = os.path.expanduser('~/.config/pipix/ansage.json')   # Bot -> Echo: kurz vorlesen
# Wake-Woerter fuer den Dauer-Stream-Modus (-w remote). Vosk-Keyword-Spotting.
WAKE_WOERTER = tuple(w.strip().lower() for w in
                     os.environ.get('PIPIX_WAKE', 'alexa').split(',') if w.strip())
WAKE_MIN_CONF = float(os.environ.get('PIPIX_WAKE_CONF', '0.85'))  # Mindest-Konfidenz
# Grosses Vokabular fuer die Wake-Word-Erkennung. WICHTIG: eine Mini-Grammatik
# mit nur ["alexa", "[unk]"] zwingt Vosk, JEDES Wort zu "alexa" zu machen.
# Mit vielen Alltagsworten wird normale Sprache korrekt abgebildet.
WAKE_VOKABULAR = """alexa ich du er sie es wir ihr das der die den dem des ein eine einen
und oder aber nicht kein ja nein ist sind war bin bist hat haben hatte wird werden
kann kannst koennen muss muessen will wollen soll sollen mag moechte
heute morgen gestern jetzt gleich spaeter bitte danke hallo tschuess
wie was wo wann warum wer welcher welche welches
hier dort oben unten links rechts vorn hinten
gut schlecht schoen schnell langsam gross klein viel wenig mehr weniger
mir dich sich uns euch mein dein sein unser euer
gehen kommen machen tun sagen sehen hoeren sprechen lesen schreiben
kaufen verkaufen essen trinken schlafen arbeiten spielen lernen
wetter zeit tag nacht stunde minute uhr haus auto telefon computer
eins zwei drei vier fuenf sechs sieben acht neun zehn
okay alles etwas nichts schon noch auch nur sehr ganz
memo notiz erinnere merke schreibe test problem frage antwort""".split()
MEMO_MAX_MINUTEN = float(os.environ.get('PIPIX_MEMO_MINUTEN', '30'))  # Notbremse
MAX_FRAGE_SEKUNDEN = float(os.environ.get('PIPIX_MAX_FRAGE', '30'))   # Wake-Frage-Notbremse

INBOX = os.path.expanduser('~/.config/pipix/inbox')
STATE = os.path.expanduser('~/.config/pipix/state.json')
SPRACHE = os.environ.get('PIPIX_SPRACHE', 'de')
GESCHWINDIGKEIT = os.environ.get('PIPIX_TTS_TEMPO', '150')
DEEPGRAM_STIMME = os.environ.get('PIPIX_DG_VOICE', 'aura-2-aurelia-de')
DEEPGRAM_KEY_DATEI = os.path.expanduser('~/.config/pipix/deepgram.key')
TTS_RATE = int(os.environ.get('PIPIX_TTS_RATE', '48000'))  # was der Echo-MediaPlayer kann
MEDIA_PORT = int(os.environ.get('PIPIX_MEDIA_PORT', '8099'))
MEDIA_KEY = int(os.environ.get('PIPIX_MEDIA_KEY', '1'))       # MediaPlayer-Entity-Key
PI_IP = os.environ.get('PIPIX_PI_IP', '')                     # wird sonst ermittelt


# --- STT (Vosk, lokal) ------------------------------------------------------
def _rms(pcm: bytes) -> int:
    """Einfacher Pegel eines 16-bit-PCM-Blocks."""
    n = len(pcm) // 2
    if n == 0:
        return 0
    proben = struct.unpack('<' + 'h' * n, pcm[:n * 2])
    summe = sum(x * x for x in proben)
    return int((summe / n) ** 0.5)


def transkribiere(pcm: bytes) -> str:
    """Roh-PCM (16 kHz, 16 bit, mono) zu Text.
    Reihenfolge: Deepgram (schnell, genau, Cloud) -> Vosk (lokal, Fallback).
    Gibt (text, engine) zurueck.
    """
    if len(pcm) < MIC_RATE // 2:  # unter 0.25 s ist nichts Sinnvolles drin
        return ''
    os.environ.setdefault('VOSK_LOG_LEVEL', '-1')
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import voice as vox
    try:
        from vosk import SetLogLevel
        SetLogLevel(-1)
    except Exception:
        pass
    wav = tempfile.NamedTemporaryFile(suffix='.wav', delete=False).name
    try:
        with wave.open(wav, 'wb') as w:
            w.setnchannels(MIC_CHANNELS)
            w.setsampwidth(MIC_WIDTH)
            w.setframerate(MIC_RATE)
            w.writeframes(pcm[: len(pcm) // 2 * 2])
        # 1) Deepgram (schnell + genau)
        deepgram_erreichbar = False
        try:
            t = vox.transkribiere_deepgram(wav, content_type='audio/wav')
            deepgram_erreichbar = True
            if t:
                LOG.debug('Deepgram: %r', t)
                return t
        except Exception as e:
            LOG.debug('Deepgram-Fehler: %s', e)
        # 2) Vosk nur, wenn Deepgram nicht erreichbar war ODER das Audio
        #    tatsaechlich Sprache enthaelt. Sonst halluziniert Vosk Woerter
        #    in Stille (z.B. "picks").
        if deepgram_erreichbar and _rms(pcm) < STILLE_SCHWELLE:
            LOG.debug('Deepgram leer + Stille -> kein Vosk-Fallback')
            return ''
        t = vox.transkribiere_wav_vosk(wav)
        LOG.debug('Vosk: %r', t)
        return t
    finally:
        try:
            os.unlink(wav)
        except Exception:
            pass


def vosk_warmup() -> None:
    """Laedt das Vosk-Modell vorab, damit der erste Turn nicht 15s wartet."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import voice as vox
        from vosk import SetLogLevel
        SetLogLevel(-1)
        vox._lade_recognizer()
        LOG.info('Vosk-Modell vorgeladen')
    except Exception as e:
        LOG.warning('Vosk-Warmup fehlgeschlagen: %s', e)


# --- TTS -------------------------------------------------------------------
def tts_pcm(text: str, rate: int = TTS_RATE) -> bytes:
    """Text -> Roh-PCM (rate, 16 bit, mono) via espeak-ng + ffmpeg."""
    text = (text or '').strip()
    if not text:
        return b''
    # Markdown-Reste weg, damit nicht "Stern Stern" vorgelesen wird
    for weg in ('**', '##', '`', '*', '_', '|', '---', '→'):
        text = text.replace(weg, ' ')
    text = ' '.join(text.split())[:800]
    wav = tempfile.NamedTemporaryFile(suffix='.wav', delete=False).name
    try:
        subprocess.run(['espeak-ng', '-v', SPRACHE, '-s', GESCHWINDIGKEIT, '-w', wav, text],
                       check=True, capture_output=True, timeout=60)
        if shutil.which('ffmpeg'):
            r = subprocess.run(['ffmpeg', '-v', 'error', '-i', wav,
                                '-ar', str(rate), '-ac', '1', '-f', 's16le', '-'],
                               capture_output=True, timeout=60)
            if r.returncode == 0:
                return r.stdout
        # Fallback: WAV direkt (nur wenn Rate schon passt)
        with wave.open(wav) as w:
            if w.getframerate() == rate and w.getnchannels() == 1 and w.getsampwidth() == 2:
                return w.readframes(w.getnframes())
        return b''
    finally:
        try:
            os.unlink(wav)
        except Exception:
            pass


def bereinige_fuer_sprache(text: str, max_zeichen: int = 0) -> str:
    """Aus einer Chat-Antwort eine vorlesbare Fassung machen.

    Tabellen, Code, Pfade und URLs sind gesprochen unbrauchbar -> raus, nicht nur
    Zeichen loeschen (sonst wird aus einer Statustabelle Wortmuell wie
    'Metrik Wert Bewertung CPU-Last 0.96'). Danach hart kuerzen, aber an der
    Satzgrenze — kein Abbruch mitten im Wort. 340 Zeichen ~ 20 s Sprache."""
    grenze = max_zeichen or SPRACH_MAX
    zeilen = []
    for z in (text or '').replace('\r', '').split('\n'):
        z = z.strip()
        if not z:
            continue
        # Tabellenzeilen und Trennlinien: gesprochen wertlos
        if z.count('|') >= 2 or (z and set(z) <= set('-|: ')):
            continue
        z = re.sub(r'^[-*•>]+\s*', '', z)                 # Aufzaehlungszeichen
        z = re.sub(r'^\d+[.)]\s*', '', z)                 # Nummerierung
        z = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', z)   # Links -> Linktext
        z = re.sub(r'https?://\S+', '', z)               # URLs raus
        z = z.replace('`', '').replace('**', '').replace('##', '')
        z = z.replace('*', '').replace('_', ' ').replace('#', '')
        z = re.sub(r'\s+', ' ', z).strip()
        if z:
            zeilen.append(z)
    t = re.sub(r'\s+', ' ', ' '.join(zeilen)).strip()
    if len(t) <= grenze:
        return t
    teil = t[:grenze]
    schnitt = max(teil.rfind('. '), teil.rfind('! '), teil.rfind('? '))
    if schnitt >= grenze * 0.4:
        return teil[:schnitt + 1].strip()
    schnitt = teil.rfind(' ')
    return (teil[:schnitt] if schnitt > 0 else teil).strip()


# --- Media-Server (der Echo holt die TTS-Datei per HTTP) -------------------
def _chime_wav(anzahl: int = 2, rate: int = 0) -> bytes:
    """Kurzer Wecker-Ton als WAV (Sinus-Biep mit weicher Huellkurve).
    Wird gebraucht, damit ein Wecker nicht nur spricht, sondern auch auffaellt."""
    rate = rate or TTS_RATE
    ton, pause = 0.18, 0.12
    pcm = array.array('h')
    for _ in range(max(1, anzahl)):
        n = int(rate * ton)
        for i in range(n):
            huelle = math.sin(math.pi * i / n)   # ohne Huelle knackt es hoerbar
            pcm.append(int(11000 * huelle * math.sin(2 * math.pi * 880 * i / rate)))
        pcm.extend(array.array('h', bytes(2 * int(rate * pause))))
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


class MediaServer:
    """Minimaler HTTP-Server, der die TTS-WAVs fuer den Echo-MediaPlayer bereitstellt."""

    def __init__(self):
        self.dateien: dict[str, bytes] = {}
        self._runner = None

    async def _handle(self, request):
        name = request.match_info.get('name', '')
        daten = self.dateien.get(name)
        if daten is None:
            return web.Response(status=404, text='not found')
        # nach dem Abholen wieder loeschen (kein Speicherwachstum)
        return web.Response(body=daten, content_type='audio/wav',
                            headers={'Cache-Control': 'no-store'})

    async def start(self):
        app = web.Application()
        app.router.add_get('/{name}', self._handle)
        self._runner = web.AppRunner(app, access_log=None)
        await self._runner.setup()
        site = web.TCPSite(self._runner, '0.0.0.0', MEDIA_PORT)
        await site.start()
        LOG.info('Media-Server auf Port %d', MEDIA_PORT)

    def bereitstellen(self, daten: bytes, endung='.wav') -> str:
        name = f'tts-{uuid.uuid4().hex[:8]}{endung}'
        self.dateien[name] = daten
        # alte Dateien wegraeumen (max 10 behalten)
        if len(self.dateien) > 10:
            for alt in list(self.dateien)[:-10]:
                self.dateien.pop(alt, None)
        return name


def _deepgram_key() -> str:
    try:
        with open(DEEPGRAM_KEY_DATEI) as f:
            return f.read().strip()
    except Exception:
        return ''


def _wav_korrigieren(daten: bytes, rate: int, kanaele: int = 1) -> bytes:
    """Deepgram liefert streaming-WAV mit Platzhalter-Laenge im Header.
    Schneidet die PCM-Daten heraus und schreibt einen korrekten WAV-Header."""
    idx = daten.find(b'data')
    pcm = daten[idx + 8:] if idx >= 0 else daten
    pcm = pcm[: len(pcm) // 2 * 2]
    import io
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setnchannels(kanaele)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return out.getvalue()


def tts_deepgram(text: str, rate: int = TTS_RATE) -> bytes:
    """Text -> WAV via Deepgram Aura (neuronale deutsche Stimme)."""
    key = _deepgram_key()
    if not key:
        return b''
    import urllib.parse, urllib.request
    url = ('https://api.deepgram.com/v1/speak?' + urllib.parse.urlencode({
        'model': DEEPGRAM_STIMME, 'encoding': 'linear16',
        'sample_rate': str(rate), 'container': 'wav'}))
    daten = json.dumps({'text': text}).encode()
    req = urllib.request.Request(url, daten, {
        'Authorization': 'Token ' + key, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            roh = r.read()
        return _wav_korrigieren(roh, rate)
    except Exception as e:
        LOG.warning('Deepgram-TTS-Fehler: %s', e)
        return b''


def _zerlege_in_stuecke(text: str, max_len: int = 1500) -> list[str]:
    """Teilt Text an Satzgrenzen in Stuecke <= max_len (Deepgram-Limit pro Request)."""
    import re as _re
    saetze = _re.split(r'(?<=[.!?:])\s+', text)
    stuecke: list[str] = []
    aktuell = ''
    for satz in saetze:
        satz = satz.strip()
        if not satz:
            continue
        # Einzelner Satz zu lang -> hart trennen
        while len(satz) > max_len:
            if aktuell:
                stuecke.append(aktuell)
                aktuell = ''
            stuecke.append(satz[:max_len])
            satz = satz[max_len:]
        if not aktuell:
            aktuell = satz
        elif len(aktuell) + 1 + len(satz) <= max_len:
            aktuell += ' ' + satz
        else:
            stuecke.append(aktuell)
            aktuell = satz
    if aktuell:
        stuecke.append(aktuell)
    return stuecke or [text]


def _wav_zusammenfuegen(teile: list[bytes], rate: int, kanaele: int = 1) -> bytes:
    """Mehrere WAV-Bytes zu einem WAV zusammenfuegen (PCM aneinanderhaengen)."""
    import io
    pcm = bytearray()
    for teil in teile:
        idx = teil.find(b'data')
        roh = teil[idx + 8:] if idx >= 0 else teil
        pcm.extend(roh[: len(roh) // 2 * 2])
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setnchannels(kanaele)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(pcm))
    return out.getvalue()


# --- TTS als WAV fuer den MediaPlayer --------------------------------------
def tts_wav(text: str, rate: int = TTS_RATE) -> bytes:
    """Text -> WAV-Bytes (rate, mono, 16 bit).
    Volle Antwort, beliebig lang: Deepgram Aura in Stuecken (Zeichenlimit),
    Audio wird zusammengefuegt. Fallback: espeak-ng."""
    text = (text or '').strip()
    if not text:
        return b''
    try:
        import sprechtext
        text = sprechtext.fuer_sprache(text) or text
    except Exception as e:
        LOG.warning('Sprechtext-Aufbereitung fehlgeschlagen: %s', e)
        for weg in ('**', '##', '`', '*', '_', '|', '---', '→'):
            text = text.replace(weg, ' ')
    text = ' '.join(text.split())
    # 1) Deepgram Aura (beste Qualitaet) — in Stuecken fuer beliebige Laenge
    stuecke = _zerlege_in_stuecke(text, 1500)
    LOG.info('TTS: %d Zeichen in %d Stueck(en)', len(text), len(stuecke))
    wav_teile = []
    for i, st in enumerate(stuecke):
        w = tts_deepgram(st, rate)
        if w:
            wav_teile.append(w)
        else:
            LOG.warning('Deepgram-Stueck %d/%d fehlgeschlagen', i + 1, len(stuecke))
    if wav_teile:
        gesamt = _wav_zusammenfuegen(wav_teile, rate)
        LOG.debug('TTS: Deepgram %s, %d KB gesamt', DEEPGRAM_STIMME, len(gesamt) // 1024)
        return gesamt
    # 2) espeak-ng (Fallback, robotisch aber immer da)
    roh = tempfile.NamedTemporaryFile(suffix='.wav', delete=False).name
    ziel = tempfile.NamedTemporaryFile(suffix='.wav', delete=False).name
    try:
        subprocess.run(['espeak-ng', '-v', SPRACHE, '-s', GESCHWINDIGKEIT, '-w', roh, text],
                       check=True, capture_output=True, timeout=60)
        if not shutil.which('ffmpeg'):
            return b''
        r = subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', roh,
                            '-ar', str(rate), '-ac', '1', '-c:a', 'pcm_s16le', ziel],
                           capture_output=True, timeout=60)
        if r.returncode != 0:
            LOG.warning('ffmpeg-Fehler: %s', r.stderr[:200])
            return b''
        with open(ziel, 'rb') as f:
            return f.read()
    finally:
        for p in (roh, ziel):
            try:
                os.unlink(p)
            except Exception:
                pass


# --- Agent -----------------------------------------------------------------
async def frage_pipix(text: str, timeout: float = None, on_warten=None) -> str:
    """Schickt den Text in die Bot-Inbox und wartet auf die Antwort in state.json.

    Dauert es laenger als FILLER_NACH_S, wird einmal kurz quittiert (on_warten),
    damit keine Stille entsteht. Laeuft das Zeitbudget ab, kommt ein ehrlicher
    Satz statt eines stummen Abbruchs."""
    timeout = PIPIX_TIMEOUT if timeout is None else timeout
    os.makedirs(INBOX, exist_ok=True)
    t0 = time.time()
    with open(os.path.join(INBOX, f'{time.time_ns()}.txt'), 'w') as f:
        # [voice] sagt dem Bot: die Antwort wird vorgelesen -> kurz und sprechbar.
        f.write('[voice] ' + text)
    LOG.info('an PIpix: %r (Budget %.0fs)', text, timeout)
    quittiert = False
    while time.time() - t0 < timeout:
        if on_warten and not quittiert and time.time() - t0 >= FILLER_NACH_S:
            quittiert = True
            LOG.info('Quittung nach %.1fs: %r', time.time() - t0, FILLER_TEXT)
            try:
                await on_warten(FILLER_TEXT)
            except Exception as e:
                LOG.warning('Quittung fehlgeschlagen: %s', e)
        await asyncio.sleep(0.4)
        try:
            with open(STATE) as f:
                st = json.load(f)
        except Exception:
            continue
        if float(st.get('ts', 0)) > t0 and not st.get('busy'):
            antwort = str(st.get('text') or '').strip()
            if antwort:
                LOG.info('PIpix antwortet in %.1fs: %r', time.time() - t0, antwort[:120])
                return antwort
    LOG.warning('PIpix-Budget nach %.0fs erschoepft', timeout)
    return 'Ich bin noch dran. Sobald ich fertig bin, sage ich dir Bescheid.'


# --- Bridge ----------------------------------------------------------------
class EchoBridge:
    def __init__(self, args):
        self.a = args
        self.cli: APIClient | None = None
        self.media = MediaServer()
        self.pi_ip = PI_IP or self._eigene_ip()
        self.puffer = bytearray()
        self.start_evt = asyncio.Event()
        self.stop_evt = asyncio.Event()
        self.sprache_begonnen = False
        self.letzte_sprache = 0.0
        self.sprach_zeit = 0.0
        self._letzter_status = 0.0
        self.wake_word = ''
        self.turn: asyncio.Task | None = None
        self.spielt_bis = 0.0
        # --- Memo-Rekorder (Taste auf dem Display) ---
        self.memo_aktiv = False
        self.memo_puffer = bytearray()
        self.memo_start = 0.0
        self.memo_letzter_ton = 0.0
        self.memo_datei = ''
        # --- Dauer-Stream-Modus (-w remote): eigene Wake-Word-Erkennung ---
        self.stream_modus = False      # True wenn handle_start ohne Wake-Word kam
        self.frage_aktiv = False
        self.frage_puffer = bytearray()
        self.frage_start = 0.0
        self.wake_rec = None
        self._wake_letzte = 0.0

    @staticmethod
    def _eigene_ip() -> str:
        """Eigene WLAN-IP ermitteln (der Echo muss sie erreichen koennen)."""
        try:
            out = subprocess.run(['hostname', '-I'], capture_output=True, text=True, timeout=5).stdout
            for ip in out.split():
                if ip.count('.') == 3 and not ip.startswith(('127.', '10.55.0.')):   # nicht das Pi-Kabel
                    return ip
        except Exception:
            pass
        return '127.0.0.1'

    def _ip_auffrischen(self) -> None:
        """Nach jedem Verbinden die Adresse nehmen, ueber die der Echo erreicht wird.
        Beim Booten ist das WLAN oft noch nicht da (sonst bliebe 127.0.0.1 stehen)."""
        if PI_IP:
            return
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((ECHO_HOST, 9))
                ip = s.getsockname()[0]
        except OSError:
            ip = self._eigene_ip()
        if ip != self.pi_ip:
            self.pi_ip = ip
            LOG.info('eigene IP fuer Media-URL jetzt: %s:%d', ip, MEDIA_PORT)

    # --- ESPHome-Callbacks -------------------------------------------------
    @staticmethod
    def _memo_speichern(text: str, dauer: float = 0.0) -> None:
        """Jedes gesprochene Transkript ins Tagesprotokoll schreiben.
        Datei: ~/.config/pipix/transkripte/JJJJ-MM-TT.md (anlegen wenn noetig)."""
        try:
            os.makedirs(TRANSKRIPT_DIR, exist_ok=True)
            tag = time.strftime('%Y-%m-%d')
            pfad = os.path.join(TRANSKRIPT_DIR, f'{tag}.md')
            neu = not os.path.exists(pfad)
            with open(pfad, 'a') as f:
                if neu:
                    f.write(f'# Transkripte {tag}\n\n')
                f.write(f'## {time.strftime("%H:%M:%S")} ({dauer:.0f}s Audio)\n\n{text}\n\n')
            LOG.info('Memo gespeichert: %s', pfad)
        except Exception as e:
            LOG.warning('Memo konnte nicht gespeichert werden: %s', e)

    async def handle_start(self, conversation_id, flags, audio_settings, wake_word_phrase):
        self.wake_word = wake_word_phrase or ''
        if self.memo_aktiv and wake_word_phrase:
            # Weckwort waehrend eines Memos oeffnet nur das Mikro, keine zusaetzliche Frage
            self._ring('gruen')
            LOG.info('Memo: Mikrofon offen (%s)', wake_word_phrase)
            return 0
        if not wake_word_phrase:
            # Kein Wake-Word -> Dauer-Stream-Modus (-w remote). Der Echo schickt
            # von jetzt an permanent sein Mikrofon; wir erkennen "alexa/pix" selbst.
            self.stream_modus = True
            LOG.info('Dauer-Stream-Modus aktiv — Wake-Woerter: %s', ', '.join(WAKE_WOERTER))
            self._wake_rec_neu()
            return 0
        # Klassischer Weg: Echo hat das Wake-Word erkannt (Amazon-Engine)
        self.puffer.clear()
        self.stop_evt.clear()
        self.sprache_begonnen = False
        self.letzte_sprache = 0.0
        self.sprach_zeit = 0.0
        self._letzter_status = 0.0
        self._ring('blau', 0.9)   # sofort sichtbar: wir hoeren zu
        self.start_evt.set()
        LOG.info('Wake-Word: %s (conv=%s)', wake_word_phrase, conversation_id)
        return 0  # 0 = Audio kommt ueber diese API-Verbindung

    def _wake_rec_neu(self):
        """Frischer Vosk-Recognizer mit Mini-Grammatik fuer das Keyword-Spotting.
        Nutzt das bereits geladene Modell (kein zweiter 160-MB-Lader)."""
        try:
            from vosk import KaldiRecognizer, SetLogLevel
            SetLogLevel(-1)
            import voice as vox
            modell = vox.lade_modell()
            vokab = sorted(set(WAKE_VOKABULAR) | set(WAKE_WOERTER))
            grammatik = json.dumps(vokab + ['[unk]'])
            self.wake_rec = KaldiRecognizer(modell, MIC_RATE, grammatik)
            self.wake_rec.SetWords(True)   # liefert Wort-Konfidenzen
        except Exception as e:
            LOG.warning('Wake-Word-Erkennung nicht verfuegbar: %s', e)
            self.wake_rec = None

    def _status(self, art: str, sekunden: float = 0.0, pegel: float = 0.0, mikro: bool = True) -> None:
        """Kurzstatus fuers Display schreiben (art: memo|transkribiere|frage|idle).
        pegel = aktueller Mikrofon-Pegel 0..100 (fuer die Pegelanzeige)."""
        try:
            with open(RECORDING_FILE, 'w') as f:
                json.dump({'recording': art != 'idle', 'art': art,
                           'seconds': round(sekunden, 1),
                           'pegel': round(max(0.0, min(100.0, pegel)), 0),
                           'mikro': mikro,
                           'ts': time.time()}, f)
        except Exception:
            pass

    async def handle_audio(self, data, conversation_id):
        jetzt = time.time()

        # ---------- 1) Memo-Aufnahme (Taste auf dem Display) ----------
        if self.memo_aktiv:
            self.memo_puffer.extend(data)
            self.memo_letzter_ton = jetzt
            if jetzt - self._letzter_status >= 0.35:
                self._letzter_status = jetzt
                sek = len(self.memo_puffer) / (MIC_RATE * MIC_WIDTH)
                # Pegel auf 0..100 normieren (RMS 0..~8000 bei Sprache)
                pegel = min(100.0, _rms(data) / 60.0)
                self._status('memo', sek, pegel)
                if sek >= MEMO_MAX_MINUTEN * 60:
                    LOG.info('Memo-Notbremse nach %.0f min', MEMO_MAX_MINUTEN)
                    asyncio.create_task(self.memo_stoppe())
            return

        # ---------- 2) Dauer-Stream: Wake-Word selbst erkennen ----------
        if self.stream_modus:
            if not self.frage_aktiv:
                if self.wake_rec is None:
                    return
                if not self.wake_rec.AcceptWaveform(data):
                    return   # Partial-Ergebnisse ignorieren (keine Konfidenz!)
                r = json.loads(self.wake_rec.Result())
                self._wake_rec_neu()
                worte = r.get('result', []) or []
                treffer = False
                # Streng: das Keyword muss das ERSTE Wort sein und die
                # Aeusserung darf hoechstens 2 Woerter haben ("alexa" / "hey alexa").
                # Damit fallen Saetze durch, in denen "alexa" irgendwo vorkommt.
                if 1 <= len(worte) <= 2:
                    w0 = worte[0]
                    wort = (w0.get('word') or '').lower()
                    conf = float(w0.get('conf') or 0.0)
                    if wort in WAKE_WOERTER and conf >= WAKE_MIN_CONF:
                        LOG.info('Wake-Word %r (Konfidenz %.2f, %d Wort(e))', wort, conf, len(worte))
                        treffer = True
                    elif wort in WAKE_WOERTER:
                        LOG.debug('Wake-Word %r verworfen (Konfidenz %.2f < %.2f)',
                                  wort, conf, WAKE_MIN_CONF)
                elif any((w.get('word') or '').lower() in WAKE_WOERTER for w in worte):
                    LOG.debug('Wake-Word in langem Satz ignoriert (%d Woerter)', len(worte))
                if treffer:
                    self._ring('blau', 0.9)
                    self.frage_aktiv = True
                    self.frage_start = jetzt
                    self.frage_puffer.clear()
                    self.sprache_begonnen = True
                    self.sprach_zeit = 0.0
                    self.letzte_sprache = jetzt
                    self._status('frage', 0.0)
                return
            # laufende Frage: Audio sammeln + Stille-Erkennung
            self.frage_puffer.extend(data)
            rms = _rms(data)
            dauer = len(data) / (MIC_RATE * MIC_WIDTH)
            if rms >= STILLE_SCHWELLE:
                self.sprache_begonnen = True
                self.letzte_sprache = jetzt
                self.sprach_zeit += dauer
            elif (self.sprach_zeit >= MIN_SPRACHZEIT_S
                  and (jetzt - self.letzte_sprache) * 1000 >= STILLE_MS):
                self.frage_aktiv = False
                pcm = bytes(self.frage_puffer)
                self.frage_puffer.clear()
                self._status('idle')
                LOG.info('Frage fertig: %.1fs Audio (%.1fs Sprache)',
                         len(pcm) / (MIC_RATE * MIC_WIDTH), self.sprach_zeit)
                self._wake_rec_neu()   # Recognizer zuruecksetzen, sonst Fehlausloeser
                asyncio.create_task(self._frage_verarbeiten(pcm))
            elif jetzt - self.frage_start > MAX_FRAGE_SEKUNDEN:
                # Fehlausloeser oder niemand spricht -> verwerfen
                self.frage_aktiv = False
                self.frage_puffer.clear()
                self._status('idle')
                self._ring(None)
                LOG.info('Frage verworfen (%.0fs ohne Ergebnis)', MAX_FRAGE_SEKUNDEN)
                self._wake_rec_neu()
            return

        # ---------- 3) Klassischer Weg (Echo-Wake-Word) ----------
        self.puffer.extend(data)
        rms = _rms(data)
        dauer = len(data) / (MIC_RATE * MIC_WIDTH)
        if rms >= STILLE_SCHWELLE:
            self.sprache_begonnen = True
            self.letzte_sprache = jetzt
            self.sprach_zeit += dauer
        elif self.sprache_begonnen:
            if (self.sprach_zeit >= MIN_SPRACHZEIT_S
                    and (jetzt - self.letzte_sprache) * 1000 >= STILLE_MS):
                if not self.stop_evt.is_set():
                    LOG.info('Stille nach %.1fs Sprache (%.1fs Pause) — Turn beendet',
                             self.sprach_zeit, jetzt - self.letzte_sprache)
                    self.stop_evt.set()
        if jetzt - self._letzter_status >= 2.0:
            self._letzter_status = jetzt
            self._status('frage', len(self.puffer) / (MIC_RATE * MIC_WIDTH))

    async def _frage_verarbeiten(self, pcm: bytes):
        """Eine per lokalem Wake-Word erkannte Frage durch die Pipeline schicken."""
        try:
            await self.verarbeite(pcm)
        except Exception as e:
            LOG.exception('Frage-Verarbeitung fehlgeschlagen: %s', e)
        finally:
            self._ring(None)

    # --- Memo-Rekorder -----------------------------------------------------
    async def recorder_watch(self):
        """Beobachtet recorder.json (Taste auf dem Display) und startet/stoppt Memos."""
        # Beim Start die zuletzt gespeicherte Aktion als "gesehen" markieren —
        # sonst wiederholt ein Neustart die letzte Aktion (z.B. eine alte Aufnahme).
        letzter_ts = 0.0
        try:
            with open(RECORDER_FILE) as f:
                letzter_ts = float(json.load(f).get('ts', 0))
        except Exception:
            pass
        while True:
            await asyncio.sleep(0.4)
            try:
                with open(RECORDER_FILE) as f:
                    d = json.load(f)
            except Exception:
                continue
            ts = float(d.get('ts', 0))
            if ts <= letzter_ts:
                continue
            letzter_ts = ts
            aktion = str(d.get('action') or '')
            if aktion == 'start' and not self.memo_aktiv:
                await self.memo_starte()
            elif aktion == 'stop' and self.memo_aktiv:
                await self.memo_stoppe()
            elif aktion == 'cancel' and self.memo_aktiv:
                await self.memo_stoppe()
                LOG.info('Memo verworfen')

    async def _memo_wache(self):
        """Notbremse: beendet Memos nach MEMO_MAX_MINUTEN."""
        while True:
            await asyncio.sleep(10)
            if self.memo_aktiv and self.memo_start and \
                    time.time() - self.memo_start >= MEMO_MAX_MINUTEN * 60:
                LOG.info('Memo-Notbremse nach %.0f min', MEMO_MAX_MINUTEN)
                await self.memo_stoppe()

    def _ring(self, farbe=None, helligkeit: float = 0.7) -> None:
        """Lichtring als Zustandsanzeige: 'gruen' = Memo, 'blau' = Frage, None = aus.
        Der Ring ist das einzige Feedback, das man ohne Hinsehen mitbekommt."""
        if self.cli is None:
            return
        try:
            rgb = RING_FARBEN.get(farbe) if farbe else None
            if rgb is not None:
                self.cli.light_command(key=RING_KEY, state=True,
                                       brightness=helligkeit, rgb=rgb)
            else:
                self.cli.light_command(key=RING_KEY, state=False)
        except Exception as e:
            LOG.debug('Lichtring-Fehler: %s', e)

    async def memo_starte(self):
        """Startet eine lange Memo-Aufnahme ueber das ECHO-Mikrofon.
        Der Dauer-Stream laeuft ohnehin; wir sammeln ab jetzt mit — beliebig lange."""
        self.memo_aktiv = True
        self.memo_puffer.clear()
        self.memo_start = time.time()
        self.memo_datei = os.path.join(TRANSKRIPT_DIR, f'memo-{time.strftime("%Y%m%d-%H%M%S")}.wav')
        self.memo_letzter_ton = 0.0
        self._status('memo', 0.0, mikro=False)
        self._ring('gruen')
        asyncio.create_task(self._memo_puls())
        LOG.info('MEMO gestartet (Echo-Mikro, gruener Ring), max %.0f min', MEMO_MAX_MINUTEN)

    async def _memo_puls(self):
        """Status auch ohne Ton frisch halten: sonst haelt das Display die Aufnahme nach
        8 s fuer beendet und das naechste Antippen startet statt zu stoppen."""
        start = self.memo_start
        while self.memo_aktiv and self.memo_start == start:
            if time.time() - self.memo_letzter_ton > 1.5:
                sek = len(self.memo_puffer) / (MIC_RATE * MIC_WIDTH)
                self._status('memo', sek, 0.0, mikro=False)
            await asyncio.sleep(1)

    async def memo_stoppe(self):
        """Beendet die Memo-Aufnahme, transkribiert und speichert."""
        if not self.memo_aktiv:
            return
        self.memo_aktiv = False
        try:      # Sitzung beim Echo schliessen, damit sein Mikrofon zugeht
            if self.cli is not None and not self.stream_modus:      # Dauer-Stream nie abwuergen
                self.cli.send_voice_assistant_event(VoiceAssistantEventType.VOICE_ASSISTANT_RUN_END, {})
        except Exception:
            pass
        pcm = bytes(self.memo_puffer)
        self.memo_puffer.clear()
        dauer = len(pcm) / (MIC_RATE * MIC_WIDTH)
        self._status('transkribiere', dauer)
        self._ring(None)   # Aufnahme vorbei -> normale Beleuchtung
        LOG.info('MEMO beendet: %.1fs (%d Bytes)', dauer, len(pcm))
        if dauer < 1.0 or _rms(pcm) < STILLE_SCHWELLE:
            LOG.info('Memo verworfen: zu kurz oder still (%.1fs)', dauer)
            self._ring(None)
            self._status('idle')
            return
        try:
            os.makedirs(TRANSKRIPT_DIR, exist_ok=True)
            with wave.open(self.memo_datei, 'wb') as w:
                w.setnchannels(MIC_CHANNELS)
                w.setsampwidth(MIC_WIDTH)
                w.setframerate(MIC_RATE)
                w.writeframes(pcm)
            LOG.info('Memo-Audio: %s', self.memo_datei)
        except Exception as e:
            LOG.warning('Memo-Audio nicht speicherbar: %s', e)
        loop = asyncio.get_running_loop()
        try:
            text = await loop.run_in_executor(None, transkribiere, pcm)
        except Exception as e:
            LOG.warning('Memo-Transkription fehlgeschlagen: %s', e)
            text = ''
        if text:
            self._memo_speichern(text, dauer)
            # Fuer die Display-Aktionen (Senden/Loeschen) merken
            try:
                with open(LETZTES_MEMO_FILE, 'w') as f:
                    json.dump({'text': text, 'dauer': round(dauer, 1),
                               'ts': time.time(), 'wav': self.memo_datei,
                               'tag': time.strftime('%Y-%m-%d')}, f)
            except Exception:
                pass
            try:
                with open(os.path.expanduser('~/.config/pipix/voice_input.json'), 'w') as f:
                    json.dump({'text': text, 'ts': time.time(), 'memo': True}, f)
            except Exception:
                pass
            LOG.info('MEMO (%.0fs): %r', dauer, text[:120])
        else:
            LOG.warning('Memo: nichts verstanden')
        self._status('idle')

    async def handle_stop(self, abort):
        LOG.info('Sprach-Ende empfangen (abort=%s, %d Bytes bisher)', abort, len(self.puffer))
        self._stoppe_audio()      # laeuft gerade eine Ansage? dann sofort beenden
        self.stop_evt.set()
        # Macht der Echo waehrend eines Memos selbst zu, Memo mit dem Gehoerten abschliessen
        if self.memo_aktiv and len(self.memo_puffer) >= MIC_RATE * MIC_WIDTH:
            asyncio.create_task(self.memo_stoppe())

    async def handle_announcement_finished(self):
        LOG.debug('Announcement fertig')

    # --- Turn-Loop ---------------------------------------------------------
    async def turn_loop(self):
        """Klassischer Weg: der Echo hat das Wake-Word erkannt und schickt Audio
        bis handle_stop. Im Dauer-Stream-Modus feuert start_evt nie — dann wartet
        diese Schleife einfach (die Arbeit macht handle_audio)."""
        while True:
            await self.start_evt.wait()
            self.start_evt.clear()
            # Auf Sprach-Ende warten (oder Notbremse)
            try:
                await asyncio.wait_for(self.stop_evt.wait(), MAX_TURN_SEKUNDEN)
            except asyncio.TimeoutError:
                LOG.info('Notbremse nach %.0fs', MAX_TURN_SEKUNDEN)
            await asyncio.sleep(0.25)  # letzte Chunks einsammeln
            pcm = bytes(self.puffer)
            self.puffer.clear()
            self._status('idle')
            dauer = len(pcm) / (MIC_RATE * MIC_WIDTH)
            LOG.info('Aufnahme: %.1fs (%d Bytes)', dauer, len(pcm))
            if not pcm or self.cli is None:
                self._ring(None)
                continue
            try:
                await self.verarbeite(pcm)
            except Exception as e:
                LOG.exception('Turn-Fehler: %s', e)
            finally:
                self._ring(None)

    async def verarbeite(self, pcm: bytes):
        cli = self.cli
        if cli is None:
            LOG.warning('verarbeite ohne Verbindung — verworfen')
            self._ring(None)
            return
        loop = asyncio.get_running_loop()
        cli.send_voice_assistant_event(VoiceAssistantEventType.VOICE_ASSISTANT_STT_START, {})
        text = await loop.run_in_executor(None, transkribiere, pcm)
        LOG.info('gehoert: %r', text)
        if not text:
            # Frueher: stumm zurueck. Jetzt sagt er, dass er nichts verstanden hat.
            cli.send_voice_assistant_event(
                VoiceAssistantEventType.VOICE_ASSISTANT_ERROR,
                {'code': 'stt-no-text-recognized', 'message': 'nichts verstanden'})
            cli.send_voice_assistant_event(VoiceAssistantEventType.VOICE_ASSISTANT_RUN_END, {})
            await self._ansage('Ich habe dich nicht verstanden.')
            self._ring(None)
            return
        LOG.info('TEXT: %r', text)
        # Fuer die Display-Anzeige festhalten: was wurde verstanden?
        try:
            with open(os.path.expanduser('~/.config/pipix/voice_input.json'), 'w') as f:
                json.dump({'text': text, 'ts': time.time()}, f)
        except Exception:
            pass
        # Als Memo ins Tagesprotokoll schreiben (fuer Transkription/Diktat)
        self._memo_speichern(text, dauer=len(pcm) / (MIC_RATE * MIC_WIDTH))
        cli.send_voice_assistant_event(
            VoiceAssistantEventType.VOICE_ASSISTANT_STT_END, {'text': text})
        cli.send_voice_assistant_event(VoiceAssistantEventType.VOICE_ASSISTANT_INTENT_START, {})
        antwort = await frage_pipix(text, timeout=VOICE_TIMEOUT, on_warten=self._ansage)
        cli.send_voice_assistant_event(VoiceAssistantEventType.VOICE_ASSISTANT_INTENT_END, {})
        # TTS: als 48-kHz-WAV ueber den MediaPlayer abspielen (das kann der Echo sicher)
        gesprochen = bereinige_fuer_sprache(antwort)
        wav = await loop.run_in_executor(None, tts_wav, gesprochen)
        if not wav:
            LOG.warning('kein TTS-Audio erzeugt')
            cli.send_voice_assistant_event(VoiceAssistantEventType.VOICE_ASSISTANT_RUN_END, {})
            return
        name = self.media.bereitstellen(wav)
        url = f'http://{self.pi_ip}:{MEDIA_PORT}/{name}'
        cli.send_voice_assistant_event(
            VoiceAssistantEventType.VOICE_ASSISTANT_TTS_START, {'text': gesprochen[:200]})
        try:
            # WICHTIG: media_player_command ist synchron (gibt None zurueck) — kein await!
            from aioesphomeapi import MediaPlayerCommand
            cli.media_player_command(key=MEDIA_KEY, media_url=url,
                                     announcement=True, command=MediaPlayerCommand.PLAY)
            LOG.info('MediaPlayer: %s (%d KB)', url, len(wav) // 1024)
        except Exception as e:
            LOG.warning('MediaPlayer-Fehler: %s — fallback auf Voice-Assistant-Audio', e)
            pcm_out = wav[44:]  # WAV-Header abschneiden
            for i in range(0, len(pcm_out), 4096):
                cli.send_voice_assistant_audio(pcm_out[i:i + 4096])
                await asyncio.sleep(0.01)
        cli.send_voice_assistant_event(
            VoiceAssistantEventType.VOICE_ASSISTANT_TTS_END, {'text': gesprochen[:200]})
        cli.send_voice_assistant_event(VoiceAssistantEventType.VOICE_ASSISTANT_RUN_END, {})
        LOG.info('Antwort gesprochen: %r (%.1f s Audio)', gesprochen[:80], len(wav) / (TTS_RATE * 2))

    # --- Wecker / Erinnerungen ---------------------------------------------
    def _spiele(self, wav: bytes) -> None:
        """WAV ueber den Echo-MediaPlayer abspielen. media_player_command ist synchron!

        Merkt sich, bis wann Ton laeuft — damit ein Stop-Signal des Geraets die
        Ausgabe wirklich abbrechen kann."""
        if self.cli is None or not wav or not self.media:
            return
        try:
            from aioesphomeapi import MediaPlayerCommand
            name = self.media.bereitstellen(wav)
            url = f'http://{self.pi_ip}:{MEDIA_PORT}/{name}'
            self.cli.media_player_command(key=MEDIA_KEY, media_url=url,
                                          announcement=True,
                                          command=MediaPlayerCommand.PLAY)
            dauer = max(0.5, (len(wav) - 44) / float(TTS_RATE * 2))
            self.spielt_bis = time.time() + dauer
        except Exception as e:
            LOG.warning('MediaPlayer-Fehler: %s', e)

    def _stoppe_audio(self) -> None:
        """Wiedergabe sofort beenden (der Echo hat ein Stop-Signal geschickt)."""
        if self.cli is None or time.time() > getattr(self, 'spielt_bis', 0):
            return
        try:
            from aioesphomeapi import MediaPlayerCommand
            befehl = getattr(MediaPlayerCommand, 'STOP', None) or MediaPlayerCommand.PAUSE
            self.cli.media_player_command(key=MEDIA_KEY, command=befehl)
            self.spielt_bis = 0
            LOG.info('Wiedergabe auf Stop-Signal hin beendet')
        except Exception as e:
            LOG.warning('Stop fehlgeschlagen: %s', e)

    async def _ansage(self, text: str) -> None:
        """Text ueber Deepgram in Sprache umwandeln und abspielen."""
        try:
            wav = await asyncio.get_running_loop().run_in_executor(None, tts_wav, text)
        except Exception as e:
            LOG.warning('Ansage-TTS fehlgeschlagen: %s', e)
            return
        if not wav:
            return
        self._spiele(wav)
        # warten, bis die Ansage durch ist (sonst ueberholt sich das Klingeln)
        await asyncio.sleep(min(30.0, len(wav) / (TTS_RATE * 2) + 1.5))

    async def _wecker_spielen(self, eintrag: dict) -> None:
        """Ein faelliger Eintrag: Ton + Ansage. Wecker wiederholen sich, Erinnerungen nicht."""
        ist_wecker = eintrag.get('art') == 'wecker'
        runden = wecker.MAX_WIEDERHOLUNGEN if (ist_wecker and eintrag.get('wiederholen')) else 1
        text = str(eintrag.get('text') or 'Wecker').strip()
        LOG.info('%s faellig: %r (%d Runde(n))', 'Wecker' if ist_wecker else 'Erinnerung', text, runden)
        for runde in range(runden):
            if self.cli is None:
                return
            self._ring('rot' if ist_wecker else 'blau', 1.0)
            self._spiele(_chime_wav(2 if ist_wecker else 1))
            await asyncio.sleep(0.9)
            if self.cli is None:
                return
            await self._ansage(text if ist_wecker else f'Erinnerung: {text}')
            if runde < runden - 1:
                await asyncio.sleep(wecker.PAUSE_WIEDERHOLUNG)
        self._ring(None)

    async def wecker_watch(self):
        """Klingelt Wecker und sagt Erinnerungen an.
        Der Bot hat den Kopf (versteht den Auftrag), die Bridge hat den Lautsprecher.
        Deshalb wacht die Uhr hier und nicht im Bot."""
        LOG.info('Wecker-Wache bereit (%s)', wecker.DATEI)
        while True:
            await asyncio.sleep(5)
            if self.cli is None:
                continue   # ohne Verbindung kein Klingeln — Eintrag bleibt aktiv
            try:
                faellig = wecker.faellige()
            except Exception as e:
                LOG.warning('Wecker-Datei nicht lesbar: %s', e)
                continue
            for eintrag in faellig:
                try:
                    await self._wecker_spielen(eintrag)
                except Exception as e:
                    LOG.warning('Wecker-Fehler: %s', e)
                finally:
                    # als erledigt markieren (auch bei Fehler, sonst klingelt es endlos)
                    liste = wecker.lesen()
                    for x in liste:
                        if x.get('id') == eintrag.get('id'):
                            x['aktiv'] = False
                            x['geklingelt'] = time.time()
                    wecker.speichern(liste)

    async def ansage_watch(self):
        """Beobachtet ansage.json: der Bot hat keinen Lautsprecher, der Echo schon.
        Die Struktur-Stufe schreibt dort hinein, was gesprochen werden soll."""
        letzter_ts = 0.0
        try:
            with open(ANSAGE_FILE) as f:
                letzter_ts = float(json.load(f).get('ts', 0))
        except Exception:
            pass
        while True:
            await asyncio.sleep(2)
            if self.cli is None:
                continue
            try:
                with open(ANSAGE_FILE) as f:
                    d = json.load(f)
            except Exception:
                continue
            ts = float(d.get('ts', 0))
            if ts <= letzter_ts:
                continue
            letzter_ts = ts
            text = str(d.get('text') or '').strip()
            if not text:
                continue
            LOG.info('Ansage: %r', text[:100])
            try:
                self._ring('blau', 0.7)
                await self._ansage(text)
            except Exception as e:
                LOG.warning('Ansage fehlgeschlagen: %s', e)
            finally:
                self._ring(None)

    # --- Verbindung --------------------------------------------------------
    async def main(self):
        # Vosk vorladen, damit der erste Turn nicht ewig braucht
        asyncio.get_running_loop().run_in_executor(None, vosk_warmup)
        await self.media.start()
        LOG.info('eigene IP fuer Media-URL: %s:%d', self.pi_ip, MEDIA_PORT)
        asyncio.create_task(self.recorder_watch())
        asyncio.create_task(self._memo_wache())
        asyncio.create_task(self.turn_loop())
        asyncio.create_task(self.wecker_watch())
        asyncio.create_task(self.ansage_watch())
        self._status('idle')      # alte Aufnahme-Anzeige nach Neustart loeschen
        LOG.info('Memo-Rekorder bereit (recorder.json)')
        self.verbunden = False
        asyncio.ensure_future(self._verbindung_melden())     # fuers Display
        # Reconnect-Schleife: ein hassmic-Neustart darf die Bridge nicht toeten.
        while True:
            self.verbindung_weg = asyncio.Event()
            try:
                await self._verbinde()
                self.verbunden = True
                await self.verbindung_weg.wait()
                LOG.warning('Verbindung zum Echo verloren')
            except Exception as e:
                LOG.warning('Verbindung fehlgeschlagen: %s', e)
            self._zuruecksetzen()
            LOG.info('neuer Verbindungsversuch in 5 s')
            await asyncio.sleep(5)

    async def _verbindung_melden(self):
        """Alle 5 Sekunden festhalten, ob der Echo dran ist (Zeichen in der Kopfzeile)."""
        pfad = os.path.expanduser('~/.config/pipix/echo_status.json')
        while True:
            try:
                with open(pfad + '.tmp', 'w') as f:
                    json.dump({'verbunden': bool(self.verbunden), 'ts': time.time()}, f)
                os.replace(pfad + '.tmp', pfad)
            except Exception:
                pass
            await asyncio.sleep(5)

    async def _verbinde(self):
        """Einmal verbinden und Callbacks setzen. Kehrt zurueck, sobald die
        Verbindung steht — das Warten auf den Abbruch macht main()."""
        self.cli = APIClient(ECHO_HOST, ECHO_PORT, None,
                             noise_psk=ECHO_PSK, client_info='pipix-echo-bridge')
        LOG.info('verbinde mit %s:%d ...', ECHO_HOST, ECHO_PORT)
        await self.cli.connect(login=True)
        info = await self.cli.device_info()
        LOG.info('verbunden: %s (%s, ESPHome %s)', info.name, info.model, info.esphome_version)
        self._ip_auffrischen()
        self.stop_evt.clear()
        self.cli.add_connection_closed_callback(self._verbindung_zu)
        self.cli.subscribe_voice_assistant(
            handle_start=self.handle_start,
            handle_stop=self.handle_stop,
            handle_audio=self.handle_audio,
            handle_announcement_finished=self.handle_announcement_finished,
        )
        LOG.info('bereit — sag das Wake-Word')

    def _verbindung_zu(self, *_arg) -> None:
        """Callback von aioesphomeapi: Verbindung ist abgerissen."""
        ev = getattr(self, 'verbindung_weg', None)
        if ev is not None and not ev.is_set():
            ev.set()

    def _zuruecksetzen(self) -> None:
        """Nach einem Abbruch: Zustaende und Puffer leeren, Turn-Warteschleife loesen."""
        self.cli = None
        self.verbunden = False
        self.stream_modus = False
        self.frage_aktiv = False
        self.memo_aktiv = False
        self.puffer.clear()
        self.frage_puffer.clear()
        self.memo_puffer.clear()
        self.stop_evt.set()
        self._status('idle')


def main():
    p = argparse.ArgumentParser(description='PIpix Echo-Bridge (ESPHome voice satellite)')
    p.add_argument('-v', '--verbose', action='store_true')
    args = p.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format='%(asctime)s %(levelname)s %(message)s')
    if not ECHO_HOST:
        LOG.warning('Kein Echo eingerichtet (~/.config/pipix/echo.json {"host": "<ip>"}) — nichts zu tun.')
        return 0
    try:
        asyncio.run(EchoBridge(args).main())
    except KeyboardInterrupt:
        LOG.info('beendet')


if __name__ == '__main__':
    sys.exit(main())
