import os, sys, tempfile, re, json
os.environ.pop("AXION_PAID_MODE", None)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import core, app as appmod, nodes as nodemod, worker
PASS = FAIL = 0
def check(n, c, x=""):
    global PASS, FAIL
    if c: PASS += 1
    else: FAIL += 1; print("FAIL:", n, x)
d = tempfile.mkdtemp(); cfg = core.load_config(os.path.join(d, "n.json")); cfg.update(db_path=os.path.join(d, "p.db"), base_url="https://panel.example.com", owner_discord_id="999")
a = appmod.create_app(cfg, None); db = a.db
class C:
    def __init__(s): s.c = a.test_client(); s.csrf = ""
    def j(s, m, url, d=None):
        r = getattr(s.c, m)(url, json=d, headers={"X-CSRF-Token": s.csrf, "Origin": "http://localhost"}, base_url="http://localhost"); return r.status_code, (r.get_json(silent=True) or {})
    def refresh(s):
        r = s.c.get("/dashboard", base_url="http://localhost"); m = re.search(r'name="csrf" content="([^"]+)"', r.get_data(as_text=True)); s.csrf = m.group(1) if m else ""
def node_call(path, data):                                   # what the installer does: plain curl, no cookies, no Origin
    r = a.test_client().post(path, json=data, base_url="http://localhost"); return r.status_code, (r.get_json(silent=True) or {})
ca, cu = C(), C()
ca.j("post", "/api/auth/register", dict(email="boss@x.com", password="longenough1", username="Boss")); db.execute("UPDATE users SET role='owner' WHERE email='boss@x.com'"); ca.refresh()
cu.j("post", "/api/auth/register", dict(email="cust@x.com", password="longenough1", username="Cust")); cu.refresh()
st, j = cu.j("post", "/api/admin/nodes/enroll", dict(name="Nope")); check("customer cannot create enrollments", st == 403, st)
st, j = ca.j("post", "/api/admin/nodes/enroll", dict(name="")); check("name required", st == 400 or not j.get("ok"), (st, j))
st, j = ca.j("post", "/api/admin/nodes/enroll", dict(name="Mumbai 1", location="India", flag="IN"))
check("enroll creates token + secret + url", st == 200 and j["token"].startswith("AXN-") and len(j["secret"]) >= 24 and j["url"] == "https://panel.example.com", (st, j))
check("command contains url, token and secret", all(x in j["command"] for x in (j["url"], j["token"], j["secret"])) and "install-panel.sh node" in j["command"])
tok, sec, nid = j["token"], j["secret"], j["id"]
row = db.execute("SELECT * FROM nodes WHERE id=?", (nid,)).fetchone()
check("secret is stored hashed only", sec not in json.dumps(dict(row)) and row["enroll_hash"] == core.sha(sec))
check("node starts disabled and pending", row["enabled"] == 0 and row["health"] == "pending" and row["key_auth"] == 1)
st, j2 = node_call("/api/node/enroll", dict(token=tok, secret="wrong")); check("wrong secret refused", st == 403 and not j2["ok"], (st, j2))
st, j2 = node_call("/api/node/enroll", dict(token="AXN-NOPE", secret=sec)); check("unknown token refused", st == 403)
st, j2 = node_call("/api/node/enroll", dict(token=tok, secret=sec)); check("enroll returns the panel public key", st == 200 and j2["public_key"].startswith("ssh-ed25519 ") and j2["user"] == "root", (st, j2))
check("panel key persisted (same key next time)", node_call("/api/node/enroll", dict(token=tok, secret=sec))[1]["public_key"] == j2["public_key"])
check("state = key-sent", db.execute("SELECT enroll_state FROM nodes WHERE id=?", (nid,)).fetchone()[0] == "key-sent")
# confirm: unreachable
orig = nodemod.SSHNode.run
nodemod.SSHNode.run = lambda self, args, input=None, timeout=300: (255, "Connection timed out (wrong address/port, or the server is offline)")
st, j3 = node_call("/api/node/confirm", dict(token=tok, secret=sec, host="203.0.113.9", port=22, engine="docker")); check("unreachable node gives a clear reason and keeps the token", st == 502 and "could not connect" in j3["error"] and "timed out" in j3["error"].lower(), (st, j3))
check("token still valid after failure", db.execute("SELECT enroll_id FROM nodes WHERE id=?", (nid,)).fetchone()[0] == tok and db.execute("SELECT enroll_state FROM nodes WHERE id=?", (nid,)).fetchone()[0] == "unreachable")
# bad inputs
check("bad engine refused", node_call("/api/node/confirm", dict(token=tok, secret=sec, host="203.0.113.9", port=22, engine="rm -rf"))[0] == 400)
check("bad host refused", node_call("/api/node/confirm", dict(token=tok, secret=sec, host="a b;c", port=22, engine="docker"))[0] == 400)
check("bad port refused", node_call("/api/node/confirm", dict(token=tok, secret=sec, host="203.0.113.9", port=99999, engine="docker"))[0] == 400)
# confirm: success
seen = []
def fake(self, args, input=None, timeout=300):
    seen.append((self.host, self.port, self.user, self.key)); return 0, "NPROC 8\nMEM 17179869184\nDISK 500000000000 400000000000\nLOAD 0.3\nDOCKER ok\nQEMU missing\nLXD missing\n"
