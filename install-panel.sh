#!/usr/bin/env bash
# ╔══════════════════════════════════════════════════════════════════════╗
# ║  AxionHost Panel — installer            Made by Peter Parker         ║
# ║  Works on IPv4, dual-stack AND IPv6-only servers (Cloudflare Tunnel) ║
# ╚══════════════════════════════════════════════════════════════════════╝
# Usage:  sudo ./install-panel.sh            (asks: A Panel / B Node)
#         sudo ./install-panel.sh node --url URL --token AXN-... --secret ...
#         sudo ./install-panel.sh [install|update|status|logs|restart|doctor|cloudflare|engine docker|lxd|lxc|show|uninstall]
set -u
export LC_ALL=C.UTF-8 2>/dev/null || true
BRAND="AxionHost"; SVC="axionhost"; ACC=255
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; cd "$DIR" || exit 1
CFG="$DIR/config.panel.json"; VENV="$DIR/venv"; LOG="/var/log/${SVC}-install.log"
SERVICES="${SVC}-web ${SVC}-worker ${SVC}-panelbot"
# ---------- ui ----------
if [ -t 1 ]; then A=$'\033[1;38;5;'"${ACC}"'m'; G=$'\033[1;32m'; R=$'\033[1;31m'; Y=$'\033[1;33m'; D=$'\033[2m'; B=$'\033[1m'; N=$'\033[0m'; TTY=1
else A=""; G=""; R=""; Y=""; D=""; B=""; N=""; TTY=0; fi
ok()   { printf '  %s✔%s %s\n' "$G" "$N" "$*"; }
bad()  { printf '  %s✘%s %s\n' "$R" "$N" "$*"; }
warn() { printf '  %s!%s %s\n' "$Y" "$N" "$*"; }
info() { printf '  %s•%s %s\n' "$D" "$N" "$*"; }
head_() { printf '\n%s━━ %s%s %s━━%s\n' "$A" "$B" "$*" "$A" "$N"; }
banner() {
  [ "$TTY" = 1 ] && clear 2>/dev/null
  printf '%s\n' "$A"
  cat <<'ART'
     ▄▀█ ▀▄▀ █ █▀█ █▄ █   ╔═╗╔═╗╔╗╔╔═╗╦
     █▀█ █ █ █ █▄█ █ ▀█   ╠═╝╠═╣║║║║╣ ║
                          ╩  ╩ ╩╝╚╝╚═╝╩═╝
ART
  printf '%s     %s Panel Installer  %s•  Made by Peter Parker%s\n\n' "$N$B" "$BRAND" "$D" "$N"
}
# spinner: step "label" cmd args...   (output -> $LOG, shows last lines on failure)
step() {
  local label="$1"; shift; local t0=$SECONDS pid i=0 fr='⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'
  printf '\n### %s\n' "$label" >> "$LOG"
  "$@" >> "$LOG" 2>&1 & pid=$!
  if [ "$TTY" = 1 ]; then
    while kill -0 "$pid" 2>/dev/null; do printf '\r  %s%s%s %s' "$A" "${fr:i++%10:1}" "$N" "$label"; sleep 0.1; done
    printf '\r\033[K'
  else wait "$pid"; fi
  wait "$pid"; local rc=$?
  if [ $rc -eq 0 ]; then ok "$label ${D}($((SECONDS-t0))s)${N}"; else bad "$label"; printf '%s' "$D"; tail -n 12 "$LOG" | sed 's/^/      /'; printf '%s' "$N"; printf '\n  Full log: %s\n' "$LOG"; return $rc; fi
}
ask()  { local p="$1" d="${2:-}" v; read -r -p "  ${A}?${N} $p${d:+ ${D}[$d]${N}}: " v; echo "${v:-$d}"; }
asks() { local p="$1" v; read -r -s -p "  ${A}?${N} $p: " v; echo >&2; echo "$v"; }
yesno() { local a; a=$(ask "$1 (y/n)" "${2:-n}"); case "$a" in y|Y|yes) return 0;; *) return 1;; esac; }
need_root() { [ "$(id -u)" = 0 ] || { bad "Run as root:  sudo ./install-panel.sh"; exit 1; }; }
cfgget() { "$VENV/bin/python" -c "import core;print(core.load_config('$CFG').get('$1',''))" 2>/dev/null; }
# ---------- network detection ----------
HAS4=0; HAS6=0; IP4=""; IP6=""
detect_net() {
  ip -4 addr show scope global 2>/dev/null | grep -q 'inet ' && HAS4=1
  ip -6 addr show scope global 2>/dev/null | grep -q 'inet6 ' && HAS6=1
  [ "$HAS4" = 1 ] && IP4=$(curl -4 -fsS --max-time 5 https://api.ipify.org 2>/dev/null || ip -4 -o addr show scope global | awk '{print $4}' | head -1 | cut -d/ -f1)
  [ "$HAS6" = 1 ] && IP6=$(curl -6 -fsS --max-time 5 https://api64.ipify.org 2>/dev/null || ip -6 -o addr show scope global | awk '{print $4}' | head -1 | cut -d/ -f1)
  return 0
}
reach() { curl -fsS -o /dev/null --max-time 8 -I "$1" 2>/dev/null; }
ipv6_only_fixes() {
  # GitHub has no IPv6. On IPv6-only servers pip/git may fail -> offer NAT64/DNS64 resolvers.
  if [ "$HAS4" = 0 ] && ! reach https://github.com; then
    warn "IPv6-only server: github.com is not reachable (GitHub has no IPv6)."
    if yesno "Use free NAT64/DNS64 resolvers (nat64.net) so git/pip work?" y; then
      if systemctl is-active --quiet systemd-resolved 2>/dev/null; then
        mkdir -p /etc/systemd/resolved.conf.d
        printf '[Resolve]\nDNS=2a00:1098:2c::1 2a01:4f8:c2c:123f::1 2a00:1098:2b::1\nDomains=~.\n' > /etc/systemd/resolved.conf.d/${SVC}-nat64.conf
        systemctl restart systemd-resolved && ok "NAT64 DNS enabled (systemd-resolved)"
      else cp /etc/resolv.conf /etc/resolv.conf.${SVC}.bak 2>/dev/null; printf 'nameserver 2a00:1098:2c::1\nnameserver 2a01:4f8:c2c:123f::1\n' > /etc/resolv.conf; ok "NAT64 DNS written to /etc/resolv.conf (backup: resolv.conf.${SVC}.bak)"; fi
    fi
  fi
}
# ---------- install parts ----------
install_deps() {
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq && apt-get install -y -qq python3 python3-venv python3-pip curl ca-certificates gnupg iproute2 openssh-client || return 1
  [ -d "$VENV" ] || python3 -m venv "$VENV" || return 1
  "$VENV/bin/pip" install -q --upgrade pip && "$VENV/bin/pip" install -q -r requirements-panel.txt
}
install_cloudflared() {
  command -v cloudflared >/dev/null 2>&1 && return 0
  mkdir -p /usr/share/keyrings
  curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg -o /usr/share/keyrings/cloudflare-main.gpg || return 1
  echo "deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg arch=$(dpkg --print-architecture)] https://pkg.cloudflare.com/cloudflared any main" > /etc/apt/sources.list.d/cloudflared.list
  apt-get update -qq && apt-get install -y -qq cloudflared
}
setup_cloudflare() {
  head_ "Cloudflare Tunnel"
  info "No inbound ports, no public IPv4 needed — Cloudflare connects OUT to your server."
  step "Installing cloudflared" install_cloudflared || return 1
  printf '\n  %sIn Cloudflare dashboard → Zero Trust → Networks → Tunnels → Create tunnel → Cloudflared%s\n  Copy the token (the long text after "service install").\n\n' "$B" "$N"
  local tok; tok=$(asks "Paste tunnel token (hidden)")
  tok="${tok##* }"
  [ "${#tok}" -ge 40 ] || { bad "That doesn't look like a tunnel token."; return 1; }
  systemctl list-unit-files 2>/dev/null | grep -q '^cloudflared.service' && step "Removing old tunnel service" cloudflared service uninstall
  step "Starting tunnel service" cloudflared service install "$tok" || return 1
  sleep 3; systemctl is-active --quiet cloudflared && ok "Tunnel is connected" || { bad "cloudflared not running — see: journalctl -u cloudflared -n 30"; return 1; }
  printf '\n  %sLast step (in Cloudflare):%s tunnel → Public Hostname → Add\n    Hostname : %s%s%s\n    Service  : %sHTTP  →  127.0.0.1:%s%s  (type HTTP, not HTTPS)\n\n' "$B" "$N" "$A" "$DOMAIN" "$N" "$A" "$PORT" "$N"
}
setup_caddy() {
  head_ "Caddy (automatic HTTPS)"
  if ! command -v caddy >/dev/null 2>&1; then
    step "Adding Caddy repository" bash -c "apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https && curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg && curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt > /etc/apt/sources.list.d/caddy-stable.list && apt-get update -qq" || true
    step "Installing Caddy" apt-get install -y -qq caddy || return 1
  fi
  [ -f /etc/caddy/Caddyfile ] && cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.${SVC}.bak
  printf '%s {\n\treverse_proxy 127.0.0.1:%s\n}\n' "$DOMAIN" "$PORT" > /etc/caddy/Caddyfile
  step "Reloading Caddy" systemctl reload caddy || step "Restarting Caddy" systemctl restart caddy
}
setup_lxcfs() {   # makes free -h / neofetch / nproc inside a VPS show that VPS's RAM + CPU limits
  command -v lxcfs >/dev/null 2>&1 || step "Installing lxcfs" apt-get install -y -qq lxcfs || { warn "lxcfs not installed — free/neofetch inside VPS will show the host (run: apt install lxcfs)"; return 0; }
  if lxcfs --help 2>&1 | grep -q -- --enable-cfs; then
    local bin; bin=$(command -v lxcfs); mkdir -p /etc/systemd/system/lxcfs.service.d
    printf '[Service]\nExecStart=\nExecStart=%s --enable-cfs --enable-loadavg /var/lib/lxcfs\n' "$bin" > /etc/systemd/system/lxcfs.service.d/axp.conf
    systemctl daemon-reload
  fi
  systemctl enable --now lxcfs >/dev/null 2>&1 || true; systemctl restart lxcfs >/dev/null 2>&1 || true
  [ -e /var/lib/lxcfs/proc/meminfo ] && ok "lxcfs active: free -h / neofetch show each VPS's own RAM + CPUs" || warn "lxcfs not working here (needs FUSE) — free/neofetch inside VPS will show the host"
}
install_engine() {   # $1 = docker | lxd
  case "$1" in
  docker)
    if ! command -v docker >/dev/null 2>&1; then step "Installing Docker" apt-get install -y -qq docker.io || return 1; fi
    step "Starting Docker" systemctl enable --now docker || return 1
    docker info >/dev/null 2>&1 || { bad "Docker daemon not responding — journalctl -u docker -n 30"; return 1; }
    ok "Docker ready ($(docker --version | cut -d, -f1))"
    setup_lxcfs
    if docker run --rm --init --storage-opt size=2000000000 alpine:3.20 true >/dev/null 2>&1; then ok "Per-VPS disk limit: enforced"
    elif docker run --rm --init alpine:3.20 true >/dev/null 2>&1; then warn "Per-VPS disk limit NOT enforceable on this storage driver — VPS still work, disk usage is shown per VPS, but not capped"
    else warn "Could not pull alpine test image (internet / registry?) — check: docker run --rm alpine:3.20 true"; fi;;
  qemu)
    step "Installing QEMU" apt-get install -y -qq qemu-system-x86 qemu-utils genisoimage sshpass curl || return 1
    command -v qemu-system-x86_64 >/dev/null || return 1
    printf 'options kvm_intel nested=1\noptions kvm_amd nested=1\n' > /etc/modprobe.d/axion-kvm.conf 2>/dev/null || true
    if [ -r /dev/kvm ] && [ -w /dev/kvm ]; then ok "Hardware KVM available - VPS are real KVM VMs (nested virtualization allowed in them when the host supports it)"; else warn "No /dev/kvm - VMs run in software emulation (TCG), roughly 6-15x slower. Fine for free/test VPS."; fi
    ok "QEMU ready ($(qemu-system-x86_64 --version | head -1))";;
  lxc)
    if command -v lxc-create >/dev/null 2>&1 && command -v socat >/dev/null 2>&1; then ok "LXC packages already installed"
    else step "Installing LXC" env DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a timeout 600 apt-get install -y -qq -o Dpkg::Options::=--force-confold lxc socat uidmap dnsmasq-base iptables bridge-utils </dev/null || return 1; fi
    command -v lxc-create >/dev/null 2>&1 || { bad "lxc-create not found after install"; return 1; }
    install -m 755 "$DIR/axlxc.py" /usr/local/bin/axlxc || return 1
    mkdir -p /var/lib/axlxc/pids
    # Debian ships LXC with no network (lxc.net.0.type = empty): give new containers a veth on the lxcbr0 bridge
    if [ -f /etc/lxc/default.conf ]; then
      cp -n /etc/lxc/default.conf /etc/lxc/default.conf.axp.bak 2>/dev/null || true
      if grep -q '^lxc.net.0.type' /etc/lxc/default.conf; then sed -i 's/^lxc.net.0.type.*/lxc.net.0.type = veth/' /etc/lxc/default.conf; else echo 'lxc.net.0.type = veth' >> /etc/lxc/default.conf; fi
      grep -q '^lxc.net.0.link' /etc/lxc/default.conf || echo 'lxc.net.0.link = lxcbr0' >> /etc/lxc/default.conf
      grep -q '^lxc.net.0.flags' /etc/lxc/default.conf || echo 'lxc.net.0.flags = up' >> /etc/lxc/default.conf
    fi
    [ -f /etc/default/lxc-net ] && sed -i 's/^USE_LXC_BRIDGE=.*/USE_LXC_BRIDGE="true"/' /etc/default/lxc-net
    if systemctl cat lxc-net >/dev/null 2>&1; then mkdir -p /etc/systemd/system/lxc-net.service.d; printf '[Unit]\nConditionVirtualization=\nConditionVirtualization=\n' > /etc/systemd/system/lxc-net.service.d/axion.conf; systemctl daemon-reload; systemctl enable lxc-net >/dev/null 2>&1; if ip link show lxcbr0 >/dev/null 2>&1 && systemctl is-active --quiet lxc-net; then ok "lxcbr0 bridge already up"; else timeout 45 systemctl restart --no-block lxc-net </dev/null; sleep 6; ip link show lxcbr0 >/dev/null 2>&1 || warn "lxcbr0 bridge not up yet - containers may have no network (journalctl -u lxc-net -n 20)"; fi; else warn "lxc-net service not found - create the lxcbr0 bridge yourself"; fi
    cat > /etc/systemd/system/axlxc-proxies.service <<'UNIT'
