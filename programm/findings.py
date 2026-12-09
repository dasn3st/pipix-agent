#!/usr/bin/env python3
"""PIpix Findings: strukturierte Pentest-Ergebnisse mit Baseline-Diff.

Speichert Ziele und Befunde in SQLite, parst nmap-XML, erkennt Aenderungen
gegenueber dem letzten Scan und erzeugt Markdown-Berichte.

CLI:
  findings.py --scan <ziel> [--ports top|all|80,443] [--scripts smb-vuln*]
  findings.py --befunde [--schweregrad hoch|kritisch]
  findings.py --bericht
  findings.py --ziele
  findings.py --diff <ziel>
"""
import json, os, re, subprocess, sys, time, xml.etree.ElementTree as ET

DB = os.path.expanduser('~/.config/pipix/findings.db')

# Port -> (Schweregrad, Begruendung)
RISIKO_PORTS = {
    21:   ('hoch',     'FTP — oft unverschluesselt'),
    23:   ('kritisch', 'Telnet — Klartext-Login'),
    69:   ('hoch',     'TFTP — kein Auth'),
    111:  ('mittel',   'rpcbind — Info-Leak'),
    135:  ('hoch',     'MSRPC'),
    139:  ('hoch',     'NetBIOS — Ransomware-Vektor'),
    445:  ('hoch',     'SMB — Ransomware-Vektor'),
    512:  ('kritisch', 'rexec — Klartext'),
    513:  ('kritisch', 'rlogin — Klartext'),
    514:  ('kritisch', 'rsh — Klartext'),
    1433: ('hoch',     'MSSQL'),
    1521: ('mittel',   'Oracle DB'),
    2049: ('hoch',     'NFS — oft ohne Auth'),
    3306: ('mittel',   'MySQL — oft schwach konfiguriert'),
    3389: ('hoch',     'RDP — Bruteforce-Ziel'),
    5432: ('mittel',   'PostgreSQL'),
    5900: ('hoch',     'VNC — oft ohne Passwort'),
    6379: ('hoch',     'Redis — oft ohne Auth'),
    8080: ('info',     'HTTP-Alt'),
    8443: ('info',     'HTTPS-Alt'),
    9200: ('hoch',     'Elasticsearch — oft ohne Auth'),
    11211:('hoch',     'Memcached — Amplification'),
    27017:('hoch',     'MongoDB — oft ohne Auth'),
    22:   ('info',     'SSH'),
    80:   ('info',     'HTTP'),
    443:  ('info',     'HTTPS'),
    53:   ('info',     'DNS'),
    25:   ('info',     'SMTP'),
    110:  ('mittel',   'POP3 — oft Klartext'),
    143:  ('mittel',   'IMAP — oft Klartext'),
}


def _c():
    c = __import__('sqlite3').connect(DB)
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('''CREATE TABLE IF NOT EXISTS ziele(
        ip TEXT PRIMARY KEY, mac TEXT, hersteller TEXT, name TEXT,
        erst_gesehen REAL, letzt_gesehen REAL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS befunde(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ziel_ip TEXT NOT NULL, port INTEGER NOT NULL, protokoll TEXT DEFAULT 'tcp',
        dienst TEXT, version TEXT, script_out TEXT,
        schweregrad TEXT DEFAULT 'info', quelle TEXT DEFAULT 'nmap',
        erst_gesehen REAL, letzt_gesehen REAL, aktiv INTEGER DEFAULT 1,
        UNIQUE(ziel_ip, port, protokoll))''')
    c.execute('''CREATE TABLE IF NOT EXISTS scans(
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, typ TEXT, ziel TEXT,
        zusammenfassung TEXT, rohdaten TEXT)''')
    return c


def schweregrad(port, dienst='', version=''):
    """Bestimmt Schweregrad aus Port + Dienst + Version."""
    if port in RISIKO_PORTS:
        return RISIKO_PORTS[port]
    # Sehr alte Versionen
    if version:
        m = re.search(r'(\d+)\.(\d+)', version)
        if m:
            haupt = int(m.group(1))
            if haupt and haupt < 2:
                return ('hoch', f'{dienst} {version} — veraltet')
    return ('info', dienst or 'unbekannt')


