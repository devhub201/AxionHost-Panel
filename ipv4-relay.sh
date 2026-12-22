#!/usr/bin/env bash
# AxionHost IPv4 relay: give an IPv6-only VPS host a public IPv4 (inbound ports + outbound internet) through a small IPv4 VPS using WireGuard.
#   RELAY  (small IPv4 VPS):   bash ipv4-relay.sh relay
#   HOST   (IPv6-only, LXD):   bash ipv4-relay.sh host <RELAY_ENDPOINT> <RELAY_PUBKEY>
#   RELAY  (after host step):  bash ipv4-relay.sh addpeer <HOST_PUBKEY>
#   one code (panel Admin > Nodes > IPv4 link):  [RELAY_IP=<extra IPv4>] bash ipv4-relay.sh link relay|host <PANEL_URL> <CODE>
#   test:                      bash ipv4-relay.sh status
# Env: PORT_START/PORT_END (default 20000-50000 = the range the AVM bot hands out), WG_PORT (51820), LXD_BRIDGE (lxdbr0). DRYRUN=1 prints instead of applying.
set -u
MODE="${1:-}"; PORT_START="${PORT_START:-20000}"; PORT_END="${PORT_END:-50000}"; WG_PORT="${WG_PORT:-51820}"; BR="${LXD_BRIDGE:-lxdbr0}"
RELAY_WG=10.77.0.1; HOST_WG=10.77.0.2; CONF=/etc/wireguard/wg0.conf; DRY="${DRYRUN:-0}"
ok(){ printf ' \033[32m✔\033[0m %s\n' "$*"; }; bad(){ printf ' \033[31m✘\033[0m %s\n' "$*"; }; say(){ printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
run(){ if [ "$DRY" = 1 ]; then echo "  [dry] $*"; else "$@"; fi; }
[ "$DRY" = 1 ] || [ "$(id -u)" = 0 ] || { bad "root se chalao (sudo -i)"; exit 1; }
install_wg(){ command -v wg >/dev/null && return 0; export DEBIAN_FRONTEND=noninteractive; run apt-get update -qq >/dev/null 2>&1; run apt-get install -y -qq wireguard wireguard-tools iptables iproute2 curl >/dev/null 2>&1; command -v wg >/dev/null || [ "$DRY" = 1 ] || { bad "wireguard install nahi hua (apt-get install wireguard)"; exit 1; }; ok "wireguard"; }
keys(){ [ -f /etc/wireguard/priv ] || { mkdir -p /etc/wireguard; umask 077; wg genkey > /etc/wireguard/priv; }; wg pubkey < /etc/wireguard/priv > /etc/wireguard/pub; }
up(){ if [ "$DRY" = 1 ]; then return; fi; sysctl -w net.ipv4.ip_forward=1 >/dev/null; echo 'net.ipv4.ip_forward=1' > /etc/sysctl.d/99-axion-relay.conf
  if [ -d /run/systemd/system ]; then systemctl enable wg-quick@wg0 >/dev/null 2>&1; systemctl restart wg-quick@wg0; else wg-quick down wg0 2>/dev/null; wg-quick up wg0; fi; }
ufw_open(){ command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q "Status: active" && { run ufw allow $WG_PORT/udp >/dev/null; run ufw allow $PORT_START:$PORT_END/tcp >/dev/null; run ufw allow $PORT_START:$PORT_END/udp >/dev/null; run sed -i 's/^DEFAULT_FORWARD_POLICY=.*/DEFAULT_FORWARD_POLICY="ACCEPT"/' /etc/default/ufw; run ufw reload >/dev/null; ok "ufw: ports khole"; }; }

case "$MODE" in
relay)
  say "RELAY setup"; install_wg; [ "$DRY" = 1 ] || keys
  WAN=$(ip -4 route show default 2>/dev/null | awk '{print $5; exit}'); WAN=${WAN:-eth0}
  V4=$(curl -4 -s --max-time 6 ifconfig.me 2>/dev/null); V6=$(curl -6 -s --max-time 6 ifconfig.me 2>/dev/null)
  MATCH="-i $WAN"; SNATACT="-j MASQUERADE"; OUTDEV=$WAN; EXTRA_UP=""; EXTRA_DOWN=""
  if [ -n "${RELAY_IP:-}" ]; then       # an extra public IPv4 that is delivered through another interface (e.g. a transit tunnel): answers and the VPS' internet must leave through that interface
    V4="$RELAY_IP"; MATCH="-d $RELAY_IP"; SNATACT="-j SNAT --to-source $RELAY_IP"
    RT=$(ip -4 route get 1.1.1.1 from "$RELAY_IP" 2>/dev/null | head -1); RDEV=$(printf '%s' "$RT" | sed -n 's/.* dev \([^ ]*\).*/\1/p'); RGW=$(printf '%s' "$RT" | sed -n 's/.* via \([^ ]*\).*/\1/p'); RDEV=${RDEV:-$WAN}; OUTDEV=$RDEV
    ok "Public IP $RELAY_IP leaves through $RDEV${RGW:+ (gateway $RGW)}"
    EXTRA_UP="ip rule add from 10.77.0.0/24 table 177 priority 177; ip route add default ${RGW:+via $RGW }dev $RDEV table 177; iptables -I FORWARD -i $RDEV -o wg0 -j ACCEPT; iptables -I FORWARD -i wg0 -o $RDEV -j ACCEPT"
    EXTRA_DOWN="ip rule del from 10.77.0.0/24 table 177 priority 177; ip route del default ${RGW:+via $RGW }dev $RDEV table 177; iptables -D FORWARD -i $RDEV -o wg0 -j ACCEPT; iptables -D FORWARD -i wg0 -o $RDEV -j ACCEPT"
  fi   # RELAY_IP=<extra public IPv4 on this machine>: use that address instead of the default one
  PRIV=$( [ "$DRY" = 1 ] && echo PRIVKEY || cat /etc/wireguard/priv ); PUB=$( [ "$DRY" = 1 ] && echo PUBKEY || cat /etc/wireguard/pub )
  EXISTING=""; [ -f "$CONF" ] && EXISTING=$(awk '/^\[Peer\]/{p=1} p' "$CONF")
  CONTENT="[Interface]