[Unit]
Description=AxionHost LXC port proxies
After=network-online.target lxc.service
[Service]
Type=oneshot
ExecStart=/usr/local/bin/axlxc proxies-sync
UNIT
    cat > /etc/systemd/system/axlxc-proxies.timer <<'UNIT'
[Unit]
Description=Keep AxionHost LXC port proxies running
[Timer]
OnBootSec=30
OnUnitActiveSec=60
[Install]
WantedBy=timers.target
UNIT
    systemctl daemon-reload; timeout 30 systemctl enable axlxc-proxies.timer </dev/null >/dev/null 2>&1; timeout 30 systemctl start --no-block axlxc-proxies.timer </dev/null >/dev/null 2>&1 || warn "proxy timer not started"
    /usr/local/bin/axlxc info >/dev/null 2>&1 || { bad "LXC engine check failed: $(/usr/local/bin/axlxc info 2>&1 | tail -1)"; return 1; }
    ok "LXC ready (RAM and CPU limits via cgroups; disk size is not enforced)";;
  lxd)
    command -v lxc >/dev/null 2>&1 || { step "Installing LXD" snap install lxd || return 1; }
    lxc storage list --format csv 2>/dev/null | grep -q . || step "Initialising LXD" lxd init --auto --storage-backend=dir || return 1
    ok "LXD ready";;
  *) return 1;; esac
}
set_backend() {  # $1 = docker | lxd  → writes config
  "$VENV/bin/python" - "$1" <<PY
import json,sys
p="$CFG"; c=json.load(open(p)); c["backend"]=sys.argv[1]
if sys.argv[1]=="lxc": c["lxc_bin"]="/usr/local/bin/axlxc"
else: c.pop("lxc_bin",None)
json.dump(c,open(p,"w"),indent=2)
PY
  chmod 600 "$CFG"
}
open_firewall() {
  command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active" || return 0
  yesno "ufw is active — open the needed ports now?" y || return 0
  ufw allow "${SSHA}:${SSHB}/tcp" >/dev/null && ok "ufw: ${SSHA}-${SSHB}/tcp (VPS SSH)"
  [ "$MODE" = caddy ] && { ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null; ok "ufw: 80,443/tcp (web)"; }
  return 0
}
write_config() {
  AXP_BASE="$BASE" AXP_DID="$DID" AXP_DSEC="$DSEC" AXP_TOK="$TOK" AXP_GID="$GID" AXP_OWN="$OWN" AXP_SEC="$(python3 -c 'import secrets;print(secrets.token_hex(32))')" \
  AXP_SECURE="$SECURE" AXP_DB="$DIR/panel.db" AXP_PORT="$PORT" AXP_TP="$TP" AXP_A="$SSHA" AXP_B="$SSHB" python3 - <<'PY'
import json,os
e=os.environ
json.dump({"base_url":e["AXP_BASE"],"host":"127.0.0.1","port":int(e["AXP_PORT"]),"cookie_secure":e["AXP_SECURE"]=="true","trusted_proxy":e["AXP_TP"],"db_path":e["AXP_DB"],"secret_key":e["AXP_SEC"],
 "discord_client_id":e["AXP_DID"],"discord_client_secret":e["AXP_DSEC"],"discord_bot_token":e["AXP_TOK"],"discord_guild_id":e["AXP_GID"],"owner_discord_id":e["AXP_OWN"],
 "ssh_port_start":int(e["AXP_A"]),"ssh_port_end":int(e["AXP_B"]),"lxc_storage_pool":"default"},open("config.panel.json","w"),indent=2)
PY
  chmod 600 "$CFG"
}
seed_node() {
  "$VENV/bin/python" - <<PY
import core
cfg=core.load_config("$CFG"); db=core.connect(cfg["db_path"]); core.init_db(db)
db.execute("UPDATE nodes SET host=?, listen=? WHERE id=1",("$NODEHOST","$LISTEN"))
PY
}
mk_unit() { # name desc exec hardening
  cat > "/etc/systemd/system/$1.service" <<UNIT
[Unit]
Description=$2
After=network-online.target
Wants=network-online.target
[Service]
WorkingDirectory=$DIR
Environment=AXION_PANEL_CONFIG=$CFG
Environment=PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/bin
ExecStart=$3
Restart=always
RestartSec=3
RestartPreventExitStatus=78
$4
[Install]
WantedBy=multi-user.target
UNIT
}
install_watchdog() { # every minute: panel web + worker + VM engine + disk writes; restart whatever is stuck
  cat > /usr/local/bin/${SVC}-watchdog <<WD
#!/bin/sh
# $BRAND watchdog: fixes stuck services automatically
PATH=\$PATH:/snap/bin:/usr/local/bin:/usr/sbin:/sbin; export PATH
P=\$(grep -o '"port": *[0-9]*' $CFG 2>/dev/null | grep -o '[0-9]*\$' | head -1); P=\${P:-8080}
L=/var/log/${SVC}-watchdog.log; log() { echo "\$(date '+%F %T') \$*" >> \$L; }
[ -f \$L ] && [ \$(wc -c < \$L) -gt 500000 ] && tail -n 200 \$L > \$L.tmp && mv \$L.tmp \$L
if ! curl -fsS --max-time 8 http://127.0.0.1:\$P/healthz >/dev/null 2>&1; then
  sleep 5; curl -fsS --max-time 8 http://127.0.0.1:\$P/healthz >/dev/null 2>&1 || { log "web not answering - restarting ${SVC}-web"; systemctl restart ${SVC}-web; }
fi
systemctl is-active --quiet ${SVC}-worker || { log "worker down - starting"; systemctl restart ${SVC}-worker; }
if command -v lxc >/dev/null 2>&1; then
  timeout 20 lxc list --format csv >/dev/null 2>&1 || { log "LXD not answering - restarting"; (snap restart lxd >/dev/null 2>&1 || systemctl restart lxd >/dev/null 2>&1); sleep 20; timeout 20 lxc list --format csv >/dev/null 2>&1 && log "LXD back" || log "LXD still down"; }
fi
T=\$(dirname $CFG)/.wd-\$\$; if ! ( : > \$T ) 2>/dev/null; then log "disk not writable (quota?) - trimming logs"; journalctl --vacuum-size=100M >/dev/null 2>&1; apt-get clean >/dev/null 2>&1; command -v btrfs >/dev/null 2>&1 && btrfs quota rescan -w / >/dev/null 2>&1; fi; rm -f \$T
exit 0
WD
  chmod 755 /usr/local/bin/${SVC}-watchdog
  printf '[Unit]\nDescription=%s watchdog\n[Service]\nType=oneshot\nExecStart=/usr/local/bin/%s-watchdog\n' "$BRAND" "${SVC}" > /etc/systemd/system/${SVC}-watchdog.service
  printf '[Unit]\nDescription=%s watchdog timer\n[Timer]\nOnBootSec=90\nOnUnitActiveSec=60\nAccuracySec=10\n[Install]\nWantedBy=timers.target\n' "$BRAND" > /etc/systemd/system/${SVC}-watchdog.timer
  systemctl daemon-reload; timeout 30 systemctl enable ${SVC}-watchdog.timer </dev/null >/dev/null 2>&1; timeout 30 systemctl start --no-block ${SVC}-watchdog.timer </dev/null >/dev/null 2>&1 || true
}
install_units() {
  local port; port=$(cfgget port)
  local lis="127.0.0.1:$port"; ip -6 addr show lo 2>/dev/null | grep -q '::1' && lis="$lis [::1]:$port"      # cloudflared resolves "localhost" to ::1 first
  mk_unit ${SVC}-web "$BRAND Panel (web)" "$VENV/bin/waitress-serve \"--listen=$lis\" --threads=32 --call app:get_app" $'NoNewPrivileges=true\nPrivateTmp=true'
  mk_unit ${SVC}-worker "$BRAND Panel worker" "$VENV/bin/python worker.py" ""
  mk_unit ${SVC}-panelbot "$BRAND Panel Discord bot" "$VENV/bin/python panel_bot.py" $'NoNewPrivileges=true\nPrivateTmp=true'
  install_watchdog
  systemctl daemon-reload
  local s="${SVC}-web ${SVC}-worker"; [ -n "$(cfgget discord_bot_token)" ] && s="$s ${SVC}-panelbot"
  systemctl enable --now $s
}
box() { # lines...
  local w=0 l; for l in "$@"; do [ "${#l}" -gt "$w" ] && w=${#l}; done
  printf '\n  %s╔%s╗%s\n' "$A" "$(printf '═%.0s' $(seq 1 $((w+2))))" "$N"
  for l in "$@"; do printf '  %s║%s %s%*s %s║%s\n' "$A" "$N" "$l" $((w-${#l})) "" "$A" "$N"; done
  printf '  %s╚%s╝%s\n' "$A" "$(printf '═%.0s' $(seq 1 $((w+2))))" "$N"
}
# ---------- node installer (option B) ----------
node_json() { python3 - "$@" <<'PY'
import json, sys
k = sys.argv[1:]; print(json.dumps(dict(zip(k[0::2], [int(v) if v.isdigit() and n == "port" else v for n, v in zip(k[0::2], k[1::2])]))))
PY
}
node_post() {   # node_post path json  -> prints body; returns 0 only when the panel said ok:true
  local out; out=$(curl -sS --max-time 70 -H 'Content-Type: application/json' -d "$2" "$NURL$1" 2>&1) || { printf '%s' "$out"; return 2; }
  printf '%s' "$out" | python3 -c 'import json,sys
try: d=json.load(sys.stdin)
except Exception: print("Panel answered with something that is not JSON - is the URL right?"); sys.exit(2)
print(json.dumps(d)); sys.exit(0 if d.get("ok") else 1)'
}
jget() { python3 -c 'import json,sys;d=json.loads(sys.argv[1]);print(d.get(sys.argv[2],""))' "$1" "$2"; }
cmd_node() { need_root; mkdir -p "$(dirname "$LOG")"; : > "$LOG"; banner
  NURL=""; NTOK=""; NSEC=""; local a
  while [ $# -gt 0 ]; do case "$1" in --url) NURL="${2:-}"; shift 2;; --token) NTOK="${2:-}"; shift 2;; --secret) NSEC="${2:-}"; shift 2;; *) shift;; esac; done
  head_ "Node setup"
  info "In your panel: Admin → Nodes → Connect a node. It shows the URL, token and secret."
  [ -n "$NURL" ] || NURL=$(ask "Panel URL (https://panel.example.com)")
  [ -n "$NTOK" ] || NTOK=$(ask "Node token (AXN-XXXXXXXX)")
  [ -n "$NSEC" ] || NSEC=$(asks "Node secret (hidden)")
  NURL="${NURL%/}"; case "$NURL" in http://*|https://*) ;; *) bad "The URL must start with https:// (or http://)"; exit 1;; esac
  [ -n "$NTOK" ] && [ -n "$NSEC" ] || { bad "Token and secret are required"; exit 1; }
  head_ "1 · Checking this server"
  detect_net; ipv6_only_fixes
  [ "$HAS4" = 1 ] && ok "Public IPv4: ${IP4:-yes}" || warn "No public IPv4 - the panel must reach this node over IPv6 (${IP6:-none})"
  local cores ram; cores=$(nproc 2>/dev/null || echo ?); ram=$(awk '/MemTotal/{printf "%.0f", $2/1048576}' /proc/meminfo 2>/dev/null)
  ok "${cores} CPU cores, ${ram:-?} GB RAM"
  if [ -c /dev/kvm ]; then ok "/dev/kvm present - VPS can run nested virtualization (KVM inside the VPS)"; else warn "No /dev/kvm on this machine - VPS can still run, but KVM inside a VPS will not work here"; fi
  printf '\n  %sPanel check%s\n' "$B" "$N"
  local out; out=$(curl -sS --max-time 15 -o /dev/null -w '%{http_code}' "$NURL/healthz" 2>&1) || true
  [ "$out" = 200 ] && ok "Panel reachable: $NURL" || { bad "Cannot reach $NURL/healthz (got: ${out:-nothing}). Check the URL and that the panel is online."; exit 1; }
  head_ "2 · Dependencies"
  step "OpenSSH server, curl, python3" bash -c 'export DEBIAN_FRONTEND=noninteractive; apt-get update -qq && apt-get install -y -qq openssh-server curl ca-certificates python3 iproute2' || exit 1
  systemctl enable --now ssh >/dev/null 2>&1 || systemctl enable --now sshd >/dev/null 2>&1 || true
  local SPORT; SPORT=$(sshd -T 2>/dev/null | awk '/^port /{print $2; exit}'); SPORT=${SPORT:-22}; ok "SSH is listening on port $SPORT"
  printf '\n  %sVPS engine for this node%s\n    1) %sDocker%s  - works on almost any server\n    2) LXD     system containers or VMs\n    3) LXC     plain LXC containers (best inside another container/VPS)\n    4) QEMU    full virtual machines\n' "$B" "$N" "$A" "$N"
  local E DEF=1; [ -r /dev/kvm ] && [ -w /dev/kvm ] && { DEF=4; info "/dev/kvm found - QEMU (real KVM VMs) is the best choice here"; }
  case "$(ask "Choose" "$DEF")" in 2) E=lxd;; 3) E=lxc;; 4) E=qemu;; *) E=docker;; esac
  head_ "3 · Installing the $E engine"
  install_engine "$E" || { bad "Engine install failed - see $LOG"; exit 1; }
  head_ "4 · Connecting to the panel"
  local body resp; body=$(node_json token "$NTOK" secret "$NSEC")
  resp=$(node_post /api/node/enroll "$body"); local rc=$?
  [ $rc = 0 ] || { bad "Panel refused: $(jget "$resp" error 2>/dev/null || echo "$resp")"; exit 1; }
  ok "Token accepted by the panel (node: $(jget "$resp" node))"
  local pub; pub=$(jget "$resp" public_key); [ -n "$pub" ] || { bad "Panel did not send its SSH key"; exit 1; }
  mkdir -p /root/.ssh && chmod 700 /root/.ssh; touch /root/.ssh/authorized_keys; chmod 600 /root/.ssh/authorized_keys
  grep -qF "$pub" /root/.ssh/authorized_keys || printf '%s\n' "$pub" >> /root/.ssh/authorized_keys
  local prl; prl=$(sshd -T 2>/dev/null | awk '/^permitrootlogin /{print $2}')
  if [ "$prl" = no ]; then mkdir -p /etc/ssh/sshd_config.d; printf 'PermitRootLogin prohibit-password\n' > /etc/ssh/sshd_config.d/00-axionhost.conf; systemctl reload ssh >/dev/null 2>&1 || systemctl reload sshd >/dev/null 2>&1; ok "Root login by key enabled (passwords stay off)"; fi
  ok "Panel SSH key installed"
  local host="${IP4:-$IP6}"; body=$(node_json token "$NTOK" secret "$NSEC" host "$host" port "$SPORT" engine "$E")
  resp=$(node_post /api/node/confirm "$body"); rc=$?
  if [ $rc = 0 ]; then
    box "This node is connected!" "" "Panel   : $NURL" "Address : $host:$SPORT" "Engine  : $E" "CPU/RAM : $(jget "$resp" cpu) vCPU / $(( $(jget "$resp" ram) / 1073741824 )) GB" "" "Open Admin > Give VPS and pick this node."
  else bad "$(jget "$resp" error 2>/dev/null || echo "$resp")"; warn "Fix the problem above, then run the same command again (the token stays valid for 24 hours)."; exit 1; fi
}
cmd_pick() { banner; head_ "What do you want to install?"
  printf '    %sA)%s Panel   the website + admin + billing-free VPS control (one per company)\n    %sB)%s Node    a server that runs the VPS, connects to your panel with a token\n\n' "$A" "$N" "$A" "$N"
  case "$(ask "Which service do you want to install? (A/B)" A)" in b|B|node|Node) cmd_node;; *) cmd_install;; esac; }
