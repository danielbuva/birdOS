#!/usr/bin/env python3
"""Ordinary host diagnostic: packed choices versus actual launcher rows.

Use the configurator's current part/option model and choice-file writer. All
card files are invented fixtures. Observe production menu, catalog and
Favorites selection logic; never launch content or mount a physical card.
This checks row reachability, not the native runner's missing-part notice.
A reported hole is a finding for the owner, not a default-suite failure.
"""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import zipfile
import importlib.util

PROBE = r'''
            if (film_note[0] == 'c') {
                u8 seen[MENU_NODE_COUNT] = {0}, queue[MENU_NODE_COUNT] = {0};
                u32 begin = 0, end = 1;
                seen[0] = 1;
                while (begin < end) {
                    u32 page = queue[begin++], muted, count;
                    u8 rows[MENU_ROWS_MAX];
                    count = menu_page_rows(page, rows, &muted);
                    for (u32 i = 0; i < count; i++) {
                        u32 node = rows[i];
                        if (node >= MENU_NODE_COUNT) continue;
                        struct pending_launch_state launch = launch_of_item(ITEM_NODE | node);
                        fprintf(stderr, "PART_MENU\t%s\t%s\t%u\t%u\n", menu_node[node].key,
                                menu_node[node].part ? menu_node[node].part : "-", menu_node[node].kind, launch.kind);
                        if (!seen[node] && menu_node[node].kind == MENU_KIND_PAGE &&
                            (page || !(muted >> i & 1U))) {
                            seen[node] = 1; queue[end++] = node;
                        }
                    }
                }
                /* Observe Systems, then each actual game list. */
                view = VIEW_SYSTEMS;
                u32 count = current_count();
                for (u32 row = 0; row < count; row++) {
                    view = VIEW_SYSTEMS;
                    u32 item = item_on_row(row);
                    if (item == ITEM_NONE) continue;
                    active_system = item & ITEM_INDEX;
                    view = VIEW_GAMES;
                    for (selection = 0; selection < current_count(); selection++) {
                        u32 game = item_on_row(selection);
                        if (game >= catalog.entry_count) continue;
                        struct pending_launch_state launch = launch_of_item(game);
                        fprintf(stderr, "PART_GAME\t%s\t%u\t%u\n", catalog_entry_path(game),
                                selected_action() != NULL, launch.kind);
                    }
                }
                /* Ports use the same game view, but are not in Systems. */
                active_system = ports_system(&catalog);
                if (active_system < catalog.system_count) {
                    view = VIEW_GAMES;
                    for (selection = 0; selection < current_count(); selection++) {
                        u32 game = item_on_row(selection);
                        struct pending_launch_state launch = launch_of_item(game);
                        fprintf(stderr, "PART_PORT\t%s\t%u\t%u\n", catalog_entry_path(game),
                                selected_action() != NULL, launch.kind);
                    }
                }
                /* Observe each actual media list and its entries. */
                for (media_section = CATALOG_MEDIA_SECTION_LISTEN;
                     media_section <= CATALOG_MEDIA_SECTION_WATCH; media_section++) {
                    view = VIEW_MEDIA_CATEGORIES;
                    u32 count = current_count();
                    for (u32 row = 0; row < count; row++) {
                        view = VIEW_MEDIA_CATEGORIES;
                        u32 item = item_on_row(row);
                        if (item < ITEM_CATEGORY || item >= ITEM_COLLECTION) continue;
                        active_media_category = item & ITEM_INDEX;
                        view = VIEW_MEDIA_ENTRIES;
                        for (selection = 0; selection < current_count(); selection++) {
                            u32 media = item_on_row(selection);
                            if (media < ITEM_MEDIA || media >= ITEM_NODE) continue;
                            struct pending_launch_state launch = launch_of_item(media);
                            fprintf(stderr, "PART_MEDIA\t%s\t%u\t%u\n", catalog_media_entry_path(media & ITEM_INDEX),
                                    selected_action() != NULL, launch.kind);
                        }
                    }
                }
                view = VIEW_FAVORITES;
                for (selection = 0; selection < current_count(); selection++) {
                    u32 item = item_on_row(selection);
                    struct pending_launch_state launch = launch_of_item(item);
                    const char *key = item < catalog.entry_count ? catalog_entry_path(item) :
                        item >= ITEM_MEDIA && item < ITEM_NODE ? catalog_media_entry_path(item & ITEM_INDEX) :
                        item >= ITEM_NODE && item < ITEM_SYSTEM ? menu_node[item & ITEM_INDEX].key : NULL;
                    if (key) fprintf(stderr, "PART_FAVORITE\t%s\t%u\t%u\n", key,
                                     selected_action() != NULL, launch.kind);
                }
                fprintf(stderr, "PART_COMPLETE\t%u\t%u\n", catalog.entry_count, favorites_loaded);
            }
'''

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("repo", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--cc", default="clang")
    p.add_argument("--require-complete", action="store_true", help="exit nonzero when a missing-part route is visible")
    a = p.parse_args()
    repo, out = a.repo.resolve(), a.out.resolve()
    if repo == out or repo in out.parents:
        p.error("scratch outside checkout required")
    out.mkdir(parents=True, exist_ok=False)
    spec = importlib.util.spec_from_file_location("matrix", repo/"tools/cloud/theme-host-matrix.py")
    matrix = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(matrix)
    config = runpy.run_path(str(repo/"configurator/build-catalog.py"))
    model = config["build_model"]()
    offered = config["offer"](model)
    options = {row["id"]: row for row in model["options"]}
    choices = offered["choices"]
    planner = runpy.run_path(str(repo/"tools/system/alpha-parts.py"))
    parts = planner["PARTS"]
    packed = {k for k, v in parts.items() if v[0]}
    needs = {part: planner["descendants"](parts, part) & packed for part in packed}
    shared = set(offered["shared"])
    assert {row["part"] for row in choices} | set(offered["shared"]) == packed
    media_kinds = runpy.run_path(str(repo/"generate-launcher-catalog.py"))["MEDIA_KINDS"]
    paths, menu_parts, fixture_paths, coverage = {}, {}, {}, {}
    emulator_groups = {"arcade", "computers", "consoles", "standalone"}
    emulator_parts = {row["part"] for row in choices
                      if any(options[i]["group"] in emulator_groups for i in row["covers"])}
    for row in choices:
        part = row["part"]
        for identifier in row["covers"]:
            option = options[identifier]
            scope = coverage.setdefault(row["id"], {"part": part, "covers": {}, "static_rows": []})
            routes = scope["covers"].setdefault(identifier, [])
            if option["group"] == "media":
                for kind in media_kinds:
                    if kind.launcher.lower() == part:
                        path = f"/storage/media/{kind.directory}/Optional fixture{kind.extensions[0]}"
                        paths[path] = part
                        routes.append(path)
            if not option.get("folder") or not option.get("types"):
                continue
            folder = option["folder"]
            # A diagnostic ZIP is structurally valid, not a game.
            extension = option["types"][0]
            fixture = f"/storage/roms/{folder}/Optional fixture{extension}"
            canonical = fixture.replace("/roms/Ports/", "/roms/ports/")
            paths[canonical] = part
            fixture_paths[canonical] = fixture
            routes.append(canonical)
    # At least one ordinary always-present control (no repeated system list).
    control = next(o for o in model["options"] if o.get("folder") and o.get("core")
                   and o["status"] == "supported" and
                   o["folder"] not in {x.split("/")[3] for x in paths})
    paths[f"/storage/roms/{control['folder']}/Control fixture{control['types'][0]}"] = None
    for line in (repo/"launcher/menu.tsv").read_text().splitlines():
        if line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) >= 5 and fields[4] in packed:
            menu_parts["menu-" + fields[0].replace(".", "-")] = fields[4]
    # These are reviewed capability/data exceptions, not an enumeration of
    # optional parts. New route-less choices are REVIEW, never presumed absent.
    data_only = {
        "port-compat": "runtime support for eligible ports; no independent launch row",
        "scummvm-cjk": "language data consumed by ScummVM; no independent launch row",
        "scummvm-ultima": "game data consumed by ScummVM; no independent launch row",
    }
    review = []
    for choice, scope in coverage.items():
        scope["static_rows"] = sorted(key for key, part in menu_parts.items() if part == scope["part"])
        scope["classification"] = {}
        for identifier, routes in scope["covers"].items():
            if routes:
                kind = "fixture"
            elif scope["static_rows"] and len(scope["covers"]) == 1:
                kind = "static"
            elif identifier in data_only:
                kind = data_only[identifier]
            else:
                kind = "REVIEW: no independent route identified"
                review.append(identifier)
            scope["classification"][identifier] = kind
    print("coverage", json.dumps(coverage, sort_keys=True), flush=True)
    def closed(removed):
        # A dependent cannot stay without an omitted prerequisite; a shared
        # part stays only if a remaining choice consumes it.
        removed = set(removed)
        removed |= {part for part, required in needs.items() if required & removed}
        retained = packed - removed - shared
        used = set().union(*(needs[p] for p in retained))
        return removed | (shared - used)

    def serialized(removed):
        return subprocess.check_output(["node", "-e",
            "const fs=require('fs'),vm=require('vm');vm.runInThisContext(fs.readFileSync(process.argv[1],'utf8'));"
            "const all=JSON.parse(process.argv[2]), kept=JSON.parse(process.argv[3]);"
            "process.stdout.write(birdPlans.choiceFile(all,kept,[]));",
            str(repo/"site/plans.js"), json.dumps(sorted(packed)), json.dumps(sorted(packed-removed))], text=True)

    result = {"source":subprocess.check_output(["git","-C",repo,"rev-parse","HEAD"],text=True).strip(),
              "parts":sorted(packed),"choices": choices, "shared":offered["shared"],"coverage":coverage,"review":review,"paths":paths,"menu_parts":menu_parts,"cases":[]}
    with tempfile.TemporaryDirectory(dir=out, prefix="card-") as temp:
        temp = Path(temp)
        source = matrix.film_source(repo, temp)
        text = source.read_text()
        anchor = "active_system, catalog.entry_count, favorite_count, recent_count);"
        assert text.count(anchor) == 1
        source.write_text(text.replace(anchor, anchor + PROBE))
        binary = temp/"film"
        matrix.run([a.cc,"-std=gnu11","-O2","-w","-o",binary,source])
        plan = temp/"plan.txt"
        plan.write_text("5000 p check\n")
        cases = [("all-present",closed(set()))] + [(f"omit-{part}",closed({part})) for part in sorted(packed)]
        cases.append(("all-emulator-routes",closed({p for p in paths.values() if p})))
        cases.append(("all-emulator-parts",closed(emulator_parts)))
        cases.append(("all-packed",packed))
        for label, omitted in cases:
            root = temp/label
            card = root/"storage"
            state = card/"bird-data/Bird/state"
            state.mkdir(parents=True)
            (card/"media").mkdir()
            for address in paths:
                target = card/fixture_paths.get(address, address).removeprefix("/storage/")
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.suffix == ".zip":
                    with zipfile.ZipFile(target,"w") as archive:
                        archive.writestr("fixture.txt", "Original test data only")
                else:
                    target.write_bytes(b"Original test data only\n")
            for name, target in (("ROMS","../roms"),("MEDIA","../media")):
                (card/"bird-data"/name).symlink_to(target)
            (card/"bird-data/Bird/choices.txt").write_text(serialized(omitted))
            favorites = "\n".join([*paths,*menu_parts]) + "\n"
            (state/"favorites.txt").write_text(favorites)
            catalog = matrix.index(repo, card)
            matrix.runtime(root)
            log = matrix.film(binary, root, plan, out/f"{label}.log")
            observed = [line.split("\t") for line in log.splitlines() if line.startswith("PART_")]
            assert len([x for x in observed if x[0]=="PART_COMPLETE"]) == 1
            completed = next(x for x in observed if x[0]=="PART_COMPLETE")
            assert completed[2] == "1", "favorites were not loaded"
            assert (state/"favorites.txt").read_text() == favorites
            assert not (root/"run/bird/bird-launch-request").exists()
            holes, actionable = [], []
            for entry in observed:
                if entry[0]=="PART_MENU" and entry[2] in omitted:
                    holes.append(entry)
                    if entry[3] == "2" and entry[4] != "0":
                        actionable.append(entry)
                if entry[0] in ("PART_GAME","PART_PORT","PART_MEDIA","PART_FAVORITE"):
                    part = paths.get(entry[1]) or menu_parts.get(entry[1])
                    if part in omitted:
                        holes.append(entry)
                        if entry[2]=="1" and entry[3]!="0":
                            actionable.append(entry)
            # Check positive control in every case rather than assuming a
            # failed fixture means no omitted item was visible.
            control_path = next(k for k,v in paths.items() if v is None)
            assert any(x[0]=="PART_GAME" and x[1]==control_path and x[2]=="1" and x[3]!="0" for x in observed)
            if label == "all-present":
                expected = set(paths)
                favorite_paths = {x[1] for x in observed if x[0]=="PART_FAVORITE"}
                assert expected <= favorite_paths, f"baseline missing fixture paths: {expected-favorite_paths}"
                game_paths = {x[1] for x in observed if x[0] in ("PART_GAME", "PART_PORT", "PART_MEDIA") and x[2]=="1" and x[3]!="0"}
                assert expected <= game_paths, f"baseline missing content rows: {expected-game_paths}"
                assert set(menu_parts) <= {x[1] for x in observed if x[0]=="PART_MENU"}
            row = {"case":label,"omitted":sorted(omitted),
                   "catalog_sha256":hashlib.sha256(catalog.read_bytes()).hexdigest(),
                   "entries":int(completed[1]),
                   "tagged_menu_rows":[x for x in observed if x[0]=="PART_MENU" and x[1] in menu_parts],
                   "tagged_favorites":[x for x in observed if x[0]=="PART_FAVORITE" and x[1] in menu_parts],
                   "holes":holes, "actionable":actionable, "observed_content": [x for x in observed if x[0] in ("PART_GAME", "PART_PORT", "PART_MEDIA", "PART_FAVORITE")]}
            result["cases"].append(row)
            print(label,"visible",len(holes),"actionable",len(actionable),flush=True)
    (out/"results.json").write_text(json.dumps(result,indent=2)+"\n")
    holes = sum(len(r["holes"]) for r in result["cases"])
    print("TOTAL",len(result["cases"]),"cases",holes,"visible missing-part routes",
          sum(len(r["actionable"]) for r in result["cases"]),"actionable")
    return int(bool(review) or (a.require_complete and holes > 0))

if __name__ == "__main__":
    raise SystemExit(main())
