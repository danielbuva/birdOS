#!/usr/bin/env python3
"""The task 49 private cache preflight; no real downloads or bundle."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
RECIPE = ROOT/"tools/system"
sys.path.insert(0, str(RECIPE))
SCRIPT = RECIPE/"release-license-inventory.py"
plan = runpy.run_path(str(SCRIPT))["source_offer_plan"]


def row(name, body=b"exact fixture", *, kind="source-archive", restriction="none-recorded",
        status="review-recorded"):
    return dict(file=name, sha256=hashlib.sha256(body).hexdigest(), kind=kind,
                restriction=restriction, status=status)


report = dict(locked_inputs=[
    row("core/source.tgz", b"source"),
    row("boot/notice.txt", b"notice", kind="license-record"),
    row("providers/opaque.zip", kind="mixed-or-prebuilt"),
    row("boot/firmware.bin", kind="vendor-firmware"),
    row("boot/data.tar.xz", kind="signed-data"),
    row("restricted.tgz", restriction="redistribution-limited"),
    row("noncommercial.tgz", restriction="non-commercial"),
    row("unconfirmed.tgz", restriction="redistribution-unconfirmed"),
    row("unknown.tgz", restriction="unknown"),
    row("unreviewed.tgz", status="needs-owner-review"),
    row("missing.tgz"),
    row("changed.tgz"),
    row("linked.tgz"),
    row("linked-parent/a.tgz"),
    row("directory.tgz"),
    row("fifo.tgz"),
], conditional_inputs=[dict(file="conditional.tgz", applies_if="owner selects feature")],
   buildroot_declared_packages=[dict(package="unjoined")], can_publish=False)

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    cache = root/"cache"
    cache.mkdir()

    def put(name, body):
        path = cache/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)

    put("core/source.tgz", b"source")
    put("boot/notice.txt", b"notice")
    for entry in report["locked_inputs"][2:10]:
        put(entry["file"], b"exact fixture")
    put("changed.tgz", b"changed fixture")
    outside = root/"outside"
    outside.mkdir()
    (outside/"a.tgz").write_bytes(b"exact fixture")
    (cache/"linked.tgz").symlink_to(outside/"a.tgz")
    (cache/"linked-parent").symlink_to(outside, target_is_directory=True)
    (cache/"directory.tgz").mkdir()
    os.mkfifo(cache/"fifo.tgz")

    offline = plan(report)
    assert offline["cache_checked"] is False and offline["all_explicit_locks_verified"] is False
    assert offline["verified_candidate_input_bytes"] is None
    assert all(e["cache"]["status"] == "not-checked" for e in offline["entries"])
    actual = plan(report, cache)
    entries = {e["file"]: e for e in actual["entries"]}
    assert actual["cache_checked"] and not actual["all_explicit_locks_verified"]
    assert entries["core/source.tgz"]["disposition"] == "candidate-source"
    assert entries["boot/notice.txt"]["disposition"] == "candidate-notice"
    assert actual["verified_candidate_input_bytes"] == len(b"source") + len(b"notice")
    assert actual["verified_held_input_bytes"] == 8 * len(b"exact fixture")
    assert actual["held_count"] == 8
    assert all(entries[e["file"]]["disposition"] == "held" for e in report["locked_inputs"][2:10])
    assert all(entries[e["file"]]["cache"]["status"] == "verified" for e in report["locked_inputs"][:10])
    assert {e["file"]: e["status"] for e in actual["missing_or_invalid"]} == {
        "missing.tgz": "missing",
        "changed.tgz": "digest-mismatch",
        "linked.tgz": "unsafe-path",
        "linked-parent/a.tgz": "unsafe-path",
        "directory.tgz": "not-regular",
        "fifo.tgz": "not-regular",
    }
    assert actual["final_bundle_bytes"] is None and actual["can_publish"] is False
    assert actual["corresponding_source_complete"] is False and actual["publication_blockers"]
    assert actual["conditional_inputs"] == [dict(file="conditional.tgz",
                                                  applies_if="owner selects feature",
                                                  disposition="held-until-selection-and-review")]
    assert actual["buildroot_declared_count"] == 1
    complete = dict(report, locked_inputs=report["locked_inputs"][:10])
    all_verified = plan(complete, cache)
    assert all_verified["all_explicit_locks_verified"] and not all_verified["missing_or_invalid"]
    assert all_verified["can_publish"] is False and all_verified["corresponding_source_complete"] is False
    try:
        plan(report, cache/"linked-parent")
    except ValueError:
        pass
    else:
        raise AssertionError("accepted symlink cache root")

    # Exercise the actual CLI and all live lock coordinates. Temporary empty
    # directories must fail instead of implying a complete source offer.
    review = [arg for p in sorted(RECIPE.glob("*source-review.json"))
              for arg in ("--review", str(p))]
    dry = subprocess.run([sys.executable, str(SCRIPT), *review, "--source-offer-plan"],
                         check=True, text=True, capture_output=True)
    audited = json.loads(dry.stdout)
    offer = audited["source_offer"]
    assert len(offer["entries"]) == len(audited["locked_inputs"])
    assert not offer["cache_checked"] and not offer["can_publish"]
    by_id = {e["file"]: e for e in offer["entries"]}
    for key in ("assets.tgz", "providers/drastic.tar.gz", "providers/reader-mupdf.tar", "providers/koreader.zip"):
        assert by_id[key]["disposition"] == "held", key
    assert offer["final_bundle_bytes"] is None
    empty = root/"empty"
    empty.mkdir()
    checked = subprocess.run([sys.executable, str(SCRIPT), *review, "--source-offer-cache", str(empty)],
                             text=True, capture_output=True)
    assert checked.returncode == 1, checked.stderr
    bad = json.loads(checked.stdout)["source_offer"]
    assert len(bad["missing_or_invalid"]) == len(audited["locked_inputs"])
    assert bad["verified_candidate_input_bytes"] == bad["verified_held_input_bytes"] == 0
    assert all(e["status"] == "missing" for e in bad["missing_or_invalid"])
    assert not list(empty.iterdir())  # read-only, no material prepared
print("PASS source offer plan: candidate/held classification, exact cache checks, no publication")
