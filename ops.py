"""AxionHost Panel — business operations shared by the web app and the Discord bot.
Every function takes a db connection and raises OpError(msg, http_code) on user-facing failure."""
import json, re, secrets, time, ipaddress
import core
from core import now, tx, add_bolts, audit, geti, Insufficient, NAME_RE

class OpError(Exception):
    def __init__(self, msg, code=400): super().__init__(msg); self.msg, self.code = msg, code

def claim_daily(db, uid):
    if core.get_settings(db).get("paid_mode") == "1": raise OpError("Not available", 404)
    s = core.get_settings(db); amt = geti(s, "daily_bolts")
    with tx(db):
        row = db.execute("SELECT last_daily FROM users WHERE id=?", (uid,)).fetchone()
        wait = (row["last_daily"] or 0) + 86400 - now()
        if wait > 0: raise OpError("Come back in %dh %dm" % (wait // 3600, wait % 3600 // 60))
        db.execute("UPDATE users SET last_daily=? WHERE id=?", (now(), uid))
        nb = add_bolts(db, uid, amt, "Daily reward", earned=True)
    return dict(bolts=nb, gained=amt)

def redeem_promo(db, user, code):
    if core.get_settings(db).get("paid_mode") == "1": raise OpError("Not available", 404)
    code = (code or "").strip().upper()[:40]
    if not user["discord_id"]: raise OpError("Link your Discord account first to redeem promo codes", 403)
    if not code: raise OpError("Enter a code")
    with tx(db):
        p = db.execute("SELECT * FROM promos WHERE code=? AND enabled=1", (code,)).fetchone()
        if not p or (p["expires"] and p["expires"] < now()) or p["uses"] >= p["max_uses"]: raise OpError("Invalid or expired code")
        if db.execute("SELECT 1 FROM promo_uses WHERE code=? AND user_id=?", (code, user["id"])).fetchone(): raise OpError("You already used this code")
        db.execute("INSERT INTO promo_uses(code,user_id,at) VALUES(?,?,?)", (code, user["id"], now()))
        db.execute("UPDATE promos SET uses=uses+1 WHERE code=?", (code,))
        nb = add_bolts(db, user["id"], p["bolts"], "Promo " + code, code, earned=True)
    return dict(bolts=nb, gained=p["bolts"])

def quest_done(db, q, u):
    k = q["kind"]
    if k == "link_discord": return bool(u["discord_id"])
    if k == "set_email": return bool(u["email"] and u["pw_hash"])
    if k == "first_deploy": return bool(db.execute("SELECT 1 FROM servers WHERE user_id=?", (u["id"],)).fetchone())
    return False

def list_quests(db, u):
    out = []
    for q in db.execute("SELECT * FROM quests WHERE enabled=1"):
        claimed = bool(db.execute("SELECT 1 FROM quest_claims WHERE quest_key=? AND user_id=?", (q["key"], u["id"])).fetchone())
        out.append(dict(key=q["key"], title=q["title"], blurb=q["blurb"], bolts=q["bolts"], claimed=claimed, ready=(not claimed) and quest_done(db, q, u)))
    return out

def claim_quest(db, u, key):
    if core.get_settings(db).get("paid_mode") == "1": raise OpError("Not available", 404)
    q = db.execute("SELECT * FROM quests WHERE key=? AND enabled=1", (key,)).fetchone()
    if not q: raise OpError("Unknown quest", 404)
    if not quest_done(db, q, u): raise OpError("Quest not completed yet")
    with tx(db):
        if db.execute("SELECT 1 FROM quest_claims WHERE quest_key=? AND user_id=?", (key, u["id"])).fetchone(): raise OpError("Already claimed")
        db.execute("INSERT INTO quest_claims(quest_key,user_id,at) VALUES(?,?,?)", (key, u["id"], now()))
        nb = add_bolts(db, u["id"], q["bolts"], "Quest: " + q["title"], key, earned=True)
    return dict(bolts=nb, gained=q["bolts"])

def pick_node(db, cfg=None):
    """Best node for a new server: enabled, not offline, not full - least loaded first (servers/capacity, then most free disk)."""
    best = None
    for n in db.execute("SELECT * FROM nodes WHERE enabled=1").fetchall():
        if n["health"] == "offline": continue
        c = db.execute("SELECT COUNT(*) FROM servers WHERE node_id=? AND deleted=0", (n["id"],)).fetchone()[0]
        if c >= n["max_servers"]: continue
        key = (c / max(1, n["max_servers"]), -(n["disk_free"] or 0))
        if best is None or key < best[0]: best = (key, n["id"])
    if not best: raise OpError("No node has free capacity right now")
    return best[1]

def ensure_discord_user(db, discord_id, discord_name, discord_avatar=None, ip="bot"):
    """Panel account for a Discord user. Returns (user_row, password_or_None). Created accounts get a random password and a
    login e-mail, are linked to the Discord id (so 'Continue with Discord' works too) and get the normal signup bonus."""
    did = str(discord_id)
    u = db.execute("SELECT * FROM users WHERE discord_id=?", (did,)).fetchone()
    if u:
        if u["banned"]: raise OpError("That user is banned from the panel")
        return u, None
    slug = re.sub(r"[^a-z0-9]", "", (discord_name or "").lower())[:16] or "user"
    name = re.sub(r"[^A-Za-z0-9 ._\-]", "", discord_name or "").strip()[:32] or "user" + secrets.token_hex(2)
    if len(name) < 2: name = "user" + secrets.token_hex(2)
    pw = core.gen_password(14); s = core.get_settings(db)
    with tx(db):
        for _ in range(5):
            email = "%s-%s@axionhost.user" % (slug, secrets.token_hex(2))
            if not db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone(): break
        uid = db.execute("INSERT INTO users(username,email,pw_hash,discord_id,discord_name,discord_avatar,role,created_at) VALUES(?,?,?,?,?,?,'user',?)",
                         (name, email, core.hash_password(pw), did, discord_name, discord_avatar, now())).lastrowid
        if geti(s, "signup_bonus") > 0: add_bolts(db, uid, geti(s, "signup_bonus"), "Welcome bonus", earned=True)
        audit(db, uid, "user.register", uid, "created by staff via discord", ip)
    return db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone(), pw

def admin_deploy(db, cfg, actor, discord_id, discord_name, plan_key, node_id, image_key, name, free=True, ip="bot"):
    """Staff creates a server for a Discord user. Existing account -> reuse it; no account -> create one (caller DMs the login).
    free=True pays the plan price from a ledger-visible staff grant, so renewals still bill the user normally."""
    plan = db.execute("SELECT * FROM plans WHERE key=? AND enabled=1", (plan_key,)).fetchone()
    if not plan: raise OpError("Unknown or disabled plan `%s`" % plan_key)
    img = db.execute("SELECT * FROM images WHERE key=? AND enabled=1", (image_key,)).fetchone() if image_key else db.execute("SELECT * FROM images WHERE enabled=1 ORDER BY sort LIMIT 1").fetchone()
    if not img: raise OpError("Unknown or disabled OS image")
    nid = pick_node(db, cfg) if str(node_id or "auto") == "auto" else int(node_id)
    user, pw = ensure_discord_user(db, discord_id, discord_name)
    try:
        if free and core.get_settings(db).get("paid_mode") != "1":
            with tx(db):
                have = db.execute("SELECT bolts FROM users WHERE id=?", (user["id"],)).fetchone()[0]
                if have < core.plan_price(plan): add_bolts(db, user["id"], core.plan_price(plan) - have, "Staff grant: server %s" % plan["name"], "grant:%s" % actor)
        sid = deploy(db, cfg, dict(user), plan["key"], nid, img["key"], name or (re.sub(r"[^A-Za-z0-9._-]", "", discord_name or "")[:20] or "my") + "-vps", ip, staff=True)
    except OpError:
        raise
    audit(db, actor, "server.admin_deploy", sid, "for user %s%s" % (user["id"], " (new account)" if pw else ""), ip)
    return dict(server_id=sid, user=db.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone(), password=pw, email=user["email"], new=pw is not None)

def custom_plan(c):
    """Admin 'Custom' VPS: the admin types vCPU / RAM (GB) / disk (GB) instead of picking a template plan. Returns a plan-shaped dict (not stored in `plans`)."""
    c = c if isinstance(c, dict) else {}
    try: cpu, ram, disk = int(c.get("cpu")), int(c.get("ram")), int(c.get("disk"))
    except (TypeError, ValueError): raise OpError("Custom plan: vCPU, RAM and disk must be whole numbers")
    if not 1 <= cpu <= 64: raise OpError("Custom plan: vCPU must be 1-64")
    if not 1 <= ram <= 256: raise OpError("Custom plan: RAM must be 1-256 GB")
    if not 1 <= disk <= 4000: raise OpError("Custom plan: disk must be 1-4000 GB")
    return dict(key="custom", name="Custom (%d vCPU, %d GB RAM)" % (cpu, ram), bolts=0, invites=0, cpu=cpu, ram=ram, disk=disk, type="container", blurb="", stock=-1, enabled=1, sort=0, sale_pct=0, sale_until=0)

def deploy(db, cfg, user, plan_key, node_id, image_key, name, ip="", staff=False, custom=None):
    s = core.get_settings(db)
    if s.get("paid_mode") == "1" and not staff: raise OpError("Servers are set up by AxionHost. Contact support to get yours.", 403)
    name = (name or "").strip() or "my-server"
    if not NAME_RE.match(name): raise OpError("Server name: 2-32 letters, numbers, space . _ -")
    with tx(db):
        u = db.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
        plan = custom_plan(custom) if (custom and staff) else db.execute("SELECT * FROM plans WHERE key=? AND enabled=1", (plan_key,)).fetchone()
        if str(node_id) == "auto": node_id = pick_node(db, cfg)
        node = db.execute("SELECT * FROM nodes WHERE id=? AND enabled=1", (node_id,)).fetchone()
        img = db.execute("SELECT * FROM images WHERE key=? AND enabled=1", (image_key,)).fetchone()
        if not (plan and node and img): raise OpError("Pick a valid plan, location and OS")
        if plan["type"] == "vm" and str(cfg.get("backend", "lxd")).lower() in ("docker", "lxc"): raise OpError("This plan is not available on this node")
        if node["health"] == "offline": raise OpError("That location is offline right now. Pick another or try again shortly.")
        lim = geti(s, "max_servers_per_user")
        if not staff and db.execute("SELECT COUNT(*) FROM servers WHERE user_id=? AND deleted=0", (u["id"],)).fetchone()[0] >= lim: raise OpError("Server limit reached (%d)" % lim)
        if db.execute("SELECT COUNT(*) FROM servers WHERE node_id=? AND deleted=0", (node["id"],)).fetchone()[0] >= node["max_servers"]: raise OpError("That location is full. Pick another.")
        if plan["stock"] >= 0 and db.execute("SELECT COUNT(*) FROM servers WHERE plan_key=? AND deleted=0", (plan["key"],)).fetchone()[0] >= plan["stock"]: raise OpError("This plan is sold out")
        try: sid = core.create_server_row(db, cfg, u, dict(plan), dict(node), dict(img), name)
        except Insufficient: raise OpError("Not enough BOLTs. You need %d, you have %d." % (core.plan_price(plan), u["bolts"]), 402)
        audit(db, u["id"], "server.deploy", sid, plan["key"], ip)
    if s.get("paid_mode") != "1":
        try: referral_reward(db, u["id"])
        except Exception: pass
    return sid

def owned(db, uid, sid):
    return db.execute("SELECT * FROM servers WHERE id=? AND user_id=? AND deleted=0", (sid, uid)).fetchone()

def queue(db, sid, act, payload=None):
    db.execute("INSERT INTO jobs(server_id,action,payload,created,updated) VALUES(?,?,?,?,?)", (sid, act, json.dumps(payload or {}), now(), now()))

def server_action(db, uid, sid, act, image_key=None, ip=""):
    r = owned(db, uid, sid)
    if not r: raise OpError("Server not found", 404)
    if act not in ("start", "stop", "restart", "reinstall", "delete", "resetpw"): raise OpError("Unknown action")
    if r["status"] in ("provisioning", "deleting"): raise OpError("Server is busy, try again shortly")
    if r["suspended"] and act != "delete": raise OpError("Server is suspended: " + (r["suspend_reason"] or "contact support"), 403)
    if act == "resetpw" and r["status"] != "running": raise OpError("Start the server first")
    if db.execute("SELECT 1 FROM jobs WHERE server_id=? AND status IN ('queued','running')", (sid,)).fetchone(): raise OpError("Another action is still running")
    payload = {}
    if act == "reinstall":
        img = db.execute("SELECT * FROM images WHERE key=? AND enabled=1", (image_key or r["image_key"],)).fetchone()
        if not img: raise OpError("Pick a valid OS")
        payload = dict(image=img["lxc_image"], image_key=img["key"])
    with tx(db):
        queue(db, sid, act, payload)
        if act in ("reinstall", "delete"): db.execute("UPDATE servers SET status=? WHERE id=?", ("provisioning" if act == "reinstall" else "deleting", sid))
        audit(db, uid, "server." + act, sid, "", ip)

TOOLS = ("sshx", "pinggy")

def tool_action(db, uid, sid, kind, act, ip=""):
    """Start/stop a helper inside the VPS: sshx (web terminal link) or pinggy (public SSH address). Runs as a worker job."""
    if kind not in TOOLS or act not in ("start", "stop"): raise OpError("Unknown tool action")
    r = owned(db, uid, sid)
    if not r: raise OpError("Server not found", 404)
    if r["suspended"]: raise OpError("Server is suspended: " + (r["suspend_reason"] or "contact support"), 403)
    if r["status"] != "running": raise OpError("Start the server first")
    if db.execute("SELECT 1 FROM jobs WHERE server_id=? AND status IN ('queued','running')", (sid,)).fetchone(): raise OpError("Another action is still running")
    with tx(db):
        db.execute("INSERT INTO server_tools(server_id,kind,status,url,note,updated) VALUES(?,?,?,?,?,?) ON CONFLICT(server_id,kind) DO UPDATE SET status=excluded.status,url=CASE WHEN excluded.status='starting' THEN '' ELSE url END,note='',updated=excluded.updated",
                   (sid, kind, "starting" if act == "start" else "stopping", "", "", now()))
        queue(db, sid, "tool_" + act, dict(kind=kind))
        audit(db, uid, "server.tool_" + act, sid, kind, ip)

def renew(db, uid, sid, ip=""):
    s = core.get_settings(db)
    if s.get("paid_mode") == "1": raise OpError("Renewals are handled by AxionHost. Contact support to extend your VPS.", 403)
    with tx(db):
        r = owned(db, uid, sid)
        if not r: raise OpError("Server not found", 404)
        if r["status"] in ("provisioning", "deleting"): raise OpError("Server is busy")
        if r["suspend_reason"] and not r["suspend_reason"].startswith("billing"): raise OpError("Server is suspended: " + r["suspend_reason"], 403)
        try: add_bolts(db, uid, -r["price"], "Renew " + r["name"], r["container"])
        except Insufficient: raise OpError("Not enough BOLTs (need %d)" % r["price"], 402)
        new_exp = max(r["expires_at"], now()) + geti(s, "billing_days") * 86400
        db.execute("UPDATE servers SET expires_at=?,suspended=0,suspend_reason='' WHERE id=?", (new_exp, sid))
        if r["suspended"]: queue(db, sid, "start")
        audit(db, uid, "server.renew", sid, "", ip)
    return new_exp

def adjust_bolts(db, actor, uid, delta, reason="", ip=""):
    if not isinstance(delta, int) or delta == 0 or abs(delta) > 10_000_000: raise OpError("Invalid amount")
    with tx(db):
        try: nb = add_bolts(db, uid, delta, "Admin: " + (reason or "adjustment")[:80], "admin:%s" % actor, earned=True)
        except Insufficient: raise OpError("User would go negative")
        except ValueError: raise OpError("No such user", 404)
        audit(db, actor, "user.bolts", uid, "%+d %s" % (delta, reason), ip)
    return nb

def give_all(db, actor, amount, reason="", only_with_discord=False, ip=""):
    """Credit every active (not banned) account. One transaction, one ledger row each."""
    if not isinstance(amount, int) or amount <= 0 or amount > 1_000_000: raise OpError("Amount must be 1 - 1,000,000")
    q = "SELECT id FROM users WHERE banned=0" + (" AND discord_id IS NOT NULL AND discord_id!=''" if only_with_discord else "")
    with tx(db):
        ids = [r[0] for r in db.execute(q).fetchall()]
        for uid in ids: add_bolts(db, uid, amount, "Gift: " + ((reason or "from staff")[:80]), "gift:%s" % actor)
        audit(db, actor, "users.giveall", len(ids), "%+d %s" % (amount, reason), ip)
    return len(ids)

def set_ban(db, actor, uid, banned, reason="", ip=""):
    with tx(db):
        if not db.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone(): raise OpError("No such user", 404)
        db.execute("UPDATE users SET banned=?,ban_reason=? WHERE id=?", (1 if banned else 0, reason[:200], uid))
        if banned: db.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        audit(db, actor, "user.ban" if banned else "user.unban", uid, reason, ip)

def admin_server(db, actor, sid, act, reason="", days=0, ip="", ports=None):
    r = db.execute("SELECT * FROM servers WHERE id=? AND deleted=0", (sid,)).fetchone()
    if not r: raise OpError("Server not found", 404)
    with tx(db):
        if act == "suspend":
            db.execute("UPDATE servers SET suspended=1,suspend_reason=? WHERE id=?", ("admin: " + (reason or "policy")[:100], sid)); queue(db, sid, "stop")
        elif act == "unsuspend":
            db.execute("UPDATE servers SET suspended=0,suspend_reason='' WHERE id=?", (sid,)); queue(db, sid, "start")
        elif act == "extend":
            if not -365 <= days <= 3650 or days == 0: raise OpError("Invalid days")
            new_exp = max(r["expires_at"], now()) + days * 86400 if days > 0 else r["expires_at"] + days * 86400
            db.execute("UPDATE servers SET expires_at=? WHERE id=?", (new_exp, sid))
            if days > 0 and new_exp > now() and r["suspended"] and (r["suspend_reason"] or "").startswith("billing"):
                db.execute("UPDATE servers SET suspended=0,suspend_reason='' WHERE id=?", (sid,)); queue(db, sid, "start")
        elif act == "ports":
            if ports in (None, ""): db.execute("UPDATE servers SET ports_limit=NULL WHERE id=?", (sid,)); reason = "site default"
            else:
                try: n = int(ports)
                except (TypeError, ValueError): raise OpError("Ports must be a number")
                if not 0 <= n <= 500: raise OpError("Ports must be 0-500")
                db.execute("UPDATE servers SET ports_limit=? WHERE id=?", (n, sid)); reason = "limit %d" % n
        elif act in ("delete", "start", "stop", "restart"):
            queue(db, sid, act)
            if act == "delete": db.execute("UPDATE servers SET status='deleting' WHERE id=?", (sid,))
        else: raise OpError("Unknown action")
        audit(db, actor, "admin.server." + act, sid, reason or days, ip)
    return r

def staff_alert(db, title, body, kind="staff"):
    """Post to the staff log channel (bot delivers it)."""
    db.execute("INSERT INTO notify(user_id,title,body,kind,created,to_log) VALUES(NULL,?,?,?,?,1)", (title, body[:900], kind, now()))

def notify(db, user_id, title, body, kind="info"):
    """Queue a Discord DM/log message for the bot to deliver."""
    u = db.execute("SELECT discord_id FROM users WHERE id=?", (user_id,)).fetchone()
    db.execute("INSERT INTO notify(user_id,discord_id,title,body,kind,created) VALUES(?,?,?,?,?,?)", (user_id, u["discord_id"] if u else None, title, body, kind, now()))


# ---------------- snapshots ----------------
SNAP_RE = re.compile(r"^[A-Za-z0-9 ._\-]{2,32}$")

def _idle(db, sid):
    if db.execute("SELECT 1 FROM jobs WHERE server_id=? AND status IN ('queued','running')", (sid,)).fetchone(): raise OpError("Another action is still running")

def snapshot_create(db, uid, sid, name, ip=""):
    r = owned(db, uid, sid)
    if not r: raise OpError("Server not found", 404)
    if r["suspended"]: raise OpError("Server is suspended: " + (r["suspend_reason"] or "contact support"), 403)
    if r["status"] not in ("running", "stopped"): raise OpError("Server is busy, try again shortly")
    name = (name or "").strip() or time.strftime("snap-%d%b-%H%M")
    if not SNAP_RE.match(name): raise OpError("Snapshot name: 2-32 letters, numbers, space . _ -")
    lim = geti(core.get_settings(db), "snapshots_per_server")
    _idle(db, sid)
    with tx(db):
        if db.execute("SELECT COUNT(*) FROM snapshots WHERE server_id=? AND status!='failed'", (sid,)).fetchone()[0] >= lim: raise OpError("Snapshot limit reached (%d). Delete one first." % lim)
        snid = db.execute("INSERT INTO snapshots(server_id,name,status,created) VALUES(?,?,'creating',?)", (sid, name, now())).lastrowid
        queue(db, sid, "snapshot", dict(id=snid)); audit(db, uid, "snapshot.create", sid, name, ip)
    return snid

def snapshot_restore(db, uid, sid, snid, ip=""):
    r = owned(db, uid, sid)
    if not r: raise OpError("Server not found", 404)
    if r["suspended"]: raise OpError("Server is suspended", 403)
    if r["status"] not in ("running", "stopped"): raise OpError("Server is busy, try again shortly")
    sn = db.execute("SELECT * FROM snapshots WHERE id=? AND server_id=?", (snid, sid)).fetchone()
    if not sn or sn["status"] != "ready": raise OpError("Snapshot is not ready")
    _idle(db, sid)
    with tx(db):
        db.execute("UPDATE servers SET status='provisioning' WHERE id=?", (sid,)); queue(db, sid, "restore", dict(id=snid)); audit(db, uid, "snapshot.restore", sid, sn["name"], ip)

def snapshot_delete(db, uid, sid, snid, ip=""):
    r = owned(db, uid, sid)
    if not r: raise OpError("Server not found", 404)
    sn = db.execute("SELECT * FROM snapshots WHERE id=? AND server_id=?", (snid, sid)).fetchone()
    if not sn: raise OpError("Snapshot not found", 404)
    if sn["status"] in ("creating", "restoring"): raise OpError("Snapshot is busy")
    _idle(db, sid)
    with tx(db):
        db.execute("UPDATE snapshots SET status='deleting' WHERE id=?", (snid,)); queue(db, sid, "snapdel", dict(id=snid)); audit(db, uid, "snapshot.delete", sid, sn["name"], ip)

# ---------------- extra public ports ----------------
def port_range(db):
    m = re.match(r"^(\d{2,5})-(\d{2,5})$", core.get_settings(db).get("port_range") or "")
    return (int(m.group(1)), int(m.group(2))) if m else (30000, 39999)

def ports_limit(db, r):
    """How many public ports this VPS may forward: its own limit if the admin set one, else the site default."""
    try: v = r["ports_limit"]
    except (IndexError, KeyError): v = None
    return int(v) if v is not None else geti(core.get_settings(db), "ports_per_server")

def port_add(db, uid, sid, target, proto="tcp", ip="", public=None):
    r = owned(db, uid, sid)
    if not r: raise OpError("Server not found", 404)
    if r["suspended"]: raise OpError("Server is suspended", 403)
    if r["status"] != "running": raise OpError("Start the server first")
    try: target = int(target)
    except (TypeError, ValueError): raise OpError("Port must be a number")
    if not 1 <= target <= 65535: raise OpError("Port must be 1-65535")
    if proto not in ("tcp", "udp"): raise OpError("Protocol must be tcp or udp")
    lim = ports_limit(db, r); lo, hi = port_range(db)
    if public in ("", 0): public = None
    if public is not None:
        try: public = int(public)
        except (TypeError, ValueError): raise OpError("Public port must be a number")
        if not lo <= public <= hi: raise OpError("Public port must be between %d and %d" % (lo, hi))
    with tx(db):
        if db.execute("SELECT COUNT(*) FROM port_forwards WHERE server_id=? AND status!='deleting'", (sid,)).fetchone()[0] >= lim: raise OpError("Port limit reached (%d). Remove one first." % lim)
        if db.execute("SELECT 1 FROM port_forwards WHERE server_id=? AND target_port=? AND proto=? AND status!='deleting'", (sid, target, proto)).fetchone(): raise OpError("That port is already forwarded")
        used = {x[0] for x in db.execute("SELECT public_port FROM port_forwards")} | {x[0] for x in db.execute("SELECT ssh_port FROM servers WHERE ssh_port IS NOT NULL")}
        free = [p for p in range(lo, hi + 1) if p not in used]
        if not free: raise OpError("No public ports left on this panel")
        if public is not None:                                                    # callers like the Apps installer need public == inner port
            if int(public) not in free:
                mine = db.execute("SELECT 1 FROM port_forwards WHERE server_id=? AND public_port=? AND status!='deleting'", (sid, int(public))).fetchone()
                raise OpError("You already forward public port %d." % public if mine else "Public port %d is already taken by another VPS. Pick another one, or leave it empty to get a free port." % public)
            pub = int(public)
        else: pub = secrets.choice(free)
        fid = db.execute("INSERT INTO port_forwards(server_id,public_port,target_port,proto,created) VALUES(?,?,?,?,?)", (sid, pub, target, proto, now())).lastrowid
        queue(db, sid, "ports", {}); audit(db, uid, "port.add", sid, "%s %d->%d" % (proto, pub, target), ip)
    return dict(id=fid, public_port=pub)

def port_remove(db, uid, sid, fid, ip=""):
    if not owned(db, uid, sid): raise OpError("Server not found", 404)
    p = db.execute("SELECT * FROM port_forwards WHERE id=? AND server_id=?", (fid, sid)).fetchone()
    if not p: raise OpError("Port not found", 404)
    with tx(db):
        db.execute("UPDATE port_forwards SET status='deleting' WHERE id=?", (fid,)); queue(db, sid, "ports", {}); audit(db, uid, "port.remove", sid, str(p["public_port"]), ip)


# ---------------- referrals ----------------
def ref_code(db, uid):
    u = db.execute("SELECT ref_code FROM users WHERE id=?", (uid,)).fetchone()
    if u and u["ref_code"]: return u["ref_code"]
    for _ in range(8):
        code = secrets.token_hex(4)
        if not db.execute("SELECT 1 FROM users WHERE ref_code=?", (code,)).fetchone():
            db.execute("UPDATE users SET ref_code=? WHERE id=?", (code, uid)); return code
    raise OpError("Could not create a referral code")

def referral_apply(db, new_uid, code):
    """Called at signup. The new user gets a small bonus now; the referrer is paid after the friend's first server (see referral_reward)."""
    code = (code or "").strip().lower()
    if not re.match(r"^[0-9a-f]{8}$", code): return False
    ref = db.execute("SELECT id FROM users WHERE ref_code=? AND banned=0", (code,)).fetchone()
    if not ref or ref["id"] == new_uid: return False
    s = core.get_settings(db)
    with tx(db):
        db.execute("UPDATE users SET referred_by=? WHERE id=? AND referred_by IS NULL", (ref["id"], new_uid))
        if geti(s, "referral_new") > 0: add_bolts(db, new_uid, geti(s, "referral_new"), "Referral welcome bonus", "ref:%d" % ref["id"], earned=True)
    return True

def referral_reward(db, uid):
    """First server of a referred user pays the referrer (once, capped)."""
    u = db.execute("SELECT referred_by,ref_paid FROM users WHERE id=?", (uid,)).fetchone()
    if not u or not u["referred_by"] or u["ref_paid"]: return
    s = core.get_settings(db); amt = geti(s, "referral_reward")
    paid = db.execute("SELECT COUNT(*) FROM users WHERE referred_by=? AND ref_paid=1", (u["referred_by"],)).fetchone()[0]
    with tx(db):
        db.execute("UPDATE users SET ref_paid=1 WHERE id=?", (uid,))
        if amt > 0 and paid < geti(s, "referral_max"):
            add_bolts(db, u["referred_by"], amt, "Referral reward", "ref:%d" % uid, earned=True)
            notify(db, u["referred_by"], "Referral reward", "A friend you referred launched their first server. **+%d BOLTs**." % amt, "invite")

def referral_stats(db, uid):
    code = ref_code(db, uid)
    return dict(code=code, joined=db.execute("SELECT COUNT(*) FROM users WHERE referred_by=?", (uid,)).fetchone()[0], paid=db.execute("SELECT COUNT(*) FROM users WHERE referred_by=? AND ref_paid=1", (uid,)).fetchone()[0],
                earned=db.execute("SELECT COALESCE(SUM(delta),0) FROM ledger WHERE user_id=? AND reason='Referral reward'", (uid,)).fetchone()[0])


# ---------------- support tickets ----------------
def ticket_open(db, uid, subject, body, server_id=None, ip=""):
    subject = (subject or "").strip(); body = (body or "").strip()
    if not 3 <= len(subject) <= 80: raise OpError("Subject: 3-80 characters")
    if not 5 <= len(body) <= 4000: raise OpError("Message: 5-4000 characters")
    if db.execute("SELECT COUNT(*) FROM tickets WHERE user_id=? AND status!='closed'", (uid,)).fetchone()[0] >= 3: raise OpError("You already have 3 open tickets. Close one first.")
    if server_id and not owned(db, uid, server_id): server_id = None
    t = now()
    with tx(db):
        tid = db.execute("INSERT INTO tickets(user_id,subject,status,server_id,created,updated) VALUES(?,?,'open',?,?,?)", (uid, subject, server_id, t, t)).lastrowid
        db.execute("INSERT INTO ticket_msgs(ticket_id,user_id,staff,body,created) VALUES(?,?,0,?,?)", (tid, uid, body, t))
        audit(db, uid, "ticket.open", tid, subject[:60], ip)
        staff_alert(db, "New ticket #%d" % tid, "**%s**\n%s" % (subject, body[:300]), "ticket")
    return tid

def ticket_reply(db, actor, tid, body, staff=False, ip=""):
    body = (body or "").strip()
    if not 1 <= len(body) <= 4000: raise OpError("Message: 1-4000 characters")
    tk = db.execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone()
    if not tk or (not staff and tk["user_id"] != actor): raise OpError("Ticket not found", 404)
    if tk["status"] == "closed": raise OpError("This ticket is closed")
    t = now()
    with tx(db):
        db.execute("INSERT INTO ticket_msgs(ticket_id,user_id,staff,body,created) VALUES(?,?,?,?,?)", (tid, actor, 1 if staff else 0, body, t))
        db.execute("UPDATE tickets SET status=?,updated=? WHERE id=?", ("answered" if staff else "open", t, tid))
        audit(db, actor, "ticket.reply", tid, "staff" if staff else "user", ip)
        if staff: notify(db, tk["user_id"], "Reply to ticket #%d" % tid, "**%s**\n%s" % (tk["subject"], body[:900]), "ticket")
        else: staff_alert(db, "Ticket #%d: new reply" % tid, "**%s**\n%s" % (tk["subject"], body[:300]), "ticket")

def ticket_close(db, actor, tid, staff=False, ip=""):
    tk = db.execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone()
    if not tk or (not staff and tk["user_id"] != actor): raise OpError("Ticket not found", 404)
    with tx(db):
        db.execute("UPDATE tickets SET status='closed',updated=? WHERE id=?", (now(), tid)); audit(db, actor, "ticket.close", tid, "", ip)
        if staff and tk["user_id"] != actor: notify(db, tk["user_id"], "Ticket #%d closed" % tid, "**%s** was closed by staff. Open a new ticket if you still need help." % tk["subject"], "ticket")

def ticket_thread(db, tid):
    return [dict(id=m["id"], staff=bool(m["staff"]), body=m["body"], at=m["created"], who=m["username"] or "user") for m in db.execute("SELECT m.*,u.username FROM ticket_msgs m LEFT JOIN users u ON u.id=m.user_id WHERE m.ticket_id=? ORDER BY m.id", (tid,))]


def staff_deploy(db, cfg, actor, user_ref, plan_key, node_id, image_key, name, days=0, ip="", public_ip="", custom=None, ports=None):
    """Admin panel: give a VPS to an existing user (id, email or username). Never charges anything. days = how long it runs (0 = billing_days)."""
    ref = str(user_ref or "").strip()
    u = (db.execute("SELECT * FROM users WHERE id=?", (int(ref),)).fetchone() if ref.isdigit() else None) or \
        db.execute("SELECT * FROM users WHERE lower(email)=lower(?) OR lower(username)=lower(?)", (ref, ref)).fetchone()
    if not u: raise OpError("No user with that id, email or username", 404)
    if u["banned"] if "banned" in u.keys() else False: raise OpError("That user is banned")
    want = str(public_ip or "").strip()
    if want and want != "auto":
        r = db.execute("SELECT * FROM ips WHERE id=? AND state='ok'", (int(want) if want.isdigit() else 0,)).fetchone()
        if not r: raise OpError("That IP does not exist", 404)
        if r["server_id"]: raise OpError("That IP is already assigned")
        node_id = r["node_id"]                                  # an IP lives on one node, so the VPS goes there
    elif want == "auto":
        if str(node_id or "auto") == "auto": node_id = pick_node(db, cfg)
        if not db.execute("SELECT 1 FROM ips WHERE node_id=? AND server_id IS NULL AND state='ok'", (int(node_id),)).fetchone(): raise OpError("No free IP on that node. Add IPs in Nodes -> IPs.")
    if ports not in (None, ""):
        try: ports = int(ports)
        except (TypeError, ValueError): raise OpError("Ports must be a number")
        if not 0 <= ports <= 500: raise OpError("Ports must be 0-500")
    else: ports = None
    if custom: custom_plan(custom)                              # fail early, before an IP or node is touched
    sid = deploy(db, cfg, dict(u), plan_key, node_id or "auto", image_key, name, ip, staff=True, custom=custom or None)
    if ports is not None: db.execute("UPDATE servers SET ports_limit=? WHERE id=?", (ports, sid))
    if want:
        try: ip_assign(db, actor, int(want) if want.isdigit() else 0, sid, ip, auto=(want == "auto"))
        except OpError as e: audit(db, actor, "admin.ip.assign_failed", sid, e.msg, ip)
    if days:
        if not 1 <= int(days) <= 3650: raise OpError("Days must be 1-3650")
        db.execute("UPDATE servers SET expires_at=? WHERE id=?", (now() + int(days) * 86400, sid))
    audit(db, actor, "admin.vps.give", sid, "to user %s%s" % (u["id"], (" custom %(cpu)s vCPU/%(ram)s GB/%(disk)s GB" % custom) if custom else ""), ip)
    return sid


# ---------- public IP pool (per node) ----------
def ip_parse(spec):
    """'203.0.113.10', '203.0.113.10-20', '203.0.113.10-203.0.113.30' or '203.0.113.0/28' -> list of IPv4 strings (max 256)."""
    spec = (spec or "").strip().replace(" ", "")
    try:
        if "/" in spec:
            net = ipaddress.ip_network(spec, strict=False)
            if net.version != 4: raise ValueError
            if net.prefixlen < 24: raise OpError("Add at most 256 IPs at a time (use /24 or smaller)")
            hosts = [str(h) for h in (net.hosts() if net.prefixlen < 31 else net)]
        elif "-" in spec:
            a, b = spec.split("-", 1); start = ipaddress.IPv4Address(a)
            end = ipaddress.IPv4Address(b) if "." in b else ipaddress.IPv4Address(".".join(a.split(".")[:3] + [b]))
            if int(end) < int(start): raise ValueError
            if int(end) - int(start) >= 256: raise OpError("Add at most 256 IPs at a time")
            hosts = [str(ipaddress.IPv4Address(i)) for i in range(int(start), int(end) + 1)]
        else: hosts = [str(ipaddress.IPv4Address(spec))]
    except OpError: raise
    except (ValueError, ipaddress.AddressValueError): raise OpError("Enter an IPv4 like 203.0.113.10, a range 203.0.113.10-20, or a block 203.0.113.0/28")
    bad = [h for h in hosts if (lambda a: a.is_loopback or a.is_multicast or a.is_link_local or a.is_unspecified or a.is_reserved)(ipaddress.IPv4Address(h))]
    if bad: raise OpError("%s is not a usable address" % bad[0])
    return hosts

def ip_add(db, actor, node_id, spec, note="", ip=""):
    node = db.execute("SELECT id FROM nodes WHERE id=?", (int(node_id or 0),)).fetchone()
    if not node: raise OpError("Pick a node", 404)
    hosts = ip_parse(spec); added = 0; skipped = []
    with tx(db):
        for h in hosts:
            if db.execute("SELECT 1 FROM ips WHERE ip=?", (h,)).fetchone(): skipped.append(h); continue
            db.execute("INSERT INTO ips(node_id,ip,note,created) VALUES(?,?,?,?)", (node["id"], h, (note or "")[:80], now())); added += 1
        audit(db, actor, "admin.ip.add", node["id"], "%s (%d)" % (spec, added), ip)
    if not added: raise OpError("Already in the pool: %s" % ", ".join(skipped[:3]))
    return dict(added=added, skipped=len(skipped))

def ip_list(db, node_id=None):
    q = "SELECT i.*,s.name sname,s.container,u.username owner FROM ips i LEFT JOIN servers s ON s.id=i.server_id LEFT JOIN users u ON u.id=s.user_id WHERE i.state='ok'"
    a = ()
    if node_id: q += " AND i.node_id=?"; a = (int(node_id),)
    return [dict(id=r["id"], node_id=r["node_id"], ip=r["ip"], server_id=r["server_id"], server=r["sname"], owner=r["owner"], note=r["note"]) for r in db.execute(q + " ORDER BY i.node_id, i.id", a)]

def ip_assign(db, actor, ip_id, server_id, ip="", auto=False):
    with tx(db):
        s = db.execute("SELECT * FROM servers WHERE id=? AND deleted=0", (int(server_id or 0),)).fetchone()
        if not s: raise OpError("Server not found", 404)
        if db.execute("SELECT 1 FROM ips WHERE server_id=? AND state='ok'", (s["id"],)).fetchone(): raise OpError("That VPS already has an IP. Unassign it first.")
        if auto: r = db.execute("SELECT * FROM ips WHERE node_id=? AND server_id IS NULL AND state='ok' ORDER BY id LIMIT 1", (s["node_id"],)).fetchone()
        else: r = db.execute("SELECT * FROM ips WHERE id=? AND state='ok'", (int(ip_id or 0),)).fetchone()
        if not r: raise OpError("No free IP found" if auto else "IP not found", 404)
        if r["node_id"] != s["node_id"]: raise OpError("That IP belongs to a different node than the VPS")
        if db.execute("UPDATE ips SET server_id=? WHERE id=? AND server_id IS NULL", (s["id"], r["id"])).rowcount != 1: raise OpError("That IP was just taken")
        audit(db, actor, "admin.ip.assign", s["id"], r["ip"], ip)
    return r["ip"]

def ip_unassign(db, actor, ip_id, ip=""):
    with tx(db):
        r = db.execute("SELECT * FROM ips WHERE id=? AND state='ok'", (int(ip_id or 0),)).fetchone()
        if not r: raise OpError("IP not found", 404)
        db.execute("UPDATE ips SET server_id=NULL WHERE id=?", (r["id"],)); audit(db, actor, "admin.ip.unassign", r["server_id"], r["ip"], ip)

def ip_remove(db, actor, ip_id, ip=""):
    with tx(db):
        r = db.execute("SELECT * FROM ips WHERE id=? AND state='ok'", (int(ip_id or 0),)).fetchone()
        if not r: raise OpError("IP not found", 404)
        if r["server_id"]: raise OpError("Unassign it from the VPS first")
        if r["bound"]: db.execute("UPDATE ips SET state='deleting' WHERE id=?", (r["id"],))      # the worker removes it from the node, then the row
        else: db.execute("DELETE FROM ips WHERE id=?", (r["id"],))
        audit(db, actor, "admin.ip.remove", r["node_id"], r["ip"], ip)


# ---------- SSH keys: log in with a key instead of the root password ----------
KEY_RE = re.compile(r"^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp256|ecdsa-sha2-nistp384|ecdsa-sha2-nistp521|sk-ssh-ed25519@openssh\.com) ([A-Za-z0-9+/]{40,1400}={0,2})(?: ([^\r\n]{0,100}))?$")
MAX_KEYS = 10

def key_parse(text):
    """-> (type, b64, comment, fingerprint). Only one public key, in the OpenSSH single-line format."""
    import base64, hashlib, struct
    if "PRIVATE KEY" in str(text or ""): raise OpError("That is a PRIVATE key. Never share it. Paste the PUBLIC key (starts with ssh-ed25519 or ssh-rsa).")
    lines = [l.strip() for l in str(text or "").replace("\r", "").split("\n") if l.strip()]
    if len(lines) != 1: raise OpError("Paste exactly one public key (one line)")
    m = KEY_RE.match(lines[0])
    if not m:
        if "PRIVATE KEY" in lines[0] or lines[0].startswith("-----"): raise OpError("That is a PRIVATE key. Never share it. Paste the PUBLIC key (starts with ssh-ed25519 or ssh-rsa).")
        raise OpError("That is not an OpenSSH public key. It should start with ssh-ed25519, ssh-rsa or ecdsa-sha2-...")
    kt, b64, com = m.group(1), m.group(2), (m.group(3) or "")
    try: blob = base64.b64decode(b64 + "=" * (-len(b64) % 4), validate=True)
    except Exception: raise OpError("The key is damaged (bad base64). Copy it again.")
    if len(blob) < 8: raise OpError("The key is too short")
    n = struct.unpack(">I", blob[:4])[0]
    if blob[4:4 + n] != kt.encode(): raise OpError("The key text does not match its type")
    fp = "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")
    return kt, b64, com, fp

def key_list(db, uid):
    return [dict(id=r["id"], name=r["name"], fp=r["fp"], type=r["pub"].split(" ")[0], created=r["created"]) for r in db.execute("SELECT * FROM ssh_keys WHERE user_id=? ORDER BY id", (uid,))]

def _push_keys(db, uid):
    for r in db.execute("SELECT id FROM servers WHERE user_id=? AND status='running' AND deleted=0", (uid,)): queue(db, r["id"], "sshkeys", {})

def key_add(db, uid, name, text, ip=""):
    kt, b64, com, fp = key_parse(text)
    name = re.sub(r"[^A-Za-z0-9 _.@+-]", "", (name or com or "my key").strip())[:40] or "my key"
    with tx(db):
        if db.execute("SELECT COUNT(*) FROM ssh_keys WHERE user_id=?", (uid,)).fetchone()[0] >= MAX_KEYS: raise OpError("You can keep up to %d keys. Remove one first." % MAX_KEYS)
        if db.execute("SELECT 1 FROM ssh_keys WHERE user_id=? AND fp=?", (uid, fp)).fetchone(): raise OpError("This key is already added")
        kid = db.execute("INSERT INTO ssh_keys(user_id,name,pub,fp,created) VALUES(?,?,?,?,?)", (uid, name, kt + " " + b64, fp, now())).lastrowid
        _push_keys(db, uid); audit(db, uid, "ssh_key.add", kid, fp, ip)
    return dict(id=kid, fp=fp)

def key_del(db, uid, kid, ip=""):
    with tx(db):
        r = db.execute("SELECT fp FROM ssh_keys WHERE id=? AND user_id=?", (int(kid or 0), uid)).fetchone()
        if not r: raise OpError("Key not found", 404)
        db.execute("DELETE FROM ssh_keys WHERE id=?", (int(kid),))
        if not db.execute("SELECT 1 FROM ssh_keys WHERE user_id=?", (uid,)).fetchone(): db.execute("UPDATE servers SET pw_login=1 WHERE user_id=?", (uid,))   # no key left: never lock people out
        _push_keys(db, uid); audit(db, uid, "ssh_key.del", kid, r["fp"], ip)
    return {}

def server_pwlogin(db, uid, sid, allow, ip=""):
    r = owned(db, uid, sid)
    if not r: raise OpError("Server not found", 404)
    if r["status"] != "running": raise OpError("Start the server first")
    if not allow and not db.execute("SELECT 1 FROM ssh_keys WHERE user_id=?", (uid,)).fetchone(): raise OpError("Add an SSH key first, otherwise you would lock yourself out")
    with tx(db):
        db.execute("UPDATE servers SET pw_login=? WHERE id=?", (1 if allow else 0, sid)); queue(db, sid, "sshkeys", {}); audit(db, uid, "server.pwlogin", sid, "on" if allow else "off", ip)
    return dict(pw_login=1 if allow else 0)

# ---------- Serververse: a token turns a node into a public-IPv4 node ----------
SV_TOKEN_RE = re.compile(r"^[A-Za-z0-9_\-]{16,160}$")

def sv_start(db, actor, node_id, token, assign=True, ip="", secret_key=""):
    n = db.execute("SELECT id,name FROM nodes WHERE id=?", (int(node_id or 0),)).fetchone()
    if not n: raise OpError("Node not found", 404)
    token = (token or "").strip()
    if token and not SV_TOKEN_RE.match(token): raise OpError("That does not look like a Serververse token (letters, numbers, - and _ only)")
    with tx(db):
        if db.execute("SELECT 1 FROM sv_tasks WHERE node_id=? AND status IN ('queued','running')", (n["id"],)).fetchone(): raise OpError("Serververse is already being set up on this node")
        if not token and not db.execute("SELECT 1 FROM sv_tasks WHERE node_id=?", (n["id"],)).fetchone(): raise OpError("Enter the Serververse token")
        tid = db.execute("INSERT INTO sv_tasks(node_id,token_enc,assign,created,updated) VALUES(?,?,?,?,?)", (n["id"], core.enc(secret_key, token) if token else "", 1 if assign else 0, now(), now())).lastrowid
        audit(db, actor, "admin.serververse.start", n["id"], "rescan" if not token else "token", ip)
    return dict(id=tid)

def sv_state(db, node_id):
    t = db.execute("SELECT * FROM sv_tasks WHERE node_id=? ORDER BY id DESC LIMIT 1", (int(node_id),)).fetchone()
    n = db.execute("SELECT pub_ip FROM nodes WHERE id=?", (int(node_id),)).fetchone()
    return dict(task=(dict(id=t["id"], status=t["status"], progress=t["progress"], step=t["step"], log=t["log"], error=t["error"], result=json.loads(t["result"] or "{}"), updated=t["updated"]) if t else None),
                shared=(n["pub_ip"] if n else "") or "", ips=ip_list(db, node_id))


# ---------------- boost + medium performance (free panel) ----------------
def active_boost(db, s, t=None):
    """The boost currently lifting this server: a BOLTs boost (timed) or the Discord-booster perk (permanent while boosting). None if neither."""
    t = t or now()
    r = db.execute("SELECT * FROM boosts WHERE server_id=? AND expires>? ORDER BY expires DESC LIMIT 1", (s["id"], t)).fetchone()
    if r: return dict(source="bolts", expires=r["expires"], cpu_add=r["cpu_add"], ram_add=r["ram_add"])
    st = core.get_settings(db)
    if st.get("booster_perk") == "1" and st.get("paid_mode") != "1":
        u = db.execute("SELECT discord_boosting FROM users WHERE id=?", (s["user_id"],)).fetchone()
        if u and u["discord_boosting"]: return dict(source="discord", expires=None, cpu_add=0, ram_add=max(0, geti(st, "boost_ram")))
    return None

def effective(db, s, t=None):
    """Limits a VPS really runs with. Paid mode = the plan as sold. Free panel = medium: only a share of the plan's CPU, lower CPU
    priority and IO weight, until a boost lifts it to the full plan (+ extras for a BOLTs boost)."""
    st = core.get_settings(db); free = st.get("paid_mode") != "1"; b = active_boost(db, s, t) if free else None
    cap = 100 if (not free or b) else min(100, max(10, geti(st, "free_cpu_pct")))
    cpu_base = int(s["cpu"]) + (b["cpu_add"] if b else 0)
    cpu = max(0.25, round(cpu_base * cap / 100.0, 2))
    shares = 1024 if (not free or b) else min(10000, max(2, geti(st, "free_cpu_shares")))
    io = 500 if (not free or b) else min(1000, max(10, geti(st, "free_io_weight")))
    ram = int(s["ram"]) + (b["ram_add"] if b else 0)
    return dict(cpu=cpu, cpu_cores=cpu_base, cpu_pct=cap, ram=ram, shares=shares, io=io, boosted=bool(b), source=b["source"] if b else "", expires=b["expires"] if b else None,
                sig="%s/%s/%s/%s/%s" % (cpu, cap, ram, shares, io))

def boost_state(db, s):
    st = core.get_settings(db); free = st.get("paid_mode") != "1"; e = effective(db, s)
    return dict(available=free and st.get("boost_on") == "1" and s["type"] != "vm", cost=geti(st, "boost_bolts"), hours=geti(st, "boost_hours"), cpu_add=geti(st, "boost_cpu"), ram_add=geti(st, "boost_ram"),
                perk=st.get("booster_perk") == "1", active=e["boosted"], source=e["source"], expires=e["expires"], cpu=e["cpu"], cpu_pct=e["cpu_pct"], ram=e["ram"], plan_cpu=int(s["cpu"]), plan_ram=int(s["ram"]))

def boost_buy(db, uid, sid):
    st = core.get_settings(db)
    if st.get("paid_mode") == "1" or st.get("boost_on") != "1": raise OpError("Boost is not available", 404)
    cost, hours = geti(st, "boost_bolts"), max(1, geti(st, "boost_hours")); t = now()
    with tx(db):
        s = db.execute("SELECT * FROM servers WHERE id=? AND user_id=? AND deleted=0", (sid, uid)).fetchone()
        if not s: raise OpError("Server not found", 404)
        if s["type"] == "vm": raise OpError("Boost works on container VPS only")
        if s["status"] not in ("running", "stopped"): raise OpError("Wait until the VPS finished its current task")
        if db.execute("SELECT 1 FROM boosts WHERE server_id=? AND expires>?", (sid, t)).fetchone(): raise OpError("A boost is already active on this VPS")
        try: add_bolts(db, uid, -cost, "VPS boost #%d (%dh)" % (sid, hours), ref="boost:%d" % sid)
        except Insufficient: raise OpError("Not enough BOLTs - a boost costs %d" % cost, 402)
        db.execute("INSERT INTO boosts(server_id,user_id,cost,cpu_add,ram_add,starts,expires) VALUES(?,?,?,?,?,?,?)", (sid, uid, cost, geti(st, "boost_cpu"), geti(st, "boost_ram"), t, t + hours * 3600))
        audit(db, uid, "server.boost", sid, "%d BOLTs, %dh" % (cost, hours))
    return boost_state(db, db.execute("SELECT * FROM servers WHERE id=?", (sid,)).fetchone())


# ---------------- apps (one-click installers inside a VPS) ----------------
import apps_catalog
APP_TIMEOUT = 75 * 60

def app_state(db, uid, sid):
    r = owned(db, uid, sid)
    if not r: raise OpError("Server not found", 404)
    st = core.get_settings(db)
    tasks = []
    for t in db.execute("SELECT * FROM app_tasks WHERE server_id=? AND hidden=0 ORDER BY id DESC LIMIT 30", (sid,)):
        tasks.append(dict(id=t["id"], app=t["app"], status=t["status"], progress=t["progress"], step=t["step"], log=t["log"][-3000:], params=json.loads(t["params"] or "{}"), result=json.loads(t["result"] or "{}"),
                          error=t["error"], ports=json.loads(t["ports"] or "[]"), created=t["created"], updated=t["updated"]))
    return dict(enabled=st.get("apps_on") == "1", catalog=[apps_catalog.public_view(a) for a in apps_catalog.APPS], tasks=tasks, vps=dict(ram=int(r["ram"]), disk=int(r["disk"]), status=r["status"]),
                ports=dict(limit=ports_limit(db, r), used=db.execute("SELECT COUNT(*) FROM port_forwards WHERE server_id=? AND status!='deleting'", (sid,)).fetchone()[0]))

def _free_ports(db, n):
    s = core.get_settings(db); m = re.match(r"^(\d{2,5})-(\d{2,5})$", s.get("port_range") or "")
    lo, hi = (int(m.group(1)), int(m.group(2))) if m else (30000, 39999)
    used = {x[0] for x in db.execute("SELECT public_port FROM port_forwards")} | {x[0] for x in db.execute("SELECT ssh_port FROM servers WHERE ssh_port IS NOT NULL")}
    free = [p for p in range(lo, hi + 1) if p not in used]
    if len(free) < n: raise OpError("No public ports left on this panel")
    return secrets.SystemRandom().sample(free, n)

def app_install(db, uid, sid, app_id, params, ip="", secret_key=""):
    if core.get_settings(db).get("apps_on") != "1": raise OpError("Apps are turned off", 403)
    a = apps_catalog.BY_ID.get(app_id)
    if not a: raise OpError("Unknown app", 404)
    r = owned(db, uid, sid)
    if not r: raise OpError("Server not found", 404)
    if r["suspended"]: raise OpError("Server is suspended", 403)
    if r["status"] != "running": raise OpError("Start the VPS first")
    if int(r["ram"]) < a["ram"]: raise OpError("%s needs a VPS with at least %d GB RAM" % (a["name"], a["ram"]))
    if int(r["disk"]) < a["disk"] * 2: raise OpError("%s needs more disk space than this VPS has" % a["name"])
    try: pub, sec, gen = apps_catalog.clean(a, params)
    except ValueError as e: raise OpError(str(e))
    fwd = []
    with tx(db):
        if db.execute("SELECT 1 FROM app_tasks WHERE server_id=? AND status IN ('queued','running')", (sid,)).fetchone(): raise OpError("Another app is still installing on this VPS. Wait for it to finish.")
        if app_id == "ptero":
            lim = ports_limit(db, r); have = db.execute("SELECT COUNT(*) FROM port_forwards WHERE server_id=? AND status!='deleting'", (sid,)).fetchone()[0]
            if pub.get("mode") == "direct":
                if have + 5 > lim: raise OpError("Direct mode needs 5 free port forwards (you have %d of %d free). Remove some on the Network tab or use Cloudflare mode." % (lim - have, lim))
            elif have + 2 > lim: raise OpError("This needs 2 free port forwards for game servers.")
        cur = db.execute("INSERT INTO app_tasks(server_id,user_id,app,params,params_enc,created,updated) VALUES(?,?,?,?,?,?,?)",
                         (sid, uid, app_id, json.dumps(pub), core.enc(secret_key, json.dumps(dict(sec=sec, gen=gen))), now(), now()))
        tid = cur.lastrowid
        queue(db, sid, "app", dict(task=tid)); audit(db, uid, "app.install", sid, app_id, ip)
    return dict(task=tid)

def app_dismiss(db, uid, sid, tid):
    if not owned(db, uid, sid): raise OpError("Server not found", 404)
    t = db.execute("SELECT status FROM app_tasks WHERE id=? AND server_id=?", (tid, sid)).fetchone()
    if not t: raise OpError("Not found", 404)
    if t["status"] in ("queued", "running"): raise OpError("It is still installing")
    db.execute("UPDATE app_tasks SET hidden=1 WHERE id=?", (tid,))
    return dict()


def admin_set_password(db, actor, uid, pw="", email="", ip=""):
    """Admin sets (or generates) a user's password. Returns the password so the admin can hand it over; all sessions are signed out."""
    u = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not u: raise OpError("No such user", 404)
    pw = pw or core.gen_password(14)
    if len(pw) < 8 or len(pw) > 128: raise OpError("Password must be 8-128 characters")
    email = (email or "").strip().lower()
    if not u["email"]:
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email): raise OpError("This account has no email yet. Enter one so the user can sign in with a password")
        if db.execute("SELECT 1 FROM users WHERE email=? AND id!=?", (email, uid)).fetchone(): raise OpError("That email is used by another account")
    with tx(db):
        db.execute("UPDATE users SET pw_hash=?" + ("" if u["email"] else ",email=?") + " WHERE id=?", (core.hash_password(pw),) + (() if u["email"] else (email,)) + (uid,))
        db.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        audit(db, actor, "user.setpw", uid, "by admin", ip)
    return pw


