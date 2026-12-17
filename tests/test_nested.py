import os as _os; _os.environ.setdefault("AXION_PAID_MODE", "0")
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import core, app as appmod, worker
P = F = 0
def ck(n, c, x=""):
    global P, F
    if c: P += 1
    else: F += 1; print("FAIL", n, x)
def make(backend):
    d = tempfile.mkdtemp(); cfg = core.load_config(os.path.join(d, "n.json")); cfg.update(db_path=os.path.join(d, "p.db"), base_url="http://localhost", backend=backend)
    a = appmod.create_app(cfg); db = a.db; t = int(time.time())
    db.execute("INSERT INTO users(username,email,pw_hash,bolts,created_at) VALUES('u','u@x.com','x',100000,?)", (t,))
    uid = db.execute("SELECT id FROM users").fetchone()[0]
    sid = core.create_server_row(db, uid, db.execute("SELECT * FROM plans WHERE type!='vm' ORDER BY sort LIMIT 1").fetchone(), 1, "ubuntu-22", "ubuntu:22.04", "n1", core.gen_password(), 0, enc_key=cfg["secret_key"]) if False else None
    return cfg, db
# --- docker
for backend in ("docker", "lxd"):
    cfg, db = make(backend); calls = []; steps = []
    def fake(args, input=None, timeout=0):
        calls.append(args)
        if args[:2] == ["sh", "-c"] and "/dev/kvm" in args[2]: return 0, "/dev/kvm\n/dev/net/tun"
        if args[:3] == ["docker", "exec", "-i"] or len(args) > 1 and args[1] == "exec": return 0, ""
        return 0, ""
    w = worker.Worker(cfg, db=core.connect(cfg["db_path"]), run=fake, sleep=lambda x: None)
    db2 = w.db
    t = int(time.time()); db2.execute("INSERT INTO users(username,email,pw_hash,bolts,created_at) VALUES('v','v@x.com','x',0,?)", (t,)) if not db2.execute("SELECT 1 FROM users WHERE email='v@x.com'").fetchone() else None
    uid = db2.execute("SELECT id FROM users LIMIT 1").fetchone()[0]
    plan = db2.execute("SELECT * FROM plans WHERE type!='vm' ORDER BY sort LIMIT 1").fetchone()
    db2.execute("INSERT INTO servers(user_id,plan_key,plan_name,node_id,name,container,image_key,lxc_image,type,cpu,ram,disk,price,status,ssh_port,created_at,expires_at,root_pw_enc) VALUES(?,?,?,1,'n1','axp-1-a1b2c3','ubuntu-22','ubuntu:22.04','container',2,2,10,0,'provisioning',20001,?,?,?)",
                (uid, plan["key"], plan["name"], t, t + 86400, core.enc(cfg["secret_key"], "pw")))
    sid = db2.execute("SELECT id FROM servers").fetchone()[0]
    orig = w.stage
    def rec(s, n): steps.append(n); orig(s, n)
    w.stage = rec
    s = db2.execute("SELECT * FROM servers WHERE id=?", (sid,)).fetchone()
    try: w.provision(s, "ubuntu:22.04")
    except Exception as e: ck(backend + " provision ran", False, e)
    flat = [" ".join(map(str, c)) for c in calls]
    ck(backend + ": progress goes through all six steps in order", steps == [1, 2, 3, 4, 5, 6], steps)
    ck(backend + ": prov_step stored", db2.execute("SELECT prov_step FROM servers WHERE id=?", (sid,)).fetchone()[0] == 6)
    if backend == "docker":
        run = [c for c in calls if c[:2] == ["docker", "run"]][-1]; j = " ".join(run)
        ck("docker gets /dev/kvm and /dev/net/tun", "--device /dev/kvm:/dev/kvm" in j and "--device /dev/net/tun:/dev/net/tun" in j, j)
    else:
        ck("lxd: nesting on", any("security.nesting true" in f for f in flat))
        ck("lxd: swap off", any("limits.memory.swap false" in f for f in flat))
        ck("lxd: kvm + tun devices added", any("unix-char source=/dev/kvm path=/dev/kvm" in f for f in flat) and any("source=/dev/net/tun" in f for f in flat), flat)
        ck("lxd: ssh proxy before ssh setup", next(i for i, f in enumerate(flat) if "device add" in f and "proxy" in f) < next(i for i, f in enumerate(flat) if "chpasswd" in f))
    # setting off
    db2.execute("INSERT OR REPLACE INTO settings(k,v) VALUES('nested_virt','0')")
    ck(backend + ": nested_virt=0 gives no devices", w.nested_ok() == [])
# --- LXC adapter writes real config
import importlib.util
spec = importlib.util.spec_from_file_location("axlxc", os.path.join(os.path.dirname(__file__), "..", "axlxc.py")); ax = importlib.util.module_from_spec(spec); spec.loader.exec_module(ax)
td = tempfile.mkdtemp(); ax.STATE_DIR = td if hasattr(ax, "STATE_DIR") else None
st = {"limits": {"memory": 1 << 30, "cpu": 2}, "nesting": True, "chardevs": ["/dev/kvm", "/dev/net/tun"], "proxies": {}}
cp = os.path.join(td, "config"); open(cp, "w").write("lxc.uts.name = x\n"); ax.cfg_path = lambda n: cp
nc = os.path.join(td, "nesting.conf"); open(nc, "w").write("# nesting\n"); ax.NESTING_CONF = nc
ax.write_block("x", st); t = open(cp).read()
ck("lxc: nesting include", "lxc.include = " + nc in t)
ck("lxc: kvm device allowed + mounted", "lxc.cgroup2.devices.allow = c 10:232 rwm" in t and "lxc.mount.entry = /dev/kvm dev/kvm none bind,create=file 0 0" in t, t)
ck("lxc: tun device", "c 10:200 rwm" in t and "dev/net/tun" in t)
ck("lxc: only known devices", "10:238" not in t)
try: ax.cmd_config(["device", "add", "x", "evil", "unix-char", "source=/dev/sda", "path=/dev/sda"]); ck("lxc: arbitrary device refused", False)
except ax.Fail: ck("lxc: arbitrary device refused", True)
print("nested tests: %d passed, %d failed" % (P, F))
