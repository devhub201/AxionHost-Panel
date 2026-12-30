"""One-click apps for a VPS. Every app is a fixed script from this file, run as root inside the customer's own VPS; the
customer only fills the form fields. Values reach the script as AX_<KEY> environment variables (never pasted into the script),
secret fields are encrypted until the install starts and then dropped from the database."""
import os, re, secrets, shlex

HERE = os.path.dirname(os.path.abspath(__file__))
PRELUDE = r'''set -Eeuo pipefail
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8
ax() { echo "AXP $1 $2"; }
res() { echo "AXRES $1=$2"; }
die() { echo "AXERR $*"; exit 1; }
command -v apt-get >/dev/null 2>&1 || die "This app needs a Debian or Ubuntu VPS."
APT="apt-get -y -qq -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold"
ax 5 "Updating package lists"; apt-get update -qq || die "apt update failed - is the VPS online?"
need() { for p in "$@"; do dpkg -s "$p" >/dev/null 2>&1 || $APT install "$p" >/dev/null || die "Could not install $p"; done; }
need curl ca-certificates
need_docker() {
  if ! command -v docker >/dev/null 2>&1; then ax 15 "Installing Docker"; curl -fsSL https://get.docker.com | sh >/dev/null 2>&1 || die "Docker install failed (needs nesting; ask support if this keeps failing)"; fi
  systemctl enable --now docker >/dev/null 2>&1 || service docker start >/dev/null 2>&1 || true
  for _ in $(seq 1 20); do docker info >/dev/null 2>&1 && return 0; sleep 2; done; die "Docker did not start inside this VPS"
}
pubip() { curl -fsS --max-time 8 https://api.ipify.org 2>/dev/null || hostname -I | cut -d' ' -f1; }
'''

def F(key, label, type="text", default="", required=False, secret=False, regex=None, options=None, help="", gen=False, maxlen=200, when=None):
    return dict(key=key, label=label, type=type, default=default, required=required, secret=secret, regex=regex, options=options, help=help, gen=gen, maxlen=maxlen, when=when)

PW = r"^[A-Za-z0-9!@#%^_+=.-]{8,64}$"
PWH = "8-64 characters: letters, numbers and ! @ # % ^ _ + = . -"

def A(id, name, cat, desc, ram=1, disk=2, ports=(), fields=(), script="", icon="", time="2-5 min", note="", web=True):
    return dict(id=id, name=name, cat=cat, desc=desc, ram=ram, disk=disk, ports=list(ports), fields=list(fields), script=script, icon=icon, time=time, note=note, web=web)

