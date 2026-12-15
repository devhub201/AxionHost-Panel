"""axlxc (plain LXC engine adapter) against fake lxc-* tools. Run: python3 tests/test_lxc.py"""
import json, os, socket, stat, subprocess, sys, tempfile, time, threading
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
AX = os.path.join(ROOT, "axlxc.py")
P = F = 0
def ck(n, c, x=""):
    global P, F
    if c: P += 1
    else: F += 1; print("FAIL", n, x)

d = tempfile.mkdtemp(); bin_ = os.path.join(d, "bin"); lxcp = os.path.join(d, "lxc"); st = os.path.join(d, "state"); fake = os.path.join(d, "fake")
for x in (bin_, lxcp, st, fake): os.makedirs(x)
def tool(name, body):
    p = os.path.join(bin_, name); open(p, "w").write("#!/bin/sh\n" + body + "\n"); os.chmod(p, 0o755)
LOG = os.path.join(d, "calls.log")
log = 'echo "%s $*" >> ' + LOG
tool("lxc-create", log % "create" + '\nn=""; while [ $# -gt 0 ]; do [ "$1" = -n ] && n=$2; shift; done\n'
     'case "$FAIL_CREATE" in 1) echo "boom" >&2; exit 1;; esac\nmkdir -p ' + lxcp + '/$n/rootfs; echo "lxc.uts.name = $n" > ' + lxcp + '/$n/config; echo STOPPED > ' + fake + '/$n.st; echo 10.0.3.7 > ' + fake + '/$n.ip')
tool("lxc-info", 'n=""; mode=""; while [ $# -gt 0 ]; do case "$1" in -n) n=$2; shift;; -sH) mode=s;; -iH) mode=i;; esac; shift; done\n'
     '[ -f ' + fake + '/$n.st ] || exit 1\nif [ $mode = s ]; then cat ' + fake + '/$n.st; else [ "$(cat ' + fake + '/$n.st)" = RUNNING ] && cat ' + fake + '/$n.ip; fi')
tool("lxc-start", log % "start" + '\nn=""; while [ $# -gt 0 ]; do [ "$1" = -n ] && n=$2; shift; done\nif grep -q "cgroup2.memory.max" ' + lxcp + '/$n/config && [ -n "$NOCG" ]; then echo "cgroup memory delegation failed" >&2; exit 1; fi\necho RUNNING > ' + fake + '/$n.st')
tool("lxc-wait", "exit 0")
tool("lxc-stop", log % "stop" + '\nn=""; while [ $# -gt 0 ]; do [ "$1" = -n ] && n=$2; shift; done\necho STOPPED > ' + fake + '/$n.st')
tool("lxc-destroy", log % "destroy" + '\nn=""; while [ $# -gt 0 ]; do [ "$1" = -n ] && n=$2; shift; done\nrm -rf ' + lxcp + '/$n ' + fake + '/$n.*')
tool("lxc-snapshot", log % "snapshot")
tool("lxc-ls", "ls " + lxcp)
tool("lxc-cgroup", 'echo 52428800')
tool("lxc-attach", 'while [ "$1" != "--" ]; do shift; done; shift; exec "$@"')
env = dict(os.environ, PATH=bin_ + ":" + os.environ["PATH"], AXLXC_LXCPATH=lxcp, AXLXC_STATE=st)
def ax(*a, input=None, **e):
    p = subprocess.run([sys.executable, AX, *a], input=input, capture_output=True, text=True, env=dict(env, **e), timeout=60)
    return p.returncode, (p.stdout + p.stderr).strip()

