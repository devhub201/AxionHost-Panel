"""Minecraft panel operations. Every operation turns validated arguments into a fixed /bin/sh script that the worker runs inside the
customer's VPS. User text only ever reaches a script as a shlex-quoted word or as base64, never as shell code."""
import base64, re, shlex, secrets

ROOT = "/opt/minecraft"
MAX_EDIT = 400 * 1024
NAME_RE = re.compile(r"^[A-Za-z0-9_@+. -]{1,120}$")
JAR_RE = re.compile(r"^[A-Za-z0-9_.+-]{1,100}\.jar$")
JAR_ANY_RE = re.compile(r"^[A-Za-z0-9_.+-]{1,100}\.jar(\.disabled)?$")
BK_RE = re.compile(r"^mc-\d{8}-\d{6}\.tar\.gz$")
CDN_RE = re.compile(r"^https://cdn\.modrinth\.com/data/[A-Za-z0-9/_.%+-]{1,300}\.jar$")
ADDR_RE = re.compile(r"^[A-Za-z0-9.-]{3,120}(:\d{2,5})?$")
OPS = ("status", "start", "stop", "restart", "cmd", "ls", "read", "write", "mkdir", "rm", "rename", "plugins", "plugin_install", "plugin_remove", "backups", "backup_create", "backup_restore", "backup_delete", "playit_install", "playit_remove", "addr_set", "world_repair")

def rel(p):
    p = str(p or "").strip().strip("/")
    if not p: return ""
    parts = p.split("/")
    for x in parts:
        if x in ("", ".", "..") or not NAME_RE.match(x): raise ValueError("That path is not allowed")
    if len(p) > 240: raise ValueError("Path is too long")
    return "/".join(parts)

