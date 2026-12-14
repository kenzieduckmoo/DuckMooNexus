# Start DuckMoo Nexus with an empty database

This procedure is for the personal Ubuntu host at `NEXUS_LAN_HOST`. It creates a new PostgreSQL volume and schema, fresh Grafana storage, the Nexus site, Crafting Desk, and the API and retention timers. Fresh captures and polls populate PostgreSQL as they arrive. Do the Ubuntu installation and any intended disk formatting from the server console.

## Prepare and start

1. In Ubuntu, set the LAN address to `NEXUS_LAN_HOST` and enable OpenSSH. Give your normal administrator account sudo access and install its public SSH key. From your desktop, sign in directly and check `sudo -v`. Install Docker Engine and the Compose v2 plugin.
2. From the root of the repository run `python3 tools/prepare-stack.py --output /tmp/nexus-stack`. Copy that assembled directory to `/opt/duckmoo-nexus-clean`. Copy the desktop sync **public** key to that directory as `sync-key.pub`. Keep the matching private key on the desktop.
3. To enable Blizzard imports, create a private `blizzard.local` file in the assembled directory with three settings on separate lines: `BLIZZARD_CLIENT_ID`, `BLIZZARD_CLIENT_SECRET`, and `BNET_REDIRECT_URI=http://NEXUS_LAN_HOST/api/battlenet/callback`. Register that callback with the Blizzard developer client. You can omit the file if starting without Blizzard.
4. From `/opt/duckmoo-nexus-clean`, run `sudo bash clean-start.sh`. Open Nexus at `http://NEXUS_LAN_HOST/` and Grafana at `http://NEXUS_LAN_HOST:3000/`. Grafana starts with username `admin` and the locally generated password in `/opt/duckmoo-nexus-clean/.env`.

On a freshly formatted host the old database volume is already gone. Keep admin SSH separate from the upload account. Your admin account can run Compose, read the local configuration and manage systemd directly.

## Resume desktop sync with a fresh queue

Disable the old Retail and Forever tasks before connecting the new host. Verify and accept the new host key from the server console/desktop after reinstall. Use the current `Sync-Nexus.ps1`, `Sync-Helpers.ps1`, `Run-Hidden.vbs`, and `app` sources for the desktop sync. Reuse each client's source path and SSH key configuration, with a **new empty** `StateDirectory` for each client. This avoids replaying the old desktop queue into the blank database. Set `Namespace` to `retail-main-account` or `forever-main-account`. Use `MinimumSavedAt` (Unix seconds) if you want to wait for game files saved after cutover before the first upload. SavedVariables themselves may contain older in-game history, so choose which files to sync with that in mind.

Use the ordinary scheduled sync commands with the new config paths. Log out of WoW to produce a fresh save, then confirm each client's latest import and sheet. The upload receiver works with the normal restricted desktop key. The separate admin login remains usable regardless of sync state.

## Price history and storage

- The fresh stack keeps 14 days of normalized auction listings and raw successful Blizzard AH payloads. Pending raw imports are held for retry. The raw-expiration setting applies to the fresh stack. Existing installs default to keeping their raw API archives.
- Commodity price history keeps a quote near noon Chicago time per item and day for up to 180 days. The buying advisor uses the last eight weeks, checks for sufficient weekday coverage, and displays observed prices rather than guessed ones.
- The fresh stack links dated addon market observations to their first source capture. Repeated copies of the same dated observation do not recreate that relationship on every sync. Timestamp-free observations still track source sightings. Addon source archives remain on disk and need separate capacity planning.
- Existing database and Grafana files are not part of this procedure. Other homelab services and Samba are separate. Their paths and settings are documented in `Nexus/HOMELAB.md`.
