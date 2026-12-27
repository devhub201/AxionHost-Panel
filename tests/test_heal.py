import os, sys, tempfile, re, subprocess, time
os.environ.pop("AXION_PAID_MODE", None)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import core, ops, app as appmod, worker
from core import now
P = F = 0
def ck(n, c, x=""):
    global P, F
    if c: P += 1
    else: F += 1; print("FAIL", n, x)
d = tempfile.mkdtemp(); cfg = core.load_config(os.path.join(d, "n.json")); cfg.update(db_path=os.path.join(d, "p.db"), base_url="http://localhost", backend="docker")
a = appmod.create_app(cfg, None); db = a.db
class C:
    def __init__(s): s.c = a.test_client(); s.csrf = ""
    def j(s, m, url, d=None):
        r = getattr(s.c, m)(url, json=d, headers={"X-CSRF-Token": s.csrf, "Origin": "http://localhost"}, base_url="http://localhost"); return r.status_code, (r.get_json(silent=True) or {})
    def refresh(s):
        r = s.c.get("/settings", base_url="http://localhost"); m = re.search(r'name="csrf" content="([^"]+)"', r.get_data(as_text=True)); s.csrf = m.group(1) if m else ""
ca, cu = C(), C()
ca.j("post", "/api/auth/register", dict(email="boss@x.com", password="longenough1", username="Boss")); db.execute("UPDATE users SET role='owner' WHERE email='boss@x.com'"); ca.refresh()
cu.j("post", "/api/auth/register", dict(email="cust@x.com", password="longenough1", username="Cust")); cu.refresh()
uid = db.execute("SELECT id FROM users WHERE email='cust@x.com'").fetchone()[0]
# ---- sshd drop-in fix (script really executed against a fake root) ----
def run_script(sc, root):
    sc = sc.replace("/etc/ssh", root + "/etc/ssh").replace("/root/.ssh", root + "/rootssh").replace("(sshd -t 2>/dev/null || /usr/sbin/sshd -t) ||", "true ||")
    return subprocess.run(["sh", "-c", sc], capture_output=True, text=True)
def fake_root():
    r = tempfile.mkdtemp(); os.makedirs(r + "/etc/ssh/sshd_config.d")
    open(r + "/etc/ssh/sshd_config.d/60-cloudimg-settings.conf", "w").write("PasswordAuthentication no\n")
    open(r + "/etc/ssh/sshd_config", "w").write("Include /etc/ssh/sshd_config.d/*.conf\nPermitRootLogin no\nPasswordAuthentication no\n"); return r
def effective(root):   # sshd semantics: first value of every option wins, drop-ins are included first
    vals = {}
    for f in sorted(os.listdir(root + "/etc/ssh/sshd_config.d")) + [None]:
        t = open(root + "/etc/ssh/" + ("sshd_config.d/" + f if f else "sshd_config")).read()
        for l in t.splitlines():
            l = l.strip()
            if l and not l.startswith("#") and not l.startswith("Include"):
                k, _, v = l.partition(" "); vals.setdefault(k, v)
    return vals
