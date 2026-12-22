#!/usr/bin/env python3
"""Host oracle + mocked guest boundary for one separately prepared chain step."""
import importlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/cloud"))
g = importlib.import_module("check-update-guest")
seen = []


class GuestProbe:
    def __init__(self, work, *_):
        self.work = work

    def card(self, name, tree):
        assert name == "oracle-keep-v3" and tree.name == "chain-selected"
        self.before = g.expected(tree)
        self.parts = (tree/"data"/g.u.CHOICES).exists()
        if self.parts:
            assert (tree/"data"/g.u.CHOICES).read_bytes() == g.LATER_CHOICES
            assert (tree/"data/Bird/runtime/v2/packs/wifi.birdpack").read_bytes() == g.part_payload("v2", "wifi")
            assert (tree/"data/Bird/runtime/v3/packs/books.birdpack").read_bytes() == g.part_payload("v3", "books")
        self.config = (tree/"boot/bird-config.json").read_bytes()
        plan = json.loads(self.config)
        assert plan["options"] == ["music"] and plan["release"] == "v1"
        assert plan["backgroundColor"] == "#123456"
        flash, data = tree/"boot", tree/"data"
        assert g.u.stored_builds(data) == ["v2", "v3"]
        assert not any(data.glob("*.birdupdate"))
        state = data/g.u.STORAGE
        assert state.read_bytes() == g.STORAGE_SEED
        os.truncate(state, g.STORAGE_SIZE)  # identical reconstruction to guest prepare
        assert g.u.installed_build(flash, data, self.work/"release.pub")["release"] == "v3"
        assert g.u.record(state) == [g.STORAGE_SIZE, g.storage_hash()]
        self.tree = tree
        self.card_path = self.work/name
        seen.append("prepare")
        return self.card_path

    def offer(self, *_args, **_kwargs):
        raise AssertionError("selected Keep must not replay offer or earlier transitions")

    def press(self, card, keys, *, label):
        assert card == self.card_path and keys == "AA" and label == "keep-v3"
        seen.append("keep-v3")
        return "mock serial only"


def check(guest, card, text, result, running, want, storage):
    assert card == guest.card_path and text == "mock serial only"
    assert result == 0 and running == "v3" and storage == g.storage_hash()
    config = "f/bird-config.json"
    assert want[config] == guest.before[config]
    if guest.parts:
        choices = "d/" + g.u.CHOICES
        assert want[choices] == guest.before[choices]
        assert set(name for name in want if name.startswith("d/Bird/runtime/v3/packs/")) == {
            "d/Bird/runtime/v3/packs/books.birdpack", "d/Bird/runtime/v3/packs/ports.birdpack"}
    assert len(want) < len(guest.before)
    assert not any(name.startswith(("f/bird-releases/v2/", "d/Bird/runtime/v2")) for name in want)
    assert want == g.expected(guest.work/"chain-oracle")
    seen.append("check")


with patch.object(g, "Guest", GuestProbe), patch.object(g, "check", check):
    for parts in (False, True):
        seen.clear()
        g.chain(Path("mock-kernel"), Path("mock-python"), Path("mock-busybox"), selected="keep-v3", parts=parts)
        assert seen == ["prepare", "keep-v3", "check"], seen
        print(f"Host oracle pre-Keep-v3 (signed parts={parts}) + mocked guest selection: "
              "one step, exact old/new inventories; no QEMU")