# ---------------------------------------------------------------- dedicated IPv4 (our own one-line installer for a customer's VPS)
import hashlib as _hl
IPV4_TTL = 24 * 3600
def _chash(code): return _hl.sha256(("ipv4:" + str(code)).encode()).hexdigest()
def _good_code(code): return isinstance(code, str) and re.match(r"^[A-Za-z0-9_-]{20,64}$", code) is not None

def ipv4_create(db, actor, secret_key, server_id, cmd, base_url, ip=""):
    try: v = apps_catalog.parse_vendor(cmd)
    except ValueError as e: raise OpError(str(e))
    sid = None
    if server_id not in (None, "", 0, "0"):
        r = db.execute("SELECT id FROM servers WHERE id=? AND deleted=0", (int(server_id),)).fetchone()
        if not r: raise OpError("Server not found", 404)
        sid = r["id"]
    code = secrets.token_urlsafe(24); t = now()
    with tx(db):
        cur = db.execute("INSERT INTO ip_codes(code_hash,server_id,vendor,payload_enc,actor,created,expires,updated) VALUES(?,?,?,?,?,?,?,?)",
                         (_chash(code), sid, v["vendor"], core.enc(secret_key, json.dumps(v)), actor, t, t + IPV4_TTL, t))
        audit(db, actor, "ipv4.code", sid or "", "code #%d" % cur.lastrowid, ip)
    return dict(id=cur.lastrowid, command="curl -fsSL %s/ipv4/%s | sudo bash" % (base_url.rstrip("/"), code), expires=t + IPV4_TTL)

