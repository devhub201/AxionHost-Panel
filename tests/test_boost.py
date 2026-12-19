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
db.execute("UPDATE servers SET status='running' WHERE id=?", (sid,))
s = db.execute("SELECT * FROM servers WHERE id=?", (sid,)).fetchone(); uid = s["user_id"]
# medium performance
e = ops.effective(db, s); ck("free panel is medium", e["cpu_pct"] == 60 and abs(e["cpu"] - s["cpu"] * 0.6) < 0.01 and e["shares"] == 512 and e["io"] == 300 and not e["boosted"], e)
ck("ram unchanged", e["ram"] == s["ram"])
# boost
with core.tx(db): core.add_bolts(db, uid, -db.execute("SELECT bolts FROM users WHERE id=?", (uid,)).fetchone()[0], "zero")
st, j = cu.j("post", "/api/servers/%d/boost" % sid); ck("needs BOLTs", st == 402, (st, j))
with core.tx(db): core.add_bolts(db, uid, 400, "test")
st, j = cu.j("post", "/api/servers/%d/boost" % sid); b = j.get("boost", {})
ck("boost bought", st == 200 and b.get("active") and b.get("source") == "bolts" and b.get("expires") > time.time() + 23 * 3600, (st, j))
ck("charged 150", db.execute("SELECT bolts FROM users WHERE id=?", (uid,)).fetchone()[0] == 250)
e = ops.effective(db, s); ck("boost lifts cap + extras", e["cpu_pct"] == 100 and e["cpu"] == s["cpu"] + 1 and e["ram"] == s["ram"] + 1 and e["shares"] == 1024 and e["boosted"], e)
st, j = cu.j("post", "/api/servers/%d/boost" % sid); ck("no double boost", st == 400, (st, j))
ck("balance unchanged on refusal", db.execute("SELECT bolts FROM users WHERE id=?", (uid,)).fetchone()[0] == 250)
st, j = ca.j("post", "/api/servers/%d/boost" % sid); ck("not someone else's server", st == 404, (st, j))
# worker applies live
calls = []
def fake(args, input=None, timeout=0):
    calls.append(args); return 0, ""
w = worker.Worker(cfg, db=db, run=fake, sleep=lambda x: None)
w.sync_perf(); up = [c for c in calls if c[:2] == ["docker", "update"]]
ck("worker docker update on boost", up and "--cpu-shares" in up[-1] and "1024" in up[-1] and ("%dm" % ((s["ram"] + 1) * 1024)) in up[-1], calls[-3:])
n = len(calls); w.sync_perf(); ck("no repeat when unchanged", len(calls) == n)
db.execute("UPDATE boosts SET expires=? WHERE server_id=?", (int(time.time()) - 5, sid)); w.sync_perf()
up = [c for c in calls if c[:2] == ["docker", "update"]]
ck("back to medium after expiry", len(up) == 2 and "512" in up[-1] and "--blkio-weight" in up[-1] and "300" in up[-1], up[-1])
# discord booster perk
db.execute("UPDATE users SET discord_boosting=1 WHERE id=?", (uid,)); e = ops.effective(db, s)
ck("discord booster perk", e["boosted"] and e["source"] == "discord" and e["cpu_pct"] == 100 and e["ram"] == s["ram"] + 1 and e["expires"] is None, e)
db.execute("UPDATE settings SET v='0' WHERE k='booster_perk'") if db.execute("SELECT 1 FROM settings WHERE k='booster_perk'").fetchone() else db.execute("INSERT INTO settings(k,v) VALUES('booster_perk','0')")
ck("perk can be switched off", not ops.effective(db, s)["boosted"])
# ping
nrow = db.execute("SELECT * FROM nodes WHERE id=?", (nid,)).fetchone()
w.record_ping(nid, 12.5); st, j = cu.j("get", "/api/catalog"); nn = [x for x in j.get("nodes", []) if x["id"] == nid]
ck("deploy node list has ping", nn and nn[0]["ping"] == 12.5, j.get("nodes"))
st, j = cu.j("get", "/api/servers/%d/extras" % sid); ck("extras has ping + boost", j.get("ping", {}).get("ms") == 12.5 and len(j["ping"]["points"]) == 1 and "boost" in j, j)
st, j = cu.j("get", "/api/status"); ck("status has ping series", j["nodes"][0]["ping"] == 12.5 and len(j["nodes"][0]["pings"]) == 48 and any(p == 12.5 for p in j["nodes"][0]["pings"]), j["nodes"][0])
# paid mode: no boost, full plan
os.environ["AXION_PAID_MODE"] = "1"
e = ops.effective(db, s); ck("paid mode = plan as sold", e["cpu"] == s["cpu"] and e["cpu_pct"] == 100 and not e["boosted"] and e["shares"] == 1024, e)
st, j = cu.j("post", "/api/servers/%d/boost" % sid); ck("paid mode has no boost", st == 404, (st, j))
print("boost tests: %d passed, %d failed" % (P, F)); sys.exit(1 if F else 0)
