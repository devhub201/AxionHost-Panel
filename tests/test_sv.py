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
class C:
    def __init__(s): s.c = a.test_client(); s.csrf = ""
    def j(s, m, url, d=None):
        r = getattr(s.c, m)(url, json=d, headers={"X-CSRF-Token": s.csrf, "Origin": "http://localhost"}, base_url="http://localhost"); return r.status_code, (r.get_json(silent=True) or {})
    def refresh(s):
        r = s.c.get("/dashboard", base_url="http://localhost"); m = re.search(r'name="csrf" content="([^"]+)"', r.get_data(as_text=True)); s.csrf = m.group(1) if m else ""
ca, cu = C(), C()
ca.j("post", "/api/auth/register", dict(email="boss@x.com", password="longenough1", username="Boss")); db.execute("UPDATE users SET role='owner' WHERE email='boss@x.com'"); ca.refresh()
cu.j("post", "/api/auth/register", dict(email="cust@x.com", password="longenough1", username="Cust")); cu.refresh()
nid = db.execute("SELECT id FROM nodes LIMIT 1").fetchone()["id"]
plan = db.execute("SELECT * FROM plans WHERE enabled=1 ORDER BY sort LIMIT 1").fetchone(); img = db.execute("SELECT * FROM images WHERE enabled=1 ORDER BY sort LIMIT 1").fetchone()
sids = []
for i in range(3):
    st, j = ca.j("post", "/api/admin/vps", dict(user="cust@x.com", plan=plan["key"], node=nid, image=img["key"], name="v%d" % i, days=30)); ck("give vps %d" % i, st == 200, (st, j)); sids.append(j.get("id"))
db.execute("UPDATE servers SET status='running', ssh_port=2200+id WHERE node_id=?", (nid,))
TOKEN = "dummyTOKEN_0123456789-abcdefghijklmnop"            # fake, for tests only
st, j = cu.j("post", "/api/admin/nodes/%d/serververse" % nid, dict(token=TOKEN)); ck("customer blocked", st in (401, 403), st)
st, j = ca.j("post", "/api/admin/nodes/%d/serververse" % nid, dict(token="x y; rm -rf /")); ck("bad token refused", st == 400, (st, j))
st, j = ca.j("post", "/api/admin/nodes/%d/serververse" % nid, dict(token="")); ck("empty token refused on first run", st == 400, (st, j))
st, j = ca.j("post", "/api/admin/nodes/999/serververse", dict(token=TOKEN)); ck("unknown node", st == 404, (st, j))
w = worker.Worker(cfg, db=db, run=lambda *x, **k: (0, ""))
sc = w.sv_script(TOKEN); r = subprocess.run(["sh", "-n"], input=sc, text=True, capture_output=True); ck("script syntax", r.returncode == 0, r.stderr)
ck("token quoted once", sc.count(TOKEN) == 1 and "T=" + TOKEN in sc)
r = subprocess.run(["sh", "-n"], input=w.sv_script(""), text=True, capture_output=True); ck("rescan script syntax", r.returncode == 0, r.stderr)
OUT = {"v": "AXP 10 Checking the node\nAXP 40 Connecting the tunnel with your token\nAXLOG tunnel up\nAXHS 1700000000\nAXIP 198.51.100.7\nAXIP 198.51.100.8\nAXIP 10.65.94.81\nAXIP 127.0.0.2\nAXSUB # sv-transit-subnet: cidr=198.51.100.16/28\nAXDONE\n"}
calls = []
def fake(args, input=None, timeout=300):
    calls.append((list(args), input or ""))
    if list(args) == ["sh", "-s"] and "sv-transit" in (input or ""): return 0, OUT["v"]
    return 0, ""