rc, o = ax("info"); ck("info ok", rc == 0, o)
rc, o = ax("init", "images:ubuntu/22.04", "vps1", "-s", "default"); ck("init", rc == 0 and os.path.isfile(lxcp + "/vps1/config"), o)
cl = open(LOG).read(); ck("ubuntu 22.04 -> jammy", "-d ubuntu -r jammy" in cl, cl)
rc, o = ax("init", "images:debian/12", "vps2"); ck("debian 12 -> bookworm", "-d debian -r bookworm" in open(LOG).read(), o)
rc, o = ax("init", "images:ubuntu/22.04", "vps1"); ck("duplicate refused", rc != 0 and "exists" in o, o)
rc, o = ax("init", "images:ubuntu/22.04", "bad;name"); ck("bad name refused", rc != 0, o)
rc, o = ax("init", "images:ubuntu/22.04", "vm1", "--vm"); ck("vm refused", rc != 0 and "virtual" in o, o)
rc, o = ax("init", "evil image", "vps9"); ck("bad image refused", rc != 0, o)
rc, o = ax("init", "images:ubuntu/22.04", "vps3", FAIL_CREATE="1"); ck("create failure surfaces and cleans", rc != 0 and "boom" in o and not os.path.exists(lxcp + "/vps3"), o)
rc, o = ax("config", "set", "vps1", "limits.memory", "2048MB"); ck("memory limit", rc == 0, o)
rc, o = ax("config", "set", "vps1", "limits.cpu", "2"); ck("cpu limit", rc == 0, o)
rc, o = ax("config", "device", "set", "vps1", "root", "size=20GB"); ck("root size", rc == 0, o)
rc, o = ax("config", "set", "vps1", "security.nesting", "true"); ck("security keys accepted", rc == 0, o)
rc, o = ax("config", "set", "vps1", "linux.kernel_modules", "x"); ck("unknown key refused", rc != 0, o)
cfg = open(lxcp + "/vps1/config").read()
ck("cgroup limits written", "lxc.cgroup2.memory.max = 2147483648" in cfg and "lxc.cgroup2.cpu.max = 200000 100000" in cfg and "lxc.start.auto = 1" in cfg, cfg)
ck("block not duplicated", cfg.count("# axlxc begin") == 1, cfg)
rc, o = ax("start", "vps1"); ck("start", rc == 0 and open(fake + "/vps1.st").read().strip() == "RUNNING", o)
rc, o = ax("list", "--format", "json"); ck("list json", rc == 0 and {c["name"]: c["status"] for c in json.loads(o)} == {"vps1": "Running", "vps2": "Stopped"}, o)
rc, o = ax("query", "/1.0/instances/vps1/state"); j = json.loads(o); ck("state json", j["status"] == "Running" and j["memory"]["usage"] == 52428800 and "root" in j["disk"], o)
rc, o = ax("exec", "vps1", "--", "sh", "-s", input="echo hi-$((1+1))\n"); ck("exec passes stdin + exit", rc == 0 and o == "hi-2", o)
rc, o = ax("exec", "vps1", "--", "sh", "-c", "exit 3"); ck("exec exit code", rc == 3, o)
rc, o = ax("exec", "vps1", "--env", "TERM=xterm-256color", "--", "sh", "-c", "echo ok"); ck("exec --env accepted", rc == 0 and o == "ok", o)
rc, o = ax("exec", "vps1", "--env", "X;rm=1", "--", "true"); ck("bad env refused", rc != 0, o)
rc, o = ax("exec", "a:vps1", "--", "true"); ck("remote refused", rc != 0, o)

# port proxy: a real TCP echo server in the "container", socat forwards a host port to it
srv = socket.socket(); srv.bind(("0.0.0.0", 0)); srv.listen(5); cport = srv.getsockname()[1]
def echo():
    while True:
        try: c, _ = srv.accept()
        except OSError: return
        c.sendall(b"pong:" + c.recv(10)); c.close()
threading.Thread(target=echo, daemon=True).start()
HOSTIP = subprocess.run(["hostname", "-I"], capture_output=True, text=True).stdout.split()[0]
open(fake + "/vps1.ip", "w").write(HOSTIP + "\n")
s0 = socket.socket(); s0.bind(("127.0.0.1", 0)); lport = s0.getsockname()[1]; s0.close()
rc, o = ax("config", "device", "add", "vps1", "ssh", "proxy", "listen=tcp:127.0.0.1:%d" % lport, "connect=tcp:127.0.0.1:%d" % cport); ck("proxy add", rc == 0, o)
def talk():
    for _ in range(20):
        try:
            c = socket.create_connection(("127.0.0.1", lport), timeout=2); c.sendall(b"ping"); r = c.recv(20); c.close(); return r
        except OSError: time.sleep(0.2)
ck("traffic flows through the proxy", talk() == b"pong:ping")
rc, o = ax("config", "device", "add", "vps1", "pf9", "proxy", "listen=tcp:0.0.0.0:80", "connect=udp:127.0.0.1:80"); ck("proto mismatch refused", rc != 0, o)
rc, o = ax("config", "device", "add", "vps1", "pf9", "proxy", "listen=tcp:0.0.0.0:99999", "connect=tcp:127.0.0.1:80"); ck("bad port refused", rc != 0, o)
rc, o = ax("stop", "vps1"); time.sleep(0.4)
def refused():
    try: socket.create_connection(("127.0.0.1", lport), timeout=1).close(); return False
    except OSError: return True
