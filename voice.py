#!/usr/bin/env python3
"""Pipix Voice: STT-Transkription mit Vosk (lokal) und Deepgram (Cloud).

Lokale STT-Pipeline (Vosk) als Default. Wenn ~/.config/pipix/deepgram.key
existiert und Deepgram erreichbar ist, wird es als Fallback oder Default genutzt
(siehe BACKEND unten).

Deepgram hat den Vorteil, dass es OGG-Opus (Telegram) und WAV direkt annimmt —
kein ffmpeg-Decoder noetig.
"""
import json, os, shutil, subprocess, tempfile, time, wave

MODELL_PFAD = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           'modelle', 'vosk-model-small-de-0.15')
SAMPLE_RATE = 16000
KEY_PFAD = os.path.expanduser('~/.config/pipix/deepgram.key')
# 'vosk' (nur lokal), 'deepgram' (nur Cloud), 'auto' (Deepgram wenn Key, sonst Vosk)
BACKEND = os.environ.get('PIPIX_VOICE_BACKEND', 'auto')

_recognizer = None
_modell = None
_deepgram_key = None


def _lade_deepgram_key():
    global _deepgram_key
    if _deepgram_key is not None:
        return _deepgram_key
    try:
        with open(KEY_PFAD) as f:
            _deepgram_key = f.read().strip()
    except Exception:
        _deepgram_key = ''
    return _deepgram_key


def _modell_vorhanden():
    return os.path.isdir(MODELL_PFAD) and os.path.isfile(os.path.join(MODELL_PFAD, 'am', 'final.mdl'))


def lade_modell():
    """Gibt das Vosk-Modell zurueck (einmal geladen, ~160 MB — wird geteilt)."""
    global _modell
    if _modell is not None:
        return _modell
    if not _modell_vorhanden():
        raise FileNotFoundError(f'Vosk-Modell fehlt: {MODELL_PFAD}')
    from vosk import Model  # noqa: E402
    _modell = Model(MODELL_PFAD)
    return _modell


def _lade_recognizer():
    """Lazy-init Vosk-Recognizer (schwer, ~160 MB Modell)."""
    global _recognizer
    if _recognizer is not None:
        return _recognizer
    from vosk import KaldiRecognizer  # noqa: E402
    m = lade_modell()
    _recognizer = KaldiRecognizer(m, SAMPLE_RATE)
    _recognizer.SetWords(True)
    return _recognizer


def ogg_zu_wav(ogg_pfad):
    """Konvertiert .ogg (Telegram Voice) zu 16kHz mono wav.
    Nur fuer Vosk noetig. Wirft RuntimeError, wenn ffmpeg fehlt."""
    if not shutil.which('ffmpeg'):
        raise RuntimeError('ffmpeg fehlt — apt-get install ffmpeg ausfuehren')
    wav = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
    wav.close()
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', ogg_pfad,
                    '-ar', str(SAMPLE_RATE), '-ac', '1', '-f', 'wav', wav.name],
                   check=True)
    return wav.name


def transkribiere_wav_vosk(wav_pfad):
    """Transkribiert eine wav-Datei (16kHz mono) via Vosk zu Text."""
    rec = _lade_recognizer()
    wf = wave.open(wav_pfad, 'rb')
    try:
        if wf.getnchannels() != 1 or wf.getframerate() != SAMPLE_RATE:
            raise ValueError(f'wav muss mono 16kHz sein, ist {wf.getnchannels()}ch {wf.getframerate()}Hz')
        text = []
        while True:
            data = wf.readframes(4000)
            if len(data) == 0:
                break
            if rec.AcceptWaveform(data):
                teil = json.loads(rec.Result()).get('text', '')
                if teil:
                    text.append(teil)
        rest = json.loads(rec.FinalResult()).get('text', '')
        if rest:
            text.append(rest)
    finally:
        wf.close()
    return ' '.join(text).strip()


def transkribiere_deepgram(audio_pfad, content_type=None):
    """Transkribiert eine Audio-Datei via Deepgram (Cloud) zu Text.
    Unterstuetzt .ogg/.opus/.wav/.mp3 direkt — kein ffmpeg noetig.
    Gibt '' zurueck bei Fehler oder leerem Transcript."""
    key = _lade_deepgram_key()
    if not key:
        return ''
    try:
        import urllib.request
        if content_type is None:
            ext = os.path.splitext(audio_pfad)[1].lower()
            content_type = {'.ogg': 'audio/ogg', '.opus': 'audio/ogg',
                            '.wav': 'audio/wav', '.mp3': 'audio/mpeg'}.get(ext, 'audio/wav')
        with open(audio_pfad, 'rb') as f:
            daten = f.read()
        req = urllib.request.Request(
            'https://api.deepgram.com/v1/listen?model=nova-2&language=de&smart_format=true',
            data=daten,
            headers={'Authorization': 'Token ' + key, 'Content-Type': content_type},
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.load(r)
        return (res.get('results', {}).get('channels', [{}])[0]
                  .get('alternatives', [{}])[0].get('transcript', '')).strip()
    except Exception:
        return ''


def transkribiere(audio_pfad):
    """Universelle Transkription. Nimmt beliebiges Audio, waehlt Backend.
    Bei BACKEND='auto': Deepgram zuerst (genauer), Vosk als Fallback.
    Bei BACKEND='vosk': nur Vosk (lokal, kein Netz).
    Bei BACKEND='deepgram': nur Deepgram (lokal gibt nur Vosk-Fallback wenn Cloud leer)."""
    if BACKEND == 'vosk':
        # Nur Vosk — bei .ogg/Opus erst zu wav konvertieren
        if audio_pfad.endswith(('.ogg', '.opus')):
            wav = ogg_zu_wav(audio_pfad)
            try:
                return transkribiere_wav_vosk(wav)
            finally:
                try:
                    os.unlink(wav)
                except Exception:
                    pass
        return transkribiere_wav_vosk(audio_pfad)
    if BACKEND == 'deepgram':
        return transkribiere_deepgram(audio_pfad) or transkribiere_wav_vosk_fallback(audio_pfad)
    # auto: Deepgram zuerst
    text = transkribiere_deepgram(audio_pfad)
    if text:
        return text
    # Fallback auf Vosk
    if audio_pfad.endswith(('.ogg', '.opus')):
        try:
            wav = ogg_zu_wav(audio_pfad)
            try:
                return transkribiere_wav_vosk(wav)
            finally:
                try:
                    os.unlink(wav)
                except Exception:
                    pass
        except RuntimeError:
            return ''
    return transkribiere_wav_vosk(audio_pfad)


def transkribiere_wav_vosk_fallback(audio_pfad):
    """Versucht Vosk-Fallback wenn Deepgram leer zurueckgibt."""
    try:
        if audio_pfad.endswith(('.ogg', '.opus')):
            wav = ogg_zu_wav(audio_pfad)
            try:
                return transkribiere_wav_vosk(wav)
            finally:
                try:
                    os.unlink(wav)
                except Exception:
                    pass
        return transkribiere_wav_vosk(audio_pfad)
    except Exception:
        return ''


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2:
        print('Usage: voice.py <pfad-zu-audio>')
        sys.exit(1)
    print(transkribiere(sys.argv[1]))
