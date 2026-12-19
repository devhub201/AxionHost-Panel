#!/usr/bin/env python3
"""axlxc - the AxionHost "LXC" engine.

The panel worker talks to LXD with a small, fixed set of `lxc ...` commands. This adapter understands exactly that set and
runs it on plain LXC (lxc-create / lxc-start / lxc-attach ...), so VPS can run on machines where LXD cannot be installed
(for example a VPS that is itself a container).

  lxc info | list --format json | query /1.0/instances/NAME/state
  lxc init IMAGE NAME [-s POOL]      lxc delete NAME[/SNAP] [--force]
  lxc start|stop|restart NAME        lxc exec NAME [--env K=V] -- CMD...
  lxc snapshot NAME SNAP             lxc restore NAME SNAP
  lxc config set NAME KEY VALUE      lxc config device set|override NAME root size=NGB
  lxc config device add NAME DEV proxy listen=proto:addr:port connect=proto:127.0.0.1:port
  lxc config device remove NAME DEV
  axlxc proxies-sync                 (run every minute by a systemd timer; keeps port proxies in step with the containers)

RAM and CPU limits use cgroups. Disk size is recorded but NOT enforced on a plain directory store.
Port forwards (the SSH port and extra ports) are small socat processes that point at the container's IP.
"""
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

LXC_PATH = os.environ.get("AXLXC_LXCPATH", "/var/lib/lxc")
STATE_DIR = os.environ.get("AXLXC_STATE", "/var/lib/axlxc")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
SNAP_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,40}$")
IMG_RE = re.compile(r"^(?:[a-z0-9-]+:)?([a-z0-9]+)/([A-Za-z0-9._-]+)(?:/[a-z0-9]+)?$")
LISTEN_RE = re.compile(r"^(tcp|udp):(\[[0-9a-fA-F:]+\]|[0-9.]+):(\d{1,5})$")
CONNECT_RE = re.compile(r"^(tcp|udp):127\.0\.0\.1:(\d{1,5})$")
DEV_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,30}$")
BEGIN, END = "# axlxc begin", "# axlxc end"
UBUNTU = {"16.04": "xenial", "18.04": "bionic", "20.04": "focal", "22.04": "jammy", "24.04": "noble", "24.10": "oracular", "25.04": "plucky"}
DEBIAN = {"10": "buster", "11": "bullseye", "12": "bookworm", "13": "trixie"}
ARCH = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}


class Fail(Exception):
    pass


def run(args, input=None, timeout=300, check=False):
    try:
        p = subprocess.run(args, input=input, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise Fail("%s is not installed (apt install lxc)" % args[0])
    except subprocess.TimeoutExpired:
        raise Fail("%s timed out" % args[0])
    if check and p.returncode != 0:
        raise Fail((p.stderr or p.stdout or "%s failed" % args[0]).strip()[-300:])
    return p


def name_of(t):
    """Targets arrive as NAME or REMOTE:NAME. Only local names are supported."""
    if ":" in t:
        raise Fail("remote LXC nodes are not supported by the LXC engine")
    if not NAME_RE.match(t):
        raise Fail("bad container name")
    return t


def cfg_path(n):
    return os.path.join(LXC_PATH, n, "config")


def exists(n):
    return os.path.isfile(cfg_path(n))


def state_path(n):
    return os.path.join(STATE_DIR, n + ".json")


def load_state(n):
    try:
        with open(state_path(n)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"proxies": {}, "limits": {}, "disk_gb": 0}


def save_state(n, st):
    os.makedirs(os.path.join(STATE_DIR, "pids"), exist_ok=True)
    tmp = state_path(n) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, state_path(n))


def status(n):
    p = run(["lxc-info", "-n", n, "-sH"], timeout=20)
    return p.stdout.strip().upper() if p.returncode == 0 else ""


def container_ip(n):
    p = run(["lxc-info", "-n", n, "-iH"], timeout=20)
    for l in p.stdout.split():
        if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", l) and not l.startswith("127."):
            return l
    return ""


