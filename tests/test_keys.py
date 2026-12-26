import os, sys, tempfile, re, subprocess, json
os.environ.pop("AXION_PAID_MODE", None)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import core, ops, app as appmod, worker
P = F = 0
def ck(n, c, x=""):
    global P, F
    if c: P += 1
    else: F += 1; print("FAIL", n, x)
d = tempfile.mkdtemp(); cfg = core.load_config(os.path.join(d, "n.json")); cfg.update(db_path=os.path.join(d, "p.db"), base_url="http://localhost", backend="docker")
a = appmod.create_app(cfg, None); db = a.db
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from cryptography.hazmat.primitives import serialization as ser
import base64, hashlib
def newkey(kind, com):
    k = ed25519.Ed25519PrivateKey.generate() if kind == "ed" else rsa.generate_private_key(65537, 2048)
    pub = k.public_key().public_bytes(ser.Encoding.OpenSSH, ser.PublicFormat.OpenSSH).decode() + " " + com
    priv = k.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.OpenSSH, ser.NoEncryption()).decode()
    return pub, priv
K1, PRIV = newkey("ed", "phone"); K2, _ = newkey("rsa", "laptop")
blob = base64.b64decode(K1.split()[1]); fp = "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")
ck("parse ed25519 + fingerprint matches ssh-keygen", ops.key_parse(K1)[3] == fp, (ops.key_parse(K1), fp))
ck("parse rsa", ops.key_parse(K2)[0] == "ssh-rsa")
def bad(n, t, w):
    try: ops.key_parse(t); ck(n, False, "accepted")
    except ops.OpError as e: ck(n, w in e.msg, e.msg)
bad("private key refused", PRIV, "PRIVATE"); bad("two keys refused", K1 + "\n" + K2, "exactly one"); bad("garbage", "hello world", "not an OpenSSH")
bad("type mismatch", K1.replace("ssh-ed25519", "ssh-rsa", 1), "does not match"); bad("empty", "", "exactly one"); bad("newline injection", K1 + "\nssh-rsa AAAA", "exactly one")
bad("option prefix refused", 'command="rm -rf /" ' + K1, "not an OpenSSH")
class C:
    def __init__(s): s.c = a.test_client(); s.csrf = ""
    def j(s, m, url, d=None):
        r = getattr(s.c, m)(url, json=d, headers={"X-CSRF-Token": s.csrf, "Origin": "http://localhost"}, base_url="http://localhost"); return r.status_code, (r.get_json(silent=True) or {})
    def refresh(s):
        r = s.c.get("/settings", base_url="http://localhost"); m = re.search(r'name="csrf" content="([^"]+)"', r.get_data(as_text=True)); s.csrf = m.group(1) if m else ""; return r
ca, cu, cv = C(), C(), C()
ca.j("post", "/api/auth/register", dict(email="boss@x.com", password="longenough1", username="Boss")); db.execute("UPDATE users SET role='owner' WHERE email='boss@x.com'"); ca.refresh()
cu.j("post", "/api/auth/register", dict(email="cust@x.com", password="longenough1", username="Cust")); r = cu.refresh()
cv.j("post", "/api/auth/register", dict(email="other@x.com", password="longenough1", username="Other")); cv.refresh()
ck("settings page has the keys card", 'id="sshk"' in r.get_data(as_text=True) and "sshkeys.js" in r.get_data(as_text=True))
nid = db.execute("SELECT id FROM nodes LIMIT 1").fetchone()["id"]; plan = db.execute("SELECT * FROM plans WHERE enabled=1 ORDER BY sort LIMIT 1").fetchone(); img = db.execute("SELECT * FROM images WHERE enabled=1 ORDER BY sort LIMIT 1").fetchone()
sids = []
for i in range(2):
    st, j = ca.j("post", "/api/admin/vps", dict(user="cust@x.com", plan=plan["key"], node=nid, image=img["key"], name="v%d" % i, days=30)); sids.append(j["id"])