def nmap_xml(ziel, ports='top', scripts=None, timeout=300):
    """Fuehrt nmap aus und parst die XML-Ausgabe. Gibt Liste von Port-Dicts."""
    cmd = ['sudo', '-n', 'nmap', '-oX', '-', '-sV', '-T4', '--open']
    if ports == 'all':
        cmd += ['-p-']
    elif ports == 'top':
        cmd += ['--top-ports', '1000']
    else:
        cmd += ['-p', ports]
    if scripts:
        cmd += ['--script', scripts]
    cmd.append(ziel)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        xml = r.stdout
    except subprocess.TimeoutExpired:
        return [], f'Timeout nach {timeout}s'
    except Exception as e:
        return [], f'Fehler: {e}'
    if '<nmaprun' not in xml:
        return [], f'nmap lieferte kein XML (rc={r.returncode}): {(r.stderr or xml)[:200]}'
    try:
        root = ET.fromstring(xml)
    except Exception as e:
        return [], f'XML-Parse-Fehler: {e}'
    treffer = []
    for host in root.iter('host'):
        ip = ''
        mac = ''
        hersteller = ''
        for a in host.iter('address'):
            if a.get('addrtype') == 'ipv4':
                ip = a.get('addr', '')
            elif a.get('addrtype') == 'mac':
                mac = a.get('addr', '')
                hersteller = a.get('vendor', '')
        for port in host.iter('port'):
            state = port.find('state')
            if state is None or state.get('state') != 'open':
                continue
            svc = port.find('service')
            name = svc.get('name', '') if svc is not None else ''
            produkt = svc.get('product', '') if svc is not None else ''
            version = svc.get('version', '') if svc is not None else ''
            zusammen = (produkt + ' ' + version).strip()
            scripts_txt = []
            for sc in port.iter('script'):
                scripts_txt.append(f"{sc.get('id','')}: {(sc.get('output','') or '')[:200]}")
            treffer.append({
                'ip': ip or ziel,
                'mac': mac,
                'hersteller': hersteller,
                'port': int(port.get('portid', 0)),
                'protokoll': port.get('protocol', 'tcp'),
                'dienst': name,
                'version': zusammen,
                'scripts': ' | '.join(scripts_txt)[:800],
            })
    return treffer, ''


def _ports_im_bereich(ports_spec, gefunden):
    """Gibt die Ports zurueck, die im Scan-Bereich liegen.
    Nur diese duerfen als 'geschlossen' markiert werden.
    ports_spec: 'all' | 'top' | '22,80,443' | '1-1024'
    """
    if ports_spec in ('all', 'top'):
        return None  # None = alle bisherigen Ports pruefen
    erlaubt = set()
    for teil in str(ports_spec).split(','):
        teil = teil.strip()
        if '-' in teil:
            try:
                a, b = teil.split('-', 1)
                erlaubt.update(range(int(a), int(b) + 1))
            except Exception:
                pass
        elif teil.isdigit():
            erlaubt.add(int(teil))
    return erlaubt