Address = $RELAY_WG/24
ListenPort = $WG_PORT
PrivateKey = $PRIV
MTU = 1280
PostUp = iptables -t nat -A PREROUTING $MATCH -p tcp --dport $PORT_START:$PORT_END -j DNAT --to-destination $HOST_WG; iptables -t nat -A PREROUTING $MATCH -p udp --dport $PORT_START:$PORT_END -j DNAT --to-destination $HOST_WG; iptables -t nat -A POSTROUTING -o wg0 -j MASQUERADE; iptables -t nat -A POSTROUTING -s 10.77.0.0/24 -o $OUTDEV $SNATACT; iptables -I FORWARD -i $WAN -o wg0 -j ACCEPT; iptables -I FORWARD -i wg0 -o $WAN -j ACCEPT${EXTRA_UP:+; $EXTRA_UP}
PostDown = iptables -t nat -D PREROUTING $MATCH -p tcp --dport $PORT_START:$PORT_END -j DNAT --to-destination $HOST_WG; iptables -t nat -D PREROUTING $MATCH -p udp --dport $PORT_START:$PORT_END -j DNAT --to-destination $HOST_WG; iptables -t nat -D POSTROUTING -o wg0 -j MASQUERADE; iptables -t nat -D POSTROUTING -s 10.77.0.0/24 -o $OUTDEV $SNATACT; iptables -D FORWARD -i $WAN -o wg0 -j ACCEPT; iptables -D FORWARD -i wg0 -o $WAN -j ACCEPT${EXTRA_DOWN:+; $EXTRA_DOWN}
$EXISTING"
  if [ "$DRY" = 1 ]; then echo "$CONTENT"; else umask 077; echo "$CONTENT" > $CONF; up; fi; ufw_open
  say "Ab HOST (IPv6 wali VPS) par yeh chalao:"
  EP=${V6:-$V4}; [ -n "$V6" ] && ok "Relay ke paas IPv6 hai - best (seedha connect)" || echo " (Relay IPv6 nahi - host NAT64 se IPv4 tak pahunchega, thoda unreliable ho sakta hai)"
  echo "  bash ipv4-relay.sh host $EP $PUB"
  echo; echo " Phir host ka public key yahan (relay par) daalna:  bash ipv4-relay.sh addpeer <HOST_PUBKEY>"
  echo " Relay IPv4 (bot config 'server_ip' mein yahi daalna): ${V4:-?}";;