db.execute("UPDATE servers SET status='running' WHERE id=?", (sids[0],)); db.execute("DELETE FROM jobs")
st, j = cu.j("post", "/api/servers/%d/pwlogin" % sids[0], dict(allow=False)); ck("cannot switch passwords off without a key", st == 400 and "key" in j["error"], (st, j))
st, j = cu.j("post", "/api/ssh-keys", dict(name="Phone", key=K1)); ck("add key", st == 200 and j.get("fp") == fp, (st, j))
ck("job queued for the running VPS only", [r["server_id"] for r in db.execute("SELECT server_id FROM jobs WHERE action='sshkeys'")] == [sids[0]])
st, j = cu.j("post", "/api/ssh-keys", dict(name="Phone", key=K1)); ck("duplicate refused", st == 400 and "already" in j["error"], (st, j))
st, j = cu.j("post", "/api/ssh-keys", dict(name="x", key=PRIV)); ck("private key refused via API", st == 400 and "PRIVATE" in j["error"], (st, j))
st, j = cu.j("post", "/api/ssh-keys", dict(name="Laptop", key=K2)); ck("second key", st == 200)
st, j = cu.j("get", "/api/ssh-keys"); ck("list", st == 200 and len(j["keys"]) == 2 and "pub" not in j["keys"][0], j)
st, j = cv.j("get", "/api/ssh-keys"); ck("other user sees none", j["keys"] == [])
kid = db.execute("SELECT id FROM ssh_keys WHERE name='Laptop'").fetchone()[0]
st, j = cv.j("post", "/api/ssh-keys/%d/delete" % kid); ck("other user cannot delete", st == 404, (st, j))
# worker script content + apply
calls = []
def fake(args, input=None, timeout=60): calls.append(input or ""); return 0, "AXOK\n"
w = worker.Worker(cfg, db=core.connect(cfg["db_path"]), run=fake); w.docker_mode = True
s0 = db.execute("SELECT * FROM servers WHERE id=?", (sids[0],)).fetchone(); sc = w.keys_script(s0)
ck("script has both keys, password stays on", K1.split()[1] in sc and K2.split()[1] in sc and "PasswordAuthentication yes" in sc, sc)
ck("script syntax", subprocess.run(["sh", "-n"], input=sc, text=True, capture_output=True).returncode == 0)
st, j = cu.j("post", "/api/servers/%d/pwlogin" % sids[0], dict(allow=False)); ck("password login off", st == 200 and j["pw_login"] == 0, (st, j))
s0 = db.execute("SELECT * FROM servers WHERE id=?", (sids[0],)).fetchone(); ck("script turns passwords off", "PasswordAuthentication no" in w.keys_script(s0))
w.job_sshkeys(s0, {}); ck("job ran the script in the VPS", calls and "axionhost-keys-begin" in calls[-1])
st, j = cu.j("post", "/api/servers/%d/pwlogin" % sids[1], dict(allow=False)); ck("stopped VPS refused", st == 400, (st, j))
# removing the last key switches passwords back on
for k in db.execute("SELECT id FROM ssh_keys").fetchall(): cu.j("post", "/api/ssh-keys/%d/delete" % k["id"])
ck("no key left -> passwords on again", db.execute("SELECT pw_login FROM servers WHERE id=?", (sids[0],)).fetchone()[0] == 1)
s0 = db.execute("SELECT * FROM servers WHERE id=?", (sids[0],)).fetchone(); sc = w.keys_script(s0); ck("empty script removes the block and keeps passwords", "axionhost-keys-begin'; cat" not in sc and "PasswordAuthentication yes" in sc)
fa = lambda *x, **k: (0, "boom")
w2 = worker.Worker(cfg, db=core.connect(cfg["db_path"]), run=fa); w2.docker_mode = True
try: w2.apply_keys(s0); ck("failure surfaces", False)
except worker.JobError as e: ck("failure surfaces", "Could not apply" in str(e))
ck("quiet mode swallows", w2.apply_keys(s0, quiet=True) is None)
for i in range(ops.MAX_KEYS + 1):
    st, j = cu.j("post", "/api/ssh-keys", dict(name="m%d" % i, key=newkey("ed", "m%d" % i)[0]))
ck("limit of %d keys" % ops.MAX_KEYS, st == 400 and "up to" in j["error"], (st, j))
print("keys: %d passed, %d failed" % (P, F)); sys.exit(1 if F else 0)