APPS = [
 A("ptero", "Pterodactyl Panel + Wings", "Game hosting", "Full game-server panel with its own node. Uses the AxionHost (AVM) installer: panel, database, Docker, Wings and the first node.", ram=2, disk=12, time="10-20 min", icon="P",
   note="Direct mode uses 5 of your port forwards (panel, Wings, SFTP, 2 game ports). Cloudflare mode needs a domain on Cloudflare and a tunnel token.",
   fields=[F("mode", "How will people reach it?", "select", "direct", True, options=[("direct", "This node's IP address (uses port forwards)"), ("cloudflare", "Cloudflare Tunnel with my domain")]),
           F("email", "Admin email", "text", "", True, regex=r"^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}$"),
           F("username", "Admin username", "text", "admin", True, regex=r"^[a-z0-9_]{3,32}$", help="Lowercase letters, numbers and _"),
           F("password", "Admin password", "password", "", False, secret=True, regex=PW, help=PWH + ". Leave empty to generate one.", gen=True),
           F("tz", "Timezone", "text", "Asia/Kolkata", True, regex=r"^[A-Za-z]+(?:/[A-Za-z0-9_+-]+){0,2}$"),
           F("wings", "Install Wings and add this VPS as a node", "checkbox", "1"),
           F("cf_token", "Cloudflare tunnel token", "password", "", False, secret=True, regex=r"^[A-Za-z0-9_=+/.-]{40,900}$", when=("mode", "cloudflare")),
           F("panel_domain", "Panel domain", "text", "", False, regex=r"^(?=.{4,200}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$", when=("mode", "cloudflare")),
           F("wings_domain", "Wings domain", "text", "", False, regex=r"^(?=.{4,200}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$", when=("mode", "cloudflare"))]),
 A("avm", "AxionHost bot (AVM)", "Bots", "The AxionHost VPS manager Discord bot, installed from GitHub and kept running 24/7 as a service.", ram=1, disk=2, web=False, time="3-6 min", icon="A",
   note="Needs a Discord bot token from the Discord Developer Portal. It manages LXD, so it is meant for a host, not a normal VPS.",
   fields=[F("token", "Discord bot token", "password", "", True, secret=True, regex=r"^[A-Za-z0-9._-]{50,120}$"),
           F("admin_id", "Your Discord user ID", "text", "", True, regex=r"^\d{15,22}$"),
           F("guild_id", "Discord server ID", "text", "", True, regex=r"^\d{15,22}$"),
           F("server_ip", "This node's public IP", "text", "", True, regex=r"^[0-9.]{7,15}$"),
           F("brand", "Brand name", "text", "AxionHost", True, regex=r"^[A-Za-z0-9 ._-]{2,32}$"),
           F("repo", "GitHub repository", "text", "devhub201/AVM-v1.0.1", True, regex=r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$"),
           F("gh_token", "GitHub token (only for a private repo)", "password", "", False, secret=True, regex=r"^[A-Za-z0-9_]{20,120}$")]),
 A("discordbot", "Discord bot (Python)", "Bots", "Run any Python Discord bot from a GitHub repo as a 24/7 service. Installs requirements and keeps the token in a private .env file.", ram=1, disk=2, web=False, time="2-4 min", icon="B",
   fields=[F("repo", "GitHub repository", "text", "", True, regex=r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$", help="owner/name"),
           F("branch", "Branch", "text", "main", True, regex=r"^[A-Za-z0-9_./-]{1,60}$"),
           F("entry", "Start file", "text", "bot.py", True, regex=r"^[A-Za-z0-9_./-]{1,80}\.py$"),
           F("token_var", "Token variable name", "text", "DISCORD_TOKEN", True, regex=r"^[A-Z][A-Z0-9_]{1,40}$", help="Name your bot reads the token from"),
           F("token", "Discord bot token", "password", "", True, secret=True, regex=r"^[A-Za-z0-9._-]{50,120}$"),
           F("gh_token", "GitHub token (only for a private repo)", "password", "", False, secret=True, regex=r"^[A-Za-z0-9_]{20,120}$")]),
 A("minecraft", "Minecraft server (Paper)", "Game hosting", "Fast Paper Minecraft server with the newest or a chosen version. Runs as a service and restarts if it crashes.", ram=2, disk=5, ports=[(25565, "tcp")], web=False, time="3-6 min", icon="M",
   fields=[F("version", "Minecraft version", "text", "latest", True, regex=r"^(latest|\d{1,2}\.\d{1,2}(\.\d{1,2})?)$", help="latest, or for example 1.21.4 or 26.1.2"),
           F("ram_mb", "Memory for the server (MB)", "number", "1536", True, regex=r"^\d{3,6}$"),
           F("eula", "I accept the Minecraft EULA (aka.ms/MinecraftEULA)", "checkbox", "", True)]),
 A("docker", "Docker Engine", "Developer tools", "Docker and Docker Compose, ready to use. Works inside your VPS because nesting is enabled.", ram=1, disk=3, web=False, time="1-3 min", icon="D", script=""),
 A("portainer", "Portainer", "Developer tools", "Web interface to manage Docker containers, images and volumes.", ram=1, disk=3, ports=[(9443, "https")], time="2-4 min", icon="P"),
 A("nodejs", "Node.js", "Developer tools", "Node.js LTS with npm and PM2 to keep apps running.", ram=1, disk=1, web=False, time="1-2 min", icon="N",
   fields=[F("major", "Version", "select", "22", True, options=[("18", "18"), ("20", "20 LTS"), ("22", "22 LTS")])]),
 A("python", "Python 3 tools", "Developer tools", "Python 3 with pip, venv and build tools.", ram=1, disk=1, web=False, time="1-2 min", icon="Y"),
 A("nginx", "Nginx web server", "Web", "Nginx with a starter page, enabled at boot.", ram=1, disk=1, ports=[(80, "http")], time="1 min", icon="N"),
 A("codeserver", "code-server (VS Code in browser)", "Developer tools", "VS Code in your browser, protected by a password.", ram=2, disk=3, ports=[(8080, "http")], time="2-4 min", icon="C",
   fields=[F("password", "Login password", "password", "", False, secret=True, regex=PW, help=PWH + ". Leave empty to generate one.", gen=True)]),
 A("filebrowser", "File Browser", "Web", "Upload, download and edit files from a web page.", ram=1, disk=1, ports=[(8081, "http")], time="1-2 min", icon="F",
   fields=[F("password", "Admin password", "password", "", False, secret=True, regex=PW, help=PWH + ". Leave empty to generate one.", gen=True)]),
 A("mariadb", "MariaDB database", "Databases", "MariaDB with one database and user. Only reachable from inside the VPS unless you forward the port.", ram=1, disk=2, web=False, time="1-3 min", icon="M",
   fields=[F("db", "Database name", "text", "app", True, regex=r"^[a-z][a-z0-9_]{1,30}$"), F("user", "Database user", "text", "app", True, regex=r"^[a-z][a-z0-9_]{1,30}$"),
           F("password", "User password", "password", "", False, secret=True, regex=PW, help=PWH + ". Leave empty to generate one.", gen=True)]),
 A("postgres", "PostgreSQL database", "Databases", "PostgreSQL with one database and user, local to the VPS.", ram=1, disk=2, web=False, time="1-3 min", icon="P",
   fields=[F("db", "Database name", "text", "app", True, regex=r"^[a-z][a-z0-9_]{1,30}$"), F("user", "Database user", "text", "app", True, regex=r"^[a-z][a-z0-9_]{1,30}$"),
           F("password", "User password", "password", "", False, secret=True, regex=PW, help=PWH + ". Leave empty to generate one.", gen=True)]),
 A("redis", "Redis", "Databases", "Redis server with a password, local to the VPS.", ram=1, disk=1, web=False, time="1 min", icon="R",
   fields=[F("password", "Redis password", "password", "", False, secret=True, regex=PW, help=PWH + ". Leave empty to generate one.", gen=True)]),
 A("uptimekuma", "Uptime Kuma", "Monitoring", "Self-hosted status monitor with alerts to Discord, Telegram and email.", ram=1, disk=2, ports=[(3001, "http")], time="2-4 min", icon="U"),
 A("netdata", "Netdata", "Monitoring", "Live graphs for CPU, memory, disk, network and processes.", ram=1, disk=2, ports=[(19999, "http")], time="2-5 min", icon="N"),
 A("n8n", "n8n automation", "Automation", "Build workflows between apps, like Zapier, on your own VPS.", ram=2, disk=3, ports=[(5678, "http")], time="2-4 min", icon="n"),
 A("cloudflared", "Cloudflare Tunnel (cloudflared)", "Network", "Expose web apps on your own domain without opening ports. Paste the token from Cloudflare Zero Trust.", ram=1, disk=1, web=False, time="1-2 min", icon="C",
   fields=[F("token", "Tunnel token", "password", "", True, secret=True, regex=r"^[A-Za-z0-9_=+/.-]{40,900}$")]),
 A("atyro", "Dedicated IPv4 (Atyro)", "Network", "Gives this VPS its own public IPv4 from an Atyro Cloud controller. The installer runs inside this VPS only, never on the host.", ram=1, disk=1, web=False, time="1-3 min", icon="I",
   note="Paste the whole install command Atyro gave you (curl ... | sudo bash -s -- --controller ... --token ...). The token is used once and is not kept. Only use a controller you trust: its installer runs as root inside this VPS.",
   fields=[F("cmd", "Atyro install command", "password", "", True, secret=True, maxlen=700)]),
 A("tailscale", "Tailscale", "Network", "Private network between your devices and this VPS.", ram=1, disk=1, web=False, time="1 min", icon="T",
   fields=[F("authkey", "Auth key (optional)", "password", "", False, secret=True, regex=r"^tskey-[A-Za-z0-9_-]{10,200}$", help="Without a key you get a login link in the result.")]),
]
BY_ID = {a["id"]: a for a in APPS}

# ---------------------------------------------------------------- scripts
S = {}
S["docker"] = r'''need_docker; res version "$(docker --version | cut -d' ' -f3 | tr -d ,)"; ax 100 "Done"'''
S["portainer"] = r'''need_docker
ax 55 "Starting Portainer"; docker volume create portainer_data >/dev/null; docker rm -f portainer >/dev/null 2>&1 || true
docker run -d --name portainer --restart=always -p 9443:9443 -v /var/run/docker.sock:/var/run/docker.sock -v portainer_data:/data portainer/portainer-ce:latest >/dev/null || die "Portainer did not start"
res note "Open the link and create the admin user within 5 minutes, or Portainer locks itself. If it did, run: docker restart portainer"; ax 100 "Done"'''
S["nodejs"] = r'''ax 20 "Adding the NodeSource repository"; need gnupg
curl -fsSL "https://deb.nodesource.com/setup_${AX_MAJOR}.x" | bash - >/dev/null 2>&1 || die "NodeSource setup failed"
ax 55 "Installing Node.js"; $APT install nodejs >/dev/null || die "Node.js install failed"
ax 85 "Installing PM2"; npm install -g pm2 >/dev/null 2>&1 || true
res version "$(node -v)"; ax 100 "Done"'''
S["python"] = r'''ax 40 "Installing Python"; need python3 python3-pip python3-venv python3-dev build-essential git
res version "$(python3 --version | cut -d' ' -f2)"; ax 100 "Done"'''
S["nginx"] = r'''ax 40 "Installing Nginx"; need nginx; systemctl enable --now nginx >/dev/null 2>&1 || service nginx start
echo "<h1>It works - served by nginx on AxionHost</h1>" > /var/www/html/index.html; curl -fsS http://127.0.0.1 >/dev/null || die "Nginx is not answering"
res note "Your site files live in /var/www/html"; ax 100 "Done"'''
S["codeserver"] = r'''AX_PASSWORD="${AX_PASSWORD:-$(head -c 24 /dev/urandom | base64 | tr -dc A-Za-z0-9 | head -c 16)}"
ax 25 "Installing code-server"; curl -fsSL https://code-server.dev/install.sh | sh >/dev/null 2>&1 || die "code-server install failed"
mkdir -p /root/.config/code-server; printf 'bind-addr: 0.0.0.0:8080\nauth: password\npassword: %s\ncert: false\n' "$AX_PASSWORD" > /root/.config/code-server/config.yaml; chmod 600 /root/.config/code-server/config.yaml
systemctl enable --now code-server@root >/dev/null 2>&1 || die "code-server service did not start"
for _ in $(seq 1 20); do curl -fsS -o /dev/null http://127.0.0.1:8080/healthz && break; sleep 2; done
res password "$AX_PASSWORD"; ax 100 "Done"'''
S["filebrowser"] = r'''AX_PASSWORD="${AX_PASSWORD:-$(head -c 24 /dev/urandom | base64 | tr -dc A-Za-z0-9 | head -c 16)}"
ax 30 "Installing File Browser"; curl -fsSL https://raw.githubusercontent.com/filebrowser/get/master/get.sh | bash >/dev/null 2>&1 || die "File Browser install failed"
mkdir -p /etc/filebrowser; cd /etc/filebrowser; rm -f fb.db
filebrowser -d /etc/filebrowser/fb.db config init -a 0.0.0.0 -p 8081 -r / >/dev/null; filebrowser -d /etc/filebrowser/fb.db users add admin "$AX_PASSWORD" --perm.admin >/dev/null || die "Could not create the admin user"
printf '[Unit]\nDescription=File Browser\nAfter=network.target\n[Service]\nExecStart=/usr/local/bin/filebrowser -d /etc/filebrowser/fb.db\nRestart=always\n[Install]\nWantedBy=multi-user.target\n' > /etc/systemd/system/filebrowser.service
systemctl daemon-reload; systemctl enable --now filebrowser >/dev/null 2>&1 || die "File Browser did not start"
res username admin; res password "$AX_PASSWORD"; ax 100 "Done"'''
S["mariadb"] = r'''AX_PASSWORD="${AX_PASSWORD:-$(head -c 24 /dev/urandom | base64 | tr -dc A-Za-z0-9 | head -c 16)}"
ax 30 "Installing MariaDB"; need mariadb-server; systemctl enable --now mariadb >/dev/null 2>&1 || service mariadb start
ax 75 "Creating the database"
mysql -e "CREATE DATABASE IF NOT EXISTS \`${AX_DB}\`; CREATE USER IF NOT EXISTS '${AX_USER}'@'localhost' IDENTIFIED BY '${AX_PASSWORD}'; ALTER USER '${AX_USER}'@'localhost' IDENTIFIED BY '${AX_PASSWORD}'; GRANT ALL ON \`${AX_DB}\`.* TO '${AX_USER}'@'localhost'; FLUSH PRIVILEGES;" || die "Could not create the database"
res database "$AX_DB"; res username "$AX_USER"; res password "$AX_PASSWORD"; res note "Connect from inside the VPS: mysql -u $AX_USER -p $AX_DB"; ax 100 "Done"'''
S["postgres"] = r'''AX_PASSWORD="${AX_PASSWORD:-$(head -c 24 /dev/urandom | base64 | tr -dc A-Za-z0-9 | head -c 16)}"
ax 30 "Installing PostgreSQL"; need postgresql; systemctl enable --now postgresql >/dev/null 2>&1 || service postgresql start; sleep 3
ax 75 "Creating the database"
su postgres -c "psql -v ON_ERROR_STOP=1 -c \"DO \\\$\\\$BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='${AX_USER}') THEN CREATE ROLE ${AX_USER} LOGIN PASSWORD '${AX_PASSWORD}'; ELSE ALTER ROLE ${AX_USER} PASSWORD '${AX_PASSWORD}'; END IF; END\\\$\\\$;\"" >/dev/null || die "Could not create the user"
su postgres -c "psql -tAc \"SELECT 1 FROM pg_database WHERE datname='${AX_DB}'\"" | grep -q 1 || su postgres -c "createdb -O ${AX_USER} ${AX_DB}" || die "Could not create the database"
res database "$AX_DB"; res username "$AX_USER"; res password "$AX_PASSWORD"; ax 100 "Done"'''
S["redis"] = r'''AX_PASSWORD="${AX_PASSWORD:-$(head -c 24 /dev/urandom | base64 | tr -dc A-Za-z0-9 | head -c 16)}"
ax 40 "Installing Redis"; need redis-server
sed -i '/^requirepass /d' /etc/redis/redis.conf; echo "requirepass $AX_PASSWORD" >> /etc/redis/redis.conf
systemctl enable redis-server >/dev/null 2>&1; systemctl restart redis-server || service redis-server restart || die "Redis did not start"
REDISCLI_AUTH="$AX_PASSWORD" redis-cli ping | grep -q PONG || die "Redis is not answering"
res password "$AX_PASSWORD"; res note "Listens on 127.0.0.1:6379"; ax 100 "Done"'''
S["uptimekuma"] = r'''need_docker; ax 55 "Starting Uptime Kuma"; docker rm -f uptime-kuma >/dev/null 2>&1 || true
docker run -d --restart=always -p 3001:3001 -v uptime-kuma:/app/data --name uptime-kuma louislam/uptime-kuma:1 >/dev/null || die "Uptime Kuma did not start"
res note "Open the link and create your admin account."; ax 100 "Done"'''
S["netdata"] = r'''ax 20 "Installing Netdata (this takes a few minutes)"; curl -fsSL https://get.netdata.cloud/kickstart.sh -o /tmp/netdata-kickstart.sh || die "Could not download the Netdata installer"
sh /tmp/netdata-kickstart.sh --non-interactive --disable-telemetry --stable-channel >/tmp/netdata-install.log 2>&1 || { tail -5 /tmp/netdata-install.log; die "Netdata install failed"; }
sed -i 's/^\s*bind socket to IP.*/    bind socket to IP = 0.0.0.0/' /etc/netdata/netdata.conf 2>/dev/null || true
grep -q "bind socket to IP = 0.0.0.0" /etc/netdata/netdata.conf 2>/dev/null || printf '[web]\n    bind socket to IP = 0.0.0.0\n' >> /etc/netdata/netdata.conf
systemctl restart netdata >/dev/null 2>&1 || true; res note "Netdata has no login. Do not forward its port unless you add a firewall or a tunnel."; ax 100 "Done"'''
S["n8n"] = r'''need_docker; ax 55 "Starting n8n"; docker rm -f n8n >/dev/null 2>&1 || true; docker volume create n8n_data >/dev/null
docker run -d --restart=always --name n8n -p 5678:5678 -e N8N_SECURE_COOKIE=false -e GENERIC_TIMEZONE=Asia/Kolkata -v n8n_data:/home/node/.n8n docker.n8n.io/n8nio/n8n >/dev/null || die "n8n did not start"
res note "Open the link and create the owner account."; ax 100 "Done"'''
S["atyro"] = r'''D=/root/.axapp; F=$D/atyro-install.sh; O=$D/atyro.out
ax 12 "Downloading the installer"
curl -fsS --max-time 30 --proto '=http,https' -o "$F" "$AX_URL" || die "Could not download the installer from the Atyro controller"
[ "$(wc -c < "$F")" -lt 200000 ] && head -n1 "$F" | grep -q '^#!/usr/bin/env bash' || die "The download is not the Atyro installer"
ax 30 "Running the installer (WireGuard tunnel and public IP)"
if ! bash "$F" --controller "$AX_CONTROLLER" --token "$AX_TOKEN" --adapter vps_linux > "$O" 2>&1; then
  grep -vF "$AX_TOKEN" "$O" | tail -n 6; rm -f "$F" "$O"; die "The Atyro installer failed. Check the token is new and the VPS allows WireGuard (ask support if it keeps failing)."
fi
grep -vF "$AX_TOKEN" "$O" | tail -n 4
IP=$(sed -n 's/^.*Public IPv4 \([0-9.]*\)\/32.*$/\1/p' "$O" | tail -n 1)
[ -n "$IP" ] || IP=$(sed -n 's/^ASSIGNED_IP="\(.*\)"/\1/p' /etc/atyro/agent.env 2>/dev/null | head -n 1)
rm -f "$F" "$O"
echo "$IP" | grep -Eq '^[0-9]{1,3}(\.[0-9]{1,3}){3}$' || die "The installer finished but no IP was reported"
ip -4 addr show | grep -q " $IP/" || die "The IP $IP was not added to this VPS network"
ax 85 "Checking the connection"; res ip "$IP"
OUT=$(curl -fsS --interface "$IP" --max-time 12 https://api.ipify.org 2>/dev/null || true); res outbound "${OUT:-not confirmed yet}"
systemctl is-active atyro-agent >/dev/null 2>&1 && res agent "running" || res agent "not running"
res note "Your dedicated IP is $IP. Connect to it on any port from outside, for example ssh root@$IP. Keep this VPS running so the tunnel stays up."; ax 100 "Done"'''
S["cloudflared"] = r'''ax 25 "Adding the Cloudflare repository"; need gnupg
mkdir -p --mode=0755 /usr/share/keyrings; curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg -o /usr/share/keyrings/cloudflare-main.gpg || die "Could not reach pkg.cloudflare.com"
echo 'deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main' > /etc/apt/sources.list.d/cloudflared.list
apt-get update -qq; ax 55 "Installing cloudflared"; $APT install cloudflared >/dev/null || die "cloudflared install failed"
ax 80 "Connecting the tunnel"; cloudflared service uninstall >/dev/null 2>&1 || true
cloudflared service install "$AX_TOKEN" >/dev/null 2>&1 || die "The token was rejected. Copy it again from Cloudflare Zero Trust, Networks, Tunnels."
sleep 5; systemctl is-active cloudflared >/dev/null || die "cloudflared is not running"
res note "Add public hostnames to the tunnel in the Cloudflare dashboard."; ax 100 "Done"'''
S["tailscale"] = r'''ax 30 "Installing Tailscale"; curl -fsSL https://tailscale.com/install.sh | sh >/dev/null 2>&1 || die "Tailscale install failed"
systemctl enable --now tailscaled >/dev/null 2>&1 || true; sleep 2
if [ -n "${AX_AUTHKEY:-}" ]; then ax 70 "Joining your network"; tailscale up --authkey "$AX_AUTHKEY" --hostname "$(hostname)" >/dev/null 2>&1 || die "Tailscale refused the auth key"; res ip "$(tailscale ip -4 | head -1)"
else timeout 20 tailscale up --hostname "$(hostname)" 2>&1 | grep -o 'https://login.tailscale.com/[A-Za-z0-9/]*' | head -1 | while read -r u; do res login "$u"; done; res note "Open the login link to add this VPS to your Tailscale network."; fi
ax 100 "Done"'''
S["minecraft"] = r'''[ "${AX_EULA:-}" = "1" ] || die "You must accept the Minecraft EULA."
ax 15 "Installing Java"; need jq screen unzip
for J in 25 21 17; do $APT install openjdk-$J-jre-headless >/dev/null 2>&1 && JOK=1 && break; done; [ "${JOK:-}" = 1 ] || die "Could not install Java"
UA="AxionHost-Panel/1.0 (https://github.com/devhub201/AxionHost-Panel)"; PAPI=https://fill.papermc.io/v3/projects/paper
papi() { curl -fsS --retry 2 -H "User-Agent: $UA" "$@"; }
# Newest STABLE build of one version (empty when it has none). With ANY=1 any channel is accepted (a version the user typed).
pick() { papi "$PAPI/versions/$1/builds" 2>/dev/null | jq -c 'def d: .downloads."server:default"; (first(.[] | select(.channel=="STABLE")) // (if env.ANY=="1" then first(.[]) else empty end)) | {id:.id,url:(d.url),sha:(d.checksums.sha256 // "")}' 2>/dev/null; }
V="$AX_VERSION"; R=""
if [ "$V" = latest ]; then
  LIST=$(papi "$PAPI" | jq -r '[.versions | to_entries[] | .value[]] | .[:10][]') || die "Could not reach PaperMC (fill.papermc.io)"
  [ -n "$LIST" ] || die "PaperMC returned no versions"
  for C in $LIST; do R=$(pick "$C"); [ -n "$R" ] && V="$C" && break; done
  [ -n "$R" ] || die "PaperMC has no stable build for its newest versions right now. Try again later or type a version."
else R=$(ANY=1 pick "$V"); [ -n "$R" ] || die "PaperMC has no build for Minecraft $V. Check the number, or use latest."; fi
URL=$(printf '%s' "$R" | jq -r .url); B=$(printf '%s' "$R" | jq -r .id); SHA=$(printf '%s' "$R" | jq -r .sha)
case "$URL" in https://*) ;; *) die "PaperMC gave no download link for $V";; esac
ax 40 "Downloading Paper $V (build $B)"; mkdir -p /opt/minecraft; cd /opt/minecraft
curl -fsSL --retry 2 -H "User-Agent: $UA" -o paper.jar "$URL" || die "Download of Paper $V failed"
[ "$(stat -c %s paper.jar)" -gt 1000000 ] || die "The Paper download is too small, it was not a server file"
if [ -n "$SHA" ]; then [ "$(sha256sum paper.jar | cut -d' ' -f1)" = "$SHA" ] || die "The Paper download is corrupt (checksum differs). Try again."; fi
unzip -tq paper.jar >/dev/null 2>&1 || die "The Paper download is not a valid jar"
echo "eula=true" > eula.txt
printf '[Socket]\nListenFIFO=/run/minecraft.stdin\nSocketMode=0600\nRemoveOnStop=false\n' > /etc/systemd/system/minecraft.socket
printf '[Unit]\nDescription=Minecraft (Paper)\nAfter=network.target minecraft.socket\nRequires=minecraft.socket\n[Service]\nWorkingDirectory=/opt/minecraft\nSockets=minecraft.socket\nStandardInput=socket\nStandardOutput=journal\nStandardError=journal\nExecStart=/usr/bin/java -Xms%sM -Xmx%sM -jar paper.jar --nogui\nExecStop=/bin/sh -c "echo stop > /run/minecraft.stdin"\nTimeoutStopSec=60\nRestart=always\nRestartSec=5\n[Install]\nWantedBy=multi-user.target\n' "$AX_RAM_MB" "$AX_RAM_MB" > /etc/systemd/system/minecraft.service
echo "$V" > /opt/minecraft/.axion_version
systemctl daemon-reload; systemctl enable --now minecraft >/dev/null 2>&1 || die "The server did not start"
ax 80 "First start (world generation)"; LG=/opt/minecraft/logs/latest.log
for _ in $(seq 1 200); do
  grep -q "Done (" $LG 2>/dev/null && break
  systemctl is-failed --quiet minecraft && [ "$(systemctl show -p NRestarts --value minecraft 2>/dev/null || echo 0)" -ge 3 ] && break
  PC=$(grep -o "Preparing spawn area: [0-9]*%" $LG 2>/dev/null | tail -n 1 | tr -dc 0-9 || true); LL=$(tail -n 1 $LG 2>/dev/null | cut -c1-70 || true)
  if [ -n "$PC" ]; then ax $((80 + PC * 17 / 100)) "Preparing the spawn area ${PC}%"; elif [ -n "$LL" ]; then ax 80 "Starting: $LL"; fi
  sleep 3
done
if ! grep -q "Done (" /opt/minecraft/logs/latest.log 2>/dev/null; then
  W=$(journalctl -u minecraft -n 40 --no-pager 2>/dev/null | grep -iE "UnsupportedClassVersion|requires Java|Java [0-9]+|Exception|Error" | tail -1 | cut -c1-200)
  die "Minecraft $V did not finish starting within 10 minutes. ${W:-$(tail -n 1 $LG 2>/dev/null | cut -c1-120)}"
fi
res version "$V"; res note "Open the Minecraft panel from this VPS to manage files, plugins and the console. Files are in /opt/minecraft."; ax 100 "Done"'''
S["discordbot"] = r'''need git python3 python3-venv python3-pip
D=/opt/bot; rm -rf "$D"; ax 25 "Downloading the bot"; URL="https://github.com/$AX_REPO.git"
if [ -n "${AX_GH_TOKEN:-}" ]; then git -c "http.extraheader=AUTHORIZATION: basic $(printf 'x-access-token:%s' "$AX_GH_TOKEN" | base64 -w0)" clone -q --depth 1 -b "$AX_BRANCH" "$URL" "$D" || die "Could not clone the repository (check the name, branch and token)"
else git clone -q --depth 1 -b "$AX_BRANCH" "$URL" "$D" || die "Could not clone the repository (is it private? add a GitHub token)"; fi
cd "$D"; [ -f "$AX_ENTRY" ] || die "Start file $AX_ENTRY is not in the repository"
ax 50 "Installing requirements"; python3 -m venv venv; [ -f requirements.txt ] && ./venv/bin/pip install -q -r requirements.txt || ./venv/bin/pip install -q discord.py
umask 077; printf '%s=%s\n' "$AX_TOKEN_VAR" "$AX_TOKEN" > .env
printf '[Unit]\nDescription=Discord bot\nAfter=network-online.target\n[Service]\nWorkingDirectory=%s\nEnvironmentFile=%s/.env\nExecStart=%s/venv/bin/python %s\nRestart=always\nRestartSec=10\n[Install]\nWantedBy=multi-user.target\n' "$D" "$D" "$D" "$AX_ENTRY" > /etc/systemd/system/discordbot.service
systemctl daemon-reload; systemctl enable --now discordbot >/dev/null 2>&1 || die "The service did not start"
sleep 6; systemctl is-active discordbot >/dev/null || { journalctl -u discordbot -n 5 --no-pager | tail -5; die "The bot stopped right after starting. Check: journalctl -u discordbot"; }
res note "Logs: journalctl -u discordbot -f. Files: /opt/bot"; ax 100 "Done"'''
S["avm"] = r'''need git python3 python3-venv python3-pip
D=/opt/avm; rm -rf "$D"; ax 20 "Downloading AVM"; URL="https://github.com/$AX_REPO.git"
if [ -n "${AX_GH_TOKEN:-}" ]; then git -c "http.extraheader=AUTHORIZATION: basic $(printf 'x-access-token:%s' "$AX_GH_TOKEN" | base64 -w0)" clone -q --depth 1 "$URL" "$D" || die "Could not clone the repository"
else git clone -q --depth 1 "$URL" "$D" || die "Could not clone the repository (is it private? add a GitHub token)"; fi
cd "$D"; [ -f config.example.json ] && [ -x install.sh -o -f install.sh ] || die "This repository is not AVM (config.example.json or install.sh missing)"
ax 40 "Writing the config"; umask 077
AX_CFG_TOKEN="$AX_TOKEN" python3 - <<'PY'
import json, os
c = json.load(open("config.example.json"))
c.update(token=os.environ["AX_CFG_TOKEN"], main_admin_id=os.environ["AX_ADMIN_ID"], guild_id=os.environ["AX_GUILD_ID"], server_ip=os.environ["AX_SERVER_IP"], brand_name=os.environ["AX_BRAND"])
json.dump(c, open("config.json", "w"), indent=2)
PY
chmod 600 config.json; ax 60 "Installing the service"; bash install.sh service >/tmp/avm-install.log 2>&1 || { tail -6 /tmp/avm-install.log; die "AVM install.sh service failed"; }
sleep 5; systemctl is-active axionhost-bot >/dev/null || { journalctl -u axionhost-bot -n 6 --no-pager | tail -6; die "AVM stopped right after starting. Check the token and IDs."; }
res note "Logs: ./install.sh logs in /opt/avm. Update with: ./install.sh update <url>"; ax 100 "Done"'''
S["ptero"] = r'''ax 3 "Preparing the AxionHost Pterodactyl installer"
mkdir -p /root/lc-ptero; cp /root/.axapp/$AX_TASK.ptero.sh /root/lc-ptero/install.sh; cp /root/.axapp/$AX_TASK.ptero.env /root/lc-ptero/env; chmod 600 /root/lc-ptero/env; chmod +x /root/lc-ptero/install.sh
( while [ ! -f /root/.axapp/$AX_TASK.rc ]; do sleep 6; if [ -f /root/lc-ptero/state ]; then IFS='|' read -r k i t n < /root/lc-ptero/state || true; [ "$k" = RUN ] && echo "AXP $((i*100/(t+1))) $n"; fi; done ) &
WATCH=$!; rc=0; bash /root/lc-ptero/install.sh || rc=$?; kill $WATCH 2>/dev/null || true
J=/root/lc-ptero/credentials.json
if [ -f "$J" ]; then for k in url email username password; do v=$(sed -n 's/.*"'$k'":"\([^"]*\)".*/\1/p' "$J" | head -1); [ -n "$v" ] && res $k "$v"; done
  grep -q '"panel_ok":true' "$J" || { grep -o '"panel_ok":[a-z]*' "$J"; die "The panel did not come up. Details are in the log above."; }
  grep -q '"wings":true' "$J" && ! grep -q '"node":true' "$J" && res note "Panel is up. The Wings node needs a minute: open Admin, Nodes, and check it turns green."
else die "The installer did not finish (exit $rc). See the log above."; fi
[ "$rc" = 0 ] || die "The installer reported an error (exit $rc)."
ax 100 "Done"'''

for a in APPS:
    a["script"] = PRELUDE + S.get(a["id"], 'die "No installer for this app"') + "\n"

def ptero_script():
    with open(os.path.join(HERE, "apps", "ptero_install.sh")) as f: return f.read()

# ---------------------------------------------------------------- validation
_ATY_URL = re.compile(r"(https?://([A-Za-z0-9.-]{1,200})(?::(\d{2,5}))?/api/v1/deployments/[0-9a-f-]{36}/install\.sh)")
_ATY_CTL = re.compile(r"--controller[ =](https?://([A-Za-z0-9.-]{1,200})(?::(\d{2,5}))?)(?=\s|$)")
_ATY_TOK = re.compile(r"--token[ =]([A-Za-z0-9_.-]{20,200})(?=\s|$)")

def parse_atyro(cmd):
    """Pull url, controller and token out of the pasted command. Raises ValueError. Nothing from it is ever run as shell."""
    u, c, t = _ATY_URL.search(cmd or ""), _ATY_CTL.search(cmd or ""), _ATY_TOK.search(cmd or "")
    if not (u and c and t): raise ValueError("That does not look like an Atyro install command. Paste the whole command, including --controller and --token.")
    if (u.group(2), u.group(3)) != (c.group(2), c.group(3)): raise ValueError("The installer link and the controller are on different servers. Copy the command again.")
    return u.group(1), c.group(1), t.group(1)

def public_view(a):
    return {k: a[k] for k in ("id", "name", "cat", "desc", "ram", "disk", "ports", "fields", "icon", "time", "note", "web")}

def gen_password(n=16):
    al = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(al) for _ in range(n))

def clean(app, params):
    """-> (public dict, secret dict, generated dict). Raises ValueError with a customer-readable message."""
    pub, sec, gen = {}, {}, {}
    params = params if isinstance(params, dict) else {}
    for f in app["fields"]:
        if f["when"] and str(params.get(f["when"][0], next((x["default"] for x in app["fields"] if x["key"] == f["when"][0]), ""))) != f["when"][1]: continue
        v = params.get(f["key"]); v = "" if v is None else (("1" if v else "") if isinstance(v, bool) else str(v).strip())
        if f["type"] == "checkbox": v = "1" if v in ("1", "true", "on", "yes") else ""
        elif v == "" and f["default"] != "" and f["type"] != "password": v = f["default"]
        if len(v) > f["maxlen"] + (800 if f["secret"] else 0): raise ValueError("%s is too long" % f["label"])
        if v == "":
            if f["gen"]: v = gen_password(); gen[f["key"]] = v
            elif f["required"]: raise ValueError("%s is required" % f["label"])
            else: continue
        if f["type"] == "select" and v not in [o[0] for o in f["options"]]: raise ValueError("Pick a valid option for %s" % f["label"])
        if f["regex"] and f["key"] not in gen and not re.match(f["regex"], v): raise ValueError("%s is not valid%s" % (f["label"], (": " + f["help"]) if f["help"] and f["type"] != "password" else ""))
        (sec if f["secret"] else pub)[f["key"]] = v
    return pub, sec, gen

def env_text(values):
    """Shell file of exports. Values are shlex-quoted, so no field can run a command."""
    return "".join("export AX_%s=%s\n" % (k.upper(), shlex.quote(str(v))) for k, v in values.items() if re.match(r"^[a-z_]+$", k))
