#!/usr/bin/env python3
"""Require each passive trip in a DTB to reference a nonempty cooling map.

With no argument, also apply the shipping overlay (tools/system/cpu-cooling.dtso)
to a tree with the board's CPU zone and check what it maps.
"""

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


OVERLAY = Path(__file__).resolve().parents[3] / "tools/system/cpu-cooling.dtso"
# The board tree's CPU zone and CPU labels, as sun50i-h616.dtsi has them.
BOARD = """ /dts-v1/;
    / {
        cpus {
            cpu0: cpu@0 { #cooling-cells = <2>; };
            cpu1: cpu@1 { #cooling-cells = <2>; };
            cpu2: cpu@2 { #cooling-cells = <2>; };
            cpu3: cpu@3 { #cooling-cells = <2>; };
        };
        thermal-zones {
            cpu-thermal {
                trips {
                    cpu_threshold: cpu-trip-0 { temperature = <60000>; type = "passive"; };
                    cpu_target: cpu-trip-1 { temperature = <70000>; type = "passive"; };
                    cpu_critical: cpu-trip-2 { temperature = <110000>; type = "critical"; };
                };
            };
            gpu-thermal {
                trips {
                    gpu_temp_critical: gpu-trip-0 { temperature = <110000>; type = "critical"; };
                };
            };
        };
    };
"""


def overlay_test():
    with tempfile.TemporaryDirectory(prefix="bird-thermal-overlay-test-") as tmp:
        base, dtbo, out = (Path(tmp) / name for name in ("base.dtb", "cooling.dtbo", "out.dtb"))
        subprocess.run(["dtc", "-q", "-@", "-I", "dts", "-O", "dtb", "-o", base],
                       input=BOARD, text=True, check=True)
        subprocess.run(["dtc", "-q", "-@", "-I", "dts", "-O", "dtb", "-o", dtbo, OVERLAY], check=True)
        subprocess.run(["fdtoverlay", "-i", base, "-o", out, dtbo], check=True)
        assert unused_passive_trips(out) == []

        def get(node, name, kind="x"):
            cmd = ["fdtget", "-t", kind, str(out), node, name]
            return subprocess.check_output(cmd, text=True).split()

        trips = "/thermal-zones/cpu-thermal/trips"
        cpus = [get(f"/cpus/cpu@{n}", "phandle")[0] for n in range(4)]
        maps = "/thermal-zones/cpu-thermal/cooling-maps"
        # Warm: at most one step down. Hot: as far as the CPU goes.
        for node, trip, upper in (("map-cpu-warm", "cpu-trip-0", "1"),
                                  ("map-cpu-hot", "cpu-trip-1", "ffffffff")):
            assert get(f"{maps}/{node}", "trip") == get(f"{trips}/{trip}", "phandle")
            assert get(f"{maps}/{node}", "cooling-device") == \
                [cell for cpu in cpus for cell in (cpu, "0", upper)]
        # The critical trips and the GPU zone stay as the board has them.
        assert get(f"{trips}/cpu-trip-2", "temperature", "u") == ["110000"]
        listing = subprocess.check_output(["fdtget", "-l", str(out), "/thermal-zones/gpu-thermal"], text=True)
        assert listing.split() == ["trips"]


if __name__ == "__main__":
    needed = ["fdtget"] + (["dtc", "fdtoverlay"] if len(sys.argv) == 1 else [])
    if not all(shutil.which(tool) for tool in needed):
        print("SKIP: dtc, fdtget or fdtoverlay is not installed")
        sys.exit(77)
    if len(sys.argv) == 1:
        fixture_test()
        overlay_test()
    elif len(sys.argv) == 2:
        missing = unused_passive_trips(sys.argv[1])
        if missing:
            sys.exit("passive trips without cooling maps: " + ", ".join(missing))
    else:
        sys.exit(f"usage: {sys.argv[0]} [DTB]")
    print("ok - passive trips have cooling maps")