ck("stop closes the proxy", rc == 0 and refused(), o)
rc, o = ax("start", "vps1"); ck("start brings proxy back", rc == 0 and talk() == b"pong:ping", o)
rc, o = ax("stop", "vps1"); rc2, o2 = ax("proxies-sync"); ck("sync keeps stopped container closed", rc2 == 0 and refused(), o2)
rc, o = ax("start", "vps1", NOCG="1"); cfg = open(lxcp + "/vps1/config").read()
ck("start retries without cgroup limits", rc == 0 and "cgroup2.memory.max" not in cfg and "warning" in o, o + cfg)
rc, o = ax("config", "device", "remove", "vps1", "ssh"); ck("proxy remove", rc == 0 and refused(), o)
rc, o = ax("snapshot", "vps1", "axs5"); ck("snapshot stops, snapshots, restarts", rc == 0 and "snapshot -n vps1 -N axs5" in open(LOG).read() and open(fake + "/vps1.st").read().strip() == "RUNNING", o)
rc, o = ax("restore", "vps1", "axs5"); ck("restore", rc == 0 and "-r axs5" in open(LOG).read(), o)
rc, o = ax("delete", "vps1/axs5"); ck("snapshot delete", rc == 0 and "-d axs5" in open(LOG).read(), o)
ax("start", "vps1")
rc, o = ax("delete", "vps1"); ck("delete running without --force refused", rc != 0, o)
rc, o = ax("delete", "vps1", "--force"); ck("force delete", rc == 0 and not os.path.exists(lxcp + "/vps1") and not os.path.exists(st + "/vps1.json"), o)
rc, o = ax("delete", "ghost", "--force"); ck("force delete of missing is fine", rc == 0, o)
rc, o = ax("bogus"); ck("unknown command refused", rc != 0, o)

# worker integration: the same lxc calls the LXD path makes must all be understood by the adapter
sys.path.insert(0, ROOT)
import core, worker, nodes
ck("health script targets the adapter", "test -x /usr/local/bin/axlxc && /usr/local/bin/axlxc info" in nodes.health_script("/usr/local/bin/axlxc") and nodes.health_script(None) == nodes.HEALTH_SCRIPT)
ck("health script rejects odd paths", nodes.health_script("x; rm -rf /") == nodes.HEALTH_SCRIPT)
d2 = tempfile.mkdtemp(); cfg = core.load_config(os.path.join(d2, "n.json")); cfg.update(db_path=os.path.join(d2, "p.db"), backend="lxc", lxc_bin=AX)
seen = []
def runner(args, input=None, timeout=0):
    seen.append(args)
    p = subprocess.run([sys.executable, *args] if args[0] == AX else args, input=input, capture_output=True, text=True, env=env, timeout=60)
    return p.returncode, (p.stdout + p.stderr).strip()
w = worker.Worker(cfg, run=runner)
w.cur_node = None
ck("worker uses lxc_bin", w.lxc("info", check=False)[0] == 0 and seen[-1][0] == AX, seen[-1:])
w.lxc("init", "images:ubuntu/22.04", "axp-1-abc", "-s", "default"); w.lxc("config", "set", "axp-1-abc", "limits.memory", "1024MB")
rc, _ = w.lxc("config", "device", "set", "axp-1-abc", "root", "size=5GB", check=False); ck("worker root size call understood", rc == 0)
w.lxc("config", "device", "add", "axp-1-abc", "ssh", "proxy", "listen=tcp:0.0.0.0:%d" % lport, "connect=tcp:127.0.0.1:22")
w.lxc("start", "axp-1-abc"); rc, out = w.lxc("exec", "axp-1-abc", "--", "sh", "-c", "echo up", check=False); ck("worker exec works", rc == 0 and out == "up", out)
w.lxc("delete", "axp-1-abc", "--force"); ck("worker delete works", not os.path.exists(lxcp + "/axp-1-abc"))
print("LXC engine tests: %d passed, %d failed" % (P, F)); sys.exit(1 if F else 0)
