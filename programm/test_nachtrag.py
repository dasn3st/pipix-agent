"""Zweite Nachricht waehrend der Arbeit: PIPIX_CONF=$(mktemp -d) python3 test_nachtrag.py"""
import os
import tempfile
import unittest

os.environ.setdefault('PIPIX_CONF', tempfile.mkdtemp())
import bot
import web_ui


class Nachtrag(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.alt = (bot.ORDNER, web_ui.ORDNER, bot.gespraech.schreibe, bot.projekt.wahl, bot.projekt.chatwahl,
                    bot.log_aktivitaet)
        bot.ORDNER = web_ui.ORDNER = self.tmp
        bot.gespraech.schreibe = lambda *a, **k: None
        bot.projekt.wahl = bot.projekt.chatwahl = lambda k: ''
        bot.log_aktivitaet = lambda *a, **k: None
        self.a = bot.Bot.__new__(bot.Bot)
        self.a.quelle, self.a._intern, self.a.verlauf = 'web', False, []
        self.a.ohne_geheimnisse = lambda t: t

    def tearDown(self):
        (bot.ORDNER, web_ui.ORDNER, bot.gespraech.schreibe, bot.projekt.wahl, bot.projekt.chatwahl,
         bot.log_aktivitaet) = self.alt

    def test_wartet_und_wird_uebernommen(self):
        web_ui.nachricht('und bitte auch die Preise')
        web_ui.nachricht('/status')
        self.assertEqual([n['text'] for n in web_ui.wartend()], ['und bitte auch die Preise'])
        messages = []
        self.a._nachtraege(messages, ('', ''))
        self.assertIn('die Preise', messages[0]['content'])
        self.assertEqual(web_ui.wartend(), [])
        self.assertEqual(len(os.listdir(self.tmp + '/inbox')), 1)      # der Befehl wartet weiter

    def test_anderes_projekt_bleibt_in_der_schlange(self):
        web_ui.nachricht('hallo')
        messages = []
        self.a._nachtraege(messages, ('Anderes', ''))
        self.a.quelle = 'telegram'
        self.a._nachtraege(messages, ('', ''))
        self.assertEqual(messages, [])
        self.assertEqual(len(web_ui.wartend()), 1)


if __name__ == '__main__':
    unittest.main()
