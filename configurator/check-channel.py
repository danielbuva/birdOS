#!/usr/bin/env python3
"""What only the real release address can show about the address for update files.

usage: check-channel.py [--make --owner-said-yes]

Uploads 3 MB of random bytes to the update-files release, asks for them the way a
handheld does (curl, redirects, going on in the middle, a file that isn't there),
reads the dates of each server's certificate, and deletes the probe. --make creates the
release first, which needs the owner's own yes: its watchers are told of a new release.
"""
import argparse
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent


def ask(url: str, start: int = 0, proto: str = "=https"):
    """(curl's status, the server's last answer, the bytes, the address they came from)."""
    with tempfile.NamedTemporaryFile() as body:
        done = subprocess.run(
            ["curl", "-q", "-sSL", "-f", "--proto", proto, "--proto-redir", proto, "-A", "birdOS",
             "--connect-timeout", "15", "-o", body.name, "-w", "%{response_code} %{url_effective}",
             *(["-C", str(start)] if start else []), "--url", url], capture_output=True, text=True)
        code, _, where = done.stdout.partition(" ")
        return done.returncode, int(code or 0), Path(body.name).read_bytes(), where


def transfers(base: str, data: bytes, proto: str = "=https"):
    """[(what, passed)], and the hosts that were asked."""
    status, code, body, where = ask(base + "/probe", proto=proto)
    hosts = {urlsplit(base).netloc, urlsplit(where).netloc} - {""}
    found = [("the whole file arrives, through any redirect", (status, code, body) == (0, 200, data))]
    status, code, body, _ = ask(base + "/probe", len(data) // 3, proto=proto)
    found.append(("a broken-off download goes on in the middle", (status, code, body) == (0, 206, data[len(data) // 3:])))
    found.append(("a file that isn't there says 404", ask(base + "/not-there", proto=proto)[1] == 404))
    gone = base.rsplit("/", 1)[0] + "/no-such-release/newest"
    found.append(("a release that isn't there says 404", ask(gone, proto=proto)[1] == 404))
    return found, sorted(hosts)


def dates(host: str) -> str:
    seen = subprocess.run(["openssl", "s_client", "-connect", f"{host}:443", "-servername", host],
                          input="", capture_output=True, text=True, timeout=30).stdout
    return subprocess.run(["openssl", "x509", "-noout", "-issuer", "-startdate", "-enddate"], input=seen,
                          capture_output=True, text=True).stdout.strip().replace("\n", "; ")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--make", action="store_true")
    parser.add_argument("--owner-said-yes", action="store_true")
    args = parser.parse_args()
    step = runpy.run_path(str(HERE / "publish-update.py"))
    gh, tag, base = step["gh"], step["TAG"], step["PLACE"]
    if gh("release", "view", tag).returncode:
        if not (args.make and args.owner_said_yes):
            raise SystemExit(f"there is no release {tag}; --make --owner-said-yes creates it")
        made = gh("release", "create", tag, "--prerelease", "--title", "Files", "--notes",
                  "Encrypted data.")
        if made.returncode:
            raise SystemExit(made.stderr)
    data = os.urandom(3 << 20)
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "probe").write_bytes(data)
        sent = gh("release", "upload", tag, str(Path(tmp) / "probe"), "--clobber")
        if sent.returncode:
            raise SystemExit(sent.stderr)
    try:
        found, hosts = transfers(base, data)
        for what, passed in found:
            print("ok  " if passed else "FAIL", what)
        for host in hosts:
            print(f"{host}: {dates(host)}")
        print("A handheld whose clock is before a start date above can't connect until the time has come over Wi-Fi.")
    finally:
        if gh("release", "delete-asset", tag, "probe", "-y").returncode:
            print("The probe file is still on the release.")
    sys.exit(0 if all(passed for _, passed in found) else 1)


if __name__ == "__main__":
    main()
