#!/usr/bin/env python3
"""PIpix Sprechen: TTS-Ausgabe und Mikrofon-Aufnahme ueber PipeWire.

Erkennt automatisch Bluetooth-Geraete (Echo Dot) als Sink (Ausgabe) oder
Source (Mikrofon, HFP-Profil) und faellt auf den Pi-Lautsprecher / USB-Mikro zurueck.

CLI:
  sprechen.py --sprich "Text"       Text vorlesen
  sprechen.py --sinks               verfuegbare Ausgaenge
  sprechen.py --sources             verfuegbare Eingaenge
  sprechen.py --hoere 5 [datei]     5 Sekunden aufnehmen
  sprechen.py --test                kurzer Hoer-Test auf allen Sinks
"""
import glob, os, shutil, subprocess, sys, tempfile, time, wave

# PipeWire/XDG braucht die User-Runtime
os.environ.setdefault('XDG_RUNTIME_DIR', '/run/user/1000')

STIMME = 'de'          # espeak-ng Sprachcode
GESCHWINDIGKEIT = 150  # Woerter pro Minute
PIPER_MODELL = os.path.expanduser('~/.local/share/piper/de_DE-thorsten-medium.onnx')


# --- Audio-Geraete ---------------------------------------------------------
def _wpctl_dump():
    """wpctl status roh."""
    try:
        return subprocess.run(['wpctl', 'status'], capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return ''


def sinks():
    """Liste (id, name) der Audio-Ausgaenge."""
    aus = []
    bereich = None
    for zeile in _wpctl_dump().splitlines():
        if 'Sinks:' in zeile:
            bereich = 'sink'
            continue
        if 'Sources:' in zeile or 'Filters:' in zeile or 'Streams:' in zeile:
            bereich = None
            continue
        if bereich == 'sink' and zeile.strip():
            teile = zeile.replace('*', ' ').split()
            # Format: "  57. Name ... [vol: ..]"
            for i, t in enumerate(teile):
                if t.endswith('.') and t[:-1].isdigit():
                    aus.append((int(t[:-1]), ' '.join(teile[i + 1:]).split('[')[0].strip()))
                    break
    return aus


def sources():
    """Liste (id, name) der Audio-Eingaenge (Mikrofone)."""
    aus = []
    bereich = None
    for zeile in _wpctl_dump().splitlines():
        if 'Sources:' in zeile:
            bereich = 'src'
            continue
        if 'Sinks:' in zeile or 'Filters:' in zeile or 'Streams:' in zeile:
            bereich = None
            continue
        if bereich == 'src' and zeile.strip():
            teile = zeile.replace('*', ' ').split()
            for i, t in enumerate(teile):
                if t.endswith('.') and t[:-1].isdigit():
                    aus.append((int(t[:-1]), ' '.join(teile[i + 1:]).split('[')[0].strip()))
                    break
    return aus


def bluetooth_sink():
    """Erster Bluetooth-Sink (Echo Dot) oder None."""
    for i, name in sinks():
        if any(w in name.lower() for w in ('bluez', 'echo', 'amazon', 'headset')):
            return i, name
    return None


def bluetooth_source():
    """Erstes Bluetooth-Mikrofon (HFP, Echo Dot) oder None."""
    for i, name in sources():
        if any(w in name.lower() for w in ('bluez', 'echo', 'amazon', 'headset')):
            return i, name
    return None


def setze_default(art, idx):
    """Setzt Standard-Sink ('sink') oder -Source ('src')."""
    try:
        subprocess.run(['wpctl', 'set-default', str(idx)], timeout=10,
                       capture_output=True, text=True)
        return True
    except Exception:
        return False


# --- TTS -------------------------------------------------------------------
def _tts_wav(text, ziel_wav):
    """Text zu WAV. Nutzt piper-tts falls vorhanden, sonst espeak-ng."""
    # 1) piper-tts (neuronale Stimme) wenn installiert
    piper = shutil.which('piper-tts') or shutil.which('piper_tts')
    if piper and os.path.exists(PIPER_MODELL):
        try:
            r = subprocess.run([piper, '--model', PIPER_MODELL, '--output_file', ziel_wav],
                               input=text.encode(), capture_output=True, timeout=60)
            if r.returncode == 0 and os.path.getsize(ziel_wav) > 1000:
                return 'piper'
        except Exception:
            pass
    # 2) espeak-ng (immer da)
    if not shutil.which('espeak-ng'):
        raise RuntimeError('weder piper-tts noch espeak-ng installiert')
    r = subprocess.run(['espeak-ng', '-v', STIMME, '-s', str(GESCHWINDIGKEIT),
                        '-w', ziel_wav, text], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f'espeak-ng Fehler: {r.stderr[:200]}')
    return 'espeak-ng'


def sprich(text, ziel=None):
    """Spricht Text aus. ziel='bt' erzwingt Bluetooth, 'lokal' den Pi-Lautsprecher."""
    text = (text or '').strip()
    if not text:
        return None
    # Markdown-Reste entfernen, damit nicht "Stern Stern" vorgelesen wird
    for weg in ('**', '##', '`', '*', '_', '→', '|', '---'):
        text = text.replace(weg, ' ')
    text = ' '.join(text.split())[:600]
    wav = tempfile.NamedTemporaryFile(suffix='.wav', delete=False).name
    try:
        engine = _tts_wav(text, wav)
    except Exception as e:
        return f'tts-fehler: {e}'
    try:
        # Ausgabe-Ziel waehlen
        if ziel == 'bt':
            bt = bluetooth_sink()
            if bt:
                setze_default('sink', bt[0])
        elif ziel == 'lokal':
            for i, name in sinks():
                if 'built-in' in name.lower() or 'analog' in name.lower():
                    setze_default('sink', i)
                    break
        # abspielen
        if shutil.which('pw-play'):
            subprocess.run(['pw-play', wav], timeout=120, capture_output=True)
        else:
            subprocess.run(['aplay', '-q', wav], timeout=120, capture_output=True)
        return engine
    finally:
        try:
            os.unlink(wav)
        except Exception:
            pass


# --- Aufnahme --------------------------------------------------------------
def hoere(sekunden=5, quelle=None, datei=None):
    """Nimmt Audio auf. quelle='bt' erzwingt Bluetooth-Mikro (HFP).
    Gibt den Pfad der WAV-Datei zurueck (16 kHz mono)."""
    ziel = datei or tempfile.NamedTemporaryFile(suffix='.wav', delete=False).name
    if quelle == 'bt':
        bt = bluetooth_source()
        if bt:
            setze_default('src', bt[0])
    cmd = ['arecord', '-q', '-f', 'S16_LE', '-r', '16000', '-c', '1',
           '-d', str(int(sekunden)), ziel]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=int(sekunden) + 15)
        if r.returncode != 0:
            raise RuntimeError(r.stderr[:200] or 'arecord Fehler')
        return ziel
    except Exception as e:
        raise RuntimeError(f'Aufnahme fehlgeschlagen: {e}')


# --- CLI -------------------------------------------------------------------
def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 1
    if a[0] == '--sinks':
        bt = bluetooth_sink()
        for i, name in sinks():
            marker = ' [BT]' if bt and bt[0] == i else ''
            print(f'  {i}: {name}{marker}')
        return 0
    if a[0] == '--sources':
        bt = bluetooth_source()
        for i, name in sources():
            marker = ' [BT-MIC]' if bt and bt[0] == i else ''
            print(f'  {i}: {name}{marker}')
        return 0
    if a[0] == '--sprich':
        text = ' '.join(a[1:]) or 'Test'
        ziel = os.environ.get('PIPIX_ZIEL')
        print(f'engine={sprich(text, ziel)}')
        return 0
    if a[0] == '--hoere':
        sek = int(a[1]) if len(a) > 1 else 5
        p = hoere(sek, quelle=os.environ.get('PIPIX_QUELLE'))
        print(p)
        return 0
    if a[0] == '--test':
        print('Sinks:')
        for i, name in sinks():
            print(f'  {i}: {name}')
        print('Beste BT-Quelle:', bluetooth_source())
        print('Beste BT-Senke:', bluetooth_sink())
        print('engine:', sprich('Test eins zwei drei', 'lokal'))
        return 0
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main())
