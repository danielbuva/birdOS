#!/usr/bin/env python3
"""Dot's Mac gateway: refuses by default, never reaches A, gates power,
verifies builds and takes a unit away when it stops answering."""
import fcntl
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
GATEWAY = ROOT / "tools/cloud/gateway.py"

FAKE = r'''#!/usr/bin/env python3
import os, sys
from pathlib import Path
state = Path(os.environ["FAKE_STATE"])
with open(state / "calls", "a") as f: f.write(" ".join(sys.argv[1:]) + "\n")
mode = (state / "mode").read_text().strip() if (state / "mode").exists() else "ok"
if sys.argv[1:2] == ["run"]:
    print({"ok": "55 Charging 1", "low": "15 Discharging 1", "unplugged": "60 Discharging 0"}.get(mode, "55 Charging 1"))
elif sys.argv[1:2] == ["snapshot"]:
    sys.exit(1 if mode == "dead" else 0)
elif sys.argv[1:2] == ["bench"]:
    if mode == "dead": sys.exit(1)
    print("bench", *sys.argv[2:])
'''


def make_env(tmp):
    repo, home, state = tmp / "repo", tmp / "home", tmp / "state"
    wrappers = repo / "kernel/work/integration-08fe2b7"
    wrappers.mkdir(parents=True)
    state.mkdir()
    for unit in "ABC":
        (wrappers / f"{unit}.py").write_text(FAKE)
    env = {k: v for k, v in os.environ.items() if not k.startswith("SSH_")}
    return dict(env, BIRDGW_REPO=str(repo), BIRDGW_HOME=str(home), FAKE_STATE=str(state),
                BIRDGW_RECHECK_SECONDS="0"), repo, home, state


def request(env, command, data=b""):
    run_env = dict(env, SSH_ORIGINAL_COMMAND=command)
    return subprocess.run([sys.executable, "-B", str(GATEWAY)], input=data, env=run_env,
                          capture_output=True, timeout=60)


