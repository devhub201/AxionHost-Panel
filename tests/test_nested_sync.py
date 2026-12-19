import os, sys, tempfile, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import core, worker
P = F = 0
def ck(n, c, x=""):
    global P, F
    if c: P += 1
    else: F += 1; print("FAIL", n, x)
def mk(lxc_bin=None, backend="docker"):
    d = tempfile.mkdtemp(); cfg = core.load_config(os.path.join(d, "n.json")); cfg.update(db_path=os.path.join(d, "p.db"), backend=backend)
    if lxc_bin: cfg["lxc_bin"] = lxc_bin
    import app as appmod; db = appmod.create_app(cfg, None).db
    uid = db.execute("INSERT INTO users(email,username,pw_hash,created_at) VALUES('a@b.c','a','x',1)").lastrowid
    nid = db.execute("SELECT id FROM nodes LIMIT 1").fetchone()["id"]
    return cfg, db, uid, nid
def server(db, uid, nid, name):
    cols = {r[1] for r in db.execute("PRAGMA table_info(servers)")}
    base = dict(user_id=uid, node_id=nid, name=name, container=name, status="running", type="container", plan_key="x", plan_name="x", image_key="x", lxc_image="x", price=0, expires_at=9999999999, cpu=1, ram=1, disk=10, deleted=0, created_at=1)
    base = {k: v for k, v in base.items() if k in cols}
    return db.execute("INSERT INTO servers(%s) VALUES(%s)" % (",".join(base), ",".join("?" * len(base))), list(base.values())).lastrowid
# docker engine
cfg, db, uid, nid = mk(); sid = server(db, uid, nid, "axp-1-aaaaaa")
log = []
def run_ok(args, input=None, timeout=0): log.append(args); return 0, ""
w = worker.Worker(cfg, db=db, run=run_ok, sleep=lambda x: None); w.docker_mode = True
w.sync_nested(); ck("docker: kvm present inside -> ok", db.execute("SELECT nested_state FROM servers WHERE id=?", (sid,)).fetchone()[0] == "ok", log[-3:])
def run_inside_missing(args, input=None, timeout=0):
    if args[:2] == ["docker", "exec"]: return 1, ""
    return 0, ""
w = worker.Worker(cfg, db=db, run=run_inside_missing, sleep=lambda x: None); w.docker_mode = True
w.sync_nested(); ck("docker: missing inside -> restart", db.execute("SELECT nested_state FROM servers WHERE id=?", (sid,)).fetchone()[0] == "restart")
def run_host_none(args, input=None, timeout=0): return (1, "") if args[:2] == ["sh", "-c"] else (0, "")
w = worker.Worker(cfg, db=db, run=run_host_none, sleep=lambda x: None); w.docker_mode = True
w.sync_nested(); ck("no /dev/kvm on node -> host", db.execute("SELECT nested_state FROM servers WHERE id=?", (sid,)).fetchone()[0] == "host")
db.execute("INSERT OR REPLACE INTO settings(k,v) VALUES('nested_virt','0')")
w.sync_nested(); ck("nested_virt off -> off", db.execute("SELECT nested_state FROM servers WHERE id=?", (sid,)).fetchone()[0] == "off")
# axlxc engine heals a container that lacks the device
cfg, db, uid, nid = mk("axlxc", "lxd"); sid = server(db, uid, nid, "axp-2-bbbbbb"); calls = []
def run_lxc(args, input=None, timeout=0):
    calls.append(args)
    if "exec" in args: return (1, "") if not any("device" in c for c in calls) else (0, "")
    if "nested" in args: return 0, json.dumps({"kvm_inside": True})
    return 0, ""
w = worker.Worker(cfg, db=db, run=run_lxc, sleep=lambda x: None); w.docker_mode = False
w.sync_nested(); ck("axlxc: attaches /dev/kvm live -> fixed", db.execute("SELECT nested_state FROM servers WHERE id=?", (sid,)).fetchone()[0] == "fixed", calls[-4:])
ck("device add was issued", any("unix-char" in c for c in calls))
# the worker loop must survive a full tick (a missing schedule key once killed every sync)
cfg, db, uid, nid = mk(); w = worker.Worker(cfg, db=db, run=lambda a, input=None, timeout=0: (0, ""), sleep=lambda x: None)
try: w.tick(); w.last = {k: 0 for k in w.last}; w.tick(); ck("tick runs every scheduled sync", True)
except Exception as e: ck("tick runs every scheduled sync", False, repr(e))
print("nested sync tests: %d passed, %d failed" % (P, F)); sys.exit(1 if F else 0)
