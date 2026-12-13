#!/usr/bin/env python3
"""Antworten als Sprachnachricht in Telegram. Stimme: Deepgram, ersatzweise espeak-ng."""
import json
import os
import subprocess
import tempfile
import urllib.parse
import urllib.request

ORDNER = os.environ.get('PIPIX_CONF') or os.path.expanduser('~/.config/pipix')
STIMME = os.environ.get('PIPIX_DG_VOICE', 'aura-2-aurelia-de')
LAENGE = 1500           # laengere Antworten liest niemand als Sprachnachricht zu Ende


def an():
    try:
        with open(os.path.join(ORDNER, 'vorlesen.json'), encoding='utf-8') as f:
            return bool(json.load(f).get('telegram'))
    except Exception:
        return False


def setze(wert):
    os.makedirs(ORDNER, exist_ok=True)
    with open(os.path.join(ORDNER, 'vorlesen.json'), 'w', encoding='utf-8') as f:
        json.dump({'telegram': bool(wert)}, f)


def _deepgram(text):
    try:
        with open(os.path.join(ORDNER, 'deepgram.key'), encoding='utf-8') as f:
            key = f.read().strip()
        url = 'https://api.deepgram.com/v1/speak?' + urllib.parse.urlencode(
            {'model': STIMME, 'encoding': 'opus', 'container': 'ogg'})
        anfrage = urllib.request.Request(url, json.dumps({'text': text}).encode(),
                                         {'Authorization': 'Token ' + key, 'Content-Type': 'application/json'})
        with urllib.request.urlopen(anfrage, timeout=60) as r:
            roh = r.read()
        return roh if roh[:4] == b'OggS' else b''
    except Exception as e:
        print('Vorlesen (Deepgram):', type(e).__name__, flush=True)
        return b''


def _espeak(text):
    with tempfile.TemporaryDirectory() as t:
        wav, ogg = os.path.join(t, 'a.wav'), os.path.join(t, 'a.ogg')
        try:
            subprocess.run(['espeak-ng', '-v', 'de', '-s', '155', '-w', wav, '--stdin'],
                           input=text.encode(), check=True, capture_output=True, timeout=90)
            subprocess.run(['ffmpeg', '-v', 'error', '-i', wav, '-c:a', 'libopus', '-b:a', '32k', ogg],
                           check=True, capture_output=True, timeout=90)
            with open(ogg, 'rb') as f:
                return f.read()
        except Exception as e:
            print('Vorlesen (espeak):', type(e).__name__, flush=True)
            return b''


def ogg(text):
    """Sprachnachricht als OGG/Opus, b'' wenn es nichts zu sagen gibt oder keine Stimme da ist."""
    import sprechtext
    t = sprechtext.fuer_sprache(text).strip()
    if len(t) > LAENGE:
        t = t[:LAENGE].rsplit(' ', 1)[0] + ' … Den Rest liest du im Chat.'
    if len(t) < 2:
        return b''
    return _deepgram(t) or _espeak(t)