def admin(env, *args):
    out = subprocess.run([sys.executable, "-B", str(GATEWAY), *args], env=env, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def refused(result, text):
    assert result.returncode == 3, (result.returncode, result.stdout, result.stderr)
    assert text in result.stderr.decode(), result.stderr


def build_tar(files, sums=None, extra=()):
    buffer = io.BytesIO()
    import hashlib
    lines = sums if sums is not None else "".join(
        f"{hashlib.sha256(body).hexdigest()}  {name}\n" for name, body in sorted(files.items()))
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for name, body in list(files.items()) + [("SHA256SUMS", lines.encode())] + list(extra):
            info = tarfile.TarInfo(name)
            info.size = len(body)
            archive.addfile(info, io.BytesIO(body))
    return buffer.getvalue()


def main():
    with tempfile.TemporaryDirectory() as temp:
        env, repo, home, state = make_env(Path(temp))
        calls = state / "calls"

        # Nothing is enabled until dani turns it on.
        assert json.loads(request(env, "status").stdout)["enabled"] == []
        refused(request(env, "snapshot C"), "not enabled")
        refused(request(env, "put-build x"), "not enabled")
        refused(request(env, "inputs"), "not enabled")
        assert not calls.exists(), "a refused request reached a wrapper"

        # A is never reachable, even if someone edits the enabled file.
        home.mkdir(exist_ok=True)
        (home / "enabled").write_text("A\nB\nC\nfiles\n")
        refused(request(env, "snapshot A"), "only B or C")
        refused(request(env, "bench A mem"), "only B or C")
        assert not calls.exists()
        admin(env, "disable", "all")
        out = subprocess.run([sys.executable, "-B", str(GATEWAY), "enable", "A"], env=env, capture_output=True)
        assert out.returncode != 0 and admin(env, "status")["enabled"] == []
        assert admin(env, "enable", "C")["enabled"] == ["C"]

        # No shell, no unknown verbs, no extra arguments.
        for bad in ("ssh C", "run C id", "bench C ssh", "bench C mem; reboot", "bench C boot 11",
                    "bench C boot 0", "trial C run source 601", "trial C run other 10",
                    "trial C run source 10 a b", "logs C extra", "snapshot", "rm -rf /", "'"):
            refused(request(env, bad), "")
        assert not calls.exists(), calls.read_text()

        # Power gate before benchmarks.
        assert request(env, "snapshot C").returncode == 0
        result = request(env, "bench C mem")
        assert result.returncode == 0 and b"bench mem" in result.stdout, result
        (state / "mode").write_text("low")
        refused(request(env, "bench C mem"), "under 20%")
        (state / "mode").write_text("unplugged")
        refused(request(env, "bench C boot 2"), "external power")
        (state / "mode").write_text("ok")
        result = request(env, "bench C boot 2")
        assert b"bench boot -n 2 --clock" in result.stdout, result
        assert "bench boot -n 2 --clock" in calls.read_text()

        # One request at a time per unit.
        with open(home / "C.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            refused(request(env, "snapshot C"), "busy")

        # A unit that stops answering is marked hung and taken away, without retries.
        (state / "mode").write_text("dead")
        before = calls.read_text().count("bench mem")
        refused(request(env, "bench C mem"), "marked hung")
        assert calls.read_text().count("bench mem") == before + 1
        assert (home / "hung-C").exists()
        assert admin(env, "status")["enabled"] == []
        (state / "mode").write_text("ok")
        admin(env, "enable", "C")
        refused(request(env, "snapshot C"), "marked hung")
        (home / "hung-C").unlink()

        # Builds: verified against SHA256SUMS, nothing unsafe, two kept.
        admin(env, "enable", "files")
        inbox = repo / "kernel/work/cloud-inbox"
        files = {"linux/Image": b"kernel", "early/base.cpio.gz": b"early", "console-multilib/SYSTEM": b"sys"}
        result = request(env, "put-build one", build_tar(files))
        assert result.returncode == 0, result.stderr
        assert (inbox / "one/linux/Image").read_bytes() == b"kernel"
        refused(request(env, "put-build one", build_tar(files)), "already exists")
        refused(request(env, "put-build bad", build_tar(files, sums="0" * 64 + "  linux/Image\n")),
                "checksum mismatch")
        refused(request(env, "put-build extra", build_tar(files, extra=[("stray", b"x")])), "outside SHA256SUMS")
        refused(request(env, "put-build up", build_tar({"../escape": b"x"})), "unsafe")
        refused(request(env, "put-build ../x", build_tar(files)), "bad build name")
        assert not (repo / "kernel/work/escape").exists()
        assert sorted(p.name for p in inbox.iterdir()) == ["one"], list(inbox.iterdir())
        for name in ("two", "three"):
            assert request(env, f"put-build {name}", build_tar(files)).returncode == 0
        assert sorted(p.name for p in inbox.iterdir()) == ["three", "two"]

        # Test inputs go out only as the two pinned trees.
        work = repo / "kernel/work"
        for tree in ("rocknix-system-exact-20260701", "rocknix-official-initramfs-20260701"):
            (work / tree / "usr").mkdir(parents=True)
            (work / tree / "usr/file").write_text(tree)
        result = request(env, "inputs")
        assert result.returncode == 0, result.stderr
        names = tarfile.open(fileobj=io.BytesIO(result.stdout)).getnames()
        assert {n.split("/")[0] for n in names} == {"rocknix-system-exact-20260701",
                                                     "rocknix-official-initramfs-20260701"}

        log = (home / "gateway.log").read_text().splitlines()
        assert all(json.loads(line) for line in log) and any("refused" in line for line in log)

        # tree_digest ignores ownership and times but not bytes, modes or links.
        sys.path.insert(0, str(ROOT / "tools/cloud"))
        import tree_digest
        a = tree_digest.digest(str(work), ["rocknix-system-exact-20260701"])
        os.utime(work / "rocknix-system-exact-20260701/usr/file", (0, 0))
        assert tree_digest.digest(str(work), ["rocknix-system-exact-20260701"]) == a
        os.chmod(work / "rocknix-system-exact-20260701/usr/file", 0o755)
        assert tree_digest.digest(str(work), ["rocknix-system-exact-20260701"]) != a

    for script in ("bootstrap.sh", "mac.sh"):
        subprocess.run(["bash", "-n", str(ROOT / "tools/cloud" / script)], check=True)
    subprocess.run(["sh", "-n", str(ROOT / "tools/cloud/gateway-install.sh")], check=True)
    print("cloud gateway: PASS")


if __name__ == "__main__":
    main()
