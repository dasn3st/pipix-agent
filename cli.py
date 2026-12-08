#!/usr/bin/env python3
"""PIpix-CLI: lokale Terminal-Oberfläche für denselben Agenten wie der Telegram-Bot."""
import os
import sys

import bot


def main():
    geheim = bot.lade('geheim.json', {})
    if not geheim.get('ollama_key'):
        print('Kein Ollama-Schlüssel konfiguriert (~/.config/pipix/geheim.json).')
        return 1

    agent = bot.Bot(geheim)

    def sende(text, knoepfe=None):
        print('\n' + agent.ohne_geheimnisse(str(text)))

    def frage(text, befehl, vom_modell=False):
        print(f'\n{text}\n$ {befehl}')
        try:
            ja = input('Ausführen? [j/N] ').strip().lower() in ('j', 'ja', 'y', 'yes')
        except (EOFError, KeyboardInterrupt):
            ja = False
            print()
        if not ja:
            if vom_modell:
                agent.merke('user', f'(abgelehnt, nicht ausgeführt: {befehl})')
            print('Verworfen.')
            return
        code, aus = bot.ausfuehren(befehl)
        aus = agent.ohne_geheimnisse(aus)
        print(f'{"Fertig" if code == 0 else f"Fehler {code}"}:\n{aus}')
        if vom_modell:
            agent.schritte += 1
            agent.fertig.append(befehl)
            agent.merke('user', f'(ausgeführt: {befehl} - Ende {code})\nAusgabe:\n{aus}')
            agent.schritt()

    agent.sende = sende
    agent.frage = frage
    print('PIpix CLI — /hilfe für Befehle, /quit zum Beenden. Auto-Modus startet AUS.')
    while True:
        try:
            text = input('\nDu> ').strip()
        except (EOFError, KeyboardInterrupt):
            print('\nTschüss.')
            break
        if text.lower() in ('/quit', '/exit', '/q'):
            break
        if not text:
            continue
        try:
            if not text.startswith('/'):
                print('PIpix denkt (Ollama Cloud) …', flush=True)
            agent.nachricht(text)
        except Exception as e:
            print(f'Fehler: {type(e).__name__}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
