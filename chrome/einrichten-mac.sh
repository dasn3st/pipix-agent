#!/bin/bash
# Richtet "PIpix Post" auf dem Mac ein:  ./einrichten-mac.sh benutzer@pi-adresse [hostschluessel-name]
set -e
[ -n "$1" ] || { echo "Aufruf: $0 benutzer@pi-adresse [hostschluessel-name]"; exit 1; }
HIER="$(cd "$(dirname "$0")" && pwd)"
HELFER="$HOME/Library/Application Support/PIpix"
NM="$HOME/Library/Application Support/Google/Chrome/NativeMessagingHosts"
mkdir -p "$HELFER" "$NM" "$HOME/PIpix-Chrome"
cp "$HIER/pipix_post.py" "$HELFER/"; chmod 755 "$HELFER/pipix_post.py"
cp "$HIER"/erweiterung/* "$HOME/PIpix-Chrome/"
PI="$1" ALIAS="$2" HELFER="$HELFER" NM="$NM" /usr/bin/python3 - <<'PY'
import base64, hashlib, json, os
cfg = {'pi': os.environ['PI'], 'hostschluessel': os.environ['ALIAS']}
json.dump(cfg, open(os.path.join(os.environ['HELFER'], 'config.json'), 'w'))
key = json.load(open(os.path.expanduser('~/PIpix-Chrome/manifest.json')))['key']
kennung = ''.join(chr(97 + int(c, 16)) for c in hashlib.sha256(base64.b64decode(key)).hexdigest()[:32])
json.dump({'name': 'de.pipix.post', 'description': 'PIpix Post', 'type': 'stdio',
           'path': os.path.join(os.environ['HELFER'], 'pipix_post.py'),
           'allowed_origins': ['chrome-extension://%s/' % kennung]},
          open(os.path.join(os.environ['NM'], 'de.pipix.post.json'), 'w'), indent=2)
print('Kennung der Erweiterung:', kennung)
PY
echo "Fertig. In Chrome: chrome://extensions -> Entwicklermodus -> 'Entpackte Erweiterung laden' -> $HOME/PIpix-Chrome"
