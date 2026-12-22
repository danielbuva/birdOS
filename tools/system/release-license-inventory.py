#!/usr/bin/env python3
"""Read-only inventory of reviewed source and license evidence, not release approval."""
import argparse
import csv
from contextlib import ExitStack
import errno
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

import release_inputs as inputs

PORT_LOCK = "ports.sha256"
DIRECT_LOCKS = set(inputs.PUBLIC_LOCKS) | {"cores.lock", PORT_LOCK}
RESTRICTIONS = {"none-recorded", "non-commercial", "redistribution-limited",
                "redistribution-unconfirmed", "unknown"}
BUNDLE = ("Match the exact distributed output to its upstream source archive, "
          "local and upstream patches in applied order, build configuration and build scripts; "
          "retain license files, notices and any component-specific source requirements.")


def locked_sources():
    present = {p.name for p in inputs.HERE.glob("*.sources")} | {"sources", "cores.lock", PORT_LOCK}
    if present != DIRECT_LOCKS:
        raise ValueError("explicit source-lock inventory changed")
    all_rows, _, _ = inputs.locks()
    for sha, name in inputs.records(inputs.HERE/PORT_LOCK):
        if not inputs.HEX.fullmatch(sha) or not inputs.token_path(name):
            raise ValueError("invalid port source lock")
        id_ = f"ports/{name}"
        if id_ in all_rows:
            raise ValueError("duplicate port source lock")
        all_rows[id_] = dict(file=id_, sha256=sha, origin=f"https://sources.buildroot.net/{name}",
                             lock=PORT_LOCK, kind="source-archive", recipe="tools/system/port-libs.sh")
    return all_rows


def buildroot_rows(manifests):
    rows = []
    for path in manifests:
        with path.open(newline="", encoding="utf-8") as f:
            read = csv.DictReader(f)
            columns = {"PACKAGE", "VERSION", "LICENSE", "LICENSE FILES", "SOURCE ARCHIVE", "SOURCE SITE"}
            if not columns <= set(read.fieldnames or []):
                raise ValueError("unsupported Buildroot legal-info manifest columns")
            for r in read:
                if not r["PACKAGE"]:
                    raise ValueError("empty Buildroot manifest package")
                site = r["SOURCE SITE"]
                rows.append(dict(package=r["PACKAGE"], version=r["VERSION"], archive=r["SOURCE ARCHIVE"],
                                 license=r["LICENSE"] or None, license_files=r["LICENSE FILES"] or None,
                                 source_site=site if site.startswith("https://") else None,
                                 scope="Buildroot legal-info declaration; match exact archive and patches"))
    return sorted(rows, key=lambda r: (r["package"], r["version"], r["archive"]))


def conditional_sources():
    """Keep optional experimental inputs separate from the ordinary locks."""
    recipe = "kernel/uboot-fast/sleep/build.sh"
    commit = "712653d11230b2450061ddb8e25f31e072da7a48"
    sha = "3698da9aad40c26c10f6aa31f8366158914e0a351d31f1084c6b8032147f4616"
    text = (inputs.HERE.parents[1] / recipe).read_text()
    inputs.require(commit in text and f"{sha}  $3" in text,
                   "conditional suspend stub recipe changed; re-review source")
    return [dict(file="experimental/h700-suspend-stub.tgz", sha256=sha,
                 origin="https://github.com/MagnominusGit/h700-suspend-stub",
                 revision=commit, recipe=recipe, kind="source-archive",
                 license="GPL-2.0-or-later", restriction="none-recorded",
                 applies_if="deep sleep is selected for the release",
                 status="needs-owner-review",
                 patches=["kernel/uboot-fast/sleep/stub-wake-tick.patch",
                          "upstream dram-resume.patch (copied U-Boot driver)"],
                 evidence=["README.md", "COPYING sha256:8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643",
                           "docs/DEEP_SLEEP.md", "docs/ALPHA_SOURCE_INVENTORY.md"])]