# ---------- commands ----------
cmd_install() {
  need_root; mkdir -p "$(dirname "$LOG")"; : > "$LOG"; banner
  for f in app.py core.py ops.py worker.py panel_bot.py requirements-panel.txt; do [ -f "$f" ] || { bad "Missing $f — upload ALL panel files first"; exit 1; }; done
  [ -d templates ] && [ -d static ] || { bad "Missing templates/ or static/ folder"; exit 1; }
  head_ "1 · Checking your server"
  detect_net
  [ "$HAS4" = 1 ] && ok "Public IPv4: ${IP4:-yes}" || warn "No public IPv4 (that's fine — IPv6 / tunnel mode)"
  [ "$HAS6" = 1 ] && ok "Public IPv6: ${IP6:-yes}" || info "No IPv6"
  [ "$HAS4$HAS6" = "00" ] && warn "No public IP at all — Cloudflare Tunnel mode will still work (outbound only)."
  ipv6_only_fixes
  head_ "2 · Installing dependencies"
  step "Python, venv & packages" install_deps || exit 1
  head_ "3 · Configuration"
  if [ -f "$CFG" ] && ! yesno "config.panel.json exists — reconfigure?" n; then ok "Keeping existing config"; PORT=$(cfgget port); MODE=keep
  else
    printf '\n  %sHow will people reach your panel?%s\n    1) %sCloudflare Tunnel%s  ← recommended: works with IPv6-only / no public IPv4 / behind NAT, zero open ports\n    2) Caddy auto-HTTPS     needs ports 80+443 and a DNS record (A or AAAA) to this server\n    3) Local only           127.0.0.1, test or use your own proxy\n\n' "$B" "$N" "$A" "$N"
    case "$(ask "Choose" 1)" in 2) MODE=caddy; TP=proxy;; 3) MODE=local; TP=none;; *) MODE=tunnel; TP=cloudflare;; esac
    PORT=$(ask "Internal web port (never exposed publicly)" 8080)
    if [ "$MODE" = local ]; then DOMAIN="localhost:$PORT"; BASE="http://localhost:$PORT"; SECURE=false
    else DOMAIN=$(ask "Panel domain (e.g. panel.example.com)"); [ -n "$DOMAIN" ] || { bad "Domain required"; exit 1; }; BASE="https://$DOMAIN"; SECURE=true; fi
    printf '\n  %sDiscord (Developer Portal → your application)%s\n' "$B" "$N"
    [ "$MODE" != local ] && info "OAuth2 → Redirects → add:  $BASE/auth/discord/callback"
    DID=$(ask "Client ID"); DSEC=$(asks "Client Secret (hidden)"); TOK=$(asks "Bot token (hidden, Enter to skip bot)")
    GID=$(ask "Discord server (guild) ID"); OWN=$(ask "YOUR Discord user ID (you become owner)")
    printf '\n  %sThis node%s\n' "$B" "$N"
    if [ "$HAS6" = 1 ]; then LISTEN="[::]"; info "IPv6 present → VPS SSH ports listen on IPv6 + IPv4 (dual-stack)"; else LISTEN="0.0.0.0"; fi
    NODEHOST=$(ask "Address users SSH to (IP or hostname)" "${IP4:-$IP6}")
    local KVMOK=0 DEF=1; [ -r /dev/kvm ] && [ -w /dev/kvm ] && KVMOK=1 && DEF=4
    printf '\n  %sVPS engine%s\n' "$B" "$N"
    if [ "$KVMOK" = 1 ]; then printf '    4) %sQEMU/KVM%s  ← recommended here: real KVM virtual machines, fastest, guests report "kvm"\n' "$B" "$N"; else warn "No /dev/kvm on this machine - real KVM VPS are not possible here (use a host with KVM)"; fi
    printf '    1) Docker   containers, work on any server\n    2) LXD      system containers or VMs, needs LXD ready\n    3) LXC      plain LXC containers, work inside another container\n'
    case "$(ask "Choose" "$DEF")" in 2) ENGINE=lxd;; 3) ENGINE=lxc;; 4) ENGINE=qemu;; *) ENGINE=docker;; esac
    SSHA=$(ask "VPS SSH port range — start" 20000); SSHB=$(ask "VPS SSH port range — end" 29999)
    case "$SSHA$SSHB" in *[!0-9]*) bad "Ports must be numbers"; exit 1;; esac
    write_config; set_backend "$ENGINE"; ok "config.panel.json written (chmod 600)"; install_engine "$ENGINE" || warn "Engine not ready — fix it, then run:  ./install-panel.sh engine $ENGINE"; step "Preparing database" "$VENV/bin/python" -c "import core;c=core.load_config('$CFG');core.init_db(core.connect(c['db_path']))"
    seed_node && ok "Node 1 → $NODEHOST (listen $LISTEN)"
    case "$MODE" in tunnel) setup_cloudflare || warn "Tunnel not finished — run later:  ./install-panel.sh cloudflare";; caddy) setup_caddy || warn "Caddy failed — see $LOG";; esac
    open_firewall
  fi
  head_ "4 · Starting services"
  step "Creating & starting systemd services" install_units || exit 1
  sleep 2; for s in $SERVICES; do systemctl is-enabled --quiet "$s" 2>/dev/null || continue; systemctl is-active --quiet "$s" && ok "$s running" || bad "$s failed — journalctl -u $s -n 30"; done
  local base; base=$(cfgget base_url)
  box "$BRAND Panel is installed!" "" "Panel   : $base" "Login   : open it, Continue with Discord (you = owner)" "Admin   : $base/admin" "" "Web port: 127.0.0.1:${PORT:-8080} (internal only)" "VPS SSH : ${SSHA:-20000}-${SSHB:-29999}/tcp  (open these)" "Logs    : ./install-panel.sh logs" "Check   : ./install-panel.sh doctor"
  printf '\n  %sThen in Discord:%s /admin setlog #staff-logs  and  /admin postpanel #panel\n\n' "$B" "$N"
}
cmd_update() { need_root; mkdir -p "$(dirname "$LOG")"; banner
  [ -d .git ] && step "Pulling latest code" git pull --ff-only || warn "Not a git checkout — upload new files manually"
  step "Updating packages" "$VENV/bin/pip" install -q -r requirements-panel.txt
  [ "$(cfgget backend)" = lxc ] && step "Updating LXC engine adapter" install -m 755 "$DIR/axlxc.py" /usr/local/bin/axlxc
  step "Installing watchdog" install_watchdog
  step "Restarting services" systemctl restart $SERVICES; }
