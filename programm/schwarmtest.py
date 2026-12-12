"""Messlauf fuer den Schwarm, laeuft auf dem Pi. Standard: trocken (suchen und lesen, kein Modell, 0 Tokens).

  python3 schwarmtest.py --form lang --welle 10 --von 0 --anzahl 20 [--mit-modell]
Ausgabe: eine JSON-Zeile. Die gelernte Wellengroesse (schwarm.json) bleibt unberuehrt.
"""
import argparse, json, os, sys, threading, time

PROGRAMME = [('Debian', 'https://www.debian.org/releases/'), ('Ubuntu', 'https://releases.ubuntu.com/'),
    ('Fedora', 'https://endoflife.date/fedora'), ('Kali Linux', 'https://www.kali.org/releases/'),
    ('Rust', 'https://github.com/rust-lang/rust/releases.atom'), ('Go', 'https://go.dev/doc/devel/release'),
    ('Python', 'https://www.python.org/downloads/'), ('PHP', 'https://www.php.net/releases/'),
    ('PostgreSQL', 'https://www.postgresql.org/support/versioning/'), ('MariaDB', 'https://endoflife.date/mariadb'),
    ('Redis', 'https://github.com/redis/redis/releases.atom'), ('Nginx', 'https://nginx.org/en/download.html'),
    ('Git', 'https://git-scm.com/'), ('Docker Engine', 'https://endoflife.date/docker-engine'),
    ('Ansible', 'https://github.com/ansible/ansible/releases.atom'), ('Blender', 'https://www.blender.org/download/'),
    ('GIMP', 'https://www.gimp.org/downloads/'), ('Inkscape', 'https://inkscape.org/release/'),
    ('VLC', 'https://www.videolan.org/vlc/'), ('OBS Studio', 'https://github.com/obsproject/obs-studio/releases.atom'),
    ('Firefox', 'https://endoflife.date/firefox'), ('Thunderbird', 'https://www.thunderbird.net/en-US/thunderbird/releases/'),
    ('LibreOffice', 'https://www.libreoffice.org/download/download-libreoffice/'), ('Kubernetes', 'https://kubernetes.io/releases/'),
    ('Grafana', 'https://github.com/grafana/grafana/releases.atom'), ('Prometheus', 'https://github.com/prometheus/prometheus/releases.atom'),
    ('Jellyfin', 'https://github.com/jellyfin/jellyfin/releases.atom'), ('Pi-hole', 'https://github.com/pi-hole/pi-hole/releases.atom'),
    ('WireGuard', 'https://www.wireguard.com/install/'), ('Tailscale', 'https://github.com/tailscale/tailscale/releases.atom'),
    ('Syncthing', 'https://github.com/syncthing/syncthing/releases.atom'), ('Immich', 'https://github.com/immich-app/immich/releases.atom'),
    ('Gitea', 'https://github.com/go-gitea/gitea/releases.atom'), ('Ollama', 'https://github.com/ollama/ollama/releases.atom'),
    ('Home Assistant', 'https://github.com/home-assistant/core/releases.atom'), ('Nextcloud', 'https://github.com/nextcloud/server/releases.atom'),
    ('Node.js', 'https://endoflife.date/nodejs'), ('Django', 'https://www.djangoproject.com/download/'),
    ('Vue', 'https://github.com/vuejs/core/releases.atom'), ('Svelte', 'https://github.com/sveltejs/svelte/releases.atom')]
FORMEN = {'kurz': lambda n, u: '%s latest release' % n,
          'kurzde': lambda n, u: '%s neueste Version' % n,
          'lang': lambda n, u: '%s: aktuelle stabile Version und Release-Datum laut offizieller Seite' % n,
          'adresse': lambda n, u: '%s: aktuelle Version laut %s' % (n, u)}


def grund(e):
    """Warum kam nichts? Aus den Arbeitsschritten des Subagenten."""
    s = ' | '.join(e.get('schritte') or [])
    if e.get('gesperrt') or 'blockiert' in s:
        return 'gesperrt'
    if '0 passende Treffer' in s or 'suche fehlgeschlagen' in s:
        return 'suche ohne Treffer'
    if 'zu wenig Text' in s or 'Seite fehlgeschlagen' in s:
        return 'Seiten nicht lesbar'
    return str(e.get('fehler', 'unbekannt'))[:40]


def frei():
    for z in open('/proc/meminfo'):
        if z.startswith('MemAvailable'):
            return int(z.split()[1]) // 1024


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--form', choices=FORMEN, default='lang')
    p.add_argument('--welle', type=int, default=10)
    p.add_argument('--von', type=int, default=0)
    p.add_argument('--anzahl', type=int, default=20)
    p.add_argument('--mit-modell', action='store_true')
    a = p.parse_args()
    if not a.mit_modell:
        os.environ['PIPIX_TROCKEN'] = '1'
    import subagent
    themen = [FORMEN[a.form](n, u) for n, u in PROGRAMME[a.von:a.von + a.anzahl]]
    tief, last, ende = [frei()], [0.0], []

    def messen():
        while not ende:
            tief[0] = min(tief[0], frei())
            last[0] = max(last[0], os.getloadavg()[0])
            time.sleep(0.5)
    import team                                   # Bildschirm mitnehmen
    was = 'Messlauf %s: %d Themen, Welle %d' % (a.form, len(themen), a.welle)
    team._anzeige(was, True)
    t = threading.Thread(target=messen)
    t.start()
    t0, ergebnisse = time.time(), []
    for i in range(0, len(themen), a.welle):
        ergebnisse += subagent._welle(themen[i:i + a.welle], subagent.FRIST)    # ohne Selbstregelung
    ende.append(1)
    t.join()
    team._anzeige('Messlauf %s fertig' % a.form, False)
    fehlt = [(PROGRAMME[a.von + i][0], grund(e)) for i, e in enumerate(ergebnisse) if e.get('fehler')]
    gruende = {}
    for _, g in fehlt:
        gruende[g] = gruende.get(g, 0) + 1
    dauer = time.time() - t0
    print(json.dumps({'form': a.form, 'welle': a.welle, 'themen': len(themen), 'treffer': len(themen) - len(fehlt),
                      'dauer_s': round(dauer), 'treffer_je_min': round(60 * (len(themen) - len(fehlt)) / dauer, 1),
                      'frei_min_MB': tief[0], 'last_max': round(last[0], 1),
                      'gesperrt': sum(bool(e.get('gesperrt')) for e in ergebnisse),
                      'gruende': gruende, 'fehlt': [n for n, _ in fehlt]}, ensure_ascii=False))


if __name__ == '__main__':
    sys.path.insert(0, os.path.expanduser('~/pipix'))
    main()
