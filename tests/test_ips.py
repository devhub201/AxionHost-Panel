import os, sys, tempfile, re, time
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
# parsing
ck("single", ops.ip_parse("203.0.113.10") == ["203.0.113.10"])
ck("short range", ops.ip_parse("203.0.113.10-12") == ["203.0.113.10", "203.0.113.11", "203.0.113.12"])
ck("full range", len(ops.ip_parse("203.0.113.10-203.0.113.20")) == 11)
ck("cidr hosts", len(ops.ip_parse("203.0.113.0/29")) == 6)
for bad in ("999.1.1.1", "abc", "127.0.0.1", "224.0.0.1", "203.0.113.0/16", "203.0.113.20-10", "0.0.0.0"):
    try: ops.ip_parse(bad); ck("reject " + bad, False)
    except ops.OpError: ck("reject " + bad, True)
# API
st, j = cu.j("get", "/api/admin/ips"); ck("customer blocked", st in (401, 403), st)
st, j = ca.j("post", "/api/admin/ips", dict(node=nid, spec="203.0.113.10-12")); ck("add range", st == 200 and j.get("added") == 3, (st, j))
st, j = ca.j("post", "/api/admin/ips", dict(node=nid, spec="203.0.113.10")); ck("duplicate refused", st == 400, (st, j))
st, j = ca.j("get", "/api/admin/ips?node=%d" % nid); ck("list", st == 200 and len(j["rows"]) == 3, j)
ids = [r["id"] for r in j["rows"]]
plan = db.execute("SELECT * FROM plans WHERE enabled=1 ORDER BY sort LIMIT 1").fetchone(); img = db.execute("SELECT * FROM images WHERE enabled=1 ORDER BY sort LIMIT 1").fetchone()
st, j = ca.j("post", "/api/admin/vps", dict(user="cust@x.com", plan=plan["key"], node=nid, image=img["key"], name="ipvps", days=30, public_ip=str(ids[0])))
ck("give VPS with IP", st == 200, (st, j)); sid = j.get("id")
ck("IP assigned", db.execute("SELECT server_id FROM ips WHERE id=?", (ids[0],)).fetchone()[0] == sid)
st, j = ca.j("post", "/api/admin/vps", dict(user="cust@x.com", plan=plan["key"], node=nid, image=img["key"], name="other", public_ip=str(ids[0]))); ck("taken IP refused", st == 400, (st, j))
st, j = ca.j("post", "/api/admin/vps", dict(user="cust@x.com", plan=plan["key"], node=nid, image=img["key"], name="autoip", public_ip="auto")); ck("auto IP", st == 200, (st, j)); sid2 = j.get("id")
ck("auto took next free", db.execute("SELECT server_id FROM ips WHERE id=?", (ids[1],)).fetchone()[0] == sid2)
st, j = cu.j("get", "/api/servers"); ck("customer sees public_ip + ssh", st == 200 and any(x["public_ip"] == "203.0.113.10" and x["ssh"] == "ssh root@203.0.113.10" for x in j["servers"]), j)
st, j = ca.j("post", "/api/admin/ips/delete", dict(id=ids[0])); ck("cannot remove assigned", st == 400, (st, j))
st, j = ca.j("post", "/api/admin/ips/assign", dict(id=ids[2], server=sid)); ck("one IP per VPS", st == 400, (st, j))
# worker script
sent = []
def fake(args, input=None, timeout=0):
    if args[:1] == ["sh"] and input: sent.append(input); return 0, "ADDED 203.0.113.10\nHAD 203.0.113.11\n"
    return 0, ""
