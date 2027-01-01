"""AxionHost Panel — core: config, database, security helpers, BOLTs ledger.
Original code. Shared by the web app (app.py) and the worker (worker.py)."""
import os as _os
for _p in ("/snap/bin", "/usr/local/bin", "/usr/local/sbin", "/usr/sbin", "/sbin"):      # systemd gives services a short PATH; LXD's `lxc` lives in /snap/bin
    if _p not in _os.environ.get("PATH", "").split(":"): _os.environ["PATH"] = _os.environ.get("PATH", "/usr/bin:/bin") + ":" + _p

import threading, base64, hashlib, hmac, json, os, re, secrets, sqlite3, time
from contextlib import contextmanager

PANEL_VERSION = "1.0.0"
HERE = os.path.dirname(os.path.abspath(__file__))

DEFAULT_CONFIG = {
    "secret_key": "", "base_url": "http://localhost:8080", "db_path": "panel.db",
    "bot_db_path": "", "host": "127.0.0.1", "port": 8080, "cookie_secure": False,
    "discord_client_id": "", "discord_client_secret": "", "discord_guild_id": "",
    "discord_bot_token": "", "google_client_id": "", "google_client_secret": "",
    "owner_discord_id": "",
    "trusted_proxy": "none", "ssh_port_start": 20000, "ssh_port_end": 29999, "lxc_storage_pool": "default",
    "backend": "lxd", "docker_enforce_disk": "auto", "docker_lxcfs": "auto",
}
DEFAULT_SETTINGS = {
    "site_name": "AxionHost", "discord_invite": "", "announcement": "", "festival_mode": "auto",
    "maintenance": "0", "registration_open": "1", "email_signup": "1",
    "bolts_per_invite": "200", "referral_new": "25", "referral_reward": "100", "referral_max": "50", "snapshots_per_server": "2", "ports_per_server": "8", "port_range": "30000-39999", "abuse_cpu_pct": "95", "block_smtp": "1", "abuse_minutes": "20", "abuse_action": "alert", "node_disk_alert_pct": "10", "node_load_factor": "1.5", "daily_bolts": "50", "booster_bonus": "500", "apps_on": "1", "ip_full_nat": "1", "boost_on": "1", "boost_bolts": "150", "boost_hours": "24", "boost_cpu": "1", "boost_ram": "1", "booster_perk": "1", "free_cpu_pct": "60", "free_cpu_shares": "512", "free_io_weight": "300",
    "paid_mode": "1", "nested_virt": "1", "signup_bonus": "0", "max_servers_per_user": "3", "grace_days": "3",
    "delete_after_days": "7", "billing_days": "30", "refund_on_fail": "1", "auto_quota_guard": "1",
    "min_password": "8", "invite_min_age_days": "3", "maintenance_pages": "", "maintenance_msg": "",
}

def load_config(path=None):
    path = path or os.environ.get("AXION_PANEL_CONFIG") or os.path.join(HERE, "config.panel.json")
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            cfg.update(json.load(f))
    for k in list(cfg):
        v = os.environ.get("AXP_" + k.upper())
        if v not in (None, ""):
            cfg[k] = type(DEFAULT_CONFIG[k])(v) if not isinstance(DEFAULT_CONFIG[k], bool) else v.lower() in ("1", "true", "yes")
    if not cfg["secret_key"]:
        kp = os.path.join(os.path.dirname(os.path.abspath(path)), ".panel_secret")
        if os.path.exists(kp):
            cfg["secret_key"] = open(kp).read().strip()
        else:
            cfg["secret_key"] = secrets.token_hex(32)
            try:
                with open(kp, "w") as f: f.write(cfg["secret_key"])
                os.chmod(kp, 0o600)
            except OSError: pass
    return cfg