HEAD = r'''export LC_ALL=C.UTF-8; R=/opt/minecraft
[ -d "$R" ] || { echo "AXMC_ERR Minecraft is not installed on this VPS"; exit 0; }
path() { P=$(realpath -m -- "$R/$1") || exit 0; case "$P" in "$R"|"$R"/*) ;; *) echo "AXMC_ERR That path is not allowed"; exit 0;; esac; }
'''
WORLD_REPAIR = r'''LN=$(grep -s '^level-name=' "$R/server.properties" | head -1 | cut -d= -f2- | tr -d '\r'); [ -n "$LN" ] || LN=world
case "$LN" in */*|.*|*..*) echo "AXMC_ERR Unusual world name in server.properties. Fix level-name first."; exit 0;; esac
M="$R/.axion_repaired"; if [ -f "$M" ] && [ $(( $(date +%s) - $(stat -c %Y "$M" 2>/dev/null || echo 0) )) -lt 600 ]; then echo "AXMC_ERR The world was repaired a moment ago. Give the server a minute to start."; exit 0; fi
B=/opt/minecraft-backups/broken-world-$(date +%Y%m%d-%H%M%S); mkdir -p "$B"; chmod 700 /opt/minecraft-backups "$B" 2>/dev/null
systemctl stop minecraft 2>&1 | tail -1
for d in "$LN" "${LN}_nether" "${LN}_the_end"; do if [ -e "$R/$d" ]; then mv -- "$R/$d" "$B/" || { echo "AXMC_ERR Could not move $d (is the disk full?)"; exit 0; }; fi; done
touch "$M"; systemctl reset-failed minecraft 2>/dev/null; systemctl start minecraft 2>&1 | tail -2; sleep 2
'''
STATUS = r'''echo AXMC_OK
echo "STATE $(systemctl is-active minecraft 2>/dev/null | head -1)"
V=$(cat "$R/.axion_version" 2>/dev/null | head -1); [ -n "$V" ] || V=$(grep -m1 -o 'Starting minecraft server version [0-9.]*' "$R/logs/latest.log" 2>/dev/null | awk '{print $NF}')
echo "VER $V"
echo "PORT $(grep -s '^server-port=' "$R/server.properties" | head -1 | cut -d= -f2)"
echo "INPUT $([ -p /run/minecraft.stdin ] && echo 1 || echo 0)"
MP=$(systemctl show -p MainPID --value minecraft 2>/dev/null); [ "${MP:-0}" -gt 0 ] 2>/dev/null || MP=""
echo "RAM $([ -n "$MP" ] && ps -o rss= -p "$MP" 2>/dev/null | awk '{s+=$1} END{print int(s/1024)}' || echo 0)"
echo "XMX $(grep -o -- '-Xmx[0-9]*M' /etc/systemd/system/minecraft.service 2>/dev/null | head -1 | tr -dc 0-9)"
echo "CPU $([ -n "$MP" ] && ps -o %cpu= -p "$MP" 2>/dev/null | awk '{printf "%.0f", $1}')"
echo "UPT $([ -n "$MP" ] && ps -o etimes= -p "$MP" 2>/dev/null | tr -d ' ')"
DU=/run/axion_mc_du; if [ ! -f $DU ] || [ $(( $(date +%s) - $(stat -c %Y $DU 2>/dev/null || echo 0) )) -gt 90 ]; then timeout 8 du -sm "$R" 2>/dev/null | cut -f1 > $DU.t; mv -f $DU.t $DU 2>/dev/null; fi
echo "DISK $(head -1 $DU 2>/dev/null)"
PLN=""; if [ "$(systemctl is-active minecraft 2>/dev/null)" = active ]; then PLN=$(tail -n 4000 "$R/logs/latest.log" 2>/dev/null | awk '/Done \(/{delete a} / joined the game$/{n=$0; sub(/^.*: /,"",n); sub(/ joined the game$/,"",n); a[n]=1} / left the game$/{n=$0; sub(/^.*: /,"",n); sub(/ left the game$/,"",n); delete a[n]} END{for(k in a) printf "%s,", k}'); fi
echo "PLAYERS ${PLN%,}"
echo "ADDR $(head -c 120 "$R/.axion_addr" 2>/dev/null | head -1)"
echo "PLAYIT_BIN $([ -x /usr/local/bin/playit ] && echo 1 || echo 0)"
echo "PLAYIT $(systemctl is-active playit 2>/dev/null | head -1)"
PL=$(journalctl -u playit -n 300 --no-pager 2>/dev/null)
echo "CLAIM $(printf '%s\n' "$PL" | grep -o 'https://playit\.gg/[A-Za-z0-9/_?=&-]*' | tail -1)"
echo "TUNNEL $(printf '%s\n' "$PL" | grep -oE '[a-z0-9-]+(\.[a-z0-9-]+)*\.(ply\.gg|joinmc\.link|playit\.plus)(:[0-9]+)?' | tail -1)"
echo "NRESTART $(systemctl show -p NRestarts --value minecraft 2>/dev/null | head -1)"
CR=""; if [ "$(systemctl is-active minecraft 2>/dev/null)" != active ]; then journalctl -u minecraft -n 150 --no-pager 2>/dev/null | grep -qE 'Failed to load datapacks|No key dimensions|No key seed|Failed to read level\.dat|Exception reading .*level\.dat' && CR=world; fi
echo "CRASH $CR"
echo AXMC_LOG
if [ -f "$R/logs/latest.log" ]; then tail -n 160 "$R/logs/latest.log"; else journalctl -u minecraft -n 160 --no-pager 2>/dev/null; fi
'''
BACKUP_CREATE = r'''B=/opt/minecraft-backups; mkdir -p $B; chmod 700 $B
NEED=$(du -sm "$R" 2>/dev/null | cut -f1); AV=$(df -Pm "$B" 2>/dev/null | awk 'NR==2{print $4}')
[ "${AV:-0}" -gt $(( ${NEED:-0} + 100 )) ] || { echo "AXMC_ERR Not enough free disk space for a backup (the server is about ${NEED:-?} MB)"; exit 0; }
if [ -p /run/minecraft.stdin ] && [ "$(systemctl is-active minecraft 2>/dev/null)" = active ]; then echo "save-all flush" | timeout 5 tee /run/minecraft.stdin >/dev/null; sleep 4; fi
F=$B/mc-$(date +%Y%m%d-%H%M%S).tar.gz
tar -czf "$F.part" -C "$R" --exclude=./logs --exclude=./cache . 2>/dev/null; RC=$?
if [ "$RC" -le 1 ] && [ -s "$F.part" ]; then mv -f "$F.part" "$F"; else rm -f "$F.part"; echo "AXMC_ERR The backup could not be written (disk full?)"; exit 0; fi
ls -1t $B/mc-*.tar.gz 2>/dev/null | tail -n +6 | xargs -r rm -f
echo AXMC_OK
'''
BACKUP_RESTORE = r'''F=/opt/minecraft-backups/"$(basename %s)"; [ -f "$F" ] || { echo "AXMC_ERR Backup not found"; exit 0; }
tar -tzf "$F" >/dev/null 2>&1 || { echo "AXMC_ERR This backup file is damaged and was not restored"; exit 0; }
systemctl stop minecraft >/dev/null 2>&1; sleep 2
tar -xzf "$F" -C "$R" || { systemctl start minecraft >/dev/null 2>&1; echo "AXMC_ERR Restore failed half way. The server was started again."; exit 0; }
systemctl start minecraft >/dev/null 2>&1; echo AXMC_OK
'''
PLAYIT_UNIT = r'''[Unit]
Description=playit.gg tunnel
After=network-online.target
[Service]
Environment=HOME=/root
ExecStart=/usr/local/bin/playit
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
'''

