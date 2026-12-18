"""Google-Plugins gegen ein nachgestelltes Google: python3 test_google.py"""
import os
import tempfile
import unittest

import google_mcp as g


class Google(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rufe = []
        self.alt = (g.api, g._http, g._zugriff, g.zugang, g.FREI, g.EMPFANG)
        g.api = self.api
        g._http = lambda url, daten=None, kopf=None, methode=None, roh=False: self.rufe.append((methode, url, daten)) or {}
        g._zugriff = lambda: 'x'
        g.zugang = lambda: {'nur_lesen': False}
        g.FREI = (self.tmp.name + '/frei',)
        g.EMPFANG = self.tmp.name + '/empfang'
        os.makedirs(g.FREI[0])

    def tearDown(self):
        g.api, g._http, g._zugriff, g.zugang, g.FREI, g.EMPFANG = self.alt
        self.tmp.cleanup()

    def api(self, url, params=None, koerper=None, methode=None, roh=False):
        self.rufe.append((url, params, koerper))
        if roh:
            return b'# Notiz'
        if params and 'fields' in params and 'name,' in params['fields']:
            return {'name': '../.plan.md', 'size': '7'}
        if url == g.DRIVE and params:
            return {'files': []}
        return {'id': 'o1', 'presentationId': 'p1', 'documentId': 'd1', 'spreadsheetId': 't1', 'spreadsheetUrl': 'https://docs.google.com/x'}

    def test_tabelle_anlegen(self):
        aus = g.aufrufen('tabellen', 'anlegen', {'name': 'Funde', 'spalten': ['Was', 'Preis'],
                                                'zeilen': [['=A1', 1], ['b', 2]]})
        self.assertIn('2 Zeilen', aus)
        url, _, koerper = self.rufe[-1]
        self.assertIn('valueInputOption=RAW', url)
        self.assertEqual(koerper['values'][0], ['Was', 'Preis'])

    def test_alte_form_werte_geht_noch(self):
        self.assertIn('1 Zeile', g.tabellen_anhaengen({'id': 't', 'werte': ['a']}))

    def test_hochladen_und_sperre(self):
        datei = g.FREI[0] + '/a.md'
        with open(datei, 'w') as f:
            f.write('# hallo')
        self.assertIn('Hochgeladen', g.drive_hochladen({'pfad': datei}))
        self.assertIn(b'# hallo', self.rufe[-1][2])
        for boese in (self.tmp.name + '/geheim.md', g.FREI[0] + '/../geheim.md', g.FREI[0] + '/a.key'):
            with self.assertRaises(RuntimeError):
                g.drive_hochladen({'pfad': boese})
        os.symlink('/etc/hosts', g.FREI[0] + '/link.md')
        with self.assertRaises(RuntimeError):
            g.drive_hochladen({'pfad': g.FREI[0] + '/link.md'})

    def test_herunterladen_ueberschreibt_nie(self):
        erst, zweit = g.drive_herunterladen({'id': '1'}), g.drive_herunterladen({'id': '1'})
        self.assertNotEqual(erst, zweit)
        self.assertEqual(sorted(os.listdir(g.EMPFANG)), ['plan-2.md', 'plan.md'])

    def test_nur_lesen_und_rueckfrage(self):
        g.zugang = lambda: {'nur_lesen': True}
        with self.assertRaises(RuntimeError):
            g.aufrufen('tabellen', 'anlegen', {})
        frage = g.beschreibe('tabellen', 'anlegen', {'name': 'F', 'spalten': ['a'], 'zeilen': [[i] for i in range(25)]})
        self.assertIn('Zeilen: 25', frage)
        self.assertIn('15 weitere', frage)

    def test_neue_dienste(self):
        self.assertIn('angelegt', g.aufrufen('kalender', 'anlegen', {'titel': 'Zahnarzt', 'beginn': '2026-12-24T18:00'}))
        koerper = self.rufe[-1][2]
        self.assertEqual(koerper['end']['dateTime'], '2026-12-24T19:00:00')
        with self.assertRaises(RuntimeError):
            g.aufrufen('kalender', 'anlegen', {'titel': 'x', 'beginn': 'morgen'})
        self.assertIn('angelegt', g.aufrufen('praesentationen', 'anlegen',
                                             {'name': 'P', 'folien': [{'titel': 'A', 'text': 'b'}]}))
        with self.assertRaises(RuntimeError):
            g.aufrufen('praesentationen', 'anlegen', {'name': 'P', 'folien': []})
        with self.assertRaises(RuntimeError):
            g.aufrufen('aufgaben', 'anlegen', {'titel': 'x', 'faellig': 'bald'})
        g.zugang = lambda: {'nur_lesen': True}
        for plugin in ('kalender', 'dokumente', 'praesentationen', 'aufgaben', 'kontakte'):
            for w in g.werkzeugliste(plugin):
                self.assertTrue(w['annotations']['readOnlyHint'], (plugin, w['name']))
        with self.assertRaises(RuntimeError):
            g.aufrufen('kalender', 'loeschen', {'id': '1'})
        self.assertIn('LOESCHEN', g.beschreibe('kalender', 'loeschen', {'id': '1'}))
        self.assertEqual(set(g.RECHTE), set(g.PLUGINS))


if __name__ == '__main__':
    unittest.main()