def ipv4_claim(db, secret_key, code):
    """One-time-ish: the installer on the customer's VPS fetches what it needs (max 3 times, 24 h). Raises OpError."""
    if not _good_code(code): raise OpError("This link is not valid", 404)
    r = db.execute("SELECT * FROM ip_codes WHERE code_hash=?", (_chash(code),)).fetchone()
    if not r or r["status"] in ("done", "revoked") or r["expires"] < now(): raise OpError("This link has expired. Ask support for a new one.", 410)
    if r["claims"] >= 3: raise OpError("This link was already used. Ask support for a new one.", 410)
    db.execute("UPDATE ip_codes SET claims=claims+1,status='running',step='Starting',updated=? WHERE id=?", (now(), r["id"]))
    return json.loads(core.dec(secret_key, r["payload_enc"]))

def ipv4_report(db, code, step="", progress=0, ip_addr="", error="", done=False):
    if not _good_code(code): raise OpError("Not found", 404)
    r = db.execute("SELECT * FROM ip_codes WHERE code_hash=?", (_chash(code),)).fetchone()
    if not r or r["status"] in ("done", "revoked"): raise OpError("Not found", 404)
    step = re.sub(r"[^\w .,:()/+-]", "", str(step))[:80]; error = re.sub(r"[^\w .,:()/+'-]", "", str(error))[:200]
    if ip_addr and not re.match(r"^(\d{1,3}\.){3}\d{1,3}$", str(ip_addr)): raise OpError("Bad IP")
    st = "done" if (done and (ip_addr or r["vendor"] == "demo")) else ("failed" if error else "running")
    with tx(db):
        db.execute("UPDATE ip_codes SET status=?,step=?,progress=?,ip=?,error=?,updated=?,payload_enc=? WHERE id=?",
                   (st, step or r["step"], max(0, min(100, int(progress or 0))), ip_addr or r["ip"], error, now(), "" if st == "done" else r["payload_enc"], r["id"]))
        if st == "done": audit(db, None, "ipv4.done", r["server_id"] or "", ip_addr, "")
    return dict()

def ipv4_list(db, server_id=None):
    q = "SELECT c.id,c.server_id,c.vendor,c.status,c.step,c.progress,c.ip,c.error,c.created,c.expires,c.updated,s.name AS server FROM ip_codes c LEFT JOIN servers s ON s.id=c.server_id"
    rows = db.execute(q + (" WHERE c.server_id=?" if server_id else "") + " ORDER BY c.id DESC LIMIT 60", (server_id,) if server_id else ()).fetchall()
    return [dict(r) for r in rows]

def ipv4_revoke(db, actor, cid, ip=""):
    r = db.execute("SELECT id,status FROM ip_codes WHERE id=?", (cid,)).fetchone()
    if not r: raise OpError("Not found", 404)
    db.execute("UPDATE ip_codes SET status=CASE WHEN status='done' THEN status ELSE 'revoked' END,payload_enc='' WHERE id=?", (cid,)); audit(db, actor, "ipv4.revoke", "", "code #%d" % cid, ip)
    return dict()
