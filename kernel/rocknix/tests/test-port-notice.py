#!/usr/bin/env python3
"""What the player reads when a port did not run (bird-port-notice.py)."""
import json
import runpy
import tempfile
from pathlib import Path

P = runpy.run_path(str(Path(__file__).resolve().parents[3] / "bird-port-notice.py"))
message, wrap = P["message"], P["wrap"]

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    ports, notice, log = tmp / "ports", tmp / "notice", tmp / "exit.log"
    (ports / "PortMaster/libs").mkdir(parents=True)

    def port(folder, script, start="", **attr):
        (ports / folder).mkdir(exist_ok=True)
        (ports / folder / "port.json").write_text(json.dumps({"items": [script, folder], "attr": attr}))
        (ports / script).write_text(f'GAMEDIR="/$directory/ports/{folder}"\n{start}\n')
        return str(ports / script)

    def said(script, seconds=3):
        return message(script, 100.0, 100.0 + seconds, notice, ports, log)

    needs = port("sprout", "SPROUT.sh", title="-SPROUT-", rtr=False, inst="Copy the files to sprout/assets.")
    title, text = said(needs)
    assert title == "-SPROUT-" and text.endswith("Copy the files to sprout/assets.")
    assert said(needs, 11) is None, "a port that ran longer"
    assert said(port("ready", "Ready.sh", title="R", rtr=True, inst="Ready to run.")) is None
    assert "does not say which" in said(port("mute", "Mute.sh", title="M", rtr=False, inst=None))[1]

    log.write_text("Bird foreground exit request uptime=99.00\n")
    assert said(needs), "an older exit"
    log.write_text("Bird foreground exit request uptime=101.50\n")
    assert said(needs) is None, "the player left"
    log.unlink()

    # Missing runtime: a list or one name, with or without the ending.
    check = 'runtime="frt_3.5.2"\nharbourmaster runtime_check "${runtime}.squashfs"'
    for runtime in (["frt_3.5.2.squashfs"], "frt_3.5.2"):
        tower = port("tower", "Tower.sh", check, title="T", rtr=True, runtime=runtime)
        assert "frt_3.5.2" in said(tower, 40)[1]
    (ports / "PortMaster/libs/frt_3.5.2.squashfs").write_text("x")
    assert said(tower) is None
    # Only its setup uses this one, so its absence says nothing.
    assert said(port("tool", "Tool.sh", title="T", rtr=True, runtime=["gmtoolkit.squashfs"])) is None

    # Nothing to say: no port.json, a broken one, no script.
    (ports / "Bare.sh").write_text("exit 1\n")
    (ports / "broken").mkdir()
    (ports / "broken/port.json").write_text("{")
    assert said(str(ports / "Bare.sh")) is None and said(str(ports / "Gone.sh")) is None and said("") is None
    # A folder that the script does not name is still found.
    (ports / "SPROUT.sh").write_text("cd somewhere\n")
    assert said(needs)

    for word, part in (("replaced PortMaster-old2\n", "ROMS/Ports/PortMaster-old2"), ("kept\n", "changed nothing"),
                       ("failed\n", "free space"), ("unready\n", "switch the handheld off and on")):
        notice.write_text(word)
        assert part in said("")[1]
        assert said("")[0] == ("GAMES" if word == "unready\n" else "PORTS")
    notice.write_text("unknown\n")
    assert said("") is None

lines = wrap("Caf\u00e9 \u2014 " + "word " * 40 + "\r\n\n\n\nhttps://example.org/" + "x" * 90).split("\n")
assert lines[0].startswith("Cafe - word") and max(map(len, lines)) <= P["COLUMNS"] and "" in lines
print("ok - port notices")
