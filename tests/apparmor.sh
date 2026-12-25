#!/usr/bin/env bash
# Prüft lager/apparmor.txt im echten Container: Die App funktioniert, kommt aber in der
# Home-Assistant-Konfiguration nur an ihre eigenen Ordner.
# Braucht Linux mit AppArmor, Docker und sudo (läuft in GitHub Actions).
# Aufruf: tests/apparmor.sh <image>
set -euo pipefail
image=${1:?Image angeben}
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
name=lager-apparmor-test
profile=test_lager
port=18099

cleanup() {
  status=$?
  if [ "$status" -ne 0 ]; then
    docker logs "$name" 2>&1 | tail -30 || true
    sudo dmesg 2>/dev/null | grep "$profile" | tail -30 || true
  fi
  docker rm -f "$name" >/dev/null 2>&1 || true
  sudo apparmor_parser -R "$work/profile" 2>/dev/null || true
  sudo rm -rf "$work"
}
trap cleanup EXIT
fail() { echo "FEHLER: $*" >&2; exit 1; }

# Der Supervisor ersetzt den Profilnamen genauso
sed "s/^profile lager /profile $profile /" "$root/lager/apparmor.txt" > "$work/profile"
sudo apparmor_parser -r -W "$work/profile"

start() {  # start <HA-Ordner> <AppArmor-Profil>
  docker rm -f "$name" >/dev/null 2>&1 || true
  docker run -d --name "$name" --security-opt "apparmor=$2" -e LAGER_TRUSTED='*' \
    -p "127.0.0.1:$port:8099" -v "$work/data:/data" -v "$1:/homeassistant" "$image" >/dev/null
  for _ in $(seq 40); do
    curl -fsS "http://127.0.0.1:$port/api/items" >/dev/null 2>&1 && return
    sleep 0.5
  done
  fail "App startet nicht ($2)"
}
py() { docker exec "$name" python -c "$1"; }
denied() {  # denied <Beschreibung> <Python-Code>: muss an fehlenden Rechten scheitern
  py "
try:
    $2
except PermissionError:
    pass
else:
    raise SystemExit('nicht gesperrt')" || fail "$1"
  echo "ok: gesperrt – $1"
}

# 1. Frische Home-Assistant-Konfiguration: übergeordnete Ordner fehlen noch
mkdir -p "$work/data" "$work/neu"
start "$work/neu" "$profile"
sudo test -f "$work/neu/custom_components/lager/connection.json" || fail "Integration fehlt"
sudo test -f "$work/neu/blueprints/automation/lager/wo_ist.yaml" || fail "Blueprint fehlt"
echo "ok: Erstinstallation"

# 2. Bestehende Konfiguration (gehört einem anderen Benutzer) mit alter Lager-Version
ha=$work/ha
mkdir -p "$ha"/{.storage,custom_components/{lager,andere},blueprints/automation/andere}
echo '{"version": "0.0.1"}' > "$ha/custom_components/lager/manifest.json"
for f in secrets.yaml configuration.yaml .storage/auth custom_components/andere/__init__.py \
         blueprints/automation/andere/x.yaml; do echo geheim > "$ha/$f"; done
sudo chown -R 1000:1000 "$ha"

start "$ha" docker-default
py "open('/homeassistant/secrets.yaml').read()" || fail "Gegenprobe: ohne Profil sollte Lesen gehen"
echo '{"version": "0.0.1"}' | sudo tee "$ha/custom_components/lager/manifest.json" >/dev/null

start "$ha" "$profile"
sudo grep -q '"domain": "lager"' "$ha/custom_components/lager/manifest.json" || fail "Integration nicht aktualisiert"
sudo test ! -e "$ha/custom_components/lager.tmp" || fail "lager.tmp nicht aufgeräumt"
echo "ok: Aktualisierung"

for f in secrets.yaml configuration.yaml .storage/auth custom_components/andere/__init__.py \
         blueprints/automation/andere/x.yaml; do
  denied "$f lesen" "open('/homeassistant/$f').read()"
  denied "$f ändern" "open('/homeassistant/$f', 'a')"
  denied "$f löschen" "__import__('os').unlink('/homeassistant/$f')"
done
denied "neue Datei anlegen" "open('/homeassistant/neu.yaml', 'w')"
denied "neue Integration anlegen" "__import__('os').mkdir('/homeassistant/custom_components/neu')"
denied "Ordner auflisten" "__import__('os').listdir('/homeassistant')"
denied "Shell starten" "__import__('subprocess').run(['/bin/sh', '-c', 'true'])"

# 3. Die App arbeitet unter dem Profil normal: Foto (> 1 MB, geht über /tmp), Export
py "
import io, json, os, urllib.request as u
from PIL import Image
base = 'http://127.0.0.1:8099/api/'
req = u.Request(base + 'items', json.dumps({'name': 'Test'}).encode(), {'Content-Type': 'application/json'})
item = json.load(u.urlopen(req))
buf = io.BytesIO()
Image.frombytes('RGB', (1200, 1000), os.urandom(3600000)).save(buf, 'PNG')
assert buf.tell() > 2**20
body = (b'--x\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.png\"\r\n'
        b'Content-Type: image/png\r\n\r\n' + buf.getvalue() + b'\r\n--x--\r\n')
u.urlopen(u.Request(f\"{base}items/{item['id']}/photos\", body, {'Content-Type': 'multipart/form-data; boundary=x'}))
assert u.urlopen(base + 'export/full.zip').read(2) == b'PK'
assert u.urlopen(base + 'export/items.csv').status == 200
"
echo "ok: Foto und Export"

docker stop -t 8 "$name" >/dev/null
[ "$(docker inspect -f '{{.State.ExitCode}}' "$name")" != 137 ] || fail "App lässt sich nicht sauber beenden"
echo "ok: sauber beendet"
echo "Alles in Ordnung"