def go(token=TOKEN, assign=True): return ca.j("post", "/api/admin/nodes/%d/serververse" % nid, dict(token=token, assign=assign))
st, j = go(); ck("start accepted", st == 200 and j.get("id"), (st, j)); tid = j["id"]
st, j2 = go(); ck("second start while queued refused", st == 400, (st, j2))
row = db.execute("SELECT * FROM sv_tasks WHERE id=?", (tid,)).fetchone(); ck("token stored encrypted", row["token_enc"] and TOKEN not in row["token_enc"])
worker.Worker(cfg, db=core.connect(cfg["db_path"]), run=fake).sv_run(row)
t = db.execute("SELECT * FROM sv_tasks WHERE id=?", (tid,)).fetchone()
ck("task done", t["status"] == "done", dict(t)); ck("token wiped", t["token_enc"] == "")
res = json.loads(t["result"]); ck("only public IPs", res["ips"] == ["198.51.100.7", "198.51.100.8"], res)
ck("assigned 1 of 3, 2 share", res["assigned"] == 1 and res["vps"] == 3 and res["without_ip"] == 2, res)
ck("shared IP is the free one", res["shared"] == "198.51.100.8", res)
ck("pool rows", [r["ip"] for r in db.execute("SELECT ip FROM ips WHERE node_id=? ORDER BY id", (nid,))] == ["198.51.100.7", "198.51.100.8"])
ck("one VPS got .7", db.execute("SELECT server_id FROM ips WHERE ip='198.51.100.7'").fetchone()[0] == sids[0])
ck("shared not assigned", db.execute("SELECT server_id FROM ips WHERE ip='198.51.100.8'").fetchone()[0] is None)
ck("node pub_ip set", db.execute("SELECT pub_ip FROM nodes WHERE id=?", (nid,)).fetchone()[0] == "198.51.100.8")
ck("subnet reported", res["subnet"] and "198.51.100.16/28" in res["subnet"][0])
ck("token only inside the install script", all(TOKEN not in (i or "") for a_, i in calls if "sv-transit" not in (i or "")))
ck("IP sync ran", any("axp-ip-" in (i or "") for a_, i in calls))
st, j = cu.j("get", "/api/servers/%d/extras" % sids[0]); ck("own-IP VPS shows its IP", st == 200 and j["host"] == "198.51.100.7", (st, j.get("host")))
st, j = cu.j("get", "/api/servers/%d/extras" % sids[1]); ck("IP-less VPS shows shared IP for forwards", st == 200 and j["host"] == "198.51.100.8", (st, j.get("host")))
st, j = cu.j("get", "/api/servers"); ck("ssh line uses shared IP", any(x["id"] == sids[1] and x["ssh"].startswith("ssh root@198.51.100.8 -p ") for x in j["servers"]), [x["ssh"] for x in j["servers"]])
st, j = ca.j("get", "/api/admin/nodes/%d/serververse" % nid); ck("state api", st == 200 and j["task"]["status"] == "done" and j["shared"] == "198.51.100.8" and len(j["ips"]) == 2, (st, j))
def fail_case(name, out, want):
    st, j = go(); ck(name + " start", st == 200, (st, j)); r = db.execute("SELECT * FROM sv_tasks WHERE id=?", (j["id"],)).fetchone()
    before = db.execute("SELECT COUNT(*) FROM ips").fetchone()[0]; OUT["v"] = out
    worker.Worker(cfg, db=core.connect(cfg["db_path"]), run=fake).sv_run(r)
    t = db.execute("SELECT * FROM sv_tasks WHERE id=?", (j["id"],)).fetchone()
    ck(name + " failed", t["status"] == "failed" and want in t["error"], dict(t)); ck(name + " token wiped", t["token_enc"] == "" and TOKEN not in (t["error"] + t["log"]))
    ck(name + " pool untouched", db.execute("SELECT COUNT(*) FROM ips").fetchone()[0] == before)
fail_case("AXERR", "AXP 10 x\nAXERR This node is itself a container (lxc). Run it on the real host.\n", "container")
fail_case("no handshake", "AXHS 0\nAXIP 198.51.100.50\nAXDONE\n", "handshake")
fail_case("no public ip", "AXHS 1700000000\nAXIP 10.1.2.3\nAXDONE\n", "no public IPv4")
# rescan without token is allowed once a task exists
st, j = go(token=""); ck("rescan allowed", st == 200, (st, j)); r = db.execute("SELECT * FROM sv_tasks WHERE id=?", (j["id"],)).fetchone(); ck("rescan has no token", r["token_enc"] == "")
OUT["v"] = "AXHS 1700000000\nAXIP 198.51.100.7\nAXIP 198.51.100.8\nAXDONE\n"
worker.Worker(cfg, db=core.connect(cfg["db_path"]), run=fake).sv_run(r)
t = db.execute("SELECT * FROM sv_tasks WHERE id=?", (j["id"],)).fetchone(); ck("rescan done, nothing duplicated", t["status"] == "done" and db.execute("SELECT COUNT(*) FROM ips").fetchone()[0] == 2, dict(t))
# enough IPs for everyone -> everyone gets one, no shared reservation needed
db2 = core.connect(cfg["db_path"]); db2.execute("DELETE FROM ips"); db2.execute("UPDATE nodes SET pub_ip=''")
OUT["v"] = "AXHS 1700000000\nAXIP 198.51.100.7\nAXIP 198.51.100.8\nAXIP 198.51.100.9\nAXIP 198.51.100.10\nAXDONE\n"
st, j = go(); r = db.execute("SELECT * FROM sv_tasks WHERE id=?", (j["id"],)).fetchone() if st == 200 else None
if r: worker.Worker(cfg, db=core.connect(cfg["db_path"]), run=fake).sv_run(r)
res = json.loads(db.execute("SELECT result FROM sv_tasks WHERE id=?", (j.get("id"),)).fetchone()[0] or "{}")
ck("4 IPs, 3 VPS: all get one", res.get("assigned") == 3 and res.get("without_ip") == 0 and res.get("shared") == "198.51.100.10", res)
# assign=false only fills the pool
db2.execute("DELETE FROM ips"); db2.execute("UPDATE nodes SET pub_ip=''")
st, j = go(assign=False); r = db.execute("SELECT * FROM sv_tasks WHERE id=?", (j["id"],)).fetchone(); worker.Worker(cfg, db=core.connect(cfg["db_path"]), run=fake).sv_run(r)
res = json.loads(db.execute("SELECT result FROM sv_tasks WHERE id=?", (j["id"],)).fetchone()[0]); ck("assign off: pool only", res["assigned"] == 0 and res["shared"] == "198.51.100.7", res)
print("sv: %d passed, %d failed" % (P, F)); sys.exit(1 if F else 0)
