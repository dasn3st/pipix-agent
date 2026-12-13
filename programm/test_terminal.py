import base64, time
import terminal
n = 0
def ok(was, wahr):
    global n; assert wahr, was; n += 1
def hole(k, bis, stelle=0, zeit=8):
    aus, ende = b'', time.time() + zeit
    while bis not in aus and time.time() < ende:
        r = terminal.lesen(k, 'ich', stelle, warten=1)
        if r is None: break
        aus += base64.b64decode(r['b64']); stelle = r['bis']
        if r['vorbei']: break
    return aus, stelle
tipp = lambda k, t, wem='ich': terminal.tippen(k, wem, base64.b64encode(t.encode()).decode())
k = terminal.start('ich', ['/bin/sh'], 90, 30)
ok('startet', k)
tipp(k, 'echo $((6*7))-ok; stty size\n')
aus, _ = hole(k, b'30 90')
ok('Befehl laeuft', b'42-ok' in aus); ok('Groesse stimmt', b'30 90' in aus)
ok('fremde Anmeldung sieht nichts', terminal.lesen(k, 'fremd', 0, 0) is None and not tipp(k, 'x', 'fremd'))
a, b = terminal.start('ich', ['/bin/sh']), terminal.start('ich', ['/bin/sh'])
ok('hoechstens drei', a and b and terminal.start('ich', ['/bin/sh']) == '')
terminal.ende(a, 'ich'); ok('beendet', terminal.lesen(a, 'ich', 0, 0) is None)
tipp(k, 'exit\n'); hole(k, b'\x00nie', 0, 5)
ok('exit wird gemeldet', terminal.lesen(k, 'ich', 0, 0)['vorbei'])
terminal.aufraeumen(time.time() + 100); ok('ohne Zuhoerer geschlossen', not terminal._sitzungen)
print('%d Pruefungen ok' % n)