r = fake_root(); x = run_script(worker.SSH_SETUP, r); ck("SSH_SETUP runs", x.returncode == 0, x.stderr)
e = effective(r); ck("password+root login effective after SSH_SETUP", e.get("PasswordAuthentication") == "yes" and e.get("PermitRootLogin") == "yes", e)
db.execute("UPDATE servers SET id=id"); 
nid = db.execute("SELECT id FROM nodes LIMIT 1").fetchone()["id"]; plan = db.execute("SELECT * FROM plans WHERE enabled=1 ORDER BY sort LIMIT 1").fetchone(); img = db.execute("SELECT * FROM images WHERE enabled=1 ORDER BY sort LIMIT 1").fetchone()
st, j = ca.j("post", "/api/admin/vps", dict(user="cust@x.com", plan=plan["key"], node=nid, image=img["key"], name="v0", days=30)); sid = j["id"]
db.execute("UPDATE servers SET status='running' WHERE id=?", (sid,)); db.execute("DELETE FROM jobs")
w = worker.Worker(cfg, db=core.connect(cfg["db_path"]), run=lambda *a_, **k: (0, "AXOK")); w.docker_mode = True
s0 = db.execute("SELECT * FROM servers WHERE id=?", (sid,)).fetchone()
r = fake_root(); x = run_script(w.keys_script(s0), r); e = effective(r); ck("keys_script beats cloud-image drop-in (passwords on)", x.returncode == 0 and e.get("PasswordAuthentication") == "yes" and e.get("PubkeyAuthentication") == "yes", (x.stderr, e))
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization as ser
kp = ed25519.Ed25519PrivateKey.generate().public_key().public_bytes(ser.Encoding.OpenSSH, ser.PublicFormat.OpenSSH).decode() + " t"
cu.j("post", "/api/ssh-keys", dict(name="T", key=kp)); db.execute("DELETE FROM jobs")
db.execute("UPDATE servers SET pw_login=0 WHERE id=?", (sid,)); s1 = db.execute("SELECT * FROM servers WHERE id=?", (sid,)).fetchone()
r = fake_root(); run_script(w.keys_script(s1), r); ck("keys_script can turn passwords off too", effective(r).get("PasswordAuthentication") == "no")
db.execute("UPDATE servers SET pw_login=1 WHERE id=?", (sid,))
# ---- one-time repair of existing VPS ----
db.execute("DELETE FROM jobs"); db.execute("DELETE FROM settings WHERE k='sshd_fix_v1'")
w.sshd_repair_once(); n1 = db.execute("SELECT COUNT(*) FROM jobs WHERE action='sshkeys' AND server_id=?", (sid,)).fetchone()[0]
w.sshd_repair_once(); n2 = db.execute("SELECT COUNT(*) FROM jobs WHERE action='sshkeys'").fetchone()[0]
ck("repair queues a job for the running VPS once", n1 == 1 and n2 == 1, (n1, n2))
# ---- auto-retry + heal ----
calls = []
w.provision = lambda s, image: (calls.append(1), (_ for _ in ()).throw(worker.JobError("lxc init failed")) if len(calls) < 3 else None)[1]
w.stage = lambda *a_: None; w.sleep = lambda *_: None; healed = []
w.node_heal = lambda nid_, why="": healed.append(why) or True
w.provision_retry(s0, "x"); ck("deploy retried until it works", len(calls) == 3 and len(healed) == 2, (calls, healed))
calls.clear(); w.provision = lambda s, image: (calls.append(1), (_ for _ in ()).throw(worker.JobError("always")))[1]
try: w.provision_retry(s0, "x"); ck("gives up after 3", False)
except worker.JobError as e_: ck("gives up after 3 with the real error", len(calls) == 3 and "always" in str(e_))
# heal cooldown + script
runs = []; w3 = worker.Worker(cfg, db=core.connect(cfg["db_path"]), run=lambda args, input=None, timeout=60: (runs.append(input), (0, "AXOK\n"))[1]); w3.docker_mode = True
ck("heal ok", w3.node_heal(nid, "t") is True and runs); ck("heal cooldown 5 min", w3.node_heal(nid, "t") is False and len(runs) == 1)
ck("heal script syntax", subprocess.run(["sh", "-n"], input=worker.Worker.HEAL_SH, text=True, capture_output=True).returncode == 0)
ck("heal audited", db.execute("SELECT COUNT(*) FROM audit WHERE action='node.autoheal'").fetchone()[0] == 1)
# disk guard
db.execute("UPDATE nodes SET disk_total=?,disk_free=? WHERE id=?", (100 * core.GB, 1 * core.GB, nid))
try: w3.disk_guard(s0); ck("disk guard blocks at <3GB", False)
except worker.JobError as e_: ck("disk guard blocks at <3GB", "free" in str(e_))
db.execute("UPDATE nodes SET disk_free=? WHERE id=?", (50 * core.GB, nid)); w3.disk_guard(s0); ck("disk guard passes", True)
# ---- admin: password reset ----
st, j = ca.j("post", "/api/admin/users/%d" % uid, dict(set_password="")); pw = j.get("password", "")
ck("admin generates a password", st == 200 and len(pw) >= 8, (st, j))
c2 = C(); st, j = c2.j("post", "/api/auth/login", dict(email="cust@x.com", password=pw)); ck("user logs in with the new password", st == 200, (st, j))
st, j = cu.j("post", "/api/auth/login", dict(email="cust@x.com", password="longenough1")); ck("old password rejected", st == 401, (st, j))
st, j = ca.j("post", "/api/admin/users/%d" % uid, dict(set_password="Chosen-pass-77")); ck("admin sets chosen password", st == 200 and j["password"] == "Chosen-pass-77")
st, j = ca.j("post", "/api/admin/users/%d" % uid, dict(set_password="short")); ck("too short refused", st == 400, (st, j))
st, j = cu.j("post", "/api/admin/users/%d" % uid, dict(set_password="Hackhack123")); ck("normal user cannot reset", st in (401, 403), (st, j))
db.execute("INSERT INTO users(username,role,created_at) VALUES('disc','user',?)", (now(),)); did = db.execute("SELECT id FROM users WHERE username='disc'").fetchone()[0]
st, j = ca.j("post", "/api/admin/users/%d" % did, dict(set_password="Passw0rd-abc")); ck("no-email account needs an email", st == 400 and "email" in j["error"], (st, j))
st, j = ca.j("post", "/api/admin/users/%d" % did, dict(set_password="Passw0rd-abc", email="disc@x.com")); ck("email + password set", st == 200 and db.execute("SELECT email FROM users WHERE id=?", (did,)).fetchone()[0] == "disc@x.com", (st, j))
ck("audit written", db.execute("SELECT COUNT(*) FROM audit WHERE action='user.setpw'").fetchone()[0] == 3)
# ---- admin: extend validity ----
db.execute("UPDATE servers SET expires_at=?,suspended=1,suspend_reason='billing: expired',status='stopped' WHERE id=?", (now() - 5 * 86400, sid))
st, j = ca.j("post", "/api/admin/servers/%d" % sid, dict(action="extend", days=30)); r_ = db.execute("SELECT * FROM servers WHERE id=?", (sid,)).fetchone()
ck("extending an expired VPS counts from today", st == 200 and 29 * 86400 < r_["expires_at"] - now() <= 30 * 86400 + 5, (st, j, r_["expires_at"] - now()))
ck("billing suspension lifted + start queued", r_["suspended"] == 0 and db.execute("SELECT COUNT(*) FROM jobs WHERE action='start' AND server_id=?", (sid,)).fetchone()[0] == 1)
db.execute("UPDATE servers SET expires_at=? WHERE id=?", (now() + 10 * 86400, sid)); ca.j("post", "/api/admin/servers/%d" % sid, dict(action="extend", days=5))
ck("extend active VPS adds days", 14.9 * 86400 < db.execute("SELECT expires_at FROM servers WHERE id=?", (sid,)).fetchone()[0] - now() < 15.1 * 86400)
# ---- quota relief ----
import nodes
GB = core.GB; db.execute("UPDATE servers SET status='running',suspended=0,suspend_reason='',disk_used=? WHERE id=?", (5 * GB, sid)); db.execute("DELETE FROM jobs")
nrow = db.execute("SELECT * FROM nodes WHERE id=?", (nid,)).fetchone()
ck("health parse sees failed write", nodes.parse_health("WRITE fail\nDISK 100 50")["write_ok"] is False and nodes.parse_health("DISK 100 50")["write_ok"] is True)
ck("health script has write probe", "WRITE fail" in nodes.HEALTH_SCRIPT and subprocess.run(["sh", "-n"], input=nodes.HEALTH_SCRIPT, text=True, capture_output=True).returncode == 0)
ck("clean script syntax", subprocess.run(["sh", "-n"], input=worker.Worker.CLEAN_SH, text=True, capture_output=True).returncode == 0)
state = {"healthy": False}
def run_q(args, input=None, timeout=60):
    if input and "WRITE" in input: return 0, ("DISK %d %d\nWRITE %s\nDOCKER ok\n" % (100 * GB, (50 if state["healthy"] else 0.2) * GB, "ok" if state["healthy"] else "fail"))
    return 0, "AXOK"
