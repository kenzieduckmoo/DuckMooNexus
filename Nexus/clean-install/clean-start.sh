#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
[[ $EUID == 0 && $PWD == /opt/duckmoo-nexus-clean ]] || {
    echo 'Run with sudo from the assembled stack at /opt/duckmoo-nexus-clean.' >&2
    exit 1
}
for path in web/Dockerfile craft-engine/Dockerfile app/craftingdesk/hosted_server.py; do
    [[ -f "$path" ]] || { echo "Missing assembled source: $path" >&2; exit 1; }
done
docker compose version >/dev/null
[[ -f sync-key.pub ]] && ssh-keygen -l -f sync-key.pub >/dev/null || {
    echo 'Copy the desktop sync public key into this folder as sync-key.pub.' >&2
    exit 1
}
if docker volume inspect duckmoo-nexus-clean_db >/dev/null 2>&1; then
    echo 'The Nexus database volume already exists. This script initializes a blank installation.' >&2
    exit 1
fi
umask 077
python3 - <<'PY'
from base64 import b64encode
from pathlib import Path
from secrets import token_hex

settings = {}
for line in Path('blizzard.local').read_text().splitlines() if Path('blizzard.local').exists() else ():
    if line.startswith(('BLIZZARD_CLIENT_ID=', 'BLIZZARD_CLIENT_SECRET=', 'BNET_REDIRECT_URI=')):
        key, value = line.split('=', 1)
        settings[key] = value

passwords = {role: token_hex(24) for role in ('nexus', 'grafana', 'nexus_web', 'nexus_oauth', 'nexus_story_writer')}
def url(role):
    return f'postgresql://{role}:{passwords[role]}@postgres/nexus'

files = {
    '.env': dict(POSTGRES_PASSWORD=passwords['nexus'], GF_DB_PASSWORD=passwords['grafana'],
                 GRAFANA_PASSWORD=token_hex(24), NEXUS_ACTIVE_MARKET_DAYS=14, NEXUS_API_RAW_DAYS=14,
                 NEXUS_MARKET_FIRST_PROVENANCE=1),
    'web.env': dict(DATABASE_URL=url('nexus_web'), OAUTH_DATABASE_URL=url('nexus_oauth'),
                    STORY_DATABASE_URL=url('nexus_story_writer'), BNET_TOKEN_KEY=b64encode(bytes.fromhex(token_hex(32))).decode(),
                    **settings),
    'api.env': {k: v for k, v in settings.items() if k.startswith('BLIZZARD_')},
    'crafting.env': dict(DATABASE_URL=url('nexus_web')),
}
for name, values in files.items():
    with Path(name).open('x') as out:
        for key, value in values.items():
            print(f'{key}={value}', file=out)

with Path('clean-roles.sql').open('x') as out:
    for role in ('nexus_web', 'nexus_oauth', 'nexus_story_writer'):
        print(f"CREATE ROLE {role} LOGIN PASSWORD '{passwords[role]}';", file=out)
    print("""
GRANT USAGE ON SCHEMA nexus TO nexus_web,nexus_oauth,nexus_story_writer;
GRANT SELECT ON ALL TABLES IN SCHEMA nexus TO nexus_web;
REVOKE ALL ON nexus.bnet_oauth_pending,nexus.bnet_oauth_connections,nexus.snapshot_chunks FROM nexus_web;
REVOKE ALL ON nexus.bnet_oauth_pending,nexus.bnet_oauth_connections,nexus.forever_protected_profiles FROM grafana;
ALTER ROLE nexus_web SET default_transaction_read_only=on;
GRANT SELECT,INSERT,UPDATE,DELETE ON nexus.bnet_oauth_pending,nexus.bnet_oauth_connections TO nexus_oauth;
GRANT SELECT,INSERT,UPDATE ON nexus.forever_protected_profiles TO nexus_oauth;
GRANT SELECT,INSERT,UPDATE ON nexus.character_stories TO nexus_story_writer;
""",file=out)
PY
compose=(docker compose --ansi never -f compose.yaml -f compose.web.yaml -f compose.crafting.yaml -f compose.engine.yaml -f compose.data.yaml)
"${compose[@]}" build ingest web craft-engine
"${compose[@]}" up -d --wait postgres
"${compose[@]}" run --rm -T ingest init
"${compose[@]}" exec -T postgres psql -U nexus -d nexus -v ON_ERROR_STOP=1 < clean-roles.sql
rm -- clean-roles.sql
install -d -m 755 /var/lib/duckmoo-nexus-sources
id duckmoo-nexus-sync >/dev/null 2>&1 || useradd --create-home --shell /bin/sh duckmoo-nexus-sync
install -d -m 700 -o duckmoo-nexus-sync -g duckmoo-nexus-sync /home/duckmoo-nexus-sync/.ssh
read -r key_type key_blob _ < sync-key.pub
[[ $key_type == ssh-ed25519 && $key_blob =~ ^[A-Za-z0-9+/=]+$ ]]
printf 'restrict,command="sudo -n /usr/bin/python3 /opt/duckmoo-nexus-clean/receiver.py" %s %s\n' "$key_type" "$key_blob" > /home/duckmoo-nexus-sync/.ssh/authorized_keys
chown duckmoo-nexus-sync:duckmoo-nexus-sync /home/duckmoo-nexus-sync/.ssh/authorized_keys
chmod 600 /home/duckmoo-nexus-sync/.ssh/authorized_keys
printf '%s\n' 'duckmoo-nexus-sync ALL=(root) NOPASSWD: /usr/bin/python3 /opt/duckmoo-nexus-clean/receiver.py' 'Defaults:duckmoo-nexus-sync env_keep += "SSH_ORIGINAL_COMMAND"' > /etc/sudoers.d/duckmoo-nexus-clean
chmod 440 /etc/sudoers.d/duckmoo-nexus-clean
visudo -cf /etc/sudoers.d/duckmoo-nexus-clean
"${compose[@]}" up -d --no-deps grafana crafting craft-engine data web

install -m 644 systemd/duckmoo-nexus-market-retention.{service,timer} /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now duckmoo-nexus-market-retention.timer
install -m 644 systemd/duckmoo-nexus-crafting-refresh.{service,timer} /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now duckmoo-nexus-crafting-refresh.timer
if grep -q '^BLIZZARD_CLIENT_SECRET=.' api.env; then
    install -m 644 systemd/duckmoo-nexus-api.{service,timer} /etc/systemd/system/
    install -m 644 nexus-forever-reference.{service,timer} /etc/systemd/system/
    systemctl daemon-reload
    systemctl enable --now duckmoo-nexus-api.timer nexus-forever-reference.timer
fi
echo 'Nexus started with a blank database. See CLEAN-REBUILD.md for desktop sync and owner access.'
