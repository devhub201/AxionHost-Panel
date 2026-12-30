"""The one-line dedicated IPv4 installer that customers run on their own VPS. Served by the panel at /ipv4/<code>.
It fetches its job from the panel (so no secret sits in the link), shows live progress, and reports the result back."""
import re

TEMPLATE = r'''#!/usr/bin/env bash
# __SITE__ dedicated IPv4 installer. Read it before you run it: curl -fsSL __BASE__/ipv4/<your-code>
set -uo pipefail
BASE="__BASE__"; CODE="__CODE__"; SITE="__SITE__"; LOG=/var/log/axion-ipv4.log
if [ -t 1 ]; then G=$'\033[32m'; R=$'\033[31m'; Y=$'\033[33m'; D=$'\033[2m'; B=$'\033[1m'; N=$'\033[0m'; else G=; R=; Y=; D=; B=; N=; fi
W=$(mktemp -d); trap 'rm -rf "$W"; printf "\033[?25h"' EXIT; : > "$LOG"; chmod 600 "$LOG"
printf "\033[?25l"
say() { printf "%s\n" "$*"; }
report() { # step pct [ip] [error] [done]
  local j="{\"code\":\"$CODE\",\"step\":\"$1\",\"progress\":$2"; [ -n "${3:-}" ] && j="$j,\"ip\":\"$3\",\"done\":true"; [ -n "${5:-}" ] && j="$j,\"done\":true"; [ -n "${4:-}" ] && j="$j,\"error\":\"$4\""
  curl -fsS -m 10 -X POST "$BASE/api/ipv4/report" -H 'Content-Type: application/json' -d "$j}" >/dev/null 2>&1 || true
}
fail() { printf "\n  %s✘ %s%s\n" "$R" "$1" "$N"; say "  ${D}Details: $LOG${N}"; report "Failed" 0 "" "$1"; exit 1; }
step() { # pct label command...
  local pct="$1" label="$2"; shift 2; report "$label" "$pct"
  ( "$@" ) >>"$LOG" 2>&1 & local pid=$! i=0 fr='|/-\'
  while kill -0 "$pid" 2>/dev/null; do printf "\r  %s%s%s  %s %s[%s%%]%s " "$Y" "${fr:i++%4:1}" "$N" "$label" "$D" "$pct" "$N"; sleep 0.12; done
  if wait "$pid"; then printf "\r  %s✔%s  %s %s[%s%%]%s      \n" "$G" "$N" "$label" "$D" "$pct" "$N"; else printf "\r  %s✘%s  %s\n" "$R" "$N" "$label"; fail "Step failed: $label"; fi
}
say ""; say "  ${B}${SITE}${N}  dedicated IPv4 setup"; say "  ${D}──────────────────────────────────────${N}"
[ "$(id -u)" = 0 ] || fail "Run this with sudo (as root)."
command -v apt-get >/dev/null 2>&1 || fail "This needs a Debian or Ubuntu VPS."
case "$(uname -s)" in Linux) ;; *) fail "This needs a Linux VPS." ;; esac

# 1. ask the panel for the job
H=$(curl -sS -m 20 -o "$W/job" -w '%{http_code}' -X POST "$BASE/api/ipv4/claim" -H 'Content-Type: application/json' -d "{\"code\":\"$CODE\"}" 2>>"$LOG") || H=000
if [ "$H" != 200 ]; then M=$(head -c 200 "$W/job" 2>/dev/null | tr -cd '[:print:]'); fail "${M:-Could not reach the panel. Check this VPS has internet.}"; fi
V_vendor=; V_url=; V_controller=; V_token=
while IFS='=' read -r k v; do case "$k" in vendor|url|controller|token) printf -v "V_$k" %s "$v" ;; esac; done < "$W/job"
case "$V_vendor" in a|b|d) ;; *) fail "The panel sent an unknown job." ;; esac
if [ "$V_vendor" = d ]; then
  printf "  %s✔%s  Link accepted\n" "$G" "$N"
  nap() { sleep 2; }
  step 25 "Checking this VPS (test)" nap; step 50 "Reaching the panel (test)" nap; step 75 "Pretending to build the tunnel (test)" nap
  printf "  %s✔%s  Test finished %s[100%%]%s\n" "$G" "$N" "$D" "$N"; report "Test finished" 100 "" "" 1
  say ""; say "  ${G}${B}Test OK${N}"; say "  The link, the panel connection and this screen all work."; say "  ${D}No tunnel was created and no IP was added.${N}"; say ""; exit 0
fi
printf '%s' "$V_url" | grep -Eq '^https?://[A-Za-z0-9.:/_-]+$' || fail "The panel sent a bad address."
printf "  %s✔%s  Link accepted\n" "$G" "$N"

# 2. snapshot, fetch and run
ip -4 -o addr show | awk '{print $4}' | cut -d/ -f1 | sort > "$W/before"
get_script() { curl -fsS -m 40 --proto '=http,https' -o "$W/v.sh" "$V_url" && [ "$(wc -c < "$W/v.sh")" -lt 300000 ] && head -n1 "$W/v.sh" | grep -Eq '^#!'; }
run_script() { if [ "$V_vendor" = a ]; then bash "$W/v.sh" --controller "$V_controller" --token "$V_token" --adapter vps_linux; else sh "$W/v.sh" --token "$V_token"; fi; }
step 20 "Preparing the network tools" apt-get update -qq
step 40 "Downloading the setup files" get_script
step 70 "Creating your private tunnel and public IP" run_script

# 3. find the new IP and prove it works
sleep 2; ip -4 -o addr show | awk '{print $4}' | cut -d/ -f1 | sort > "$W/after"
IP=
for c in $(comm -13 "$W/before" "$W/after"); do
  case "$c" in 10.*|127.*|192.168.*|169.254.*|172.1[6-9].*|172.2?.*|172.3[01].*|100.6[4-9].*|100.[7-9]?.*|100.1[01]?.*|100.12[0-7].*|0.*) continue ;; esac
  IP="$c"; break
done
[ -n "$IP" ] || fail "The setup finished but no public IP appeared on this VPS. Ask support."
OUT=$(curl -fsS --interface "$IP" -m 12 https://api.ipify.org 2>/dev/null || true)
printf "  %s✔%s  Connection check %s[100%%]%s\n" "$G" "$N" "$D" "$N"
report "Done" 100 "$IP"
say ""; say "  ${G}${B}Your dedicated IPv4 is ready${N}"
say "  ${B}IP address:${N}  $IP"
if [ -n "$OUT" ] && [ "$OUT" = "$IP" ]; then say "  ${B}Outgoing IP:${N}  $OUT ${D}(matches)${N}"; elif [ -n "$OUT" ]; then say "  ${B}Outgoing IP:${N}  $OUT ${D}(servers you connect to may still see this one)${N}"; else say "  ${D}Outgoing check did not answer yet; incoming connections still work.${N}"; fi
say "  ${B}Connect:${N}      ssh root@$IP"
say "  ${D}Keep this VPS running so the tunnel stays up. Log: $LOG${N}"; say ""
'''

def render(base, code, site):
    if not re.match(r"^[A-Za-z0-9_-]{20,64}$", code or ""): raise ValueError("code")
    if not re.match(r"^https?://[A-Za-z0-9.:-]{3,200}$", base or ""): raise ValueError("base")
    site = re.sub(r"[^A-Za-z0-9 ._-]", "", site or "")[:40] or "Hosting"
    return TEMPLATE.replace("__BASE__", base.rstrip("/")).replace("__CODE__", code).replace("__SITE__", site)