wq = worker.Worker(cfg, db=core.connect(cfg["db_path"]), run=run_q); wq.docker_mode = True
full = dict(disk_free=int(0.2 * GB), write_ok=False)
wq.quota_relief(nrow, full)
r_ = db.execute("SELECT * FROM servers WHERE id=?", (sid,)).fetchone()
ck("still full after cleaning -> biggest VPS paused", r_["suspended"] == 1 and r_["suspend_reason"].startswith("disk:") and db.execute("SELECT COUNT(*) FROM jobs WHERE action='stop' AND server_id=?", (sid,)).fetchone()[0] == 1, dict(r_))
ck("owner + staff notified", db.execute("SELECT COUNT(*) FROM notify WHERE title IN ('Server paused','Node full')").fetchone()[0] >= 1)
ck("audit freeze", db.execute("SELECT COUNT(*) FROM audit WHERE action='node.quota_freeze'").fetchone()[0] == 1)
wq.relief_at.clear(); wq.quota_relief(nrow, full); ck("only one VPS paused per 10 min", db.execute("SELECT COUNT(*) FROM audit WHERE action='node.quota_freeze'").fetchone()[0] == 1)
state["healthy"] = True; db.execute("DELETE FROM jobs")
wq.quota_relief(nrow, dict(disk_free=50 * GB, write_ok=True)); r_ = db.execute("SELECT * FROM servers WHERE id=?", (sid,)).fetchone()
ck("space back -> VPS resumes by itself", r_["suspended"] == 0 and db.execute("SELECT COUNT(*) FROM jobs WHERE action='start' AND server_id=?", (sid,)).fetchone()[0] == 1)
wq.relief_at.clear(); wq.freeze_at.clear(); db.execute("DELETE FROM audit WHERE action='node.quota_fix'"); wq.quota_relief(nrow, full)   # cleaning is enough now
ck("cleaning alone fixes it -> nobody paused", db.execute("SELECT COUNT(*) FROM audit WHERE action='node.quota_fix'").fetchone()[0] == 1 and db.execute("SELECT suspended FROM servers WHERE id=?", (sid,)).fetchone()[0] == 0)
db.execute("UPDATE settings SET v='0' WHERE k='auto_quota_guard'") if db.execute("SELECT 1 FROM settings WHERE k='auto_quota_guard'").fetchone() else db.execute("INSERT INTO settings(k,v) VALUES('auto_quota_guard','0')")
state["healthy"] = False; wq.relief_at.clear(); wq.freeze_at.clear(); wq.quota_relief(nrow, full); ck("switch off -> nothing paused", db.execute("SELECT suspended FROM servers WHERE id=?", (sid,)).fetchone()[0] == 0)
# ---- btrfs qgroup (provider quota) ----
hq = nodes.parse_health("DISK %d %d\nQGROUP %d %d\nQGSTALE 1\nWRITE fail" % (900 * GB, 828 * GB, 195 * GB, 195 * GB))
ck("qgroup quota overrides df free", hq["disk_free"] == 0 and hq["disk_total"] == 195 * GB and hq["qg_stale"] is True, hq)
hq2 = nodes.parse_health("DISK %d %d\nQGROUP %d %d" % (900 * GB, 828 * GB, 12 * GB, 195 * GB)); ck("qgroup with room left", hq2["disk_free"] == 183 * GB and not hq2["qg_stale"], hq2)
ck("no qgroup -> df used", nodes.parse_health("DISK 100 50")["disk_free"] == 50)
ck("health script still valid sh", subprocess.run(["sh", "-n"], input=nodes.HEALTH_SCRIPT, text=True, capture_output=True).returncode == 0 and "QGSTALE" in nodes.HEALTH_SCRIPT)
ck("rescan script syntax", subprocess.run(["sh", "-n"], input=worker.Worker.RESCAN_SH, text=True, capture_output=True).returncode == 0 and "quota rescan" in worker.Worker.CLEAN_SH)
db.execute("UPDATE settings SET v='1' WHERE k='auto_quota_guard'"); ran = []
wr = worker.Worker(cfg, db=core.connect(cfg["db_path"]), run=lambda args, input=None, timeout=60: (ran.append(input), (0, "AXOK"))[1]); wr.docker_mode = True
wr.quota_relief(nrow, dict(disk_free=50 * GB, write_ok=True, qg_stale=True)); wr.quota_relief(nrow, dict(disk_free=50 * GB, write_ok=True, qg_stale=True))
ck("stale quota -> one rescan (15 min cooldown)", sum(1 for x in ran if x and "quota rescan" in x) == 1 and db.execute("SELECT COUNT(*) FROM audit WHERE action='node.qgroup_rescan'").fetchone()[0] == 1, ran)
print("heal: %d passed, %d failed" % (P, F)); sys.exit(1 if F else 0)