def audit(review=None, manifests=()):
    locked = locked_sources()
    require = inputs.require
    review = {} if review is None else review
    require(isinstance(review, dict) and set(review) <= set(locked), "unknown reviewed source id")
    reports = buildroot_rows(manifests)
    result = []
    for key, source in sorted(locked.items()):
        row = dict(source)
        r = review.get(key)
        row.update(license=None, restriction="unknown", patches=None, evidence=[], status="needs-owner-review")
        if r is not None:
            require(isinstance(r, dict) and set(r) == {"sha256", "license", "restriction", "patches", "evidence"},
                    "invalid source review record")
            require(r["sha256"] == row["sha256"], "source review digest is stale")
            require(isinstance(r["license"], str) and bool(r["license"].strip()),
                    "license review needs a label")
            require(r["restriction"] in RESTRICTIONS, "invalid redistribution disposition")
            for field in ("patches", "evidence"):
                require(isinstance(r[field], list) and all(isinstance(x, str) and x.strip() for x in r[field]),
                        "review paths and evidence must be explicit")
            require(bool(r["evidence"]), "source review needs evidence")
            row.update({k:v for k,v in r.items() if k != "sha256"}, status="review-recorded")
        if key == "providers/drastic.tar.gz":
            row.update(credit="Exophase, author of DraStic",
                       restriction="redistribution-unconfirmed",
                       status="needs-owner-review")
            row["evidence"] = [*row["evidence"], "docs/ALPHA.md"]
        result.append(row)
    return dict(locked_inputs=result, conditional_inputs=conditional_sources(),
                buildroot_declared_packages=reports,
                corresponding_source=BUNDLE, can_publish=False)


def load_reviews(paths):
    review = {}
    for path in paths:
        records = json.loads(path.read_text())
        inputs.require(isinstance(records, dict) and not review.keys() & records.keys(),
                       "invalid or overlapping source reviews")
        review.update(records)
    return review


def cache_evidence(row, cache):
    """Hash the exact lock coordinate in a caller-supplied private cache.

    Never extract an archive, follow a cache link or read a special file.
    The entire cache is optional for planning; no network is used.
    """
    if cache is None:
        return dict(status="not-checked", bytes=None)
    parts = row["file"].split("/")
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW

    def identity(info):
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

    try:
        with ExitStack() as closer:
            parent = os.open(cache, dir_flags)
            closer.callback(os.close, parent)
            for part in parts[:-1]:
                parent = os.open(part, dir_flags, dir_fd=parent)
                closer.callback(os.close, parent)
            name = parts[-1]
            named = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if stat.S_ISLNK(named.st_mode):
                return dict(status="unsafe-path", bytes=None)
            if not stat.S_ISREG(named.st_mode):
                return dict(status="not-regular", bytes=None)
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            closer.callback(os.close, fd)
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or identity(named) != identity(before):
                return dict(status="changed-during-read", bytes=None)
            with os.fdopen(fd, "rb", closefd=False) as stream:
                sha = hashlib.file_digest(stream, "sha256").hexdigest()
            after = os.fstat(fd)
            named_after = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if identity(before) != identity(after) or identity(after) != identity(named_after):
                return dict(status="changed-during-read", bytes=None)
    except FileNotFoundError:
        return dict(status="missing", bytes=None)
    except OSError as error:
        return dict(status="unsafe-path" if error.errno in (errno.ELOOP, errno.ENOTDIR)
                    else "unreadable", bytes=None)
    if sha != row["sha256"]:
        return dict(status="digest-mismatch", bytes=None)
    return dict(status="verified", bytes=after.st_size)


