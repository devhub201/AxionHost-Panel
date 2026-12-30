import os, sys, tempfile, json, re, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import core, worker, ops, apps_catalog as ac
P = F = 0
def ck(n, c, x=""):
    global P, F
    if c: P += 1
    else: F += 1; print("FAIL", n, x)
def mk():
    d = tempfile.mkdtemp(); cfg = core.load_config(os.path.join(d, "n.json")); cfg.update(db_path=os.path.join(d, "p.db"), backend="docker")
    import app as appmod; db = appmod.create_app(cfg, None).db
    uid = db.execute("INSERT INTO users(email,username,pw_hash,created_at) VALUES('a@b.c','a','x',1)").lastrowid
    nid = db.execute("SELECT id FROM nodes LIMIT 1").fetchone()["id"]; db.execute("UPDATE nodes SET host='203.0.113.9' WHERE id=?", (nid,))
    return cfg, db, uid, nid
def server(db, uid, nid, name, ram=4096, disk=40, status="running"):
    cols = {r[1] for r in db.execute("PRAGMA table_info(servers)")}
    base = dict(user_id=uid, node_id=nid, name=name, container=name, status=status, type="container", plan_key="x", plan_name="x", image_key="x", lxc_image="x", price=0, expires_at=9999999999, cpu=2, ram=ram, disk=disk, deleted=0, created_at=1)
    base = {k: v for k, v in base.items() if k in cols}
    return db.execute("INSERT INTO servers(%s) VALUES(%s)" % (",".join(base), ",".join("?" * len(base))), list(base.values())).lastrowid
# ---- atyro dedicated IPv4 (command is parsed, never run as shell)
_cmd = "curl -fsSL http://203.0.113.5:8443/api/v1/deployments/f926935c-8c5d-47c6-b3ac-0d93ad05fff2/install.sh | sudo bash -s -- --controller http://203.0.113.5:8443 --token atyro_enr_TESTTOKEN0123456789abcdef --adapter vps_linux"
_u, _c, _t = ac.parse_atyro(_cmd); ck("atyro parse", _c == "http://203.0.113.5:8443" and _t.startswith("atyro_enr_") and _u.endswith("/install.sh"))
for _bad in ("rm -rf /", _cmd.replace("--controller http://203.0.113.5:8443", "--controller http://evil.example:8443"), _cmd + "; id"):
    try: ac.parse_atyro(_bad); ck("atyro bad rejected: " + _bad[:20], _bad.endswith("; id"))
    except ValueError: ck("atyro bad rejected", True)
ck("atyro token never in public view", "TESTTOKEN" not in json.dumps(ac.public_view(ac.BY_ID["atyro"])))
# ---- catalog
ck("19 apps", len(ac.APPS) >= 19)
for a in ac.APPS:
    r = subprocess.run(["bash", "-n"], input=a["script"], text=True, capture_output=True); ck("bash -n " + a["id"], r.returncode == 0, r.stderr)
    ck("public view hides script", "script" not in ac.public_view(a))
r = subprocess.run(["bash", "-n"], input=ac.ptero_script(), text=True, capture_output=True); ck("bash -n ptero installer", r.returncode == 0, r.stderr)
ck("env quoting", "export AX_X='a b; rm -rf /'" in ac.env_text({"x": "a b; rm -rf /"}) and "$(" not in ac.env_text({"x": "ok"}))
ck("env drops bad keys", "BAD" not in ac.env_text({"bad key": "1", "Bad": "2"}))
q = ac.env_text({"x": "it's $(id) `id`"}); out = subprocess.run(["bash", "-c", q + 'printf %s "$AX_X"'], capture_output=True, text=True).stdout
ck("env value is data, never code", out == "it's $(id) `id`", out)
try: ac.clean(ac.BY_ID["ptero"], {"mode": "direct", "email": "bad", "username": "x", "password": "Abcdefg1"}); ck("bad email rejected", False)
except ValueError: ck("bad email rejected", True)
pub, sec, gen = ac.clean(ac.BY_ID["ptero"], {"mode": "direct", "email": "a@b.co", "username": "admin", "password": ""})
ck("generated password kept secret", "password" not in pub and "password" in gen and len(gen["password"]) >= 12)
# ---- ops rules
cfg, db, uid, nid = mk(); sid = server(db, uid, nid, "axp-1-aaaaaa")
_ta = ops.app_install(db, uid, sid, "atyro", {"cmd": _cmd}, "", cfg["secret_key"]); _row = db.execute("SELECT params,params_enc FROM app_tasks WHERE id=?", (_ta["task"],)).fetchone()
ck("atyro token not stored in clear", "TESTTOKEN" not in _row["params"] and "TESTTOKEN" not in _row["params_enc"] and "203.0.113.5" in _row["params"])
db.execute("UPDATE app_tasks SET status='done',hidden=1 WHERE id=?", (_ta["task"],))
t = ops.app_install(db, uid, sid, "nginx", {}, "", cfg["secret_key"]); ck("nginx queued", t and db.execute("SELECT status FROM app_tasks WHERE id=?", (t["task"],)).fetchone()[0] == "queued", t)
try: ops.app_install(db, uid, sid, "redis", {}, "", cfg["secret_key"]); ck("one install at a time", False)
except ops.OpError: ck("one install at a time", True)
try: ops.app_install(db, uid, sid, "nope", {}, "", cfg["secret_key"]); ck("unknown app", False)
except ops.OpError: ck("unknown app", True)
small = server(db, uid, nid, "axp-1-bbbbbb", ram=1)
try: ops.app_install(db, uid, small, "ptero", {"mode": "direct", "email": "a@b.co", "username": "admin"}, "", cfg["secret_key"]); ck("ptero needs RAM", False)
except ops.OpError: ck("ptero needs RAM", True)
stopped = server(db, uid, nid, "axp-1-cccccc", status="stopped")
try: ops.app_install(db, uid, stopped, "nginx", {}, "", cfg["secret_key"]); ck("must be running", False)
except ops.OpError: ck("must be running", True)
st = ops.app_state(db, uid, sid); ck("state lists catalog and task", len(st["catalog"]) >= 19 and len(st["tasks"]) == 1 and st["enabled"])
# ---- worker launch + poll with a fake VPS
cfg, db, uid, nid = mk(); sid = server(db, uid, nid, "axp-1-dddddd"); scripts = []
state = {"log": "", "rc": "run"}
def run(args, input=None, timeout=0):
    if input is not None:
        if "AXSTARTED" in input: scripts.append(input); return 0, "AXSTARTED\n"
        return 0, ("%s\nAXRC=%s\n" % (state["log"], state["rc"]))
    return 0, ""