NESTING_CONF = "/usr/share/lxc/config/nesting.conf"
NESTING_FALLBACK = "/etc/axion/nesting.conf"          # used when the distro's lxc package ships no nesting.conf
NESTING_TEXT = "lxc.apparmor.profile = unconfined\nlxc.apparmor.allow_nesting = 1\nlxc.mount.auto = proc:rw sys:rw cgroup:rw\nlxc.cap.drop =\n"

def nesting_conf():
    """Path of an lxc include that allows containers inside this container; created if the distro has none (was silently skipped before)."""
    if os.path.exists(NESTING_CONF): return NESTING_CONF
    if not os.path.exists(NESTING_FALLBACK):
        os.makedirs(os.path.dirname(NESTING_FALLBACK), exist_ok=True)
        with open(NESTING_FALLBACK, "w") as f: f.write(NESTING_TEXT)
    return NESTING_FALLBACK
CHAR_DEVS = {"/dev/kvm": "10:232", "/dev/net/tun": "10:200", "/dev/vhost-net": "10:238"}   # the only devices a VPS may be given


def cpu_max(lim):
    """cgroup2 cpu.max: N cores x the allowed share (free-panel VPS run at a medium share until boosted)."""
    return "%d 100000" % max(10000, int(int(lim["cpu"]) * min(100, int(lim.get("cpu_pct") or 100)) * 1000))

def inside_has(n, dev):
    return run(["lxc-attach", "-n", n, "--", "test", "-c", dev], timeout=15).returncode == 0

def live_device(n, dev):
    """Hand a device to a RUNNING container now (the config block only applies on the next start). Returns True when it is there afterwards."""
    if status(n) != "RUNNING": return False
    if inside_has(n, dev): return True
    if dev in CHAR_DEVS and os.path.exists(dev):
        run(["lxc-cgroup", "-n", n, "devices.allow", "c %s rwm" % CHAR_DEVS[dev]], timeout=10)
        if shutil.which("lxc-device"): run(["lxc-device", "-n", n, "add", dev], timeout=20)
    return inside_has(n, dev)

def cmd_nested(a):
    """axlxc nested NAME -> JSON facts about KVM / nesting for that container (what the panel shows and self-heals)."""
    n = name_of(a[0]); st = load_state(n); want = st.get("chardevs", [])
    out = {"host_kvm": os.path.exists("/dev/kvm"), "wants_kvm": "/dev/kvm" in want, "nesting": bool(st.get("nesting")), "running": status(n) == "RUNNING"}
    if out["running"]:
        out["kvm_inside"] = inside_has(n, "/dev/kvm")
        if out["host_kvm"] and out["wants_kvm"] and not out["kvm_inside"]: out["kvm_inside"] = live_device(n, "/dev/kvm")
    print(json.dumps(out))

def live_limits(n, st):
    """Apply changed limits to a RUNNING container right now (the config block only takes effect on the next start). Best effort."""
    lim = st.get("limits", {})
    if run(["lxc-info", "-n", n, "-s"], timeout=10).stdout.find("RUNNING") < 0: return
    for key, val in (("memory.max", lim.get("memory")), ("cpu.max", cpu_max(lim) if lim.get("cpu") else None), ("cpu.weight", lim.get("cpu_weight")), ("io.weight", ("default %d" % lim["io_weight"]) if lim.get("io_weight") else None)):
        if val: run(["lxc-cgroup", "-n", n, key, str(val)], timeout=10)

# ---------------------------------------------------------------- config file block
def write_block(n, st):
    path = cfg_path(n)
    with open(path) as f:
        text = f.read()
    text = re.sub(r"\n?%s.*?%s\n?" % (re.escape(BEGIN), re.escape(END)), "\n", text, flags=re.S)
    lines = [BEGIN, "lxc.start.auto = 1"]
    lim = st.get("limits", {})
    if lim.get("memory"):
        lines += ["lxc.cgroup2.memory.max = %d" % lim["memory"], "lxc.cgroup2.memory.swap.max = 0"]
    if lim.get("cpu"):
        lines += ["lxc.cgroup2.cpu.max = %s" % cpu_max(lim)]
    if lim.get("cpu_weight"): lines.append("lxc.cgroup2.cpu.weight = %d" % lim["cpu_weight"])
    if lim.get("io_weight"): lines.append("lxc.cgroup2.io.weight = default %d" % lim["io_weight"])
    if st.get("nesting"):
        lines.append("lxc.include = " + nesting_conf())                                # containers (and docker) inside this container
    for dev in st.get("chardevs", []):
        if dev in CHAR_DEVS:
            lines += ["lxc.cgroup2.devices.allow = c %s rwm" % CHAR_DEVS[dev], "lxc.mount.entry = %s %s none bind,create=file 0 0" % (dev, dev[1:])]
    lines.append(END)
    with open(path, "w") as f:
        f.write(text.rstrip("\n") + "\n" + "\n".join(lines) + "\n")


