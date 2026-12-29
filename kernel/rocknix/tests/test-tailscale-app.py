#!/usr/bin/env python3
"""The Tailscale app's screens (apps/tailscale) with a stand-in for upstream's
program. The real one was run against a Headscale server by hand (docs/SYNC.md)."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
spec = importlib.util.spec_from_file_location("screen_tests", HERE/"test-sync-screens.py")
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)
sys.path.insert(0, str(ROOT/"apps/tailscale"))
import tailscale_app as A  # noqa: E402

row = P.row
# $HOME/net is the state, $HOME/calls what was asked.
PROGRAM = r"""#!/bin/sh
shift
echo "$*" >>"$HOME/calls"
[ -e "$HOME/socket" ] || exit 1
case $1 in
status) cat "$HOME/net" ;;
up) echo '{"BackendState":"NeedsLogin","AuthURL":"https://login.example/a/1"}' >"$HOME/net"; exec sleep 30 ;;
ping) echo "pong from home (100.64.0.1) via 192.0.2.1:41641 in 12ms" ;;
esac
"""
DAEMON = """#!/bin/sh
touch "$HOME/socket"
trap 'rm "$HOME/socket"; exit' TERM
while :; do sleep 0.05; done
"""
PEERS = {"BackendState": "Running", "Peer": {
    "a": {"HostName": "old", "DNSName": "old.x.ts.net.", "TailscaleIPs": ["100.64.0.9"], "Online": False},
    "b": {"HostName": "home", "DNSName": "home.x.ts.net.", "TailscaleIPs": ["100.64.0.1"], "Online": True}}}


class Tailscale(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home)
        (self.home/"bin").mkdir()
        for name, text in (("tailscale", PROGRAM), ("tailscale-wifi", DAEMON), ("bird-phone", P.PHONE)):
            (self.home/"bin"/name).write_text(text)
            (self.home/"bin"/name).chmod(0o755)
        A.HERE = self.home
        old = os.environ.get("HOME", "/")
        self.addCleanup(lambda: os.environ.update(HOME=old))
        os.environ["HOME"] = str(self.home)
        P.S.PHONE = str(self.home/"bin/bird-phone")
        self.net({"BackendState": "NeedsLogin"})

    def net(self, value):
        (self.home/"net").write_text(json.dumps(value))

    def person(self, *answers):
        who = P.Person(self, *answers)
        app = A.Tailscale(who, self.home)
        try:
            app.main()
        finally:
            app.offline()
        self.assertEqual(who.answers, [])
        self.assertFalse((self.home/"socket").exists(), "the daemon stays behind")
        return who

    def test_sign_in_and_out(self):
        self.person(("CONNECT", row(0)), ("https://login.example/a/1", lambda: self.net(PEERS)),
                    ("DEVICES", row(0)), ("home", row(0)), ("message", "ok"), ("home", "back"), ("DEVICES", "back"))
        self.assertTrue((self.home/"on").exists())
        up = next(c for c in (self.home/"calls").read_text().splitlines() if c.startswith("up"))
        self.assertIn("--shields-up", up)
        self.person(("DEVICES", row(1)), ("DEVICES", "back"))
        self.assertFalse((self.home/"on").exists())
        self.person(("DEVICES", row(3)), ("SIGN OUT", "yes"), ("CONNECT", "back"))
        self.assertIn("logout", (self.home/"calls").read_text())

    def test_online_first_and_an_ended_sign_in(self):
        (self.home/"sign-in.json").write_text('{"signed": true, "on": true}')
        self.net(PEERS)
        who = self.person(("DEVICES", row(0)), ("home", "back"), ("DEVICES", "back"))
        self.assertEqual(next(p for p in who.pages if "home" in p)[4:], ("home", "100.64.0.1", "old", "OFFLINE"))
        self.net({"BackendState": "NeedsLogin"})
        self.person(("DEVICES", row(0)), ("This sign-in has run out. Connect again.", "ok"), ("CONNECT", "back"))


if __name__ == "__main__":
    unittest.main()
