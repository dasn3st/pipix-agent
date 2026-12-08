#!/usr/bin/env python3
"""Fragt Telegram-Token und Ollama-Schluessel verdeckt ab und koppelt deinen Chat."""
import getpass, json, os, secrets, sys, time, urllib.parse, urllib.request

DATEI = os.path.expanduser('~/.config/pipix/geheim.json')


def api(token, methode, **werte):
    url = f'https://api.telegram.org/bot{token}/{methode}'
    try:
        with urllib.request.urlopen(url, urllib.parse.urlencode(werte).encode(), timeout=40) as r:
            return json.load(r)['result']
    except Exception as e:
        # Fehlertext ohne URL ausgeben, damit der Token nicht erscheint
        sys.exit(f'Telegram-Fehler: {getattr(e, "code", type(e).__name__)} - Token und Internet pruefen.')


def speichere(d):
    os.makedirs(os.path.dirname(DATEI), mode=0o700, exist_ok=True)
    with os.fdopen(os.open(DATEI, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
        json.dump(d, f)


token = getpass.getpass('Telegram-Bot-Token (Eingabe bleibt unsichtbar): ').strip()
if ':' not in token:
    sys.exit('Das sieht nicht wie ein Bot-Token aus.')
bot = api(token, 'getMe')['username']
code = f'{secrets.randbelow(10**6):06d}'
print(f'Bot gefunden: @{bot}\n\nOeffne ihn in Telegram und schick ihm diesen Code:  {code}\nWarte bis zu 3 Minuten ...')

chat, offset, ende = None, 0, time.time() + 180
while chat is None and time.time() < ende:
    for u in api(token, 'getUpdates', offset=offset, timeout=20):
        offset = u['update_id'] + 1
        m = u.get('message', {})
        if m.get('text', '').strip() == code and m.get('chat', {}).get('type') == 'private':
            chat = m['chat']['id']
if chat is None:
    sys.exit('Kein Code angekommen. Starte die Einrichtung neu.')
api(token, 'getUpdates', offset=offset, timeout=0)
api(token, 'sendMessage', chat_id=chat, text='PIpix ist mit diesem Chat gekoppelt.')
print('Chat gekoppelt.\n')

key = getpass.getpass('Ollama-Cloud-Schluessel (leer lassen = spaeter): ').strip()
speichere({'telegram_token': token, 'chat_id': chat, 'ollama_key': key})
print(f'Gespeichert in {DATEI} (nur fuer dich lesbar).')
