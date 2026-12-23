#!/usr/bin/env python3
"""Read-only KNULLI active SHARE evidence from explicit simulated SD1/SD2 images.

This consumes a boot configuration and filesystem UUID evidence; it is not
proof of what was mounted on a particular handheld's last boot and does not
restore data. No actual cards, devices, mounts or writes to source images.

Source contract (KNULLI pin 57afa662009641d181f57241bcc480119b131530):
- RG34XX-SP boot config: board/allwinner/h700/rg34xx-sp/knulli-boot.conf#L1-L17
- sharedevice parsing and branches: board/fsoverlay/etc/init.d/S11share#L20-L35 and #L285-L359
- actual next partition: package/system/knulli-scripts/scripts/knulli-part#L17-L32
Desktop deliberately holds missing, conflicting and fallback cases instead
of adopting the runtime's fallback behavior.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

import simulate_card as cards
import simulate_image as fat
from layout_probe import LayoutProbeError

BOOT_CONF = "knulli-boot.conf"
BOOT_CONFIG_LIMIT = 64 * 1024
SETTING = re.compile(r"^ *sharedevice=(.*)$")
DEV_SETTING = re.compile(r"DEV ([^\s]+)")


def _safe_image(path):
    image, identity = fat._image(path)
    if any(Path(base) == image or Path(base) in image.parents
           for base in ("/dev", "/proc", "/sys")):
        raise fat.SimulationError("device and kernel pseudo-filesystem paths are not supported")
    return image, identity


def _ordinary_file(path):
    try:
        return stat.S_ISREG(path.lstat().st_mode)
    except FileNotFoundError:
        return False


def _read_config(path):
    if not _ordinary_file(path):
        return "invalid", [], "boot marker is not an ordinary file"
    if path.stat().st_size > BOOT_CONFIG_LIMIT:
        return "invalid", [], "boot configuration exceeds the prototype size limit"
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeError:
        return "invalid", [], "boot configuration is not readable UTF-8"
    values = []
    for line in text.split("\n"):
        # The upstream grep grammar allows literal spaces before the key.
        # Preserve case and spaces in the value; don't silently reinterpret
        # a non-matching config or default to INTERNAL on desktop.
        match = SETTING.fullmatch(line)
        if match:
            values.append(match.group(1))
    if not values or not values[0]:
        return "held", values, "missing or empty sharedevice; desktop will not assume INTERNAL"
    if any(value != values[0] for value in values[1:]):
        return "held", values, "conflicting sharedevice assignments in the boot configuration"
    return "verified", values, None


def _data_kind(row):
    fs = row["filesystem"] or {}
    if fs.get("status") == "identified" and fs.get("type") == "vfat":
        # The same read-only FAT tools used by simulate_card work for a
        # normal FAT boot/data projection; retain the actual version below.
        return "fat32"
    return cards._filesystem_kind(row)


def _examine(role, path, identity, layout, workspace, cli):
    examined = []
    for row in layout["partitions"]:
        fs = row["filesystem"] or {}
        evidence = {"role": role, "partition": row.get("partition_number"),
                    "index": row["index"], "start_sector": row["start_sector"],
                    "offset_bytes": row["offset_bytes"], "size_bytes": row["size_bytes"],
                    "filesystem": fs, "status": "unexamined",
                    "boot_marker": False, "data_marker": False}
        examined.append(evidence)
        kind = _data_kind(row)
        if evidence["partition"] is None:
            evidence["status"] = "held_partition_number_unknown"
            continue
        if kind is None:
            evidence["status"] = "held_filesystem_unsupported"
            continue
        stem = f"{role}-partition-{evidence['partition']}"
        private_image, tree = workspace / f"{stem}.img", workspace / stem
        try:
            evidence["extent_sha256"] = cards._extract(path, identity, row, private_image)
            cards._project_partition(private_image, tree, kind)
            if fat._digest(private_image) != evidence["extent_sha256"]:
                raise fat.SimulationError("partition reader changed its verified private image")
            boot_path = tree / BOOT_CONF
            if fs.get("type") == "vfat" and os.path.lexists(boot_path):
                evidence["boot_marker"] = True
                config_status, values, reason = _read_config(boot_path)
                evidence["boot_config"] = {"status": config_status, "sharedevice": values}
                if reason:
                    evidence["boot_config"]["reason"] = reason
            detection = fat._migrate(cli, "detect", tree)
            evidence["detection"] = detection
            if len(detection.get("candidates", [])) > 1:
                evidence["status"] = "held_conflicting_firmware_markers"
            elif detection.get("firmware") == "knulli":
                # The adapter's only strong KNULLI marker is system/knulli.conf.
                evidence["data_marker"] = True
                evidence["status"] = "knulli_data"
            else:
                evidence["status"] = "no_knulli_data_marker"
        except (fat.SimulationError, OSError, RuntimeError, ValueError) as exc:
            evidence["status"] = "held_unverified_projection"
            evidence["reason"] = str(exc)
    return examined


def _decide(report):
    rows = report["partitions"]

    def hold(reason):
        report["reason"] = reason
        return None

    # The known boot partition must be determined from SD1 root evidence,
    # not label, partition index 1, or a generic folder.
    boots = [row for row in rows if row["role"] == "SD1" and row["boot_marker"]]
    if (len(boots) != 1 or
            any(row["role"] == "SD2" and row["boot_marker"] for row in rows)):
        return hold("missing or ambiguous KNULLI boot configuration among the presented roles")
    if any(row["status"] == "held_conflicting_firmware_markers" for row in rows):
        return hold("presented data has conflicting firmware markers")
    # A FAT volume that could not be projected may hide another boot config.
    if any(row["role"] == "SD1" and row["filesystem"].get("type") == "vfat"
           and row["status"].startswith("held_") for row in rows):
        return hold("an SD1 FAT volume could not be verified; boot evidence is incomplete")
    boot = boots[0]
    config = boot.get("boot_config", {})
    report["boot"] = {"role": "SD1", "partition": boot["partition"],
                      "extent_sha256": boot.get("extent_sha256"), "config": config}
    if config.get("status") != "verified":
        return hold(config.get("reason", "boot configuration could not be verified"))
    if boot["status"] == "held_unverified_projection" or boot["data_marker"]:
        return hold("boot projection is unverified or has conflicting data-role evidence")
    choice = config["sharedevice"][0]
    if choice == "INTERNAL":
        # The source defines the internal device as the partition after the
        # actual boot partition, not the first partition labeled SHARE.
        # Require both actual partition-number succession and next physical
        # extent, to avoid guessing on unconventional layouts.
        sd1 = sorted((row for row in rows if row["role"] == "SD1"),
                     key=lambda row: row["offset_bytes"])
        following = next(iter(sd1[sd1.index(boot) + 1:]), None)
        if following is None or following["partition"] != boot["partition"] + 1:
            return hold("the partition immediately after the actual SD1 boot partition is not uniquely present")
        selected = following
        uuid = selected["filesystem"].get("uuid")
        if uuid and sum(row["filesystem"].get("uuid") == uuid for row in rows) > 1:
            return hold("selected data filesystem UUID is duplicate across presented partitions")
    else:
        match = DEV_SETTING.fullmatch(choice)
        if match:
            uuid = match.group(1)
            # Match the filesystem UUID exactly. PARTUUID, label, case
            # folding and generic SHARE markers cannot establish this binding.
            matches = [row for row in rows if row["filesystem"].get("uuid") == uuid]
            if len(matches) != 1 or matches[0]["role"] != "SD2":
                return hold("configured external filesystem UUID is absent, mismatched, duplicate, or not on presented SD2")
            selected = matches[0]
        elif choice == "ANYEXTERNAL":
            return hold("ANYEXTERNAL does not identify one specific active data partition on desktop")
        else:
            return hold("unrecognized, network, RAM, or other device sharedevice is not supported by the image-only prototype")
    if selected["status"] != "knulli_data" or not selected["data_marker"] or selected["boot_marker"]:
        return hold("configured data partition lacks an independently verified, unique KNULLI data marker")
    report["status"] = "selected"
    report["firmware"] = "knulli"
    report["reason"] = "configured role, verified partition geometry, filesystem evidence and exact KNULLI data marker agree"
    return {"role": selected["role"], "partition": selected["partition"],
            "offset_bytes": selected["offset_bytes"], "size_bytes": selected["size_bytes"],
            "filesystem": selected["filesystem"], "extent_sha256": selected["extent_sha256"]}


def select_active_share(sd1, sd2=None, *, workspace_parent, cli=fat.CLI):
    """Return active-share evidence; never return a projected source for restore."""
    roles = {"SD1": _safe_image(sd1)}
    if sd2 is not None:
        roles["SD2"] = _safe_image(sd2)
        if roles["SD1"][1][:2] == roles["SD2"][1][:2]:
            raise fat.SimulationError("SD1 and SD2 must be distinct regular image files")
    workspace_parent = Path(workspace_parent).resolve(strict=True)
    if not workspace_parent.is_dir() or any(
            Path(base) == workspace_parent or Path(base) in workspace_parent.parents
            for base in ("/dev", "/proc", "/sys")):
        raise fat.SimulationError("a regular private workspace directory is required")
    report = {"schema": 1, "firmware": "unknown", "requested_firmware": "knulli",
              "contract_source_pin": "57afa662009641d181f57241bcc480119b131530",
              "status": "held",
              "selected": None, "partitions": [], "images": {}, "reason": None,
              "limitations": ["Read-only configuration evidence, not proof of the last successful handheld mount.",
                              "No restore, flash, device probing, or implicit fallback to internal data."]}
    hashes = {}
    for role, (path, identity) in roles.items():
        hashes[role] = fat._read(path, identity)
        report["images"][role] = {"sha256": hashes[role], "size_bytes": identity[2]}
    with tempfile.TemporaryDirectory(prefix=".bird-knulli-share-", dir=workspace_parent) as private:
        private = Path(private)
        try:
            for role, (path, identity) in roles.items():
                layout = cards._layout(path, identity)
                rows = _examine(role, path, identity, layout, private, cli)
                if len({row["partition"] for row in rows}) != len(rows):
                    raise fat.SimulationError("presented partition numbers are ambiguous")
                report["partitions"].extend(rows)
            report["selected"] = _decide(report)
        except (fat.SimulationError, LayoutProbeError, OSError, ValueError) as exc:
            report["status"] = "held"
            report["firmware"] = "unknown"
            report["selected"] = None
            report["reason"] = f"read-only layout evidence incomplete: {exc}"
        for role, (path, identity) in roles.items():
            if fat._read(path, identity) != hashes[role]:
                raise fat.SimulationError(f"original {role} image changed during inspection")
            report["images"][role]["unchanged"] = True
    selected = report["selected"]
    for row in report["partitions"]:
        if report["status"] == "selected":
            row["selection"] = ("active_share_candidate" if selected["role"] == row["role"]
                                and selected["partition"] == row["partition"]
                                else "inactive_or_unselected")
        else:
            row["selection"] = "held_no_active_share_decision"
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sd1", type=Path)
    parser.add_argument("sd2", nargs="?", type=Path)
    parser.add_argument("--workdir", required=True, type=Path,
                        help="private workspace for disposable verified extent copies")
    args = parser.parse_args(argv)
    try:
        result = select_active_share(args.sd1, args.sd2, workspace_parent=args.workdir)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (fat.SimulationError, LayoutProbeError, OSError, ValueError) as exc:
        parser.exit(1, f"knulli-share: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