cmd_engine() { need_root; mkdir -p "$(dirname "$LOG")"; local e="${1:-}"; case "$e" in docker|lxd|lxc|qemu) ;; *) echo "Usage: $0 engine docker|lxd|lxc|qemu"; exit 1;; esac
  banner; install_engine "$e" || exit 1; set_backend "$e"; step "Restarting panel services" bash -c "systemctl restart $SERVICES 2>/dev/null || systemctl restart ${SVC}-web ${SVC}-worker 2>/dev/null || pkill -f 'python.* worker.py' || true"
  ok "VPS engine is now: $e   (existing VPS created with the other engine are not moved)"; }
cmd_status() { for s in $SERVICES cloudflared caddy; do systemctl list-unit-files 2>/dev/null | grep -q "^$s.service" || continue; if systemctl is-active --quiet "$s"; then ok "$s"; else bad "$s (inactive)"; fi; done; }
cmd_doctor() { banner; head_ "Doctor"; detect_net; [ -f "$CFG" ] && ok "config.panel.json present" || bad "config.panel.json missing"
  [ "$HAS4" = 1 ] && ok "IPv4: ${IP4}" || info "IPv4: none"; [ "$HAS6" = 1 ] && ok "IPv6: ${IP6}" || info "IPv6: none"
  local eng; eng=$(cfgget backend); eng=${eng:-lxd}; ok "VPS engine: $eng"
  if [ "$eng" = lxc ]; then [ -x /usr/local/bin/axlxc ] && { /usr/local/bin/axlxc info >/dev/null 2>&1 && ok "LXC engine reachable" || bad "LXC engine not working: $(/usr/local/bin/axlxc info 2>&1 | tail -1)"; } || bad "axlxc missing - run: ./install-panel.sh engine lxc"; ip link show lxcbr0 >/dev/null 2>&1 && ok "bridge lxcbr0 is up" || bad "bridge lxcbr0 missing - systemctl restart lxc-net"; command -v socat >/dev/null && ok "socat (port proxies)" || bad "socat missing - apt install socat"
  elif [ "$eng" = docker ]; then command -v docker >/dev/null && { docker info >/dev/null 2>&1 && ok "Docker reachable" || bad "Docker installed but not responding"; } || bad "docker not found — run: ./install-panel.sh engine docker"
  else command -v lxc >/dev/null && { lxc info >/dev/null 2>&1 && ok "LXD reachable" || bad "LXD installed but not responding"; lxc storage list --format csv 2>/dev/null | head -3 | sed 's/^/      pool: /'; lxc storage list --format csv 2>/dev/null | grep -q . || bad "No LXD storage pool — run: lxd init --auto --storage-backend=dir (or switch: ./install-panel.sh engine docker)"; } || bad "lxc not found"; fi
  cmd_status; local p; p=$(cfgget port); p=${p:-8080}
  curl -fsS --max-time 5 "http://127.0.0.1:$p/healthz" >/dev/null 2>&1 && ok "Web answers on 127.0.0.1:$p" || bad "Web not answering on 127.0.0.1:$p  (journalctl -u ${SVC}-web -n 30)"
  curl -fsS --max-time 5 "http://[::1]:$p/healthz" >/dev/null 2>&1 && ok "Web answers on [::1]:$p" || warn "Not on [::1]:$p — in Cloudflare use  http://127.0.0.1:$p  (not localhost)"
  systemctl is-active --quiet ${SVC}-panelbot || { warn "Discord bot not running — last log lines:"; journalctl -u ${SVC}-panelbot -n 8 --no-pager 2>/dev/null | sed 's/^/      /'; }
  reach https://discord.com && ok "discord.com reachable" || bad "discord.com not reachable"
  local b; b=$(cfgget base_url); case "$b" in https://*) curl -fsS --max-time 10 "$b/healthz" >/dev/null 2>&1 && ok "Public URL works: $b" || warn "Public URL not answering yet: $b (DNS / tunnel hostname?)";; esac
  ls /etc/systemd/system/${SVC}-*.service >/dev/null 2>&1 || warn "services not installed"; echo; }