nodemod.SSHNode.run = fake
st, j3 = node_call("/api/node/confirm", dict(token=tok, secret=sec, host="203.0.113.9", port=2222, engine="docker")); check("confirm succeeds", st == 200 and j3["ok"] and j3["cpu"] == 8 and j3["engine_ready"], (st, j3))
check("panel connected with its key, as root, to the given port", seen and seen[-1][:3] == ("203.0.113.9", 2222, "root") and seen[-1][3] and seen[-1][3].endswith("panel_ed25519"), seen)
row = db.execute("SELECT * FROM nodes WHERE id=?", (nid,)).fetchone()
check("node is enabled, online, keyed", row["enabled"] == 1 and row["health"] == "online" and row["ssh_host"] == "203.0.113.9" and row["ssh_port"] == 2222 and row["transport"] == "ssh" and row["engine"] == "docker")
check("token is single use", row["enroll_id"] == "" and row["enroll_hash"] == "" and row["enroll_state"] == "connected")
check("token cannot be reused", node_call("/api/node/enroll", dict(token=tok, secret=sec))[0] == 403)
st, j4 = ca.j("get", "/api/admin/nodes/%d/enroll_state" % nid); check("admin sees connected", j4["state"] == "connected" and j4["health"] == "online", j4)
st, j4 = ca.j("get", "/api/admin/nodes"); n = [x for x in j4["rows"] if x["id"] == nid][0]; check("node list shows key_auth and no secrets", n["key_auth"] is True and "enroll_hash" not in n and "ssh_pass_enc" not in n)
st, j4 = ca.j("post", "/api/admin/nodes", dict(id=nid, name="Mumbai 1 (renamed)", transport="ssh", max_servers=20)); check("enrolled node can be edited without a password", st == 200 and j4["ok"], j4)
# expired token
st, j = ca.j("post", "/api/admin/nodes/enroll", dict(name="Late")); db.execute("UPDATE nodes SET enroll_expires=? WHERE id=?", (core.now() - 5, j["id"]))
check("expired token refused", node_call("/api/node/enroll", dict(token=j["token"], secret=j["secret"]))[0] == 403)
# worker uses key auth for enrolled nodes
w = worker.Worker(cfg, db); n = db.execute("SELECT * FROM nodes WHERE id=?", (nid,)).fetchone(); s = w.ssh_for(n)
check("worker SSH uses the panel key", s.key and "-i" in s.base() and "BatchMode=yes" in s.base() and "PubkeyAuthentication=no" not in " ".join(s.base()))
# installer script wiring
sh = open(os.path.join(os.path.dirname(__file__), "..", "install-panel.sh")).read()
check("installer asks Panel or Node first", "Which service do you want to install?" in sh and "cmd_pick" in sh and "pick) cmd_pick" in sh)
check("installer node command takes url/token/secret", "--url" in sh and "--token" in sh and "--secret" in sh and "/api/node/enroll" in sh and "/api/node/confirm" in sh)
nodemod.SSHNode.run = orig
print("enroll tests: %d passed, %d failed" % (PASS, FAIL))