def build(op, a):
    a = a if isinstance(a, dict) else {}
    if op not in OPS: raise ValueError("Unknown action")
    q = shlex.quote
    if op == "status": return HEAD + STATUS
    if op == "world_repair": return HEAD + WORLD_REPAIR + STATUS
    if op in ("start", "stop", "restart"): return HEAD + "systemctl %s minecraft 2>&1 | tail -3; sleep 2\n" % op + STATUS
    if op == "cmd":
        c = str(a.get("cmd", "")).strip().lstrip("/")
        if not re.match(r"^[ -~]{1,200}$", c): raise ValueError("Type a command (plain text, up to 200 characters)")
        return HEAD + '[ -p /run/minecraft.stdin ] || { echo "AXMC_ERR Console input is not set up on this server. Reinstall the Minecraft server once to turn it on."; exit 0; }\nprintf "%%s\\n" %s | timeout 5 tee /run/minecraft.stdin >/dev/null; echo AXMC_OK\n' % q(c)
    if op == "ls":
        p = rel(a.get("path"))
        return HEAD + 'path %s; [ -d "$P" ] || { echo "AXMC_ERR Folder not found"; exit 0; }\necho AXMC_OK\nfind "$P" -maxdepth 1 -mindepth 1 -printf \'%%y\\t%%s\\t%%T@\\t%%f\\n\' 2>/dev/null | sort -t"$(printf \'\\t\')" -k1,1 -k4,4\n' % q(p)
    if op == "read":
        p = rel(a.get("path")); 
        if not p: raise ValueError("Pick a file")
        return HEAD + ('path %s; [ -f "$P" ] || { echo "AXMC_ERR File not found"; exit 0; }\n[ "$(stat -c %%s "$P")" -le %d ] || { echo "AXMC_ERR This file is too big to edit here (max %d KB)"; exit 0; }\n'
                       'if grep -qP "\\x00" "$P"; then echo "AXMC_ERR This is a binary file and cannot be edited"; exit 0; fi\necho AXMC_OK\nbase64 -w0 "$P"\n') % (q(p), MAX_EDIT, MAX_EDIT // 1024)
    if op == "write":
        p = rel(a.get("path")); data = str(a.get("data_b64", ""))
        if not p: raise ValueError("Pick a file")
        if not re.match(r"^[A-Za-z0-9+/=]*$", data): raise ValueError("Bad file data")
        try: raw = base64.b64decode(data, validate=True)
        except Exception: raise ValueError("Bad file data")
        if len(raw) > MAX_EDIT: raise ValueError("File is too big (max %d KB)" % (MAX_EDIT // 1024))
        tag = "AXD" + secrets.token_hex(8)
        return HEAD + ('path %s; D=$(dirname "$P"); [ -d "$D" ] || { echo "AXMC_ERR Folder not found"; exit 0; }\nT=$(mktemp "$D/.axw.XXXXXX") || exit 0\nbase64 -d > "$T" <<\'%s\'\n%s\n%s\n'
                       '[ -s "$T" ] || [ -z "%s" ] || { rm -f "$T"; echo "AXMC_ERR Could not save the file"; exit 0; }\n[ -f "$P" ] && chmod --reference="$P" "$T" 2>/dev/null; mv -f "$T" "$P" && echo AXMC_OK\n') % (q(p), tag, data, tag, "x" if data else "")
    if op == "mkdir":
        p = rel(a.get("path"))
        if not p: raise ValueError("Give the folder a name")
        return HEAD + 'path %s; mkdir -p "$P" && echo AXMC_OK\n' % q(p)
    if op == "rm":
        p = rel(a.get("path"))
        if not p: raise ValueError("Pick a file or folder")
        return HEAD + 'path %s; [ "$P" != "$R" ] || exit 0; rm -rf -- "$P" && echo AXMC_OK\n' % q(p)
    if op == "rename":
        f, t = rel(a.get("path")), rel(a.get("to"))
        if not f or not t: raise ValueError("Give the new name")
        return HEAD + 'path %s; F=$P; path %s; [ -e "$F" ] || { echo "AXMC_ERR Not found"; exit 0; }\n[ ! -e "$P" ] || { echo "AXMC_ERR That name is already used"; exit 0; }\nmv -- "$F" "$P" && echo AXMC_OK\n' % (q(f), q(t))
    if op == "plugins": return HEAD + 'mkdir -p "$R/plugins"; echo AXMC_OK\nfind "$R/plugins" -maxdepth 1 \\( -name \'*.jar\' -o -name \'*.jar.disabled\' \\) -printf \'%s\\t%f\\n\' | sort -t"$(printf \'\\t\')" -k2\n'
    if op == "plugin_install":
        url, name = str(a.get("url", "")), str(a.get("name", ""))
        if not CDN_RE.match(url) or not JAR_RE.match(name): raise ValueError("Only .jar files from Modrinth can be installed here")
        return HEAD + 'mkdir -p "$R/plugins"; T=$(mktemp); curl -fsSL --max-time 120 --max-filesize 80000000 -o "$T" %s || { rm -f "$T"; echo "AXMC_ERR Download failed"; exit 0; }\nhead -c 4 "$T" | grep -q PK || { rm -f "$T"; echo "AXMC_ERR That is not a plugin file"; exit 0; }\nmv -f "$T" "$R/plugins/"%s && chmod 644 "$R/plugins/"%s && echo AXMC_OK\n' % (q(url), q(name), q(name))
    if op == "plugin_remove":
        name = str(a.get("name", ""))
        if not JAR_ANY_RE.match(name): raise ValueError("Bad plugin name")
        return HEAD + 'rm -f -- "$R/plugins/"%s && echo AXMC_OK\n' % q(name)
    if op == "backups": return HEAD + 'mkdir -p /opt/minecraft-backups; echo AXMC_OK\nfind /opt/minecraft-backups -maxdepth 1 -name \'mc-*.tar.gz\' -printf \'%s\\t%T@\\t%f\\n\' | sort -t"$(printf \'\\t\')" -k3 -r\n'
    if op == "backup_create": return HEAD + BACKUP_CREATE
    if op in ("backup_restore", "backup_delete"):
        n = str(a.get("name", ""))
        if not BK_RE.match(n): raise ValueError("Bad backup name")
        if op == "backup_delete": return HEAD + 'rm -f -- "/opt/minecraft-backups/"%s && echo AXMC_OK\n' % q(n)
        return HEAD + BACKUP_RESTORE % q(n)
    if op == "playit_install":
        tag = "AXU" + secrets.token_hex(6)
        return HEAD + ('case "$(uname -m)" in x86_64) B=playit-linux-amd64;; aarch64|arm64) B=playit-linux-aarch64;; *) echo "AXMC_ERR playit has no agent for this CPU"; exit 0;; esac\n'
                       'curl -fsSL --max-time 120 -o /usr/local/bin/playit "https://github.com/playit-cloud/playit-agent/releases/latest/download/$B" || { echo "AXMC_ERR Could not download the playit agent"; exit 0; }\n'
                       'chmod +x /usr/local/bin/playit\ncat > /etc/systemd/system/playit.service <<\'%s\'\n%s%s\nsystemctl daemon-reload; systemctl enable playit >/dev/null 2>&1; systemctl restart playit; sleep 6\n' % (tag, PLAYIT_UNIT, tag)) + STATUS
    if op == "playit_remove": return HEAD + "systemctl disable --now playit >/dev/null 2>&1; rm -f /etc/systemd/system/playit.service /usr/local/bin/playit; systemctl daemon-reload\n" + STATUS
    if op == "addr_set":
        v = str(a.get("addr", "")).strip()
        if v and not ADDR_RE.match(v): raise ValueError("Paste the address like name.joinmc.link or name.ply.gg:12345")
        return HEAD + 'printf "%%s" %s > "$R/.axion_addr" && echo AXMC_OK\n' % q(v)

def parse(out):
    """-> (ok, text-after-AXMC_OK or error message)"""
    lines = out.splitlines()
    for l in lines:
        if l.startswith("AXMC_ERR "): return False, l[9:][:300]
    for i, l in enumerate(lines):
        if l.strip() == "AXMC_OK": return True, "\n".join(lines[i + 1:])
    return False, (out.strip()[-200:] or "No answer from the VPS")
