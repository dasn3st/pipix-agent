#!/usr/bin/env python3
import json, os, struct, subprocess, time
def _touch_geraet():
    """Den Touchscreen selbst finden — die event-Nummer ist auf jedem Pi anders."""
    try:
        for block in open('/proc/bus/input/devices').read().split('\n\n'):
            if 'touch' in block.lower():
                for wort in block.split():
                    if wort.startswith('event'):
                        return '/dev/input/' + wort
    except OSError:
        pass
    return '/dev/input/event0'

EV = os.environ.get('PIPIX_TOUCH') or _touch_geraet()
FMT='llHHl'; SZ=struct.calcsize(FMT); CD=3.0; last=0.0
env=os.environ.copy(); env['DISPLAY']=':0'
bus='/run/user/%d/bus' % os.stat(os.path.expanduser('~')).st_uid
if os.path.exists(bus): env['DBUS_SESSION_BUS_ADDRESS']='unix:path='+bus
STATE_DIR = os.path.expanduser('~/.config/pipix')
TOUCH_FILE = os.path.join(STATE_DIR, 'touch.json')

def touch_registrieren():
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(TOUCH_FILE, 'w') as f:
            json.dump({'ts': time.time()}, f)
    except Exception:
        pass

with open(EV,'rb') as f:
    while True:
        d=f.read(SZ)
        if len(d)<SZ: continue
        _,_,t,c,v=struct.unpack(FMT,d)
        if t in (1,3):
            now=time.time()
            if now-last>=CD:
                last=now
                try:
                    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'antouch.log'),'a') as log:
                        log.write(time.strftime('%F %T')+' angetoucht\n')
                except Exception: pass
                # Display-Avatar weiss: User ist da
                touch_registrieren()
                subprocess.run(['notify-send','-u','critical','-e','10000','PIpix','Du bist da! Womit kann ich helfen?'],env=env)
