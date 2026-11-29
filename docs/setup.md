# Set up DBaba on your own server

Use a trusted complete release containing the local screen (`app/local/`).
Older fallback releases lack screen password protection; do not use them
for this guide. Choose one installation method below. Commands using release
files start at the top-level directory of the extracted release.

## Linux (systemd)

Supported systems: Ubuntu 22.04/24.04, Debian 12, AlmaLinux 9 and Rocky Linux 9.
Install Python 3.11 or newer with virtual environment support, curl and
systemd. A local database client is needed for optional account creation.
See the [Linux requirements](../deploy/onprem/README.md) for distribution-specific commands.

For a normal user installation:

```sh
DBABA_SRC=. bash deploy/onprem/install.sh
```

Or, for a system-wide installation:

```sh
sudo env DBABA_SRC=. bash deploy/onprem/install.sh
```

Choose a free screen port (default 8765), a private screen password of at
least eight characters and a database option. Choose database setup later
if you already have a restricted database account. Optional automatic
account creation shows the SQL and asks for approval; its monitoring grants
are broad, so review them before accepting.

A user installation lives in `~/dbaba` and uses a user systemd service.
Boot startup may require administrator approval for lingering. A system-wide
installation lives in `/opt/dbaba` and uses a dedicated unprivileged service
account. The installer checks health and loopback binding.

Update with the same install command from a newer trusted release and the
same account and installation mode. It stages the new code and attempts
rollback if activation fails. Back up `dbaba.json` and `data/` beforehand;
code rollback does not roll back data.

Uninstall using the matching command after backing up your data:

```sh
bash ~/dbaba/uninstall.sh
# Or, for the system-wide installation:
sudo bash /opt/dbaba/uninstall.sh
```

Confirm removal when prompted. Review any separate database-account removal
prompt; keep an account if another application uses it.

## Docker

Install Docker and its Compose plugin. In Bash, enter a private screen
password of at least eight characters:

```sh
read -rs -p "Screen password: " DBABA_PASSWORD
echo
export DBABA_PASSWORD
docker compose -f deploy/onprem/docker/docker-compose.example.yml up -d --build
unset DBABA_PASSWORD
```

Keep the host port mapping on `127.0.0.1:8765:8765` and use a trusted Docker
network. For a database on the host use `host.docker.internal`; for a database
on the same trusted container network use its service name. Have the database
administrator restrict network access.

The named volume mounted at `/data` preserves settings and data. Back it up
before updating. Use the same Compose project and volume with the newer release:

```sh
docker compose -f deploy/onprem/docker/docker-compose.example.yml down
docker compose -f deploy/onprem/docker/docker-compose.example.yml up -d --build
```

Supply the screen-password environment variable privately again if required
by Compose. To uninstall the containers, run the down command alone. The
volume remains; add `-v` only if you deliberately want to delete saved data
after backing it up. See the [Docker instructions](../deploy/onprem/docker/README.md).

## Windows

Install Python 3.11 or newer with virtual environment support. Install Python
for all users if you want boot-time startup. In PowerShell, from the release
directory:

```powershell
.\deploy\onprem\windows\install.ps1
```

Choose the port and private screen password when prompted. Administrator
installation uses `%ProgramData%\DBaba` and starts at boot; normal-user
installation uses `%LOCALAPPDATA%\DBaba` and starts at sign-in. The installer
uses Task Scheduler and adds no inbound firewall rule.

Back up settings and data, then run the same installer from a newer release
using the same installation mode to update. It keeps saved settings and data
and checks the replacement release.

To uninstall, use the command matching your installation mode:

```powershell
& "$env:LOCALAPPDATA\DBaba\uninstall.ps1"
# Or, in an administrator PowerShell:
& "$env:ProgramData\DBaba\uninstall.ps1"
```

Confirm deletion only after backing up what you need. The uninstaller removes
the scheduled task and installed files; review any separate database-account prompt.

## cPanel (lite)

Use a dedicated HTTPS subdomain, Apache 2.4 authentication and a private
Python App root outside every document root. Python 3.11 or newer and
Passenger are required. This edition does not start a separate listener,
scheduler or WebSocket service.

Extract the release into `~/dbaba-app`. In Setup Python App choose that
private root, the dedicated subdomain at /, startup file
`passenger_wsgi.py` and entry point `application`. Stop the app while
preparing it. Activate the virtual environment using the command shown in
cPanel, then run:

```sh
cd ~/dbaba-app
cp deploy/onprem/cpanel/passenger_wsgi.py passenger_wsgi.py
python -m pip install -r deploy/onprem/cpanel/requirements-cpanel.txt
chmod 700 ~/dbaba-app
mkdir -p data
chmod 700 data
umask 077
htpasswd -cB "$HOME/.dbaba-htpasswd" dbaba
chmod 600 "$HOME/.dbaba-htpasswd"
```

Follow the [cPanel adapter instructions](../deploy/onprem/cpanel/README.md)
to install the supplied authentication directives, set the private screen
password and allowed hostname, and verify access before use. Apache must
protect every URL, including assets and API routes. Restart the Python App,
open the HTTPS address, pass Apache authentication, then log in to DBaba.
Do not continue if the host cannot enforce these protections.

There is no dedicated cPanel update script. For a manual update, stop the
Python App, back up private settings and data, replace release code without
overwriting them, refresh the adapter and dependencies as above, restart
and repeat the security checks in the adapter instructions. To uninstall,
stop and delete the Python App, remove its dedicated authentication
configuration and, after backing up, delete the private app and password file.

## Run manually with Python

Use Python 3.11 or newer, a private release directory and a virtual environment.
On Linux or macOS, from that directory:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m app.local serve --config dbaba.json --host 127.0.0.1 --port 8765
```

This runs in the foreground, not as an installed service. A fresh backend
creates its settings file and prints a private setup token before setup is
complete. Initialize the screen password using the token through the
[local API setup instructions](onprem/api.md); browser login alone cannot
initialize a missing screen password. Never share the token or logs containing it.

Stop the process before updating. There is no manual-mode updater or
uninstaller: preserve the configuration and data, install the newer release
and its dependencies, and restart using the same private settings path.
To remove manual mode, stop the process and delete the private release and
virtual environment; delete settings and data only after backing them up.

## Open the screen and complete setup

On the machine running DBaba (except cPanel), open http://127.0.0.1:8765.
For a remote server, use an SSH tunnel from your computer:

```sh
ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 user@server
```

Replace the SSH destination and port as needed. Verify the host fingerprint
with your administrator. Keep the tunnel open and visit the local address.
Never publish the loopback screen on the internet.

Log in with the screen password. If a database is already configured the
screen may open directly in Chat. Otherwise complete the three-step wizard:

1. Choose MySQL, MariaDB or PostgreSQL, or use Find it for me.
2. Enter the database address, port, name and restricted read-only login.
   Test the connection. If it fails or warns about write access, ask your
   database administrator to correct the account. Save and start the first scan.
3. Wait for the first scan and open the report.

Never use a database administrator login for monitoring. The installer-created
accounts can have server-wide read and monitoring access. PostgreSQL read-only
transaction defaults do not enforce a privilege boundary; administrators must
also review PUBLIC grants, role memberships and executable functions.
See the [database account and first-run guide](onprem/guide.md) for details.

Keep the configuration, data, reports and backups private. The screen
password is hashed, but the database password must be available to the local
application. Software downloads and database connections are separate
network activities; local processing does not require an external model provider.
