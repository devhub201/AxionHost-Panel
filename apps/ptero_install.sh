# Vendored from AVM (lc_ptero.INSTALL_SCRIPT). Runs inside the VPS; reads /root/lc-ptero/env.
# AxionHost Pterodactyl installer. Runs inside the container. Safe to re-run: finished steps are skipped.
set -Eeuo pipefail
export DEBIAN_FRONTEND=noninteractive COMPOSER_ALLOW_SUPERUSER=1 LC_ALL=C.UTF-8
D=/root/lc-ptero
mkdir -p "$D/done"
STATE="$D/state"
TOTAL=9
. "$D/env"
. /etc/os-release
CUR_IDX=0
CUR_NAME=init
APT="apt-get -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold"
PANEL=/var/www/pterodactyl

say() { echo "[$(date +%T)] $*"; }
fail() {
  local rc=$?
  local msg="${BASH_COMMAND:-unknown}"
  msg="${msg//|/ }"
  echo "FAIL|$CUR_IDX|$CUR_NAME|${msg:0:160} (exit $rc)" > "$STATE"
  say "FAILED at step $CUR_IDX ($CUR_NAME): $msg (exit $rc)"
  exit "$rc"
}
die() {
  trap - ERR
  echo "FAIL|$CUR_IDX|$CUR_NAME|$*" > "$STATE"
  say "FAILED: $*"
  exit 1
}
trap fail ERR
step() {
  CUR_IDX=$1; CUR_NAME=$2
  local fn=$3
  if [ -f "$D/done/$fn" ]; then say "skip: $2 (already done)"; return 0; fi
  echo "RUN|$1|$TOTAL|$2" > "$STATE"
  say "== $2"
  "$fn"
  touch "$D/done/$fn"
}
wings_ok() { [ "$WANT_WINGS" = 1 ] && [ "$(cat "$D/wings_ok" 2>/dev/null || echo 0)" = 1 ]; }

s_prepare() {
  case "${ID}-${VERSION_ID}" in
    ubuntu-22.04|ubuntu-24.04|debian-12) ;;
    *) die "Unsupported OS: ${PRETTY_NAME}. Use Ubuntu 22.04/24.04 or Debian 12." ;;
  esac
  local mem disk
  mem=$(awk '/MemTotal/{print int($2/1024)}' /proc/meminfo)
  disk=$(df -m --output=avail / | tail -1 | tr -d ' ')
  [ "$mem" -ge 900 ] || die "Not enough RAM: ${mem} MB (need about 1 GB)."
  [ "$disk" -ge 6000 ] || die "Not enough free disk: ${disk} MB (need about 6 GB)."
  $APT update
  $APT install curl ca-certificates gnupg lsb-release tar unzip git cron openssl apt-transport-https
  systemctl enable --now cron || true
}

s_web() {
  if [ "$ID" = ubuntu ]; then
    $APT install software-properties-common
    add-apt-repository -y ppa:ondrej/php
  else
    curl -fsSL https://packages.sury.org/php/apt.gpg -o /etc/apt/trusted.gpg.d/php.gpg
    echo "deb https://packages.sury.org/php/ $VERSION_CODENAME main" > /etc/apt/sources.list.d/php.list
  fi
  $APT update
  $APT install php8.3 php8.3-cli php8.3-gd php8.3-mysql php8.3-mbstring php8.3-bcmath php8.3-xml php8.3-fpm php8.3-curl php8.3-zip php8.3-intl nginx
  systemctl enable --now php8.3-fpm
}

s_db() {
  $APT install mariadb-server redis-server
  systemctl enable --now mariadb redis-server
  [ -f "$D/dbpass" ] || openssl rand -hex 16 > "$D/dbpass"
  local dbp
  dbp=$(cat "$D/dbpass")
  mysql -u root <<SQL
CREATE USER IF NOT EXISTS 'pterodactyl'@'127.0.0.1' IDENTIFIED BY '$dbp';
ALTER USER 'pterodactyl'@'127.0.0.1' IDENTIFIED BY '$dbp';
CREATE DATABASE IF NOT EXISTS panel;
GRANT ALL PRIVILEGES ON panel.* TO 'pterodactyl'@'127.0.0.1' WITH GRANT OPTION;
FLUSH PRIVILEGES;
SQL
  curl -fsSL https://getcomposer.org/installer | php -- --install-dir=/usr/local/bin --filename=composer
}