def speichere_scan(ziel, ports, quelle='nmap', ports_spec='top'):
    """Speichert Ports, aktualisiert Ziele, gibt Diff zurueck.

    Diff-Format: {'neu': [...], 'weg': [...], 'unveraendert': n}
    """
    jetzt = time.time()
    c = _c()
    # Ziel anlegen/aktualisieren
    mac = ports[0].get('mac', '') if ports else ''
    herst = ports[0].get('hersteller', '') if ports else ''
    row = c.execute('SELECT erst_gesehen FROM ziele WHERE ip=?', (ziel,)).fetchone()
    if row:
        c.execute('UPDATE ziele SET letzt_gesehen=?, mac=COALESCE(NULLIF(?,\'\'), mac), '
                  'hersteller=COALESCE(NULLIF(?,\'\'), hersteller) WHERE ip=?',
                  (jetzt, mac, herst, ziel))
    else:
        c.execute('INSERT INTO ziele(ip,mac,hersteller,erst_gesehen,letzt_gesehen) VALUES(?,?,?,?,?)',
                  (ziel, mac, herst, jetzt, jetzt))
    # Alte Befunde als inaktiv markieren (werden gleich reaktiviert falls noch offen)
    alte = {r[0]: r[1] for r in c.execute(
        'SELECT port, schweregrad FROM befunde WHERE ziel_ip=? AND aktiv=1', (ziel,)).fetchall()}
    # Neue/aktualisierte Befunde
    neu = []
    for p in ports:
        schwere, grund = schweregrad(p['port'], p.get('dienst', ''), p.get('version', ''))
        vorhanden = c.execute('SELECT id FROM befunde WHERE ziel_ip=? AND port=? AND protokoll=?',
                              (ziel, p['port'], p['protokoll'])).fetchone()
        if vorhanden:
            c.execute('''UPDATE befunde SET dienst=?, version=?, script_out=?, schweregrad=?,
                         letzt_gesehen=?, aktiv=1 WHERE id=?''',
                      (p.get('dienst', ''), p.get('version', ''), p.get('scripts', ''),
                       schwere, jetzt, vorhanden[0]))
        else:
            c.execute('''INSERT INTO befunde(ziel_ip,port,protokoll,dienst,version,script_out,
                         schweregrad,quelle,erst_gesehen,letzt_gesehen,aktiv)
                         VALUES(?,?,?,?,?,?,?,?,?,?,1)''',
                      (ziel, p['port'], p['protokoll'], p.get('dienst', ''),
                       p.get('version', ''), p.get('scripts', ''), schwere, quelle, jetzt, jetzt))
            neu.append({'port': p['port'], 'dienst': p.get('dienst', ''),
                        'version': p.get('version', ''), 'schweregrad': schwere, 'grund': grund})
    # Ports die vorher offen waren und jetzt fehlen -> inaktiv.
    # WICHTIG: nur Ports innerhalb des gescannten Bereichs werten, sonst
    # entstehen falsche 'ZU'-Meldungen bei Teilscans.
    aktuelle_ports = {p['port'] for p in ports}
    bereich = _ports_im_bereich(ports_spec, aktuelle_ports)
    weg = [port for port in alte
           if port not in aktuelle_ports and (bereich is None or port in bereich)]
    for port in weg:
        c.execute('UPDATE befunde SET aktiv=0, letzt_gesehen=? WHERE ziel_ip=? AND port=?',
                  (jetzt, ziel, port))
    c.commit()
    c.execute('INSERT INTO scans(ts,typ,ziel,zusammenfassung,rohdaten) VALUES(?,?,?,?,?)',
              (jetzt, 'nmap', ziel, f'{len(ports)} offene Ports, {len(neu)} neu, {len(weg)} weg', ''))
    c.commit()
    c.close()
    return {'neu': neu, 'weg': weg, 'unveraendert': len(aktuelle_ports) - len(neu),
            'gesamt': len(aktuelle_ports)}


def befunde(schweregrad_filter=None, limit=100, nur_aktiv=True):
    """Liste der Befunde, sortiert nach Schweregrad."""
    c = _c()
    sql = 'SELECT ziel_ip, port, protokoll, dienst, version, schweregrad, erst_gesehen, letzt_gesehen FROM befunde'
    bedingungen = []
    if nur_aktiv:
        bedingungen.append('aktiv=1')
    if schweregrad_filter:
        bedingungen.append("schweregrad=?")
    if bedingungen:
        sql += ' WHERE ' + ' AND '.join(bedingungen)
    sql += ' ORDER BY CASE schweregrad WHEN "kritisch" THEN 0 WHEN "hoch" THEN 1 WHEN "mittel" THEN 2 ELSE 3 END, ziel_ip, port LIMIT ?'
    args = ([schweregrad_filter] if schweregrad_filter else []) + [limit]
    zeilen = c.execute(sql, args).fetchall()
    c.close()
    return zeilen


def ziele():
    c = _c()
    z = c.execute('SELECT ip, mac, hersteller, erst_gesehen, letzt_gesehen FROM ziele ORDER BY ip').fetchall()
    c.close()
    return z


def diffs_zaehlen():
    """Wie viele kritische/hohe Befunde sind aktuell offen?"""
    c = _c()
    z = c.execute("""SELECT schweregrad, COUNT(*) FROM befunde WHERE aktiv=1
                     GROUP BY schweregrad""").fetchall()
    c.close()
    return dict(z)


