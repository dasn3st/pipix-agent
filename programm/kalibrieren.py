#!/usr/bin/env python3
"""Touch kalibrieren: vier Kreuze antippen, dann mit OK bestaetigen."""
import subprocess, tkinter as tk

GERAET = 'ADS7846 Touchscreen'
ZIELE = [(40, 40), (280, 40), (280, 440), (40, 440)]
EINS = [1, 0, 0, 0, 1, 0, 0, 0, 1]


def setze(m):
    subprocess.run(['xinput', 'set-prop', GERAET, 'libinput Calibration Matrix'] + [f'{v:.6f}' for v in m])


def loese(a, b):
    """Kleinste Quadrate fuer 3 Unbekannte (Gauss)."""
    g = [[sum(z[i] * z[j] for z in a) for j in range(3)] + [sum(z[i] * v for z, v in zip(a, b))] for i in range(3)]
    for i in range(3):
        p = max(range(i, 3), key=lambda r: abs(g[r][i]))
        g[i], g[p] = g[p], g[i]
        for r in range(3):
            if r != i:
                f = g[r][i] / g[i][i]
                g[r] = [x - f * y for x, y in zip(g[r], g[i])]
    return [g[i][3] / g[i][i] for i in range(3)]


root = tk.Tk()
root.geometry('320x480+0+0')
root.attributes('-fullscreen', True, '-topmost', True)
c = tk.Canvas(root, width=320, height=480, bg='white', highlightthickness=0)
c.pack()
punkte, warten = [], []


def text(t, y=240):
    c.create_text(160, y, text=t, width=290, justify='center', font=('DejaVu Sans', -16))


def kreuz():
    c.delete('all')
    x, y = ZIELE[len(punkte)]
    c.create_line(x - 18, y, x + 18, y, width=3, fill='red')
    c.create_line(x, y - 18, x, y + 18, width=3, fill='red')
    text(f'Kreuz {len(punkte) + 1} von 4 antippen')


def neu():
    for w in warten:
        root.after_cancel(w)
    warten.clear()
    punkte.clear()
    setze(EINS)
    kreuz()


def tipp(e):
    if len(punkte) < 4:
        punkte.append((e.x_root / 320, e.y_root / 480))
        if len(punkte) < 4:
            return kreuz()
        a = [(x, y, 1) for x, y in punkte]
        try:
            m = loese(a, [z[0] / 320 for z in ZIELE]) + loese(a, [z[1] / 480 for z in ZIELE]) + [0, 0, 1]
        except ZeroDivisionError:
            return neu()
        fehler = max(abs((m[0] * x + m[1] * y + m[2]) * 320 - z[0]) + abs((m[3] * x + m[4] * y + m[5]) * 480 - z[1])
                     for (x, y), z in zip(punkte, ZIELE))
        print('punkte', punkte, 'matrix', m, 'fehler', fehler, flush=True)
        if fehler > 40:
            return neu()
        punkte.append(m)
        setze(m)
        c.delete('all')
        text('Passt der Finger? Dann OK antippen.\nSonst 20 Sekunden warten.', 120)
        c.create_rectangle(90, 200, 230, 290, width=3, outline='green')
        text('OK', 245)
        warten.append(root.after(20000, neu))
    elif 90 <= e.x_root <= 230 and 200 <= e.y_root <= 290:
        m = punkte[4]
        conf = ('Section "InputClass"\n Identifier "pipix touch"\n MatchProduct "ADS7846 Touchscreen"\n'
                ' MatchDevicePath "/dev/input/event*"\n Option "CalibrationMatrix" "'
                + ' '.join(f'{v:.6f}' for v in m) + '"\nEndSection\n')
        subprocess.run(['sudo', '-n', 'tee', '/etc/X11/xorg.conf.d/99-pipix-touch.conf'],
                       input=conf, text=True, stdout=subprocess.DEVNULL, check=True)
        print('gespeichert', flush=True)
        root.destroy()


c.bind('<ButtonRelease-1>', tipp)
neu()
root.mainloop()