# ---------------- database ----------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, email TEXT UNIQUE, pw_hash TEXT,
  discord_id TEXT UNIQUE, discord_name TEXT, discord_avatar TEXT, google_sub TEXT UNIQUE, google_email TEXT,
  bolts INTEGER NOT NULL DEFAULT 0, role TEXT NOT NULL DEFAULT 'user', banned INTEGER NOT NULL DEFAULT 0,
  ban_reason TEXT DEFAULT '', created_at INTEGER NOT NULL, last_login INTEGER, last_daily INTEGER DEFAULT 0,
  credited_invites INTEGER NOT NULL DEFAULT 0, booster_paid INTEGER NOT NULL DEFAULT 0, lifetime_earned INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, csrf TEXT NOT NULL,
  created INTEGER NOT NULL, expires INTEGER NOT NULL, ip TEXT, ua TEXT);
CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, delta INTEGER NOT NULL,
  balance INTEGER NOT NULL, reason TEXT NOT NULL, ref TEXT DEFAULT '', created INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS ix_ledger_user ON ledger(user_id, id);
CREATE TABLE IF NOT EXISTS plans(key TEXT PRIMARY KEY, name TEXT NOT NULL, bolts INTEGER NOT NULL, invites INTEGER NOT NULL DEFAULT 0,
  cpu INTEGER NOT NULL, ram INTEGER NOT NULL, disk INTEGER NOT NULL, type TEXT NOT NULL DEFAULT 'container',
  blurb TEXT DEFAULT '', stock INTEGER NOT NULL DEFAULT -1, enabled INTEGER NOT NULL DEFAULT 1, sort INTEGER NOT NULL DEFAULT 0, sale_pct INTEGER NOT NULL DEFAULT 0, sale_until INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS nodes(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, location TEXT DEFAULT '', flag TEXT DEFAULT '',
  host TEXT DEFAULT '', lxc_remote TEXT DEFAULT '', max_servers INTEGER NOT NULL DEFAULT 50, enabled INTEGER NOT NULL DEFAULT 1, listen TEXT NOT NULL DEFAULT '0.0.0.0',
  transport TEXT NOT NULL DEFAULT 'local', ssh_host TEXT DEFAULT '', ssh_port INTEGER DEFAULT 22, ssh_user TEXT DEFAULT 'root', ssh_pass_enc TEXT DEFAULT '', direct_ssh INTEGER NOT NULL DEFAULT 1,
  cpu_total INTEGER, ram_total INTEGER, disk_total INTEGER, disk_free INTEGER, load1 REAL, health TEXT NOT NULL DEFAULT 'unknown', health_note TEXT DEFAULT '', seen_at INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS images(key TEXT PRIMARY KEY, label TEXT NOT NULL, lxc_image TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, sort INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS servers(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, plan_key TEXT NOT NULL, plan_name TEXT NOT NULL,
  node_id INTEGER NOT NULL, name TEXT NOT NULL, container TEXT UNIQUE NOT NULL, image_key TEXT NOT NULL, lxc_image TEXT NOT NULL, type TEXT NOT NULL,
  cpu INTEGER, ram INTEGER, disk INTEGER, price INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'provisioning',
  suspended INTEGER NOT NULL DEFAULT 0, suspend_reason TEXT DEFAULT '', ssh_port INTEGER UNIQUE, root_pw_enc TEXT DEFAULT '',
  auto_renew INTEGER NOT NULL DEFAULT 1, created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL, deleted INTEGER NOT NULL DEFAULT 0, note TEXT DEFAULT '', disk_used INTEGER, disk_checked INTEGER, cpu_pct REAL, mem_used INTEGER, stat_at INTEGER);
CREATE INDEX IF NOT EXISTS ix_servers_user ON servers(user_id, deleted);
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT, server_id INTEGER NOT NULL, action TEXT NOT NULL, payload TEXT DEFAULT '{}',
  status TEXT NOT NULL DEFAULT 'queued', result TEXT DEFAULT '', attempts INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL, updated INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS promos(code TEXT PRIMARY KEY, bolts INTEGER NOT NULL, max_uses INTEGER NOT NULL DEFAULT 1, uses INTEGER NOT NULL DEFAULT 0,
  expires INTEGER DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 1, created_by INTEGER, created INTEGER NOT NULL, note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS promo_uses(code TEXT NOT NULL, user_id INTEGER NOT NULL, at INTEGER NOT NULL, PRIMARY KEY(code, user_id));
CREATE TABLE IF NOT EXISTS quests(key TEXT PRIMARY KEY, title TEXT NOT NULL, blurb TEXT DEFAULT '', bolts INTEGER NOT NULL, kind TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS quest_claims(quest_key TEXT NOT NULL, user_id INTEGER NOT NULL, at INTEGER NOT NULL, PRIMARY KEY(quest_key, user_id));
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, actor INTEGER, action TEXT NOT NULL, target TEXT DEFAULT '', detail TEXT DEFAULT '', ip TEXT DEFAULT '', created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS server_tools(server_id INTEGER NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'stopped', url TEXT DEFAULT '', note TEXT DEFAULT '', updated INTEGER DEFAULT 0, PRIMARY KEY(server_id,kind));
CREATE TABLE IF NOT EXISTS notify(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, discord_id TEXT, title TEXT NOT NULL, body TEXT DEFAULT '', kind TEXT DEFAULT 'info',
  created INTEGER NOT NULL, sent INTEGER NOT NULL DEFAULT 0, to_log INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY AUTOINCREMENT, server_id INTEGER NOT NULL, name TEXT NOT NULL, ref TEXT DEFAULT '', size INTEGER, status TEXT NOT NULL DEFAULT 'creating', note TEXT DEFAULT '', created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS port_forwards(id INTEGER PRIMARY KEY AUTOINCREMENT, server_id INTEGER NOT NULL, public_port INTEGER NOT NULL UNIQUE, target_port INTEGER NOT NULL, proto TEXT NOT NULL DEFAULT 'tcp', status TEXT NOT NULL DEFAULT 'active', created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ips(id INTEGER PRIMARY KEY AUTOINCREMENT, node_id INTEGER NOT NULL, ip TEXT NOT NULL UNIQUE, server_id INTEGER, note TEXT DEFAULT '',
  bound INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT 'ok', created INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS ix_ips_node ON ips(node_id, server_id);
CREATE TABLE IF NOT EXISTS boosts(id INTEGER PRIMARY KEY AUTOINCREMENT, server_id INTEGER NOT NULL, user_id INTEGER NOT NULL, cost INTEGER NOT NULL DEFAULT 0, cpu_add INTEGER NOT NULL DEFAULT 0, ram_add INTEGER NOT NULL DEFAULT 0, starts INTEGER NOT NULL, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ssh_keys(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, name TEXT NOT NULL, pub TEXT NOT NULL, fp TEXT NOT NULL, created INTEGER NOT NULL, UNIQUE(user_id, fp));
CREATE TABLE IF NOT EXISTS ip_codes(id INTEGER PRIMARY KEY AUTOINCREMENT, code_hash TEXT NOT NULL UNIQUE, server_id INTEGER, vendor TEXT NOT NULL, payload_enc TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'new', step TEXT DEFAULT '', progress INTEGER NOT NULL DEFAULT 0, ip TEXT DEFAULT '', error TEXT DEFAULT '', claims INTEGER NOT NULL DEFAULT 0, actor INTEGER, created INTEGER NOT NULL, expires INTEGER NOT NULL, updated INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sv_tasks(id INTEGER PRIMARY KEY AUTOINCREMENT, node_id INTEGER NOT NULL, token_enc TEXT DEFAULT '', assign INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL DEFAULT 'queued', progress INTEGER NOT NULL DEFAULT 0, step TEXT DEFAULT '', log TEXT DEFAULT '', result TEXT DEFAULT '{}', error TEXT DEFAULT '', created INTEGER NOT NULL, updated INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ip_links(id INTEGER PRIMARY KEY AUTOINCREMENT, node_id INTEGER NOT NULL, code_hash TEXT NOT NULL UNIQUE, relay_pub TEXT DEFAULT '', relay_ep TEXT DEFAULT '', relay_v4 TEXT DEFAULT '', host_pub TEXT DEFAULT '', created INTEGER NOT NULL, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS mc_cmds(id INTEGER PRIMARY KEY AUTOINCREMENT, server_id INTEGER NOT NULL, user_id INTEGER NOT NULL, op TEXT NOT NULL, args TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'queued', result TEXT DEFAULT '', error TEXT DEFAULT '', created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS app_tasks(id INTEGER PRIMARY KEY AUTOINCREMENT, server_id INTEGER NOT NULL, user_id INTEGER NOT NULL, app TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued', progress INTEGER NOT NULL DEFAULT 0, step TEXT DEFAULT '', log TEXT DEFAULT '', params TEXT DEFAULT '{}', params_enc TEXT DEFAULT '', result TEXT DEFAULT '{}', error TEXT DEFAULT '', ports TEXT DEFAULT '[]', hidden INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL, updated INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS app_tasks_server ON app_tasks(server_id,id);
CREATE TABLE IF NOT EXISTS ping_hist(node_id INTEGER NOT NULL, t INTEGER NOT NULL, ms REAL, PRIMARY KEY(node_id,t));
CREATE TABLE IF NOT EXISTS status_hist(node_id INTEGER NOT NULL, t INTEGER NOT NULL, up INTEGER NOT NULL, PRIMARY KEY(node_id,t));
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, subject TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', server_id INTEGER, created INTEGER NOT NULL, updated INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ticket_msgs(id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER NOT NULL, user_id INTEGER NOT NULL, staff INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL, created INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS ix_tmsg ON ticket_msgs(ticket_id, id);
CREATE TABLE IF NOT EXISTS giveaways(id INTEGER PRIMARY KEY AUTOINCREMENT, channel_id TEXT, message_id TEXT, prize INTEGER NOT NULL, winners INTEGER NOT NULL DEFAULT 1, title TEXT DEFAULT '', host_id INTEGER, ends INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'open', result TEXT DEFAULT '', created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS giveaway_entries(giveaway_id INTEGER NOT NULL, discord_id TEXT NOT NULL, PRIMARY KEY(giveaway_id, discord_id));
CREATE TABLE IF NOT EXISTS stat_hist(server_id INTEGER NOT NULL, t INTEGER NOT NULL, cpu REAL, mem INTEGER, PRIMARY KEY(server_id,t));
CREATE TABLE IF NOT EXISTS invite_credits(invitee_id TEXT PRIMARY KEY, inviter_id TEXT NOT NULL, joined INTEGER NOT NULL, credited INTEGER NOT NULL DEFAULT 0);
"""
SEED_IMAGES = [("ubuntu-22", "Ubuntu 22.04 LTS", "ubuntu:22.04"), ("ubuntu-24", "Ubuntu 24.04 LTS", "ubuntu:24.04"),
               ("debian-12", "Debian 12", "images:debian/12"), ("alma-9", "AlmaLinux 9", "images:almalinux/9"),
               ("alpine", "Alpine 3.20", "images:alpine/3.20")]
SEED_QUESTS = [("link_discord", "Link your Discord", "Connect Discord to your account.", 100, "link_discord"),
               ("set_email", "Add an email + password", "Secure your account with email login.", 50, "set_email"),
               ("first_deploy", "Deploy your first server", "Launch any VPS from the deploy wizard.", 150, "first_deploy")]

def now(): return int(time.time())

def _open(path):
    db = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL"); db.execute("PRAGMA foreign_keys=ON"); db.execute("PRAGMA busy_timeout=30000")
    return db

class DB:
    """One sqlite connection per thread (web threads, long-polling terminal requests and the worker never share a cursor)."""
    def __init__(self, path): self._path, self._l = path, threading.local()
    def _c(self):
        c = getattr(self._l, "c", None)
        if c is None: c = self._l.c = _open(self._path)
        return c
    def __getattr__(self, name): return getattr(self._c(), name)

def connect(path): return DB(path)

@contextmanager
def tx(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
        db.execute("COMMIT")
    except BaseException:
        # SQLite may already have rolled the transaction back itself (disk I/O error, disk full, busy). A second ROLLBACK
        # then raises "no transaction is active" and would hide the real error, so only roll back when one is open.
        try:
            if db.in_transaction: db.execute("ROLLBACK")
        except sqlite3.Error: pass
        raise

def init_db(db):
    db.executescript(SCHEMA)
    cols = {r[1] for r in db.execute("PRAGMA table_info(servers)")}          # migrate older databases
    for c in ("disk_used", "disk_checked"):
        if c not in cols: db.execute("ALTER TABLE servers ADD COLUMN %s INTEGER" % c)
    for tbl, add in (("nodes", (("listen", "TEXT NOT NULL DEFAULT '0.0.0.0'"), ("transport", "TEXT NOT NULL DEFAULT 'local'"), ("ssh_host", "TEXT DEFAULT ''"), ("ssh_port", "INTEGER DEFAULT 22"),
                                  ("ssh_user", "TEXT DEFAULT 'root'"), ("ssh_pass_enc", "TEXT DEFAULT ''"), ("direct_ssh", "INTEGER NOT NULL DEFAULT 1"), ("cpu_total", "INTEGER"), ("ram_total", "INTEGER"),
                                  ("disk_total", "INTEGER"), ("disk_free", "INTEGER"), ("load1", "REAL"), ("health", "TEXT NOT NULL DEFAULT 'unknown'"), ("health_note", "TEXT DEFAULT ''"), ("seen_at", "INTEGER DEFAULT 0"))),
                     ("servers", (("ports_limit", "INTEGER"), ("cpu_pct", "REAL"), ("mem_used", "INTEGER"), ("stat_at", "INTEGER"), ("abuse_streak", "INTEGER NOT NULL DEFAULT 0"), ("abuse_flag", "INTEGER NOT NULL DEFAULT 0"), ("prov_step", "INTEGER"), ("perf_sig", "TEXT DEFAULT ''"), ("nested_state", "TEXT DEFAULT ''"), ("pw_login", "INTEGER NOT NULL DEFAULT 1"))),
                     ("users", (("ref_code", "TEXT"), ("referred_by", "INTEGER"), ("ref_paid", "INTEGER NOT NULL DEFAULT 0"), ("discord_boosting", "INTEGER NOT NULL DEFAULT 0"))),
                     ("nodes", (("alert_state", "TEXT NOT NULL DEFAULT ''"), ("key_auth", "INTEGER NOT NULL DEFAULT 0"), ("enroll_id", "TEXT DEFAULT ''"), ("enroll_hash", "TEXT DEFAULT ''"), ("enroll_expires", "INTEGER DEFAULT 0"), ("engine", "TEXT DEFAULT ''"), ("enroll_state", "TEXT DEFAULT ''"), ("ping_ms", "REAL"), ("pub_ip", "TEXT DEFAULT ''")))):
        have = {r[1] for r in db.execute("PRAGMA table_info(%s)" % tbl)}
        for col, typ in add:
            if col not in have: db.execute("ALTER TABLE %s ADD COLUMN %s %s" % (tbl, col, typ))
    with tx(db):
        for k, v in DEFAULT_SETTINGS.items():
            db.execute("INSERT OR IGNORE INTO settings(k,v) VALUES(?,?)", (k, v))
        if not db.execute("SELECT 1 FROM plans LIMIT 1").fetchone():
            seed = os.path.join(HERE, "plans.seed.json")
            if os.path.exists(seed):
                d = json.load(open(seed, encoding="utf-8"))
                if d.get("bolts_per_invite"):
                    db.execute("UPDATE settings SET v=? WHERE k='bolts_per_invite'", (str(d["bolts_per_invite"]),))
                for i, p in enumerate(d["plans"]):
                    db.execute("INSERT INTO plans(key,name,bolts,invites,cpu,ram,disk,type,blurb,sort) VALUES(?,?,?,?,?,?,?,?,?,?)",
                               (p["key"], p["name"], p["bolts"], p.get("invites", 0), p["cpu"], p["ram"], p["disk"], p.get("type", "container"), p.get("blurb", ""), i))
        if not db.execute("SELECT 1 FROM images LIMIT 1").fetchone():
            for i, (k, l, im) in enumerate(SEED_IMAGES):
                db.execute("INSERT INTO images(key,label,lxc_image,sort) VALUES(?,?,?,?)", (k, l, im, i))
        if not db.execute("SELECT 1 FROM nodes LIMIT 1").fetchone():
            db.execute("INSERT INTO nodes(name,location,flag,host) VALUES('Node 1','India','IN','')")
        if not db.execute("SELECT 1 FROM quests LIMIT 1").fetchone():
            for q in SEED_QUESTS: db.execute("INSERT INTO quests(key,title,blurb,bolts,kind) VALUES(?,?,?,?,?)", q)

def _paid_env():
    v = os.environ.get("AXION_PAID_MODE")
    return v if v in ("0", "1") else None

def get_settings(db):
    s = dict(DEFAULT_SETTINGS)
    for r in db.execute("SELECT k,v FROM settings"): s[r["k"]] = r["v"]
    e = _paid_env()
    if e is not None: s["paid_mode"] = e      # AXION_PAID_MODE=0 only for the legacy BOLTs test-suite
    return s

def paid_mode(db): return get_settings(db).get("paid_mode") == "1"

def geti(s, k):
    try: return int(float(s.get(k, DEFAULT_SETTINGS.get(k, 0))))
    except (TypeError, ValueError): return int(DEFAULT_SETTINGS.get(k, 0) or 0)

# ---------------- security ----------------
def hash_password(pw, n=2**14, r=8, p=1):
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=n, r=r, p=p, dklen=32, maxmem=64 * 1024 * 1024)
    return "scrypt$%d$%d$%d$%s$%s" % (n, r, p, base64.b64encode(salt).decode(), base64.b64encode(h).decode())

def verify_password(pw, stored):
    try:
        alg, n, r, p, salt, h = stored.split("$")
        if alg != "scrypt": return False
        calc = hashlib.scrypt(pw.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32, maxmem=64 * 1024 * 1024)
        return hmac.compare_digest(calc, base64.b64decode(h))
    except Exception:
        return False

def _fernet(secret):
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("axp-enc|" + secret).encode()).digest()))
def enc(secret, text): return _fernet(secret).encrypt(text.encode()).decode()
def dec(secret, tok):
    try: return _fernet(secret).decrypt(tok.encode()).decode()
    except Exception: return ""

def sha(t): return hashlib.sha256(t.encode()).hexdigest()
def gen_password(n=18):
    al = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(al) for _ in range(n))

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,190}\.[A-Za-z]{2,24}$")
NAME_RE = re.compile(r"^[A-Za-z0-9 ._\-]{2,32}$")
CONT_RE = re.compile(r"^axp-[0-9]{1,9}-[a-f0-9]{6}$")
IMG_RE = re.compile(r"^(ubuntu|images|local):[A-Za-z0-9._/\-:]{1,60}$")
DOCKER_IMG_RE = re.compile(r"^[a-z0-9][a-z0-9._\-]{0,40}(:[A-Za-z0-9._\-]{1,40})?$")
REMOTE_RE = re.compile(r"^[A-Za-z0-9_\-]{0,32}$")
IPV4_RE = re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$")
LISTEN_RE = re.compile(r"^(0\.0\.0\.0|\[::\]|\[[0-9A-Fa-f:]{2,39}\]|(\d{1,3}\.){3}\d{1,3})$")   # IPv4, [::] (dual-stack) or [ipv6]

class RateLimiter:
    def __init__(self): self.h = {}
    def hit(self, key, limit, window):
        t = time.time(); arr = [x for x in self.h.get(key, []) if t - x < window]
        if len(arr) >= limit:
            self.h[key] = arr; return False
        arr.append(t); self.h[key] = arr
        if len(self.h) > 20000: self.h = {k: v for k, v in self.h.items() if v and t - v[-1] < window}
        return True

# ---------------- BOLTs ledger ----------------
class Insufficient(Exception): pass

def add_bolts(db, uid, delta, reason, ref="", earned=False):
    """Must run inside tx(). Atomic balance change + ledger row."""
    row = db.execute("SELECT bolts FROM users WHERE id=?", (uid,)).fetchone()
    if not row: raise ValueError("no such user")
    nb = row["bolts"] + int(delta)
    if nb < 0: raise Insufficient("Not enough BOLTs")
    db.execute("UPDATE users SET bolts=?, lifetime_earned=lifetime_earned+? WHERE id=?", (nb, delta if earned and delta > 0 else 0, uid))
    db.execute("INSERT INTO ledger(user_id,delta,balance,reason,ref,created) VALUES(?,?,?,?,?,?)", (uid, int(delta), nb, reason, ref, now()))
    return nb

def node_addr(n):
    """Address people connect to on a node: its shared public IPv4 (Serververse) when it has one, else the node host."""
    try: return (n["pub_ip"] or n["host"] or "") if n else ""
    except (IndexError, KeyError): return (n["host"] or "") if n else ""

def audit(db, actor, action, target="", detail="", ip=""):
    db.execute("INSERT INTO audit(actor,action,target,detail,ip,created) VALUES(?,?,?,?,?,?)", (actor, action, str(target), str(detail)[:500], ip, now()))

def alloc_ssh_port(db, cfg):
    used = {r[0] for r in db.execute("SELECT ssh_port FROM servers WHERE ssh_port IS NOT NULL")}
    for p in range(cfg["ssh_port_start"], cfg["ssh_port_end"] + 1):
        if p not in used: return p
    raise RuntimeError("No free SSH ports")

def sale_active(plan, t=None):
    t = t or now(); p = int(plan["sale_pct"] or 0) if "sale_pct" in plan.keys() else 0
    return p if 0 < p <= 90 and (not plan["sale_until"] or t < plan["sale_until"]) else 0

def plan_price(plan, t=None):
    """What a new deploy costs right now (sale applied). Renewals always bill the regular server price."""
    p = sale_active(plan, t); return max(1, int(round(int(plan["bolts"]) * (100 - p) / 100.0))) if p else int(plan["bolts"])

def create_server_row(db, cfg, user, plan, node, image, name):
    """Debit + insert server + queue deploy job. Run inside tx()."""
    s = get_settings(db)
    cname = "axp-%d-%s" % (user["id"], secrets.token_hex(3))
    t = now()
    pw = gen_password()
    if get_settings(db).get("paid_mode") != "1" and plan_price(plan) > 0: add_bolts(db, user["id"], -plan_price(plan), "Deploy " + plan["name"] + (" (sale -%d%%)" % sale_active(plan) if sale_active(plan) else ""), cname)
    cur = db.execute("""INSERT INTO servers(user_id,plan_key,plan_name,node_id,name,container,image_key,lxc_image,type,cpu,ram,disk,price,status,ssh_port,root_pw_enc,created_at,expires_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'provisioning',?,?,?,?)""",
        (user["id"], plan["key"], plan["name"], node["id"], name, cname, image["key"], image["lxc_image"], plan["type"], plan["cpu"], plan["ram"], plan["disk"],
         plan["bolts"], alloc_ssh_port(db, cfg), enc(cfg["secret_key"], pw), t, t + geti(s, "billing_days") * 86400))
    sid = cur.lastrowid
    db.execute("INSERT INTO jobs(server_id,action,created,updated) VALUES(?,'deploy',?,?)", (sid, t, t))
    return sid

GB = 10 ** 9      # LXD 'size=NGB' limits are decimal gigabytes (what the worker applies)
def disk_info(s):
    """Storage of ONE server: allocated limit (set at creation) vs usage measured by LXD for that instance.
    Never uses host disk numbers. used/free/pct are None when LXD could not report usage."""
    total = int(s["disk"] or 0) * GB; used = s["disk_used"]
    d = dict(total_bytes=total, total_gb=int(s["disk"] or 0), used_bytes=None, free_bytes=None, pct=None, available=False, checked=s["disk_checked"])
    if used is not None and total > 0:
        used = max(0, int(used)); d.update(used_bytes=used, free_bytes=max(0, total - used), pct=min(100.0, round(used * 100.0 / total, 1)), available=True)
    return d