def bericht():
    """Markdown-Bericht aller aktiven Befunde."""
    zeilen = ['# PIpix Netzwerk-Bericht', f'_Erstellt: {time.strftime("%d.%m.%Y %H:%M")}_', '']
    zz = ziele()
    zeilen.append(f'**{len(zz)} Ziele bekannt**')
    zeilen.append('')
    if zz:
        zeilen.append('## Ziele')
        zeilen.append('| IP | MAC | Hersteller | Zuletzt gesehen |')
        zeilen.append('|---|---|---|---|')
        for ip, mac, herst, erst, letzt in zz:
            zeilen.append(f'| {ip} | {mac or "—"} | {herst or "—"} | {time.strftime("%d.%m. %H:%M", time.localtime(letzt))} |')
        zeilen.append('')
    nach_schwere = {}
    for b in befunde(limit=500):
        nach_schwere.setdefault(b[5], []).append(b)
    reihenfolge = [('kritisch', '🔴 Kritisch'), ('hoch', '🟠 Hoch'),
                   ('mittel', '🟡 Mittel'), ('info', '🔵 Info')]
    for key, titel in reihenfolge:
        gruppe = nach_schwere.get(key, [])
        if not gruppe:
            continue
        zeilen.append(f'## {titel} ({len(gruppe)})')
        zeilen.append('| Ziel | Port | Dienst | Version | Erst gesehen |')
        zeilen.append('|---|---|---|---|---|')
        for ip, port, proto, dienst, version, schwere, erst, letzt in gruppe[:40]:
            zeilen.append(f'| {ip} | {port}/{proto} | {dienst or "?"} | {(version or "?")[:40]} | {time.strftime("%d.%m.", time.localtime(erst))} |')
        zeilen.append('')
    if not nach_schwere:
        zeilen.append('_Keine Befunde — noch kein Scan gelaufen._')
    return '\n'.join(zeilen)


def diff_text(diff):
    """Kurze, lesbare Diff-Zusammenfassung."""
    teile = [f"{diff['gesamt']} offene Ports"]
    if diff['neu']:
        teile.append(f"🔴 {len(diff['neu'])} NEU: " +
                     ', '.join(f"{n['port']}/{n['dienst'] or '?'}" for n in diff['neu'][:6]))
    if diff['weg']:
        teile.append(f"🟢 {len(diff['weg'])} ZU: " + ', '.join(str(p) for p in diff['weg'][:6]))
    if not diff['neu'] and not diff['weg'] and diff['gesamt']:
        teile.append('keine Aenderung')
    return ' | '.join(teile)


# --- CLI --------------------------------------------------------------------
def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 1
    if a[0] == '--scan':
        if len(a) < 2:
            print('Ziel fehlt')
            return 1
        ziel = a[1]
        ports = 'top'
        scripts = None
        for i, arg in enumerate(a):
            if arg == '--ports' and i + 1 < len(a):
                ports = a[i + 1]
            if arg == '--scripts' and i + 1 < len(a):
                scripts = a[i + 1]
        print(f'Scanne {ziel} (ports={ports})...')
        treffer, fehler = nmap_xml(ziel, ports, scripts)
        if fehler:
            print(f'Fehler: {fehler}')
            return 1
        diff = speichere_scan(ziel, treffer, ports_spec=ports)
        print(diff_text(diff))
        for p in treffer:
            print(f"  {p['port']}/{p['protokoll']:<4} {p['dienst']:<10} {p['version'][:40]}")
        return 0
    if a[0] == '--befunde':
        filt = None
        for i, arg in enumerate(a):
            if arg == '--schweregrad' and i + 1 < len(a):
                filt = a[i + 1]
        for ip, port, proto, dienst, version, schwere, erst, letzt in befunde(filt):
            print(f'[{schwere:8}] {ip}:{port}/{proto} {dienst} {version[:30]}')
        return 0
    if a[0] == '--bericht':
        print(bericht())
        return 0
    if a[0] == '--ziele':
        for ip, mac, herst, erst, letzt in ziele():
            print(f'{ip:<16} {mac or "—":<18} {herst or "—":<20} {time.strftime("%d.%m. %H:%M", time.localtime(letzt))}')
        return 0
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main())
