"""Minecraft (Paper) installer: PaperMC downloads API v3 logic, run against a fake curl (no network)."""
import os, subprocess, sys, tempfile, textwrap, json, hashlib, zipfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import apps_catalog as ac

SCRIPT = ac.S["minecraft"]
a = SCRIPT.index('UA="AxionHost-Panel'); b = SCRIPT.index('echo "eula=true"')
LOGIC = SCRIPT[a:b]

def mk(d):
    jar = os.path.join(d, "good.jar")
    with zipfile.ZipFile(jar, "w") as z: z.writestr("junk.bin", os.urandom(1_200_000))
    sha = hashlib.sha256(open(jar, "rb").read()).hexdigest()
    def build(i, ch, name): return {"id": i, "channel": ch, "downloads": {"server:default": {"name": name, "url": "https://fill-data.papermc.io/%s" % name, "checksums": {"sha256": sha}}}}
    proj = {"project": {"id": "paper"}, "versions": {"26.1": ["26.1.2", "26.1.1"], "1.21": ["1.21.11", "1.21.10"]}}
    builds = {"26.1.2": [build(5, "ALPHA", "p5.jar")],                       # newest version: alpha only
              "26.1.1": [build(9, "BETA", "p9.jar"), build(8, "STABLE", "p8.jar"), build(7, "STABLE", "p7.jar")],
              "1.21.11": [build(120, "STABLE", "p120.jar")], "1.21.10": [build(99, "STABLE", "p99.jar")]}
    open(os.path.join(d, "proj.json"), "w").write(json.dumps(proj))
    for v, b in builds.items(): open(os.path.join(d, "b_%s.json" % v), "w").write(json.dumps(b))
    fake = textwrap.dedent('''\
        #!/bin/bash
        D=%s; out=""; url=""
        while [ $# -gt 0 ]; do case "$1" in -o) out="$2"; shift 2;; -H|--retry) shift 2;; -*) shift;; *) url="$1"; shift;; esac; done
        echo "$url" >> $D/calls.log
        case "$url" in
          https://fill.papermc.io/v3/projects/paper) cat $D/proj.json;;
          https://fill.papermc.io/v3/projects/paper/versions/*/builds) v=${url#*/versions/}; v=${v%%/*}; [ -f $D/b_$v.json ] && cat $D/b_$v.json || exit 22;;
          https://fill-data.papermc.io/*) if [ -n "$BAD" ]; then head -c 2000 /dev/urandom > "$out"; else cp $D/good.jar "$out"; fi;;
          *) exit 22;;
        esac''' % d)
    p = os.path.join(d, "bin"); os.makedirs(p); open(os.path.join(p, "curl"), "w").write(fake); os.chmod(os.path.join(p, "curl"), 0o755)
    return p

def run(version, bad=""):
    d = tempfile.mkdtemp(); binp = mk(d)
    work = os.path.join(d, "mc")
    prog = 'die(){ echo "DIE:$*"; exit 9; }; ax(){ :; }; need(){ :; }\nAX_VERSION="%s"\n%s\nmkdir -p "%s"; echo "V=$V B=$B"' % (version, LOGIC.replace("/opt/minecraft", work), work)
    prog = prog.replace('mkdir -p /opt/minecraft; cd /opt/minecraft', 'mkdir -p "%s"; cd "%s"' % (work, work))
    env = dict(os.environ, PATH=binp + ":" + os.environ["PATH"], BAD=bad)
    r = subprocess.run(["bash", "-c", prog], capture_output=True, text=True, env=env)
    return r.stdout.strip(), r.stderr.strip(), open(os.path.join(d, "calls.log")).read() if os.path.exists(os.path.join(d, "calls.log")) else ""

class PaperTest(unittest.TestCase):
    def test_no_v2_api_left(self): self.assertNotIn("api.papermc.io", SCRIPT)
    def test_user_agent_sent(self): self.assertIn("User-Agent", SCRIPT)
    def test_latest_skips_alpha_only_version(self):
        o, e, c = run("latest"); self.assertEqual(o, "V=26.1.1 B=8", (o, e))      # 26.1.2 has only ALPHA -> next version, newest STABLE build
    def test_pinned_stable(self):
        o, e, c = run("1.21.10"); self.assertEqual(o, "V=1.21.10 B=99", (o, e))
    def test_pinned_alpha_only_is_allowed_when_user_typed_it(self):
        o, e, c = run("26.1.2"); self.assertEqual(o, "V=26.1.2 B=5", (o, e))
    def test_unknown_version_message(self):
        o, e, c = run("1.7.10"); self.assertIn("DIE:PaperMC has no build for Minecraft 1.7.10", o)
    def test_garbage_download_rejected(self):
        o, e, c = run("1.21.10", bad="1"); self.assertIn("DIE:", o); self.assertNotIn("V=", o)
    def test_version_field_accepts_new_numbering(self):
        import re
        f = [f for app in ac.APPS for f in app.get("fields", []) if app["id"] == "minecraft" and f["key"] == "version"] if isinstance(ac.APPS, list) else []
        rx = re.compile(r"^(latest|\d{1,2}\.\d{1,2}(\.\d{1,2})?)$")
        for ok in ("latest", "1.21.4", "26.1", "26.1.2"): self.assertTrue(rx.match(ok), ok)
        for bad in ("", "1", "latest;rm", "1.21.4 ", "../1.21"): self.assertFalse(rx.match(bad), bad)
        self.assertIn(r'^(latest|\d{1,2}\.\d{1,2}(\.\d{1,2})?)$', open(os.path.join(os.path.dirname(ac.__file__), "apps_catalog.py")).read())

if __name__ == "__main__": unittest.main(verbosity=1)