p1 = db.execute("SELECT ssh_port FROM servers WHERE id=?", (sid,)).fetchone()[0]; p2 = db.execute("SELECT ssh_port FROM servers WHERE id=?", (sid2,)).fetchone()[0]
w = worker.Worker(cfg, db=core.connect(cfg["db_path"]), run=fake, sleep=lambda x: None)
w.sync_ips(force=True)
sc = sent[-1] if sent else ""
ck("script binds IP", "ip addr add 203.0.113.10/32" in sc, sc)
ck("script redirects 22 to ssh port", "-d 203.0.113.10 -p tcp --dport 22" in sc and "--to-ports %d" % p1 in sc, sc)
ck("second VPS too", "--to-ports %d" % p2 in sc)
ck("cleans old rules first", "grep axp-ip-" in sc)
# full 1:1 NAT: with the VPS's LXD address known, the IP takes every port and is the VPS's outgoing address
db2 = core.connect(cfg["db_path"]); cn = db2.execute("SELECT container FROM servers WHERE id=?", (sid,)).fetchone()[0]
def fake_lxd(args, input=None, timeout=0):
    if args[:1] == ["sh"] and input: sent.append(input); return 0, "ADDED 203.0.113.10\n"
    if "list" in args: return 0, "10.9.8.7 (eth0)\n"
    return 0, ""
w2 = worker.Worker(cfg, db=db2, run=fake_lxd, sleep=lambda x: None); w2.docker_mode = False; w2.sync_ips(force=True); sc2 = sent[-1]
ck("full NAT: DNAT every port to the VPS", "-d 203.0.113.10 -m comment --comment axp-ip-%d -j DNAT --to-destination 10.9.8.7" % ids[0] in sc2, sc2)
ck("full NAT: SNAT so the VPS leaves with its IP", "-s 10.9.8.7 $O -m comment --comment axp-ip-%d -j SNAT --to-source 203.0.113.10" % ids[0] in sc2 and "ip rule add from 10.9.8.7 table" in sc2)
ck("full NAT: forward accepted + old rules cleaned", "iptables -I FORWARD -d 10.9.8.7" in sc2 and "iptables -S FORWARD | grep axp-ip-" in sc2 and "iptables -t nat -S POSTROUTING | grep axp-ip-" in sc2)
import subprocess as _sp
ck("full NAT script is valid shell", _sp.run(["sh", "-n"], input=sc2, text=True, capture_output=True).returncode == 0)
ck("full NAT: no port-22-only rule for that VPS", "-d 203.0.113.10 -p tcp --dport 22" not in sc2)
db2.execute("UPDATE settings SET v='0' WHERE k='ip_full_nat'"); db2.execute("INSERT OR IGNORE INTO settings(k,v) VALUES('ip_full_nat','0')"); w2.sync_ips(force=True)
ck("setting off -> back to port 22 only", "-d 203.0.113.10 -p tcp --dport 22" in sent[-1] and "DNAT --to-destination 10.9.8.7" not in sent[-1])
ck("bound recorded", db.execute("SELECT bound FROM ips WHERE ip='203.0.113.10'").fetchone()[0] == 1 and db.execute("SELECT bound FROM ips WHERE ip='203.0.113.11'").fetchone()[0] == 0)
n0 = len(sent); w.sync_ips(); ck("unchanged -> not re-sent", len(sent) == n0)
# unassign / remove
st, j = ca.j("post", "/api/admin/ips/unassign", dict(id=ids[0])); ck("unassign", st == 200, (st, j))
w.sync_ips(force=True); ck("address removed after unassign", "ip addr del 203.0.113.10/32" in sent[-1], sent[-1])
st, j = ca.j("post", "/api/admin/ips/delete", dict(id=ids[2])); ck("remove free IP", st == 200, (st, j)); ck("row gone", not db.execute("SELECT 1 FROM ips WHERE id=?", (ids[2],)).fetchone())
# delete VPS frees the IP
db.execute("UPDATE servers SET deleted=1 WHERE id=?", (sid2,)); db.execute("UPDATE ips SET server_id=NULL WHERE server_id=?", (sid2,))
st, j = ca.j("get", "/api/admin/ips?node=%d" % nid); ck("free after delete", all(not r["server_id"] for r in j["rows"]), j)
print("test_ips: %d passed, %d failed" % (P, F)); sys.exit(1 if F else 0)
