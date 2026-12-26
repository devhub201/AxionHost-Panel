import os, sys, tempfile, re, time
os.environ["AXION_PAID_MODE"] = "0"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import core, ops, app as appmod, worker, mc_ops, json, subprocess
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

st, j = cu.j("get", "/servers/%d/minecraft" % sid); ck("page renders", st == 200, st)
st, j = cu.j("post", "/api/servers/%d/mc" % sid, dict(op="status")); ck("refused before install", st == 400 and "Install" in j.get("error", ""), (st, j))
db.execute("INSERT INTO app_tasks(server_id,user_id,app,status,ports,created,updated) VALUES(?,?,?,?,?,1,1)", (sid, uid, "minecraft", "done", json.dumps([dict(target=25565, public=30001, scheme="tcp")])))
st, j = cu.j("get", "/api/servers/%d/mc/info" % sid); ck("info shows address port", st == 200 and j["installed"] and j["ports"][0]["public"] == 30001, (st, j))
for bad in (dict(op="nope"), dict(op="rm", args=dict(path="../etc")), dict(op="read", args=dict(path="a;b")), dict(op="plugin_install", args=dict(url="https://evil.com/a.jar", name="a.jar")), dict(op="plugin_install", args=dict(url="https://cdn.modrinth.com/data/x/a.jar", name="../a.jar")), dict(op="cmd", args=dict(cmd="")), dict(op="write", args=dict(path="a.txt", data_b64="!!"))):
    st, j = cu.j("post", "/api/servers/%d/mc" % sid, bad); ck("rejects %s" % json.dumps(bad)[:60], st == 400, (st, j))
st, j = ca.j("post", "/api/servers/%d/mc" % sid, dict(op="status")); ck("not someone else's server", st == 404, (st, j))
st, j = cu.j("post", "/api/servers/%d/mc" % sid, dict(op="ls", args=dict(path="plugins"))); cid = j.get("id"); ck("queued", st == 200 and cid, (st, j))
seen = []
def run(args, input=None, timeout=0):
    if input: seen.append(input)
    return 0, "noise\nAXMC_OK\nf\t10\t1.0\tA.jar\n"
w = worker.Worker(cfg, db=db, run=run, sleep=lambda x: None); w.docker_mode = True; w.process_jobs()
st, j = cu.j("get", "/api/servers/%d/mc/%d" % (sid, cid)); ck("result stored", st == 200 and j["status"] == "done" and "A.jar" in j["result"], (st, j))
ck("script was the fixed ls script", any("find" in x and "plugins" in x for x in seen))
def run_err(args, input=None, timeout=0): return 0, "AXMC_ERR Folder not found\n"
st, j = cu.j("post", "/api/servers/%d/mc" % sid, dict(op="ls", args=dict(path="nope"))); w = worker.Worker(cfg, db=db, run=run_err, sleep=lambda x: None); w.docker_mode = True; w.process_jobs()
st, j = cu.j("get", "/api/servers/%d/mc/%d" % (sid, j["id"])); ck("error surfaced", j["status"] == "failed" and "Folder not found" in j["error"], j)
for op, a in [("status", {}), ("ls", {"path": "plugins"}), ("read", {"path": "server.properties"}), ("write", {"path": "a.txt", "data_b64": "aGk="}), ("playit_install", {}), ("cmd", {"cmd": "say hi"}), ("plugin_install", {"url": "https://cdn.modrinth.com/data/abc/versions/x/p.jar", "name": "p.jar"}), ("rename", {"path": "a", "to": "b"})]:
    r = subprocess.run(["sh", "-n"], input=mc_ops.build(op, a), text=True, capture_output=True); ck("sh -n " + op, r.returncode == 0, r.stderr)

# ---- fast lane: the main worker leaves Minecraft panel jobs to the mc lane, and the other way round ----
st, j = cu.j("post", "/api/servers/%d/mc" % sid, dict(op="status")); lane_cid = j["id"]
ran = []
def run_l(args, input=None, timeout=0): ran.append(1); return 0, "AXMC_OK\nSTATE active\n"
wm = worker.Worker(cfg, db=db, run=run_l, sleep=lambda x: None); wm.docker_mode = True; wm.lane = "main"; wm.process_jobs()
ck("main lane does not take mc jobs", db.execute("SELECT status FROM mc_cmds WHERE id=?", (lane_cid,)).fetchone()[0] == "queued" and not ran)
wl = worker.Worker(cfg, db=db, run=run_l, sleep=lambda x: None); wl.docker_mode = True; wl.lane = "mc"; wl.process_jobs()
ck("mc lane takes it", db.execute("SELECT status FROM mc_cmds WHERE id=?", (lane_cid,)).fetchone()[0] == "done" and ran)
# ---- a 400 KB file must get through (global body limit is 256 KB) ----
import base64
big = base64.b64encode(b"x" * (390 * 1024)).decode()
st, j = cu.j("post", "/api/servers/%d/mc" % sid, dict(op="write", args=dict(path="big.txt", data_b64=big))); ck("390 KB write accepted", st == 200, (st, str(j)[:120]))
st, j = cu.j("post", "/api/servers/%d/mc" % sid, dict(op="write", args=dict(path="huge.txt", data_b64=base64.b64encode(b"x" * (450 * 1024)).decode()))); ck("450 KB write refused", st in (400, 413), (st, str(j)[:120]))
# ---- backups + plugin switch ----
for op, a in [("backups", {}), ("backup_create", {}), ("backup_restore", {"name": "mc-20261225-101500.tar.gz"}), ("backup_delete", {"name": "mc-20261225-101500.tar.gz"}), ("plugin_remove", {"name": "x.jar.disabled"})]:
    st, j = cu.j("post", "/api/servers/%d/mc" % sid, dict(op=op, args=a)); ck("accepts " + op, st == 200, (st, j))
for bad in (dict(op="backup_restore", args=dict(name="../../etc/passwd")), dict(op="backup_delete", args=dict(name="mc-1.tar.gz")), dict(op="plugin_remove", args=dict(name="x.sh"))):
    st, j = cu.j("post", "/api/servers/%d/mc" % sid, bad); ck("rejects %s" % json.dumps(bad)[:60], st == 400, (st, j))

print("minecraft panel tests: %d passed, %d failed" % (P, F)); sys.exit(1 if F else 0)
