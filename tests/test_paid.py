import os, sys, tempfile, re
os.environ.pop("AXION_PAID_MODE", None)          # paid mode is the default
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import core, ops, app as appmod
PASS = FAIL = 0
def check(n, c, x=""):
    global PASS, FAIL
    if c: PASS += 1
    else: FAIL += 1; print("FAIL:", n, x)
d = tempfile.mkdtemp(); cfg = core.load_config(os.path.join(d, "n.json")); cfg.update(db_path=os.path.join(d, "p.db"), base_url="http://localhost", owner_discord_id="999")
a = appmod.create_app(cfg, None); db = a.db
class C:
    def __init__(s): s.c = a.test_client(); s.csrf = ""
    def j(s, m, url, d=None):
        r = getattr(s.c, m)(url, json=d, headers={"X-CSRF-Token": s.csrf, "Origin": "http://localhost"}, base_url="http://localhost"); return r.status_code, (r.get_json(silent=True) or {})
    def refresh(s):
        r = s.c.get("/dashboard", base_url="http://localhost"); m = re.search(r'name="csrf" content="([^"]+)"', r.get_data(as_text=True)); s.csrf = m.group(1) if m else ""; return r
cu, ca = C(), C()
anon = a.test_client()
r = anon.get("/", base_url="http://localhost"); check("/ -> login when signed out", r.status_code == 302 and "/login" in r.location, r.location)
r = anon.get("/dashboard", base_url="http://localhost"); check("dashboard needs login", r.status_code in (302, 401) and "/login" in (r.location or "/login"), r.status_code)
check("paid mode on by default", core.paid_mode(db))
st, j = cu.j("post", "/api/auth/register", dict(email="cust@x.com", password="longenough1", username="Cust")); check("register", st == 200, j); cu.refresh()
st, j = ca.j("post", "/api/auth/register", dict(email="boss@x.com", password="longenough1", username="Boss")); check("register admin", st == 200, j)
db.execute("UPDATE users SET role='owner' WHERE email='boss@x.com'"); ca.refresh()
r = cu.c.get("/", base_url="http://localhost"); check("/ -> dashboard when signed in", r.status_code == 302 and "/dashboard" in r.location)
for p in ("/earn", "/billing", "/deploy"):
    r = cu.c.get(p, base_url="http://localhost"); check("%s redirects away" % p, r.status_code == 302 and "/dashboard" in r.location, r.status_code)
plan = db.execute("SELECT * FROM plans WHERE enabled=1 ORDER BY sort LIMIT 1").fetchone(); img = db.execute("SELECT * FROM images WHERE enabled=1 ORDER BY sort LIMIT 1").fetchone()
node = db.execute("SELECT id FROM nodes LIMIT 1").fetchone(); nid = node["id"] if node else "auto"
st, j = cu.j("post", "/api/servers", dict(plan=plan["key"], node=nid, image=img["key"], name="selfmade")); check("customer cannot deploy", st == 403, (st, j))
st, j = cu.j("post", "/api/daily"); check("daily reward gone", st in (403, 404), st)
st, j = cu.j("post", "/api/promo/redeem", dict(code="X")); check("promo gone", st in (403, 404), st)
st, j = ca.j("post", "/api/admin/vps", dict(user="cust@x.com", plan=plan["key"], node=nid, image=img["key"], name="cust-vps", days=45)); check("admin gives VPS", st == 200 and j.get("id"), (st, j))
sid = j.get("id"); row = db.execute("SELECT * FROM servers WHERE id=?", (sid,)).fetchone()
check("server belongs to customer", row and db.execute("SELECT email FROM users WHERE id=?", (row["user_id"],)).fetchone()["email"] == "cust@x.com")
check("runs for 45 days", row and abs(row["expires_at"] - core.now() - 45 * 86400) < 30)
check("customer was not charged", db.execute("SELECT bolts FROM users WHERE email='cust@x.com'").fetchone()["bolts"] == 0 and not db.execute("SELECT 1 FROM ledger WHERE user_id=?", (row["user_id"],)).fetchone())
check("deploy job queued", db.execute("SELECT 1 FROM jobs WHERE server_id=? AND action='deploy'", (sid,)).fetchone() is not None)
st, j = cu.j("get", "/api/servers"); check("customer sees the VPS", st == 200 and [x["name"] for x in j["servers"]] == ["cust-vps"], j)
st, j = cu.j("post", "/api/servers/%d/renew" % sid); check("customer cannot renew", st == 403, (st, j))
st, j = cu.j("post", "/api/servers/%d/autorenew" % sid, dict(on=True)); check("auto-renew switch blocked", st == 403)
st, j = cu.j("post", "/api/admin/vps", dict(user="cust@x.com", plan=plan["key"], node=nid, image=img["key"], name="evil")); check("customer cannot use admin give", st in (401, 403, 404), st)
st, j = ca.j("post", "/api/admin/vps", dict(user="nobody@x.com", plan=plan["key"], node=nid, image=img["key"], name="zz")); check("unknown user rejected", st == 404, (st, j))
st, j = ca.j("post", "/api/admin/vps", dict(user="cust@x.com", plan="nope", node=nid, image=img["key"], name="zz")); check("bad plan rejected", st >= 400, (st, j))
st, j = ca.j("post", "/api/admin/servers/%d" % sid, dict(act="extend", days=30)) if False else (0, {})
ops.admin_server(db, 1, sid, "extend", days=30); r2 = db.execute("SELECT expires_at FROM servers WHERE id=?", (sid,)).fetchone()
check("admin can extend", r2["expires_at"] - row["expires_at"] == 30 * 86400)
for i in range(5):
    st, j = ca.j("post", "/api/admin/vps", dict(user="cust@x.com", plan=plan["key"], node=nid, image=img["key"], name="bulk%d" % i)); 
    if st != 200: break