addpeer)
  K="${2:-}"; [ ${#K} -ge 40 ] || { bad "Usage: bash ipv4-relay.sh addpeer <HOST_PUBKEY>"; exit 1; }
  if [ "$DRY" = 1 ]; then echo "  [dry] wg set wg0 peer $K allowed-ips $HOST_WG/32"; else
    wg set wg0 peer "$K" allowed-ips $HOST_WG/32 persistent-keepalive 25 && ok "peer joda"
    grep -q "$K" $CONF || printf '\n[Peer]\nPublicKey = %s\nAllowedIPs = %s/32\nPersistentKeepalive = 25\n' "$K" "$HOST_WG" >> $CONF; sleep 4
    wg show wg0 latest-handshakes | grep -q "$K" && ok "host connect ho gaya" || echo " handshake abhi nahi aaya - host par 'bash ipv4-relay.sh status' chalao"; fi;;
host)
  EP="${2:-}"; RK="${3:-}"; [ -n "$EP" ] && [ ${#RK} -ge 40 ] || { bad "Usage: bash ipv4-relay.sh host <RELAY_ENDPOINT> <RELAY_PUBKEY>"; exit 1; }
  say "HOST setup"; install_wg; [ "$DRY" = 1 ] || keys
  case "$EP" in *:*) EPA="[$EP]";; *) # IPv4 only relay -> NAT64 (host has no IPv4)
    IFS=. read -r a b c d <<<"$EP"; EPA=$(printf '[2a00:1098:2c::%x%02x:%x%02x]' $a $b $c $d); echo " IPv4 endpoint -> NAT64: $EPA";; esac
  NET=$(lxc network get "$BR" ipv4.address 2>/dev/null); [ -n "$NET" ] || { bad "LXD bridge '$BR' nahi mila (LXD installed? LXD_BRIDGE=... set karo)"; [ "$DRY" = 1 ] || exit 1; NET=10.0.0.1/24; }
  SUB=$(python3 -c "import ipaddress,sys;print(ipaddress.ip_interface(sys.argv[1]).network)" "$NET")
  PRIV=$( [ "$DRY" = 1 ] && echo PRIVKEY || cat /etc/wireguard/priv ); PUB=$( [ "$DRY" = 1 ] && echo PUBKEY || cat /etc/wireguard/pub )
  CONTENT="[Interface]
Address = $HOST_WG/24
PrivateKey = $PRIV
Table = off
MTU = 1280
PostUp = ip rule add from $SUB table 100 priority 100; ip route add default dev wg0 table 100; iptables -t nat -A POSTROUTING -o wg0 -j MASQUERADE; iptables -I INPUT -i wg0 -j ACCEPT; iptables -I FORWARD -i $BR -o wg0 -j ACCEPT; iptables -I FORWARD -i wg0 -o $BR -j ACCEPT
PostDown = ip rule del from $SUB table 100 priority 100; ip route del default dev wg0 table 100; iptables -t nat -D POSTROUTING -o wg0 -j MASQUERADE; iptables -D INPUT -i wg0 -j ACCEPT; iptables -D FORWARD -i $BR -o wg0 -j ACCEPT; iptables -D FORWARD -i wg0 -o $BR -j ACCEPT

[Peer]
PublicKey = $RK
Endpoint = $EPA:$WG_PORT
AllowedIPs = 0.0.0.0/0
PersistentKeepalive = 25"
  if [ "$DRY" = 1 ]; then echo "$CONTENT"; else umask 077; echo "$CONTENT" > $CONF; up; fi
  say "Ab RELAY (IPv4 VPS) par yeh chalao:"; echo "  bash ipv4-relay.sh addpeer $PUB"; echo; echo " Phir yahan: bash ipv4-relay.sh status";;
link)
  # One-code setup: relay = the machine that has the public IPv4, host = the node (LXD) that has none. Keys are exchanged through the panel.
  ROLE="${2:-}"; PU="${3:-}"; CODE="${4:-}"; PU="${PU%/}"
  { [ "$ROLE" = relay ] || [ "$ROLE" = host ]; } && [ -n "$PU" ] && [ -n "$CODE" ] || { bad "Usage: bash ipv4-relay.sh link relay|host <PANEL_URL> <CODE>"; exit 1; }
  [ "$DRY" = 1 ] || { command -v python3 >/dev/null 2>&1 || { apt-get update -qq >/dev/null 2>&1; apt-get install -y -qq python3 >/dev/null 2>&1; }; command -v curl >/dev/null 2>&1 || { apt-get install -y -qq curl >/dev/null 2>&1; }; }
  post() { python3 -c 'import json,sys;print(json.dumps(dict(zip(sys.argv[1::2],sys.argv[2::2]))))' code "$CODE" role "$ROLE" "$@" | curl -sS -m 25 -H 'Content-Type: application/json' -d @- "$PU/api/link/exchange"; }
  jx() { python3 -c 'import json,sys
try: d=json.loads(sys.stdin.read())
except Exception: print(""); sys.exit(0)
print(d.get(sys.argv[1],"") if d.get("ok") else ("ERR:"+str(d.get("error",""))))' "$1"; }
  SELF="$0"
  if [ "$ROLE" = relay ]; then
    say "RELAY: setting up WireGuard"; bash "$SELF" relay >/dev/null 2>&1 || { bad "relay setup failed - run: bash $SELF relay"; exit 1; }
    PUBK=$(cat /etc/wireguard/pub); V4=$(curl -4 -s --max-time 8 ifconfig.me 2>/dev/null); V6=$(curl -6 -s --max-time 8 ifconfig.me 2>/dev/null); [ -n "${RELAY_IP:-}" ] && { V4="$RELAY_IP"; V6=""; }; EP=${V6:-$V4}
    [ -n "$EP" ] || { bad "This machine has no public address"; exit 1; }
    R=$(post pub "$PUBK" ep "$EP" v4 "$V4"); case "$(printf '%s' "$R" | jx host_pub)" in ERR:*) bad "Panel: $(printf '%s' "$R" | jx host_pub)"; exit 1;; esac
    ok "Sent to the panel (public IPv4: ${V4:-none})"; echo " Waiting for the node to connect. Run the node command on the node now..."
    for _ in $(seq 1 240); do HP=$(post pub "$PUBK" ep "$EP" v4 "$V4" | jx host_pub); case "$HP" in ERR:*) bad "Panel: $HP"; exit 1;; "") sleep 5;; *) break;; esac; done
    [ -n "${HP:-}" ] && [ "${HP#ERR:}" = "$HP" ] || { bad "The node did not connect within 20 minutes"; exit 1; }
    bash "$SELF" addpeer "$HP"; echo; ok "Relay done. VPS on the node now use ${V4:-this IP}"
  else
    say "NODE: setting up WireGuard"; install_wg; [ "$DRY" = 1 ] || keys; PUBK=$(cat /etc/wireguard/pub)
    echo " Waiting for the relay. Run the relay command on the machine that has the public IPv4..."
    for _ in $(seq 1 240); do R=$(post pub "$PUBK"); RK=$(printf '%s' "$R" | jx relay_pub); case "$RK" in ERR:*) bad "Panel: $RK"; exit 1;; "") sleep 5;; *) break;; esac; done
    [ -n "${RK:-}" ] && [ "${RK#ERR:}" = "$RK" ] || { bad "The relay did not connect within 20 minutes"; exit 1; }
    RE=$(printf '%s' "$R" | jx relay_ep); bash "$SELF" host "$RE" "$RK" || exit 1; sleep 6; bash "$SELF" status
  fi;;
status)
  say "STATUS"; wg show wg0 2>&1 | grep -E "endpoint|handshake|transfer|peer" | sed 's/^/ /'
  if ping -c1 -W3 $RELAY_WG >/dev/null 2>&1; then ok "relay ping ($RELAY_WG) OK"; elif ping -c1 -W3 $HOST_WG >/dev/null 2>&1; then ok "host ping ($HOST_WG) OK"; else bad "tunnel ping fail (handshake? firewall UDP $WG_PORT?)"; fi
  if command -v lxc >/dev/null; then C=$(lxc list -c n -f csv status=running 2>/dev/null | head -1); if [ -n "$C" ]; then IP=$(lxc exec "$C" -- curl -4 -s --max-time 8 ifconfig.me 2>/dev/null); [ -n "$IP" ] && ok "VPS '$C' ka IPv4 internet: $IP (yahi relay ka IP hona chahiye)" || bad "VPS '$C' ko IPv4 internet nahi mila"; fi; fi;;
*) sed -n 2,8p "$0"; exit 1;;
esac
echo
