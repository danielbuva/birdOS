# Save reliability review

Source baseline [6f8651ca](https://github.com/danielbuva/birdOS/tree/6f8651ca4afd6f69f8fd84048c225d006da82081), independent build on main. These are host reproductions and proposed fixes. No firmware changes, device tests or claims about an installed image. File names under `tools/system` refer to the source or patch installed by the build. For RetroArch the call sites were checked after applying the build's patches to the two pinned inputs in [sources](../system/sources) with [apps.sh](../system/apps.sh).

* [The writer queue, automatic states and PSP savedata](writers.md)
* [Load, slot selection, Undo, OpenBOR and DraStic](frontend.md)
* [Player profiles, card identity, emulator switching and migration](routing.md)

## Reproduce

On Linux with glibc, Python 3, GCC, G++, GNU ld and zlib development files, from the repository root, run

```sh
python3 -B tools/save-review/check.py
python3 -B tools/save-review/check.py ra-marker psp-cut
```

Two more tests run with the local source cache. Set `RA_INPUTS` to a directory containing `source.tgz` and `patches.tgz` as pinned by the build. The runner verifies both and applies the frontend recipe in a temporary directory using Bash, GNU tar, sed, patch and git. No fetch is performed.

```sh
RA_INPUTS=kernel/work/composition python3 -B tools/save-review/check.py ra-load ra-auto
```

Each heading gives the test name. The checks enforce the desired outcome. A regression prints `FAIL` and exits 1, a passing case exits 0, and unsupported hosts skip with 77. A compile error, unexpected exit, assertion on the setup or timeout is a harness error. The tests are separate from the passing host suite. They use temporary files and synthetic saves. They do not mount cards, change the clock or run a power command. The writer fixtures include the production headers and reuse the simulated core of [check-commit.c](../system/check-commit.c). The runner extracts some file-local functions verbatim so it can exercise them without starting an emulator or service.

## How to read the results

A replacement destroys an earlier generation at its normal path. A stranded copy can still be recovered from the stated location. A refused write can cost the latest progress even while the previous save remains safe. A wrong selection only becomes permanent if another save follows. A check at a decision boundary establishes the bad decision, not every possible consequence. The power-cut cases model the stated persistent file layout, without assuming arbitrary disk damage.

The latency requirement rules out a new wait on input, launch, resume or return to the menu. Fixes below use checks on results already obtained, defer work to an existing writer, or stop on the exceptional path. Where recovery needs bytes that were never durably stored, detection and refusal are the smallest safe changes. A guarantee through sudden power loss would require durable storage before acknowledging progress. No host timing can establish zero cost on the handheld.