def strip_limits(n):
    path = cfg_path(n)
    with open(path) as f:
        text = f.read()
    text = re.sub(r"^lxc\.cgroup2\.(memory|cpu|io)\.[a-z.]+ = .*\n", "", text, flags=re.M)
    with open(path, "w") as f:
        f.write(text)


# ---------------------------------------------------------------- port proxies (socat)
def pid_file(n, dev):
    return os.path.join(STATE_DIR, "pids", "%s.%s.json" % (n, dev))


def kill_proxy(n, dev):
    pf = pid_file(n, dev)
    try:
        with open(pf) as f:
            rec = json.load(f)
        os.kill(int(rec["pid"]), signal.SIGTERM)
    except (OSError, ValueError, KeyError):
        pass
    try:
        os.remove(pf)
    except OSError:
        pass


def proxy_alive(n, dev, ip):
    try:
        with open(pid_file(n, dev)) as f:
            rec = json.load(f)
        os.kill(int(rec["pid"]), 0)
        with open("/proc/%d/cmdline" % int(rec["pid"]), "rb") as f:
            cmd = f.read()
        return rec.get("ip") == ip and b"socat" in cmd
    except (OSError, ValueError, KeyError):
        return False


def socat_args(px, ip):
    proto, addr, lport, cport = px["proto"], px["addr"], int(px["lport"]), int(px["cport"])
    up = proto.upper()
    if addr.startswith("["):
        listen = "%s6-LISTEN:%d,fork,reuseaddr" % (up, lport) + (",ipv6only=0" if addr in ("[::]", "[::0]") else ",bind=%s" % addr)
    else:
        listen = "%s-LISTEN:%d,fork,reuseaddr" % (up, lport) + ("" if addr == "0.0.0.0" else ",bind=%s" % addr)
    return ["socat", listen, "%s:%s:%d" % (up, ip, cport)]


