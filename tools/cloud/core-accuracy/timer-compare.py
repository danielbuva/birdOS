#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare the pinned Mooneye DMG timer suite on two native Gambatte builds."""
import argparse
from pathlib import Path
import sys

from build import fetch, digest
from compare import run_one, output_json, table
from inputs import GB_OPTIONS, extract_member
from wide import MOON

# The archive and exact individual author binaries/symbols are locked.
# MIT; https://github.com/Gekkio/mooneye-test-suite/tree/31510e12eea6286d36eea060a6adde755e1067aa/acceptance/timer
TIMER_MEMBERS = {
    'div_write.gb': '2be1e4da6fa24b9123d2a8bae47dd0d6f5e97e1855186c0c0f49e6d213eebfff',
    'div_write.sym': 'c20f42aee12aed4ad09a5a9a91b8a49a09ba7f66245ab4391847d6ca4865c200',
    'rapid_toggle.gb': '59fe311058895c39475f74bcffb7d4f29272edb74e75d2cfe860c1a9d033b68a',
    'rapid_toggle.sym': '63be05e3a33ba14882218fb1f86142a0da1f7475615e787737b255d1be628ffa',
    'tim00.gb': '2193036c1628efd9ba86e5729292ef716d6ff3178cfa2abb9797709cd40252e8',
    'tim00.sym': '2bb639e2d4d924f16c155b9392bdf00e4c23a0d52d8cdfc41f33a7545fa30e2a',
    'tim00_div_trigger.gb': '5cafdf474dfa7507b0db596118ad7bc65a6d5d652ee4232263dd028e7f2462b7',
    'tim00_div_trigger.sym': '97e6e61d21d4667622e4a7e61b1b01affc7f581044c52e5809744b787f656377',
    'tim01.gb': 'b6f5043eae7fd2b2c3dc098ff16f664c8eb5699523616d84274669cf90c17fe7',
    'tim01.sym': 'dd56ccbb4a582d4a01151f243f11a74988a635ac9bf73966e31b2df289274533',
    'tim01_div_trigger.gb': '73c1e2677a2a122a285aa052e232153b133873c68cbcbf1cf41aa3d0a1b80a96',
    'tim01_div_trigger.sym': '572044aa5290d0bbd7edade526a979113c394b650daa07e8bc0d89d407967219',
    'tim10.gb': 'fe3b0b292341d5ff26c9db3f6c9f3ba8a3d6e8b63977c61767a457962bd1faed',
    'tim10.sym': 'b33456ca5f214cecd487c9b1af8c08e47b4c1957a991c95cd6a6c786a9f3cd60',
    'tim10_div_trigger.gb': 'd83c7acf20a0315486ed77db4f873db40fff6099564f8e250df66274a304b1b9',
    'tim10_div_trigger.sym': '34415e097b71422a2e385c469a70add2fd200e9fabda39ef030dbaa831d3e7b7',
    'tim11.gb': '624fd3ad3ede2790095162cfa212e488825072a0ecc287ff0e88da6c5d7040f1',
    'tim11.sym': '3805af53a1aa7eaa192b4b16e63242cf30b2280344e183767cd41e13a4846944',
    'tim11_div_trigger.gb': '3f60bc3d2ba63bd9209706332dd6d0ef59ad09ada8dede0caa9e2e5132ed102e',
    'tim11_div_trigger.sym': 'a271fdef3c44cfbba480da0759c5cd836cf300c9cd95b352c4618aca0d52c7d4',
    'tima_reload.gb': '1ca70c725bd1e027b07d3058839bd140eccddd9f4ca41305c4f8ab3acaff8a98',
    'tima_reload.sym': 'c2558b67e8fdb5a50f79c32bcc2bbbb92725a906be0b2ac2eedf9fdead20a010',
    'tima_write_reloading.gb': '7d9a6d5ada792596621f8bfdf257112887b2dd01d98e0f91a253afd6e05d0540',
    'tima_write_reloading.sym': '292966359eb36dd76573aaf1f25ebadb2928dc649e36289e43592b87f38188c3',
    'tma_write_reloading.gb': 'e48ff98d4f363b92e92bdabe86253fcf63f648964e3a61e73d52aedcba3e5ab2',
    'tma_write_reloading.sym': '4dc8fcac0a2cd2e6665caf4fe1b4b818132cf042e21a58db7dae420ff05b0c04',
}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--before", type=Path, required=True, help="native Gambatte library")
    p.add_argument("--after", type=Path, required=True, help="native Gambatte library")
    a = p.parse_args()
    out, cache = a.out.resolve(), a.cache.resolve()
    root = Path(__file__).resolve().parents[3]
    if any(path == root or root in path.parents for path in (out, cache)) or cache == out or out in cache.parents:
        p.error("independent output and cache must be outside the repository")
    before, after = a.before.resolve(strict=True), a.after.resolve(strict=True)
    out.mkdir(parents=True, exist_ok=False)
    assets = out / "assets"
    assets.mkdir()
    archive = fetch(cache, *MOON[:3])
    for name, sha in TIMER_MEMBERS.items():
        extract_member(archive, "acceptance/timer/" + name, sha, assets / name)
    output_json(out / "manifest.json", TIMER_MEMBERS)
    output_json(out / "builds.json", {"before": digest(before), "after": digest(after)})
    reports = []
    for repeat in (1, 2):
        rep = out / f"run-{repeat}"
        rep.mkdir()
        report = {}
        for name in sorted(Path(x).stem for x in TIMER_MEMBERS if x.endswith(".gb")):
            spec = dict(id="GB/" + name, core="gambatte", rom=name + ".gb",
                        symbols=name + ".sym", oracle="mooneye", frames=1200,
                        options={**GB_OPTIONS, "gambatte_gb_hwmode": "GB"})
            sides = report[name] = {}
            for side, core in (("before", before), ("after", after)):
                sides[side] = run_one(core, spec, assets, rep / (name + "-" + side))
                print(name, side, sides[side], flush=True)
        output_json(rep / "results.json", report)
        (rep / "table.tsv").write_text(table(report))
        reports.append(report)
    first, second = reports
    paths = list((out / "run-1").rglob("picture.png"))
    pictures = len(paths) == 26 and all(
        file.read_bytes() == (out / "run-2" / file.relative_to(out / "run-1")).read_bytes()
        for file in paths)
    terminal = all(s["status"] in ("PASS", "FAIL") for row in first.values() for s in row.values())
    unchanged = all(row["before"] == row["after"] for row in first.values() if row["before"]["status"] == "PASS")
    result = dict(identical_results=first == second, identical_pictures=pictures,
                  all_terminal=terminal, baseline_passes_unchanged=unchanged,
                  candidate_all_pass=all(row["after"]["status"] == "PASS" for row in first.values()),
                  table_sha256=digest(out / "run-1" / "table.tsv"))
    output_json(out / "summary.json", result)
    print(table(first), result)
    return 0 if all(value for key, value in result.items() if key != "table_sha256") else 2

if __name__ == "__main__":
    sys.exit(main())
