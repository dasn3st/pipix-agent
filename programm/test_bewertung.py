"""Sternebewertung: python3 test_bewertung.py"""
import os
import tempfile

tmp = os.environ['PIPIX_CONF'] = tempfile.mkdtemp()
import bericht
import lernkurve
import web_ui

web_ui.ORDNER = lernkurve.CONF = tmp
bericht.QUALITAET = os.path.join(tmp, 'qualitaet.json')
os.makedirs(os.path.join(tmp, 'berichte'))
with open(os.path.join(tmp, 'berichte', 'a.md'), 'w') as f:
    f.write('# Preise Akkus\nText')
assert web_ui.bewerte('a', 2) == ''
assert web_ui.berichte()[0]['sterne'] == 2
assert lernkurve.bewertungen()['schnitt'] == 2
assert 'schwach: Preise Akkus' in bericht.bewertung_text()
assert web_ui.bewerte('a', 9) and web_ui.bewerte('../x', 3) and web_ui.bewerte('a', '3')
assert web_ui.bewerte('a', 0) == '' and lernkurve.bewertungen()['anzahl'] == 0 and bericht.bewertung_text() == ''
print('Bewertung ok')
