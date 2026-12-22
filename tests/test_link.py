import os, sys, tempfile, re, time
os.environ["AXION_PAID_MODE"] = "0"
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
plan = db.execute("SELECT * FROM plans WHERE enabled=1 AND type!='vm' ORDER BY sort LIMIT 1").fetchone(); img = db.execute("SELECT * FROM images WHERE enabled=1 ORDER BY sort LIMIT 1").fetchone()
with core.tx(db): core.add_bolts(db, db.execute("SELECT id FROM users WHERE email='cust@x.com'").fetchone()[0], 5000, "seed")
st, j = ca.j("post", "/api/admin/vps", dict(user="cust@x.com", plan=plan["key"], node=nid, image=img["key"], name="bv", days=30)); sid = j.get("id"); ck("server", st == 200, (st, j))
nid = db.execute("SELECT id FROM nodes LIMIT 1").fetchone()["id"]
st, j = cu.j("post", "/api/admin/nodes/%d/link" % nid); ck("customer cannot make a link", st in (401, 403), (st, j))
st, j = ca.j("post", "/api/admin/nodes/%d/link" % nid); ck("admin makes a link", st == 200 and "link relay" in j["relay_cmd"] and "link host" in j["host_cmd"], (st, j))
code = j["relay_cmd"].split()[-1]; K1 = "A" * 43 + "="; K2 = "B" * 43 + "="
anon = C()
st, j = anon.j("post", "/api/link/exchange", dict(code="x" * 24, role="relay", pub=K1, ep="1.2.3.4", v4="1.2.3.4")); ck("wrong code refused", st == 403, (st, j))
st, j = anon.j("post", "/api/link/exchange", dict(code=code, role="host", pub=K2)); ck("host first: no relay yet", st == 200 and j["relay_pub"] == "", (st, j))
st, j = anon.j("post", "/api/link/exchange", dict(code=code, role="relay", pub="bad", ep="1.2.3.4", v4="1.2.3.4")); ck("bad key refused", st == 400, (st, j))
st, j = anon.j("post", "/api/link/exchange", dict(code=code, role="relay", pub=K1, ep="191.217.164.137", v4="191.217.164.137")); ck("relay registers, gets host key", st == 200 and j["host_pub"] == K2, (st, j))
st, j = anon.j("post", "/api/link/exchange", dict(code=code, role="host", pub=K2)); ck("host now gets relay key + endpoint", j.get("relay_pub") == K1 and j.get("relay_ep") == "191.217.164.137", j)
ck("node host becomes the relay IPv4", db.execute("SELECT host FROM nodes WHERE id=?", (nid,)).fetchone()[0] == "191.217.164.137")
st, j = ca.j("get", "/api/admin/nodes/%d/link_state" % nid); ck("state shows both", j.get("relay") and j.get("host") and j.get("ip") == "191.217.164.137", j)
r = anon.c.get("/ipv4-relay.sh", base_url="http://localhost"); ck("script served", r.status_code == 200 and b"link)" in r.data)
print("ip link tests: %d passed, %d failed" % (P, F)); sys.exit(1 if F else 0)