s_files() {
  mkdir -p "$PANEL"
  cd "$PANEL"
  curl -fL --retry 3 -o /tmp/panel.tar.gz https://github.com/pterodactyl/panel/releases/latest/download/panel.tar.gz
  tar -xzf /tmp/panel.tar.gz
  chmod -R 755 storage/* bootstrap/cache/
  cp -n .env.example .env
  composer install --no-dev --optimize-autoloader --no-interaction
}

setenv() {
  local k=$1 v=$2 esc
  esc=$(printf '%s' "$v" | sed -e 's/[\\/&|]/\\&/g')
  if grep -q "^$k=" .env; then sed -i "s|^$k=.*|$k=$esc|" .env; else echo "$k=$v" >> .env; fi
}

s_setup() {
  cd "$PANEL"
  local dbp
  dbp=$(cat "$D/dbpass")
  grep -q '^APP_KEY=base64' .env || php artisan key:generate --force
  setenv APP_NAME "\"$BRAND\""
  setenv MAIL_FROM_NAME "\"$BRAND\""
  setenv APP_ENV production
  setenv APP_DEBUG false
  setenv APP_URL "$PANEL_URL"
  if [ "$CF_MODE" = 1 ]; then setenv TRUSTED_PROXIES "*"; fi
  setenv APP_TIMEZONE "$TZ_NAME"
  setenv APP_SERVICE_AUTHOR "$ADMIN_EMAIL"
  setenv CACHE_DRIVER redis
  setenv SESSION_DRIVER redis
  setenv QUEUE_CONNECTION redis
  setenv REDIS_HOST 127.0.0.1
  setenv DB_HOST 127.0.0.1
  setenv DB_PORT 3306
  setenv DB_DATABASE panel
  setenv DB_USERNAME pterodactyl
  setenv DB_PASSWORD "$dbp"
  setenv MAIL_MAILER log
  setenv MAIL_DRIVER log
  grep -q '^HASHIDS_SALT=.\+' .env || setenv HASHIDS_SALT "$(openssl rand -hex 10)"
  setenv HASHIDS_LENGTH 8
  php artisan migrate --seed --force
  mysql panel -e "INSERT INTO settings (\`key\`, \`value\`) VALUES ('settings::app:name', '${BRAND}') ON DUPLICATE KEY UPDATE \`value\`='${BRAND}'"
  cat > "$PANEL/public/assets/svgs/pterodactyl.svg" <<'LOGO'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="16" fill="#ffa12b"/><path d="M20 44a9 9 0 0 1-1.4-17.9A13 13 0 0 1 44 24a10 10 0 0 1-1 20z" fill="none" stroke="#1a1000" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg>
LOGO
  local cnt
  cnt=$(mysql -N panel -e "SELECT COUNT(*) FROM users WHERE email='${ADMIN_EMAIL}'")
  if [ "$cnt" = 0 ]; then
    php artisan p:user:make --email="$ADMIN_EMAIL" --username="$ADMIN_USER" --name-first=Admin --name-last=User \
      --password="$ADMIN_PASS" --admin=1 --no-interaction
  fi
  chown -R www-data:www-data "$PANEL"/*
  echo '* * * * * www-data php /var/www/pterodactyl/artisan schedule:run >> /dev/null 2>&1' > /etc/cron.d/pterodactyl
  chmod 644 /etc/cron.d/pterodactyl
  cat > /etc/systemd/system/pteroq.service <<'UNIT'
[Unit]
Description=Pterodactyl Queue Worker
After=redis-server.service

[Service]
User=www-data
Group=www-data
Restart=always
ExecStart=/usr/bin/php /var/www/pterodactyl/artisan queue:work --queue=high,standard,low --sleep=3 --tries=3
StartLimitInterval=180
StartLimitBurst=30
RestartSec=5s

[Install]
WantedBy=multi-user.target
UNIT
  cat > /etc/nginx/sites-available/pterodactyl.conf <<'NGX'
server {
    listen 80 default_server;
    server_name _;
    root /var/www/pterodactyl/public;
    index index.html index.htm index.php;
    charset utf-8;
    location / { try_files $uri $uri/ /index.php?$query_string; }
    location = /favicon.ico { access_log off; log_not_found off; }
    location = /robots.txt { access_log off; log_not_found off; }
    access_log off;
    error_log /var/log/nginx/pterodactyl.app-error.log error;
    client_max_body_size 100m;
    client_body_timeout 120s;
    sendfile off;
    location ~ \.php$ {
        fastcgi_split_path_info ^(.+\.php)(/.+)$;
        fastcgi_pass unix:/run/php/php8.3-fpm.sock;
        fastcgi_index index.php;
        include /etc/nginx/fastcgi_params;
        fastcgi_param PHP_VALUE "upload_max_filesize = 100M \n post_max_size=100M";
        fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
        fastcgi_param HTTP_PROXY "";
        fastcgi_intercept_errors off;
        fastcgi_buffer_size 16k;
        fastcgi_buffers 4 16k;
        fastcgi_connect_timeout 300;
        fastcgi_send_timeout 300;
        fastcgi_read_timeout 300;
    }
    location ~ /\.ht { deny all; }
}
NGX
  rm -f /etc/nginx/sites-enabled/default
  ln -sf /etc/nginx/sites-available/pterodactyl.conf /etc/nginx/sites-enabled/pterodactyl.conf
  nginx -t
  systemctl daemon-reload
  systemctl enable --now pteroq
  systemctl restart nginx
  systemctl enable nginx
}

s_tunnel() {
  if [ "$CF_MODE" != 1 ]; then say "Cloudflare Tunnel not requested"; return 0; fi
  local arch out
  case "$(uname -m)" in x86_64) arch=amd64 ;; aarch64) arch=arm64 ;; *) die "Unsupported CPU: $(uname -m)" ;; esac
  curl -fL --retry 3 -o /tmp/cloudflared.deb "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-${arch}.deb"
  dpkg -i /tmp/cloudflared.deb || $APT -f install
  command -v cloudflared > /dev/null || die "cloudflared did not install."
  systemctl stop cloudflared 2> /dev/null || true
  cloudflared service uninstall > /dev/null 2>&1 || true
  if ! out=$(cloudflared service install "$CF_TOKEN" 2>&1); then
    say "${out//$CF_TOKEN/***}"
    die "cloudflared could not install the tunnel. Check that the token is complete."
  fi
  mkdir -p /etc/systemd/system/cloudflared.service.d
  printf '[Service]\nRestart=always\nRestartSec=5\n' > /etc/systemd/system/cloudflared.service.d/override.conf
  systemctl daemon-reload
  systemctl enable --now cloudflared
  sleep 6
  systemctl is-active --quiet cloudflared || die "The Cloudflare tunnel service is not running."
}

s_docker() {
  if [ "$WANT_WINGS" != 1 ]; then say "Wings not requested, skipping Docker"; echo 0 > "$D/wings_ok"; return 0; fi
  if ! curl -fsSL https://get.docker.com | sh; then say "Docker install failed"; echo 0 > "$D/wings_ok"; return 0; fi
  systemctl enable --now docker || true
  if ! docker run --rm hello-world > /dev/null 2>&1; then
    say "Docker test failed, trying the vfs storage driver"
    mkdir -p /etc/docker
    echo '{"storage-driver":"vfs"}' > /etc/docker/daemon.json
    systemctl restart docker || true
    sleep 4
    if ! docker run --rm hello-world > /dev/null 2>&1; then
      say "Docker cannot run in this container"
      echo 0 > "$D/wings_ok"
      return 0
    fi
  fi
  echo 1 > "$D/wings_ok"
}

s_wings() {
  wings_ok || { say "Wings skipped"; return 0; }
  local arch
  case "$(uname -m)" in x86_64) arch=amd64 ;; aarch64) arch=arm64 ;; *) die "Unsupported CPU: $(uname -m)" ;; esac
  mkdir -p /etc/pterodactyl /var/lib/pterodactyl
  curl -fL --retry 3 -o /usr/local/bin/wings "https://github.com/pterodactyl/wings/releases/latest/download/wings_linux_${arch}"
  chmod u+x /usr/local/bin/wings
  cat > /etc/systemd/system/wings.service <<'UNIT'
[Unit]
Description=Pterodactyl Wings Daemon
After=docker.service
Requires=docker.service
PartOf=docker.service

[Service]
User=root
WorkingDirectory=/etc/pterodactyl
LimitNOFILE=4096
PIDFile=/var/run/wings/daemon.pid
ExecStart=/usr/local/bin/wings
Restart=on-failure
StartLimitInterval=180
StartLimitBurst=30
RestartSec=5s

[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload
}

install_heal() {
  # Keeps the panel, Wings, Docker and the tunnel alive. Runs every minute.
  cat > /usr/local/bin/lc-heal <<'HEAL'
#!/usr/bin/env bash
for u in nginx php8.3-fpm mariadb redis-server pteroq; do
  systemctl is-active --quiet "$u" || systemctl restart "$u"
done
if systemctl cat cloudflared > /dev/null 2>&1; then
  systemctl is-active --quiet cloudflared || systemctl restart cloudflared
fi
if systemctl is-enabled --quiet wings 2> /dev/null && ! systemctl is-active --quiet wings-heal.timer 2> /dev/null; then
  systemctl is-active --quiet docker || systemctl restart docker
  P=$(cat /root/lc-ptero/apiport 2> /dev/null || echo 8080)
  if ! systemctl is-active --quiet wings; then
    systemctl restart wings
  elif ! (echo > "/dev/tcp/127.0.0.1/$P") 2> /dev/null; then
    sleep 10
    (echo > "/dev/tcp/127.0.0.1/$P") 2> /dev/null || systemctl restart wings
  fi
fi
HEAL
  chmod 755 /usr/local/bin/lc-heal
  cat > /etc/systemd/system/lc-heal.service <<'UNIT'
[Unit]
Description=AxionHost panel self-heal

[Service]
Type=oneshot
ExecStart=/usr/local/bin/lc-heal
UNIT
  cat > /etc/systemd/system/lc-heal.timer <<'UNIT'
[Unit]
Description=AxionHost panel self-heal timer

[Timer]
OnBootSec=60
OnUnitActiveSec=60
AccuracySec=10s

[Install]
WantedBy=timers.target
UNIT
  systemctl daemon-reload
  systemctl enable --now lc-heal.timer
}

s_node() {
  local node_ok=0 node_id=0
  if wings_ok; then
    cd "$PANEL"
    local memmb dskmb nm nd loc fqdn scheme proxy lport
    fqdn="$PUBLIC_IP"; scheme=http; proxy=0; lport="$API_PORT"
    if [ "$CF_MODE" = 1 ]; then fqdn="$WINGS_DOMAIN"; scheme=https; proxy=1; lport=443; fi
    memmb=$(awk '/MemTotal/{print int($2/1024)}' /proc/meminfo)
    dskmb=$(df -m --output=size / | tail -1 | tr -d ' ')
    nm=$((memmb - 600)); [ "$nm" -ge 512 ] || nm=512
    nd=$((dskmb * 70 / 100))
    if [ "$(mysql -N panel -e 'SELECT COUNT(*) FROM locations')" = 0 ]; then
      php artisan p:location:make --short=legacy --long="$BRAND" --no-interaction
    fi
    loc=$(mysql -N panel -e 'SELECT id FROM locations ORDER BY id LIMIT 1')
    if [ "$(mysql -N panel -e 'SELECT COUNT(*) FROM nodes')" = 0 ]; then
      if ! php artisan p:node:make --name="$NODE_NAME" --description="$BRAND node" --locationId="$loc" \
          --fqdn="$fqdn" --public=1 --scheme="$scheme" --proxy="$proxy" --maxMemory="$nm" --overallocateMemory=0 \
          --maxDisk="$nd" --overallocateDisk=0 --uploadSize=100 --daemonListeningPort="$lport" \
          --daemonSFTPPort="$SFTP_PORT" --daemonBase=/var/lib/pterodactyl --no-interaction; then
        say "Could not create the node automatically"
      fi
    fi
    node_id=$(mysql -N panel -e 'SELECT COALESCE(MAX(id),0) FROM nodes')
    if [ "$node_id" != 0 ]; then
      php artisan p:node:configuration "$node_id" > /etc/pterodactyl/config.yml
      grep -q '^token:' /etc/pterodactyl/config.yml || die "Node configuration was not generated."
      sed -i -E 's|^([[:space:]]*remote:).*|\1 "http://127.0.0.1"|' /etc/pterodactyl/config.yml
      if [ "$CF_MODE" = 1 ]; then
        # The tunnel terminates https; Wings itself listens on plain http at API_PORT.
        API_PORT="$API_PORT" perl -0pi -e 's/(api:\s*\n(?:[ \t]+[^\n]*\n)*?[ \t]+port:\s*)\d+/${1}$ENV{API_PORT}/; s/(ssl:\s*\n[ \t]+enabled:\s*)true/${1}false/' /etc/pterodactyl/config.yml
        grep -qE "^[[:space:]]+port: $API_PORT" /etc/pterodactyl/config.yml || die "Could not set the Wings port for the tunnel."
      fi
      echo "$API_PORT" > "$D/apiport"
      for p in $GAME_PORTS; do
        mysql panel -e "INSERT INTO allocations (node_id, ip, ip_alias, port, created_at, updated_at) SELECT $node_id, '0.0.0.0', '$PUBLIC_IP', $p, NOW(), NOW() FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM allocations WHERE node_id=$node_id AND port=$p)"
      done
      systemctl enable --now wings
      install_heal
      for _ in $(seq 1 30); do (echo > "/dev/tcp/127.0.0.1/$API_PORT") 2> /dev/null && break; sleep 2; done
      if (echo > "/dev/tcp/127.0.0.1/$API_PORT") 2> /dev/null; then node_ok=1; else say "Wings did not open its port"; fi
    fi
  fi
  local tunnel_flag=false panel_flag=false
  if [ "$CF_MODE" = 1 ]; then
    local code i
    for i in $(seq 1 15); do
      code=$(curl -s -o /dev/null -m 8 -w '%{http_code}' "https://$PANEL_DOMAIN/" || true)
      case "$code" in 200|301|302|403) panel_flag=true; break ;; esac
      sleep 4
    done
    if [ "$node_ok" = 1 ]; then
      for i in $(seq 1 15); do
        code=$(curl -s -o /dev/null -m 8 -w '%{http_code}' "https://$WINGS_DOMAIN/api/system" || true)
        case "$code" in 200|401|403) tunnel_flag=true; break ;; esac
        sleep 4
      done
    fi
    say "Tunnel check: panel=$panel_flag wings=$tunnel_flag"
  fi
  chown -R www-data:www-data "$PANEL"/* || true
  local wings_flag=false node_flag=false
  wings_ok && wings_flag=true
  [ "$node_ok" = 1 ] && node_flag=true
  cat > "$D/credentials.json" <<JSON
{"mode":"$([ "$CF_MODE" = 1 ] && echo cloudflare || echo default)","panel_domain":"$PANEL_DOMAIN","wings_domain":"$WINGS_DOMAIN","panel_ok":$panel_flag,"tunnel_ok":$tunnel_flag,"url":"$PANEL_URL","email":"$ADMIN_EMAIL","username":"$ADMIN_USER","password":"$ADMIN_PASS","ip":"$PUBLIC_IP","wings":$wings_flag,"node":$node_flag,"node_id":$node_id,"api_port":$API_PORT,"sftp_port":$SFTP_PORT,"game_ports":"$GAME_PORTS"}
JSON
  chmod 600 "$D/credentials.json"
}

step 1 "Preparing system" s_prepare
step 2 "PHP and web server" s_web
step 3 "Database and cache" s_db
step 4 "Panel files" s_files
step 5 "Panel setup and admin" s_setup
step 6 "Cloudflare Tunnel" s_tunnel
step 7 "Docker" s_docker
step 8 "Wings" s_wings
step 9 "Node and finish" s_node
echo "DONE" > "$STATE"
say "All done."
