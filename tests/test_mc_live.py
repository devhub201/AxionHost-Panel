"""Run the Minecraft panel's shell scripts for real, but only inside a temp folder (paths and systemctl are redirected)."""
import os, subprocess, sys, tempfile, textwrap, unittest, base64
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mc_ops

class Live(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.R = self.d + "/mc"; self.B = self.d + "/bk"; self.bin = self.d + "/bin"
        os.makedirs(self.R + "/logs"); os.makedirs(self.R + "/plugins"); os.makedirs(self.bin)
        open(self.R + "/server.properties", "w").write("motd=hi\nserver-port=25565\n")
        open(self.R + "/.axion_version", "w").write("1.21.4\n")
        open(self.R + "/world.dat", "w").write("WORLD-1")
        open(self.R + "/plugins/a.jar", "w").write("PK"); open(self.R + "/plugins/b.jar.disabled", "w").write("PK")
        open(self.R + "/logs/latest.log", "w").write("[10:00:00] [Server thread/INFO]: Done (3.2s)! For help, type \"help\"\n[10:01:00] [Server thread/INFO]: Steve joined the game\n[10:01:30] [Server thread/INFO]: Alex joined the game\n[10:02:00] [Server thread/INFO]: Steve left the game\n")
        sysctl = textwrap.dedent('''\
            #!/bin/sh
            case "$1" in is-active) echo ${FAKE_STATE:-active};; show) echo 0;; stop|start|restart) echo "$@" >> %s/sysctl.log;; esac; exit 0''' % self.d)
        open(self.bin + "/systemctl", "w").write(sysctl); os.chmod(self.bin + "/systemctl", 0o755)
    def run_op(self, op, args=None, **env):
        s = mc_ops.build(op, args or {}).replace("/opt/minecraft-backups", self.B).replace("R=/opt/minecraft", "R=" + self.R).replace("/run/axion_mc_du", self.d + "/du").replace("/run/minecraft.stdin", self.d + "/stdin")
        e = dict(os.environ, PATH=self.bin + ":" + os.environ["PATH"], **env)
        r = subprocess.run(["sh", "-s"], input=s, capture_output=True, text=True, env=e, timeout=60); return mc_ops.parse(r.stdout + r.stderr)
    def test_status_fields_and_players(self):
        ok, t = self.run_op("status"); self.assertTrue(ok, t)
        kv = dict(l.split(" ", 1) if " " in l else (l, "") for l in t.split("AXMC_LOG")[0].splitlines())
        self.assertEqual(kv["STATE"], "active"); self.assertEqual(kv["VER"], "1.21.4"); self.assertEqual(kv["PORT"], "25565"); self.assertEqual(kv["PLAYERS"], "Alex")
        self.assertIn("DISK", kv); self.assertIn("XMX", kv); self.assertTrue(t.split("AXMC_LOG")[1].strip().startswith("[10:00:00]"))
    def test_no_players_when_offline(self):
        ok, t = self.run_op("status", FAKE_STATE="inactive"); self.assertTrue(ok); self.assertIn("\nPLAYERS \n", "\n" + t.split("AXMC_LOG")[0] + "\n")
    def test_plugins_lists_disabled(self):
        ok, t = self.run_op("plugins"); self.assertTrue(ok); names = sorted(l.split("\t")[1] for l in t.splitlines() if l)
        self.assertEqual(names, ["a.jar", "b.jar.disabled"])
    def test_plugin_remove_disabled(self):
        ok, t = self.run_op("plugin_remove", {"name": "b.jar.disabled"}); self.assertTrue(ok, t); self.assertFalse(os.path.exists(self.R + "/plugins/b.jar.disabled"))
    def test_backup_create_list_restore_delete(self):
        ok, t = self.run_op("backup_create"); self.assertTrue(ok, t)
        ok, t = self.run_op("backups"); self.assertTrue(ok); rows = [l.split("\t") for l in t.splitlines() if l]; self.assertEqual(len(rows), 1)
        name = rows[0][2]; self.assertTrue(mc_ops.BK_RE.match(name))
        open(self.R + "/world.dat", "w").write("CHANGED"); os.remove(self.R + "/plugins/a.jar")
        ok, t = self.run_op("backup_restore", {"name": name}); self.assertTrue(ok, t)
        self.assertEqual(open(self.R + "/world.dat").read(), "WORLD-1"); self.assertTrue(os.path.exists(self.R + "/plugins/a.jar"))
        log = open(self.d + "/sysctl.log").read(); self.assertIn("stop minecraft", log); self.assertIn("start minecraft", log)
        ok, t = self.run_op("backup_delete", {"name": name}); self.assertTrue(ok); self.assertEqual(os.listdir(self.B), [])
    def test_backup_keeps_only_five(self):
        for i in range(7):
            open(self.B + "/x", "w") if False else None
            os.makedirs(self.B, exist_ok=True); p = "%s/mc-20260101-00000%d.tar.gz" % (self.B, i); open(p, "w").write("x"); os.utime(p, (1000 + i, 1000 + i))
        ok, t = self.run_op("backup_create"); self.assertTrue(ok, t); self.assertEqual(len(os.listdir(self.B)), 5)
    def test_restore_rejects_damaged_file(self):
        os.makedirs(self.B, exist_ok=True); open(self.B + "/mc-20260101-000000.tar.gz", "w").write("not a tar")
        ok, t = self.run_op("backup_restore", {"name": "mc-20260101-000000.tar.gz"}); self.assertFalse(ok); self.assertIn("damaged", t)
        self.assertFalse(os.path.exists(self.d + "/sysctl.log"))           # never stopped the server for a bad file
    def test_bad_names(self):
        for n in ("../etc", "mc-1.tar.gz", "mc-20260101-000000.tar.gz;id", ""):
            for op in ("backup_restore", "backup_delete"):
                with self.assertRaises(ValueError): mc_ops.build(op, {"name": n})
    def test_world_repair_moves_world_and_restarts(self):
        for d in ("world", "world_nether", "world_the_end"): os.makedirs(self.R + "/" + d); open(self.R + "/" + d + "/level.dat", "w").write("")
        os.makedirs(self.R + "/keepme"); ok, t = self.run_op("world_repair"); self.assertTrue(ok, t)
        for d in ("world", "world_nether", "world_the_end"): self.assertFalse(os.path.exists(self.R + "/" + d), d)
        self.assertTrue(os.path.isdir(self.R + "/keepme")); self.assertTrue(os.path.isdir(self.R + "/plugins"))
        broken = [x for x in os.listdir(self.B) if x.startswith("broken-world-")]; self.assertEqual(len(broken), 1)
        self.assertTrue(os.path.exists(self.B + "/" + broken[0] + "/world/level.dat")); self.assertTrue(os.path.exists(self.B + "/" + broken[0] + "/world_nether"))
        log = open(self.d + "/sysctl.log").read(); self.assertIn("stop minecraft", log); self.assertIn("start minecraft", log)
    def test_world_repair_uses_level_name_and_is_rate_limited(self):
        open(self.R + "/server.properties", "w").write("level-name=Lobby\nserver-port=25565\n")
        for d in ("Lobby", "Lobby_nether", "world"): os.makedirs(self.R + "/" + d)
        ok, t = self.run_op("world_repair"); self.assertTrue(ok, t); self.assertFalse(os.path.exists(self.R + "/Lobby")); self.assertTrue(os.path.isdir(self.R + "/world"), "an unrelated 'world' must stay")
        os.makedirs(self.R + "/Lobby"); ok, t = self.run_op("world_repair"); self.assertFalse(ok); self.assertIn("a moment ago", t); self.assertTrue(os.path.isdir(self.R + "/Lobby"), "second repair must not touch the fresh world")
    def test_world_repair_refuses_odd_level_name(self):
        open(self.R + "/server.properties", "w").write("level-name=../etc\n"); ok, t = self.run_op("world_repair"); self.assertFalse(ok); self.assertIn("Unusual world name", t)
    def test_status_flags_damaged_world(self):
        j = self.bin + "/journalctl"; open(j, "w").write("#!/bin/sh\n[ -n \"$FAKE_JOURNAL\" ] && echo 'java[1]: java.lang.IllegalStateException: No key dimensions in MapLike[{}]'\nexit 0\n"); os.chmod(j, 0o755)
        ok, t = self.run_op("status", FAKE_STATE="activating", FAKE_JOURNAL="1"); self.assertTrue(ok); self.assertIn("\nCRASH world\n", "\n" + t.split("AXMC_LOG")[0] + "\n")
        ok, t = self.run_op("status", FAKE_STATE="activating"); self.assertIn("\nCRASH \n", "\n" + t.split("AXMC_LOG")[0] + "\n")
        ok, t = self.run_op("status", FAKE_STATE="active", FAKE_JOURNAL="1"); self.assertIn("\nCRASH \n", "\n" + t.split("AXMC_LOG")[0] + "\n")

if __name__ == "__main__": unittest.main()