def source_offer_plan(report, cache=None):
    """Local preflight of the explicit locks, never permission to publish.

    A source review with "none-recorded" is only a candidate for preparation.
    Non-source/mixed inputs and any unresolved restriction stay out of the
    candidate byte count, even when their local bytes match the lock.
    """
    if cache is not None:
        inputs.require(cache.is_dir() and not cache.is_symlink(), "offer cache must be a regular directory")
    entries = []
    for row in report["locked_inputs"]:
        inputs.require(inputs.token_path(row["file"]) and inputs.HEX.fullmatch(row["sha256"]),
                       "invalid source offer coordinate")
        reasons = []
        if row["kind"] not in {"source-archive", "license-record"}:
            reasons.append("non-source or mixed/prebuilt input: separate disposition required")
        if row["status"] != "review-recorded":
            reasons.append("source review incomplete")
        if row["restriction"] != "none-recorded":
            reasons.append("redistribution decision pending: " + row["restriction"])
        evidence = cache_evidence(row, cache)
        entries.append(dict(file=row["file"], sha256=row["sha256"], kind=row["kind"],
                            review_status=row["status"], restriction=row["restriction"],
                            disposition=("held" if reasons else "candidate-notice"
                                         if row["kind"] == "license-record" else "candidate-source"),
                            reasons=reasons, cache=evidence))
    invalid = [dict(file=e["file"], status=e["cache"]["status"]) for e in entries
               if cache is not None and e["cache"]["status"] != "verified"]
    verified = [e for e in entries if e["cache"]["status"] == "verified"]
    held = [e for e in entries if e["disposition"] == "held"]
    return dict(schema="bird-source-offer-preflight-v1", entries=entries,
                conditional_inputs=[dict(file=r["file"], applies_if=r["applies_if"],
                                         disposition="held-until-selection-and-review")
                                    for r in report["conditional_inputs"]],
                buildroot_declared_count=len(report["buildroot_declared_packages"]),
                cache_checked=cache is not None,
                all_explicit_locks_verified=cache is not None and not invalid,
                missing_or_invalid=invalid, held_count=len(held),
                verified_candidate_input_bytes=(sum(e["cache"]["bytes"] for e in verified
                                                    if e["disposition"] != "held")
                                                if cache is not None else None),
                verified_held_input_bytes=(sum(e["cache"]["bytes"] for e in verified
                                               if e["disposition"] == "held")
                                           if cache is not None else None),
                corresponding_source_complete=False, final_bundle_bytes=None, can_publish=False,
                publication_blockers=[
                    "candidate output, selected Buildroot legal-info and exact source archive/patch joins unresolved",
                    "match complete notices, applicable source and build/config inputs before any offer",
                    "resolve held and conditional inputs with owner review",
                ],
                scope="explicit lock preflight only; no source bundle, fetch, extract, upload or release")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, action="append", default=[],
                        help="digest-bound source review JSON (repeatable, disjoint records)")
    parser.add_argument("--legal-info", type=Path, action="append", default=[],
                        help="Buildroot manifest.csv or host-manifest.csv (repeatable)")
    parser.add_argument("--check-reviewed", action="store_true",
                        help="fail if a lock lacks a completed evidence record; not release approval")
    parser.add_argument("--source-offer-plan", action="store_true",
                        help="classify explicit locked inputs for local preparation, no download or bundle")
    parser.add_argument("--source-offer-cache", type=Path,
                        help="also check every explicit lock in a private cache by SHA-256")
    args = parser.parse_args()
    result = audit(load_reviews(args.review), args.legal_info)
    plan = None
    if args.source_offer_plan or args.source_offer_cache is not None:
        plan = source_offer_plan(result, args.source_offer_cache)
        result["source_offer"] = plan
    print(json.dumps(result, indent=2, sort_keys=True))
    missing_review = args.check_reviewed and any(
        row["status"] != "review-recorded" or row["restriction"] == "unknown"
        for row in result["locked_inputs"])
    return int(bool(missing_review or (plan and plan["missing_or_invalid"])))


if __name__ == "__main__":
    sys.exit(main())
