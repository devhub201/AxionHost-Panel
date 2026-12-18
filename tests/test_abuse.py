import os, sys, tempfile, json, time
os.environ.pop("AXION_PAID_MODE", None)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import core, worker
P = F = 0
def ck(n, c, x=""):
    global P, F
    if c: P += 1
    else: F += 1; print("FAIL", n, x)
d = tempfile.mkdtemp(); cfg = core.load_config(os.path.join(d, "n.json")); cfg.update(db_path=os.path.join(d, "p.db"), backend="lxd")
db = core.connect(cfg["db_path"]); core.init_db(db)
sent = []
def fake(args, input=None, timeout=0):
    if args[:1] == ["sh"] and input: sent.append(input)
    return 0, ""
w = worker.Worker(cfg, db=db, run=fake, sleep=lambda x: None)
w.sync_abuse(); ck("smtp rule installed by default", sent and "--dport 25" in sent[-1] and "axp-abuse-smtp" in sent[-1] and "REJECT" in sent[-1], sent)
db.execute("UPDATE settings SET v='0' WHERE k='block_smtp'") if db.execute("SELECT 1 FROM settings WHERE k='block_smtp'").fetchone() else db.execute("INSERT INTO settings(k,v) VALUES('block_smtp','0')")
w.sync_abuse(); ck("rule removed when turned off", "--dport 25" not in sent[-1] and "grep axp-abuse" in sent[-1], sent[-1])
w.sync_abuse(); n = len(sent); w.sync_abuse(); ck("unchanged not re-sent", len(sent) == n)
print("abuse tests: %d passed, %d failed" % (P, F)); sys.exit(1 if F else 0)