w = worker.Worker(cfg, db=db, run=run, sleep=lambda x: None); w.docker_mode = True
ops.app_install(db, uid, sid, "ptero", {"mode": "direct", "email": "a@b.co", "username": "admin", "password": "Secret-pass-1", "tz": "UTC", "wings": True}, "", cfg["secret_key"])
tid = db.execute("SELECT id FROM app_tasks").fetchone()[0]
ck("secret stored encrypted only", "Secret-pass-1" not in json.dumps(dict(db.execute("SELECT * FROM app_tasks").fetchone())))
w.process_jobs(); row = db.execute("SELECT * FROM app_tasks WHERE id=?", (tid,)).fetchone()
ck("launched -> running", row["status"] == "running", dict(row)); ck("secret blob cleared", row["params_enc"] == "")
ck("script sources the env file by absolute path", ". /root/.axapp/%d.env" % tid in scripts[0])
ck("script carries the password only to the VPS", scripts and "Secret-pass-1" in scripts[0] and "AX_TASK" in scripts[0])
fw = db.execute("SELECT public_port,target_port FROM port_forwards").fetchall(); ck("ptero forwards ports", len(fw) >= 4, [tuple(x) for x in fw])
ck("game/api ports map public==inner", all(x[0] == x[1] for x in fw if x[1] != 80))
state.update(log="AXP 40 Installing panel\nsome line", rc="run"); w.sync_apps(); row = db.execute("SELECT * FROM app_tasks WHERE id=?", (tid,)).fetchone()
ck("progress parsed", row["progress"] == 40 and row["step"] == "Installing panel", dict(row))
state.update(log="AXP 100 Done\nAXRES panel_user=admin\nAXRES token=SECRETTOKEN", rc="0"); w.sync_apps(); row = db.execute("SELECT * FROM app_tasks WHERE id=?", (tid,)).fetchone()
ck("done + result", row["status"] == "done" and json.loads(row["result"]).get("panel_user") == "admin", dict(row)); ck("AXRES not kept in log", "SECRETTOKEN" not in row["log"])
sid2 = server(db, uid, nid, "axp-1-eeeeee"); ops.app_install(db, uid, sid2, "nginx", {}, "", cfg["secret_key"]); w.process_jobs()
state.update(log="AXP 50 x\nAXERR apt failed", rc="1"); w.sync_apps(); r2 = db.execute("SELECT * FROM app_tasks WHERE server_id=?", (sid2,)).fetchone()
ck("failure surfaced", r2["status"] == "failed" and "apt failed" in r2["error"], dict(r2))
state.update(log="AXP 100 ok", rc="0"); sid3 = server(db, uid, nid, "axp-1-ffffff"); ops.app_install(db, uid, sid3, "nginx", {}, "", cfg["secret_key"]); w.process_jobs(); w.sync_apps()
r3 = db.execute("SELECT * FROM app_tasks WHERE server_id=?", (sid3,)).fetchone(); ck("web port auto-forwarded", r3["status"] == "done" and json.loads(r3["ports"])[0]["target"] == 80, dict(r3))
# ---- API
import app as appmod
c = appmod.create_app(cfg, None).test_client() if False else None
print("apps tests: %d passed, %d failed" % (P, F)); sys.exit(1 if F else 0)