def start_proxy(n, dev, px, ip):
    kill_proxy(n, dev)
    if not shutil.which("socat"):
        raise Fail("socat is not installed (apt install socat)")
    os.makedirs(os.path.join(STATE_DIR, "pids"), exist_ok=True)
    p = subprocess.Popen(socat_args(px, ip), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    time.sleep(0.3)
    if p.poll() is not None:
        raise Fail("port %s is already in use or socat failed" % px["lport"])
    with open(pid_file(n, dev), "w") as f:
        json.dump({"pid": p.pid, "ip": ip}, f)


def sync_proxies(only=None):
    """Make the running socat processes match the saved devices and the containers' current IPs."""
    if not os.path.isdir(STATE_DIR):
        return
    for fn in sorted(os.listdir(STATE_DIR)):
        if not fn.endswith(".json"):
            continue
        n = fn[:-5]
        if only and n != only or not NAME_RE.match(n):
            continue
        st = load_state(n)
        up = exists(n) and status(n) == "RUNNING"
        ip = container_ip(n) if up else ""
        for dev, px in st.get("proxies", {}).items():
            if not ip:
                kill_proxy(n, dev)
            elif not proxy_alive(n, dev, ip):
                try:
                    start_proxy(n, dev, px, ip)
                except Fail as e:
                    sys.stderr.write("%s/%s: %s\n" % (n, dev, e))


def wait_ip(n, seconds=40):
    for _ in range(seconds):
        ip = container_ip(n)
        if ip:
            return ip
        time.sleep(1)
    return ""


# ---------------------------------------------------------------- commands
def image_args(image):
    m = IMG_RE.match(image or "")
    if not m:
        raise Fail("unsupported image '%s' (use names like ubuntu/22.04 or debian/12)" % image)
    dist, rel = m.group(1), m.group(2)
    if dist == "ubuntu":
        rel = UBUNTU.get(rel, rel)
    elif dist == "debian":
        rel = DEBIAN.get(rel, rel)
    arch = ARCH.get(os.uname().machine)
    if not arch:
        raise Fail("unsupported CPU architecture %s" % os.uname().machine)
    return ["-d", dist, "-r", rel, "-a", arch]


def cmd_init(a):
    pos, i = [], 0
    while i < len(a):
        if a[i] == "-s":
            i += 2
            continue
        if a[i] == "--vm":
            raise Fail("virtual machines are not available on the LXC engine")
        pos.append(a[i]); i += 1
    if len(pos) != 2:
        raise Fail("usage: init IMAGE NAME")
    n = name_of(pos[1])
    if exists(n):
        raise Fail("container %s already exists" % n)
    extra = image_args(pos[0])
    base = ["lxc-create", "-n", n, "-t", "download", "--", *extra]
    p = run(base, timeout=1500)
    if p.returncode != 0 and re.search(r"gpg|key|signature|verif", p.stderr, re.I):
        p = run(base + ["--no-validate"], timeout=1500)
    if p.returncode != 0:
        run(["lxc-destroy", "-n", n, "-f"], timeout=60)
        raise Fail("lxc-create failed: " + (p.stderr or p.stdout).strip()[-250:])
    save_state(n, {"proxies": {}, "limits": {}, "disk_gb": 0})
    write_block(n, load_state(n))


def parse_size(v):
    m = re.match(r"^(\d+)(MB|GB)$", v or "")
    if not m:
        raise Fail("bad size")
    return int(m.group(1)) * (1024 ** 2 if m.group(2) == "MB" else 1024 ** 3)


def cmd_config(a):
    if len(a) >= 4 and a[0] == "set":
        n, key, val = name_of(a[1]), a[2], a[3]
        st = load_state(n)
        if key == "limits.memory":
            st["limits"]["memory"] = parse_size(val)
        elif key == "limits.cpu":
            st["limits"]["cpu"] = max(1, int(val))
        elif key == "security.nesting":
            st["nesting"] = str(val).lower() in ("true", "1", "yes"); save_state(n, st); write_block(n, st); return
        elif key == "limits.cpu.allowance":
            st["limits"]["cpu_pct"] = max(5, min(100, int(str(val).rstrip("%"))))
        elif key == "limits.cpu.priority":
            st["limits"]["cpu_weight"] = max(1, min(10000, int(val) * 20 + 1)) if int(val) else 100       # 0..10 -> cgroup cpu.weight
        elif key == "limits.disk.priority":
            st["limits"]["io_weight"] = max(1, min(10000, int(val) * 100)) if int(val) else 100
        elif key.startswith("security.") or key == "limits.memory.swap":
            return                                                                      # accepted, nothing to do on plain LXC (swap is already off)
        else:
            raise Fail("unsupported setting %s" % key)
        save_state(n, st); write_block(n, st); live_limits(n, st); return
    if a and a[0] == "device" and len(a) >= 3:
        verb, n = a[1], name_of(a[2])
        st = load_state(n)
        if verb in ("set", "override") and len(a) >= 5 and a[3] == "root":
            m = re.match(r"^size=(\d+)GB$", a[4])
            if not m:
                raise Fail("bad root size")
            st["disk_gb"] = int(m.group(1)); save_state(n, st); return
        if verb == "add" and len(a) >= 7 and a[4] == "unix-char":
            props = dict(x.split("=", 1) for x in a[5:] if "=" in x)
            src = props.get("source", "")
            if src not in CHAR_DEVS or props.get("path") != src:
                raise Fail("device not allowed")
            st.setdefault("chardevs", [])
            if src not in st["chardevs"]: st["chardevs"].append(src)
            save_state(n, st); write_block(n, st); live_device(n, src); return
        if verb == "add" and len(a) >= 7 and a[4] == "proxy":
            dev = a[3]
            if not DEV_RE.match(dev):
                raise Fail("bad device name")
            props = dict(x.split("=", 1) for x in a[5:] if "=" in x)
            lm, cm = LISTEN_RE.match(props.get("listen", "")), CONNECT_RE.match(props.get("connect", ""))
            if not lm or not cm or lm.group(1) != cm.group(1):
                raise Fail("bad proxy listen/connect")
            if not 1 <= int(lm.group(3)) <= 65535 or not 1 <= int(cm.group(2)) <= 65535:
                raise Fail("bad port")
            st["proxies"][dev] = dict(proto=lm.group(1), addr=lm.group(2), lport=int(lm.group(3)), cport=int(cm.group(2)))
            save_state(n, st)
            if exists(n) and status(n) == "RUNNING":
                ip = container_ip(n)
                if ip:
                    start_proxy(n, dev, st["proxies"][dev], ip)
            return
        if verb == "remove" and len(a) >= 4:
            dev = a[3]
            kill_proxy(n, dev)
            if dev in st["proxies"]:
                del st["proxies"][dev]; save_state(n, st)
                return
            raise Fail("no such device")
    raise Fail("unsupported config command")


def cmd_start(n):
    if not exists(n):
        raise Fail("container not found")
    if status(n) == "RUNNING":
        sync_proxies(n); return
    p = run(["lxc-start", "-n", n, "-d"], timeout=120)
    if p.returncode != 0 and re.search(r"cgroup|memory|cpu", p.stderr, re.I):
        strip_limits(n)                                                                 # nested hosts often cannot delegate cgroup limits
        sys.stderr.write("warning: cgroup limits are not available here, %s started without them\n" % n)
        p = run(["lxc-start", "-n", n, "-d"], timeout=120)
    if p.returncode != 0:
        log = run(["tail", "-n", "8", os.path.join("/var/log/lxc", n + ".log")], timeout=10).stdout if os.path.exists("/var/log/lxc") else ""
        raise Fail("lxc-start failed: " + (p.stderr.strip() or log.strip() or "see lxc-start -n %s -F" % n)[-280:])
    run(["lxc-wait", "-n", n, "-s", "RUNNING", "-t", "30"], timeout=40)
    wait_ip(n); sync_proxies(n)


def cmd_stop(n, force=False):
    if not exists(n):
        raise Fail("container not found")
    if status(n) != "STOPPED":
        run(["lxc-stop", "-n", n, "-t", "5" if force else "20"] + (["-k"] if force else []), timeout=60)
        if status(n) not in ("STOPPED", ""):
            run(["lxc-stop", "-n", n, "-k"], timeout=60)
    sync_proxies(n)


def cmd_delete(a):
    force = "--force" in a or "-f" in a
    pos = [x for x in a if not x.startswith("-")]
    if not pos:
        raise Fail("usage: delete NAME")
    if "/" in pos[0]:
        n, snap = pos[0].split("/", 1)
        n = name_of(n)
        if not SNAP_RE.match(snap):
            raise Fail("bad snapshot name")
        run(["lxc-snapshot", "-n", n, "-d", snap], timeout=120, check=True); return
    n = name_of(pos[0])
    if not exists(n):
        if force: return
        raise Fail("container not found")
    for dev in list(load_state(n).get("proxies", {})):
        kill_proxy(n, dev)
    if status(n) not in ("STOPPED", ""):
        if not force:
            raise Fail("container is running (use --force)")
        run(["lxc-stop", "-n", n, "-k"], timeout=60)
    run(["lxc-destroy", "-n", n, "-s", "-f"], timeout=300, check=True)
    for p in (state_path(n),):
        try:
            os.remove(p)
        except OSError:
            pass


def cmd_exec(a):
    if "--" not in a:
        raise Fail("usage: exec NAME [--env K=V] -- CMD")
    i = a.index("--")
    head, cmd = a[:i], a[i + 1:]
    if not head or not cmd:
        raise Fail("usage: exec NAME [--env K=V] -- CMD")
    n = name_of(head[0])
    env = []
    k = 1
    while k < len(head):
        if head[k] == "--env" and k + 1 < len(head) and re.match(r"^[A-Z_][A-Z0-9_]*=[ -~]{0,100}$", head[k + 1]):
            env += ["-v", head[k + 1]]; k += 2
        else:
            raise Fail("unsupported exec option")
    args = ["lxc-attach", "-n", n, "--clear-env", "-v", "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", *env, "--", *cmd]
    os.execvp(args[0], args)


def cmd_snapshot(a):
    n, snap = name_of(a[0]), a[1]
    if not SNAP_RE.match(snap):
        raise Fail("bad snapshot name")
    was = status(n) == "RUNNING"
    if was:
        cmd_stop(n)
    try:
        run(["lxc-snapshot", "-n", n, "-N", snap], timeout=1700, check=True)
    finally:
        if was:
            cmd_start(n)


def cmd_restore(a):
    n, snap = name_of(a[0]), a[1]
    if not SNAP_RE.match(snap):
        raise Fail("bad snapshot name")
    if status(n) == "RUNNING":
        cmd_stop(n)
    run(["lxc-snapshot", "-n", n, "-r", snap], timeout=900, check=True)
    st = load_state(n); write_block(n, st)


def names():
    try:
        return sorted(d for d in os.listdir(LXC_PATH) if NAME_RE.match(d) and exists(d))
    except OSError:
        return []


def cmd_list():
    out = []
    for n in names():
        s = status(n)
        out.append({"name": n, "status": "Running" if s == "RUNNING" else "Stopped", "type": "container"})
    print(json.dumps(out))


def cg_read(n, key):
    p = run(["lxc-cgroup", "-n", n, key], timeout=10)
    return p.stdout.strip() if p.returncode == 0 else ""


def disk_usage(n):
    p = run(["du", "-sb", "--one-file-system", os.path.join(LXC_PATH, n, "rootfs")], timeout=120)
    try:
        return int(p.stdout.split()[0])
    except (ValueError, IndexError):
        return 0


def cmd_query(path):
    m = re.match(r"^/1\.0/instances/([a-z0-9-]+)/state$", path)
    if not m:
        raise Fail("unsupported query")
    n = name_of(m.group(1))
    if not exists(n):
        raise Fail("container not found")
    s = status(n)
    mem = cg_read(n, "memory.current") or cg_read(n, "memory.usage_in_bytes")
    cpu_ns = 0
    for l in cg_read(n, "cpu.stat").splitlines():                    # cgroup v2: usage_usec; v1: cpuacct.usage (ns)
        if l.startswith("usage_usec "):
            try: cpu_ns = int(l.split()[1]) * 1000
            except ValueError: pass
    if not cpu_ns:
        v = cg_read(n, "cpuacct.usage"); cpu_ns = int(v) if v.isdigit() else 0
    print(json.dumps({"status": "Running" if s == "RUNNING" else "Stopped",
                      "memory": {"usage": int(mem) if mem.isdigit() else 0}, "cpu": {"usage": cpu_ns},
                      "disk": {"root": {"usage": disk_usage(n)}}, "processes": 0}))


def cmd_info():
    if not shutil.which("lxc-create") or not shutil.which("lxc-attach"):
        raise Fail("LXC tools are not installed (apt install lxc)")
    p = run(["lxc-ls", "-1"], timeout=20)
    if p.returncode != 0:
        raise Fail("lxc-ls failed: " + (p.stderr or "").strip()[-120:])
    print("axlxc: plain LXC engine ok")


def main(argv):
    if not argv:
        raise Fail("usage: axlxc COMMAND ...")
    c, a = argv[0], argv[1:]
    if c == "info":
        cmd_info()
    elif c == "init":
        cmd_init(a)
    elif c == "config":
        cmd_config(a)
    elif c == "start":
        cmd_start(name_of(a[0]))
    elif c == "stop":
        cmd_stop(name_of(a[0]))
    elif c == "restart":
        n = name_of(a[0]); cmd_stop(n); cmd_start(n)
    elif c == "delete":
        cmd_delete(a)
    elif c == "exec":
        cmd_exec(a)
    elif c == "snapshot":
        cmd_snapshot(a)
    elif c == "restore":
        cmd_restore(a)
    elif c == "list":
        cmd_list()
    elif c == "query":
        cmd_query(a[0])
    elif c == "nested":
        cmd_nested(a)
    elif c == "proxies-sync":
        sync_proxies()
    else:
        raise Fail("unsupported command: %s" % c)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Fail as e:
        sys.stderr.write("Error: %s\n" % e)
        sys.exit(1)
    except IndexError:
        sys.stderr.write("Error: missing argument\n")
        sys.exit(2)