check("admin can give more VPS than the self-serve limit", st == 200, (st, j))
uid = db.execute("SELECT id FROM users WHERE email='cust@x.com'").fetchone()[0]
st, j = ca.j("post", "/api/admin/users/%d" % uid, dict(role="support")); check("owner sets role", st == 200 and db.execute("SELECT role FROM users WHERE id=?", (uid,)).fetchone()[0] == "support", (st, j))
# custom plan: admin types vCPU / RAM / disk instead of picking a template
st, j = ca.j("post", "/api/admin/vps", dict(user="cust@x.com", plan="custom", custom=dict(cpu=3, ram=6, disk=77), node=nid, image=img["key"], name="cust-custom", days=10)); check("admin gives a custom VPS", st == 200 and j.get("id"), (st, j))
cr = db.execute("SELECT * FROM servers WHERE id=?", (j.get("id"),)).fetchone()
check("custom specs stored", cr and (cr["cpu"], cr["ram"], cr["disk"], cr["plan_key"], cr["type"]) == (3, 6, 77, "custom", "container"), cr and dict(cr))
check("custom plan name shows specs", cr and "3 vCPU" in cr["plan_name"] and "6 GB" in cr["plan_name"], cr and cr["plan_name"])
check("custom runs for 10 days", cr and abs(cr["expires_at"] - core.now() - 10 * 86400) < 30)
check("custom is audited", db.execute("SELECT 1 FROM audit WHERE action='admin.vps.give' AND detail LIKE '%custom 3 vCPU/6 GB/77 GB%'").fetchone() is not None)
check("custom does not create a plan row", db.execute("SELECT 1 FROM plans WHERE key='custom'").fetchone() is None)
for bad in (dict(cpu=0, ram=2, disk=10), dict(cpu=2, ram=0, disk=10), dict(cpu=2, ram=2, disk=0), dict(cpu=65, ram=2, disk=10), dict(cpu=2, ram=257, disk=10), dict(cpu=2, ram=2, disk=4001), dict(cpu="x", ram=2, disk=10), dict(cpu=2, ram=2)):
    n0 = db.execute("SELECT COUNT(*) FROM servers").fetchone()[0]
    st, j = ca.j("post", "/api/admin/vps", dict(user="cust@x.com", plan="custom", custom=bad, node=nid, image=img["key"], name="badc"))
    check("custom refused: %s" % bad, st == 400 and db.execute("SELECT COUNT(*) FROM servers").fetchone()[0] == n0, (st, j))
st, j = cu.j("post", "/api/admin/vps", dict(user="cust@x.com", plan="custom", custom=dict(cpu=2, ram=2, disk=10), node=nid, image=img["key"], name="evil2")); check("customer cannot give a custom VPS", st in (401, 403, 404), st)
st, j = ca.j("post", "/api/admin/vps", dict(user="cust@x.com", plan="custom", custom=dict(cpu=1, ram=1, disk=10), node=nid, image=img["key"], name="ports-vps", days=5, ports=4)); check("give VPS with a port limit", st == 200, (st, j))
check("port limit stored on the VPS", db.execute("SELECT ports_limit FROM servers WHERE id=?", (j.get("id"),)).fetchone()[0] == 4)
n0 = db.execute("SELECT COUNT(*) FROM servers").fetchone()[0]
try: ops.staff_deploy(db, cfg, 1, "cust@x.com", "custom", nid, img["key"], "ports-bad", 5, "", "", dict(cpu=1, ram=1, disk=10), 9999); refused = False
except ops.OpError: refused = True
check("absurd port limit refused", refused and db.execute("SELECT COUNT(*) FROM servers").fetchone()[0] == n0)
print("paid tests: %d passed, %d failed" % (PASS, FAIL)); sys.exit(1 if FAIL else 0)
