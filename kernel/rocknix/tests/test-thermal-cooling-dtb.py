#!/usr/bin/env python3
"""Require each passive trip in a DTB to reference a nonempty cooling map."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def unused_passive_trips(dtb):
    def children(node):
        return subprocess.check_output(["fdtget", "-l", str(dtb), node], text=True).split()

    def prop(node, name, kind):
        cmd = ["fdtget", "-t", kind, "-d", "", str(dtb), node, name]
        return subprocess.check_output(cmd, text=True).split()

    unmapped = []
    for zone in children("/thermal-zones"):
        zpath = f"/thermal-zones/{zone}"
        nodes = children(zpath)
        trips = f"{zpath}/trips"
        mapped = set()
        if "cooling-maps" in nodes:
            prefix = f"{zpath}/cooling-maps"
            for node in children(prefix):
                path = f"{prefix}/{node}"
                if prop(path, "cooling-device", "x"):
                    mapped.update(prop(path, "trip", "x"))
        for name in children(trips) if "trips" in nodes else []:
            path = f"{trips}/{name}"
            if prop(path, "type", "s") != ["passive"]:
                continue
            handles = prop(path, "phandle", "x")
            if not handles or handles[0] not in mapped:
                unmapped.append(path)
    return unmapped


def fixture_test():
    source = """ /dts-v1/;
        / {
            cpu: cooling { #cooling-cells = <2>; };
            thermal-zones {
                cpu-thermal {
                    trips {
                        warm: warm { type = "passive"; };
                        hot: hot { type = "passive"; };
                        crit: crit { type = "critical"; };
                    };
                    cooling-maps {
                        map0 { trip = <&warm>; cooling-device = <&cpu 0 1>; };
                        map1 { trip = <&hot>; cooling-device = <&cpu 0 2>; };
                    };
                };
            };
        };
    """
    cases = [
        (source, []),
        (source.replace("trip = <&hot>;", "trip = <&crit>;"), ["hot"]),
        (source.replace("cooling-device = <&cpu 0 1>;", ""), ["warm"]),
        (source.replace('hot: hot { type = "passive"; };',
                        'hot: hot { type = "critical"; };')
               .replace("map1 { trip = <&hot>; cooling-device = <&cpu 0 2>; };", ""), []),
    ]
    with tempfile.TemporaryDirectory(prefix="bird-thermal-map-test-") as tmp:
        dtb = Path(tmp) / "fixture.dtb"
        for dts, expected in cases:
            subprocess.run(["dtc", "-I", "dts", "-O", "dtb", "-o", dtb],
                           input=dts, text=True, check=True)
            missing = [Path(path).name for path in unused_passive_trips(dtb)]
            assert missing == expected, (missing, expected)


if __name__ == "__main__":
    if not shutil.which("fdtget") or (len(sys.argv) == 1 and not shutil.which("dtc")):
        print("SKIP: dtc/fdtget are not installed")
        sys.exit(77)
    if len(sys.argv) == 1:
        fixture_test()
    elif len(sys.argv) == 2:
        missing = unused_passive_trips(sys.argv[1])
        if missing:
            sys.exit("passive trips without cooling maps: " + ", ".join(missing))
    else:
        sys.exit(f"usage: {sys.argv[0]} [DTB]")
    print("ok - passive trips have cooling maps")