cmd_show() { "$VENV/bin/python" - <<PY
import json;d=json.load(open("$CFG"))
for k,v in d.items(): print("  "+k.ljust(24), ("*"*8 if ("secret" in k or "token" in k) and v else v))
PY
}
cmd_uninstall() { need_root; yesno "Stop & remove the $BRAND services? (data in $DIR is kept)" n || exit 0
  systemctl disable --now $SERVICES 2>/dev/null; rm -f /etc/systemd/system/${SVC}-*.service; systemctl daemon-reload; ok "Services removed. Data kept: panel.db, config.panel.json"; }
cmd_cloudflare() { need_root; mkdir -p "$(dirname "$LOG")"; PORT=$(cfgget port); PORT=${PORT:-8080}; local b; b=$(cfgget base_url); DOMAIN=${b#https://}; setup_cloudflare; }
cmd_pool() { need_root # per-VPS disk limits: a btrfs storage pool whose size limits are enforced (the default "dir" pool cannot limit anything)
  command -v lxc >/dev/null 2>&1 || { bad "lxc not found - this is for LXD nodes"; return 1; }
  command -v btrfs >/dev/null 2>&1 || apt-get install -y btrfs-progs >/dev/null 2>&1
  local P=/var/lib/axion-pool PL=axion
  if ! lxc storage show $PL >/dev/null 2>&1; then
    if [ ! -d "$P" ]; then btrfs subvolume create "$P" >/dev/null 2>&1 || { bad "Cannot create a btrfs subvolume here (the filesystem is not btrfs or the host forbids it). Disk limits are not possible on this node - ask your provider for a node with real disk quotas."; return 1; }; fi
    btrfs quota enable "$P" >/dev/null 2>&1 || true
    local SD=/var/snap/lxd/common/lxd/storage-pools/$PL   # leftover folder of an earlier failed try: remove if empty, else move aside
    [ -d "$SD" ] && { rmdir "$SD" 2>/dev/null || mv "$SD" "$SD.old.$(date +%s)"; }
    lxc storage create $PL btrfs source="$P" >/dev/null 2>&1 || { bad "LXD refused to create the btrfs pool: $(lxc storage create $PL btrfs source="$P" 2>&1 | tail -1)"; return 1; }
  fi
  lxc storage volume delete $PL axtest >/dev/null 2>&1 || true
  lxc storage volume create $PL axtest size=1GiB >/dev/null 2>&1 || { bad "Could not create a test volume with a size limit"; lxc storage delete $PL >/dev/null 2>&1; return 1; }
  local lim; lim=$(btrfs qgroup show -re --raw "$P" 2>/dev/null | awk '$4==1073741824 {print "yes"; exit}')
  lxc storage volume delete $PL axtest >/dev/null 2>&1 || true
  [ "$lim" = yes ] || { bad "The size limit was not enforced (no quota group with a 1 GiB limit). Not switching the panel to this pool."; return 1; }
  "$VENV/bin/python" - "$PL" <<PY
import sys,json
c=json.load(open("$CFG")); c["lxc_storage_pool"]=sys.argv[1]; json.dump(c,open("$CFG","w"),indent=2)
PY
  systemctl restart $SERVICES; ok "New VPS now get a hard disk limit (pool '$PL'). Existing VPS stay on the old pool."; }
cmd_owner() { need_root; "$VENV/bin/python" - "${1:-}" <<PY
import sys,json,sqlite3,os
os.chdir("$DIR")
cfg=json.load(open("$CFG")); db=sqlite3.connect(cfg.get("db_path","panel.db")); a=sys.argv[1].strip()
rows=db.execute("select id,username,email,discord_id,role from users order by id").fetchall()
if not a:
    print("  ID  ROLE      USERNAME / EMAIL / DISCORD-ID")
    for r in rows: print("  %-3s %-9s %s | %s | %s"%(r[0],r[4],r[1],r[2] or "-",r[3] or "-"))
    if not rows: print("  (no users yet - log in once first)")
    print("\n  Promote:  sudo bash install-panel.sh owner <ID | email | username | discord-id>"); sys.exit(0)
m=[r for r in rows if a in (str(r[0]),r[1],r[2],r[3])]
if len(m)!=1: print("  ERROR: %d users match '%s' - run without argument to list them"%(len(m),a)); sys.exit(1)
db.execute("update users set role='owner' where id=?",(m[0][0],)); db.commit()
print("  OK: %s (#%s) is now owner. Reload the page (Admin shows in the left rail)."%(m[0][1],m[0][0]))
PY
}
main() { case "${1:-pick}" in
  pick) cmd_pick;; node) shift; cmd_node "$@";; install) cmd_install;; update) cmd_update;; status) cmd_status;; doctor) cmd_doctor;; show) cmd_show;; owner) shift; cmd_owner "$@";; uninstall) cmd_uninstall;; cloudflare) cmd_cloudflare;; pool) cmd_pool;; engine) shift; cmd_engine "$@";;
  logs) journalctl -u ${SVC}-web -u ${SVC}-worker -u ${SVC}-panelbot -f -n 40;; restart) systemctl restart $SERVICES && ok "restarted";;
  *) echo "Usage: $0 [node|install|update|status|logs|restart|doctor|cloudflare|show|owner|pool|uninstall]";; esac; }
[ "${AXP_SOURCE_ONLY:-0}" = 1 ] || main "$@"
# end of install-panel.sh
